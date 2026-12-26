r"""CLI to record isolated Phase 3 pilot clips locally via OpenCV + MediaPipe.

Raw videos go to data/raw/ and extracted tensors to data/landmarks/ (both gitignored).
Keep signed consent forms separately in data/private/ (also gitignored).

Example:
    .\.venv\Scripts\python.exe scripts\record_pilot.py --label HELP --signer S01 --session sess01 --consent-recorded
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.vision.extractor import MediaPipeLandmarkExtractor  # noqa: E402
from src.vision.metadata import (  # noqa: E402
    ALLOWED_PHASE3_LABELS,
    BACKGROUND_SUBTYPES,
    load_recordings_metadata,
    save_recordings_metadata,
)
from src.vision.recorder import record_clip_from_camera  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Record one isolated Phase 3 pilot clip.")
    parser.add_argument("--label", required=True, choices=ALLOWED_PHASE3_LABELS)
    parser.add_argument("--background-subtype", default=None, choices=BACKGROUND_SUBTYPES)
    parser.add_argument("--signer", required=True, help="Anonymous signer ID, e.g. S01")
    parser.add_argument("--session", required=True, help="Session ID, e.g. sess01")
    parser.add_argument("--duration", type=float, default=1.2, help="Seconds to record")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--camera-backend", default="auto", choices=["auto", "dshow", "msmf"])
    parser.add_argument("--orientation", default="front")
    parser.add_argument("--lighting", default="indoor_even")
    parser.add_argument("--no-mirror", action="store_true")
    parser.add_argument("--no-preview", action="store_true")
    parser.add_argument("--consent-recorded", action="store_true", help="Confirm consent recorded in data/private/")
    parser.add_argument(
        "--hand-model",
        type=Path,
        default=ROOT / "models" / "mediapipe" / "hand_landmarker.task",
        help="Path to hand_landmarker.task (required for MediaPipe Tasks API)",
    )
    parser.add_argument(
        "--pose-model",
        type=Path,
        default=ROOT / "models" / "mediapipe" / "pose_landmarker_lite.task",
        help="Path to pose_landmarker_lite.task (required for MediaPipe Tasks API)",
    )
    parser.add_argument(
        "--metadata-file",
        type=Path,
        default=ROOT / "data" / "raw" / "recordings_index.json",
    )
    args = parser.parse_args()

    if not args.consent_recorded:
        print(
            "REFUSED: Pass --consent-recorded only after obtaining signer consent "
            "(keep consent records privately in data/private/).",
            file=sys.stderr,
        )
        return 2

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    clip_id = f"{args.signer}_{args.session}_{args.label}_{stamp}"

    with MediaPipeLandmarkExtractor(
        hand_model_path=args.hand_model,
        pose_model_path=args.pose_model,
    ) as extractor:
        print(f"Using MediaPipe backend: {extractor.backend}")
        meta, result = record_clip_from_camera(
            extractor=extractor,
            clip_id=clip_id,
            label=args.label,
            signer_id=args.signer,
            session_id=args.session,
            raw_dir=ROOT / "data" / "raw",
            landmarks_dir=ROOT / "data" / "landmarks",
            background_subtype=args.background_subtype,
            duration_seconds=args.duration,
            camera_index=args.camera,
            camera_backend=args.camera_backend,
            mirrored_preview=not args.no_mirror,
            orientation=args.orientation,
            lighting=args.lighting,
            training_consent_recorded=True,
            show_preview=not args.no_preview,
        )

    existing = load_recordings_metadata(args.metadata_file) if args.metadata_file.exists() else []
    existing.append(meta)
    save_recordings_metadata(args.metadata_file, existing)

    print(
        f"Saved clip={meta.clip_id} label={meta.label} frames={meta.frame_count} "
        f"accepted={result.accepted} valid_ratio={result.valid_frame_ratio} "
        f"gap_resets={result.dropped_gap_resets} reason={result.rejection_reason}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
