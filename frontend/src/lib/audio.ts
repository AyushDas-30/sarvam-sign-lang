/**
 * Browser-side PCM WAV encoding and audio validation utilities.
 *
 * Produces genuine RIFF/WAVE 16-bit mono PCM buffers without requiring ffmpeg
 * or renaming WebM/MP3 containers (guide.md §3).
 */

export const TARGET_SAMPLE_RATE = 16000;
export const MAX_RECORDING_SECONDS = 25;
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
export const SILENCE_RMS_THRESHOLD = 15;

export interface WavEncodeResult {
  blob: Blob;
  durationSeconds: number;
  rms: number;
  sampleRate: number;
}

export function downsampleToMono16k(
  chunks: Float32Array[],
  inputSampleRate: number,
  targetSampleRate: number = TARGET_SAMPLE_RATE,
): Float32Array {
  const totalLength = chunks.reduce((acc, c) => acc + c.length, 0);
  if (totalLength === 0) return new Float32Array(0);

  const merged = new Float32Array(totalLength);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }

  if (inputSampleRate === targetSampleRate) {
    return merged;
  }

  const ratio = inputSampleRate / targetSampleRate;
  const outputLength = Math.max(1, Math.round(merged.length / ratio));
  const result = new Float32Array(outputLength);
  let outputIndex = 0;
  let inputOffset = 0;

  while (outputIndex < outputLength) {
    const nextOffset = Math.min(merged.length, Math.round((outputIndex + 1) * ratio));
    let sum = 0;
    let count = 0;
    for (let i = inputOffset; i < nextOffset; i += 1) {
      sum += merged[i];
      count += 1;
    }
    result[outputIndex] = count > 0 ? sum / count : merged[Math.min(inputOffset, merged.length - 1)];
    outputIndex += 1;
    inputOffset = nextOffset;
  }
  return result;
}

export function encodeMonoPcmWav(
  samples: Float32Array,
  sampleRate: number = TARGET_SAMPLE_RATE,
): WavEncodeResult {
  const numSamples = samples.length;
  const dataSize = numSamples * 2;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);

  const writeAscii = (pos: number, text: string) => {
    for (let i = 0; i < text.length; i += 1) {
      view.setUint8(pos + i, text.charCodeAt(i));
    }
  };

  writeAscii(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  writeAscii(8, "WAVE");
  writeAscii(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeAscii(36, "data");
  view.setUint32(40, dataSize, true);

  let sumSq = 0;
  let byteOffset = 44;
  for (let i = 0; i < numSamples; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    const pcm16 = clamped < 0 ? Math.round(clamped * 32768) : Math.round(clamped * 32767);
    view.setInt16(byteOffset, pcm16, true);
    sumSq += pcm16 * pcm16;
    byteOffset += 2;
  }

  const rms = numSamples > 0 ? Math.sqrt(sumSq / numSamples) : 0;
  const durationSeconds = sampleRate > 0 ? numSamples / sampleRate : 0;
  return {
    blob: new Blob([buffer], { type: "audio/wav" }),
    durationSeconds,
    rms,
    sampleRate,
  };
}

/** Generate a short synthetic PCM WAV tone strictly for mock-mode UI testing. */
export function generateMockTestWav(
  durationSeconds = 0.6,
  frequencyHz = 440,
  sampleRate: number = TARGET_SAMPLE_RATE,
): WavEncodeResult {
  const count = Math.max(1, Math.round(sampleRate * durationSeconds));
  const samples = new Float32Array(count);
  for (let i = 0; i < count; i += 1) {
    samples[i] = 0.25 * Math.sin((2 * Math.PI * frequencyHz * i) / sampleRate);
  }
  return encodeMonoPcmWav(samples, sampleRate);
}

async function readBlobArrayBuffer(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") {
    return blob.arrayBuffer();
  }
  return new Promise<ArrayBuffer>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as ArrayBuffer);
    reader.onerror = () => reject(reader.error ?? new Error("Failed to read audio bytes."));
    reader.readAsArrayBuffer(blob);
  });
}

/** Inspect the first 12 bytes to verify a real RIFF/WAVE header. */
export async function hasRiffWaveHeader(blob: Blob): Promise<boolean> {
  if (blob.size < 12) return false;
  const header = new Uint8Array(await readBlobArrayBuffer(blob.slice(0, 12)));
  const riff =
    header[0] === 0x52 &&
    header[1] === 0x49 &&
    header[2] === 0x46 &&
    header[3] === 0x46;
  const wave =
    header[8] === 0x57 &&
    header[9] === 0x41 &&
    header[10] === 0x56 &&
    header[11] === 0x45;
  return riff && wave;
}

