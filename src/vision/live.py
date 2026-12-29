"""Local OpenCV + MediaPipe + ModelBundle live vision session runner (Phase 5).

Design guarantees (guide.md §3 & §5):
- Local Python owns the webcam via OpenCV; zero camera frames ever leave the device.
- Loopback-only preview frames (optional, throttled JPEG) stay on 127.0.0.1.
- Latest-frame-only slot discards stale frames if inference falls behind.
- Zero cloud/network requests run on the camera loop.
- Always releases the OpenCV capture & MediaPipe extractor on stop, disconnect, error, or DELETE /session.
- Dependency injection (`capture_factory`, `extractor_factory`) enables deterministic tests without hardware.
"""

from __future__ import annotations

import base64
import collections
import threading
import time
from functools import lru_cache
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from src.ml.bundle import IncompatibleBundleError, ModelBundle, load_model_bundle
from src.ml.decision import DecisionEvent, GestureDecisionEngine
from src.vision.extractor import process_camera_frame
from src.vision.features import (
    WINDOW_STEPS,
    RawFrameLandmarks,
    frame_validity,
    extract_window_features,
)

DEFAULT_HAND_MODEL = Path(__file__).resolve().parents[2] / "models" / "mediapipe" / "hand_landmarker.task"
DEFAULT_POSE_MODEL = Path(__file__).resolve().parents[2] / "models" / "mediapipe" / "pose_landmarker_lite.task"


@dataclass
class LiveVisionConfig:
    camera_index: int = 0
    camera_backend: str = "auto"  # "auto" | "dshow" | "msmf"
    frame_width: int = 640
    frame_height: int = 480
    mirrored_preview: bool = True
    window_duration_s: float = 1.0
    target_inference_hz: float = 10.0
    send_preview: bool = True
    preview_fps: float = 6.0
    preview_width: int = 320
    preview_jpeg_quality: int = 60
    max_consecutive_failures: int = 10
    min_stable_ms: float = 250.0
    neutral_release_ms: float = 300.0
    idle_review_timeout_s: float = 2.0
    min_confidence: Optional[float] = None


@dataclass
class LiveVisionStats:
    frames_captured: int = 0
    frames_dropped_stale: int = 0
    windows_inferred: int = 0
    accepted_events: int = 0
    rejected_events: int = 0
    tracking_gap_frames: int = 0
    measured_fps: float = 0.0
    last_inference_ms: float = 0.0
    camera_opened: bool = False
    devices_released: bool = False
    started_at_s: Optional[float] = None
    last_error: Optional[str] = None
    _inference_samples_ms: list[float] = field(default_factory=list, repr=False)

    def record_inference_ms(self, ms: float) -> None:
        self.last_inference_ms = round(ms, 2)
        self._inference_samples_ms.append(ms)
        if len(self._inference_samples_ms) > 200:
            self._inference_samples_ms.pop(0)

    def to_dict(self) -> dict[str, Any]:
        median_ms = None
        if self._inference_samples_ms:
            s = sorted(self._inference_samples_ms)
            median_ms = round(s[len(s) // 2], 2)
        return {
            "frames_captured": self.frames_captured,
            "frames_dropped_stale": self.frames_dropped_stale,
            "windows_inferred": self.windows_inferred,
            "accepted_events": self.accepted_events,
            "rejected_events": self.rejected_events,
            "tracking_gap_frames": self.tracking_gap_frames,
            "measured_fps": round(self.measured_fps, 2),
            "last_inference_ms": self.last_inference_ms,
            "median_inference_ms": median_ms,
            "camera_opened": self.camera_opened,
            "devices_released": self.devices_released,
        }


@lru_cache(maxsize=4)
def _cached_bundle(model_dir: Path, allow_synthetic: bool, _fingerprint: tuple) -> ModelBundle:
    return load_model_bundle(model_dir, allow_synthetic=allow_synthetic)


def inspect_model_bundle_status(model_dir: Path, *, allow_synthetic: bool = False) -> dict[str, Any]:
    """Check whether `model_dir` holds a valid, compatible, non-synthetic model bundle."""
    if not model_dir.exists() or not any(model_dir.iterdir()):
        return {
            "available": False,
            "bundle": None,
            "reason": "Trained recognition model bundle not installed. Manual sign selection is active.",
            "recognizable_labels": [],
            "bundle_version": None,
            "feature_version": None,
            "thresholds": None,
            "model_type": None,
        }
    try:
        # Cache trusted local artifacts by file identity/mtime; never repeatedly
        # deserialize a forest on every public capabilities or websocket request.
        fingerprint = tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size)
                                  for p in model_dir.iterdir() if p.is_file()))
        bundle = _cached_bundle(model_dir, allow_synthetic, fingerprint)
    except IncompatibleBundleError as exc:
        return {
            "available": False,
            "bundle": None,
            "reason": f"Model bundle rejected ({exc}). Manual sign selection is active.",
            "recognizable_labels": [],
            "bundle_version": None,
            "feature_version": None,
            "thresholds": None,
            "model_type": None,
        }
    except Exception as exc:
        return {
            "available": False,
            "bundle": None,
            "reason": f"Could not load model bundle ({type(exc).__name__}). Manual sign selection is active.",
            "recognizable_labels": [],
            "bundle_version": None,
            "feature_version": None,
            "thresholds": None,
            "model_type": None,
        }

    return {
        "available": True,
        "bundle": bundle,
        "reason": None,
        "recognizable_labels": bundle.positive_labels,
        "bundle_version": bundle.metadata.get("bundle_version"),
        "feature_version": bundle.metadata.get("feature_version"),
        "thresholds": bundle.metadata.get("thresholds"),
        "model_type": bundle.metadata.get("model_type"),
    }


