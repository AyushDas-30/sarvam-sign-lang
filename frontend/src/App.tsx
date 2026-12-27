import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DevDiagnosticsPanel } from "./components/DevDiagnosticsPanel";
import { FullTextModal } from "./components/FullTextModal";
import { IconShield, IconWarning } from "./components/Icons";
import { OfflineExamplesPanel } from "./components/OfflineExamplesPanel";
import { StaffPanel, type StaffErrorState } from "./components/StaffPanel";
import { StudentPanel, type StudentErrorState } from "./components/StudentPanel";
import {
  ApiClientError,
  buildWsUrl,
  createApiClient,
  DEFAULT_API_BASE,
  type SignSetuApiClient,
} from "./lib/api";
import { base64AudioToBlobUrl, type WavEncodeResult } from "./lib/audio";
import {
  appendToken,
  clearTokens,
  createInitialBuffer,
  moveToken,
  removeTokenAt,
  replaceTokenAt,
  setBufferTargetLang,
  setTokensFromGlosses,
  undoLastToken,
} from "./lib/buffer";
import type {
  ActiveMode,
  CapabilitiesResponse,
  ConceptLookupResponse,
  DiagnosticEvent,
  DraftResponse,
  OfflineExample,
  STTResponse,
  VisionStatusMessage,
} from "./types/api";

function makeSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `ui-${crypto.randomUUID().slice(0, 12)}`;
  }
  return `ui-${Math.random().toString(36).slice(2, 14)}`;
}

