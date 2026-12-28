r"""Prepare signer-disjoint Phase 3 splits and emit a public-safe dataset report.

Example (recorded data):
    .\.venv\Scripts\python.exe scripts\prepare_dataset.py --metadata data\raw\recordings_index.json --landmarks-dir data\landmarks

Example (pipeline dry-run with clearly labeled synthetic fixtures):
    .\.venv\Scripts\python.exe scripts\prepare_dataset.py --synthetic-dry-run --report models\reports\phase3_synthetic_dryrun_report.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ml.splits import split_by_signer  # noqa: E402
from src.vision.features import (  # noqa: E402
    FEATURE_VERSION,
    WINDOW_STEPS,
    extract_window_features,
    make_synthetic_frame_sequence,
)
from src.vision.metadata import (  # noqa: E402
    ALLOWED_PHASE3_LABELS,
    RecordingMetadata,
    load_recordings_metadata,
    validate_ready_for_training,
)
from src.vision.extractor import DETECTOR_INPUT_CONTRACT
from src.vision.recorder import inspect_feature_sample, load_feature_npz, save_feature_npz  # noqa: E402


def _build_synthetic_dataset(tmp_dir: Path) -> tuple[list[RecordingMetadata], Path]:
    records: list[RecordingMetadata] = []
    seed = 100
    for signer in ("SYN_S01", "SYN_S02", "SYN_S03"):
        for session in ("sess01", "sess02"):
            for label in ALLOWED_PHASE3_LABELS:
                seed += 1
                clip_id = f"{signer}_{session}_{label}_{seed}"
                frames = make_synthetic_frame_sequence(label, seed=seed)
                res = extract_window_features(frames)
                npz_path = tmp_dir / f"{clip_id}.npz"
                save_feature_npz(
                    npz_path,
                    res,
                    label=label,
                    clip_id=clip_id,
                    recording_id=clip_id,
                    signer_id=signer,
                    session_id=session,
                    synthetic=True,
                )
                records.append(
                    RecordingMetadata(
                        clip_id=clip_id,
                        recording_id=clip_id,
                        label=label,
                        background_subtype="idle" if label == "BACKGROUND" else None,
                        signer_id=signer,
                        session_id=session,
                        reference_source="synthetic_dry_run_only",
                        variant="synthetic",
                        fps=30.0,
                        frame_count=len(frames),
                        duration_seconds=1.0,
                        training_consent_recorded=False,
                        feature_version=FEATURE_VERSION,
                        feature_file=npz_path.name,
                        synthetic=True,
                    )
                )
    return records, tmp_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Phase 3 dataset and build signer-disjoint splits.")
    parser.add_argument("--metadata", type=Path, default=ROOT / "data" / "raw" / "recordings_index.json")
    parser.add_argument("--landmarks-dir", type=Path, default=ROOT / "data" / "landmarks")
    parser.add_argument("--out-splits", type=Path, default=ROOT / "data" / "processed" / "splits.json")
    parser.add_argument("--report", type=Path, default=ROOT / "models" / "reports" / "phase3_dataset_report.json")
    parser.add_argument("--synthetic-dry-run", action="store_true")
    args = parser.parse_args()

    if args.synthetic_dry_run:
        with tempfile.TemporaryDirectory(prefix="signsetu_prep_") as tmp:
            records, landmarks_dir = _build_synthetic_dataset(Path(tmp))
            records = validate_ready_for_training(records, allow_synthetic=True)
            report = _verify_and_split(records, landmarks_dir, is_synthetic=True)
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
            return 0 if report["all_samples_valid"] else 1

    if not args.metadata.exists():
        print(f"Metadata file not found: {args.metadata}. Record clips first or pass --synthetic-dry-run.", file=sys.stderr)
        return 2

    records = validate_ready_for_training(load_recordings_metadata(args.metadata), allow_synthetic=False)
    report = _verify_and_split(records, args.landmarks_dir, is_synthetic=False)

    # Save exact clip assignments privately to gitignored data/processed/
    split_obj = split_by_signer([r for r in records if r.clip_id not in {i["clip_id"] for i in report["invalid_samples"]}])
    args.out_splits.parent.mkdir(parents=True, exist_ok=True)
    args.out_splits.write_text(
        json.dumps(
            {
                "feature_version": FEATURE_VERSION,
                "strategy": split_obj.strategy,
                "train": [r.clip_id for r in split_obj.train],
                "val": [r.clip_id for r in split_obj.val],
                "test": [r.clip_id for r in split_obj.test],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Store clip-level failure details in the ignored processed directory.
    detail_path = args.out_splits.with_name("dataset_invalid_samples.json")
    detail_path.write_text(json.dumps(report["invalid_samples"], indent=2), encoding="utf-8")
    from collections import Counter
    report["invalid_reason_counts"] = dict(Counter(i["reason"] for i in report.pop("invalid_samples")))
    # Save aggregate public-safe report (no private media paths or participant PII).
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["all_samples_valid"] else 1


def _verify_and_split(
    records: list[RecordingMetadata],
    landmarks_dir: Path,
    *,
    is_synthetic: bool,
) -> dict[str, Any]:
    invalid_samples: list[dict[str, Any]] = []
    valid_records: list[RecordingMetadata] = []

    for rec in records:
        if not rec.feature_file:
            invalid_samples.append({"clip_id": rec.clip_id, "reason": "missing_feature_file"})
            continue
        npz_path = landmarks_dir / rec.feature_file
        if not npz_path.is_file():
            invalid_samples.append({"clip_id": rec.clip_id, "reason": "feature_file_not_found"})
            continue
        sample = load_feature_npz(npz_path)
        if not rec.synthetic and sample["detector_input"] != DETECTOR_INPUT_CONTRACT:
            raise ValueError("Unverified detector orientation: re-extract all indexed raw videos into a fresh landmarks directory before preparing the dataset.")
        info = inspect_feature_sample(sample)
        if not (info["shape_ok"] and info["all_finite"] and info["masks_zeroed_ok"] and info["feature_version"] == FEATURE_VERSION):
            invalid_samples.append({"clip_id": rec.clip_id, "reason": "failed_integrity_check", "details": info})
            continue
        if not info["accepted"]:
            invalid_samples.append({"clip_id": rec.clip_id, "reason": "rejected_low_evidence"})
            continue
        valid_records.append(rec)

    split = split_by_signer(valid_records)
    return {
        "report_type": "synthetic_pipeline_dry_run" if is_synthetic else "recorded_phase3_dataset",
        "disclaimer": (
            "Synthetic dry-run ONLY — verifies feature shapes, masks, and disjoint splits. "
            "NOT real human ISL data and NOT included in model training or accuracy claims."
            if is_synthetic
            else "Aggregate statistics for consented recordings. Raw media and consent forms stay private."
        ),
        "feature_version": FEATURE_VERSION,
        "expected_shape": [WINDOW_STEPS, 142],
        "total_input_records": len(records),
        "valid_records": len(valid_records),
        "invalid_or_rejected_count": len(invalid_samples),
        "invalid_samples": invalid_samples,
        "all_samples_valid": len(invalid_samples) == 0 and len(valid_records) > 0,
        "split_summary": split.summary(),
    }


if __name__ == "__main__":
    raise SystemExit(main())
