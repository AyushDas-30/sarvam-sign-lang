"""Landmark-only browser vision; the server never receives camera images."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from src.vision.features import RawFrameLandmarks
from src.vision.live import LiveVisionRunner, LiveVisionStats


def _points(value: Any, count: int) -> np.ndarray | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != count:
        raise ValueError("Invalid landmark count")
    if any(not isinstance(row, list) or len(row) != 3 or any(
        type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 5 for v in row
    ) for row in value):
        raise ValueError("Invalid landmark coordinates")
    return np.asarray(value, dtype=np.float64)


def decode_browser_landmarks(msg: dict[str, Any], timestamp_s: float) -> RawFrameLandmarks:
    """Validate a small numeric envelope and reconstruct the training contract.

    Browser pose detection transmits only shoulders, elbows and wrists (11–16),
    never face landmarks, images or audio. The mirrored input matches training.
    """
    if set(msg) != {"action", "width", "height", "left", "right", "torso"}:
        raise ValueError("Only landmark coordinates are accepted")
    width, height = msg["width"], msg["height"]
    if any(type(v) is not int or not 64 <= v <= 1280 for v in (width, height)):
        raise ValueError("Invalid frame dimensions")
    torso = _points(msg["torso"], 6)
    pose = None
    if torso is not None:
        pose = np.zeros((17, 3), dtype=np.float64)
        pose[11:17] = torso
    return RawFrameLandmarks(timestamp_s=timestamp_s, frame_width=width, frame_height=height,
                             left_hand=_points(msg["left"], 21), right_hand=_points(msg["right"], 21),
                             pose=pose, mirrored=True)


class BrowserVisionRunner(LiveVisionRunner):
    """Use the existing classifier/window/rejection engine without opening OpenCV."""

    def start(self) -> None:
        self.stats = LiveVisionStats(started_at_s=time.monotonic())
        self._last_frame = -1.0
        self._started = True
        self._emit({"event": "status", "session_id": self.session_id, "camera_active": True,
                    "camera_recognition_available": True, "recognizable_labels": self.bundle.positive_labels,
                    "bundle_version": self.bundle.metadata.get("bundle_version"), "fallback": "manual_selection"})

    def ingest(self, message: dict[str, Any]) -> None:
        if not self._started:
            return
        now = time.monotonic() - (self.stats.started_at_s or time.monotonic())
        if now - self._last_frame < 0.065:  # bounded to ~15 fps even with hostile input
            return
        frame = decode_browser_landmarks(message, now)
        if self._last_frame >= 0 and now - self._last_frame > 0.35:
            with self._state_lock:
                self._landmark_window.clear()
                if self.engine.state != "Accepted":
                    self.engine.reset()
        self._last_frame = now
        self.stats.frames_captured += 1
        self.stats.measured_fps = self.stats.frames_captured / max(now, 0.1)
        payload, event = self.process_landmarks(frame)
        payload["reset_generation"] = self.reset_generation
        if event.event_type != "none" or self.stats.frames_captured % 5 == 0:
            self._emit(payload)

    def stop(self) -> dict[str, Any]:
        self._started = False
        self.reset()
        self.stats.devices_released = True
        return {"event": "stopped", "session_id": self.session_id, "camera_active": False,
                "devices_released": True, "stats": self.stats.to_dict()}
