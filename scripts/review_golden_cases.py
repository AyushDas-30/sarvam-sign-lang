"""Produce a live or mock golden-case worksheet for independent human review."""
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
from src.sarvam.errors import SarvamIntegrationError  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--mock", action="store_true")
    parser.add_argument("--case", nargs="+", help="Restrict to selected golden case IDs.")
    parser.add_argument("--output", type=Path, help="New Markdown worksheet; existing files are not overwritten.")
    args = parser.parse_args()

    settings = dataclasses.replace(load_settings(), mock_sarvam=args.mock, offline_demo_mode=False, max_retries=0)
    if args.live and not settings.has_api_key:
        parser.error("Live mode requires SARVAM_API_KEY in the private .env.")
    cases = json.loads(settings.golden_cases_path.read_text(encoding="utf-8"))["cases"]
    if args.case:
        unknown = set(args.case) - {c["id"] for c in cases}
        if unknown:
            parser.error(f"Unknown case IDs: {', '.join(sorted(unknown))}")
        cases = [c for c in cases if c["id"] in args.case]
    output = args.output or ROOT / "data" / "private" / f"golden_{settings.active_mode}_review.md"
    if output.exists():
        parser.error("Output already exists. Use a new --output path to avoid overwriting prior results.")
    if output.suffix.lower() != ".md":
        parser.error("Output must be a Markdown file.")
    output.parent.mkdir(parents=True, exist_ok=True)

    pipe = ConversationPipeline(settings)
    successful = 0
    attempted = 0
    max_calls = len(cases) + sum(c["target_lang"] != "en-IN" for c in cases)
    print(f"Mode: {settings.active_mode} | {len(cases)} cases | at most {max_calls} draft/translation requests in live mode | no retries")
    with output.open("x", encoding="utf-8") as report:
        report.write(f"# Golden-case human review ({settings.active_mode})\n\n"
                     "All cases are synthetic fixture inputs. Automated responses are not human approval. "
                     "For each case, compare the source and translation to the expected meaning, including numbers, "
                     "names, polarity, speaker roles and warnings. Enter PASS/FAIL/NEEDS CORRECTION and reviewer notes. "
                     "Do not mark a failed API request or an unreviewed case as passed.\n\n")
        for case in cases:
            attempted += 1
            sid = f"golden-{case['id']}"
            start = len(pipe.sarvam.usage_log)
            report.write(f"## {case['id']} — {case['category']} ({case['target_lang']})\n\n"
                         f"- Glosses: {' '.join(case['glosses'])}\n"
                         f"- Expected intent: {case['expected_intent']}\n"
                         f"- Required concepts: {', '.join(case['must_preserve']) or 'None'}\n")
            stop = False
            try:
                draft = pipe.create_draft(session_id=sid, glosses=case["glosses"], target_lang=case["target_lang"])
                successful += 1
                report.write(f"- Source sentence: {draft['source_sentence']}\n"
                             f"- Translation: {draft['translated_text']}\n"
                             f"- Warnings: {json.dumps(draft['warnings'], ensure_ascii=False)}\n"
                             f"- Unsupported concepts: {json.dumps(draft['unsupported_concepts'], ensure_ascii=False)}\n"
                             f"- Confirmation required: {draft['requires_confirmation']}\n"
                             f"- Meaning review required before TTS: {draft['review_required']}\n")
                print(f"{case['id']}: response received; human review pending")
            except SarvamIntegrationError as exc:
                report.write(f"- API/validation error: {exc.code}: {exc}\n")
                print(f"{case['id']}: {exc.code}")
                # Stop on account/network/rate-limit issues rather than spending more.
                stop = exc.code in {"auth_error", "credits_depleted", "network_blocked", "rate_limited", "timeout", "sarvam_error"}
            finally:
                pipe.close_session(sid)
                events = [event.model_dump() for event in pipe.sarvam.usage_log[start:]]
                report.write(f"- Service events: `{json.dumps(events, ensure_ascii=False)}`\n"
                             "- Human review: PENDING\n- Reviewer notes:\n\n")
                report.flush()
            if stop:
                break
        report.write(f"## Summary\n\nAttempted cases: {attempted}/{len(cases)}. Responses received: {successful}. "
                     "Human reviewed: 0.\n")
    print(f"Saved review worksheet: {output}")
    return 0 if successful == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
