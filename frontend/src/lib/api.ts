import type {
  ApiErrorPayload,
  CapabilitiesResponse,
  ConceptLookupResponse,
  DictateResponse,
  DocAIExplainResult,
  DocAIJobResult,
  DraftResponse,
  FAQSearchResult,
  OfflineExamplesResponse,
  SessionCloseResponse,
  SessionEditResponse,
  STTResponse,
  TTSResponse,
} from "../types/api";

const RUNTIME_DEFAULT_API_BASE =
  typeof window !== "undefined" &&
  window.location?.origin &&
  !["localhost", "127.0.0.1"].includes(window.location.hostname)
    ? window.location.origin
    : "http://127.0.0.1:8000";

export const DEFAULT_API_BASE = (
  import.meta.env.VITE_API_BASE_URL || RUNTIME_DEFAULT_API_BASE
).replace(/\/+$/, "");

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;
  readonly recoveryAction: string;

  constructor(
    message: string,
    options: {
      status?: number;
      code?: string;
      retryable?: boolean;
      recoveryAction?: string;
    } = {},
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = options.status ?? 0;
    this.code = options.code ?? "network_error";
    this.retryable = options.retryable ?? false;
    this.recoveryAction =
      options.recoveryAction ??
      "Keep your current text and check that the local SignSetu backend is running.";
  }
}

export function buildWsUrl(apiBase: string = DEFAULT_API_BASE, path = "/vision"): string {
  const url = new URL(path, apiBase);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

export function buildSignClipUrl(clipId: string, apiBase: string = DEFAULT_API_BASE): string {
  return `${apiBase}/sign-clips/${encodeURIComponent(clipId)}`;
}

export interface RequestMeta {
  latencyMs: number;
}

async function parseError(response: Response): Promise<ApiClientError> {
  let payload: ApiErrorPayload = {};
  try {
    payload = (await response.json()) as ApiErrorPayload;
  } catch {
    // Non-JSON error response
  }
  const message =
    payload.message ||
    payload.detail ||
    `Request failed with status ${response.status}.`;
  return new ApiClientError(message, {
    status: response.status,
    code: payload.error || `http_${response.status}`,
    retryable: Boolean(payload.retryable),
    recoveryAction:
      payload.recovery_action ||
      (response.status === 409
        ? "Your tokens or language changed. Request a fresh draft."
        : "Keep your text visible and retry manually if needed."),
  });
}

async function requestJson<T>(
  url: string,
  init?: RequestInit,
): Promise<{ data: T; meta: RequestMeta }> {
  const start = performance.now();
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiClientError(
      "Could not reach the local SignSetu service.",
      {
        status: 0,
        code: "service_unreachable",
        retryable: true,
        recoveryAction:
          "Start the FastAPI service on 127.0.0.1:8000, or browse the labeled Offline Examples below.",
      },
    );
  }
  const latencyMs = Math.round(performance.now() - start);
  if (!response.ok) {
    throw await parseError(response);
  }
  const data = (await response.json()) as T;
  return { data, meta: { latencyMs } };
}

