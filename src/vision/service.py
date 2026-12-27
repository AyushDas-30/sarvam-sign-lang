"""Local single-owner OpenCV + MediaPipe + RF live vision worker for WS /vision (Phase 5).

Guarantees:
- Frames and landmarks stay strictly on this device (loopback preview only; never sent to cloud).
- Single camera owner at a time; camera and MediaPipe always release on stop, error, or disconnect.
- Network/cloud calls never run on the camera loop.
- Stale frames are discarded via a sliding timestamped window; emits one accepted event per hold.
- Never triggers autonomous speech; idle timeout emits `suggest_review` only.
"""

from __future__ import annotations

import base64
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from src.ml.bundle import ModelBundle
from src.ml.decision import DecisionEvent, GestureDecisionEngine
from src.vision.extractor import MediaPipeLandmarkExtractor
from src.vision.features import RawFrameLandmarks, extract_window_features
from src.vision.recorder import open_camera_stream

EventCallback = Callable[[dict[str, Any]], None]

DEFAULT_WINDOW_DURATION_S = 1.2
DEFAULT_PREVIEW_FPS = 7.0
DEFAULT_MAX_CONSECUTIVE_FAILURES = 15


def _encode_preview_jpeg(frame_bgr, *, mirrored: bool = True, width: int = 320, height: int = 240, quality: int = 62) -> Optional[str]:  # type: ignore[no-untyped-def]
    """Encode a compact mirrored JPEG thumbnail for loopback UI display only."""
    try:
        import cv2

        disp = cv2.flip(frame_bgr, 1) if mirrored else frame_bgr
        small = cv2.resize(disp, (width, height), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        if not ok:
            return None
        return base64.b64encode(buf.tobytes()).decode("ascii")
    except Exception:
        return None


def _event_from_decision(
    decision: DecisionEvent,
    *,
    top3: list[dict[str, Any]],
    validity: dict[str, bool],
    fps: float,
    extract_ms: float,
    infer_ms: float,
    preview_b64: Optional[str] = None,
) -> dict[str, Any]:
    event_name = "prediction" if decision.event_type == "none" else decision.event_type
    payload: dict[str, Any] = {
        "event": event_name,
        "state": decision.state,
        "timestamp_s": round(decision.timestamp_s, 3),
        "label": decision.label,
        "confidence": round(float(decision.confidence), 4),
        "margin": round(float(decision.margin), 4),
        "reason": decision.reason,
        "top3": top3,
        "validity": validity,
        "fps": round(float(fps), 1),
        "latency_ms": {
            "extract": round(float(extract_ms), 1),
            "infer": round(float(infer_ms), 1),
        },
    }
    if decision.event_id is not None:
        payload["event_id"] = decision.event_id
    if preview_b64 is not None:
        payload["preview_jpeg_b64"] = preview_b64
    return payload


@dataclass
class VisionStartConfig:
    session_id: str
    camera_index: int = 0
    camera_backend: str = "auto"
    include_preview: bool = True
    mirrored_preview: bool = True
    window_duration_s: float = DEFAULT_WINDOW_DURATION_S
    min_confidence: Optional[float] = None
    min_margin: Optional[float] = None
    min_stable_ms: float = 250.0
    neutral_release_ms: float = 300.0
    idle_review_timeout_s: float = 2.0


class LiveVisionService:
    """Manages one local camera recognition loop shared across the FastAPI service."""

    def __init__(
        self,
        *,
        bundle_provider: Callable[[], tuple[Optional[ModelBundle], Optional[str]]],
        mediapipe_dir: Path,
        camera_opener: Callable[..., tuple[Any, str]] = open_camera_stream,
        extractor_factory: Optional[Callable[[Path, Path], Any]] = None,
        clock: Callable[[], float] = time.perf_counter,
        preview_encoder: Callable[..., Optional[str]] = _encode_preview_jpeg,
        max_consecutive_failures: int = DEFAULT_MAX_CONSECUTIVE_FAILURES,
    ) -> None:
        self._bundle_provider = bundle_provider
        self._mediapipe_dir = mediapipe_dir
        self._camera_opener = camera_opener
        self._extractor_factory = extractor_factory or self._default_extractor_factory
        self._clock = clock
        self._preview_encoder = preview_encoder
        self._max_consecutive_failures = max_consecutive_failures

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._owner_session_id: Optional[str] = None
        self._decision_engine: Optional[GestureDecisionEngine] = None
        self._backend_name: Optional[str] = None

    @staticmethod
    def _default_extractor_factory(hand_model: Path, pose_model: Path) -> MediaPipeLandmarkExtractor:
        return MediaPipeLandmarkExtractor(hand_model_path=hand_model, pose_model_path=pose_model)

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    @property
    def owner_session_id(self) -> Optional[str]:
        with self._lock:
            return self._owner_session_id if (self._thread is not None and self._thread.is_alive()) else None

    def start(self, config: VisionStartConfig, emit: EventCallback) -> tuple[bool, str]:
        """Start the single-owner camera worker; returns `(started, status_message)`."""
        bundle, bundle_reason = self._bundle_provider()
        if bundle is None:
            return False, bundle_reason or "No validated model bundle available."

        hand_model = self._mediapipe_dir / "hand_landmarker.task"
        pose_model = self._mediapipe_dir / "pose_landmarker_lite.task"
        if not hand_model.is_file() or not pose_model.is_file():
            return (
                False,
                "MediaPipe task bundles missing in models/mediapipe/. Run scripts/download_mediapipe_models.py.",
            )

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                if self._owner_session_id == config.session_id:
                    return True, "already_running"
                return False, "Local camera is already active in another session."

            min_conf = bundle.min_confidence if config.min_confidence is None else max(0.25, min(0.95, float(config.min_confidence)))
            min_margin = bundle.min_margin if config.min_margin is None else max(0.0, min(0.5, float(config.min_margin)))
            self._decision_engine = GestureDecisionEngine(
                min_confidence=min_conf,
                min_margin=min_margin,
                background_label=bundle.background_label,
                min_stable_ms=config.min_stable_ms,
                neutral_release_ms=config.neutral_release_ms,
                idle_review_timeout_s=config.idle_review_timeout_s,
            )
            self._stop_event = threading.Event()
            self._owner_session_id = config.session_id
            thread = threading.Thread(
                target=self._run_loop,
                args=(config, bundle, self._decision_engine, self._stop_event, emit, hand_model, pose_model),
                daemon=True,
                name="signsetu-vision-worker",
            )
            self._thread = thread
            thread.start()
            return True, "starting"

    def set_has_tokens(self, session_id: str, has_tokens: bool) -> None:
        with self._lock:
            if self._decision_engine is not None and self._owner_session_id == session_id:
                self._decision_engine.has_tokens = bool(has_tokens)

    def reset_decision(self, session_id: str) -> None:
        with self._lock:
            if self._decision_engine is not None and self._owner_session_id == session_id:
                self._decision_engine.reset()

    def set_thresholds(
        self,
        session_id: str,
        *,
        min_confidence: Optional[float] = None,
        min_margin: Optional[float] = None,
    ) -> Optional[dict[str, float]]:
        """Update rejection thresholds live for the owning session without restarting the camera."""
        with self._lock:
            if self._decision_engine is None or self._owner_session_id != session_id:
                return None
            if min_confidence is not None:
                self._decision_engine.min_confidence = max(0.25, min(0.95, float(min_confidence)))
            if min_margin is not None:
                self._decision_engine.min_margin = max(0.0, min(0.5, float(min_margin)))
            return {
                "min_confidence": round(self._decision_engine.min_confidence, 4),
                "min_margin": round(self._decision_engine.min_margin, 4),
            }

    def stop(self, session_id: Optional[str] = None, *, timeout: float = 3.0) -> bool:
        """Stop the vision worker (if `session_id` matches owner, or always when None) and release devices."""
        with self._lock:
            if self._thread is None:
                return True
            if session_id is not None and self._owner_session_id != session_id:
                return False
            stop_evt = self._stop_event
            thread = self._thread

        stop_evt.set()
        thread.join(timeout=timeout)
        with self._lock:
            if self._thread is thread and not thread.is_alive():
                self._thread = None
                self._owner_session_id = None
                self._decision_engine = None
                self._backend_name = None
        return not thread.is_alive()

    def _run_loop(
        self,
        config: VisionStartConfig,
        bundle: ModelBundle,
        engine: GestureDecisionEngine,
        stop_event: threading.Event,
        emit: EventCallback,
        hand_model: Path,
        pose_model: Path,
    ) -> None:
        cap = None
        extractor = None
        released = False
        try:
            cap, backend_name = self._camera_opener(
                camera_index=config.camera_index,
                camera_backend=config.camera_backend,
            )
            with self._lock:
                self._backend_name = backend_name
            extractor = self._extractor_factory(hand_model, pose_model)

            emit(
                {
                    "event": "status",
                    "running": True,
                    "camera_recognition_available": True,
                    "camera_backend": backend_name,
                    "recognizable_labels": bundle.positive_labels,
                    "thresholds": {
                        "min_confidence": round(engine.min_confidence, 4),
                        "min_margin": round(engine.min_margin, 4),
                    },
                    "reason": None,
                    "fallback": "manual_selection",
                }
            )

            window: deque[RawFrameLandmarks] = deque()
            frame_times: deque[float] = deque(maxlen=20)
            consecutive_failures = 0
            last_preview_t = 0.0
            preview_interval_s = 1.0 / DEFAULT_PREVIEW_FPS
            t0 = self._clock()

            while not stop_event.is_set():
                ok, frame = cap.read()
                if not ok or frame is None or getattr(frame, "size", 0) == 0:
                    consecutive_failures += 1
                    if consecutive_failures >= self._max_consecutive_failures:
                        emit(
                            {
                                "event": "error",
                                "reason": "camera_lost",
                                "message": (
                                    f"Lost webcam frames after {consecutive_failures} consecutive read failures. "
                                    "Manual sign selection remains active."
                                ),
                                "fallback": "manual_selection",
                                "devices_released": True,
                            }
                        )
                        break
                    time.sleep(0.02)
                    continue

                consecutive_failures = 0
                now = self._clock()
                elapsed = max(0.0, now - t0)
                frame_times.append(now)
                fps = 0.0
                if len(frame_times) >= 2:
                    span = frame_times[-1] - frame_times[0]
                    if span > 0:
                        fps = (len(frame_times) - 1) / span

                # Unflipped BGR matches Phase 3 recording & anatomical left/right slots.
                t_ext0 = self._clock()
                lm = extractor.process_bgr(frame, elapsed, mirrored=False)
                extract_ms = (self._clock() - t_ext0) * 1000.0

                window.append(lm)
                cutoff = elapsed - config.window_duration_s
                while len(window) > 1 and window[0].timestamp_s < cutoff:
                    window.popleft()

                validity = {
                    "left_hand": lm.left_hand is not None,
                    "right_hand": lm.right_hand is not None,
                    "torso": lm.pose is not None,
                }

                preview_b64: Optional[str] = None
                if config.include_preview and (now - last_preview_t) >= preview_interval_s:
                    preview_b64 = self._preview_encoder(frame, mirrored=config.mirrored_preview)
                    last_preview_t = now

                t_inf0 = self._clock()
                feat_res = extract_window_features(list(window))
                probs: dict[str, float] = {}
                top3: list[dict[str, Any]] = []
                if feat_res.accepted:
                    probs = bundle.predict_window_proba(feat_res.features)
                    ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
                    top3 = [{"label": lbl, "score": round(float(score), 4)} for lbl, score in ranked[:3]]
                infer_ms = (self._clock() - t_inf0) * 1000.0

                with self._lock:
                    decision = engine.update(elapsed, probs)

                emit(
                    _event_from_decision(
                        decision,
                        top3=top3,
                        validity=validity,
                        fps=fps,
                        extract_ms=extract_ms,
                        infer_ms=infer_ms,
                        preview_b64=preview_b64,
                    )
                )
        except Exception as exc:
            emit(
                {
                    "event": "error",
                    "reason": "camera_unavailable",
                    "message": f"Camera recognition stopped: {exc}",
                    "fallback": "manual_selection",
                    "devices_released": True,
                }
            )
        finally:
            if extractor is not None and hasattr(extractor, "close"):
                try:
                    extractor.close()
                except Exception:
                    pass
            if cap is not None and hasattr(cap, "release"):
                try:
                    cap.release()
                except Exception:
                    pass
            released = True
            with self._lock:
                self._thread = None
                self._owner_session_id = None
                self._decision_engine = None
                self._backend_name = None
            if released and stop_event.is_set():
                emit({"event": "stopped", "devices_released": True})
