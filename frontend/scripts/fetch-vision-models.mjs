// Public Google MediaPipe detector assets; not the privately trained classifier.
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";

const dir = new URL("../public/vision-assets/", import.meta.url);
await mkdir(dir, { recursive: true });
const models = [
  ["hand_landmarker.task", "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task", "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"],
  ["pose_landmarker_lite.task", "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task", "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"],
];
for (const [filename, path, digest] of models) {
  const response = await fetch(`https://storage.googleapis.com/mediapipe-models/${path}`, { signal: AbortSignal.timeout(60000) });
  if (!response.ok) throw new Error(`Could not fetch ${filename}: ${response.status}`);
  const bytes = Buffer.from(await response.arrayBuffer());
  if (createHash("sha256").update(bytes).digest("hex") !== digest) throw new Error(`Unexpected checksum for ${filename}`);
  await writeFile(new URL(filename, dir), bytes);
}
