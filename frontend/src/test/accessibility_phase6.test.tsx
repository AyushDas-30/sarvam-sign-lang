import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import type { SignSetuApiClient } from "../lib/api";
import type { CapabilitiesResponse } from "../types/api";

const CAPS: CapabilitiesResponse = {
  active_mode: "mock",
  has_api_key: false,
  camera_recognition_available: false,
  camera_status_reason: "Model not installed. Manual sign selection is active.",
  recognizable_labels: [],
  manual_labels: ["I", "NEED", "HELP", "YES", "NO", "WATER", "OFFICE", "FORM"],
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
    "hi-IN": {
      label: "Hindi",
      text_translation: true,
      input_speech: true,
      output_speech: true,
      tested_live: false,
      voices: ["shubh_hi_customer", "priya_hi_recovery", "kavya_hi_conversational", "rahul_hi_conversational"],
    },
    "en-IN": {
      label: "English (India)",
      text_translation: true,
      input_speech: true,
      output_speech: true,
      tested_live: false,
      voices: ["shubh_en_narration", "simran_en_conversation", "dev_en_conversational", "ishita_en_customer"],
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

function makeClient(translatedText: string): SignSetuApiClient {
  return {
    baseUrl: "http://127.0.0.1:8000",
    getCapabilities: vi.fn(async () => ({ data: CAPS, meta: { latencyMs: 3 } })),
    getOfflineExamples: vi.fn(async () => ({
      data: { mode: "offline_demo", live_recognition: false, live_synthesis: false, examples: [] },
      meta: { latencyMs: 2 },
    })),
    editSession: vi.fn(async (p) => ({
      data: { session_id: p.session_id, revision: 1, glosses: p.glosses ?? [], target_lang: p.target_lang ?? "od-IN" },
      meta: { latencyMs: 1 },
    })),
    createDraft: vi.fn(async (p) => ({
      data: {
        draft_id: "a11y-d1",
        session_id: p.session_id,
        revision: 1,
        glosses: p.glosses,
        source_sentence: "My name is Subhashree-Priyadarshini, room 1048.",
        translated_text: translatedText,
        target_lang: p.target_lang,
        warnings: [],
        unsupported_concepts: [],
        requires_confirmation: true,
        cache_hit: false,
        mode: "mock",
      },
      meta: { latencyMs: 5 },
    })),
    speakDraft: vi.fn(),
    captionAudio: vi.fn(),
    lookupConcepts: vi.fn(async (p) => ({
      data: {
        caption: p.caption,
        vocabulary_version: "0.1.0",
        clips: [],
        unsupported_spans: ["1048"],
        show_caption_only: true,
        reason: "No verified clips installed yet.",
        mode: "mock",
      },
      meta: { latencyMs: 2 },
    })),
    closeSession: vi.fn(async (sid) => ({
      data: { session_id: sid, found: true, drafts_cleared: 0, temp_dir_removed: false, devices_released: true },
      meta: { latencyMs: 1 },
    })),
  } as unknown as SignSetuApiClient;
}

describe("Phase 6 accessibility & multilingual rendering", () => {
  it("provides skip link, main landmark, labeled controls, and keyboard Undo shortcut", async () => {
    const user = userEvent.setup();
    render(
      <App
        apiClient={makeClient("ମୋର ନାମ Subhashree-Priyadarshini, କୋଠରୀ 1048।")}
        disableWebSocket
      />,
    );

    // Skip link & main landmark present
    const skip = screen.getByRole("link", { name: /Skip to conversation workspace/i });
    expect(skip).toHaveAttribute("href", "#main-exchange");
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-exchange");

    // Keyboard Undo shortcut (Alt+Z) removes last token without mouse
    await user.click(await screen.findByRole("button", { name: /\+ HELP/i }));
    await user.click(screen.getByRole("button", { name: /\+ NEED/i }));
    expect(screen.getByText(/Selected Message Tokens \(2\)/i)).toBeInTheDocument();
    await user.keyboard("{Alt>}z{/Alt}");
    expect(screen.getByText(/Selected Message Tokens \(1\)/i)).toBeInTheDocument();

    // Draft displays mixed Odia + long hyphenated name + room number inside readable indic-text block
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
    expect((await screen.findByLabelText(/Correct English meaning/i) as HTMLTextAreaElement).value).toContain("Subhashree-Priyadarshini");
    expect((screen.getByLabelText(/Correct target-language text/i) as HTMLTextAreaElement).value).toContain("Subhashree-Priyadarshini");

    // Every button has accessible text or aria-label
    const buttons = screen.getAllByRole("button");
    for (const btn of buttons) {
      const label = btn.getAttribute("aria-label") || btn.textContent?.trim();
      expect(label, `Button missing accessible name: ${btn.outerHTML}`).toBeTruthy();
    }

    // All images (if any) have alt text
    const imgs = document.querySelectorAll("img");
    imgs.forEach((img) => expect(img.getAttribute("alt")).toBeTruthy());
  });
});
