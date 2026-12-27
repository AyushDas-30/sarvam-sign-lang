"""Phase 1 smoke test CLI for SignSetu conversation pipeline.

Usage:
    python scripts/smoke_conversation.py --mock
    python scripts/smoke_conversation.py --offline
    python scripts/smoke_conversation.py --live [--audio path/to/reply.wav]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.conversation import ConversationPipeline  # noqa: E402
from src.sarvam.config import load_settings  # noqa: E402
from src.sarvam.mocks import generate_test_wav  # noqa: E402
from src.sarvam.offline import list_offline_examples  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run SignSetu Phase 1 conversation smoke test.")
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--mock", action="store_true", help="Zero-network deterministic mock run")
    mode_group.add_argument("--offline", action="store_true", help="Show curated offline demo examples")
    mode_group.add_argument("--live", action="store_true", help="Run real Sarvam API calls (requires SARVAM_API_KEY)")
    parser.add_argument("--lang", default="od-IN", choices=["en-IN", "hi-IN", "od-IN"], help="Target output language")
    parser.add_argument("--glosses", nargs="+", default=["I", "NEED", "HELP"], help="Manual sign tokens")
    parser.add_argument("--audio", type=Path, default=None, help="Optional PCM WAV file for Saaras STT test")
    args = parser.parse_args()

    base = load_settings()

    if args.offline:
        examples = list_offline_examples()
        print(json.dumps({"active_mode": "offline_demo", "examples": examples}, ensure_ascii=False, indent=2))
        return 0

    if args.mock:
        settings = dataclasses.replace(base, mock_sarvam=True, offline_demo_mode=False)
    else:
        if not base.has_api_key:
            print("ERROR: --live requires SARVAM_API_KEY in .env or environment.", file=sys.stderr)
            return 2
        settings = dataclasses.replace(base, mock_sarvam=False, offline_demo_mode=False)

    pipe = ConversationPipeline(settings)
    sid = "smoke-session"

    print(f"=== Mode: {settings.active_mode} | Target: {args.lang} ===")
    draft = pipe.create_draft(session_id=sid, glosses=args.glosses, target_lang=args.lang)
    print(f"Draft sentence : {draft['source_sentence']}")
    print(f"Translated text: {draft['translated_text']}")
    print(f"Warnings       : {draft['warnings']}")

    tts = pipe.speak_confirmed_draft(
        session_id=sid,
        draft_id=draft["draft_id"],
        revision=draft["revision"],
        confirmed=True,
    )
    print(f"TTS generated  : mime={tts.mime_type} voice={tts.voice} b64_len={len(tts.audio_base64)} mode={tts.mode}")

    if args.audio is not None:
        audio_bytes = args.audio.read_bytes()
    else:
        audio_bytes = generate_test_wav(duration_seconds=0.6)
        if args.live:
            print("NOTE: No --audio WAV supplied; sending synthetic tone WAV only to verify upload boundary.")

    stt = pipe.caption_audio(session_id=sid, audio_bytes=audio_bytes, content_type="audio/wav", source_hint=args.lang)
    print(f"Caption        : {stt.transcript} (lang={stt.detected_language}, mode={stt.mode})")

    concepts = pipe.lookup_concepts(caption=stt.transcript)
    print(f"Clips matched  : {len(concepts.clips)} | unsupported={concepts.unsupported_spans} | caption_only={concepts.show_caption_only}")

    teardown = pipe.close_session(sid)
    print(f"Session closed : {teardown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
