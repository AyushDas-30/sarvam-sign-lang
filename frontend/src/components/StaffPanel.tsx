import React, { useEffect, useRef, useState } from "react";
import { buildSignClipUrl } from "../lib/api";
import {
  convertAudioFileToWav,
  describeMicError,
  generateMockTestWav,
  startMicWavRecording,
  type AudioRecorderController,
  type WavEncodeResult,
} from "../lib/audio";
import type {
  ActiveMode,
  ConceptLookupResponse,
  DictateResponse,
  STTResponse,
} from "../types/api";
import {
  IconCheck,
  IconInfo,
  IconMic,
  IconReplay,
  IconShield,
  IconSpinner,
  IconStop,
  IconTrash,
  IconUpload,
  IconWarning,
} from "./Icons";

export interface StaffErrorState {
  message: string;
  recovery: string;
}

interface StaffPanelProps {
  apiBase: string;
  activeMode: ActiveMode | "unreachable";
  captionResult: STTResponse | null;
  dictateResult?: DictateResponse | null;
  dictateEnabled?: boolean;
  dictateLoading?: boolean;
  manualCaptionText: string | null;
  conceptsResult: ConceptLookupResponse | null;
  captionLoading: boolean;
  conceptsLoading: boolean;
  error: StaffErrorState | null;
  onSubmitAudioWav: (wav: WavEncodeResult, filename: string, sourceHint: string, sttMode: string) => void;
  onSubmitDictateWav?: (wav: WavEncodeResult, filename: string, sourceHint: string, mode: string, consent: boolean) => void;
  onAcceptDictateText?: (text: string, sourceHint: string) => void;
  onDismissDictate?: () => void;
  onManualCaptionSubmit: (text: string, sourceHint: string) => void;
  onClearCaption: () => void;
  onMicError: (err: StaffErrorState) => void;
}

