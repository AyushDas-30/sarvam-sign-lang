import React, { useState } from "react";
import type {
  ActiveMode,
  CapabilitiesResponse,
  DraftResponse,
  TokenItem,
  VisionStatusMessage,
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
  visionRunning: boolean;
  visionPreviewUrl: string | null;
  visionError: string | null;
  visionSuggestReview: boolean;
  visionAcceptedFlash: string | null;
  visionMinConfidence: number;
  wsConnectionState: "connecting" | "connected" | "closed" | "unavailable";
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
  onMove: (from: number, to: number) => void;
  onClearAll: () => void;
  onTargetLangChange: (lang: string) => void;
  onVoiceChange: (voice: string) => void;
  onPaceChange: (pace: number) => void;
  onFormalChange: (formal: boolean) => void;
  onContextNoteChange: (note: string) => void;
  onRequestDraft: () => void;
  onOverrideTextChange: (text: string) => void;
  onConfirmAndSpeak: () => void;
  onReplay: () => void;
  onOpenFullText: () => void;
  onRetryVision: () => void;
  onStartVision: () => void;
  onStopVision: () => void;
  onVisionMinConfidenceChange: (value: number) => void;
}

export const StudentPanel: React.FC<StudentPanelProps> = ({
  capabilities,
  activeMode,
  visionStatus,
  visionRunning,
  visionPreviewUrl,
  visionError,
  visionSuggestReview,
  visionAcceptedFlash,
  visionMinConfidence,
  wsConnectionState,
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
  onMove,
  onClearAll,
  onTargetLangChange,
  onVoiceChange,
  onPaceChange,
  onFormalChange,
  onContextNoteChange,
  onRequestDraft,
  onOverrideTextChange,
  onConfirmAndSpeak,
  onReplay,
  onOpenFullText,
  onRetryVision,
  onStartVision,
  onStopVision,
  onVisionMinConfidenceChange,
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
      voices: ["shubh", "priya"],
    },
    "hi-IN": {
      label: "Hindi",
      text_translation: true,
      input_speech: true,
      output_speech: true,
      tested_live: false,
      voices: ["shubh", "priya", "kavya"],
    },
    "en-IN": {
      label: "English (India)",
      text_translation: true,
      input_speech: true,
      output_speech: true,
      tested_live: false,
      voices: ["shubh", "priya", "rahul"],
    },
  };

  const langInfo = languages[targetLang];
  const voices = langInfo?.voices ?? ["shubh"];
  const cameraAvailable = Boolean(capabilities?.camera_recognition_available);
  const cameraReason =
    visionStatus?.reason ||
    capabilities?.camera_status_reason ||
    "Camera recognition model is not installed yet (Phases 3–5). Manual sign selection is active.";

  const canDraft =
    tokens.length > 0 &&
    !draftLoading &&
    activeMode !== "offline_demo" &&
    activeMode !== "unreachable";

  const canSpeak =
    Boolean(draft) &&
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

      {/* Compact 1-2-3 Step Progress Indicator */}
      <ol className="step-strip" aria-label="Message flow steps">
        <li className={`step-item ${tokens.length > 0 ? "step-done" : "step-active"}`}>
          <span className="step-num">1</span> Sign / Select
        </li>
        <li
          className={`step-item ${
            draft && !draftStale ? "step-done" : tokens.length > 0 ? "step-active" : ""
          }`}
        >
          <span className="step-num">2</span> Review Draft
        </li>
        <li
          className={`step-item ${
            playbackState === "playing" || playbackState === "ready"
              ? "step-done"
              : draft && !draftStale
                ? "step-active"
                : ""
          }`}
        >
          <span className="step-num">3</span> Confirm &amp; Speak
        </li>
      </ol>

      {/* Camera Status, Live Recognition Controls & Framing Hint */}
      <div className={`banner ${cameraAvailable ? "banner-success" : "banner-info"}`} role="status">
        {cameraAvailable ? <IconCheck /> : <IconCameraOff />}
        <div className="banner-body" style={{ width: "100%" }}>
          <strong>
            {cameraAvailable
              ? `Local camera recognition ready (${capabilities?.recognizable_labels.length ?? 0} trained signs)`
              : "Camera recognition unavailable — Manual selection active"}
          </strong>
          {!cameraAvailable && <span>{cameraReason}</span>}
          {cameraAvailable && (
            <span>
              Trained signs:{" "}
              <strong>{capabilities?.recognizable_labels.join(", ")}</strong>
              {capabilities?.model_bundle?.bundle_version
                ? ` · bundle ${capabilities.model_bundle.bundle_version}`
                : ""}
              {capabilities?.model_bundle && !capabilities.model_bundle.unseen_signer_eval_available
                ? " (single-signer pilot)"
                : ""}
            </span>
          )}
          <span className="muted-note">
            Vision link: <strong>{wsConnectionState}</strong> · Framing: keep both hands and shoulders centered (frames stay on this device).
            {wsConnectionState !== "connected" && (
              <>
                {" "}
                <button type="button" className="btn btn-sm" onClick={onRetryVision}>
                  Reconnect camera status
                </button>
              </>
            )}
          </span>

          {cameraAvailable && (
            <div className="vision-controls">
              <div className="btn-row">
                {!visionRunning ? (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={wsConnectionState !== "connected"}
                    onClick={onStartVision}
                  >
                    Start Camera Recognition
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={onStopVision}
                  >
                    Stop Camera
                  </button>
                )}
                <label htmlFor="vision-conf-slider" className="muted-note" style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}>
                  Min confidence: <strong>{Math.round(visionMinConfidence * 100)}%</strong>
                  <input
                    id="vision-conf-slider"
                    type="range"
                    min={0.25}
                    max={0.9}
                    step={0.05}
                    value={visionMinConfidence}
                    onChange={(e) => onVisionMinConfidenceChange(Number(e.target.value))}
                  />
                </label>
              </div>
              {visionError && (
                <div className="banner banner-error" role="alert" style={{ marginTop: "0.4rem" }}>
                  <IconWarning />
                  <div className="banner-body">
                    <span>{visionError}</span>
                    <span className="muted-note">Manual sign selection below remains active.</span>
                  </div>
                </div>
              )}
              {visionRunning && (
                <div className="vision-live-grid">
                  <div className="vision-preview-box">
                    {visionPreviewUrl ? (
                      <>
                        <img
                          src={visionPreviewUrl}
                          alt="Local mirrored webcam preview (never uploaded)"
                          className="vision-preview-img"
                        />
                        <div className="vision-framing-guide" aria-hidden="true">
                          <span className="vision-framing-label">Shoulders &amp; hands</span>
                        </div>
                      </>
                    ) : (
                      <span className="muted-note">Opening webcam…</span>
                    )}
                    {visionAcceptedFlash && (
                      <div className="vision-accepted-toast" role="status" aria-live="polite">
                        Added: {visionAcceptedFlash} ✓
                      </div>
                    )}
                  </div>
                  <div className="vision-telemetry">
                    <div className="vision-badges">
                      <span
                        className={`pill ${
                          visionStatus?.state === "Candidate"
                            ? "pill-mock vision-pulse"
                            : visionStatus?.state === "Accepted"
                              ? "pill-live"
                              : "pill-privacy"
                        }`}
                      >
                        State: {visionStatus?.state ?? "Idle"}
                        {visionStatus?.state === "Candidate" ? " (holding…)" : ""}
                      </span>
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

                    <div className="vision-top3" aria-label="Live top-3 predictions">
                      {(visionStatus?.top3 ?? []).length === 0 ? (
                        <span className="muted-note">Show your signing hand(s) and shoulders to start predicting…</span>
                      ) : (
                        (visionStatus?.top3 ?? []).map((item) => {
                          const pct = Math.round(item.score * 100);
                          return (
                            <div key={item.label} className="vision-bar-row">
                              <span className="vision-bar-label">{item.label}</span>
                              <div className="vision-bar-track" aria-hidden="true">
                                <div className="vision-bar-fill" style={{ width: `${pct}%` }} />
                              </div>
                              <span className="vision-bar-pct">{pct}%</span>
                            </div>
                          );
                        })
                      )}
                    </div>

                    <div className="btn-row">
                      {(() => {
                        const topPos = (visionStatus?.top3 ?? []).find((p) => p.label !== "BACKGROUND");
                        return (
                          <button
                            type="button"
                            className="btn btn-sm"
                            disabled={!topPos}
                            onClick={() => topPos && onAddGloss(topPos.label)}
                          >
                            {topPos ? `Add Top Sign (${topPos.label})` : "Add Top Sign"}
                          </button>
                        );
                      })()}
                      <span className="muted-note">
                        {visionStatus?.fps ?? 0} FPS · ext {visionStatus?.latency_ms?.extract ?? 0}ms · inf{" "}
                        {visionStatus?.latency_ms?.infer ?? 0}ms
                      </span>
                    </div>

                    {visionSuggestReview && canDraft && (
                      <div className="banner banner-warning" role="status">
                        <IconInfo />
                        <div className="banner-body">
                          <span>Pause detected — review your tokens before speaking (never auto-speaks).</span>
                          <button type="button" className="btn btn-sm btn-primary" onClick={onRequestDraft}>
                            Review &amp; Draft
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Output language, voice, pace (compact row) */}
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

      {/* Unified Editable Token Buffer (kept right under camera & selectors) */}
      <div>
        <div className="section-label">
          <span>Selected Message Tokens ({tokens.length})</span>
          <span className="muted-note">Rev {revision}</span>
        </div>
        <div className="token-tray" aria-live="polite">
          {tokens.length === 0 ? (
            <p className="muted-note">
              No tokens yet. Sign on camera or click manual sign chips below to build a request.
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

      {/* Main Student Actions */}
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

      {/* Collapsible optional context & formal mode */}
      <details className="compact-details">
        <summary className="compact-summary">More options (context &amp; formal translation)</summary>
        <div className="compact-details-body">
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
        </div>
      </details>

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

          <div>
            <p className="muted-note">Proposed English sentence:</p>
            <p className="draft-english">{draft.source_sentence}</p>
          </div>

          <div>
            <p className="muted-note">
              Target output ({languages[draft.target_lang]?.label || draft.target_lang}):
            </p>
            <p className="draft-translated indic-text">{overrideText || draft.translated_text}</p>
          </div>

          <div className="field">
            <label htmlFor="override-text-input">
              Edit text before speaking (optional — overrides spoken text only)
            </label>
            <textarea
              id="override-text-input"
              className="textarea indic-text"
              value={overrideText}
              maxLength={500}
              onChange={(e) => onOverrideTextChange(e.target.value)}
            />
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

          {draft.unsupported_concepts.length > 0 && (
            <div className="banner banner-info" role="status">
              <IconInfo />
              <div className="banner-body">
                <strong>Unsupported concepts noted:</strong>{" "}
                {draft.unsupported_concepts.join(", ")}
              </div>
            </div>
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
              disabled={!hasReplayAudio || playbackState === "playing"}
              onClick={onReplay}
            >
              <IconReplay />
              {playbackState === "playing" ? "Playing…" : "Replay Audio"}
            </button>

            <button type="button" className="btn" onClick={onOpenFullText}>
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