function nowTimeLabel(): string {
  return new Date().toLocaleTimeString("en-IN", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export interface AppProps {
  apiClient?: SignSetuApiClient;
  disableWebSocket?: boolean;
}

export const App: React.FC<AppProps> = ({ apiClient, disableWebSocket = false }) => {
  const client = useMemo(
    () => apiClient ?? createApiClient(DEFAULT_API_BASE),
    [apiClient],
  );

  const [sessionId, setSessionId] = useState<string>(() => makeSessionId());
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [activeMode, setActiveMode] = useState<ActiveMode | "unreachable">("mock");
  const [bootError, setBootError] = useState<string | null>(null);
  const [offlineExamples, setOfflineExamples] = useState<OfflineExample[]>([]);
  const [visionStatus, setVisionStatus] = useState<VisionStatusMessage | null>(null);
  const [visionRunning, setVisionRunning] = useState(false);
  const [visionPreviewUrl, setVisionPreviewUrl] = useState<string | null>(null);
  const [visionError, setVisionError] = useState<string | null>(null);
  const [visionSuggestReview, setVisionSuggestReview] = useState(false);
  const [visionAcceptedFlash, setVisionAcceptedFlash] = useState<string | null>(null);
  const [visionMinConfidence, setVisionMinConfidence] = useState(0.5);
  const flashTimerRef = useRef<number | null>(null);
  const [wsConnectionState, setWsConnectionState] = useState<
    "connecting" | "connected" | "closed" | "unavailable"
  >("connecting");
  const [wsRetryTick, setWsRetryTick] = useState(0);
  const wsRef = useRef<WebSocket | null>(null);
  const sessionIdRef = useRef(sessionId);
  sessionIdRef.current = sessionId;

  // Unified student token buffer & revision state
  const [buffer, setBuffer] = useState(() => createInitialBuffer("od-IN"));
  const bufferRef = useRef(buffer);
  bufferRef.current = buffer;
  const bufferRevisionRef = useRef(0);
  bufferRevisionRef.current = buffer.revision;

  const [voice, setVoice] = useState("shubh");
  const [pace, setPace] = useState(1);
  const [formal, setFormal] = useState(false);
  const [contextNote, setContextNote] = useState("");

  // Draft & confirmation-gated playback state
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [draftStale, setDraftStale] = useState(false);
  const [overrideText, setOverrideText] = useState("");
  const [draftLoading, setDraftLoading] = useState(false);
  const [speakLoading, setSpeakLoading] = useState(false);
  const [studentError, setStudentError] = useState<StudentErrorState | null>(null);
  const [playbackState, setPlaybackState] = useState<"idle" | "playing" | "ready" | "error">("idle");
  const [playbackError, setPlaybackError] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioCacheKey, setAudioCacheKey] = useState<string | null>(null);
  const [fullTextOpen, setFullTextOpen] = useState(false);
  const [fullCaptionOpen, setFullCaptionOpen] = useState(false);

  // Staff caption & clip lookup state
  const [captionResult, setCaptionResult] = useState<STTResponse | null>(null);
  const [manualCaptionText, setManualCaptionText] = useState<string | null>(null);
  const [conceptsResult, setConceptsResult] = useState<ConceptLookupResponse | null>(null);
  const [captionLoading, setCaptionLoading] = useState(false);
  const [conceptsLoading, setConceptsLoading] = useState(false);
  const [staffError, setStaffError] = useState<StaffErrorState | null>(null);

  // Safe non-content telemetry log
  const [diagnostics, setDiagnostics] = useState<DiagnosticEvent[]>([]);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  // Guards against late/stale async draft responses overwriting newer edits (T06)
  const draftSeqRef = useRef(0);
  const draftAbortRef = useRef<AbortController | null>(null);
  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  useEffect(() => {
    audioUrlRef.current = audioUrl;
  }, [audioUrl]);

  const addDiag = useCallback(
    (entry: Omit<DiagnosticEvent, "id" | "timestamp">) => {
      setDiagnostics((prev) => [
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          timestamp: nowTimeLabel(),
          ...entry,
        },
        ...prev.slice(0, 29),
      ]);
    },
    [],
  );

  const revokeAudioUrl = useCallback(() => {
    if (audioElRef.current) {
      audioElRef.current.pause();
      audioElRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    setAudioUrl(null);
    setAudioCacheKey(null);
    setPlaybackState("idle");
    setPlaybackError(null);
  }, []);

  useEffect(() => {
    return () => {
      draftAbortRef.current?.abort();
      if (flashTimerRef.current !== null) window.clearTimeout(flashTimerRef.current);
      if (audioElRef.current) audioElRef.current.pause();
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    };
  }, []);

  // Load capabilities + offline examples on mount
  const loadBackendMetadata = useCallback(async () => {
    const controller = new AbortController();
    setBootError(null);
    try {
      const { data: caps, meta } = await client.getCapabilities(controller.signal);
      setCapabilities(caps);
      setActiveMode(caps.active_mode);
      addDiag({
        operation: "GET /capabilities",
        status: "ok",
        latencyMs: meta.latencyMs,
        mode: caps.active_mode,
      });

      const defaultLang = caps.default_target_lang || "od-IN";
      setBuffer((prev) => (prev.tokens.length === 0 && prev.revision === 0 ? { ...prev, targetLang: defaultLang } : prev));
      const allowedVoices = caps.languages[defaultLang]?.voices ?? ["shubh"];
      setVoice((prev) => (allowedVoices.includes(prev) ? prev : allowedVoices[0]));
      if (caps.model_bundle?.min_confidence !== undefined) {
        setVisionMinConfidence(caps.model_bundle.min_confidence);
      }

      try {
        const { data: ex } = await client.getOfflineExamples(controller.signal);
        setOfflineExamples(ex.examples);
      } catch {
        // Offline examples remain optional if endpoint absent
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setActiveMode("unreachable");
      setBootError(
        err instanceof Error
          ? err.message
          : "Local FastAPI service is unreachable on 127.0.0.1:8000.",
      );
      addDiag({
        operation: "GET /capabilities",
        status: "error",
        latencyMs: 0,
        note: "service_unreachable",
      });
    }
  }, [client, addDiag]);

  useEffect(() => {
    void loadBackendMetadata();
  }, [loadBackendMetadata]);

  // Origin-checked WebSocket /vision live recognition & status connection
  useEffect(() => {
    if (disableWebSocket || typeof WebSocket === "undefined") {
      setWsConnectionState("unavailable");
      return;
    }
    if (activeMode === "unreachable") {
      setWsConnectionState("unavailable");
      return;
    }
    let ws: WebSocket | null = null;
    let cancelled = false;
    setWsConnectionState("connecting");
    try {
      ws = new WebSocket(buildWsUrl(client.baseUrl, "/vision"));
      wsRef.current = ws;
      ws.onopen = () => {
        if (!cancelled) setWsConnectionState("connected");
      };
      ws.onmessage = (event) => {
        if (cancelled) return;
        try {
          const parsed = JSON.parse(String(event.data)) as VisionStatusMessage;
          setVisionStatus(parsed);
          if (parsed.preview_jpeg_b64) {
            setVisionPreviewUrl(`data:image/jpeg;base64,${parsed.preview_jpeg_b64}`);
          }
          if (parsed.event === "status") {
            setVisionRunning(Boolean(parsed.running));
            if (parsed.running) setVisionError(null);
            if (!parsed.running && parsed.reason) {
              setVisionPreviewUrl(null);
            }
          } else if (parsed.event === "accepted" && parsed.label && parsed.event_id) {
            setVisionSuggestReview(false);
            const next = appendToken(bufferRef.current, parsed.label, {
              source: "camera",
              eventId: parsed.event_id,
            });
            if (next !== bufferRef.current) {
              setVisionAcceptedFlash(parsed.label);
              if (flashTimerRef.current !== null) window.clearTimeout(flashTimerRef.current);
              flashTimerRef.current = window.setTimeout(() => {
                setVisionAcceptedFlash(null);
              }, 1400);
              bufferRef.current = next;
              bufferRevisionRef.current = next.revision;
              setBuffer(next);
              // Invalidate any stale draft on camera token acceptance (same path as manual edits).
              draftSeqRef.current += 1;
              if (draftAbortRef.current) {
                draftAbortRef.current.abort();
                draftAbortRef.current = null;
              }
              setDraftLoading(false);
              setDraftStale((prev) => (draftRef.current ? true : prev));
              revokeAudioUrl();
              void client
                .editSession({
                  session_id: sessionIdRef.current,
                  glosses: next.tokens.map((t) => t.gloss),
                  target_lang: next.targetLang,
                })
                .catch(() => undefined);
            }
          } else if (parsed.event === "suggest_review") {
            setVisionSuggestReview(true);
          } else if (parsed.event === "stopped") {
            setVisionRunning(false);
            setVisionPreviewUrl(null);
          } else if (parsed.event === "error") {
            setVisionRunning(false);
            setVisionPreviewUrl(null);
            setVisionError(parsed.message || parsed.reason || "Camera recognition stopped.");
          }
        } catch {
          // Ignore malformed WS frames
        }
      };
      ws.onerror = () => {
        if (!cancelled) {
          setWsConnectionState("unavailable");
          setVisionRunning(false);
          setVisionPreviewUrl(null);
        }
      };
      ws.onclose = () => {
        if (!cancelled) {
          setWsConnectionState("closed");
          setVisionRunning(false);
          setVisionPreviewUrl(null);
        }
      };
    } catch {
      setWsConnectionState("unavailable");
    }
    return () => {
      cancelled = true;
      wsRef.current = null;
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        try {
          ws.send(JSON.stringify({ action: "stop" }));
        } catch {
          // Ignore close send failure
        }
        ws.close();
      }
    };
  }, [client, disableWebSocket, activeMode, wsRetryTick, revokeAudioUrl]);

  // Keep latest draft in a ref so WS callbacks mark drafts stale without reconnecting WS.
  const draftRef = useRef<DraftResponse | null>(null);
  draftRef.current = draft;

  // Tell live decision engine whether tokens exist (for review-only idle timeout).
  useEffect(() => {
    const ws = wsRef.current;
    if (visionRunning && ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "set_has_tokens", has_tokens: buffer.tokens.length > 0 }));
    }
  }, [visionRunning, buffer.tokens.length]);

  const handleStartVision = useCallback(() => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setVisionError("Vision WebSocket is not connected. Reconnect and try again.");
      setWsRetryTick((t) => t + 1);
      return;
    }
    setVisionError(null);
    setVisionSuggestReview(false);
    ws.send(
      JSON.stringify({
        action: "start",
        session_id: sessionId,
        camera_index: 0,
        camera_backend: "dshow",
        include_preview: true,
        min_confidence: visionMinConfidence,
      }),
    );
  }, [sessionId, visionMinConfidence]);

  const handleStopVision = useCallback(() => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "stop" }));
    }
    setVisionRunning(false);
    setVisionPreviewUrl(null);
    setVisionSuggestReview(false);
    setVisionAcceptedFlash(null);
  }, []);

  const handleVisionMinConfidenceChange = useCallback(
    (value: number) => {
      setVisionMinConfidence(value);
      const ws = wsRef.current;
      if (visionRunning && ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ action: "set_thresholds", min_confidence: value }));
      }
    },
    [visionRunning],
  );

  // Mark any active draft stale and abort in-flight draft requests on every edit/language change (T06)
  const invalidateActiveDraft = useCallback(
    (nextGlosses?: string[], nextTargetLang?: string) => {
      draftSeqRef.current += 1;
      if (draftAbortRef.current) {
        draftAbortRef.current.abort();
        draftAbortRef.current = null;
      }
      setDraftLoading(false);
      setDraftStale((prev) => (draft ? true : prev));
      setStudentError(null);
      setSessionNotice(null);
      revokeAudioUrl();

      // Best-effort sync of edit to backend session buffer so server revision advances too.
      if (activeMode !== "unreachable" && activeMode !== "offline_demo") {
        void client
          .editSession({
            session_id: sessionId,
            glosses: nextGlosses,
            target_lang: nextTargetLang,
          })
          .catch(() => undefined);
      }
    },
    [draft, revokeAudioUrl, activeMode, client, sessionId],
  );

  // Student buffer mutations (pure updates with side effects outside React state updaters)
  const applyBufferUpdate = useCallback(
    (
      next: ReturnType<typeof createInitialBuffer>,
      syncGlosses?: string[],
      syncTargetLang?: string,
    ) => {
      if (next === bufferRef.current) return;
      bufferRef.current = next;
      bufferRevisionRef.current = next.revision;
      setBuffer(next);
      invalidateActiveDraft(syncGlosses, syncTargetLang);
    },
    [invalidateActiveDraft],
  );

  const handleAddGloss = useCallback(
    (gloss: string) => {
      const next = appendToken(bufferRef.current, gloss, { source: "manual" });
      applyBufferUpdate(
        next,
        next.tokens.map((t) => t.gloss),
        next.targetLang,
      );
    },
    [applyBufferUpdate],
  );

  const handleUndo = useCallback(() => {
    const next = undoLastToken(bufferRef.current);
    applyBufferUpdate(
      next,
      next.tokens.map((t) => t.gloss),
      next.targetLang,
    );
  }, [applyBufferUpdate]);

  const handleRemoveAt = useCallback(
    (index: number) => {
      const next = removeTokenAt(bufferRef.current, index);
      applyBufferUpdate(
        next,
        next.tokens.map((t) => t.gloss),
        next.targetLang,
      );
    },
    [applyBufferUpdate],
  );

  const handleReplaceAt = useCallback(
    (index: number, nextGloss: string) => {
      const next = replaceTokenAt(bufferRef.current, index, nextGloss);
      applyBufferUpdate(
        next,
        next.tokens.map((t) => t.gloss),
        next.targetLang,
      );
    },
    [applyBufferUpdate],
  );

  const handleMove = useCallback(
    (from: number, to: number) => {
      const next = moveToken(bufferRef.current, from, to);
      applyBufferUpdate(
        next,
        next.tokens.map((t) => t.gloss),
        next.targetLang,
      );
    },
    [applyBufferUpdate],
  );

  const handleClearAll = useCallback(() => {
    draftSeqRef.current += 1;
    draftAbortRef.current?.abort();
    draftAbortRef.current = null;
    setDraftLoading(false);
    setDraft(null);
    setDraftStale(false);
    setOverrideText("");
    setStudentError(null);
    revokeAudioUrl();
    const next = clearTokens(bufferRef.current);
    bufferRef.current = next;
    bufferRevisionRef.current = next.revision;
    setBuffer(next);
    if (activeMode !== "unreachable" && activeMode !== "offline_demo") {
      void client.editSession({ session_id: sessionId, glosses: [] }).catch(() => undefined);
    }
  }, [revokeAudioUrl, activeMode, client, sessionId]);

  const handleTargetLangChange = useCallback(
    (nextLang: string) => {
      const allowedVoices = capabilities?.languages[nextLang]?.voices ?? ["shubh"];
      setVoice((prev) => (allowedVoices.includes(prev) ? prev : allowedVoices[0]));
      const next = setBufferTargetLang(bufferRef.current, nextLang);
      applyBufferUpdate(next, undefined, nextLang);
    },
    [capabilities, applyBufferUpdate],
  );

  const handleVoiceChange = useCallback(
    (nextVoice: string) => {
      setVoice(nextVoice);
      revokeAudioUrl();
    },
    [revokeAudioUrl],
  );

  const handlePaceChange = useCallback(
    (nextPace: number) => {
      setPace(nextPace);
      revokeAudioUrl();
    },
    [revokeAudioUrl],
  );

  // Forward Turn: Request Draft
  const handleRequestDraft = useCallback(async () => {
    if (buffer.tokens.length === 0) return;
    if (activeMode === "offline_demo" || activeMode === "unreachable") {
      setStudentError({
        message: "Live/mock drafting is unavailable in the current mode.",
        recovery: "Inspect the labeled Offline Examples below or start the local backend.",
      });
      return;
    }

    const requestSeq = draftSeqRef.current + 1;
    draftSeqRef.current = requestSeq;
    const requestedRevision = buffer.revision;
    const glosses = buffer.tokens.map((t) => t.gloss);

    draftAbortRef.current?.abort();
    const controller = new AbortController();
    draftAbortRef.current = controller;

    setDraftLoading(true);
    setStudentError(null);
    revokeAudioUrl();

    try {
      const { data, meta } = await client.createDraft(
        {
          session_id: sessionId,
          glosses,
          target_lang: buffer.targetLang,
          context: contextNote.trim() || undefined,
          formal,
        },
        controller.signal,
      );

      // Ignore stale responses if the user edited tokens or switched language mid-flight (T06).
      if (requestSeq !== draftSeqRef.current || bufferRevisionRef.current !== requestedRevision) {
        addDiag({
          operation: "POST /draft",
          status: "stale_ignored",
          latencyMs: meta.latencyMs,
          mode: data.mode,
          note: `reqRev=${requestedRevision}`,
        });
        return;
      }

      setDraft(data);
      setDraftStale(false);
      setOverrideText(data.translated_text);
      addDiag({
        operation: "POST /draft",
        status: "ok",
        latencyMs: meta.latencyMs,
        cacheHit: data.cache_hit,
        mode: data.mode,
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        addDiag({
          operation: "POST /draft",
          status: "stale_ignored",
          latencyMs: 0,
          note: "aborted_on_edit",
        });
        return;
      }
      if (requestSeq !== draftSeqRef.current) return;
      if (err instanceof ApiClientError) {
        setStudentError({
          message: err.message,
          recovery: err.recoveryAction,
          code: err.code,
        });
        addDiag({
          operation: "POST /draft",
          status: "error",
          latencyMs: 0,
          note: err.code,
        });
      } else {
        setStudentError({
          message: "Unexpected error while requesting draft.",
          recovery: "Keep your tokens and retry manually.",
        });
      }
    } finally {
      if (requestSeq === draftSeqRef.current) {
        setDraftLoading(false);
      }
    }
  }, [
    buffer.tokens,
    buffer.revision,
    buffer.targetLang,
    activeMode,
    revokeAudioUrl,
    client,
    sessionId,
    contextNote,
    formal,
    addDiag,
  ]);

  const playAudioUrl = useCallback(async (url: string) => {
    try {
      if (audioElRef.current) {
        audioElRef.current.pause();
      }
      const audio = new Audio(url);
      audioElRef.current = audio;
      audio.onended = () => setPlaybackState("ready");
      audio.onerror = () => {
        setPlaybackState("error");
        setPlaybackError("Browser could not play the returned WAV audio.");
      };
      setPlaybackState("playing");
      setPlaybackError(null);
      await audio.play();
    } catch {
      setPlaybackState("ready");
      setPlaybackError(
        "Auto-playback was blocked by browser audio settings. Press Replay Audio or use Show Text.",
      );
    }
  }, []);

  // Explicit Confirm & Speak
  const handleConfirmAndSpeak = useCallback(async () => {
    if (!draft || draftStale) return;
    const textToSpeak = overrideText.trim() || draft.translated_text;
    const localKey = `${sessionId}|${draft.draft_id}|${draft.revision}|${textToSpeak}|${voice}|${pace}`;

    if (audioUrl && audioCacheKey === localKey) {
      await playAudioUrl(audioUrl);
      return;
    }

    setSpeakLoading(true);
    setStudentError(null);
    setPlaybackError(null);
    try {
      const { data, meta } = await client.speakDraft({
        session_id: sessionId,
        draft_id: draft.draft_id,
        revision: draft.revision,
        confirmed: true,
        override_text: overrideText.trim() || undefined,
        voice,
        pace,
      });

      addDiag({
        operation: "POST /speak",
        status: "ok",
        latencyMs: meta.latencyMs,
        cacheHit: data.cache_hit,
        mode: data.mode,
      });

      const url = base64AudioToBlobUrl(data.audio_base64, data.mime_type || "audio/wav");
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = url;
      setAudioUrl(url);
      setAudioCacheKey(localKey);
      await playAudioUrl(url);
    } catch (err) {
      setPlaybackState("error");
      if (err instanceof ApiClientError) {
        setPlaybackError(err.message);
        setStudentError({
          message: err.message,
          recovery: err.recoveryAction,
          code: err.code,
        });
        addDiag({
          operation: "POST /speak",
          status: "error",
          latencyMs: 0,
          note: err.code,
        });
      } else {
        setPlaybackError("Speech synthesis failed. Your text remains readable.");
      }
    } finally {
      setSpeakLoading(false);
    }
  }, [
    draft,
    draftStale,
    overrideText,
    sessionId,
    voice,
    pace,
    audioUrl,
    audioCacheKey,
    playAudioUrl,
    client,
    addDiag,
  ]);

  const handleReplay = useCallback(() => {
    if (audioUrl) {
      void playAudioUrl(audioUrl);
    }
  }, [audioUrl, playAudioUrl]);

  // Reverse Turn: Concept Lookup helper
  const runConceptLookup = useCallback(
    async (captionText: string) => {
      if (!captionText.trim()) return;
      if (activeMode === "offline_demo" || activeMode === "unreachable") {
        return;
      }
      setConceptsLoading(true);
      try {
        const { data, meta } = await client.lookupConcepts({
          caption: captionText,
          vocabulary_version: capabilities?.manifest_version,
        });
        setConceptsResult(data);
        addDiag({
          operation: "POST /concepts",
          status: "ok",
          latencyMs: meta.latencyMs,
          mode: data.mode,
        });
      } catch (err) {
        if (err instanceof ApiClientError) {
          addDiag({
            operation: "POST /concepts",
            status: "error",
            latencyMs: 0,
            note: err.code,
          });
        }
        // Full caption stays visible even when concept lookup fails (guide.md §3).
        setConceptsResult({
          caption: captionText,
          vocabulary_version: capabilities?.manifest_version ?? "unknown",
          clips: [],
          unsupported_spans: [],
          show_caption_only: true,
          reason: "Concept mapping unavailable right now. Full caption is preserved above.",
          mode: activeMode === "live" ? "live" : "mock",
        });
      } finally {
        setConceptsLoading(false);
      }
    },
    [activeMode, client, capabilities?.manifest_version, addDiag],
  );

  // Reverse Turn: Submit WAV audio to Saaras /caption
  const handleSubmitAudioWav = useCallback(
    async (wav: WavEncodeResult, filename: string, sourceHint: string, sttMode: string) => {
      setCaptionLoading(true);
      setStaffError(null);
      try {
        const { data, meta } = await client.captionAudio({
          audioBlob: wav.blob,
          filename,
          session_id: sessionId,
          source_hint: sourceHint,
          mode: sttMode,
        });
        setCaptionResult(data);
        setManualCaptionText(null);
        addDiag({
          operation: "POST /caption",
          status: "ok",
          latencyMs: meta.latencyMs,
          mode: data.mode,
        });
        await runConceptLookup(data.transcript);
      } catch (err) {
        if (err instanceof ApiClientError) {
          setStaffError({
            message: err.message,
            recovery: err.recoveryAction,
          });
          addDiag({
            operation: "POST /caption",
            status: "error",
            latencyMs: 0,
            note: err.code,
          });
        } else {
          setStaffError({
            message: "Could not transcribe audio.",
            recovery: "Retry recording with clearer speech, upload a mono PCM WAV, or type the reply below.",
          });
        }
      } finally {
        setCaptionLoading(false);
      }
    },
    [client, sessionId, addDiag, runConceptLookup],
  );

  const handleManualCaptionSubmit = useCallback(
    (text: string) => {
      setStaffError(null);
      setCaptionResult(null);
      setManualCaptionText(text);
      setConceptsResult(null);
      void runConceptLookup(text);
    },
    [runConceptLookup],
  );

  const handleClearCaption = useCallback(() => {
    setCaptionResult(null);
    setManualCaptionText(null);
    setConceptsResult(null);
    setStaffError(null);
  }, []);

  // Inspect offline example without claiming live recognition or synthesis
  const handleLoadOfflineExample = useCallback(
    (ex: OfflineExample) => {
      setBuffer((prev) => setTokensFromGlosses(prev, ex.glosses, ex.target_lang));
      setDraft(null);
      setDraftStale(false);
      setOverrideText("");
      revokeAudioUrl();
      setCaptionResult(null);
      setManualCaptionText(`${ex.staff_reply_caption} (Offline example — not live transcription)`);
      setConceptsResult({
        caption: ex.staff_reply_caption,
        vocabulary_version: "offline_demo",
        clips: [],
        unsupported_spans: ex.unsupported_spans,
        show_caption_only: true,
        reason: ex.disclaimer,
        mode: "offline_demo",
      });
      setSessionNotice(`Loaded offline example "${ex.label}". No live AI or audio was used.`);
    },
    [revokeAudioUrl],
  );

  // Close & reset session (T12, T15)
  const handleCloseSession = useCallback(async () => {
    handleStopVision();
    draftSeqRef.current += 1;
    draftAbortRef.current?.abort();
    revokeAudioUrl();
    setDraft(null);
    setDraftStale(false);
    setOverrideText("");
    setStudentError(null);
    setCaptionResult(null);
    setManualCaptionText(null);
    setConceptsResult(null);
    setStaffError(null);
    setBuffer(createInitialBuffer(capabilities?.default_target_lang || "od-IN"));

    if (activeMode !== "unreachable") {
      try {
        const { meta } = await client.closeSession(sessionId);
        addDiag({
          operation: "DELETE /session",
          status: "ok",
          latencyMs: meta.latencyMs,
          note: "cleared_and_released",
        });
      } catch {
        // Proceed with local reset
      }
    }
    const nextId = makeSessionId();
    setSessionId(nextId);
    setSessionNotice(`Session cleared and temporary data removed. New session: ${nextId}`);
  }, [handleStopVision, revokeAudioUrl, capabilities?.default_target_lang, activeMode, client, sessionId, addDiag]);

  const handleNewTurn = useCallback(() => {
    draftSeqRef.current += 1;
    draftAbortRef.current?.abort();
    draftAbortRef.current = null;
    setDraftLoading(false);
    setDraft(null);
    setDraftStale(false);
    setOverrideText("");
    setStudentError(null);
    setVisionSuggestReview(false);
    setVisionAcceptedFlash(null);
    revokeAudioUrl();
    setCaptionResult(null);
    setManualCaptionText(null);
    setConceptsResult(null);
    setStaffError(null);
    const next = clearTokens(bufferRef.current);
    bufferRef.current = next;
    bufferRevisionRef.current = next.revision;
    setBuffer(next);
    if (activeMode !== "unreachable" && activeMode !== "offline_demo") {
      void client.editSession({ session_id: sessionId, glosses: [] }).catch(() => undefined);
    }
    setSessionNotice("Cleared current turn. Ready for the next exchange.");
  }, [revokeAudioUrl, activeMode, client, sessionId]);

  const handleNewSession = useCallback(() => {
    revokeAudioUrl();
    setDraft(null);
    setDraftStale(false);
    setOverrideText("");
    setBuffer(createInitialBuffer(capabilities?.default_target_lang || "od-IN"));
    const nextId = makeSessionId();
    setSessionId(nextId);
    setSessionNotice(`Started isolated session ${nextId}.`);
  }, [revokeAudioUrl, capabilities?.default_target_lang]);

  // Global keyboard shortcuts (Alt+D Draft, Alt+S Speak, Alt+Z Undo, Alt+R Replay)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return;
      const key = e.key.toLowerCase();
      if (key === "z") {
        e.preventDefault();
        handleUndo();
      } else if (key === "d") {
        e.preventDefault();
        void handleRequestDraft();
      } else if (key === "s") {
        e.preventDefault();
        if (draft && !draftStale && !speakLoading) {
          void handleConfirmAndSpeak();
        }
      } else if (key === "r") {
        e.preventDefault();
        handleReplay();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleUndo, handleRequestDraft, handleConfirmAndSpeak, handleReplay, draft, draftStale, speakLoading]);

  const modeBadge = () => {
    if (activeMode === "live") return <span className="pill pill-live">● LIVE SARVAM API</span>;
    if (activeMode === "offline_demo")
      return <span className="pill pill-offline">◆ OFFLINE DEMO (no live AI)</span>;
    if (activeMode === "unreachable")
      return <span className="pill pill-offline">▲ BACKEND UNREACHABLE</span>;
    return <span className="pill pill-mock">■ MOCK MODE (zero network)</span>;
  };

  const activeLangLabel =
    capabilities?.languages[draft?.target_lang ?? buffer.targetLang]?.label ??
    (draft?.target_lang ?? buffer.targetLang);

  return (
    <>
      <a href="#main-exchange" className="skip-link">
        Skip to conversation workspace
      </a>

      <div className="app-shell">
        <header className="top-bar">
          <div className="brand-group">
            <div className="brand-title-row">
              <h1 className="brand-title">SignSetu</h1>
              {modeBadge()}
            </div>
            <p className="brand-subtitle">
              Limited-vocabulary two-way college help desk assistant (English · Hindi · Odia)
            </p>
          </div>

          <div className="status-pills">
            <button
              type="button"
              className="btn btn-sm"
              onClick={handleNewTurn}
              disabled={buffer.tokens.length === 0 && !draft && !captionResult && !manualCaptionText}
            >
              New Turn
            </button>
            <span className="pill pill-privacy">
              <IconShield />
              Frames local · Audio not saved
            </span>
          </div>
        </header>

        <div className="keyboard-hint-bar" aria-label="Keyboard shortcuts">
          <span>
            Shortcuts: <kbd>Alt</kbd>+<kbd>D</kbd> Draft
          </span>
          <span>
            <kbd>Alt</kbd>+<kbd>S</kbd> Confirm & Speak
          </span>
          <span>
            <kbd>Alt</kbd>+<kbd>Z</kbd> Undo
          </span>
          <span>
            <kbd>Alt</kbd>+<kbd>R</kbd> Replay Audio
          </span>
          <span>
            <kbd>Esc</kbd> Close modal
          </span>
        </div>

        {bootError && (
          <div className="banner banner-error" role="alert">
            <IconWarning />
            <div className="banner-body">
              <strong>Local SignSetu service is unreachable</strong>
              <span>{bootError}</span>
              <div className="btn-row" style={{ marginTop: "0.3rem" }}>
                <button type="button" className="btn btn-sm" onClick={() => void loadBackendMetadata()}>
                  Retry Connection
                </button>
              </div>
            </div>
          </div>
        )}

        {activeMode === "offline_demo" && (
          <div className="banner banner-offline" role="status">
            <IconWarning />
            <div className="banner-body">
              <strong>Offline Demo Mode is active</strong>
              <span>
                Live drafting, translation, speech synthesis, and microphone captioning are disabled.
                Use the labeled Offline Curated Examples below.
              </span>
            </div>
          </div>
        )}

        {sessionNotice && (
          <div className="banner banner-success" role="status" aria-live="polite">
            <div className="banner-body">
              <span>{sessionNotice}</span>
            </div>
          </div>
        )}

        <main id="main-exchange" className="exchange-grid">
          <StudentPanel
            capabilities={capabilities}
            activeMode={activeMode}
            visionStatus={visionStatus}
            visionRunning={visionRunning}
            visionPreviewUrl={visionPreviewUrl}
            visionError={visionError}
            visionSuggestReview={visionSuggestReview}
            visionAcceptedFlash={visionAcceptedFlash}
            visionMinConfidence={visionMinConfidence}
            wsConnectionState={wsConnectionState}
            tokens={buffer.tokens}
            revision={buffer.revision}
            targetLang={buffer.targetLang}
            voice={voice}
            pace={pace}
            formal={formal}
            contextNote={contextNote}
            draft={draft}
            draftStale={draftStale}
            overrideText={overrideText}
            draftLoading={draftLoading}
            speakLoading={speakLoading}
            playbackState={playbackState}
            playbackError={playbackError}
            hasReplayAudio={Boolean(audioUrl)}
            error={studentError}
            onAddGloss={handleAddGloss}
            onUndo={handleUndo}
            onRemoveAt={handleRemoveAt}
            onReplaceAt={handleReplaceAt}
            onMove={handleMove}
            onClearAll={handleClearAll}
            onTargetLangChange={handleTargetLangChange}
            onVoiceChange={handleVoiceChange}
            onPaceChange={handlePaceChange}
            onFormalChange={setFormal}
            onContextNoteChange={setContextNote}
            onRequestDraft={() => void handleRequestDraft()}
            onOverrideTextChange={setOverrideText}
            onConfirmAndSpeak={() => void handleConfirmAndSpeak()}
            onReplay={handleReplay}
            onOpenFullText={() => setFullTextOpen(true)}
            onRetryVision={() => setWsRetryTick((t) => t + 1)}
            onStartVision={handleStartVision}
            onStopVision={handleStopVision}
            onVisionMinConfidenceChange={handleVisionMinConfidenceChange}
          />

          <StaffPanel
            apiBase={client.baseUrl}
            activeMode={activeMode}
            captionResult={captionResult}
            manualCaptionText={manualCaptionText}
            conceptsResult={conceptsResult}
            captionLoading={captionLoading}
            conceptsLoading={conceptsLoading}
            error={staffError}
            onSubmitAudioWav={(wav, filename, hint, mode) =>
              void handleSubmitAudioWav(wav, filename, hint, mode)
            }
            onManualCaptionSubmit={handleManualCaptionSubmit}
            onClearCaption={handleClearCaption}
            onOpenFullCaption={() => setFullCaptionOpen(true)}
            onMicError={setStaffError}
          />
        </main>

        <OfflineExamplesPanel
          examples={offlineExamples}
          unreachable={activeMode === "unreachable"}
          defaultOpen={activeMode === "offline_demo" || activeMode === "unreachable"}
          onLoadExample={handleLoadOfflineExample}
        />

        <DevDiagnosticsPanel
          sessionId={sessionId}
          revision={buffer.revision}
          activeMode={activeMode}
          capabilities={capabilities}
          wsConnectionState={wsConnectionState}
          diagnostics={diagnostics}
          onCloseSession={() => void handleCloseSession()}
          onNewSession={handleNewSession}
        />
      </div>

      <FullTextModal
        open={fullTextOpen}
        translatedText={overrideText || draft?.translated_text || ""}
        englishText={draft?.source_sentence || ""}
        languageLabel={activeLangLabel}
        onClose={() => setFullTextOpen(false)}
      />

      <FullTextModal
        open={fullCaptionOpen}
        translatedText={captionResult?.transcript || manualCaptionText || ""}
        englishText=""
        languageLabel={captionResult?.detected_language || "Staff Reply"}
        onClose={() => setFullCaptionOpen(false)}
      />
    </>
  );
};

export default App;
