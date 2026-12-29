import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { ApiClientError, type SignSetuApiClient } from "../lib/api";
import type {
  CapabilitiesResponse,
  DraftResponse,
  OfflineExample,
} from "../types/api";

const MOCK_CAPS: CapabilitiesResponse = {
  active_mode: "mock",
  has_api_key: false,
  camera_recognition_available: false,
  camera_status_reason:
    "Trained recognition model bundle not installed (Phase 3–5 pending). Manual sign selection is active.",
  recognizable_labels: [],
  manual_labels: ["I", "NEED", "HELP", "YES", "NO", "WATER", "WHERE", "OFFICE", "FORM", "PLEASE"],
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

const OFFLINE_EXAMPLE: OfflineExample = {
  id: "offline-help-odia",
  label: "College Help Desk — Request in Odia (Recorded Example)",
  mode: "offline_demo",
  live_recognition: false,
  live_synthesis: false,
  disclaimer:
    "Offline curated example only. No live camera recognition, translation, or speech synthesis occurred.",
  glosses: ["I", "NEED", "HELP"],
  source_sentence: "I need help.",
  target_lang: "od-IN",
  translated_text: "ମୋତେ ସାହାଯ୍ୟ ଦରକାର।",
  staff_reply_caption: "ଆପଣଙ୍କର ଆପଏଣ୍ଟମେଣ୍ଟ ଗୁରୁବାର ଅପରାହ୍ନକୁ ଘୁଞ୍ଚାଯାଇଛି।",
  staff_reply_english: "Your appointment has been rescheduled to Thursday afternoon.",
  supported_clip_ids: [],
  unsupported_spans: ["appointment", "rescheduled", "Thursday afternoon"],
};

function makeFakeClient(overrides: Partial<SignSetuApiClient> = {}): SignSetuApiClient {
  const dummyWavB64 = btoa("RIFF\x24\x00\x00\x00WAVEfmt ");
  return {
    baseUrl: "http://127.0.0.1:8000",
    getCapabilities: vi.fn(async () => ({ data: MOCK_CAPS, meta: { latencyMs: 5 } })),
    getOfflineExamples: vi.fn(async () => ({
      data: {
        mode: "offline_demo" as const,
        live_recognition: false as const,
        live_synthesis: false as const,
        examples: [OFFLINE_EXAMPLE],
      },
      meta: { latencyMs: 4 },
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
        draft_id: "draft-1",
        session_id: p.session_id,
        revision: 3,
        glosses: p.glosses,
        source_sentence: "I need help.",
        translated_text: p.target_lang === "hi-IN" ? "मुझे मदद चाहिए।" : "ମୋତେ ସାହାଯ୍ୟ ଦରକାର।",
        target_lang: p.target_lang,
        warnings: [],
        unsupported_concepts: [],
        requires_confirmation: true,
        cache_hit: false,
        mode: "mock" as const,
      },
      meta: { latencyMs: 12 },
    })),
    reviewDraft: vi.fn(async (p) => ({
      data: {
        draft_id: "reviewed-1", session_id: p.session_id, revision: p.revision,
        glosses: ["I", "NEED", "HELP"], source_sentence: p.source_sentence,
        translated_text: p.translated_text, target_lang: "od-IN",
        warnings: [], unsupported_concepts: [], review_required: false, manually_reviewed: true,
        requires_confirmation: true, cache_hit: false, mode: "mock" as const,
      },
      meta: { latencyMs: 1 },
    })),
    speakDraft: vi.fn(async (p) => ({
      data: {
        audio_base64: dummyWavB64,
        mime_type: "audio/wav",
        language_code: "od-IN",
        voice: p.voice ?? "subhashree_or_customer",
        pace: p.pace ?? 1,
        model: "bulbul:v4-flash",
        duration_ms: 420,
        cache_hit: false,
        mode: "mock" as const,
      },
      meta: { latencyMs: 18 },
    })),
    captionAudio: vi.fn(async () => ({
      data: {
        transcript: "ଆପଣଙ୍କର ଆପଏଣ୍ଟମେଣ୍ଟ ଗୁରୁବାର ଅପରାହ୍ନକୁ ଘୁଞ୍ଚାଯାଇଛି।",
        detected_language: "od-IN",
        stt_mode: "transcribe",
        model: "saaras:v4",
        duration_seconds: 0.6,
        mode: "mock" as const,
      },
      meta: { latencyMs: 20 },
    })),
    lookupConcepts: vi.fn(async (p) => ({
      data: {
        caption: p.caption,
        vocabulary_version: "0.1.0-phase0",
        clips: [],
        unsupported_spans: ["ଆପଏଣ୍ଟମେଣ୍ଟ", "ଗୁରୁବାର"],
        show_caption_only: true,
        reason: "No verified local sign clips are installed yet. Full caption is shown alone.",
        mode: "mock" as const,
      },
      meta: { latencyMs: 8 },
    })),
    dictateAudio: vi.fn(async () => ({
      data: {
        request_id: "mock-dictate",
        raw_transcript: "",
        polished_text: "",
        language_code: "en-IN",
        degraded: null,
        model: "dictate-v1-2026-11-05",
        duration_seconds: 0.6,
        mode: "mock" as const,
      },
      meta: { latencyMs: 5 },
    })),
    parseDocument: vi.fn(async (p) => ({
      data: {
        job_id: "mock-doc",
        session_id: p.session_id,
        filename: p.file.name,
        status: "completed",
        page_count: 1,
        pages: [],
        extracted_text: "",
        warnings: [],
        provider_notice: "",
        mode: "mock" as const,
      },
      meta: { latencyMs: 5 },
    })),
    explainDocument: vi.fn(async (p) => ({
      data: {
        job_id: p.job_id,
        source_excerpt: "",
        plain_language: "",
        translated_text: "",
        target_lang: p.target_lang,
        warnings: [],
        requires_confirmation: true,
        mode: "mock" as const,
      },
      meta: { latencyMs: 5 },
    })),
    deleteDocument: vi.fn(async (jobId) => ({
      data: { job_id: jobId, cancelled: true, removed: true },
      meta: { latencyMs: 2 },
    })),
    searchFaq: vi.fn(async (p) => ({
      data: {
        query: p.query,
        model: "embeddinggemma-2",
        abstained: true,
        reason: "Disabled in unit test",
        threshold: 0.35,
        hits: [],
        warnings: [],
        mode: "mock" as const,
      },
      meta: { latencyMs: 2 },
    })),
    closeSession: vi.fn(async (sessionId) => ({
      data: {
        session_id: sessionId,
        found: true,
        drafts_cleared: 1,
        temp_dir_removed: false,
        devices_released: true,
      },
      meta: { latencyMs: 3 },
    })),
    ...overrides,
  };
}

