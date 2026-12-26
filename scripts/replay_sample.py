r"""Replay and verify one extracted sample per class (shapes, masks, finiteness).

Example:
    .\.venv\Scripts\python.exe scripts\replay_sample.py --landmarks-dir data\landmarks
    .\.venv\Scripts\python.exe scripts\replay_sample.py --synthetic-dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.vision.features import extract_window_features, make_synthetic_frame_sequence  # noqa: E402
from src.vision.metadata import ALLOWED_PHASE3_LABELS  # noqa: E402
from src.vision.recorder import inspect_feature_sample, load_feature_npz, save_feature_npz  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect and replay one landmark sample per class.")
    parser.add_argument("--landmarks-dir", type=Path, default=ROOT / "data" / "landmarks")
    parser.add_argument("--synthetic-dry-run", action="store_true", help="Generate temporary synthetic samples to verify pipeline")
    args = parser.parse_args()

    if args.synthetic_dry_run:
        import tempfile

        with tempfile.TemporaryDirectory(prefix="signsetu_replay_") as tmp:
            tmp_dir = Path(tmp)
            summaries = []
            for idx, label in enumerate(ALLOWED_PHASE3_LABELS):
                frames = make_synthetic_frame_sequence(label, seed=idx + 1, hide_left_hand=(label == "YES"))
                res = extract_window_features(frames)
                npz_path = save_feature_npz(
                    tmp_dir / f"syn_{label}.npz",
                    res,
                    label=label,
                    clip_id=f"SYN_{label}_001",
                    recording_id=f"SYN_{label}_001",
                    signer_id="SYN01",
                    session_id="dryrun",
                    synthetic=True,
                )
                summaries.append(inspect_feature_sample(load_feature_npz(npz_path)))
            print(json.dumps({"mode": "synthetic_dry_run", "samples": summaries}, indent=2))
            ok = all(s["shape_ok"] and s["all_finite"] and s["masks_zeroed_ok"] for s in summaries)
            return 0 if ok else 1

    if not args.landmarks_dir.exists():
        print(f"No landmarks directory found at {args.landmarks_dir}. Record clips first or pass --synthetic-dry-run.", file=sys.stderr)
        return 2

    by_label: dict[str, dict[str, object]] = {}
    for npz_path in sorted(args.landmarks_dir.glob("*.npz")):
        sample = load_feature_npz(npz_path)
        label = str(sample["label"])
        if label not in by_label:
            by_label[label] = inspect_feature_sample(sample)

    if not by_label:
        print(f"No .npz samples found in {args.landmarks_dir}.", file=sys.stderr)
        return 2

    print(json.dumps({"mode": "recorded", "samples": [by_label[k] for k in sorted(by_label)]}, indent=2))
    ok = all(s["shape_ok"] and s["all_finite"] and s["masks_zeroed_ok"] for s in by_label.values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
