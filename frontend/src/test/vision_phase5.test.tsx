import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import type { SignSetuApiClient } from "../lib/api";
import type { CapabilitiesResponse } from "../types/api";
import * as browserCamera from "../lib/browserCamera";

class FakeWebSocket {
  static OPEN = 1;
  static CONNECTING = 0;
  static CLOSED = 3;
  static instances: FakeWebSocket[] = [];

  url: string;
  readyState = FakeWebSocket.CONNECTING;
  bufferedAmount = 0;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: (() => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
    queueMicrotask(() => {
      this.readyState = FakeWebSocket.OPEN;
      this.onopen?.();
    });
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.();
  }

  emit(payload: Record<string, unknown>) {
    this.onmessage?.({ data: JSON.stringify(payload) });
  }
}

const CAPS_WITH_MODEL: CapabilitiesResponse = {
  active_mode: "mock",
  has_api_key: false,
  camera_recognition_available: true,
  camera_status_reason: null,
  recognizable_labels: ["HELP", "NEED"],
  manual_labels: ["I", "NEED", "HELP", "YES", "NO"],
  model_bundle: {
    bundle_version: "0.1.0-test",
    feature_version: "1.0.0",
    model_type: "random_forest_baseline",
    thresholds: { min_confidence: 0.75, min_margin: 0.15, background_label: "BACKGROUND" },
  },
  verified_clips_count: 0,
  verified_clip_ids: [],
  manifest_version: "0.1.0-phase0",
  languages: {
    "od-IN": {
      label: "Odia",
      text_translation: true,
      input_speech: true,
      output_speech: true,
      tested_live: false,
      voices: ["subhashree_or_customer", "debasish_or_narration", "rashmita_or_companion", "manas_or_customer"],
    },
  },
  default_target_lang: "od-IN",
  models: {
    llm: "sarvam-105b-conversations",
    translate: "mayura:v1",
    translate_formal: "sarvam-translate:v1",
    tts: "bulbul:v4-flash",
    stt: "saaras:v4",
  },
  privacy: {
    persist_audio: false,
    camera_frames_sent_to_cloud: false,
    credentials_exposed_to_browser: false,
  },
};

function makeClient(): SignSetuApiClient {
  return {
    baseUrl: "http://127.0.0.1:8000",
    getCapabilities: vi.fn(async () => ({ data: CAPS_WITH_MODEL, meta: { latencyMs: 3 } })),
    getOfflineExamples: vi.fn(async () => ({
      data: { mode: "offline_demo", live_recognition: false, live_synthesis: false, examples: [] },
      meta: { latencyMs: 2 },
    })),
    editSession: vi.fn(async (p) => ({
      data: {
        session_id: p.session_id,
        revision: 1,
        glosses: p.glosses ?? [],
        target_lang: p.target_lang ?? "od-IN",
      },
      meta: { latencyMs: 2 },
    })),
    createDraft: vi.fn(async (p) => ({
      data: {
        draft_id: "d1",
        session_id: p.session_id,
        revision: 1,
        glosses: p.glosses,
        source_sentence: "I need help.",
        translated_text: "ମୋତେ ସାହାଯ୍ୟ ଦରକାର।",
        target_lang: p.target_lang,
        warnings: [],
        unsupported_concepts: [],
        requires_confirmation: true,
        cache_hit: false,
        mode: "mock",
      },
      meta: { latencyMs: 5 },
    })),
    speakDraft: vi.fn(async () => ({
      data: {
        audio_base64: btoa("RIFF\x24\x00\x00\x00WAVEfmt "),
        mime_type: "audio/wav",
        language_code: "od-IN",
        voice: "subhashree_or_customer",
        pace: 1,
        model: "bulbul:v4-flash",
        duration_ms: 400,
        cache_hit: false,
        mode: "mock",
      },
      meta: { latencyMs: 5 },
    })),
    captionAudio: vi.fn(),
    lookupConcepts: vi.fn(),
    closeSession: vi.fn(async (sid) => ({
      data: {
        session_id: sid,
        found: true,
        drafts_cleared: 0,
        temp_dir_removed: false,
        devices_released: true,
      },
      meta: { latencyMs: 2 },
    })),
  } as unknown as SignSetuApiClient;
}