export const StaffPanel: React.FC<StaffPanelProps> = ({
  apiBase,
  activeMode,
  captionResult,
  dictateResult = null,
  dictateEnabled = false,
  dictateLoading = false,
  manualCaptionText,
  conceptsResult,
  captionLoading,
  conceptsLoading,
  error,
  onSubmitAudioWav,
  onSubmitDictateWav,
  onAcceptDictateText,
  onDismissDictate,
  onManualCaptionSubmit,
  onClearCaption,
  onMicError,
}) => {
  const [micConsent, setMicConsent] = useState(false);
  const [sourceHint, setSourceHint] = useState("od-IN");
  const [sttMode, setSttMode] = useState("transcribe");
  const [useDictate, setUseDictate] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [typedReply, setTypedReply] = useState("");
  const [replayingClipId, setReplayingClipId] = useState<string | null>(null);

  const recorderRef = useRef<AudioRecorderController | null>(null);
  const consentRef = useRef(false);
  const consentGenerationRef = useRef(0);
  const mountedRef = useRef(true);
  const startPendingRef = useRef(false);
  const timerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const videoRefs = useRef<Record<string, HTMLVideoElement | null>>({});

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      recorderRef.current?.cancel();
      if (timerRef.current !== null) window.clearInterval(timerRef.current);
    };
  }, []);

  const stopTimer = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const dispatchWav = (wav: WavEncodeResult, filename: string, generation = consentGenerationRef.current) => {
    if (generation !== consentGenerationRef.current || (activeMode === "live" && !consentRef.current)) return;
    if (dictateEnabled && useDictate && onSubmitDictateWav) {
      onSubmitDictateWav(wav, filename, sourceHint, sttMode === "codemix" ? "codemix" : "transcribe", consentRef.current);
    } else {
      onSubmitAudioWav(wav, filename, sourceHint, sttMode);
    }
  };

  const handleStartRecording = async () => {
    if (!micConsent || recording || captionLoading || dictateLoading || startPendingRef.current) return;
    startPendingRef.current = true;
    const generation = consentGenerationRef.current;
    setRecordSeconds(0);
    setLevel(0);
    try {
      const controller = await startMicWavRecording({
        onLevel: (v) => setLevel(v),
        onAutoStop: (wav) => {
          if (!mountedRef.current || generation !== consentGenerationRef.current) return;
          stopTimer();
          setRecording(false);
          setLevel(0);
          recorderRef.current = null;
          dispatchWav(wav, "reply.wav", generation);
        },
      });
      if (!mountedRef.current || generation !== consentGenerationRef.current || !consentRef.current) { controller.cancel(); return; }
      recorderRef.current = controller;
      setRecording(true);
      timerRef.current = window.setInterval(() => {
        setRecordSeconds((s) => s + 1);
      }, 1000);
    } catch (err) {
      stopTimer();
      setRecording(false);
      setLevel(0);
      const described = describeMicError(err);
      if (mountedRef.current) onMicError({ message: described.title, recovery: described.recovery });
    } finally {
      startPendingRef.current = false;
    }
  };

  const handleStopRecording = async () => {
    if (!recorderRef.current) return;
    const ctrl = recorderRef.current;
    const generation = consentGenerationRef.current;
    recorderRef.current = null;
    stopTimer();
    setRecording(false);
    setLevel(0);
    const wav = await ctrl.stop();
    if (mountedRef.current) dispatchWav(wav, "reply.wav", generation);
  };

  const handleCancelRecording = () => {
    consentGenerationRef.current += 1;
    recorderRef.current?.cancel();
    recorderRef.current = null;
    stopTimer();
    setRecording(false);
    setLevel(0);
  };

  const updateMicConsent = (checked: boolean) => {
    consentRef.current = checked;
    setMicConsent(checked);
    if (!checked) handleCancelRecording();
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (activeMode === "live" && !micConsent) {
      onMicError({message: "Consent is required before uploading speech audio.", recovery: "Confirm the current speech processor before uploading a recording."});
      return;
    }
    const generation = consentGenerationRef.current;
    try {
      const wav = await convertAudioFileToWav(file);
      const safeName = file.name.toLowerCase().endsWith(".wav") ? file.name : `${file.name}.wav`;
      if (mountedRef.current) dispatchWav(wav, safeName, generation);
    } catch (err) {
      onMicError({
        message: err instanceof Error ? err.message : "Could not read audio file.",
        recovery: "Upload a valid mono PCM WAV file (renaming WebM does not convert it) or type the reply below.",
      });
    }
  };

  const handleMockAudioClick = () => {
    const wav = generateMockTestWav(0.6, 440);
    dispatchWav(wav, "mock-reply.wav");
  };

  const handleTypedSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = typedReply.trim();
    if (!cleaned) return;
    onManualCaptionSubmit(cleaned, sourceHint);
    setTypedReply("");
  };

  const handleReplayClip = (clipId: string) => {
    const video = videoRefs.current[clipId];
    if (!video) return;
    setReplayingClipId(clipId);
    video.currentTime = 0;
    void video.play().catch(() => {
      setReplayingClipId(null);
    });
  };

  const activeCaption = captionResult?.transcript || manualCaptionText;
  const backendAvailable = activeMode !== "offline_demo" && activeMode !== "unreachable";

  return (
    <section className="panel" aria-labelledby="staff-panel-title">
      <div className="panel-header">
        <h2 id="staff-panel-title" className="panel-title">
          2. Staff Reply & Captions
        </h2>
        <span className="panel-role">Speech → Caption + Clips</span>
      </div>

      {/* Explicit Privacy & Consent Notice */}
      <div className="banner banner-info" role="note">
        <IconShield />
        <div className="banner-body">
          <strong>Privacy notice before recording</strong>
          <span>
            Spoken replies are converted to mono WAV locally and sent to {dictateEnabled && useDictate ? "Sarvam Dictate" : "Sarvam Saaras"} for
            transcription in live mode. Local audio is not retained by default; provider retention may differ.
          </span>
        </div>
      </div>

      <label className="checkbox-row" htmlFor="mic-consent-checkbox">
        <input
          id="mic-consent-checkbox"
          type="checkbox"
          checked={micConsent}
          onChange={(e) => updateMicConsent(e.target.checked)}
        />
        <span>I understand speech audio is sent to {dictateEnabled && useDictate ? "Sarvam Dictate for transcription and polishing" : "Saaras for captions"} in live mode and consent to record.</span>
      </label>

      {dictateEnabled && (
        <label className="checkbox-row" htmlFor="use-dictate-toggle">
          <input
            id="use-dictate-toggle"
            type="checkbox"
            checked={useDictate}
            disabled={recording || captionLoading || dictateLoading}
            onChange={(e) => { setUseDictate(e.target.checked); updateMicConsent(false); onDismissDictate?.(); }}
          />
          <span>
            Use Dictate polishing (returns <strong>raw</strong> and <strong>polished</strong> text side by side for review)
          </span>
        </label>
      )}

      {/* STT Language Hint & Mode */}
      <div className="controls-grid">
        <div className="field">
          <label htmlFor="stt-source-hint">Spoken Language Hint</label>
          <select
            id="stt-source-hint"
            className="select"
            value={sourceHint}
            disabled={recording || captionLoading || dictateLoading}
            onChange={(e) => { setSourceHint(e.target.value); onDismissDictate?.(); }}
          >
            <option value="od-IN">Odia (od-IN)</option>
            <option value="hi-IN">Hindi (hi-IN)</option>
            <option value="en-IN">English (en-IN)</option>
            <option value="auto">Auto-detect</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="stt-mode-select">Caption Mode (Saaras)</label>
          <select
            id="stt-mode-select"
            className="select"
            value={sttMode}
            onChange={(e) => setSttMode(e.target.value)}
          >
            <option value="transcribe">Transcribe (default)</option>
            <option value="translate">Translate to English</option>
            <option value="codemix">Code-mix</option>
            <option value="verbatim">Verbatim</option>
            <option value="translit">Transliterate</option>
          </select>
        </div>
      </div>

      {/* Push-to-Talk & Upload controls */}
      <div className="btn-row">
        {!recording ? (
          <button
            type="button"
            className="btn btn-primary"
            disabled={!micConsent || captionLoading || dictateLoading || !backendAvailable}
            onClick={handleStartRecording}
          >
            {captionLoading ? <IconSpinner /> : <IconMic />}
            {captionLoading ? "Transcribing…" : "Push to Talk (Record)"}
          </button>
        ) : (
          <>
            <button
              type="button"
              className="btn btn-danger-solid"
              onClick={handleStopRecording}
            >
              <IconStop />
              Stop & Transcribe (0:{String(recordSeconds).padStart(2, "0")})
            </button>
            <button type="button" className="btn" onClick={handleCancelRecording}>
              Cancel
            </button>
          </>
        )}

        <input
          ref={fileInputRef}
          type="file"
          accept="audio/*"
          className="sr-only"
          aria-label="Upload audio reply file"
          onChange={handleFileChange}
        />
        <button
          type="button"
          className="btn"
          disabled={recording || captionLoading || dictateLoading || !backendAvailable || (activeMode === "live" && !micConsent)}
          onClick={() => fileInputRef.current?.click()}
        >
          <IconUpload />
          Upload Audio
        </button>

        {activeMode === "mock" && (
          <button
            type="button"
            className="btn btn-sm"
            disabled={recording || captionLoading || dictateLoading}
            onClick={handleMockAudioClick}
            title="Generates a synthetic 440Hz WAV tone strictly for testing mock Saaras flow without a mic."
          >
            Test mock audio
          </button>
        )}
      </div>

      {/* Live Recording Status Indicator (icon + text + level meter) */}
      {recording && (
        <div className="banner banner-error" role="status" aria-live="polite">
          <IconMic />
          <div className="banner-body" style={{ width: "100%" }}>
            <strong>
              Recording active — {recordSeconds}s / 25s max. Click "Stop & Transcribe" when done.
            </strong>
            <div className="level-bar-track" aria-hidden="true">
              <div className="level-bar-fill" style={{ width: `${Math.max(4, Math.round(level * 100))}%` }} />
            </div>
          </div>
        </div>
      )}

      {/* Error Recovery Card (never invents captions) */}
      {error && (
        <div className="banner banner-error" role="alert">
          <IconWarning />
          <div className="banner-body">
            <strong>{error.message}</strong>
            <span>Recovery: {error.recovery}</span>
            <span className="muted-note">No caption was invented.</span>
          </div>
        </div>
      )}

      {/* Manual Caption Fallback (ensures exchange finishes even with no mic) */}
      <form onSubmit={handleTypedSubmit} style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
        <label htmlFor="manual-caption-input" className="section-label" style={{ marginBottom: 0 }}>
          <span>Type Reply Directly (if mic unavailable or denied)</span>
        </label>
        <div className="custom-token-form">
          <input
            id="manual-caption-input"
            type="text"
            className="input indic-text"
            placeholder="Type staff reply in Odia, Hindi, or English…"
            maxLength={1000}
            value={typedReply}
            onChange={(e) => setTypedReply(e.target.value)}
          />
          <button
            type="submit"
            className="btn"
            disabled={!typedReply.trim() || conceptsLoading}
          >
            Show Caption
          </button>
        </div>
      </form>

      {/* Persistent Full Caption Display */}
      {dictateResult && (
        <div className="caption-card" aria-live="polite" aria-label="Dictate review comparison">
          <div className="draft-meta">
            <strong>Dictate Review ({dictateResult.model})</strong>
            <span className="muted-note">
              {dictateResult.language_code} ({dictateResult.mode}) · {dictateResult.duration_seconds.toFixed(1)}s
            </span>
          </div>
          {dictateResult.degraded && (
            <div className="banner banner-warning" role="status" style={{ marginTop: "0.35rem" }}>
              <IconWarning />
              <div className="banner-body">
                <span>Polishing fell back to raw transcript ({dictateResult.degraded}).</span>
              </div>
            </div>
          )}
          <div style={{ display: "grid", gap: "0.5rem", marginTop: "0.45rem" }}>
            <div>
              <strong className="muted-note">Raw transcript (unchanged):</strong>
              <p className="indic-text">{dictateResult.raw_transcript}</p>
            </div>
            <div>
              <strong className="muted-note">Polished text (review before using):</strong>
              <p className="indic-text">{dictateResult.polished_text}</p>
            </div>
          </div>
          <div className="btn-row" style={{ marginTop: "0.55rem" }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => onAcceptDictateText?.(dictateResult.polished_text, dictateResult.language_code)}
            >
              Use Polished Reply
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onAcceptDictateText?.(dictateResult.raw_transcript, dictateResult.language_code)}
            >
              Keep Raw Transcript
            </button>
            <button type="button" className="btn btn-sm" onClick={() => onDismissDictate?.()}>
              Dismiss
            </button>
          </div>
        </div>
      )}

      <div className="caption-card" aria-live="polite" aria-label="Full caption display">
        <div className="draft-meta">
          <strong>Full Caption (shown first)</strong>
          {activeCaption && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={onClearCaption}
              aria-label="Clear caption"
            >
              <IconTrash />
              Clear Caption
            </button>
          )}
        </div>

        {activeCaption ? (
          <>
            <p className="caption-text indic-text">{activeCaption}</p>
            <p className="muted-note">
              {captionResult ? (
                <>
                  Detected language: <strong>{captionResult.detected_language}</strong> · Mode:{" "}
                  <strong>{captionResult.stt_mode}</strong> ({captionResult.mode}) · Duration:{" "}
                  <strong>{captionResult.duration_seconds.toFixed(1)}s</strong>
                </>
              ) : (
                <>Source: <strong>Typed manually by staff</strong> ({sourceHint})</>
              )}
            </p>
          </>
        ) : (
          <p className="muted-note">
            No caption yet. Captions remain visible here until the next reply or explicit Clear Caption.
          </p>
        )}
      </div>

      {/* Verified Local Sign Clips Lookup */}
      <div>
        <div className="section-label">
          <span>Verified Local Sign Clips</span>
          {conceptsLoading && (
            <span className="muted-note" style={{ display: "inline-flex", alignItems: "center", gap: "0.3rem" }}>
              <IconSpinner /> Checking manifest…
            </span>
          )}
        </div>

        {!conceptsResult ? (
          <p className="muted-note">
            After a caption appears, SignSetu looks up matching rights-cleared local clips and highlights any unsupported concepts.
          </p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.7rem" }}>
            {conceptsResult.show_caption_only && (
              <div className="banner banner-warning" role="status">
                <IconInfo />
                <div className="banner-body">
                  <strong>Showing full caption only</strong>
                  <span>
                    {conceptsResult.reason ||
                      "No verified local clips matched safely, or missing qualifiers could make isolated clips misleading."}
                  </span>
                </div>
              </div>
            )}

            {conceptsResult.clips.length > 0 ? (
              <div className="offline-grid">
                {conceptsResult.clips.map((clip) => (
                  <div key={clip.clip_id} className="clip-card">
                    <div className="section-label" style={{ marginBottom: 0 }}>
                      <span>{clip.gloss}</span>
                      <span className="muted-note">Verified clip</span>
                    </div>
                    <video
                      ref={(el) => {
                        videoRefs.current[clip.clip_id] = el;
                      }}
                      src={buildSignClipUrl(clip.clip_id, apiBase)}
                      controls
                      preload="metadata"
                      style={{ width: "100%", borderRadius: "6px", background: "#000" }}
                      onEnded={() => setReplayingClipId(null)}
                    />
                    <div className="btn-row" style={{ justifyContent: "space-between" }}>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => handleReplayClip(clip.clip_id)}
                      >
                        <IconReplay />
                        {replayingClipId === clip.clip_id ? "Playing…" : "Replay Clip"}
                      </button>
                      {clip.attribution && (
                        <span className="muted-note">{clip.attribution}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="banner banner-info" role="status">
                <IconCheck />
                <div className="banner-body">
                  <strong>0 verified sign clips displayed</strong>
                  <span>
                    No unverified or invented signs are shown. The full caption above is preserved.
                  </span>
                </div>
              </div>
            )}

            {conceptsResult.unsupported_spans.length > 0 && (
              <div>
                <p className="muted-note" style={{ marginBottom: "0.35rem" }}>
                  <strong>Unsupported concepts / words not covered by local clips:</strong>
                </p>
                <div className="chip-group">
                  {conceptsResult.unsupported_spans.map((span, idx) => (
                    <span key={`${span}-${idx}`} className="span-chip indic-text">
                      {span}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
