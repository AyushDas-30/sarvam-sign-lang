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
  STTResponse,
} from "../types/api";
import {
  IconCheck,
  IconExpand,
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
  manualCaptionText: string | null;
  conceptsResult: ConceptLookupResponse | null;
  captionLoading: boolean;
  conceptsLoading: boolean;
  error: StaffErrorState | null;
  onSubmitAudioWav: (wav: WavEncodeResult, filename: string, sourceHint: string, sttMode: string) => void;
  onManualCaptionSubmit: (text: string, sourceHint: string) => void;
  onClearCaption: () => void;
  onOpenFullCaption: () => void;
  onMicError: (err: StaffErrorState) => void;
}

export const StaffPanel: React.FC<StaffPanelProps> = ({
  apiBase,
  activeMode,
  captionResult,
  manualCaptionText,
  conceptsResult,
  captionLoading,
  conceptsLoading,
  error,
  onSubmitAudioWav,
  onManualCaptionSubmit,
  onClearCaption,
  onOpenFullCaption,
  onMicError,
}) => {
  const [micConsent, setMicConsent] = useState(false);
  const [sourceHint, setSourceHint] = useState("od-IN");
  const [sttMode, setSttMode] = useState("transcribe");
  const [recording, setRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [typedReply, setTypedReply] = useState("");
  const [replayingClipId, setReplayingClipId] = useState<string | null>(null);

  const recorderRef = useRef<AudioRecorderController | null>(null);
  const timerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const videoRefs = useRef<Record<string, HTMLVideoElement | null>>({});

  useEffect(() => {
    return () => {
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

  const handleStartRecording = async () => {
    if (!micConsent || recording || captionLoading) return;
    setRecordSeconds(0);
    setLevel(0);
    try {
      const controller = await startMicWavRecording({
        onLevel: (v) => setLevel(v),
        onAutoStop: (wav) => {
          stopTimer();
          setRecording(false);
          setLevel(0);
          recorderRef.current = null;
          onSubmitAudioWav(wav, "reply.wav", sourceHint, sttMode);
        },
      });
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
      onMicError({ message: described.title, recovery: described.recovery });
    }
  };

  const handleStopRecording = async () => {
    if (!recorderRef.current) return;
    const ctrl = recorderRef.current;
    recorderRef.current = null;
    stopTimer();
    setRecording(false);
    setLevel(0);
    const wav = await ctrl.stop();
    onSubmitAudioWav(wav, "reply.wav", sourceHint, sttMode);
  };

  const handleCancelRecording = () => {
    recorderRef.current?.cancel();
    recorderRef.current = null;
    stopTimer();
    setRecording(false);
    setLevel(0);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const wav = await convertAudioFileToWav(file);
      const safeName = file.name.toLowerCase().endsWith(".wav") ? file.name : `${file.name}.wav`;
      onSubmitAudioWav(wav, safeName, sourceHint, sttMode);
    } catch (err) {
      onMicError({
        message: err instanceof Error ? err.message : "Could not read audio file.",
        recovery: "Upload a valid mono PCM WAV file (renaming WebM does not convert it) or type the reply below.",
      });
    }
  };

  const handleMockAudioClick = () => {
    const wav = generateMockTestWav(0.6, 440);
    onSubmitAudioWav(wav, "mock-reply.wav", sourceHint, sttMode);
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
            Spoken replies are converted to mono WAV locally and sent to Sarvam Saaras for
            transcription. Audio is deleted immediately after processing and not saved.
          </span>
        </div>
      </div>

      <label className="checkbox-row" htmlFor="mic-consent-checkbox">
        <input
          id="mic-consent-checkbox"
          type="checkbox"
          checked={micConsent}
          onChange={(e) => setMicConsent(e.target.checked)}
        />
        <span>I understand speech audio is sent to Saaras for captions and consent to record.</span>
      </label>

      {/* STT Language Hint & Mode */}
      <div className="controls-grid">
        <div className="field">
          <label htmlFor="stt-source-hint">Spoken Language Hint</label>
          <select
            id="stt-source-hint"
            className="select"
            value={sourceHint}
            onChange={(e) => setSourceHint(e.target.value)}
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
            disabled={!micConsent || captionLoading || !backendAvailable}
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
          disabled={recording || captionLoading || !backendAvailable}
          onClick={() => fileInputRef.current?.click()}
        >
          <IconUpload />
          Upload Audio
        </button>

        {activeMode === "mock" && (
          <button
            type="button"
            className="btn btn-sm"
            disabled={recording || captionLoading}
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
      <div className="caption-card" aria-live="polite" aria-label="Full caption display">
        <div className="draft-meta">
          <strong>Full Caption (shown first)</strong>
          {activeCaption && (
            <div className="btn-row" style={{ gap: "0.4rem" }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={onOpenFullCaption}
                aria-label="Show caption full screen"
              >
                <IconExpand />
                Show Text
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={onClearCaption}
                aria-label="Clear caption"
              >
                <IconTrash />
                Clear Caption
              </button>
            </div>
          )}
        </div>

        {activeCaption ? (
          <>
            <p className="caption-text caption-text-lg indic-text">{activeCaption}</p>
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