def _open_cv_capture(config: LiveVisionConfig):  # type: ignore[no-untyped-def]
    """Open local OpenCV camera verifying an actual frame read (prefers dshow on Windows)."""
    import cv2

    candidates: list[tuple[str, int]] = []
    if config.camera_backend == "dshow" and hasattr(cv2, "CAP_DSHOW"):
        candidates.append(("dshow", cv2.CAP_DSHOW))
    elif config.camera_backend == "msmf" and hasattr(cv2, "CAP_MSMF"):
        candidates.append(("msmf", cv2.CAP_MSMF))
    else:
        if hasattr(cv2, "CAP_DSHOW"):
            candidates.append(("dshow", cv2.CAP_DSHOW))
        if hasattr(cv2, "CAP_MSMF"):
            candidates.append(("msmf", cv2.CAP_MSMF))
        candidates.append(("default", 0))

    for _name, flag in candidates:
        cap = cv2.VideoCapture(config.camera_index, flag) if flag else cv2.VideoCapture(config.camera_index)
        if not cap.isOpened():
            cap.release()
            continue
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.frame_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.frame_height)
        ok, frame = cap.read()
        if ok and frame is not None:
            return cap
        cap.release()

    raise RuntimeError(
        f"Could not read frames from local camera index {config.camera_index}. "
        "Check camera permissions or privacy shutter, or continue using manual selection."
    )


def _default_extractor_factory():  # type: ignore[no-untyped-def]
    from src.vision.extractor import MediaPipeLandmarkExtractor

    return MediaPipeLandmarkExtractor(
        hand_model_path=DEFAULT_HAND_MODEL if DEFAULT_HAND_MODEL.is_file() else None,
        pose_model_path=DEFAULT_POSE_MODEL if DEFAULT_POSE_MODEL.is_file() else None,
    )


