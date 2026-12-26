"""Local OpenCV clip recording and safe .npz landmark persistence (stays gitignored)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import numpy as np

from src.vision.features import (
    FEATURE_VERSION,
    WINDOW_STEPS,
    RawFrameLandmarks,
    WindowExtractionResult,
    extract_window_features,
)
from src.vision.metadata import RecordingMetadata


def save_feature_npz(
    path: Path,
    result: WindowExtractionResult,
    *,
    label: str,
    clip_id: str,
    recording_id: str,
    signer_id: str,
    session_id: str,
    synthetic: bool = False,
) -> Path:
    """Save extracted `(30, 142)` tensor and validity mask to a compressed `.npz` file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        features=result.features.astype(np.float32),
        validity_mask=result.validity_mask.astype(np.float32),
        feature_version=np.array(FEATURE_VERSION),
        label=np.array(label),
        clip_id=np.array(clip_id),
        recording_id=np.array(recording_id),
        signer_id=np.array(signer_id),
        session_id=np.array(session_id),
        accepted=np.array(bool(result.accepted)),
        valid_frame_ratio=np.array(float(result.valid_frame_ratio)),
        synthetic=np.array(bool(synthetic)),
    )
    return path


def load_feature_npz(path: Path) -> dict[str, object]:
    """Load and validate one `.npz` feature sample."""
    with np.load(path, allow_pickle=False) as data:
        features = np.asarray(data["features"], dtype=np.float32)
        mask = np.asarray(data["validity_mask"], dtype=np.float32)
        return {
            "features": features,
            "validity_mask": mask,
            "feature_version": str(data["feature_version"].item()),
            "label": str(data["label"].item()),
            "clip_id": str(data["clip_id"].item()),
            "recording_id": str(data["recording_id"].item()),
            "signer_id": str(data["signer_id"].item()),
            "session_id": str(data["session_id"].item()),
            "accepted": bool(data["accepted"].item()),
            "valid_frame_ratio": float(data["valid_frame_ratio"].item()),
            "synthetic": bool(data["synthetic"].item()) if "synthetic" in data else False,
        }


def inspect_feature_sample(sample: dict[str, object]) -> dict[str, object]:
    """Compute shape, finiteness, and validity-mask summary for one loaded sample."""
    features = sample["features"]
    mask = sample["validity_mask"]
    assert isinstance(features, np.ndarray) and isinstance(mask, np.ndarray)

    finite_ok = bool(np.all(np.isfinite(features)))
    shape_ok = features.shape == (WINDOW_STEPS, 142) and mask.shape == (WINDOW_STEPS, 3)

    # Ensure zeroing invariant holds wherever mask flag is 0.
    left_zero_ok = bool(np.all(features[mask[:, 0] < 0.5, 0:63] == 0.0)) if np.any(mask[:, 0] < 0.5) else True
    right_zero_ok = bool(np.all(features[mask[:, 1] < 0.5, 63:126] == 0.0)) if np.any(mask[:, 1] < 0.5) else True
    torso_zero_ok = bool(np.all(features[mask[:, 2] < 0.5, 126:139] == 0.0)) if np.any(mask[:, 2] < 0.5) else True

    return {
        "clip_id": sample["clip_id"],
        "label": sample["label"],
        "signer_id": sample["signer_id"],
        "session_id": sample["session_id"],
        "feature_version": sample["feature_version"],
        "shape": list(features.shape),
        "shape_ok": shape_ok,
        "all_finite": finite_ok,
        "masks_zeroed_ok": left_zero_ok and right_zero_ok and torso_zero_ok,
        "left_hand_valid_ratio": round(float(mask[:, 0].mean()), 3),
        "right_hand_valid_ratio": round(float(mask[:, 1].mean()), 3),
        "torso_valid_ratio": round(float(mask[:, 2].mean()), 3),
        "min_value": round(float(features.min()), 4) if finite_ok else None,
        "max_value": round(float(features.max()), 4) if finite_ok else None,
        "accepted": sample["accepted"],
        "synthetic": sample["synthetic"],
    }


