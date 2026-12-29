import React, { useEffect, useRef, useState } from "react";
import type {
  ActiveMode,
  CapabilitiesResponse,
  DraftResponse,
  TokenItem,
  VisionStatusMessage,
  VisionTopCandidate,
} from "../types/api";
import {
  IconCameraOff,
  IconCheck,
  IconExpand,
  IconInfo,
  IconReplay,
  IconSpeaker,
  IconSpinner,
  IconTrash,
  IconUndo,
  IconWarning,
} from "./Icons";

const PILOT_GLOSSES = ["I", "NEED", "HELP", "YES", "NO"];

export interface StudentErrorState {
  message: string;
  recovery: string;
  code?: string;
}

interface StudentPanelProps {
  capabilities: CapabilitiesResponse | null;
  activeMode: ActiveMode | "unreachable";
  visionStatus: VisionStatusMessage | null;
  wsConnectionState: "connecting" | "connected" | "closed" | "unavailable";
  cameraActive: boolean;
  cameraStarting: boolean;
  browserStream: MediaStream | null;
  cameraPreviewUrl: string | null;
  visionState: "Idle" | "Candidate" | "Accepted" | "Review";
  visionTopCandidates: VisionTopCandidate[];
  visionReviewSuggested: boolean;
  visionNotice: string | null;
  minConfidence: number;
  onMinConfidenceChange: (value: number) => void;
  tokens: TokenItem[];
  revision: number;
  targetLang: string;
  voice: string;
  pace: number;
  formal: boolean;
  contextNote: string;
  draft: DraftResponse | null;
  draftStale: boolean;
  overrideText: string;
  sourceEdit: string;
  meaningConfirmed: boolean;
  needsMeaningReview: boolean;
  draftLoading: boolean;
  speakLoading: boolean;
  playbackState: "idle" | "playing" | "ready" | "error";
  playbackError: string | null;
  hasReplayAudio: boolean;
  error: StudentErrorState | null;
  onAddGloss: (gloss: string) => void;
  onUndo: () => void;
  onRemoveAt: (index: number) => void;
  onReplaceAt: (index: number, nextGloss: string) => void;
  onConfirmToken: (eventId: string) => void;
  onMove: (from: number, to: number) => void;
  onClearAll: () => void;
  onTargetLangChange: (lang: string) => void;
  onVoiceChange: (voice: string) => void;
  onPaceChange: (pace: number) => void;
  onFormalChange: (formal: boolean) => void;
  onContextNoteChange: (note: string) => void;
  onRequestDraft: () => void;
  onOverrideTextChange: (text: string) => void;
  onSourceEditChange: (text: string) => void;
  onMeaningConfirmedChange: (value: boolean) => void;
  onSaveMeaning: () => void;
  onConfirmAndSpeak: () => void;
  onReplay: () => void;
  onOpenFullText: () => void;
  onRetryVision: () => void;
  onStartCamera: () => void;
  onStopCamera: () => void;
}