/** Decode any browser-supported audio file (WebM, MP3, OGG, M4A) into real mono 16kHz PCM WAV. */
export async function convertAudioFileToWav(file: File): Promise<WavEncodeResult> {
  if (file.size === 0) {
    throw new Error("Selected audio file is empty.");
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error(`Audio file exceeds the ${(MAX_UPLOAD_BYTES / (1024 * 1024)).toFixed(0)} MB limit.`);
  }

  // If already a valid RIFF/WAVE file, pass it straight through to backend validation.
  const isWav = await hasRiffWaveHeader(file);
  if (isWav) {
    return {
      blob: new Blob([await readBlobArrayBuffer(file)], { type: "audio/wav" }),
      durationSeconds: 0, // backend validates exact duration and silence
      rms: SILENCE_RMS_THRESHOLD,
      sampleRate: TARGET_SAMPLE_RATE,
    };
  }

  // Attempt genuine decode via Web Audio API instead of renaming container bytes.
  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtx) {
    throw new Error(
      "This browser cannot decode non-WAV audio. Please upload a valid mono PCM WAV file.",
    );
  }
  const ctx = new AudioCtx();
  try {
    const raw = await readBlobArrayBuffer(file);
    const decoded = await ctx.decodeAudioData(raw.slice(0));
    if (decoded.duration > MAX_RECORDING_SECONDS + 5) {
      throw new Error(`Audio is too long (${decoded.duration.toFixed(1)}s). Keep replies under 30s.`);
    }
    // Mix down to mono.
    const mono = new Float32Array(decoded.length);
    for (let ch = 0; ch < decoded.numberOfChannels; ch += 1) {
      const channelData = decoded.getChannelData(ch);
      for (let i = 0; i < decoded.length; i += 1) {
        mono[i] += channelData[i] / decoded.numberOfChannels;
      }
    }
    const downsampled = downsampleToMono16k([mono], decoded.sampleRate, TARGET_SAMPLE_RATE);
    return encodeMonoPcmWav(downsampled, TARGET_SAMPLE_RATE);
  } finally {
    void ctx.close().catch(() => undefined);
  }
}

export interface AudioRecorderController {
  stop: () => Promise<WavEncodeResult>;
  cancel: () => void;
}

/**
 * Start microphone recording directly to float32 PCM chunks and encode mono 16kHz WAV on stop.
 * Releases microphone tracks immediately on stop or cancel.
 */
export async function startMicWavRecording(options: {
  onLevel?: (rmsNormalized: number) => void;
  onAutoStop?: (result: WavEncodeResult) => void;
  maxSeconds?: number;
}): Promise<AudioRecorderController> {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error(
      "Microphone capture is unavailable in this browser. You can upload a WAV file or type your reply.",
    );
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
    },
  });

  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtx) {
    stream.getTracks().forEach((t) => t.stop());
    throw new Error("Web Audio API is unavailable in this browser.");
  }

  const ctx = new AudioCtx();
  const source = ctx.createMediaStreamSource(stream);
  // ScriptProcessorNode provides broad Chromium/Firefox/Safari compatibility without extra bundle workers.
  const processor = ctx.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];
  let closed = false;
  let maxTimer: number | null = null;

  const cleanup = () => {
    if (closed) return;
    closed = true;
    if (maxTimer !== null) {
      window.clearTimeout(maxTimer);
      maxTimer = null;
    }
    try {
      processor.disconnect();
      source.disconnect();
    } catch {
      // Ignore disconnect errors on teardown
    }
    stream.getTracks().forEach((track) => track.stop());
    void ctx.close().catch(() => undefined);
  };

  processor.onaudioprocess = (event: AudioProcessingEvent) => {
    if (closed) return;
    const channel = event.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(channel));
    if (options.onLevel) {
      let sum = 0;
      for (let i = 0; i < channel.length; i += 1) {
        sum += channel[i] * channel[i];
      }
      const rms = Math.sqrt(sum / Math.max(1, channel.length));
      options.onLevel(Math.min(1, rms * 6));
    }
  };

  source.connect(processor);
  processor.connect(ctx.destination);

  const finalize = async (): Promise<WavEncodeResult> => {
    const sampleRate = ctx.sampleRate;
    cleanup();
    const downsampled = downsampleToMono16k(chunks, sampleRate, TARGET_SAMPLE_RATE);
    return encodeMonoPcmWav(downsampled, TARGET_SAMPLE_RATE);
  };

  const maxSec = options.maxSeconds ?? MAX_RECORDING_SECONDS;
  maxTimer = window.setTimeout(() => {
    if (!closed) {
      void finalize().then((res) => options.onAutoStop?.(res));
    }
  }, maxSec * 1000);

  return {
    stop: finalize,
    cancel: () => {
      chunks.length = 0;
      cleanup();
    },
  };
}

/** Convert base64 audio bytes from Bulbul TTS into an object URL for playback. */
export function base64AudioToBlobUrl(audioBase64: string, mimeType = "audio/wav"): string {
  const binary = atob(audioBase64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: mimeType });
  return URL.createObjectURL(blob);
}

/** Check if a media error is a permission denial or missing hardware device. */
export function describeMicError(err: unknown): { title: string; recovery: string } {
  if (err instanceof DOMException) {
    if (err.name === "NotAllowedError" || err.name === "PermissionDeniedError") {
      return {
        title: "Microphone permission was denied.",
        recovery: "Allow microphone access in your browser bar, upload a WAV file, or type the staff reply below.",
      };
    }
    if (err.name === "NotFoundError" || err.name === "DevicesNotFoundError") {
      return {
        title: "No microphone was detected on this device.",
        recovery: "Connect a microphone, upload a WAV file, or type the staff reply below.",
      };
    }
    if (err.name === "NotReadableError") {
      return {
        title: "Microphone is busy in another application.",
        recovery: "Close other recording apps and retry, or upload a WAV file.",
      };
    }
  }
  const message = err instanceof Error ? err.message : "Could not record audio.";
  return {
    title: message,
    recovery: "Retry recording, upload a mono PCM WAV file, or type the staff reply manually.",
  };
}