def record_clip_from_camera(
    *,
    extractor,  # type: ignore[no-untyped-def]
    clip_id: str,
    label: str,
    signer_id: str,
    session_id: str,
    raw_dir: Path,
    landmarks_dir: Path,
    background_subtype: Optional[str] = None,
    duration_seconds: float = 1.2,
    camera_index: int = 0,
    camera_backend: str = "auto",
    frame_width: int = 640,
    frame_height: int = 480,
    mirrored_preview: bool = True,
    orientation: str = "front",
    lighting: str = "indoor_even",
    training_consent_recorded: bool = False,
    public_clip_rights_cleared: bool = False,
    weight_redistribution_cleared: bool = False,
    show_preview: bool = True,
) -> tuple[RecordingMetadata, WindowExtractionResult]:
    """Capture one isolated clip using local OpenCV (always releases camera in finally)."""
    import cv2

    backend_flag = 0
    if camera_backend == "dshow" and hasattr(cv2, "CAP_DSHOW"):
        backend_flag = cv2.CAP_DSHOW
    elif camera_backend == "msmf" and hasattr(cv2, "CAP_MSMF"):
        backend_flag = cv2.CAP_MSMF

    cap = cv2.VideoCapture(camera_index, backend_flag) if backend_flag else cv2.VideoCapture(camera_index)
    if not cap.isOpened() and camera_backend == "auto" and hasattr(cv2, "CAP_DSHOW"):
        cap.release()
        cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open local camera index {camera_index}.")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, frame_width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, frame_height)

    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_video_path = raw_dir / f"{clip_id}.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer: Optional[cv2.VideoWriter] = None
    frames_landmarks: list[RawFrameLandmarks] = []

    try:
        # Warm-up countdown (~1.5 s) so signer can position hands.
        warmup_end = time.perf_counter() + 1.5
        while time.perf_counter() < warmup_end:
            ok, frame = cap.read()
            if not ok:
                continue
            if show_preview:
                disp = cv2.flip(frame, 1) if mirrored_preview else frame
                remaining = max(0.0, warmup_end - time.perf_counter())
                cv2.putText(
                    disp,
                    f"READY {label} in {remaining:.1f}s",
                    (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 220, 255),
                    2,
                )
                cv2.imshow("SignSetu Pilot Recorder", disp)
                cv2.waitKey(1)

        t0 = time.perf_counter()
        actual_h, actual_w = frame_height, frame_width
        while (time.perf_counter() - t0) < duration_seconds:
            ok, frame = cap.read()
            if not ok:
                continue
            actual_h, actual_w = frame.shape[:2]
            if writer is None:
                writer = cv2.VideoWriter(str(raw_video_path), fourcc, 30.0, (actual_w, actual_h))
            writer.write(frame)

            elapsed = time.perf_counter() - t0
            frame_for_mp = cv2.flip(frame, 1) if mirrored_preview else frame
            lm = extractor.process_bgr(frame_for_mp, elapsed, mirrored=mirrored_preview)
            frames_landmarks.append(lm)

            if show_preview:
                cv2.putText(
                    frame_for_mp,
                    f"REC {label} {elapsed:.1f}/{duration_seconds:.1f}s",
                    (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 80, 255),
                    2,
                )
                cv2.imshow("SignSetu Pilot Recorder", frame_for_mp)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        if writer is not None:
            writer.release()
        cap.release()
        if show_preview:
            cv2.destroyAllWindows()

    actual_duration = max(0.1, frames_landmarks[-1].timestamp_s if frames_landmarks else duration_seconds)
    measured_fps = (len(frames_landmarks) / actual_duration) if frames_landmarks else 30.0

    result = extract_window_features(frames_landmarks)
    npz_path = landmarks_dir / f"{clip_id}.npz"
    save_feature_npz(
        npz_path,
        result,
        label=label,
        clip_id=clip_id,
        recording_id=clip_id,
        signer_id=signer_id,
        session_id=session_id,
        synthetic=False,
    )

    meta = RecordingMetadata(
        clip_id=clip_id,
        recording_id=clip_id,
        label=label,
        background_subtype=background_subtype,  # type: ignore[arg-type]
        signer_id=signer_id,
        session_id=session_id,
        orientation=orientation,
        lighting=lighting,
        fps=round(measured_fps, 2),
        frame_width=actual_w,
        frame_height=actual_h,
        mirrored_preview=mirrored_preview,
        duration_seconds=round(actual_duration, 3),
        frame_count=len(frames_landmarks),
        training_consent_recorded=training_consent_recorded,
        public_clip_rights_cleared=public_clip_rights_cleared,
        weight_redistribution_cleared=weight_redistribution_cleared,
        feature_version=FEATURE_VERSION,
        feature_file=str(npz_path.name),
        raw_file=str(raw_video_path.name),
        synthetic=False,
    )
    return meta, result
