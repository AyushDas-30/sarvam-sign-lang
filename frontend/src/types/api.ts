export type ActiveMode = "live" | "mock" | "offline_demo";

export interface LanguageCapability {
  label: string;
  text_translation: boolean;
  input_speech: boolean;
  output_speech: boolean;
  tested_live: boolean;
  voices: string[];
}

export interface ModelBundleSummary {
  bundle_version: string | null;
  feature_version: string | null;
  model_type: string | null;
  thresholds: {
    min_confidence: number;
    min_margin: number;
    background_label: string;
  } | null;
}

export interface CapabilitiesResponse {
  active_mode: ActiveMode;
  has_api_key: boolean;
  camera_recognition_available: boolean;
  camera_source?: "local" | "browser";
  camera_status_reason: string | null;
  recognizable_labels: string[];
  manual_labels: string[];
  model_bundle?: ModelBundleSummary | null;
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
    prism?: string;
    dictate?: string;
    embeddings?: string;
  };
  features?: {
    prism: boolean;
    dictate: boolean;
    doc_ai: boolean;
    faq_embeddings: boolean;
  };
  privacy: {
    persist_audio: boolean;
    camera_frames_sent_to_cloud: boolean;
    camera_landmarks_sent_to_server?: boolean;
    credentials_exposed_to_browser: boolean;
  };
}

export interface TokenItem {
  event_id: string;
  gloss: string;
  source: "manual" | "camera";
  uncertain?: boolean;
}

export interface SessionEditResponse {
  session_id: string;
  revision: number;
  glosses: string[];
  target_lang: string;
  pending_camera_event_ids?: string[];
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
  review_required?: boolean;
  manually_reviewed?: boolean;
  requires_confirmation: boolean;
  cache_hit: boolean;
  mode: ActiveMode;
  prism_review?: PrismCheckResult | null;
}

export interface PrismCheckResult {
  status: "ok" | "needs_review" | "unavailable" | "disabled";
  advisory: boolean;
  model: string;
  intent?: string | null;
  confidence?: number | null;
  checks: Record<string, number | null>;
  warnings: string[];
  latency_ms?: number | null;
  mode: ActiveMode;
}

export interface DictateResponse {
  request_id?: string | null;
  raw_transcript: string;
  polished_text: string;
  language_code: string;
  degraded?: string | null;
  model: string;
  duration_seconds: number;
  mode: ActiveMode;
}

export interface DocAIPageBlock {
  page: number;
  text: string;
  source_type: string;
}

export interface DocAIJobResult {
  job_id: string;
  session_id: string;
  filename: string;
  status: string;
  page_count: number;
  pages: DocAIPageBlock[];
  extracted_text: string;
  warnings: string[];
  provider_notice: string;
  mode: ActiveMode;
}

export interface DocAIExplainResult {
  job_id: string;
  source_excerpt: string;
  plain_language: string;
  translated_text: string;
  target_lang: string;
  warnings: string[];
  requires_confirmation: boolean;
  mode: ActiveMode;
}

export interface FAQHit {
  id: string;
  title: string;
  category: string;
  question: string;
  answer: string;
  citation: string;
  score: number;
}

export interface FAQSearchResult {
  query: string;
  model: string;
  abstained: boolean;
  reason?: string | null;
  threshold: number;
  best_similarity?: number | null;
  scope_match_count?: number;
  hits: FAQHit[];
  explanation?: string | null;
  warnings: string[];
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

export interface VisionTopCandidate {
  label: string;
  score: number;
}

export interface VisionStats {
  frames_captured: number;
  frames_dropped_stale: number;
  windows_inferred: number;
  accepted_events: number;
  rejected_events: number;
  tracking_gap_frames?: number;
  measured_fps: number;
  last_inference_ms: number;
  median_inference_ms: number | null;
  camera_opened: boolean;
  devices_released: boolean;
}

export interface VisionStatusMessage {
  event: string;
  session_id?: string;
  event_id?: string;
  state?: "Idle" | "Candidate" | "Accepted" | "Review";
  label?: string;
  source?: "camera";
  confidence?: number;
  margin?: number;
  top_candidates?: VisionTopCandidate[];
  valid_frame_ratio?: number;
  validity?: {
    left_hand: boolean;
    right_hand: boolean;
    torso: boolean;
  };
  mime_type?: string;
  image_base64?: string;
  camera_active?: boolean;
  camera_recognition_available?: boolean;
  recognizable_labels?: string[];
  bundle_version?: string;
  reason?: string | null;
  fallback?: string;
  devices_released?: boolean;
  uncertain?: boolean;
  stats?: VisionStats;
}

export interface SessionCloseResponse {
  session_id: string;
  found: boolean;
  drafts_cleared: number;
  temp_dir_removed: boolean;
  devices_released: boolean;
}
