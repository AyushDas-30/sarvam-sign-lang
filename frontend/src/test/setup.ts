import "@testing-library/jest-dom/vitest";
import { vi } from "vitest";

// Stub URL.createObjectURL / revokeObjectURL in jsdom
if (!URL.createObjectURL) {
  URL.createObjectURL = vi.fn(() => "blob:mock-audio-url");
}
if (!URL.revokeObjectURL) {
  URL.revokeObjectURL = vi.fn();
}

// Stub HTMLMediaElement play/pause in jsdom
Object.defineProperty(HTMLMediaElement.prototype, "play", {
  configurable: true,
  value: vi.fn(() => Promise.resolve()),
});
Object.defineProperty(HTMLMediaElement.prototype, "pause", {
  configurable: true,
  value: vi.fn(),
});