export const StudentPanel: React.FC<StudentPanelProps> = ({
  capabilities,
  activeMode,
  visionStatus,
  wsConnectionState,
  cameraActive,
  cameraStarting,
  browserStream,
  cameraPreviewUrl,
  visionState,
  visionTopCandidates,
  visionReviewSuggested,
  visionNotice,
  minConfidence,
  onMinConfidenceChange,
  tokens,
  revision,
  targetLang,
  voice,
  pace,
  formal,
  contextNote,
  draft,
  draftStale,
  overrideText,
  sourceEdit,
  meaningConfirmed,
  needsMeaningReview,
  draftLoading,
  speakLoading,
  playbackState,
  playbackError,
  hasReplayAudio,
  error,
  onAddGloss,
  onUndo,
  onRemoveAt,
  onReplaceAt,
  onConfirmToken,
  onMove,
  onClearAll,
  onTargetLangChange,
  onVoiceChange,
  onPaceChange,
  onFormalChange,
  onContextNoteChange,
  onRequestDraft,
  onOverrideTextChange,
  onSourceEditChange,
  onMeaningConfirmedChange,
  onSaveMeaning,
  onConfirmAndSpeak,
  onReplay,
  onOpenFullText,
  onRetryVision,
  onStartCamera,
  onStopCamera,
}) => {
  const [customToken, setCustomToken] = useState("");
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editValue, setEditValue] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);

  const manualLabels =
    capabilities?.manual_labels && capabilities.manual_labels.length > 0
      ? capabilities.manual_labels
      : [
          "I",
          "NEED",
          "HELP",
          "YES",
          "NO",
          "WATER",
          "WHERE",
          "OFFICE",
          "FORM",
          "PLEASE",
          "THANK_YOU",
          "NAME",
          "YOU",
          "FOOD",
          "HELLO",
        ];

  const pilotSet = new Set(PILOT_GLOSSES);
  const pilotChips = manualLabels.filter((g) => pilotSet.has(g));
  const extraChips = manualLabels.filter((g) => !pilotSet.has(g));

  const languages = capabilities?.languages ?? {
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
  };

  const langInfo = languages[targetLang];
  const voices = langInfo?.voices ?? ["subhashree_or_customer"];
  const cameraAvailable = Boolean(capabilities?.camera_recognition_available);
  const browserCamera = capabilities?.camera_source === "browser";
  const previewRef = useRef<HTMLVideoElement | null>(null);
  useEffect(() => {
    const element = previewRef.current;
    if (!element || !browserStream || !cameraActive) return;
    element.srcObject = browserStream;
    return () => { element.srcObject = null; };
  }, [browserStream, cameraActive]);
  const cameraReason =
    visionStatus?.reason ||
    capabilities?.camera_status_reason ||
    (cameraAvailable
      ? "Limited-vocabulary pilot model. Check every predicted sign and correct uncertain tokens."
      : "Camera recognition model is not installed yet. Manual sign selection is active.");

  const canDraft =
    tokens.length > 0 &&
    !tokens.some((token) => token.uncertain) &&
    !draftLoading &&
    activeMode !== "offline_demo" &&
    activeMode !== "unreachable";

  const containsUnknown = draft?.glosses.some((gloss) => gloss.trim().toUpperCase() === "UNKNOWN") ?? false;
  const canSpeak =
    Boolean(draft) &&
    !tokens.some((token) => token.uncertain) &&
    !containsUnknown &&
    !needsMeaningReview &&
    !draftStale &&
    !speakLoading &&
    !draftLoading &&
    activeMode !== "offline_demo" &&
    activeMode !== "unreachable";

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = customToken.trim();
    if (!trimmed) return;
    onAddGloss(trimmed);
    setCustomToken("");
  };

  const beginEdit = (idx: number, current: string) => {
    setEditingIndex(idx);
    setEditValue(current);
  };

  const commitEdit = (idx: number) => {
    const trimmed = editValue.trim();
    if (trimmed) {
      onReplaceAt(idx, trimmed);
    }
    setEditingIndex(null);
    setEditValue("");
  };

  const handleClearClick = () => {
    if (tokens.length === 0 && !draft) return;
    // Ask confirmation when clearing would lose tokens or a reviewed draft (guide.md §6).
    if (draft || tokens.length > 1) {
      setConfirmClear(true);
    } else {
      onClearAll();
    }
  };

  return (
    <section className="panel" aria-labelledby="student-panel-title">
      <div className="panel-header">
        <h2 id="student-panel-title" className="panel-title">
          1. Student Message Builder
        </h2>
        <span className="panel-role">Deaf Student → Speech</span>
      </div>

      {/* Camera Status, Live Preview & Framing Hint (honest fallback to manual selection) */}
      <div className={`banner ${cameraAvailable ? "banner-success" : "banner-info"}`} role="status">
        {cameraAvailable ? <IconCheck /> : <IconCameraOff />}
        <div className="banner-body">
          <strong>
            {cameraAvailable
              ? cameraActive
                ? `${browserCamera ? "Browser" : "Local"} camera active - State: ${visionState}`
                : cameraStarting ? "Starting browser camera" : `${browserCamera ? "Browser" : "Local"} camera recognition ready`
              : browserCamera && cameraActive ? "Browser camera preview only — recognition unavailable" : "Camera recognition unavailable - Manual selection active"}
          </strong>
          <span>
            {cameraReason}
            {cameraAvailable && !cameraActive && capabilities?.recognizable_labels?.length
              ? ` Recognizable: ${capabilities.recognizable_labels.join(", ")}.`
              : ""}
          </span>
          {visionNotice && visionNotice !== cameraReason && (
            <span className="vision-notice-inline" role="status">
              {visionNotice}
            </span>
          )}
          {browserCamera && (
            <span className="muted-note">{cameraAvailable ? "Starting the camera sends hand and shoulder/elbow/wrist landmarks to the demo server for recognition. Video stays in your browser. Stop any time or use manual input." : "Camera preview stays entirely in your browser; no frames or landmarks are sent, and no signs are recognized."}</span>
          )}
          <div className="btn-row" style={{ marginTop: "0.35rem", alignItems: "center" }}>
            {browserCamera && !cameraAvailable && !cameraActive && !cameraStarting && (
              <button type="button" className="btn btn-sm" onClick={onStartCamera}>Preview Camera (no recognition)</button>
            )}
            {cameraAvailable && !cameraActive && !cameraStarting && (
              <>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  disabled={wsConnectionState !== "connected"}
                  onClick={onStartCamera}
                >
                  {browserCamera ? "Start Browser Camera" : "Start Local Camera"}
                </button>
                <label
                  htmlFor="vision-confidence-slider"
                  className="muted-note"
                  style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}
                >
                  <span>Min conf: <strong>{Math.round(minConfidence * 100)}%</strong></span>
                  <input
                    id="vision-confidence-slider"
                    type="range"
                    min={0.35}
                    max={0.9}
                    step={0.05}
                    value={minConfidence}
                    onChange={(e) => onMinConfidenceChange(Number(e.target.value))}
                  />
                </label>
              </>
            )}
            {(cameraActive || cameraStarting) && (
              <button type="button" className="btn btn-sm btn-danger" onClick={onStopCamera}>
                Stop Camera
              </button>
            )}
            {wsConnectionState !== "connected" && (
              <button type="button" className="btn btn-sm" onClick={onRetryVision}>
                Reconnect camera status
              </button>
            )}
          </div>
          <span className="muted-note">
            Vision link: <strong>{wsConnectionState}</strong> · Framing: keep both hands and shoulders centered (frames stay on this device).
          </span>
        </div>
      </div>

      {cameraActive && (
        <div className="camera-preview-card" aria-label="Local camera preview">
          <div className="camera-preview-frame">
            {browserStream ? (
              <video ref={previewRef} muted autoPlay playsInline aria-label="Your browser webcam preview"
                className="camera-preview-img" style={{ transform: "scaleX(-1)" }} />
            ) : cameraPreviewUrl ? (
              <img
                src={cameraPreviewUrl}
                alt="Local webcam preview showing framing area"
                className="camera-preview-img"
              />
            ) : (
              <div className="camera-preview-placeholder">Starting local preview…</div>
            )}
            <div className="camera-framing-guide" aria-hidden="true" />
          </div>
          <div className="camera-live-meta">
            <div className="section-label">
              <span>Live Status: {visionState}</span>
              <span className="muted-note">{browserCamera ? "Images stay on device" : "On-device only"}</span>
            </div>
            <div className="btn-row" aria-label="Tracking validity indicators">
              <span className={`pill ${visionStatus?.validity?.left_hand ? "pill-live" : "pill-offline"}`}>
                L Hand: {visionStatus?.validity?.left_hand ? "OK" : "--"}
              </span>
              <span className={`pill ${visionStatus?.validity?.right_hand ? "pill-live" : "pill-offline"}`}>
                R Hand: {visionStatus?.validity?.right_hand ? "OK" : "--"}
              </span>
              <span className={`pill ${visionStatus?.validity?.torso ? "pill-live" : "pill-offline"}`}>
                Torso: {visionStatus?.validity?.torso ? "OK" : "--"}
              </span>
            </div>
            {visionTopCandidates.length > 0 ? (
              <>
                <ul className="candidate-list" aria-label="Top sign candidates">
                  {visionTopCandidates.map((cand) => (
                    <li key={cand.label} className="candidate-row">
                      <span className="candidate-label">{cand.label}</span>
                      <div className="candidate-bar-track" aria-hidden="true">
                        <div
                          className="candidate-bar-fill"
                          style={{ width: `${Math.max(2, Math.round(cand.score * 100))}%` }}
                        />
                      </div>
                      <span className="candidate-score">{Math.round(cand.score * 100)}%</span>
                    </li>
                  ))}
                </ul>
                {(() => {
                  const bgLabel = capabilities?.model_bundle?.thresholds?.background_label ?? "BACKGROUND";
                  const topPos = visionTopCandidates.find((c) => c.label !== bgLabel);
                  return (
                    <div className="btn-row">
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={!topPos}
                        onClick={() => topPos && onAddGloss(topPos.label)}
                      >
                        {topPos ? `Add Top Sign (${topPos.label})` : "Add Top Sign"}
                      </button>
                    </div>
                  );
                })()}
              </>
            ) : (
              <p className="muted-note">Hold one deliberate sign steady to add a token; release briefly before repeating.</p>
            )}
            {visionReviewSuggested && (
              <div className="banner banner-warning" role="status">
                <IconInfo />
                <div className="banner-body">
                  <strong>Ready to review?</strong>
                  <span>Pause detected. Review your tokens and press Review &amp; Draft — speech is never sent automatically.</span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Output language, voice, pace, formal options */}
      <div className="controls-grid">
        <div className="field">
          <label htmlFor="target-lang-select">Output Language</label>
          <select
            id="target-lang-select"
            className="select"
            value={targetLang}
            onChange={(e) => onTargetLangChange(e.target.value)}
          >
            {Object.entries(languages).map(([code, meta]) => (
              <option key={code} value={code}>
                {meta.label} ({code})
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="voice-select">Voice (Bulbul)</label>
          <select
            id="voice-select"
            className="select"
            value={voice}
            onChange={(e) => onVoiceChange(e.target.value)}
          >
            {voices.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="pace-select">Speech Pace</label>
          <select
            id="pace-select"
            className="select"
            value={String(pace)}
            onChange={(e) => onPaceChange(Number(e.target.value))}
          >
            <option value="0.75">0.75× (Slower)</option>
            <option value="1">1.0× (Normal)</option>
            <option value="1.25">1.25× (Faster)</option>
            <option value="1.5">1.5× (Fast)</option>
          </select>
        </div>
      </div>

      <label className="checkbox-row" htmlFor="formal-toggle">
        <input
          id="formal-toggle"
          type="checkbox"
          checked={formal}
          onChange={(e) => onFormalChange(e.target.checked)}
        />
        <span>
          Use formal translation mode (<code>sarvam-translate:v1</code>; ignored for English output)
        </span>
      </label>

      {/* Manual Gloss Chips */}
      <div>
        <div className="section-label">
          <span>Pilot Candidate Signs (manual entry)</span>
          <span className="muted-note">Recognized: {capabilities?.recognizable_labels.length ?? 0}</span>
        </div>
        <div className="chip-group" role="group" aria-label="Pilot sign tokens">
          {pilotChips.map((gloss) => (
            <button
              key={gloss}
              type="button"
              className="gloss-chip"
              onClick={() => onAddGloss(gloss)}
            >
              + {gloss.replace(/_/g, " ")}
            </button>
          ))}
        </div>
      </div>

      <div>
        <div className="section-label">
          <span>Additional Manual Vocabulary (manual-only)</span>
        </div>
        <div className="chip-group" role="group" aria-label="Additional manual sign tokens">
          {extraChips.map((gloss) => (
            <button
              key={gloss}
              type="button"
              className="gloss-chip gloss-chip-secondary"
              onClick={() => onAddGloss(gloss)}
            >
              + {gloss.replace(/_/g, " ")}
            </button>
          ))}
        </div>
        <p className="muted-note" style={{ marginTop: "0.35rem" }}>
          Manual chips are never counted as camera-recognized signs.
        </p>
      </div>

      {/* Custom token (names, numbers, room numbers) */}
      <form className="custom-token-form" onSubmit={handleCustomSubmit}>
        <label htmlFor="custom-token-input" className="sr-only">
          Add custom name, number, or word token
        </label>
        <input
          id="custom-token-input"
          type="text"
          className="input"
          placeholder="Add name or number (e.g. Aarav, 204, 2)"
          value={customToken}
          maxLength={40}
          onChange={(e) => setCustomToken(e.target.value)}
        />
        <button type="submit" className="btn">
          Add Token
        </button>
      </form>

      {/* Unified Editable Token Buffer */}
      <div>
        <div className="section-label">
          <span>Selected Message Tokens ({tokens.length})</span>
          <span className="muted-note">Rev {revision}</span>
        </div>
        <div className="token-tray" aria-live="polite">
          {tokens.length === 0 ? (
            <p className="muted-note">
              No tokens yet. Click sign chips above or add a name/number to build a request.
            </p>
          ) : (
            <ol className="token-list" aria-label="Current token sequence">
              {tokens.map((tok, idx) => (
                <li key={`${tok.event_id}-${idx}`} className="token-card">
                  <span
                    className="token-source"
                    title={tok.source === "camera" ? "From camera" : "Manual entry"}
                  >
                    {tok.source === "camera" ? "Cam" : "Man"}
                  </span>

                  {editingIndex === idx ? (
                    <span className="token-replace-box">
                      <label htmlFor={`replace-token-${idx}`} className="sr-only">
                        Replace token {tok.gloss}
                      </label>
                      <input
                        id={`replace-token-${idx}`}
                        type="text"
                        className="input"
                        style={{ minHeight: "30px", width: "120px", padding: "0.15rem 0.4rem" }}
                        value={editValue}
                        autoFocus
                        onChange={(e) => setEditValue(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            commitEdit(idx);
                          } else if (e.key === "Escape") {
                            setEditingIndex(null);
                          }
                        }}
                      />
                      <button
                        type="button"
                        className="token-action-btn"
                        onClick={() => commitEdit(idx)}
                        aria-label={`Save replacement for ${tok.gloss}`}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="token-action-btn"
                        onClick={() => setEditingIndex(null)}
                        aria-label="Cancel replace"
                      >
                        Cancel
                      </button>
                    </span>
                  ) : (
                    <>
                      <span className="token-gloss-label">{tok.gloss}</span>
                      {tok.uncertain && (
                        <>
                          <span className="pill pill-offline">Verify sign</span>
                          <button type="button" className="token-action-btn" aria-label={`Confirm camera sign ${tok.gloss}`} onClick={() => onConfirmToken(tok.event_id)}>
                            Confirm sign
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        className="token-action-btn"
                        disabled={idx === 0}
                        onClick={() => onMove(idx, idx - 1)}
                        aria-label={`Move ${tok.gloss} left`}
                        title="Move left"
                      >
                        ←
                      </button>
                      <button
                        type="button"
                        className="token-action-btn"
                        disabled={idx === tokens.length - 1}
                        onClick={() => onMove(idx, idx + 1)}
                        aria-label={`Move ${tok.gloss} right`}
                        title="Move right"
                      >
                        →
                      </button>
                      <button
                        type="button"
                        className="token-action-btn"
                        onClick={() => beginEdit(idx, tok.gloss)}
                        aria-label={`Replace ${tok.gloss}`}
                      >
                        Replace
                      </button>
                      <button
                        type="button"
                        className="token-action-btn"
                        onClick={() => onRemoveAt(idx)}
                        aria-label={`Remove ${tok.gloss}`}
                        title="Remove"
                      >
                        ×
                      </button>
                    </>
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>

      {/* Optional context */}
      <div className="field">
        <label htmlFor="context-note-input">Optional Context (e.g. "college admissions desk")</label>
        <input
          id="context-note-input"
          type="text"
          className="input"
          maxLength={200}
          placeholder="Optional short context to reduce ambiguity"
          value={contextNote}
          onChange={(e) => onContextNoteChange(e.target.value)}
        />
      </div>

      {/* Main Student Actions */}
      {tokens.some((token) => token.uncertain) && <p role="status" className="muted-note">Confirm, replace or remove each unverified camera sign before drafting.</p>}
      <div className="btn-row">
        <button
          type="button"
          className="btn btn-primary"
          disabled={!canDraft}
          onClick={onRequestDraft}
        >
          {draftLoading ? <IconSpinner /> : <IconCheck />}
          {draftLoading ? "Building Draft…" : "Review & Draft"}
        </button>

        <button
          type="button"
          className="btn"
          disabled={tokens.length === 0}
          onClick={onUndo}
        >
          <IconUndo />
          Undo
        </button>

        <button
          type="button"
          className="btn btn-danger"
          disabled={tokens.length === 0 && !draft}
          onClick={handleClearClick}
        >
          <IconTrash />
          Clear
        </button>
      </div>

      {/* Confirmation prompt before clearing a draft or multiple tokens */}
      {confirmClear && (
        <div className="banner banner-warning" role="alertdialog" aria-label="Confirm clear message">
          <IconWarning />
          <div className="banner-body">
            <strong>Clear all tokens and discard the current draft?</strong>
            <span>This removes your selected signs and resets the draft preview.</span>
            <div className="btn-row" style={{ marginTop: "0.35rem" }}>
              <button
                type="button"
                className="btn btn-danger-solid btn-sm"
                onClick={() => {
                  onClearAll();
                  setConfirmClear(false);
                }}
              >
                Confirm Clear
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setConfirmClear(false)}
              >
                Keep Editing
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Honest Error Card */}
      {error && (
        <div className="banner banner-error" role="alert">
          <IconWarning />
          <div className="banner-body">
            <strong>{error.message}</strong>
            <span>Recovery: {error.recovery}</span>
            <span className="muted-note">Your tokens and any existing text remain preserved.</span>
          </div>
        </div>
      )}

      {/* Draft Review & Human Confirmation Gate */}
      {draft && (
        <div
          className={`draft-card ${draftStale ? "draft-card-stale" : ""}`}
          aria-live="polite"
          aria-label="Draft review"
        >
          <div className="draft-meta">
            <span>
              <strong>Draft Rev {draft.revision}</strong> · Glosses:{" "}
              {draft.glosses.join(" + ")}
            </span>
            <span>
              Mode: <strong>{draft.mode}</strong>
              {draft.cache_hit ? " · Cache hit" : " · Fresh call"}
            </span>
          </div>

          {draftStale && (
            <div className="banner banner-warning" role="alert">
              <IconWarning />
              <div className="banner-body">
                <strong>Draft outdated — speech playback is locked.</strong>
                <span>
                  Tokens or target language changed after this draft was created. Click{" "}
                  <strong>Review & Draft</strong> to generate an updated draft before speaking.
                </span>
              </div>
            </div>
          )}

          <div className="field">
            <label htmlFor="source-edit-input">Correct English meaning</label>
            <textarea
              id="source-edit-input"
              className="textarea"
              value={sourceEdit}
              maxLength={500}
              disabled={draftStale || draftLoading || containsUnknown}
              onChange={(e) => onSourceEditChange(e.target.value)}
            />
            {sourceEdit.trim() !== draft.source_sentence.trim() && (
              <p className="muted-note">Previous draft: {draft.source_sentence}</p>
            )}
          </div>
          <div className="field">
            <label htmlFor="override-text-input">
              Correct target-language text ({languages[draft.target_lang]?.label || draft.target_lang})
            </label>
            <textarea
              id="override-text-input"
              className="textarea indic-text"
              value={overrideText}
              maxLength={500}
              disabled={draftStale || draftLoading || containsUnknown || draft.target_lang === "en-IN"}
              onChange={(e) => onOverrideTextChange(e.target.value)}
            />
            {overrideText.trim() !== draft.translated_text.trim() && (
              <p className="muted-note indic-text">Previous translation: {draft.translated_text}</p>
            )}
          </div>

          {draft.warnings.length > 0 && (
            <div className="banner banner-warning" role="status">
              <IconWarning />
              <div className="banner-body">
                <strong>Please check before confirming:</strong>
                <ul className="warning-list">
                  {draft.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {draft.prism_review && draft.prism_review.status !== "disabled" && (
            <div className="banner banner-info" role="status" aria-label="Prism advisory verification">
              <IconInfo />
              <div className="banner-body">
                <strong>
                  Prism advisory check ({draft.prism_review.model}):{" "}
                  {draft.prism_review.status === "ok"
                    ? "no mismatch flagged"
                    : draft.prism_review.status === "needs_review"
                    ? "needs manual review"
                    : "unavailable"}
                </strong>
                <span>
                  Advisory only — deterministic checks and human review remain authoritative.
                  {draft.prism_review.intent ? ` Intent: ${draft.prism_review.intent}.` : ""}
                  {typeof draft.prism_review.confidence === "number"
                    ? ` Confidence: ${Math.round(draft.prism_review.confidence * 100)}%.`
                    : ""}
                </span>
              </div>
            </div>
          )}

          {draft.unsupported_concepts.length > 0 && (
            <div className="banner banner-info" role="status">
              <IconInfo />
              <div className="banner-body">
                <strong>Unsupported concepts noted:</strong>{" "}
                {draft.unsupported_concepts.join(", ")}
              </div>
            </div>
          )}

          {draft.manually_reviewed && !needsMeaningReview && !draftStale && (
            <p className="muted-note" role="status">Meaning saved after your review. Confirm and speak when ready.</p>
          )}
          {needsMeaningReview && !containsUnknown && !draftStale && (
            <div className="banner banner-warning" role="status">
              <IconWarning />
              <div className="banner-body">
                <strong>Speech locked until meaning is reviewed.</strong>
                <span>Resolve the warnings and check both languages. If you are unsure, clarify the tokens or context and draft again; ask a fluent speaker for help if needed.</span>
                <label>
                  <input type="checkbox" checked={meaningConfirmed}
                    disabled={draftLoading}
                    onChange={(e) => onMeaningConfirmedChange(e.target.checked)} />
                  {" "}I have corrected or clarified the message and verified that both texts express my intended meaning.
                </label>
                <button type="button" className="btn" onClick={onSaveMeaning}
                  disabled={!meaningConfirmed || !sourceEdit.trim() || !overrideText.trim() || draftLoading}>
                  Save reviewed message
                </button>
              </div>
            </div>
          )}
          {containsUnknown && (
            <p className="muted-note" role="status">Speech locked: replace or remove UNKNOWN and generate a fresh draft.</p>
          )}
          <p className="muted-note">
            Nothing plays automatically. Confirm this message to play speech aloud, or show the text on screen.
          </p>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-confirm"
              disabled={!canSpeak}
              onClick={onConfirmAndSpeak}
            >
              {speakLoading ? <IconSpinner /> : <IconSpeaker />}
              {speakLoading ? "Synthesizing Speech…" : "Confirm & Speak"}
            </button>

            <button
              type="button"
              className="btn"
              disabled={!hasReplayAudio || playbackState === "playing" || needsMeaningReview || draftStale || draftLoading}
              onClick={onReplay}
            >
              <IconReplay />
              {playbackState === "playing" ? "Playing…" : "Replay Audio"}
            </button>

            <button type="button" className="btn" onClick={onOpenFullText} disabled={needsMeaningReview || containsUnknown || draftStale || draftLoading}>
              <IconExpand />
              Show Text
            </button>
          </div>

          {/* Explicit text + icon playback status (never audio/color alone) */}
          <div aria-live="polite" className="muted-note">
            {playbackState === "playing" && (
              <span>
                <strong>Audio status:</strong> Playing confirmed speech now ({voice}, {pace}×).
              </span>
            )}
            {playbackState === "ready" && (
              <span>
                <strong>Audio status:</strong> Confirmed audio ready to replay ({voice}, {pace}×).
              </span>
            )}
            {playbackState === "error" && playbackError && (
              <div className="banner banner-error" role="alert" style={{ marginTop: "0.4rem" }}>
                <IconWarning />
                <div className="banner-body">
                  <strong>Audio playback unavailable</strong>
                  <span>{playbackError}</span>
                  <span>Your translated text above remains readable. Use "Show Text" to display it directly.</span>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
};
