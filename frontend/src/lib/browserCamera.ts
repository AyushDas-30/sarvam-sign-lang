// Browser-side MediaPipe landmarks only. The camera image never enters a request.
type Point = { x: number; y: number; z: number };
type HandResult = { landmarks: Point[][]; handedness: { categoryName: string }[][] };
type PoseResult = { landmarks: Point[][] };
type Detector<T> = { detect(image: HTMLCanvasElement): T; close(): void };
type VisionModule = {
  FilesetResolver: { forVisionTasks(path: string): Promise<unknown> };
  HandLandmarker: { createFromOptions(files: unknown, options: object): Promise<Detector<HandResult>> };
  PoseLandmarker: { createFromOptions(files: unknown, options: object): Promise<Detector<PoseResult>> };
};

export type BrowserLandmarks = {
  action: "landmarks"; width: number; height: number;
  left: number[][] | null; right: number[][] | null; torso: number[][] | null;
};

function coords(points: Point[]): number[][] | null {
  if (!points.every(p => [p.x, p.y, p.z].every(v => Number.isFinite(v) && Math.abs(v) <= 5))) return null;
  return points.map(p => [p.x, p.y, p.z].map(v => Math.round(v * 100000) / 100000));
}

export function landmarkEnvelope(hands: HandResult, pose: PoseResult, width: number, height: number): BrowserLandmarks {
  let left: number[][] | null = null;
  let right: number[][] | null = null;
  // Input canvas is mirrored exactly as Python process_camera_frame (mirrored_raw_v1).
  hands.landmarks.forEach((points, i) => {
    if (points.length !== 21) return;
    const label = hands.handedness[i]?.[0]?.categoryName.toLowerCase();
    if (label === "left") left = coords(points);
    else if (label === "right") right = coords(points);
  });
  const body = pose.landmarks[0];
  return { action: "landmarks", width, height, left, right,
    torso: body && body.length >= 17 ? coords(body.slice(11, 17)) : null };
}

export async function startBrowserCamera(options: {
  signal: AbortSignal;
  onStream: (stream: MediaStream) => void;
  onFrame: (frame: BrowserLandmarks) => void;
  onError: (error: Error) => void;
}): Promise<void> {
  const { signal, onStream, onFrame, onError } = options;
  if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera requires HTTPS and a supported browser.");
  let stream: MediaStream | undefined;
  let hand: Detector<HandResult> | undefined;
  let pose: Detector<PoseResult> | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  const close = () => {
    if (timer !== undefined) clearTimeout(timer);
    video.pause(); video.srcObject = null;
    stream?.getTracks().forEach(track => track.stop());
    hand?.close(); hand = undefined;
    pose?.close(); pose = undefined;
  };
  signal.addEventListener("abort", close, { once: true });
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } }, audio: false });
    signal.throwIfAborted();
    stream.getVideoTracks().forEach(track => track.addEventListener("ended", () => {
      if (!signal.aborted) { close(); onError(new Error("Camera disconnected.")); }
    }, { once: true }));
    video.srcObject = stream;
    await video.play();
    signal.throwIfAborted();
    // These pinned, public MediaPipe detector assets are shipped by the Docker build.
    const base = new URL("/vision-assets/", window.location.origin).href;
    const moduleUrl = `${base}vision_bundle.mjs`;
    const vision = await import(/* @vite-ignore */ moduleUrl) as VisionModule;
    signal.throwIfAborted();
    const files = await vision.FilesetResolver.forVisionTasks(`${base}wasm`);
    signal.throwIfAborted();
    hand = await vision.HandLandmarker.createFromOptions(files, {
      baseOptions: { modelAssetPath: `${base}hand_landmarker.task`, delegate: "CPU" }, runningMode: "IMAGE", numHands: 2,
      minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5,
    });
    signal.throwIfAborted();
    pose = await vision.PoseLandmarker.createFromOptions(files, {
      baseOptions: { modelAssetPath: `${base}pose_landmarker_lite.task`, delegate: "CPU" }, runningMode: "IMAGE", numPoses: 1,
      minPoseDetectionConfidence: 0.5, minPosePresenceConfidence: 0.5, minTrackingConfidence: 0.5,
    });
    signal.throwIfAborted();
    onStream(stream);
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Camera frame processing is unavailable.");
    const tick = () => {
      if (signal.aborted) return;
      try {
        if (video.readyState >= 2 && video.videoWidth > 0 && video.videoHeight > 0 && hand && pose) {
          const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
          canvas.width = Math.round(video.videoWidth * scale);
          canvas.height = Math.round(video.videoHeight * scale);
          context.setTransform(-1, 0, 0, 1, canvas.width, 0);
          context.drawImage(video, 0, 0, canvas.width, canvas.height);
          onFrame(landmarkEnvelope(hand.detect(canvas), pose.detect(canvas), canvas.width, canvas.height));
        }
        timer = setTimeout(tick, 100);
      } catch (error) {
        close(); onError(error instanceof Error ? error : new Error("Landmark detection failed."));
      }
    };
    tick();
  } catch (error) {
    close();
    throw error;
  }
}
