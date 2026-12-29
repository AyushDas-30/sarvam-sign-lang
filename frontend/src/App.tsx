import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DevDiagnosticsPanel } from "./components/DevDiagnosticsPanel";
import { ExpansionToolsPanel } from "./components/ExpansionToolsPanel";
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
import { startBrowserCamera } from "./lib/browserCamera";
import {
  appendToken,
  clearTokens,
  confirmToken,
  createInitialBuffer,
  moveToken,
  removeTokenAt,
  replaceTokenAt,
  resolvedCameraEventIds,
  setBufferTargetLang,
  setTokensFromGlosses,
  undoLastToken,
} from "./lib/buffer";
import type {
  ActiveMode,
  CapabilitiesResponse,
  ConceptLookupResponse,
  DiagnosticEvent,
  DictateResponse,
  DraftResponse,
  OfflineExample,
  STTResponse,
  VisionStats,
  VisionStatusMessage,
  VisionTopCandidate,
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
  const [wsConnectionState, setWsConnectionState] = useState<
    "connecting" | "connected" | "closed" | "unavailable"
  >("connecting");
  const [wsRetryTick, setWsRetryTick] = useState(0);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraStarting, setCameraStarting] = useState(false);
  const [browserStream, setBrowserStream] = useState<MediaStream | null>(null);
  const browserCameraRef = useRef<AbortController | null>(null);
  const browserPreviewOnlyRef = useRef(false);
  const stopBrowserCamera = useCallback(() => {
    browserCameraRef.current?.abort();
    browserCameraRef.current = null;
    browserPreviewOnlyRef.current = false;
    setBrowserStream(null);
    setCameraStarting(false);
  }, []);
  const [cameraPreviewUrl, setCameraPreviewUrl] = useState<string | null>(null);
  const [visionState, setVisionState] = useState<"Idle" | "Candidate" | "Accepted" | "Review">("Idle");
  const [visionTopCandidates, setVisionTopCandidates] = useState<VisionTopCandidate[]>([]);
  const [visionReviewSuggested, setVisionReviewSuggested] = useState(false);
  const [visionNotice, setVisionNotice] = useState<string | null>(null);
  const [visionStats, setVisionStats] = useState<VisionStats | null>(null);
  const [minConfidence, setMinConfidence] = useState<number>(0.45);
  const wsRef = useRef<WebSocket | null>(null);
  const sessionIdRef = useRef("");
  sessionIdRef.current = sessionId;
  const cameraTokenHandlerRef = useRef<(label: string, eventId: string, uncertain: boolean) => void>(() => undefined);

  // Unified student token buffer & revision state
  const [buffer, setBuffer] = useState(() => createInitialBuffer("od-IN"));
  const bufferRef = useRef(buffer);
  bufferRef.current = buffer;
  const bufferRevisionRef = useRef(0);
  bufferRevisionRef.current = buffer.revision;

  const [voice, setVoice] = useState("subhashree_or_customer");
  const [pace, setPace] = useState(1);
  const [formal, setFormal] = useState(false);
  const [contextNote, setContextNote] = useState("");

  // Draft & confirmation-gated playback state
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [draftStale, setDraftStale] = useState(false);
  const [overrideText, setOverrideText] = useState("");
  const [sourceEdit, setSourceEdit] = useState("");
  const [meaningConfirmed, setMeaningConfirmed] = useState(false);
  const needsMeaningReview = Boolean(draft && (
    draft.review_required || draft.warnings.length || draft.unsupported_concepts.length ||
    sourceEdit.trim() !== draft.source_sentence.trim() ||
    overrideText.trim() !== draft.translated_text.trim()
  ));
  const [draftLoading, setDraftLoading] = useState(false);
  const [speakLoading, setSpeakLoading] = useState(false);
  const [studentError, setStudentError] = useState<StudentErrorState | null>(null);
  const [playbackState, setPlaybackState] = useState<"idle" | "playing" | "ready" | "error">("idle");
  const [playbackError, setPlaybackError] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioCacheKey, setAudioCacheKey] = useState<string | null>(null);
  const [fullTextOpen, setFullTextOpen] = useState(false);

  // Staff caption & clip lookup state
  const [captionResult, setCaptionResult] = useState<STTResponse | null>(null);
  const [dictateResult, setDictateResult] = useState<DictateResponse | null>(null);
  const [dictateLoading, setDictateLoading] = useState(false);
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
  const speechSeqRef = useRef(0);
  const captionSeqRef = useRef(0);
  const conceptSeqRef = useRef(0);
  const editQueueRef = useRef<Promise<unknown>>(Promise.resolve());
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
    speechSeqRef.current += 1;
    setSpeakLoading(false);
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
      if (caps.model_bundle?.thresholds?.min_confidence) {
        setMinConfidence(caps.model_bundle.thresholds.min_confidence);
      }
      setBuffer((prev) => (prev.tokens.length === 0 && prev.revision === 0 ? { ...prev, targetLang: defaultLang } : prev));
      const allowedVoices = caps.languages[defaultLang]?.voices ?? ["subhashree_or_customer"];
      setVoice((prev) => (allowedVoices.includes(prev) ? prev : allowedVoices[0]));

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

  // Origin-checked WebSocket /vision status connection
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
          if (parsed.session_id && parsed.session_id !== sessionIdRef.current) return;
          if (parsed.stats) {
            setVisionStats(parsed.stats);
          }
          if (parsed.top_candidates) {
            setVisionTopCandidates(parsed.top_candidates);
          }
          if (parsed.state) {
            setVisionState(parsed.state);
          }

          if (parsed.event === "preview") {
            if (parsed.image_base64) {
              setCameraPreviewUrl(`data:${parsed.mime_type || "image/jpeg"};base64,${parsed.image_base64}`);
            }
            return;
          }

          setVisionStatus(parsed);

          if (parsed.event === "status") {
            if (browserPreviewOnlyRef.current) return;
            if (typeof parsed.camera_active === "boolean") {
              setCameraActive(parsed.camera_active);
                if (parsed.camera_active) setCameraStarting(false);
                else if (parsed.camera_recognition_available === false) stopBrowserCamera();
            }
            if (parsed.camera_active) {
                setVisionNotice("Camera active - perform deliberate signs with brief release between repeats.");
            }
          } else if (parsed.event === "candidate") {
            setVisionReviewSuggested(false);
            if (parsed.label) {
              setVisionNotice(`Holding candidate: ${parsed.label}`);
            }
          } else if (parsed.event === "accepted") {
            setVisionReviewSuggested(false);
            if (parsed.label && parsed.event_id) {
              const polarity = ["YES", "NO"].includes(parsed.label.trim().toUpperCase());
              const uncertain = Boolean(parsed.uncertain) || polarity;
              cameraTokenHandlerRef.current(parsed.label, parsed.event_id, uncertain);
              setVisionNotice(
                polarity
                  ? `Added camera token: ${parsed.label} — confirm polarity before drafting.`
                  : uncertain
                  ? `Added uncertain camera token: ${parsed.label} — verify or replace before drafting.`
                  : `Added camera token: ${parsed.label}. Release before repeating.`,
              );
            }
          } else if (parsed.event === "released") {
            setVisionNotice("Ready for next sign.");
          } else if (parsed.event === "unknown") {
            setVisionNotice(
              parsed.reason
                ? `Motion ignored (${parsed.reason}).`
                : "Uncertain motion rejected — use manual chips anytime.",
            );
          } else if (parsed.event === "suggest_review") {
            setVisionReviewSuggested(true);
            setVisionNotice("Pause detected — review tokens and press Review & Draft (never auto-speaks).");
          } else if (parsed.event === "camera_lost" || parsed.event === "error") {
              stopBrowserCamera();
            setCameraActive(false);
            setCameraPreviewUrl(null);
            setVisionState("Idle");
            setVisionNotice(
              parsed.reason || "Camera lost — continuing safely with manual selection.",
            );
          } else if (parsed.event === "stopped") {
              stopBrowserCamera();
            setCameraActive(false);
            setCameraPreviewUrl(null);
            setVisionState("Idle");
            setVisionTopCandidates([]);
            setVisionReviewSuggested(false);
            setVisionNotice(parsed.devices_released === false ? "Camera stopped but device release could not be confirmed." : "Camera stopped and released.");
          }
        } catch {
          // Ignore malformed WS frames
        }
      };
      ws.onerror = () => {
        if (!cancelled) {
          if (!browserPreviewOnlyRef.current) { stopBrowserCamera(); setCameraActive(false); setCameraPreviewUrl(null); }
          setWsConnectionState("unavailable");
        }
      };
      ws.onclose = () => {
        if (!cancelled) {
          if (!browserPreviewOnlyRef.current) { stopBrowserCamera(); setCameraActive(false); setCameraPreviewUrl(null); }
          setWsConnectionState("closed");
        }
      };
    } catch {
      setWsConnectionState("unavailable");
    }
    return () => {
      cancelled = true;
      stopBrowserCamera();
      if (wsRef.current === ws) {
        wsRef.current = null;
      }
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        try {
          ws.send(JSON.stringify({ action: "stop" }));
        } catch {
          // Ignore close send failure
        }
        ws.close();
      }
    };
  }, [client.baseUrl, disableWebSocket, activeMode, wsRetryTick, sessionId, stopBrowserCamera]);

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
      setMeaningConfirmed(false);
      setStudentError(null);
      setSessionNotice(null);
      revokeAudioUrl();

      // Best-effort sync of edit to backend session buffer so server revision advances too.
      if (activeMode !== "unreachable" && activeMode !== "offline_demo") {
        const resolved = resolvedCameraEventIds(bufferRef.current);
        editQueueRef.current = editQueueRef.current.catch(() => undefined).then(() => {
          if (sessionIdRef.current !== sessionId) return;
          return client.editSession({
            session_id: sessionId, glosses: nextGlosses, target_lang: nextTargetLang,
            ...(resolved.length ? { resolved_camera_event_ids: resolved } : {}),
          });
        }).catch(() => undefined);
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

  // Camera tokens flow into the EXACT SAME buffer with event_id deduplication.
  const handleCameraAccepted = useCallback(
    (label: string, eventId: string, uncertain: boolean) => {
      const next = appendToken(bufferRef.current, label, {
        eventId,
        source: "camera",
        uncertain,
      });
      if (next === bufferRef.current) return; // Duplicate event_id ignored!
      bufferRef.current = next;
      bufferRevisionRef.current = next.revision;
      setBuffer(next);
      draftSeqRef.current += 1;
      if (draftAbortRef.current) {
        draftAbortRef.current.abort();
        draftAbortRef.current = null;
      }
      setDraftLoading(false);
      setDraftStale((prev) => (draft ? true : prev));
      revokeAudioUrl();
    },
    [draft, revokeAudioUrl],
  );
  cameraTokenHandlerRef.current = handleCameraAccepted;

  const handleStartCamera = useCallback(() => {
    // Even before an authorized hosted classifier is installed, a visitor can
    // check webcam permission/framing using a clearly labeled local-only preview.
    if (capabilities?.camera_source === "browser" && !capabilities.camera_recognition_available) {
      if (browserCameraRef.current) return;
      const controller = new AbortController();
      browserCameraRef.current = controller;
      browserPreviewOnlyRef.current = true;
      setCameraStarting(true);
      setVisionNotice("Allow camera access for a preview only; no recognition or upload.");
      if (!navigator.mediaDevices?.getUserMedia) {
        stopBrowserCamera(); setVisionNotice("Camera requires HTTPS and a supported browser."); return;
      }
      void navigator.mediaDevices.getUserMedia({ video: { facingMode: "user" }, audio: false }).then(stream => {
        const release = () => stream.getTracks().forEach(track => track.stop());
        if (controller.signal.aborted) { release(); return; }
        controller.signal.addEventListener("abort", release, { once: true });
        stream.getVideoTracks().forEach(track => track.addEventListener("ended", () => {
          if (!controller.signal.aborted) {
            stopBrowserCamera(); setCameraActive(false); setVisionNotice("Preview camera disconnected.");
          }
        }, { once: true }));
        setBrowserStream(stream); setCameraStarting(false); setCameraActive(true);
        setVisionNotice("Preview only. Sign recognition requires a private hosted classifier; manual input remains available.");
      }).catch(error => {
        if (!controller.signal.aborted) { stopBrowserCamera(); setVisionNotice(`${String(error)} — manual input remains available.`); }
      });
      return;
    }
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setVisionNotice("Vision WebSocket is not connected. Reconnect or use manual selection.");
      return;
    }
    if (capabilities?.camera_source === "browser") {
      if (browserCameraRef.current) return;
      const controller = new AbortController();
      browserCameraRef.current = controller;
      setCameraStarting(true);
      setVisionNotice("Allow browser camera access. Loading on-device landmark detectors…");
      const fail = (error: Error) => {
        if (controller.signal.aborted || browserCameraRef.current !== controller) return;
        stopBrowserCamera();
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ action: "stop" }));
        setCameraActive(false);
        setVisionNotice(`${error.message} Manual selection remains available.`);
      };
      void startBrowserCamera({
        signal: controller.signal,
        onStream: stream => {
          if (controller.signal.aborted || ws.readyState !== WebSocket.OPEN) { stopBrowserCamera(); return; }
          setBrowserStream(stream);
          ws.send(JSON.stringify({ action: "start", source: "browser", session_id: sessionIdRef.current,
            send_preview: false, min_confidence: minConfidence }));
        },
        onFrame: frame => {
          if (!controller.signal.aborted && ws.readyState === WebSocket.OPEN && ws.bufferedAmount < 16384) {
            ws.send(JSON.stringify(frame));
          }
        },
        onError: fail,
      }).catch(fail);
      return;
    }
    setVisionNotice("Starting local camera…");
    ws.send(
      JSON.stringify({
        action: "start",
        session_id: sessionIdRef.current,
        camera_index: 0,
        camera_backend: "auto",
        mirrored_preview: true,
        send_preview: true,
        min_confidence: minConfidence,
      }),
    );
  }, [minConfidence, capabilities?.camera_source, capabilities?.camera_recognition_available, stopBrowserCamera]);

  const handleStopCamera = useCallback(() => {
    const wasPreviewOnly = browserPreviewOnlyRef.current;
    stopBrowserCamera();
    const ws = wsRef.current;
    if (!wasPreviewOnly && ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "stop" }));
    }
    setCameraActive(false);
    setCameraPreviewUrl(null);
    setVisionState("Idle");
    setVisionTopCandidates([]);
    setVisionReviewSuggested(false);
    setVisionNotice("Camera stopped. Manual selection remains active.");
  }, [stopBrowserCamera]);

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

  const handleConfirmToken = useCallback((eventId: string) => {
    const next = confirmToken(bufferRef.current, eventId);
    applyBufferUpdate(next, next.tokens.map((t) => t.gloss), next.targetLang);
  }, [applyBufferUpdate]);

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
    setSourceEdit("");
    setMeaningConfirmed(false);
    setStudentError(null);
    revokeAudioUrl();
    const next = clearTokens(bufferRef.current);
    bufferRef.current = next;
    bufferRevisionRef.current = next.revision;
    setBuffer(next);
    if (activeMode !== "unreachable" && activeMode !== "offline_demo") {
      const resolved = resolvedCameraEventIds(next);
      editQueueRef.current = editQueueRef.current.catch(() => undefined).then(() => {
        if (sessionIdRef.current === sessionId) return client.editSession({ session_id: sessionId, glosses: [], ...(resolved.length ? { resolved_camera_event_ids: resolved } : {}) });
      }).catch(() => undefined);
    }
  }, [revokeAudioUrl, activeMode, client, sessionId]);

  const handleTargetLangChange = useCallback(
    (nextLang: string) => {
      const allowedVoices = capabilities?.languages[nextLang]?.voices ?? ["subhashree_or_customer"];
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
    if (bufferRef.current.tokens.length === 0) return;
    if (bufferRef.current.tokens.some((token) => token.uncertain)) {
      setStudentError({ message: "Unverified camera signs remain.", recovery: "Confirm, replace or remove each flagged sign before drafting." });
      return;
    }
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
      const sync = editQueueRef.current.catch(() => undefined).then(() => {
        if (requestSeq !== draftSeqRef.current || sessionIdRef.current !== sessionId) return null;
        const resolved = resolvedCameraEventIds(bufferRef.current);
        return client.editSession({ session_id: sessionId, glosses, target_lang: buffer.targetLang, ...(resolved.length ? { resolved_camera_event_ids: resolved } : {}) });
      });
      editQueueRef.current = sync.catch(() => undefined);
      const synced = await sync;
      if (!synced || requestSeq !== draftSeqRef.current || sessionIdRef.current !== sessionId) return;
      const { data, meta } = await client.createDraft(
        {
          session_id: sessionId,
          glosses,
          target_lang: buffer.targetLang,
          context: contextNote.trim() || undefined,
          formal,
          request_revision: synced.data.revision,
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
      setSourceEdit(data.source_sentence);
      setMeaningConfirmed(false);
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
      audio.onended = () => { if (audioElRef.current === audio) setPlaybackState("ready"); };
      audio.onerror = () => {
        if (audioElRef.current !== audio) return;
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

  // Saving a meaning review produces a fresh, server-validated draft ID.
  // No speech request is triggered by this action.
  const handleSaveMeaning = useCallback(async () => {
    if (bufferRef.current.tokens.some((token) => token.uncertain)) return;
    if (!draft || draftStale || draftLoading || !meaningConfirmed || !sourceEdit.trim() || !overrideText.trim() ||
        draft.glosses.some((gloss) => gloss.trim().toUpperCase() === "UNKNOWN")) return;
    const requestSeq = ++draftSeqRef.current;
    const isCurrent = () => requestSeq === draftSeqRef.current && sessionIdRef.current === sessionId;
    setDraftLoading(true);
    setStudentError(null);
    revokeAudioUrl();
    try {
      const {data, meta} = await client.reviewDraft({
        session_id: sessionId, draft_id: draft.draft_id, revision: draft.revision,
        source_sentence: sourceEdit.trim(), translated_text: overrideText.trim(), meaning_confirmed: true,
      });
      if (!isCurrent()) return;
      setDraft(data);
      setDraftStale(false);
      setSourceEdit(data.source_sentence);
      setOverrideText(data.translated_text);
      setMeaningConfirmed(false);
      addDiag({operation: "POST /draft/review", status: "ok", latencyMs: meta.latencyMs, mode: data.mode});
    } catch (err) {
      if (!isCurrent()) return;
      setMeaningConfirmed(false);
      setStudentError(err instanceof ApiClientError
        ? {message: err.message, recovery: err.recoveryAction, code: err.code}
        : {message: "Could not save meaning review.", recovery: "Keep both texts and retry the review."});
    } finally {
      if (isCurrent()) setDraftLoading(false);
    }
  }, [draft, draftStale, draftLoading, meaningConfirmed, sourceEdit, overrideText,
      sessionId, client, revokeAudioUrl, addDiag]);

  // Explicit Confirm & Speak
  const handleConfirmAndSpeak = useCallback(async () => {
    if (bufferRef.current.tokens.some((token) => token.uncertain)) return;
    if (!draft || draftStale || draftLoading || speakLoading || needsMeaningReview ||
        draft.glosses.some((gloss) => gloss.trim().toUpperCase() === "UNKNOWN")) return;
    const textToSpeak = draft.translated_text;
    const localKey = `${sessionId}|${draft.draft_id}|${draft.revision}|${textToSpeak}|${voice}|${pace}`;

    if (audioUrl && audioCacheKey === localKey) {
      await playAudioUrl(audioUrl);
      return;
    }

    const speechSeq = ++speechSeqRef.current;
    const isCurrent = () => speechSeq === speechSeqRef.current && sessionIdRef.current === sessionId;
    setSpeakLoading(true);
    setStudentError(null);
    setPlaybackError(null);
    try {
      const { data, meta } = await client.speakDraft({
        session_id: sessionId,
        draft_id: draft.draft_id,
        revision: draft.revision,
        confirmed: true,
        voice,
        pace,
      });

      if (!isCurrent()) return;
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
      if (!isCurrent()) return;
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
      if (isCurrent()) setSpeakLoading(false);
    }
  }, [
    draft,
    draftStale,
    draftLoading,
    speakLoading,
    needsMeaningReview,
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
    if (bufferRef.current.tokens.some((token) => token.uncertain)) return;
    if (audioUrl && !needsMeaningReview && !draftStale && !draftLoading) {
      void playAudioUrl(audioUrl);
    }
  }, [audioUrl, playAudioUrl, needsMeaningReview, draftStale, draftLoading]);

  // Reverse Turn: Concept Lookup helper
  const runConceptLookup = useCallback(
    async (captionText: string) => {
      if (!captionText.trim()) return;
      if (activeMode === "offline_demo" || activeMode === "unreachable") {
        return;
      }
      const seq = ++conceptSeqRef.current;
      setConceptsLoading(true);
      try {
        const { data, meta } = await client.lookupConcepts({
          caption: captionText,
          vocabulary_version: capabilities?.manifest_version,
        });
        if (seq !== conceptSeqRef.current) return;
        setConceptsResult(data);
        addDiag({
          operation: "POST /concepts",
          status: "ok",
          latencyMs: meta.latencyMs,
          mode: data.mode,
        });
      } catch (err) {
        if (seq !== conceptSeqRef.current) return;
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
        if (seq === conceptSeqRef.current) setConceptsLoading(false);
      }
    },
    [activeMode, client, capabilities?.manifest_version, addDiag],
  );

  // Reverse Turn: Submit WAV audio to Saaras /caption
  const handleSubmitAudioWav = useCallback(
    async (wav: WavEncodeResult, filename: string, sourceHint: string, sttMode: string) => {
      if (sessionIdRef.current !== sessionId) return;
      const seq = ++captionSeqRef.current;
      conceptSeqRef.current += 1;
      setConceptsLoading(false);
      setDictateResult(null);
      setDictateLoading(false);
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
        if (seq !== captionSeqRef.current || sessionIdRef.current !== sessionId) return;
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
        if (seq !== captionSeqRef.current || sessionIdRef.current !== sessionId) return;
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
        if (seq === captionSeqRef.current) setCaptionLoading(false);
      }
    },
    [client, sessionId, addDiag, runConceptLookup],
  );

  const handleSubmitDictateWav = useCallback(
    async (wav: WavEncodeResult, filename: string, languageCode: string, mode: string, consent: boolean) => {
      if (sessionIdRef.current !== sessionId) return;
      const seq = ++captionSeqRef.current;
      conceptSeqRef.current += 1;
      setConceptsLoading(false);
      setCaptionLoading(false);
      setDictateResult(null);
      setDictateLoading(true);
      setStaffError(null);
      try {
        const { data, meta } = await client.dictateAudio({
          audioBlob: wav.blob,
          filename,
          session_id: sessionId,
          language_code: languageCode,
          mode,
          consent_external_processing: consent,
        });
        if (seq !== captionSeqRef.current || sessionIdRef.current !== sessionId) return;
        setDictateResult(data);
        addDiag({
          operation: "POST /dictate",
          status: "ok",
          latencyMs: meta.latencyMs,
          mode: data.mode,
          note: data.degraded ? `degraded:${data.degraded}` : undefined,
        });
      } catch (err) {
        if (seq !== captionSeqRef.current || sessionIdRef.current !== sessionId) return;
        setStaffError(
          err instanceof ApiClientError
            ? { message: err.message, recovery: err.recoveryAction }
            : { message: "Dictate polishing failed.", recovery: "Use Saaras raw captions or type the reply below." },
        );
      } finally {
        if (seq === captionSeqRef.current) setDictateLoading(false);
      }
    },
    [client, sessionId, addDiag],
  );

  const handleManualCaptionSubmit = useCallback(
    (text: string) => {
      captionSeqRef.current += 1;
      conceptSeqRef.current += 1;
      setDictateResult(null);
      setDictateLoading(false);
      setCaptionLoading(false);
      setStaffError(null);
      setCaptionResult(null);
      setManualCaptionText(text);
      setConceptsResult(null);
      void runConceptLookup(text);
    },
    [runConceptLookup],
  );

  const handleClearCaption = useCallback(() => {
    captionSeqRef.current += 1;
    conceptSeqRef.current += 1;
    setCaptionLoading(false);
    setConceptsLoading(false);
    setCaptionResult(null);
    setDictateResult(null);
    setDictateLoading(false);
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
    setSourceEdit("");
    setMeaningConfirmed(false);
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
    const oldId = sessionIdRef.current;
    const oldEdits = editQueueRef.current;
    const nextId = makeSessionId();
    sessionIdRef.current = nextId;
    editQueueRef.current = Promise.resolve();
    draftSeqRef.current += 1;
    captionSeqRef.current += 1;
    conceptSeqRef.current += 1;
    draftAbortRef.current?.abort();
    revokeAudioUrl();
    setDraft(null);
    setDraftStale(false);
    setDraftLoading(false);
    setOverrideText("");
    setSourceEdit("");
    setMeaningConfirmed(false);
    setContextNote("");
    setFormal(false);
    setStudentError(null);
    setCaptionResult(null);
    setDictateResult(null);
    setDictateLoading(false);
    setManualCaptionText(null);
    setConceptsResult(null);
    setCaptionLoading(false);
    setConceptsLoading(false);
    setStaffError(null);
    setCameraActive(false);
    setCameraPreviewUrl(null);
    setVisionStatus(null);
    setVisionStats(null);
    setVisionState("Idle");
    setVisionTopCandidates([]);
    setVisionReviewSuggested(false);
    setVisionNotice(null);
    setFullTextOpen(false);
    const next = createInitialBuffer(capabilities?.default_target_lang || "od-IN");
    bufferRef.current = next;
    bufferRevisionRef.current = next.revision;
    setBuffer(next);
    setSessionId(nextId);
    setSessionNotice("New session started. Checking previous session cleanup.");
    if (activeMode !== "unreachable") {
      try {
        await oldEdits;
        const { data, meta } = await client.closeSession(oldId);
        if (sessionIdRef.current !== nextId) return;
        addDiag({
          operation: "DELETE /session", status: data.devices_released ? "ok" : "error",
          latencyMs: meta.latencyMs, note: data.devices_released ? "cleared_and_released" : "release_unconfirmed",
        });
        setSessionNotice(data.devices_released ? "Session cleared and temporary data removed." : "New session started. Previous device release could not be confirmed.");
      } catch {
        if (sessionIdRef.current === nextId) setSessionNotice("New session started. Previous backend cleanup could not be confirmed.");
      }
    } else {
      setSessionNotice("New local session started; backend unavailable for cleanup.");
    }
  }, [revokeAudioUrl, capabilities?.default_target_lang, activeMode, client, addDiag]);

  const handleNewSession = handleCloseSession;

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
            wsConnectionState={wsConnectionState}
            cameraActive={cameraActive}
            cameraStarting={cameraStarting}
            browserStream={browserStream}
            cameraPreviewUrl={cameraPreviewUrl}
            visionState={visionState}
            visionTopCandidates={visionTopCandidates}
            visionReviewSuggested={visionReviewSuggested}
            visionNotice={visionNotice}
            minConfidence={minConfidence}
            onMinConfidenceChange={setMinConfidence}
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
            sourceEdit={sourceEdit}
            meaningConfirmed={meaningConfirmed}
            needsMeaningReview={needsMeaningReview}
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
            onConfirmToken={handleConfirmToken}
            onMove={handleMove}
            onClearAll={handleClearAll}
            onTargetLangChange={handleTargetLangChange}
            onVoiceChange={handleVoiceChange}
            onPaceChange={handlePaceChange}
            onFormalChange={(value) => { setFormal(value); invalidateActiveDraft(); }}
            onContextNoteChange={(value) => { setContextNote(value); invalidateActiveDraft(); }}
            onRequestDraft={() => void handleRequestDraft()}
            onOverrideTextChange={(value) => { setOverrideText(value); setMeaningConfirmed(false); revokeAudioUrl(); }}
            onSourceEditChange={(value) => {
              setSourceEdit(value);
              if (draft?.target_lang === "en-IN") setOverrideText(value);
              setMeaningConfirmed(false);
              revokeAudioUrl();
            }}
            onMeaningConfirmedChange={setMeaningConfirmed}
            onSaveMeaning={() => void handleSaveMeaning()}
            onConfirmAndSpeak={() => void handleConfirmAndSpeak()}
            onReplay={handleReplay}
            onOpenFullText={() => { if (!needsMeaningReview && !draftStale && !draftLoading) setFullTextOpen(true); }}
            onRetryVision={() => setWsRetryTick((t) => t + 1)}
            onStartCamera={handleStartCamera}
            onStopCamera={handleStopCamera}
          />

          <StaffPanel
            key={sessionId}
            apiBase={client.baseUrl}
            activeMode={activeMode}
            captionResult={captionResult}
            dictateResult={dictateResult}
            dictateEnabled={Boolean(capabilities?.features?.dictate)}
            dictateLoading={dictateLoading}
            manualCaptionText={manualCaptionText}
            conceptsResult={conceptsResult}
            captionLoading={captionLoading}
            conceptsLoading={conceptsLoading}
            error={staffError}
            onSubmitAudioWav={(wav, filename, hint, mode) =>
              void handleSubmitAudioWav(wav, filename, hint, mode)
            }
            onSubmitDictateWav={(wav, filename, hint, mode, consent) =>
              void handleSubmitDictateWav(wav, filename, hint, mode, consent)
            }
            onAcceptDictateText={(text) => {
              setDictateResult(null);
              handleManualCaptionSubmit(text);
            }}
            onDismissDictate={() => {
              captionSeqRef.current += 1;
              setDictateResult(null);
              setDictateLoading(false);
            }}
            onManualCaptionSubmit={handleManualCaptionSubmit}
            onClearCaption={handleClearCaption}
            onMicError={setStaffError}
          />
        </main>

        <ExpansionToolsPanel
          key={`exp-${sessionId}`}
          client={client}
          sessionId={sessionId}
          targetLang={buffer.targetLang}
          activeMode={activeMode}
          docAiEnabled={Boolean(capabilities?.features?.doc_ai)}
          faqEnabled={Boolean(capabilities?.features?.faq_embeddings)}
        />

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
          visionStats={visionStats}
          diagnostics={diagnostics}
          onCloseSession={() => void handleCloseSession()}
          onNewSession={handleNewSession}
        />
      </div>

      <FullTextModal
        open={fullTextOpen && !needsMeaningReview && !draftStale && !draftLoading}
        translatedText={draft?.translated_text || ""}
        englishText={draft?.source_sentence || ""}
        languageLabel={activeLangLabel}
        onClose={() => setFullTextOpen(false)}
      />
    </>
  );
};

export default App;
