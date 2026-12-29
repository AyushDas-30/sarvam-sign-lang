"""Bounded, private-by-default smoke checks for optional Sarvam products.

Mock mode tests all four with no outbound calls; live mode requires one
explicitly selected product and sends only synthetic content (or a consented
scripted WAV). Never loads a recognition model or prints provider payloads.
"""
from __future__ import annotations

import argparse
import dataclasses
import io
import json
import re
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from src.app.main import create_app
from src.sarvam.client import SarvamService
from src.sarvam.config import load_settings
from src.sarvam.expansion_service import SarvamExpansionService
from src.sarvam.mocks import generate_test_wav

FEATURES = ("prism", "dictate", "doc_ai", "faq_embeddings")
NOTICE = (
    "SYNTHETIC CAMPUS NOTICE - NOT A REAL POLICY",
    "Semester examination rescheduled from 12 January 2027 to 18 January 2027.",
    "Report to Academic Office Room 204 with Form 2 by 4:00 PM on 15 January 2027.",
)


def synthetic_pdf() -> bytes:
    """A real, text-bearing PDF (not an empty page or a private notice)."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 11 Tf 36 730 Td 18 TL " + " T* ".join(f"({line}) Tj" for line in NOTICE) + " ET").encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class SmokeFailure(Exception):
    def __init__(self, code: str, *, details: dict | None = None):
        super().__init__(code)
        self.details = details or {}


def prism_diagnostics(result) -> dict:
    """Only normalized scores, fixed labels, and validated intent; no raw payload."""
    return {
        "status": result.status,
        "intent": result.intent if result.intent in {"request", "question", "statement", "acknowledgment", "negation", "ambiguous"} else None,
        "intent_confidence": result.confidence,
        "checks": {key: result.checks.get(key) for key in (
            "polarity_preserved", "actor_action_preserved", "numbers_preserved", "no_omitted_tokens",
        )},
        "latency_ms": result.latency_ms,
    }


def require(condition: bool, code: str) -> None:
    if not condition:
        raise SmokeFailure(code)


def response_json(response, mode: str) -> dict:
    result = response.json()
    if response.status_code != 200:
        # Do not expose provider messages, request bodies, or exception details.
        error = result.get("error", "http_error") if isinstance(result, dict) else "http_error"
        safe = error if isinstance(error, str) and re.fullmatch(r"[a-z0-9_]{1,60}", error) else "http_error"
        raise SmokeFailure(f"HTTP_{response.status_code}_{safe}")
    require(result.get("mode") == mode, "wrong_mode")
    return result


def run_feature(base, feature: str, *, live: bool, audio: Path | None = None) -> dict:
    mode = "live" if live else "mock"
    settings = dataclasses.replace(
        base, mock_sarvam=not live, offline_demo_mode=False, persist_audio=False,
        max_retries=0, app_host="127.0.0.1",
        **{f"enable_{f}": f == feature for f in FEATURES},
    )
    # Prevent accidental disclosure via an environment-overridden destination.
    if live and feature == "faq_embeddings":
        require(settings.embeddings_url == "https://api.sarvam.ai/v2/embeddings", "unexpected_embeddings_url")
    sarvam = SarvamService(settings)
    expansion = SarvamExpansionService(settings, sarvam=sarvam)
    if feature == "prism":
        # Isolate the provider from the separate 105B draft call. The /draft
        # integration and /speak confirmation gate are covered by regression tests.
        good = expansion.check_draft_with_prism(["I", "NEED", "HELP"], "I need help.")
        details = {"threshold": settings.prism_confidence_threshold, "valid_case": prism_diagnostics(good)}
        if good.mode != mode or not good.advisory or good.status not in {"ok", "needs_review"}:
            raise SmokeFailure(f"prism_good_{good.status}", details=details)
        bad = expansion.check_draft_with_prism(["I", "NO", "FOOD"], "I want food.")
        details["reversed_case"] = prism_diagnostics(bad)
        polarity = bad.checks.get("polarity_preserved")
        actor_bad = expansion.check_draft_with_prism(["I", "NEED", "WATER"], "You need water.")
        details["actor_reversed_case"] = prism_diagnostics(actor_bad)
        actor_score = actor_bad.checks.get("actor_action_preserved")
        if good.status != "ok":
            raise SmokeFailure(f"prism_good_{good.status}", details=details)
        if not (bad.mode == mode and bad.advisory and bad.status == "needs_review" and bool(bad.warnings)
                and type(polarity) in (int, float) and polarity < settings.prism_confidence_threshold):
            raise SmokeFailure("prism_reversed_polarity_not_detected", details=details)
        if not (actor_bad.mode == mode and actor_bad.advisory and actor_bad.status == "needs_review" and bool(actor_bad.warnings)
                and type(actor_score) in (int, float) and actor_score < settings.prism_confidence_threshold):
            raise SmokeFailure("prism_reversed_actor_not_detected", details=details)
        return {"valid_draft": good.status, "reversed_polarity": bad.status, "advisory": True, **details}

    sid = f"expansion-smoke-{uuid.uuid4().hex}"
    with TestClient(create_app(settings=settings, sarvam=sarvam, expansion=expansion),
                    base_url="http://127.0.0.1", client=("127.0.0.1", 50001),
                    raise_server_exceptions=False) as client:
        if feature == "dictate":
            if live:
                require(audio is not None and audio.is_file(), "consented_wav_required")
                require(audio.stat().st_size <= settings.max_audio_bytes, "audio_too_large")
                payload = audio.read_bytes()
            else:
                payload = generate_test_wav(0.6)
            result = response_json(client.post("/dictate", files={"audio": ("scripted.wav", payload, "audio/wav")},
                                   data={"session_id": sid, "language_code": "en-IN", "consent_external_processing": "true"}), mode)
            require(bool(result.get("raw_transcript", "").strip()) and bool(result.get("polished_text", "").strip()), "missing_transcript")
            require(not result.get("degraded"), "dictate_degraded")
            polished = result["polished_text"].casefold()
            require("room" in polished and "204" in polished and re.search(r"\bform\s+2\b", polished) is not None, "dictate_expected_facts_missing")
            return {"raw_present": True, "polished_present": True, "scripted_numbers_present": True, "human_review_pending": live}
        if feature == "doc_ai":
            pdf = synthetic_pdf()
            result = response_json(client.post("/documents/parse", files={"document": ("synthetic_notice.pdf", pdf, "application/pdf")},
                                   data={"session_id": sid, "language": "en-IN", "consent_external_processing": "true"}), mode)
            job = result["job_id"]
            try:
                require(result.get("status") == "completed" and result.get("page_count") == 1, "document_incomplete")
                require({p["page"] for p in result["pages"]} == {1}, "document_page_mismatch")
                content = result["extracted_text"].casefold()
                require(all(fact in content for fact in ("204", "form 2", "12 january 2027", "18 january 2027", "15 january 2027")), "document_expected_facts_missing")
                require(client.get(f"/documents/{job}", params={"session_id": "other-session"}).status_code == 404, "cross_session_access")
            finally:
                deletion = client.delete(f"/documents/{job}", params={"session_id": sid})
                require(deletion.status_code == 200 and deletion.json().get("removed") is True, "local_document_cleanup_failed")
            require(client.get(f"/documents/{job}", params={"session_id": sid}).status_code == 404, "deleted_document_visible")
            return {"one_page": True, "facts_present": True, "session_isolation": True, "local_cleanup": True, "provider_deletion_verified": False}
        if feature == "faq_embeddings":
            def search(query):
                return response_json(client.post("/faq/search", json={"query": query, "top_k": 3, "explain": False}), mode)
            def scores(result):
                return {key: result.get(key) for key in ("threshold", "best_similarity", "scope_match_count", "abstained")}
            hit = search("When is the student help desk open?")
            unrelated = search("Quantum chromodynamics gluon confinement")
            paraphrase = search("Help desk hours")
            details = {"known_case": scores(hit), "unrelated_case": scores(unrelated), "paraphrase_case": scores(paraphrase)}
            if hit.get("abstained") or not hit.get("hits"):
                raise SmokeFailure("faq_known_query_abstained", details=details)
            if hit["hits"][0]["id"] != "FAQ-01" or not hit["hits"][0]["citation"]:
                raise SmokeFailure("faq_wrong_top_hit", details=details)
            if unrelated.get("abstained") is not True or unrelated.get("hits") or unrelated.get("explanation"):
                raise SmokeFailure("faq_unrelated_query_not_abstained", details=details)
            if paraphrase.get("abstained") or not paraphrase.get("hits") or paraphrase["hits"][0]["id"] != "FAQ-01":
                raise SmokeFailure("faq_paraphrase_not_matched", details=details)
            return {"top_id": "FAQ-01", "citation_present": True, "unrelated_abstained": True, "multilingual_calibration_pending": True, **details}
    raise SmokeFailure("unsupported_feature")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--mock", action="store_true")
    modes.add_argument("--live", action="store_true")
    parser.add_argument("--feature", choices=(*FEATURES, "all"), default="all")
    parser.add_argument("--audio", type=Path, help="English WAV: Please go to room 204 and submit form 2.")
    parser.add_argument("--consent-audio", action="store_true", help="Confirm authorization to send this scripted recording to Sarvam Dictate")
    args = parser.parse_args()
    if args.live and args.feature == "all":
        parser.error("Live runs require one explicit --feature; no automatic paid batch.")
    if args.audio or args.consent_audio or (args.live and args.feature == "dictate"):
        if not (args.live and args.feature == "dictate" and args.audio and args.consent_audio and args.audio.is_file()):
            parser.error("Live Dictate requires an existing --audio WAV and --consent-audio; never use personal/private speech.")
    base = load_settings()
    if args.live and not base.has_api_key:
        parser.error("SARVAM_API_KEY missing from local environment/.env.")
    success = True
    for feature in FEATURES if args.feature == "all" else (args.feature,):
        started = time.perf_counter()
        report = {"feature": feature, "mode": "live" if args.live else "mock"}
        try:
            report.update(run_feature(base, feature, live=args.live, audio=args.audio))
            report["status"] = "PASS"
        except SmokeFailure as exc:
            report.update(exc.details, status="FAIL", reason=str(exc))
            success = False
        except Exception as exc:
            report.update(status="FAIL", reason=type(exc).__name__)
            success = False
        report["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
        print(json.dumps(report, ensure_ascii=True), flush=True)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
