r"""Reconstruct local landmark features from the pilot recorder's indexed MP4s.

Run a representative smoke check:
    python scripts/extract_video_landmarks.py --sample-per-label 1

Process the entire consented index:
    python scripts/extract_video_landmarks.py

The recorder stores unmirrored MP4 frames at a fixed 30 FPS, even when capture
was slower. Reconstruct uniformly spaced timestamps using metadata duration.
Original per-frame timestamps cannot be recovered from this archive.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import suppress
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.vision.extractor import MediaPipeLandmarkExtractor
from src.vision.features import FEATURE_VERSION, extract_window_features
from src.vision.metadata import (
    ALLOWED_PHASE3_LABELS, RecordingMetadata, load_recordings_metadata,
    validate_ready_for_training,
)
from src.vision.recorder import inspect_feature_sample, load_feature_npz, save_feature_npz


def indexed_path(directory: Path, name: str | None, extension: str) -> Path:
    """Resolve a flat indexed filename without following paths outside its root."""
    if not name or Path(name).name != name or "/" in name or chr(92) in name or ":" in name:
        raise ValueError("Expected a flat indexed filename.")
    root = directory.resolve()
    candidate = (root / name).resolve()
    if candidate.parent != root or candidate.suffix.lower() != extension:
        raise ValueError(f"Invalid indexed {extension} path.")
    return candidate


def extract_recording(record: RecordingMetadata, video: Path, extractor):
    """Decode every saved frame and reuse the recorder's feature contract."""
    import cv2

    if record.frame_count < 2:
        raise ValueError("At least two recorded frames are required.")
    cap = cv2.VideoCapture(str(video))
    frames = []
    try:
        if not cap.isOpened():
            raise ValueError("Video cannot be opened.")
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            i = len(frames)
            if i >= record.frame_count:
                raise ValueError("Decoded more frames than metadata declares.")
            height, width = frame.shape[:2]
            if (width, height) != (record.frame_width, record.frame_height):
                raise ValueError("Decoded frame dimensions disagree with metadata.")
            timestamp = record.duration_seconds * i / (record.frame_count - 1)
            if record.mirrored_preview:
                frame = cv2.flip(frame, 1)
            frames.append(extractor.process_bgr(
                frame, timestamp, mirrored=record.mirrored_preview
            ))
        if len(frames) != record.frame_count:
            raise ValueError(f"Decoded {len(frames)} of {record.frame_count} indexed frames.")
        return extract_window_features(frames)
    finally:
        cap.release()


def write_sample(path: Path, record: RecordingMetadata, result, *, overwrite: bool = False):
    """Persist an independently validated sample, preserving existing files by default."""
    if path.exists() and not overwrite:
        raise FileExistsError("Feature file already exists; use --overwrite to rebuild it.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False) as stream:
        temp_path = Path(stream.name)
    try:
        save_feature_npz(
            temp_path, result, label=record.label, clip_id=record.clip_id,
            recording_id=record.recording_id, signer_id=record.signer_id,
            session_id=record.session_id, synthetic=False,
        )
        sample = load_feature_npz(temp_path)
        info = inspect_feature_sample(sample)
        if not all(info[k] for k in ("shape_ok", "all_finite", "masks_zeroed_ok")):
            raise ValueError("Extracted sample failed integrity checks.")
        if overwrite:
            temp_path.replace(path)
        else:
            # Exclusive creation prevents accidental overwrite without hard-link privileges.
            with path.open("xb") as stream:
                try:
                    stream.write(temp_path.read_bytes())
                except BaseException:
                    stream.close()
                    path.unlink(missing_ok=True)
                    raise
        return info
    finally:
        with suppress(FileNotFoundError):
            temp_path.unlink()


def run(args: argparse.Namespace) -> int:
    records = validate_ready_for_training(load_recordings_metadata(args.metadata))
    if not records:
        raise ValueError("Index contains no recordings.")
    jobs = []
    seen = set()
    ids = set()
    selected = Counter()
    for record in records:
        if record.label not in ALLOWED_PHASE3_LABELS or record.feature_version != FEATURE_VERSION:
            raise ValueError("Index contains an unsupported label or feature version.")
        source = indexed_path(args.raw_dir, record.raw_file, ".mp4")
        target = indexed_path(args.landmarks_dir, record.feature_file, ".npz")
        key = str(target).casefold()
        if key in seen or record.clip_id in ids:
            raise ValueError("Index contains duplicate output paths or clip IDs.")
        seen.add(key)
        ids.add(record.clip_id)
        if args.sample_per_label and selected[record.label] >= args.sample_per_label:
            continue
        selected[record.label] += 1
        jobs.append((record, source, target))

    # Fail early for incomplete input or conflicting output; do not rewrite the index.
    for _, source, target in jobs:
        if not source.is_file():
            raise FileNotFoundError(f"Indexed video missing: {source.name}")
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"Feature exists: {target.name}. Use --overwrite to rebuild.")

    counts = Counter()
    labels = {}
    for i, (record, source, target) in enumerate(jobs, 1):
        try:
            # Fresh tracker for each clip, including when running legacy MediaPipe.
            with MediaPipeLandmarkExtractor(
                hand_model_path=args.hand_model, pose_model_path=args.pose_model
            ) as extractor:
                result = extract_recording(record, source, extractor)
            info = write_sample(target, record, result, overwrite=args.overwrite)
            status = "accepted" if info["accepted"] else "rejected_low_evidence"
        except Exception as exc:
            status = "failed"
            print(f"[{i}/{len(jobs)}] {record.label}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        else:
            print(f"[{i}/{len(jobs)}] {record.label}: {status} ({result.raw_frame_count} frames)", flush=True)
        counts[status] += 1
        labels.setdefault(record.label, Counter())[status] += 1

    report = {
        "feature_version": FEATURE_VERSION,
        "timestamp_method": "uniform spacing over indexed capture duration",
        "sample_only": bool(args.sample_per_label),
        "indexed_recordings": len(records),
        "attempted": len(jobs),
        "status_counts": dict(counts),
        "per_label": {label: dict(values) for label, values in labels.items()},
        "note": "Low-evidence clips are saved with accepted=false; existing training excludes them.",
    }
    print(json.dumps(report, indent=2))
    return 1 if counts["failed"] else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, default=ROOT / "data/raw/recordings_index.json")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--landmarks-dir", type=Path, default=ROOT / "data/landmarks")
    parser.add_argument("--hand-model", type=Path, default=ROOT / "models/mediapipe/hand_landmarker.task")
    parser.add_argument("--pose-model", type=Path, default=ROOT / "models/mediapipe/pose_landmarker_lite.task")
    parser.add_argument("--sample-per-label", type=int, default=0, help="Extract N clips per label; 0 means all.")
    parser.add_argument("--overwrite", action="store_true", help="Explicitly rebuild existing feature files.")
    args = parser.parse_args()
    if args.sample_per_label < 0:
        parser.error("--sample-per-label must be nonnegative.")
    try:
        return run(args)
    except (ValueError, OSError) as exc:
        print(f"Extraction aborted: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