describe("SignSetu Phase 2 Interface", () => {
  it("T02: shows camera unavailable reason honestly and completes full manual two-way exchange", async () => {
    const user = userEvent.setup();
    const client = makeFakeClient();
    render(<App apiClient={client} disableWebSocket />);

    // Wait for capabilities
    expect(await screen.findByText(/Camera recognition unavailable/i)).toBeInTheDocument();
    expect(screen.getByText(/MOCK MODE/i)).toBeInTheDocument();

    // Student selects manual signs: I + NEED + HELP
    await user.click(screen.getByRole("button", { name: "+ I" }));
    await user.click(screen.getByRole("button", { name: "+ NEED" }));
    await user.click(screen.getByRole("button", { name: "+ HELP" }));

    // Draft and review Odia text
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
    expect(await screen.findByText("I need help.")).toBeInTheDocument();
    expect(screen.getAllByText("ମୋତେ ସାହାଯ୍ୟ ଦରକାର।").length).toBeGreaterThanOrEqual(1);

    // Explicit confirm & speak
    await user.click(screen.getByRole("button", { name: /Confirm & Speak/i }));
    await waitFor(() => {
      expect(client.speakDraft).toHaveBeenCalledWith(
        expect.objectContaining({
          draft_id: "draft-1",
          confirmed: true,
        }),
      );
    });

    // Staff reply via synthetic mock test audio button
    await user.click(screen.getByRole("button", { name: /Test mock audio/i }));
    const captionCard = screen.getByLabelText("Full caption display");
    expect(
      await within(captionCard).findByText("ଆପଣଙ୍କର ଆପଏଣ୍ଟମେଣ୍ଟ ଗୁରୁବାର ଅପରାହ୍ନକୁ ଘୁଞ୍ଚାଯାଇଛି।"),
    ).toBeInTheDocument();
    expect(screen.getByText(/Showing full caption only/i)).toBeInTheDocument();
    expect(screen.getByText("ଆପଏଣ୍ଟମେଣ୍ଟ")).toBeInTheDocument();
  });

  it("T06: editing a token invalidates an active draft and ignores late draft responses", async () => {
    const user = userEvent.setup();
    let resolveLate!: (value: { data: DraftResponse; meta: { latencyMs: number } }) => void;
    const latePromise = new Promise<{ data: DraftResponse; meta: { latencyMs: number } }>(
      (resolve) => {
        resolveLate = resolve;
      },
    );

    const client = makeFakeClient({
      createDraft: vi.fn(() => latePromise),
    });

    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);

    await user.click(screen.getByRole("button", { name: "+ I" }));
    await user.click(screen.getByRole("button", { name: "+ HELP" }));
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));

    // Edit token mid-flight (add WATER)
    await user.click(screen.getByRole("button", { name: "+ WATER" }));

    // Now the stale draft resolves — UI must NOT display it or enable Speak
    resolveLate({
      data: {
        draft_id: "stale-draft",
        session_id: "s",
        revision: 2,
        glosses: ["I", "HELP"],
        source_sentence: "STALE_SHOULD_NOT_SHOW",
        translated_text: "STALE_TRANSLATION",
        target_lang: "od-IN",
        warnings: [],
        unsupported_concepts: [],
        requires_confirmation: true,
        cache_hit: false,
        mode: "mock",
      },
      meta: { latencyMs: 500 },
    });

    await waitFor(() => {
      expect(screen.queryByText("STALE_SHOULD_NOT_SHOW")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Confirm & Speak/i })).not.toBeInTheDocument();
    });
  });

  it("T06/T08: switching language marks existing draft outdated and filters allowed voices", async () => {
    const user = userEvent.setup();
    const client = makeFakeClient();
    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);

    await user.click(screen.getByRole("button", { name: "+ I" }));
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
    await screen.findByText("I need help.");

    // Switch Odia -> Hindi
    const langSelect = screen.getByLabelText("Output Language");
    await user.selectOptions(langSelect, "hi-IN");

    // Draft should now be locked and marked outdated
    expect(await screen.findByText(/Draft outdated — speech playback is locked/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Confirm & Speak/i })).toBeDisabled();

    // Hindi voices include kavya
    const voiceSelect = screen.getByLabelText(/Voice/i);
    expect(within(voiceSelect).getByRole("option", { name: "kavya_hi_conversational" })).toBeInTheDocument();
  });

  it("T10: shows clear recovery guidance without inventing a caption on silent/invalid audio", async () => {
    const user = userEvent.setup();
    const client = makeFakeClient({
      captionAudio: vi.fn(async () => {
        throw new ApiClientError("Recording appears silent. No caption was invented.", {
          status: 400,
          code: "silent_audio",
          recoveryAction: "Check microphone permission/volume, speak closer to the mic, or type your reply.",
        });
      }),
    });

    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);

    await user.click(screen.getByRole("button", { name: /Test mock audio/i }));
    expect(await screen.findByText(/Recording appears silent/i)).toBeInTheDocument();
    expect(screen.getAllByText(/No caption was invented/i).length).toBeGreaterThanOrEqual(1);
  });

  it("T13: offline demo mode disables live drafting without rendering curated examples", async () => {
    const offlineCaps: CapabilitiesResponse = { ...MOCK_CAPS, active_mode: "offline_demo" };
    const client = makeFakeClient({
      getCapabilities: vi.fn(async () => ({ data: offlineCaps, meta: { latencyMs: 2 } })),
    });

    render(<App apiClient={client} disableWebSocket />);
    expect(await screen.findByText(/Offline Demo Mode is active/i)).toBeInTheDocument();
    expect(screen.getByText(/OFFLINE DEMO \(no live AI\)/i)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Offline Curated Examples/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /Developer diagnostics/i })).not.toBeInTheDocument();
    expect(client.getOfflineExamples).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /Review & Draft/i })).toBeDisabled();
  });

  it("T14: supports keyboard Clear confirmation and manual reply fallback without developer controls", async () => {
    const user = userEvent.setup();
    const client = makeFakeClient();
    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);

    // Confirm clear dialog when multiple tokens exist
    await user.click(screen.getByRole("button", { name: "+ I" }));
    await user.click(screen.getByRole("button", { name: "+ HELP" }));
    await user.click(screen.getByRole("button", { name: /^Clear$/i }));
    expect(screen.getByRole("alertdialog", { name: /Confirm clear message/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Keep Editing/i }));
    expect(screen.getByText(/Selected Message Tokens \(2\)/i)).toBeInTheDocument();

    // Replace token inline
    await user.click(screen.getByRole("button", { name: "Replace HELP" }));
    const replaceInput = screen.getByLabelText("Replace token HELP");
    await user.clear(replaceInput);
    await user.type(replaceInput, "WATER{Enter}");
    expect(screen.getByText("WATER")).toBeInTheDocument();

    // Manual reply fallback works without mic permission
    const replyInput = screen.getByLabelText(/Type Reply Directly/i);
    await user.type(replyInput, "Please go to room 204");
    await user.click(screen.getByRole("button", { name: "Show Caption" }));
    expect(await screen.findByText("Please go to room 204")).toBeInTheDocument();

    // Internal example and developer panels must not appear in normal operation.
    expect(screen.queryByRole("heading", { name: /Offline Curated Examples/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Developer Diagnostics/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Close Session & Clear Temp Data/i })).not.toBeInTheDocument();
    expect(client.getOfflineExamples).not.toHaveBeenCalled();
  });

  it("omits internal panels in live mode", async () => {
    const liveCaps: CapabilitiesResponse = { ...MOCK_CAPS, active_mode: "live" };
    const client = makeFakeClient({
      getCapabilities: vi.fn(async () => ({ data: liveCaps, meta: { latencyMs: 2 } })),
    });
    render(<App apiClient={client} disableWebSocket />);
    expect(await screen.findByText(/LIVE SARVAM API/i)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Offline Curated Examples/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Developer Diagnostics/i })).not.toBeInTheDocument();
    expect(client.getOfflineExamples).not.toHaveBeenCalled();
  });

  it("asks explicit consent before enabling microphone push-to-talk recording", async () => {
    const user = userEvent.setup();
    const client = makeFakeClient();
    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);

    const pttBtn = screen.getByRole("button", { name: /Push to Talk/i });
    expect(pttBtn).toBeDisabled();

    await user.click(screen.getByLabelText(/consent to record/i));
    expect(pttBtn).toBeEnabled();
  });

  it("T10: shows clear recovery guidance when browser microphone permission is denied", async () => {
    const user = userEvent.setup();
    const originalMediaDevices = navigator.mediaDevices;
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: vi.fn(async () => {
          throw new DOMException("Permission denied", "NotAllowedError");
        }),
      },
    });
    try {
      const client = makeFakeClient();
      render(<App apiClient={client} disableWebSocket />);
      await screen.findByText(/Camera recognition unavailable/i);

      await user.click(screen.getByLabelText(/consent to record/i));
      await user.click(screen.getByRole("button", { name: /Push to Talk/i }));

      expect(await screen.findByText(/Microphone permission was denied/i)).toBeInTheDocument();
      expect(screen.getByText(/Allow microphone access/i)).toBeInTheDocument();
    } finally {
      Object.defineProperty(navigator, "mediaDevices", {
        configurable: true,
        value: originalMediaDevices,
      });
    }
  });

  it("T14: opens large Show Text modal and closes with Escape key", async () => {
    const user = userEvent.setup();
    const client = makeFakeClient();
    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);

    await user.click(screen.getByRole("button", { name: "+ I" }));
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
    await screen.findByText("I need help.");

    await user.click(screen.getByRole("button", { name: /Show Text/i }));
    expect(screen.getByRole("dialog", { name: /Show Message/i })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: /Show Message/i })).not.toBeInTheDocument();
  });
});


