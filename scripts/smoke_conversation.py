"""Phase 1 smoke test CLI for SignSetu conversation pipeline.

Usage:
    python scripts/smoke_conversation.py --mock
    python scripts/smoke_conversation.py --offline
    python scripts/smoke_conversation.py --live [--audio path/to/reply.wav]
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.conversation import ConversationPipeline  # noqa: E402
from src.sarvam.config import default_voice_for_model, load_settings  # noqa: E402
from src.sarvam.errors import SarvamIntegrationError  # noqa: E402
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
    stage_group = parser.add_mutually_exclusive_group()
    stage_group.add_argument("--draft-only", action="store_true", help="Test drafting/translation only, without TTS or STT")
    stage_group.add_argument("--tts-only", action="store_true", help="Test draft, translation and TTS without sending audio to STT")
    stage_group.add_argument("--stt-only", action="store_true", help="Transcribe one supplied WAV without drafting, translating or synthesizing")
    parser.add_argument("--tts-output", type=Path, default=None, help="Explicitly save generated WAV for listening")
    parser.add_argument("--tts-text", help="With --tts-only, synthesize this explicitly supplied text directly, without drafting/translation")
    parser.add_argument("--no-retries", action="store_true", help="Disable automatic retries for controlled smoke tests")
    args = parser.parse_args()
    if args.tts_output and (args.draft_only or args.stt_only or args.offline or args.tts_output.suffix.lower() != ".wav"):
        parser.error("--tts-output requires a TTS run and a .wav output path")
    if args.tts_text is not None and (not args.tts_only or args.offline or not args.tts_text.strip()):
        parser.error("--tts-text requires --tts-only and nonempty text")
    if args.stt_only and (args.offline or args.audio is None or not args.audio.is_file()):
        parser.error("--stt-only requires an existing --audio WAV file")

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

    if args.no_retries:
        settings = dataclasses.replace(settings, max_retries=0)

    pipe = ConversationPipeline(settings)
    sid = "smoke-session"

    try:
        print(f"=== Mode: {settings.active_mode} | Target: {args.lang} ===")
        if args.stt_only:
            stt = pipe.caption_audio(session_id=sid, audio_bytes=args.audio.read_bytes(),
                                     content_type="audio/wav", source_hint=args.lang)
            print(f"Caption        : {stt.transcript} (lang={stt.detected_language}, mode={stt.mode})")
            return 0
        if args.tts_text is not None:
            tts = pipe.sarvam.synthesize_speech(args.tts_text, language_code=args.lang,
                                                voice=default_voice_for_model(settings.tts_model, args.lang))
        else:
            draft = pipe.create_draft(session_id=sid, glosses=args.glosses, target_lang=args.lang)
            print(f"Draft sentence : {draft['source_sentence']}")
            print(f"Translated text: {draft['translated_text']}")
            print(f"Warnings       : {draft['warnings']}")
            print(f"Meaning review : {'required before speech' if draft['review_required'] else 'normal confirmation'}")
            if args.draft_only:
                return 0

            tts = pipe.speak_confirmed_draft(
                session_id=sid,
                draft_id=draft["draft_id"],
                revision=draft["revision"],
                confirmed=True,
            )
        print(f"TTS generated  : mime={tts.mime_type} voice={tts.voice} b64_len={len(tts.audio_base64)} mode={tts.mode}")
        print(f"Provider speaker: {tts.voice}")
        if args.tts_output is not None:
            args.tts_output.parent.mkdir(parents=True, exist_ok=True)
            args.tts_output.write_bytes(base64.b64decode(tts.audio_base64, validate=True))
            print(f"TTS output saved: {args.tts_output}")
        if args.tts_only:
            return 0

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
        return 0
    except SarvamIntegrationError as exc:
        print(f"ERROR: {exc.code}: {exc}", file=sys.stderr)
        print(f"Recovery: {exc.recovery_action}", file=sys.stderr)
        return 1
    finally:
        teardown = pipe.close_session(sid)
        print(f"Session closed : {teardown}")
        # Service events are not exact provider request counts (retries/cache/bypass).
        print("Usage events   : " + json.dumps([event.model_dump() for event in pipe.sarvam.usage_log]))


if __name__ == "__main__":
    raise SystemExit(main())
