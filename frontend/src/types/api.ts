export type ActiveMode = "live" | "mock" | "offline_demo";

export interface LanguageCapability {
  label: string;
  text_translation: boolean;
  input_speech: boolean;
  output_speech: boolean;
  tested_live: boolean;
  voices: string[];
}

export interface ModelBundleInfo {
  bundle_version: string | null;
  model_type: string | null;
  feature_version: string | null;
  min_confidence: number;
  min_margin: number;
  unseen_signer_eval_available: boolean;
}

export interface CapabilitiesResponse {
  active_mode: ActiveMode;
  has_api_key: boolean;
  camera_recognition_available: boolean;
  camera_status_reason: string | null;
  recognizable_labels: string[];
  model_bundle?: ModelBundleInfo | null;
  manual_labels: string[];
  verified_clips_count: number;
  verified_clip_ids: string[];
  manifest_version: string;
  languages: Record<string, LanguageCapability>;
  default_target_lang: string;
  models: {
    llm: string;
    translate: string;
    translate_formal: string;
    tts: string;
    stt: string;
  };
  privacy: {
    persist_audio: boolean;
    camera_frames_sent_to_cloud: boolean;
    credentials_exposed_to_browser: boolean;
  };
}

export interface TokenItem {
  event_id: string;
  gloss: string;
  source: "manual" | "camera";
}

export interface SessionEditResponse {
  session_id: string;
  revision: number;
  glosses: string[];
  target_lang: string;
}

export interface DraftResponse {
  draft_id: string;
  session_id: string;
  revision: number;
  glosses: string[];
  source_sentence: string;
  translated_text: string;
  target_lang: string;
  warnings: string[];
  unsupported_concepts: string[];
  requires_confirmation: boolean;
  cache_hit: boolean;
  mode: ActiveMode;
}

export interface TTSResponse {
  audio_base64: string;
  mime_type: string;
  language_code: string;
  voice: string;
  pace: number;
  model: string;
  duration_ms: number | null;
  cache_hit: boolean;
  mode: ActiveMode;
}

export interface STTResponse {
  transcript: string;
  detected_language: string;
  stt_mode: string;
  model: string;
  duration_seconds: number;
  mode: ActiveMode;
}

export interface ResolvedClip {
  clip_id: string;
  gloss: string;
  asset_path: string;
  attribution: string | null;
}

export interface ConceptLookupResponse {
  caption: string;
  vocabulary_version: string;
  clips: ResolvedClip[];
  unsupported_spans: string[];
  show_caption_only: boolean;
  reason: string | null;
  mode: ActiveMode;
}

export interface OfflineExample {
  id: string;
  label: string;
  mode: "offline_demo";
  live_recognition: false;
  live_synthesis: false;
  disclaimer: string;
  glosses: string[];
  source_sentence: string;
  target_lang: string;
  translated_text: string;
  staff_reply_caption: string;
  staff_reply_english: string;
  supported_clip_ids: string[];
  unsupported_spans: string[];
}

export interface OfflineExamplesResponse {
  mode: "offline_demo";
  live_recognition: false;
  live_synthesis: false;
  examples: OfflineExample[];
}

export interface ApiErrorPayload {
  error?: string;
  message?: string;
  detail?: string;
  retryable?: boolean;
  recovery_action?: string;
  retry_after_seconds?: number;
}

export interface DiagnosticEvent {
  id: string;
  timestamp: string;
  operation: string;
  status: "ok" | "error" | "stale_ignored";
  latencyMs: number;
  cacheHit?: boolean;
  mode?: ActiveMode;
  note?: string;
}

export interface VisionTopPrediction {
  label: string;
  score: number;
}

export interface VisionValidity {
  left_hand: boolean;
  right_hand: boolean;
  torso: boolean;
}

export interface VisionStatusMessage {
  event: string;
  running?: boolean;
  camera_recognition_available?: boolean;
  camera_backend?: string;
  recognizable_labels?: string[];
  model_bundle?: ModelBundleInfo | null;
  reason?: string | null;
  message?: string;
  fallback?: string;
  devices_released?: boolean;
  state?: "Idle" | "Candidate" | "Accepted" | "Review";
  event_id?: string;
  label?: string | null;
  confidence?: number;
  margin?: number;
  top3?: VisionTopPrediction[];
  validity?: VisionValidity;
  fps?: number;
  latency_ms?: { extract: number; infer: number };
  preview_jpeg_b64?: string;
  thresholds?: { min_confidence: number; min_margin: number };
}

export interface SessionCloseResponse {
  session_id: string;
  found: boolean;
  drafts_cleared: number;
  temp_dir_removed: boolean;
  devices_released: boolean;
}