def _encode_preview_jpeg_b64(frame_bgr: Any, width: int, quality: int, mirrored: bool) -> Optional[str]:
    try:
        import cv2

        disp = cv2.flip(frame_bgr, 1) if mirrored else frame_bgr
        h, w = disp.shape[:2]
        if w > width:
            new_h = max(1, int(h * (width / float(w))))
            disp = cv2.resize(disp, (width, new_h), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", disp, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        if not ok:
            return None
        return base64.b64encode(buf.tobytes()).decode("ascii")
    except Exception:
        return None


def decision_event_to_payload(
    event: DecisionEvent,
    *,
    session_id: str,
    top_candidates: list[dict[str, Any]],
    stats: LiveVisionStats,
    valid_frame_ratio: float | None = None,
    validity: dict[str, bool] | None = None,
    uncertain: bool = False,
) -> dict[str, Any]:
    """Serialize a `DecisionEvent` into the `WS /vision` JSON message contract."""
    payload: dict[str, Any] = {
        "event": event.event_type,
        "session_id": session_id,
        "state": event.state,
        "timestamp_s": round(event.timestamp_s, 3),
        "confidence": round(event.confidence, 4),
        "margin": round(event.margin, 4),
        "top_candidates": top_candidates,
        "stats": stats.to_dict(),
    }
    if event.event_id is not None:
        payload["event_id"] = event.event_id
    if event.label is not None:
        payload["label"] = event.label
        payload["source"] = "camera"
    if event.reason is not None:
        payload["reason"] = event.reason
    if valid_frame_ratio is not None:
        payload["valid_frame_ratio"] = round(valid_frame_ratio, 3)
    if validity is not None:
        payload["validity"] = validity
    if uncertain:
        payload["uncertain"] = True
    return payload


class LiveVisionRunner:
    """Thread-safe local camera + landmark + classifier runner for ONE session.

    Uses a bounded latest-frame slot so slow inference discards stale frames
    rather than building up unbounded lag.
    """

    def __init__(
        self,
        *,
        session_id: str,
        bundle: ModelBundle,
        config: LiveVisionConfig | None = None,
        capture_factory: Callable[[LiveVisionConfig], Any] | None = None,
        extractor_factory: Callable[[], Any] | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.session_id = session_id
        self.bundle = bundle
        self.config = config or LiveVisionConfig()
        self._capture_factory = capture_factory or _open_cv_capture
        self._extractor_factory = extractor_factory or _default_extractor_factory
        self._on_event = on_event
        self._clock = clock or time.perf_counter

        effective_min_conf = bundle.min_confidence
        if self.config.min_confidence is not None:
            effective_min_conf = max(0.25, min(0.95, float(self.config.min_confidence)))

        self.engine = GestureDecisionEngine(
            min_confidence=effective_min_conf,
            min_margin=bundle.min_margin,
            background_label=bundle.background_label,
            min_stable_ms=self.config.min_stable_ms,
            neutral_release_ms=self.config.neutral_release_ms,
            idle_review_timeout_s=self.config.idle_review_timeout_s,
        )
        self.stats = LiveVisionStats()
        self._landmark_window: collections.deque[RawFrameLandmarks] = collections.deque(maxlen=max(60, WINDOW_STEPS * 2))
        self._consecutive_missing_hands: int = 0
        self._last_gap_notice_s = -1e9
        self._state_lock = threading.RLock()
        self._reset_generation = 0
        self._latest_lock = threading.Lock()
        self._release_lock = threading.Lock()
        self._latest_frame: Optional[tuple[Any, float]] = None
        self._stop_event = threading.Event()
        self._capture_thread: Optional[threading.Thread] = None
        self._infer_thread: Optional[threading.Thread] = None
        self._cap: Any = None
        self._extractor: Any = None
        self._last_preview_s: float = -1e9
        self._started = False

    def _emit(self, payload: dict[str, Any]) -> None:
        if self._on_event is not None:
            self._on_event(payload)

    def reset(self) -> None:
        """Clear sliding landmark buffer, missing-hand streak, and decision state."""
        with self._state_lock:
            self._reset_generation += 1
            with self._latest_lock:
                self._latest_frame = None
            self._landmark_window.clear()
            self._consecutive_missing_hands = 0
            self._last_gap_notice_s = -1e9
            self.engine.reset()

    @property
    def reset_generation(self) -> int:
        with self._state_lock:
            return self._reset_generation

    def process_landmarks(
        self,
        landmarks: RawFrameLandmarks,
    ) -> tuple[dict[str, Any], DecisionEvent]:
        with self._state_lock:
            return self._process_landmarks(landmarks)

    def _process_landmarks(
        self, landmarks: RawFrameLandmarks,
    ) -> tuple[dict[str, Any], DecisionEvent]:
        """Feed one extracted `RawFrameLandmarks` snapshot through the sliding window & decision gate.

        Exposed cleanly so unit/integration tests can exercise hold, repeat, correction,
        unknown rejection, and missing-hand abstention deterministically.
        """
        t_start = self._clock()
        self._landmark_window.append(landmarks)

        # Track raw frame validity directly so UI badges and hand-exit abstention
        # reflect the actual current frame rather than a stale resampled slot.
        raw_left_ok, raw_right_ok, raw_torso_ok = frame_validity(landmarks)
        validity = {
            "left_hand": raw_left_ok,
            "right_hand": raw_right_ok,
            "torso": raw_torso_ok,
        }
        if raw_left_ok or raw_right_ok:
            self._consecutive_missing_hands = 0
        else:
            self._consecutive_missing_hands += 1

        # Trim stale frames strictly by `window_duration_s` (keep at least the newest frame),
        # so low live FPS never stretches the window across several seconds of old motion.
        cutoff = landmarks.timestamp_s - self.config.window_duration_s
        while len(self._landmark_window) > 1 and self._landmark_window[0].timestamp_s < cutoff:
            self._landmark_window.popleft()

        # Any invalid current hand evidence blocks new acceptance. Only sustained
        # absence counts toward releasing an already accepted sign.
        if self._consecutive_missing_hands:
            if self._consecutive_missing_hands >= 3:
                self._landmark_window.clear()
            ev = self.engine.tracking_gap(landmarks.timestamp_s, sustained=self._consecutive_missing_hands >= 3)
            self.stats.tracking_gap_frames += 1
            infer_ms = (self._clock() - t_start) * 1000.0
            self.stats.record_inference_ms(infer_ms)
            payload = decision_event_to_payload(
                ev,
                session_id=self.session_id,
                top_candidates=[],
                stats=self.stats,
                validity=validity,
            )
            payload["reason"] = (f"hands_not_visible ({self._consecutive_missing_hands} consecutive frames)"
                                 if self._consecutive_missing_hands >= 3 else "tracking_gap")
            return payload, ev

        window_frames = list(self._landmark_window)
        extraction = extract_window_features(window_frames)
        if not extraction.accepted:
            ev = self.engine.update(landmarks.timestamp_s, {})
            self.stats.rejected_events += 1
            infer_ms = (self._clock() - t_start) * 1000.0
            self.stats.record_inference_ms(infer_ms)
            payload = decision_event_to_payload(
                ev,
                session_id=self.session_id,
                top_candidates=[],
                stats=self.stats,
                valid_frame_ratio=extraction.valid_frame_ratio,
                validity=validity,
            )
            payload["reason"] = extraction.rejection_reason or "insufficient_valid_evidence"
            return payload, ev

        probs = self.bundle.predict_window_proba(extraction.features)
        ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        top_candidates = [
            {"label": lbl, "score": round(float(score), 4)}
            for lbl, score in ranked[:3]
        ]

        ev = self.engine.update(landmarks.timestamp_s, probs)
        self.stats.windows_inferred += 1
        if ev.event_type == "accepted":
            self.stats.accepted_events += 1
        elif ev.event_type == "unknown":
            self.stats.rejected_events += 1

        # Flag borderline accepted tokens (e.g. permissive 0.45/0.05 bundle floor) for extra review.
        is_uncertain = ev.event_type == "accepted" and (
            ev.label in {"YES", "NO"} or ev.confidence < 0.65 or ev.margin < 0.15
        )
        infer_ms = (self._clock() - t_start) * 1000.0
        self.stats.record_inference_ms(infer_ms)
        payload = decision_event_to_payload(
            ev,
            session_id=self.session_id,
            top_candidates=top_candidates,
            stats=self.stats,
            valid_frame_ratio=extraction.valid_frame_ratio,
            validity=validity,
            uncertain=is_uncertain,
        )
        return payload, ev

    def start(self) -> None:
        if self._started:
            return
        self._stop_event.clear()
        self.stats = LiveVisionStats(started_at_s=self._clock())

        try:
            self._cap = self._capture_factory(self.config)
            self.stats.camera_opened = True
        except Exception as exc:
            self.stats.last_error = str(exc)
            self.stats.devices_released = True
            self._emit(
                {
                    "event": "camera_lost",
                    "session_id": self.session_id,
                    "camera_recognition_available": False,
                    "reason": str(exc),
                    "fallback": "manual_selection",
                    "devices_released": True,
                }
            )
            raise

        try:
            self._extractor = self._extractor_factory()
        except Exception as exc:
            self._release_resources()
            self.stats.last_error = str(exc)
            self._emit(
                {
                    "event": "error",
                    "session_id": self.session_id,
                    "camera_recognition_available": False,
                    "reason": str(exc),
                    "fallback": "manual_selection",
                    "devices_released": True,
                }
            )
            raise

        self._started = True
        self._emit(
            {
                "event": "status",
                "session_id": self.session_id,
                "camera_active": True,
                "camera_recognition_available": True,
                "recognizable_labels": self.bundle.positive_labels,
                "bundle_version": self.bundle.metadata.get("bundle_version"),
                "fallback": "manual_selection",
                "stats": self.stats.to_dict(),
            }
        )

        self._capture_thread = threading.Thread(
            target=self._capture_loop, name=f"vision-cap-{self.session_id[:8]}", daemon=True
        )
        self._infer_thread = threading.Thread(
            target=self._infer_loop, name=f"vision-inf-{self.session_id[:8]}", daemon=True
        )
        self._capture_thread.start()
        self._infer_thread.start()

    def _capture_loop(self) -> None:
        failures = 0
        t0 = self.stats.started_at_s or self._clock()
        while not self._stop_event.is_set():
            generation = self.reset_generation
            try:
                ok, frame = self._cap.read()
            except Exception as exc:
                ok, frame = False, None
                self.stats.last_error = str(exc)

            if not ok or frame is None:
                failures += 1
                if failures >= self.config.max_consecutive_failures:
                    self._stop_event.set()
                    self._emit(
                        {
                            "event": "camera_lost",
                            "session_id": self.session_id,
                            "camera_active": False,
                            "camera_recognition_available": True,
                            "reason": "Camera stream disconnected or stopped delivering frames. Switched to manual selection.",
                            "fallback": "manual_selection",
                            "stats": self.stats.to_dict(),
                        }
                    )
                    break
                time.sleep(0.02)
                continue

            failures = 0
            now = self._clock()
            elapsed = max(0.0, now - t0)
            self.stats.frames_captured += 1
            if elapsed > 0.05:
                self.stats.measured_fps = self.stats.frames_captured / elapsed

            with self._state_lock:
                if generation != self._reset_generation:
                    continue
                with self._latest_lock:
                    if self._latest_frame is not None:
                        self.stats.frames_dropped_stale += 1
                    self._latest_frame = (frame, elapsed)

            # Optional throttled loopback preview (NEVER sent off-device).
            if self.config.send_preview and self.config.preview_fps > 0:
                min_gap = 1.0 / self.config.preview_fps
                if (elapsed - self._last_preview_s) >= min_gap:
                    self._last_preview_s = elapsed
                    b64 = _encode_preview_jpeg_b64(
                        frame,
                        self.config.preview_width,
                        self.config.preview_jpeg_quality,
                        self.config.mirrored_preview,
                    )
                    if b64 is not None:
                        self._emit(
                            {
                                "event": "preview",
                                "session_id": self.session_id,
                                "mime_type": "image/jpeg",
                                "image_base64": b64,
                                "timestamp_s": round(elapsed, 3),
                                "reset_generation": generation,
                                "stats": self.stats.to_dict(),
                            }
                        )

    def _infer_loop(self) -> None:
        min_interval = 1.0 / max(1.0, self.config.target_inference_hz)
        while not self._stop_event.is_set():
            item: Optional[tuple[Any, float]] = None
            with self._state_lock:
                generation = self._reset_generation
                with self._latest_lock:
                    if self._latest_frame is not None:
                        item = self._latest_frame
                        self._latest_frame = None

            if item is None:
                time.sleep(0.005)
                continue

            frame, elapsed = item
            loop_start = self._clock()
            try:
                landmarks = process_camera_frame(self._extractor, frame, elapsed)
                with self._state_lock:
                    if generation != self._reset_generation:
                        continue
                    payload, ev = self._process_landmarks(landmarks)
                    payload["reset_generation"] = generation
                    if self._consecutive_missing_hands:
                        # Publish gap status at transitions or bounded cadence,
                        # not as a classifier rejection on every dropped frame.
                        emit = (ev.event_type in {"released", "suggest_review"}
                                or self._consecutive_missing_hands == 3
                                or landmarks.timestamp_s - self._last_gap_notice_s >= 0.5)
                        if emit:
                            self._last_gap_notice_s = landmarks.timestamp_s
                    else:
                        emit = ev.event_type != "none" or self.stats.windows_inferred % 5 == 0
                    if emit:
                        self._emit(payload)
            except Exception as exc:
                with self._state_lock:
                    if generation != self._reset_generation:
                        continue
                    self.stats.last_error = str(exc)
                    self._emit(
                        {
                            "event": "error",
                            "session_id": self.session_id,
                            "reason": f"Vision inference error ({type(exc).__name__}). Manual selection remains active.",
                            "fallback": "manual_selection",
                            "reset_generation": generation,
                        }
                    )
                    self._stop_event.set()
                break

            spent = self._clock() - loop_start
            if spent < min_interval:
                time.sleep(min_interval - spent)

        # Do not close a device while its capture thread is reading it.
        if self._capture_thread is not None:
            self._capture_thread.join(timeout=1.5)
        if self._capture_thread is None or not self._capture_thread.is_alive():
            self._release_resources()

    def _release_resources(self) -> None:
        with self._release_lock:
            released = True
            if self._cap is not None:
                try:
                    self._cap.release()
                    self._cap = None
                except Exception:
                    released = False
            if self._extractor is not None:
                try:
                    self._extractor.close()
                    self._extractor = None
                except Exception:
                    released = False
            self.stats.camera_opened = self._cap is not None
            self.stats.devices_released = released

    def stop(self) -> dict[str, Any]:
        """Stop worker threads and report whether resource release succeeded."""
        self._stop_event.set()
        curr = threading.current_thread()
        threads = (self._capture_thread, self._infer_thread)
        for thread in threads:
            if thread is not None and thread is not curr:
                thread.join(timeout=1.5)
        alive = any(t is not None and t.is_alive() for t in threads)
        if not alive:
            self._release_resources()
            self._started = False
            self._capture_thread = None
            self._infer_thread = None
        else:
            self.stats.devices_released = False
        return {
            "event": "stopped", "session_id": self.session_id,
            "camera_active": False,
            "devices_released": self.stats.devices_released,
            "stats": self.stats.to_dict(),
        }


class VisionSessionManager:
    """Tracks at most one active `LiveVisionRunner` per session so teardown always releases cameras."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runners: dict[str, LiveVisionRunner] = {}

    def register(self, session_id: str, runner: LiveVisionRunner) -> None:
        prev: Optional[LiveVisionRunner] = None
        with self._lock:
            prev = self._runners.get(session_id)
            self._runners[session_id] = runner
        if prev is not None and prev is not runner:
            prev.stop()

    def get(self, session_id: str) -> Optional[LiveVisionRunner]:
        with self._lock:
            return self._runners.get(session_id)

    def count(self) -> int:
        with self._lock:
            return len(self._runners)

    def stop_session(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            runner = self._runners.get(session_id)
        if runner is None:
            return {"stopped": False, "devices_released": True}
        res = runner.stop()
        res["stopped"] = True
        if res.get("devices_released"):
            with self._lock:
                if self._runners.get(session_id) is runner:
                    self._runners.pop(session_id, None)
        return res

    def stop_all(self) -> None:
        with self._lock:
            runners = list(self._runners.values())
            self._runners.clear()
        for r in runners:
            r.stop()