describe("Post-pilot session safety", () => {
  it("ignores speech returned after token changes", async () => {
    const user = userEvent.setup();
    const base = makeFakeClient();
    let resolve!: (value: Awaited<ReturnType<SignSetuApiClient["speakDraft"]>>) => void;
    const pending = new Promise<Awaited<ReturnType<SignSetuApiClient["speakDraft"]>>>(r => { resolve = r; });
    const client = makeFakeClient({ speakDraft: vi.fn(() => pending) });
    const play = vi.mocked(HTMLMediaElement.prototype.play);
    play.mockClear();
    render(<App apiClient={client} disableWebSocket />);
    await screen.findByText(/Camera recognition unavailable/i);
    await user.click(screen.getByRole("button", { name: "+ I" }));
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
    await screen.findByText("I need help.");
    await user.click(screen.getByRole("button", { name: /Confirm & Speak/i }));
    await waitFor(() => expect(client.speakDraft).toHaveBeenCalled());
    await user.click(screen.getByRole("button", { name: "+ HELP" }));
    const response = await base.speakDraft({session_id:"s", draft_id:"draft-1", revision:3, confirmed:true});
    await act(async () => { resolve(response); await pending; });
    expect(play).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /Confirm & Speak/i })).toBeDisabled();
  });
});