describe("Phase 5 live WS /vision integration", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("shows a real local preview even when the hosted classifier is absent, without sending frames", async () => {
    const client = makeClient();
    vi.mocked(client.getCapabilities).mockResolvedValue({ data: { ...CAPS_WITH_MODEL, camera_source: "browser", camera_recognition_available: false, recognizable_labels: [] }, meta: { latencyMs: 3 } });
    const stop = vi.fn();
    const track = { stop, addEventListener: vi.fn() };
    const original = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [track], getVideoTracks: () => [track] })) } });
    try {
      const user = userEvent.setup();
      render(<App apiClient={client} />);
      await user.click(await screen.findByRole("button", { name: "Preview Camera (no recognition)" }));
      expect(await screen.findByLabelText("Your browser webcam preview")).toBeInTheDocument();
      expect(screen.getByText("Browser camera preview only — recognition unavailable")).toBeInTheDocument();
      expect(FakeWebSocket.instances.flatMap(ws => ws.sent).some(msg => ["landmarks", "start"].includes(JSON.parse(msg).action))).toBe(false);
      await user.click(screen.getByRole("button", { name: "Stop Camera" }));
      expect(stop).toHaveBeenCalledTimes(1);
    } finally {
      if (original) Object.defineProperty(navigator, "mediaDevices", original);
      else Reflect.deleteProperty(navigator, "mediaDevices");
    }
  });

  it("uses the browser landmark stream when a hosted classifier is installed and aborts on stop", async () => {
    const client = makeClient();
    vi.mocked(client.getCapabilities).mockResolvedValue({ data: { ...CAPS_WITH_MODEL, camera_source: "browser" }, meta: { latencyMs: 3 } });
    const release = vi.fn();
    vi.spyOn(browserCamera, "startBrowserCamera").mockImplementation(async ({ signal, onStream, onFrame }) => {
      signal.addEventListener("abort", release, { once: true });
      onStream({} as MediaStream);
      onFrame({ action: "landmarks", width: 640, height: 480, left: null, right: null, torso: null });
    });
    const user = userEvent.setup();
    render(<App apiClient={client} />);
    const start = await screen.findByRole("button", { name: "Start Browser Camera" });
    await waitFor(() => expect(start).not.toBeDisabled());
    await user.click(start);
    const ws = FakeWebSocket.instances[0];
    expect(ws.sent.map(msg => JSON.parse(msg))).toEqual(expect.arrayContaining([
      expect.objectContaining({ action: "start", source: "browser", send_preview: false }),
      { action: "landmarks", width: 640, height: 480, left: null, right: null, torso: null },
    ]));
    act(() => ws.emit({ event: "status", camera_active: true, camera_recognition_available: true }));
    await user.click(screen.getByRole("button", { name: "Stop Camera" }));
    expect(release).toHaveBeenCalledTimes(1);
  });

  it("handles start, deduped camera token, manual replace, suggest_review without auto-speak, and camera_lost", async () => {
    const user = userEvent.setup();
    const client = makeClient();
    render(<App apiClient={client} />);

    const startBtn = await screen.findByRole("button", { name: /Start Local Camera/i });
    await waitFor(() => expect(startBtn).not.toBeDisabled());
    await user.click(startBtn);

    const ws = FakeWebSocket.instances[0];
    expect(ws).toBeDefined();
    expect(ws.sent.some((s) => JSON.parse(s).action === "start")).toBe(true);

    // Camera activates and emits accepted token twice with SAME event_id -> only 1 token appears!
    act(() => {
      ws.emit({
        event: "status",
        camera_active: true,
        camera_recognition_available: true,
        recognizable_labels: ["HELP", "NEED"],
      });
      ws.emit({
        event: "accepted",
        event_id: "cam-evt-1",
        state: "Accepted",
        label: "HELP",
        source: "camera",
        confidence: 0.91,
        top_candidates: [{ label: "HELP", score: 0.91 }, { label: "NEED", score: 0.06 }],
      });
      ws.emit({
        event: "accepted",
        event_id: "cam-evt-1",
        state: "Accepted",
        label: "HELP",
        source: "camera",
      });
      ws.emit({
        event: "suggest_review",
        state: "Review",
        reason: "idle_timeout_review_only_no_auto_speech",
      });
    });

    expect(await screen.findByText(/Selected Message Tokens \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText("Cam")).toBeInTheDocument();
    expect(screen.getByText(/Ready to review\?/i)).toBeInTheDocument();
    // Crucial safety invariant: pause/suggest_review NEVER triggers speech!
    expect(client.speakDraft).not.toHaveBeenCalled();

    // User can replace camera token manually.
    await user.click(screen.getByRole("button", { name: /Replace HELP/i }));
    const editBox = screen.getByRole("textbox", { name: /Replace token HELP/i });
    await user.clear(editBox);
    await user.type(editBox, "NEED{Enter}");
    const tokenList = screen.getByRole("list", { name: /Current token sequence/i });
    expect(within(tokenList).getByText("NEED")).toBeInTheDocument();
    expect(within(tokenList).getByText("Man")).toBeInTheDocument();

    // Camera loss falls back cleanly to manual selection WITHOUT losing the user's edited token.
    act(() => {
      ws.emit({
        event: "camera_lost",
        reason: "Camera disconnected.",
        fallback: "manual_selection",
      });
    });
    expect(screen.getByText(/Camera disconnected/i)).toBeInTheDocument();
    expect(screen.getByText(/Selected Message Tokens \(1\)/i)).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: /Current token sequence/i })).getByText("NEED")).toBeInTheDocument();
  });

  it("warns users to verify uncertain borderline camera tokens without auto-speaking", async () => {
    const user = userEvent.setup();
    const client = makeClient();
    render(<App apiClient={client} />);

    const startBtn = await screen.findByRole("button", { name: /Start Local Camera/i });
    await waitFor(() => expect(startBtn).not.toBeDisabled());
    await user.click(startBtn);

    const ws = FakeWebSocket.instances[0];
    act(() => {
      ws.emit({
        event: "status",
        camera_active: true,
        camera_recognition_available: true,
        recognizable_labels: ["HELP", "NEED"],
      });
      ws.emit({
        event: "accepted",
        event_id: "cam-evt-uncertain",
        state: "Accepted",
        label: "HELP",
        source: "camera",
        confidence: 0.5,
        margin: 0.08,
        uncertain: true,
      });
    });

    expect(
      await screen.findByText(/Added uncertain camera token: HELP — verify or replace before drafting\./i),
    ).toBeInTheDocument();
    const draftButton = screen.getByRole("button", { name: /Review & Draft/i });
    expect(draftButton).toBeDisabled();
    await user.keyboard("{Alt>}d{/Alt}");
    expect(client.createDraft).not.toHaveBeenCalled();
    act(() => ws.emit({ event: "released", state: "Idle" }));
    expect(screen.getByRole("button", { name: /Confirm camera sign HELP/i })).toBeInTheDocument();
    expect(draftButton).toBeDisabled();
    await user.click(screen.getByRole("button", { name: /Confirm camera sign HELP/i }));
    expect(draftButton).not.toBeDisabled();
    await user.click(draftButton);
    await waitFor(() => expect(client.createDraft).toHaveBeenCalledTimes(1));
    expect(client.editSession).toHaveBeenCalledWith(expect.objectContaining({
      resolved_camera_event_ids: ["cam-evt-uncertain"],
    }));
    expect(client.speakDraft).not.toHaveBeenCalled();
  });
});
