"""Local OpenCV clip recording and safe .npz landmark persistence (stays gitignored)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import numpy as np

from src.vision.extractor import DETECTOR_INPUT_CONTRACT, process_camera_frame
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
    detector_input: str = "legacy_unknown",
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
        detector_input=np.array(detector_input),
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
            "detector_input": str(data["detector_input"].item()) if "detector_input" in data else "legacy_unknown",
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


def _backend_candidates(camera_backend: str) -> list[tuple[str, int]]:
    """Return ordered `(name, cv2_flag)` candidates for opening a local webcam."""
    import cv2

    dshow_flag = getattr(cv2, "CAP_DSHOW", 0)
    msmf_flag = getattr(cv2, "CAP_MSMF", 0)

    if camera_backend == "dshow":
        return [("dshow", dshow_flag)]
    if camera_backend == "msmf":
        return [("msmf", msmf_flag)]
    if camera_backend != "auto":
        raise ValueError(f"Unsupported camera_backend '{camera_backend}'. Use auto, dshow, or msmf.")

    candidates: list[tuple[str, int]] = []
    # Prefer DirectShow first on Windows to avoid MSMF read error -1072873822 on some webcams.
    if dshow_flag:
        candidates.append(("dshow", dshow_flag))
    if msmf_flag:
        candidates.append(("msmf", msmf_flag))
    candidates.append(("default", 0))
    return candidates


def _read_test_frame(cap, attempts: int = 8) -> tuple[bool, Optional[np.ndarray]]:  # type: ignore[no-untyped-def]
    """Verify an opened VideoCapture can actually deliver a non-empty frame."""
    for _ in range(attempts):
        ok, frame = cap.read()
        if ok and frame is not None and frame.size > 0:
            return True, frame
        time.sleep(0.05)
    return False, None


def open_camera_stream(
    camera_index: int = 0,
    camera_backend: str = "auto",
    frame_width: int = 640,
    frame_height: int = 480,
):  # type: ignore[no-untyped-def]
    """Open a local webcam and verify it yields real frames, falling back across backends in auto mode."""
    import cv2

    errors: list[str] = []
    for name, flag in _backend_candidates(camera_backend):
        cap = cv2.VideoCapture(camera_index, flag) if flag else cv2.VideoCapture(camera_index)
        if not cap.isOpened():
            errors.append(f"{name}: failed to open")
            cap.release()
            continue

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, frame_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, frame_height)
        ok, _ = _read_test_frame(cap)
        if ok:
            return cap, name

        errors.append(f"{name}: opened but failed to read frames")
        cap.release()

    details = "; ".join(errors) if errors else "no backends tried"
    raise RuntimeError(
        f"Could not read frames from camera index {camera_index} ({details}). "
        "Check privacy shutter, Windows camera permissions, whether another app holds the camera, "
        "or try --camera 1 / --camera-backend dshow|msmf."
    )


def probe_camera_backends(
    camera_indices: tuple[int, ...] = (0, 1, 2),
    camera_backend: str = "auto",
    frame_width: int = 640,
    frame_height: int = 480,
) -> list[dict[str, object]]:
    """Probe local camera indices and backends without saving any frames or images."""
    import cv2

    results: list[dict[str, object]] = []
    for idx in camera_indices:
        for name, flag in _backend_candidates(camera_backend):
            cap = cv2.VideoCapture(idx, flag) if flag else cv2.VideoCapture(idx)
            opened = bool(cap.isOpened())
            readable = False
            width = 0
            height = 0
            try:
                if opened:
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, frame_width)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, frame_height)
                    readable, frame = _read_test_frame(cap, attempts=6)
                    if readable and frame is not None:
                        height, width = frame.shape[:2]
            finally:
                cap.release()
            results.append(
                {
                    "camera_index": idx,
                    "backend": name,
                    "opened": opened,
                    "readable": readable,
                    "width": width,
                    "height": height,
                }
            )
    return results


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
    warmup_seconds: float = 1.5,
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
    cap=None,  # type: ignore[no-untyped-def]
    clip_banner: Optional[str] = None,
    max_consecutive_failures: int = 15,
) -> tuple[RecordingMetadata, WindowExtractionResult]:
    """Capture one isolated clip using local OpenCV (always releases owned camera in finally)."""
    import cv2

    owns_cap = cap is None
    if owns_cap:
        cap, _backend_name = open_camera_stream(
            camera_index=camera_index,
            camera_backend=camera_backend,
            frame_width=frame_width,
            frame_height=frame_height,
        )

    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_video_path = raw_dir / f"{clip_id}.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer: Optional[cv2.VideoWriter] = None
    frames_landmarks: list[RawFrameLandmarks] = []
    cancelled = False
    banner = f"{clip_banner} " if clip_banner else ""

    try:
        # Warm-up countdown so signer can position hands.
        consecutive_failures = 0
        warmup_end = time.perf_counter() + max(0.0, warmup_seconds)
        while time.perf_counter() < warmup_end:
            ok, frame = cap.read()
            if not ok or frame is None or frame.size == 0:
                consecutive_failures += 1
                if consecutive_failures >= max_consecutive_failures:
                    raise RuntimeError(
                        f"Camera index {camera_index} stopped returning frames during countdown "
                        f"({consecutive_failures} consecutive failures)."
                    )
                time.sleep(0.02)
                continue
            consecutive_failures = 0
            if show_preview:
                disp = cv2.flip(frame, 1) if mirrored_preview else frame.copy()
                remaining = max(0.0, warmup_end - time.perf_counter())
                cv2.putText(
                    disp,
                    f"{banner}READY {label} in {remaining:.1f}s (q=cancel)",
                    (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 220, 255),
                    2,
                )
                cv2.imshow("SignSetu Pilot Recorder", disp)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    cancelled = True
                    break

        if cancelled:
            raise KeyboardInterrupt("Recording cancelled by user during countdown.")

        t0 = time.perf_counter()
        actual_h, actual_w = frame_height, frame_width
        consecutive_failures = 0
        while (time.perf_counter() - t0) < duration_seconds:
            ok, frame = cap.read()
            if not ok or frame is None or frame.size == 0:
                consecutive_failures += 1
                if consecutive_failures >= max_consecutive_failures:
                    raise RuntimeError(
                        f"Camera index {camera_index} stopped returning frames during recording "
                        f"({consecutive_failures} consecutive failures)."
                    )
                time.sleep(0.02)
                continue
            consecutive_failures = 0
            actual_h, actual_w = frame.shape[:2]
            if writer is None:
                writer = cv2.VideoWriter(str(raw_video_path), fourcc, 30.0, (actual_w, actual_h))
            writer.write(frame)

            elapsed = time.perf_counter() - t0
            # Raw MP4 remains unflipped; detector orientation is independent of preview.
            lm = process_camera_frame(extractor, frame, elapsed)
            frames_landmarks.append(lm)

            if show_preview:
                disp = cv2.flip(frame, 1) if mirrored_preview else frame.copy()
                cv2.putText(
                    disp,
                    f"{banner}REC {label} {elapsed:.1f}/{duration_seconds:.1f}s",
                    (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 80, 255),
                    2,
                )
                cv2.imshow("SignSetu Pilot Recorder", disp)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except BaseException:
        if writer is not None:
            writer.release()
            writer = None
        if raw_video_path.exists():
            raw_video_path.unlink(missing_ok=True)
        raise
    finally:
        if writer is not None:
            writer.release()
        if owns_cap:
            cap.release()
            if show_preview:
                cv2.destroyAllWindows()

    if not frames_landmarks:
        if raw_video_path.exists():
            raw_video_path.unlink(missing_ok=True)
        raise RuntimeError(f"No frames captured for clip '{clip_id}'. Clip was not saved.")

    actual_duration = max(0.1, frames_landmarks[-1].timestamp_s)
    measured_fps = len(frames_landmarks) / actual_duration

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
        detector_input=DETECTOR_INPUT_CONTRACT,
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