it("blocks unknown sign speech via button and keyboard", async () => {
  const user = userEvent.setup();
  const client = makeFakeClient();
  render(<App apiClient={client} disableWebSocket />);
  await screen.findByText(/Camera recognition unavailable/i);
  await user.type(screen.getByLabelText(/Add custom name, number, or word token/i), "UNKNOWN");
  await user.click(screen.getByRole("button", { name: "Add Token" }));
  await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
  expect(await screen.findByText(/Speech locked: replace or remove UNKNOWN/i)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Confirm & Speak/i })).toBeDisabled();
  await user.keyboard("s");
  expect(client.speakDraft).not.toHaveBeenCalled();
});


it("requires saved meaning review before speaking, even via keyboard", async () => {
  const user = userEvent.setup();
  const normal = makeFakeClient();
  const client = makeFakeClient({
    createDraft: vi.fn(async (p, signal) => {
      const result = await normal.createDraft(p, signal);
      return {...result, data: {...result.data, warnings: ["Verify intended meaning."], review_required: true}};
    }),
  });
  render(<App apiClient={client} disableWebSocket />);
  await screen.findByText(/Camera recognition unavailable/i);
  await user.click(screen.getByRole("button", {name: "+ I"}));
  await user.click(screen.getByRole("button", {name: "+ NEED"}));
  await user.click(screen.getByRole("button", {name: "+ HELP"}));
  await user.click(screen.getByRole("button", {name: /Review & Draft/i}));
  expect(await screen.findByText(/Speech locked until meaning is reviewed/i)).toBeInTheDocument();
  expect(screen.getByRole("button", {name: /Confirm & Speak/i})).toBeDisabled();
  await user.keyboard("{Alt>}s{/Alt}");
  expect(client.speakDraft).not.toHaveBeenCalled();
  const save = screen.getByRole("button", {name: /Save reviewed message/i});
  expect(save).toBeDisabled();
  const source = screen.getByLabelText(/Correct English meaning/i);
  const target = screen.getByLabelText(/Correct target-language text/i);
  await user.clear(source);
  await user.type(source, "I need help, please.");
  await user.clear(target);
  await user.type(target, "Corrected target text.");
  await user.click(screen.getByRole("checkbox", {name: /corrected or clarified the message/i}));
  await user.click(save);
  await waitFor(() => expect(client.reviewDraft).toHaveBeenCalledWith(expect.objectContaining({
    source_sentence: "I need help, please.", translated_text: "Corrected target text.", meaning_confirmed: true,
  })));
  await screen.findByText(/Meaning saved after your review/i);
  expect(client.speakDraft).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", {name: /Confirm & Speak/i}));
  await waitFor(() => expect(client.speakDraft).toHaveBeenCalledWith(expect.objectContaining({draft_id: "reviewed-1", confirmed: true})));
});
