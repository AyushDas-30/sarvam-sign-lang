"""MediaPipe landmark extraction wrapper (supports both Tasks API and legacy Solutions API).

All frames stay strictly on-device; nothing is uploaded or sent over the network.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

from src.vision.features import RawFrameLandmarks


# Keep detector pixels independent of the user's display preference. Legacy
# archived pilot extraction used mirrored raw frames; normalization reverses x.
DETECTOR_INPUT_CONTRACT = "mirrored_raw_v1"


def process_camera_frame(extractor, frame_bgr: np.ndarray, timestamp_s: float) -> RawFrameLandmarks:
    """Process an unmirrored camera/MP4 frame under the shared detector contract."""
    import cv2

    return extractor.process_bgr(cv2.flip(frame_bgr, 1), timestamp_s, mirrored=True)


def _landmarks_to_array(landmarks) -> Optional[np.ndarray]:  # type: ignore[no-untyped-def]
    if landmarks is None:
        return None
    pts = [[float(lm.x), float(lm.y), float(getattr(lm, "z", 0.0))] for lm in landmarks]
    if not pts:
        return None
    return np.asarray(pts, dtype=np.float64)


class MediaPipeLandmarkExtractor:
    """Device-local MediaPipe hand + pose extractor returning `RawFrameLandmarks`.

    Automatically detects whether installed `mediapipe` exposes legacy `mp.solutions`
    or `mp.tasks` (`HandLandmarker` / `PoseLandmarker` requiring local `.task` files).
    """

    def __init__(
        self,
        *,
        hand_model_path: Path | None = None,
        pose_model_path: Path | None = None,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        import mediapipe as mp

        self._mp = mp
        self._mode = ""
        self._hands = None
        self._pose = None
        self._hand_landmarker = None
        self._pose_landmarker = None

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands") and hasattr(mp.solutions, "pose"):
            self._mode = "solutions"
            self._hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence,
            )
            self._pose = mp.solutions.pose.Pose(
                static_image_mode=False,
                model_complexity=0,
                min_detection_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence,
            )
        elif hasattr(mp, "tasks"):
            if hand_model_path is None or not hand_model_path.is_file():
                raise RuntimeError(
                    "Installed MediaPipe uses the Tasks API (no `mp.solutions`). "
                    "Provide a local `hand_landmarker.task` file via --hand-model."
                )
            if pose_model_path is None or not pose_model_path.is_file():
                raise RuntimeError(
                    "Installed MediaPipe uses the Tasks API (no `mp.solutions`). "
                    "Provide a local `pose_landmarker_lite.task` file via --pose-model."
                )
            vision = mp.tasks.vision
            base_options = mp.tasks.BaseOptions
            self._mode = "tasks"
            self._hand_landmarker = vision.HandLandmarker.create_from_options(
                vision.HandLandmarkerOptions(
                    base_options=base_options(model_asset_path=str(hand_model_path)),
                    running_mode=vision.RunningMode.IMAGE,
                    num_hands=2,
                    min_hand_detection_confidence=min_detection_confidence,
                    min_tracking_confidence=min_tracking_confidence,
                )
            )
            self._pose_landmarker = vision.PoseLandmarker.create_from_options(
                vision.PoseLandmarkerOptions(
                    base_options=base_options(model_asset_path=str(pose_model_path)),
                    running_mode=vision.RunningMode.IMAGE,
                    min_pose_detection_confidence=min_detection_confidence,
                    min_tracking_confidence=min_tracking_confidence,
                )
            )
        else:
            raise RuntimeError("Installed `mediapipe` package exposes neither `solutions` nor `tasks`.")

    @property
    def backend(self) -> str:
        return self._mode

    def process_bgr(
        self,
        frame_bgr: np.ndarray,
        timestamp_s: float,
        *,
        mirrored: bool = False,
    ) -> RawFrameLandmarks:
        """Extract anatomical left/right hands + pose from one OpenCV BGR frame."""
        import cv2

        height, width = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        left_hand: Optional[np.ndarray] = None
        right_hand: Optional[np.ndarray] = None
        pose: Optional[np.ndarray] = None

        if self._mode == "solutions":
            hand_res = self._hands.process(rgb)
            pose_res = self._pose.process(rgb)

            if hand_res.multi_hand_landmarks and hand_res.multi_handedness:
                for lms, handed in zip(hand_res.multi_hand_landmarks, hand_res.multi_handedness):
                    label = handed.classification[0].label.strip().lower()
                    arr = _landmarks_to_array(lms.landmark)
                    # Note: when input image is unmirrored, MediaPipe reports selfie-view handedness,
                    # so we keep anatomical slots explicit and consistent across record/train/live.
                    if mirrored:
                        is_left = label == "left"
                    else:
                        is_left = label == "right"
                    if is_left:
                        left_hand = arr
                    else:
                        right_hand = arr

            if pose_res.pose_landmarks:
                pose = _landmarks_to_array(pose_res.pose_landmarks.landmark)
        else:
            mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
            hand_res = self._hand_landmarker.detect(mp_image)
            pose_res = self._pose_landmarker.detect(mp_image)

            if hand_res.hand_landmarks and hand_res.handedness:
                for lms, handed_list in zip(hand_res.hand_landmarks, hand_res.handedness):
                    label = handed_list[0].category_name.strip().lower()
                    arr = _landmarks_to_array(lms)
                    if mirrored:
                        is_left = label == "left"
                    else:
                        is_left = label == "right"
                    if is_left:
                        left_hand = arr
                    else:
                        right_hand = arr

            if pose_res.pose_landmarks:
                pose = _landmarks_to_array(pose_res.pose_landmarks[0])

        return RawFrameLandmarks(
            timestamp_s=timestamp_s,
            frame_width=width,
            frame_height=height,
            left_hand=left_hand,
            right_hand=right_hand,
            pose=pose,
            mirrored=mirrored,
        )

    def close(self) -> None:
        for obj in (self._hands, self._pose, self._hand_landmarker, self._pose_landmarker):
            if obj is not None and hasattr(obj, "close"):
                obj.close()

    def __enter__(self) -> "MediaPipeLandmarkExtractor":
        return self

    def __exit__(self, *_args) -> None:
        self.close()
