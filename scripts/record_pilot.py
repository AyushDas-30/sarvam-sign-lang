r"""CLI to probe cameras and record isolated Phase 3 pilot clips locally via OpenCV + MediaPipe.

Raw videos go to data/raw/ and extracted tensors to data/landmarks/ (both gitignored).
Keep signed consent forms separately in data/private/ (also gitignored).

Examples:
    .\.venv\Scripts\python.exe scripts\record_pilot.py --probe-camera
    .\.venv\Scripts\python.exe scripts\record_pilot.py --label HELP --signer S01 --session sess01 --count 15 --consent-recorded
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
from src.vision.recorder import (  # noqa: E402
    open_camera_stream,
    probe_camera_backends,
    record_clip_from_camera,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe cameras or record isolated Phase 3 pilot clips.")
    parser.add_argument(
        "--probe-camera",
        action="store_true",
        help="Check camera indices 0..2 and backends (dshow/msmf/default) without saving any data.",
    )
    parser.add_argument("--label", choices=ALLOWED_PHASE3_LABELS)
    parser.add_argument("--background-subtype", default=None, choices=BACKGROUND_SUBTYPES)
    parser.add_argument("--signer", help="Anonymous signer ID, e.g. S01")
    parser.add_argument("--session", help="Session ID, e.g. sess01")
    parser.add_argument("--count", type=int, default=1, help="Number of clips to record in this session")
    parser.add_argument("--duration", type=float, default=1.2, help="Seconds to record per clip")
    parser.add_argument("--warmup", type=float, default=1.5, help="Countdown seconds before each clip")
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

    if args.probe_camera:
        results = probe_camera_backends(camera_backend=args.camera_backend)
        working = [r for r in results if r["readable"]]
        for r in results:
            print(
                f"index={r['camera_index']} backend={r['backend']} "
                f"opened={r['opened']} readable={r['readable']} "
                f"size={r['width']}x{r['height']}"
            )
        if not working:
            print(
                "No readable camera found. Check privacy shutter, Windows Camera permissions, "
                "or close other apps using the webcam.",
                file=sys.stderr,
            )
            return 1
        first = working[0]
        print(
            f"Recommended: --camera {first['camera_index']} --camera-backend {first['backend']}"
        )
        return 0

    if not args.label or not args.signer or not args.session:
        parser.error("--label, --signer, and --session are required unless --probe-camera is used.")
    if args.count < 1:
        parser.error("--count must be >= 1.")
    if args.label == "BACKGROUND" and not args.background_subtype:
        print(
            "Note: recording BACKGROUND without --background-subtype. "
            f"Suggested values: {', '.join(BACKGROUND_SUBTYPES)}",
            file=sys.stderr,
        )

    if not args.consent_recorded:
        print(
            "REFUSED: Pass --consent-recorded only after obtaining signer consent "
            "(keep consent records privately in data/private/).",
            file=sys.stderr,
        )
        return 2

    cap, selected_backend = open_camera_stream(
        camera_index=args.camera,
        camera_backend=args.camera_backend,
    )
    print(f"Using camera index={args.camera} backend={selected_backend}")

    saved = 0
    existing = load_recordings_metadata(args.metadata_file) if args.metadata_file.exists() else []

    try:
        with MediaPipeLandmarkExtractor(
            hand_model_path=args.hand_model,
            pose_model_path=args.pose_model,
        ) as extractor:
            print(f"Using MediaPipe backend: {extractor.backend}")
            for idx in range(1, args.count + 1):
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
                clip_id = f"{args.signer}_{args.session}_{args.label}_{stamp}"
                banner = f"[{idx}/{args.count}]" if args.count > 1 else None
                try:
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
                        warmup_seconds=args.warmup,
                        camera_index=args.camera,
                        camera_backend=selected_backend,
                        mirrored_preview=not args.no_mirror,
                        orientation=args.orientation,
                        lighting=args.lighting,
                        training_consent_recorded=True,
                        show_preview=not args.no_preview,
                        cap=cap,
                        clip_banner=banner,
                    )
                except KeyboardInterrupt:
                    print(f"Stopped after {saved}/{args.count} saved clip(s).")
                    break

                existing.append(meta)
                save_recordings_metadata(args.metadata_file, existing)
                saved += 1
                print(
                    f"[{idx}/{args.count}] Saved clip={meta.clip_id} label={meta.label} "
                    f"frames={meta.frame_count} fps={meta.fps} "
                    f"accepted={result.accepted} valid_ratio={result.valid_frame_ratio} "
                    f"gap_resets={result.dropped_gap_resets} reason={result.rejection_reason}"
                )
    finally:
        cap.release()
        if not args.no_preview:
            import cv2

            cv2.destroyAllWindows()

    return 0 if saved > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
