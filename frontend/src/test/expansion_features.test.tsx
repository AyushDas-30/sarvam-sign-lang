import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { StaffPanel } from "../components/StaffPanel";
import * as audio from "../lib/audio";
import type { SignSetuApiClient } from "../lib/api";
import type { CapabilitiesResponse } from "../types/api";

function makeCaps(features?: CapabilitiesResponse["features"]): CapabilitiesResponse {
  return {
    active_mode: "mock",
    has_api_key: false,
    camera_recognition_available: false,
    camera_status_reason: "No model bundle",
    recognizable_labels: [],
    manual_labels: ["I", "NEED", "HELP", "YES", "NO"],
    verified_clips_count: 0,
    verified_clip_ids: [],
    manifest_version: "test",
    languages: {
      "od-IN": {
        label: "Odia",
        text_translation: true,
        input_speech: true,
        output_speech: true,
        tested_live: false,
        voices: ["subhashree_or_customer"],
      },
    },
    default_target_lang: "od-IN",
    models: {
      llm: "sarvam-105b-conversations",
      translate: "mayura:v1",
      translate_formal: "sarvam-translate:v1",
      tts: "bulbul:v4-flash",
      stt: "saaras:v4",
      prism: "sarvam-prism",
      dictate: "dictate-v1-2026-11-05",
      embeddings: "embeddinggemma-2",
    },
    features,
    privacy: {
      persist_audio: false,
      camera_frames_sent_to_cloud: false,
      credentials_exposed_to_browser: false,
    },
  };
}

function makeClient(features?: CapabilitiesResponse["features"]): SignSetuApiClient {
  return {
    baseUrl: "http://127.0.0.1:8000",
    getCapabilities: vi.fn(async () => ({ data: makeCaps(features), meta: { latencyMs: 2 } })),
    getOfflineExamples: vi.fn(async () => ({
      data: { mode: "offline_demo", live_recognition: false, live_synthesis: false, examples: [] },
      meta: { latencyMs: 2 },
    })),
    editSession: vi.fn(async (p) => ({
      data: { session_id: p.session_id, revision: 1, glosses: p.glosses ?? [], target_lang: p.target_lang ?? "od-IN" },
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
        review_required: Boolean(features?.prism),
        requires_confirmation: true,
        cache_hit: false,
        mode: "mock",
        prism_review: features?.prism
          ? {
              status: "needs_review",
              advisory: true,
              model: "sarvam-prism",
              intent: "request",
              confidence: 0.48,
              checks: { polarity_preserved: 0.9 },
              warnings: ["Prism intent confidence is low."],
              mode: "mock",
            }
          : null,
      },
      meta: { latencyMs: 3 },
    })),
    speakDraft: vi.fn(),
    captionAudio: vi.fn(),
    lookupConcepts: vi.fn(async (p) => ({
      data: {
        caption: p.caption,
        vocabulary_version: "test",
        clips: [],
        unsupported_spans: [],
        show_caption_only: true,
        reason: null,
        mode: "mock",
      },
      meta: { latencyMs: 2 },
    })),
    dictateAudio: vi.fn(async () => ({
      data: {
        request_id: "d-req-1",
        raw_transcript: "uh room two zero four",
        polished_text: "Please go to Room 204.",
        language_code: "en-IN",
        degraded: null,
        model: "dictate-v1-2026-11-05",
        duration_seconds: 0.6,
        mode: "mock",
      },
      meta: { latencyMs: 4 },
    })),
    parseDocument: vi.fn(async () => ({
      data: {
        job_id: "doc-1",
        session_id: "s1",
        filename: "exam.pdf",
        status: "completed",
        page_count: 1,
        pages: [{ page: 1, text: "Notice: Room 204 on 18 January 2027.", source_type: "parse_mock" }],
        extracted_text: "[Page 1] Notice: Room 204 on 18 January 2027.",
        warnings: [],
        provider_notice: "External processing notice.",
        mode: "mock",
      },
      meta: { latencyMs: 5 },
    })),
    explainDocument: vi.fn(),
    deleteDocument: vi.fn(async () => ({ data: { job_id: "doc-1", cancelled: true, removed: true }, meta: { latencyMs: 1 } })),
    searchFaq: vi.fn(async (p) => ({
      data: p.query.includes("quantum")
        ? {
            query: p.query,
            model: "embeddinggemma-2",
            abstained: true,
            reason: "No strong match.",
            threshold: 0.35,
            hits: [],
            warnings: [],
            mode: "mock",
          }
        : {
            query: p.query,
            model: "embeddinggemma-2",
            abstained: false,
            threshold: 0.35,
            hits: [
              {
                id: "FAQ-01",
                title: "Help Desk Hours",
                category: "general",
                question: "When open?",
                answer: "Mon-Fri 9:30 AM to 5:00 PM.",
                citation: "Synthetic Handbook 1.1",
                score: 0.82,
              },
            ],
            explanation: "Based on [FAQ-01]: Mon-Fri 9:30 AM to 5:00 PM.",
            warnings: [],
            mode: "mock",
          },
      meta: { latencyMs: 3 },
    })),
    closeSession: vi.fn(),
  } as unknown as SignSetuApiClient;
}

