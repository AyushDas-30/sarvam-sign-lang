import { describe, expect, it } from "vitest";
import {
  appendToken,
  clearTokens,
  confirmToken,
  createInitialBuffer,
  moveToken,
  removeTokenAt,
  replaceTokenAt,
  setBufferTargetLang,
  undoLastToken,
} from "../lib/buffer";
import {
  downsampleToMono16k,
  encodeMonoPcmWav,
  generateMockTestWav,
  hasRiffWaveHeader,
  SILENCE_RMS_THRESHOLD,
} from "../lib/audio";

describe("Token buffer helpers", () => {
  it("keeps uncertainty with the token through language and order changes until explicitly resolved", () => {
    let state = appendToken(createInitialBuffer(), "YES", { eventId: "yes-1", source: "camera", uncertain: true });
    state = appendToken(state, "NO", { eventId: "no-1", source: "camera", uncertain: true });
    state = setBufferTargetLang(moveToken(state, 0, 1), "hi-IN");
    expect(state.tokens.every((token) => token.uncertain)).toBe(true);
    state = confirmToken(state, "yes-1");
    expect(state.tokens[0].uncertain).toBe(true);
    expect(state.tokens[1].uncertain).toBe(false);
    expect(state.tokens[1].source).toBe("camera");
    state = replaceTokenAt(state, 0, "HELP");
    expect(state.tokens.some((token) => token.uncertain)).toBe(false);
    expect(state.tokens[0].source).toBe("manual");
  });

  it("deduplicates event IDs and bumps revision on every edit", () => {
    let state = createInitialBuffer("od-IN");
    expect(state.revision).toBe(0);

    state = appendToken(state, "I", { eventId: "evt-1", source: "camera" });
    expect(state.tokens.map((t) => t.gloss)).toEqual(["I"]);
    expect(state.revision).toBe(1);

    // Duplicate event ID ignored
    const dup = appendToken(state, "I", { eventId: "evt-1", source: "camera" });
    expect(dup.tokens).toHaveLength(1);
    expect(dup.revision).toBe(1);

    state = appendToken(state, "NEED");
    state = appendToken(state, "HELP");
    expect(state.tokens.map((t) => t.gloss)).toEqual(["I", "NEED", "HELP"]);
    expect(state.revision).toBe(3);

    state = replaceTokenAt(state, 2, "WATER");
    expect(state.tokens[2].gloss).toBe("WATER");
    expect(state.tokens[2].source).toBe("manual");
    expect(state.revision).toBe(4);

    state = moveToken(state, 2, 1);
    expect(state.tokens.map((t) => t.gloss)).toEqual(["I", "WATER", "NEED"]);
    expect(state.revision).toBe(5);

    state = removeTokenAt(state, 1);
    expect(state.tokens.map((t) => t.gloss)).toEqual(["I", "NEED"]);
    expect(state.revision).toBe(6);

    state = setBufferTargetLang(state, "hi-IN");
    expect(state.targetLang).toBe("hi-IN");
    expect(state.revision).toBe(7);

    state = undoLastToken(state);
    expect(state.tokens.map((t) => t.gloss)).toEqual(["I"]);
    expect(state.revision).toBe(8);

    state = clearTokens(state);
    expect(state.tokens).toEqual([]);
    expect(state.revision).toBe(9);
  });
});

describe("PCM WAV audio encoding", () => {
  it("encodes valid RIFF/WAVE mono 16kHz PCM audio with non-zero RMS", async () => {
    const wav = generateMockTestWav(0.4, 440, 16000);
    expect(wav.blob.type).toBe("audio/wav");
    expect(wav.durationSeconds).toBeCloseTo(0.4, 2);
    expect(wav.rms).toBeGreaterThan(SILENCE_RMS_THRESHOLD);
    expect(await hasRiffWaveHeader(wav.blob)).toBe(true);
  });

  it("rejects non-WAV bytes renamed to .wav", async () => {
    // WebM EBML magic bytes
    const fakeWebm = new Blob([new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 0, 0, 0, 0, 0, 0, 0, 0])], {
      type: "audio/wav",
    });
    expect(await hasRiffWaveHeader(fakeWebm)).toBe(false);
  });

  it("downsamples 48kHz audio to 16kHz cleanly", () => {
    const chunk = new Float32Array(4800).fill(0.2);
    const down = downsampleToMono16k([chunk], 48000, 16000);
    expect(down.length).toBe(1600);
    const wav = encodeMonoPcmWav(down, 16000);
    expect(wav.durationSeconds).toBeCloseTo(0.1, 2);
  });
});