export function createApiClient(baseUrl: string = DEFAULT_API_BASE) {
  const root = baseUrl.replace(/\/+$/, "");

  return {
    baseUrl: root,

    getCapabilities(signal?: AbortSignal) {
      return requestJson<CapabilitiesResponse>(`${root}/capabilities`, { signal });
    },

    getOfflineExamples(signal?: AbortSignal) {
      return requestJson<OfflineExamplesResponse>(`${root}/offline-examples`, { signal });
    },

    editSession(
      params: { session_id: string; glosses?: string[]; target_lang?: string; resolved_camera_event_ids?: string[] },
      signal?: AbortSignal,
    ) {
      return requestJson<SessionEditResponse>(`${root}/session/edit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
        signal,
      });
    },

    createDraft(
      params: {
        session_id: string;
        glosses: string[];
        target_lang: string;
        context?: string;
        formal?: boolean;
        request_revision?: number;
      },
      signal?: AbortSignal,
    ) {
      return requestJson<DraftResponse>(`${root}/draft`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
        signal,
      });
    },

    reviewDraft(
      params: {
        session_id: string;
        draft_id: string;
        revision: number;
        source_sentence: string;
        translated_text: string;
        meaning_confirmed: boolean;
      },
      signal?: AbortSignal,
    ) {
      return requestJson<DraftResponse>(root + "/draft/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
        signal,
      });
    },

    speakDraft(
      params: {
        session_id: string;
        draft_id: string;
        revision: number;
        confirmed: boolean;
        override_text?: string;
        voice?: string;
        pace?: number;
      },
      signal?: AbortSignal,
    ) {
      return requestJson<TTSResponse>(`${root}/speak`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
        signal,
      });
    },

    captionAudio(
      params: {
        audioBlob: Blob;
        filename: string;
        session_id: string;
        source_hint: string;
        mode: string;
      },
      signal?: AbortSignal,
    ) {
      const form = new FormData();
      form.append("audio", params.audioBlob, params.filename);
      form.append("session_id", params.session_id);
      form.append("source_hint", params.source_hint);
      form.append("mode", params.mode);
      return requestJson<STTResponse>(`${root}/caption`, {
        method: "POST",
        body: form,
        signal,
      });
    },

    lookupConcepts(
      params: { caption: string; vocabulary_version?: string },
      signal?: AbortSignal,
    ) {
      return requestJson<ConceptLookupResponse>(`${root}/concepts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
        signal,
      });
    },

    dictateAudio(
      params: {
        audioBlob: Blob;
        filename: string;
        session_id: string;
        language_code: string;
        mode: string;
        consent_external_processing: boolean;
      },
      signal?: AbortSignal,
    ) {
      const form = new FormData();
      form.append("audio", params.audioBlob, params.filename);
      form.append("session_id", params.session_id);
      form.append("language_code", params.language_code);
      form.append("mode", params.mode);
      form.append("consent_external_processing", String(params.consent_external_processing));
      return requestJson<DictateResponse>(`${root}/dictate`, {
        method: "POST",
        body: form,
        signal,
      });
    },

    parseDocument(
      params: {
        file: File;
        session_id: string;
        language?: string;
        request_id?: string;
        consent_external_processing: boolean;
      },
      signal?: AbortSignal,
    ) {
      const form = new FormData();
      form.append("document", params.file, params.file.name);
      form.append("session_id", params.session_id);
      form.append("language", params.language ?? "en-IN");
      form.append("consent_external_processing", String(params.consent_external_processing));
      if (params.request_id) form.append("request_id", params.request_id);
      return requestJson<DocAIJobResult>(`${root}/documents/parse`, {
        method: "POST",
        body: form,
        signal,
      });
    },

    explainDocument(
      params: { job_id: string; session_id: string; target_lang: string },
      signal?: AbortSignal,
    ) {
      return requestJson<DocAIExplainResult>(
        `${root}/documents/${encodeURIComponent(params.job_id)}/explain`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: params.session_id, target_lang: params.target_lang }),
          signal,
        },
      );
    },

    deleteDocument(jobId: string, sessionId: string) {
      return requestJson<{ job_id: string; cancelled: boolean; removed: boolean }>(
        `${root}/documents/${encodeURIComponent(jobId)}`,
        { method: "DELETE", headers: { "X-Session-ID": sessionId } },
      );
    },

    searchFaq(
      params: { query: string; top_k?: number; explain?: boolean },
      signal?: AbortSignal,
    ) {
      return requestJson<FAQSearchResult>(`${root}/faq/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
        signal,
      });
    },

    closeSession(sessionId: string) {
      return requestJson<SessionCloseResponse>(
        `${root}/session?session_id=${encodeURIComponent(sessionId)}`,
        {
          method: "DELETE",
          headers: { "X-Session-ID": sessionId },
        },
      );
    },
  };
}

export type SignSetuApiClient = ReturnType<typeof createApiClient>;