describe("Optional Sarvam expansion UI (Phases 1-4)", () => {
  it("cancels a live recording and ignores a delayed auto-stop after consent is withdrawn", async () => {
    const user = userEvent.setup();
    const wav = audio.generateMockTestWav(0.6, 440);
    const cancel = vi.fn();
    let autoStop: ((wav: audio.WavEncodeResult) => void) | undefined;
    const start = vi.spyOn(audio, "startMicWavRecording").mockImplementation(async (options) => {
      autoStop = options.onAutoStop;
      return { stop: async () => wav, cancel };
    });
    const submit = vi.fn();
    try {
      render(<StaffPanel apiBase="http://127.0.0.1:8000" activeMode="live" captionResult={null}
        manualCaptionText={null} conceptsResult={null} captionLoading={false} conceptsLoading={false} error={null}
        dictateEnabled onSubmitDictateWav={submit} onSubmitAudioWav={vi.fn()} onManualCaptionSubmit={vi.fn()}
        onClearCaption={vi.fn()} onMicError={vi.fn()} />);
      await user.click(screen.getByLabelText(/Use Dictate polishing/i));
      const consent = screen.getByLabelText(/I understand speech audio is sent/i);
      await user.click(consent);
      await user.click(screen.getByRole("button", {name: /Push to Talk/i}));
      await screen.findByRole("button", {name: /Stop & Transcribe/i});
      await user.click(consent);
      expect(cancel).toHaveBeenCalledTimes(1);
      act(() => { autoStop?.(wav); });
      expect(submit).not.toHaveBeenCalled();
    } finally {
      start.mockRestore();
    }
  });
  it("hides all expansion panels when feature flags are default off", async () => {
    render(<App apiClient={makeClient({ prism: false, dictate: false, doc_ai: false, faq_embeddings: false })} disableWebSocket />);
    await screen.findByRole("heading", { name: /^SignSetu$/i });
    expect(screen.queryByText(/Optional Help-Desk Tools/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Use Dictate polishing/i)).not.toBeInTheDocument();
  });

  it("shows Prism advisory, Dictate side-by-side review, Document AI consent gate, and FAQ citations/abstention", async () => {
    const user = userEvent.setup();
    const client = makeClient({ prism: true, dictate: true, doc_ai: true, faq_embeddings: true });
    render(<App apiClient={client} disableWebSocket />);

    // Prism advisory on draft
    await user.click(await screen.findByRole("button", { name: /\+ HELP/i }));
    await user.click(screen.getByRole("button", { name: /Review & Draft/i }));
    expect(await screen.findByLabelText(/Prism advisory verification/i)).toHaveTextContent(/needs manual review/i);

    // Dictate returns raw + polished separately and does NOT overwrite caption automatically
    await user.click(screen.getByLabelText(/Use Dictate polishing/i));
    await user.click(screen.getByRole("button", { name: /Test mock audio/i }));
    expect(await screen.findByText(/uh room two zero four/i)).toBeInTheDocument();
    expect(client.dictateAudio).toHaveBeenCalledWith(expect.objectContaining({consent_external_processing: false}));
    expect(screen.getByText(/Please go to Room 204\./i)).toBeInTheDocument();
    expect(client.lookupConcepts).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /Use Polished Reply/i }));
    await waitFor(() => expect(client.lookupConcepts).toHaveBeenCalledTimes(1));

    // Document AI requires consent checkbox before enabling file input
    const pdfInput = screen.getByLabelText(/Upload public PDF notice/i);
    expect(pdfInput).toBeDisabled();
    await user.click(screen.getByLabelText(/confirm this PDF is a public\/synthetic notice/i));
    expect(pdfInput).not.toBeDisabled();

    // FAQ grounded hit and abstention
    const faqInput = screen.getByLabelText(/Search approved campus FAQ/i);
    await user.type(faqInput, "help desk hours");
    await user.click(screen.getByRole("button", { name: /Search FAQ/i }));
    expect(await screen.findByText(/\[FAQ-01\] Help Desk Hours/i)).toBeInTheDocument();

    await user.clear(faqInput);
    await user.type(faqInput, "quantum gravity");
    await user.click(screen.getByRole("button", { name: /Search FAQ/i }));
    expect(await screen.findByText(/No confident FAQ match/i)).toBeInTheDocument();
  });

  it("discards a FAQ response after the user edits the query", async () => {
    const user = userEvent.setup();
    const client = makeClient({ prism: false, dictate: false, doc_ai: false, faq_embeddings: true });
    const original = client.searchFaq;
    let release!: () => void;
    const wait = new Promise<void>((resolve) => { release = resolve; });
    client.searchFaq = vi.fn(async (params) => { await wait; return original(params); });
    render(<App apiClient={client} disableWebSocket />);
    const input = await screen.findByLabelText(/Search approved campus FAQ/i);
    await user.type(input, "help desk hours");
    await user.click(screen.getByRole("button", { name: /Search FAQ/i }));
    await user.clear(input);
    await user.type(input, "different question");
    await act(async () => { release(); });
    expect(screen.queryByText(/\[FAQ-01\] Help Desk Hours/i)).not.toBeInTheDocument();
  });
});
