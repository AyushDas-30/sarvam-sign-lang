import { describe, expect, it } from "vitest";
import { landmarkEnvelope } from "../lib/browserCamera";

describe("browser camera privacy and model input contract", () => {
  it("retains handedness, forwards only the six torso joints and never image data", () => {
    const points = Array.from({ length: 21 }, (_, i) => ({ x: i / 100, y: 0.4, z: 0 }));
    const body = Array.from({ length: 33 }, (_, i) => ({ x: i / 100, y: 0.5, z: 0 }));
    const frame = landmarkEnvelope({ landmarks: [points], handedness: [[{ categoryName: "Left" }]] }, { landmarks: [body] }, 640, 480);
    expect(frame.left).toHaveLength(21);
    expect(frame.right).toBeNull();
    expect(frame.torso).toHaveLength(6);
    expect(frame.torso?.[0]).toEqual([0.11, 0.5, 0]);
    expect(Object.keys(frame).sort()).toEqual(["action", "height", "left", "right", "torso", "width"]);
  });
  it("rejects invalid coordinate evidence and tolerates no landmarks", () => {
    const points = Array.from({ length: 21 }, () => ({ x: NaN, y: 0, z: 0 }));
    const frame = landmarkEnvelope({ landmarks: [points], handedness: [[{ categoryName: "Right" }]] }, { landmarks: [] }, 640, 480);
    expect(frame.right).toBeNull();
    expect(frame.torso).toBeNull();
  });
});
