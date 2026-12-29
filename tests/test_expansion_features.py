"""Regression tests for optional Phase 1-4 Sarvam expansion integrations (Prism, Dictate, Doc AI, FAQ)."""

from __future__ import annotations

import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest
from pypdf import PdfWriter
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.pipeline.conversation import ConversationPipeline
from src.sarvam.client import SarvamService
from src.sarvam.config import Settings
from src.sarvam.expansion_service import (
    SarvamExpansionService,
    _extract_doc_ai_pages,
    check_document_facts_preserved,
    cosine_similarity,
    validate_pdf_upload,
)
from src.sarvam.mocks import MockFaultConfig, generate_test_wav
from src.sarvam.mocks_expansion import ExpansionFaultConfig
from src.sarvam.schemas_expansion import DocAIJobResult


def _minimal_pdf(pages: int = 1, *, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    if encrypted:
        writer.encrypt("synthetic-test-password")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _settings(**overrides) -> Settings:
    defaults = dict(
        sarvam_api_key="",
        mock_sarvam=True,
        offline_demo_mode=False,
        persist_audio=False,
        enable_prism=False,
        enable_dictate=False,
        enable_doc_ai=False,
        enable_faq_embeddings=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_default_off_feature_flags_block_expansion_endpoints() -> None:
    client = TestClient(create_app(settings=_settings()))
    caps = client.get("/capabilities").json()
    assert caps["features"] == {
        "prism": False,
        "dictate": False,
        "doc_ai": False,
        "faq_embeddings": False,
    }
    draft = client.post("/draft", json={"session_id": "s0", "glosses": ["I", "NEED", "HELP"], "target_lang": "en-IN"}).json()
    assert draft["prism_review"] is None

    wav = generate_test_wav(0.6)
    assert client.post("/dictate", files={"audio": ("r.wav", wav, "audio/wav")}).status_code == 403
    assert client.post(
        "/documents/parse",
        files={"document": ("n.pdf", _minimal_pdf(), "application/pdf")},
        data={"session_id": "s0", "consent_external_processing": "true"},
    ).status_code == 403
    assert client.post("/faq/search", json={"query": "help desk hours"}).status_code == 403


def test_prism_advisory_checks_polarity_numbers_low_conf_and_faults() -> None:
    # Clean draft -> ok, advisory=True
    s = _settings(enable_prism=True)
    svc = SarvamService(s)
    exp = SarvamExpansionService(s, sarvam=svc)
    ok_res = exp.check_draft_with_prism(["I", "NEED", "HELP"], "I need help.")
    assert ok_res.status == "ok" and ok_res.advisory is True and ok_res.intent == "request"

    # Polarity reversal -> needs_review and locks /speak via conversation pipeline
    faults = MockFaultConfig(
        custom_draft_raw=json.dumps({
            "sentence": "I want food.",
            "glosses": ["I", "NO", "FOOD"],
            "requires_confirmation": True,
            "ambiguity_warnings": [],
            "unsupported_concepts": [],
        })
    )
    svc_bad = SarvamService(s, faults=faults)
    client = TestClient(create_app(settings=s, sarvam=svc_bad, expansion=SarvamExpansionService(s, sarvam=svc_bad)))
    bad_draft = client.post("/draft", json={"session_id": "prism-neg", "glosses": ["I", "NO", "FOOD"], "target_lang": "en-IN"}).json()
    assert bad_draft["prism_review"]["status"] == "needs_review"
    assert bad_draft["review_required"] is True
    assert any("polarity" in w.lower() for w in bad_draft["warnings"])
    speak = client.post("/speak", json={
        "session_id": "prism-neg",
        "draft_id": bad_draft["draft_id"],
        "revision": bad_draft["revision"],
        "confirmed": True,
    })
    assert speak.status_code == 400 and speak.json()["error"] == "meaning_review_required"

    # Low confidence -> needs_review
    exp_low = SarvamExpansionService(s, sarvam=svc, faults=ExpansionFaultConfig(prism_low_confidence=True))
    low = exp_low.check_draft_with_prism(["I", "NEED", "HELP"], "I need help.")
    assert low.status == "needs_review" and low.warnings

    # Timeout / rate_limit / malformed -> unavailable (never silent ok!)
    for err_kind in ("timeout", "rate_limit", "malformed"):
        ef = ExpansionFaultConfig(prism_error=err_kind)
        res = SarvamExpansionService(s, sarvam=svc, faults=ef).check_draft_with_prism(["HELP"], "I need help.")
        assert res.status == "unavailable" and res.warnings

    # Live SDK adapter sends ONLY glosses, draft, language, context (no audio/biometrics)
    captured: dict = {}

    class _FakeDecisions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                model="sarvam-prism",
                answers={
                    "polarity_preserved": {"type": "noul", "noul": 0.95},
                    "actor_action_preserved": {"type": "noul", "noul": 0.91},
                    "numbers_preserved": {"type": "noul", "noul": 0.99},
                    "no_omitted_tokens": {"type": "noul", "noul": 0.92},
                    "intent": {"type": "choice", "choice": "request", "confidence": 0.88},
                },
            )

    live_s = _settings(mock_sarvam=False, enable_prism=True, sarvam_api_key="dummy-test-key")
    live_svc = SarvamService(live_s, sdk_client=SimpleNamespace(decisions=_FakeDecisions()))
    live_res = SarvamExpansionService(live_s, sarvam=live_svc).check_draft_with_prism(
        ["ROOM", "204"], "Room 204.", target_lang="en-IN", context="help desk"
    )
    assert live_res.status == "ok" and captured["model"] == "sarvam-prism"
    actor_question = captured["questions"]["actor_action_preserved"]
    assert set(actor_question["criteria"]) == {"true", "false"}
    assert "absent NAME" in actor_question["criteria"]["true"]
    assert set(captured["state"].keys()) == {"glosses", "draft_english", "declared_language", "context"}

    # Offline mode -> unavailable, zero calls
    off_s = _settings(offline_demo_mode=True, enable_prism=True)
    off_f = ExpansionFaultConfig()
    off_res = SarvamExpansionService(off_s, sarvam=SarvamService(off_s), faults=off_f).check_draft_with_prism(["HELP"], "Help.")
    assert off_res.status == "unavailable" and off_f.prism_calls == 0


@pytest.mark.parametrize("score,choice,confidence", [(2.0,"request",0.9),(True,"request",0.9),(float("nan"),"request",0.9),(0.9,"unknown",0.9),(0.9,None,0.9),(0.9,"request",2.0)])
def test_prism_invalid_provider_values_never_pass(score, choice, confidence) -> None:
    settings = _settings(mock_sarvam=False, enable_prism=True, sarvam_api_key="dummy-key")
    answers = {key: {"noul": score} for key in ("polarity_preserved", "actor_action_preserved", "numbers_preserved", "no_omitted_tokens")}
    answers["intent"] = {"choice": choice, "confidence": confidence}
    client = SimpleNamespace(decisions=SimpleNamespace(create=lambda **_: {"answers": answers}))
    service = SarvamExpansionService(settings, sarvam=SarvamService(settings, sdk_client=client))
    result = service.check_draft_with_prism(["HELP"], "Help.")
    assert result.status == "needs_review" and result.warnings


def test_dictate_odia_mapping_and_degraded_raw_contract() -> None:
    settings = _settings(mock_sarvam=False, enable_dictate=True, sarvam_api_key="dummy-key")
    captured = {}
    response = SimpleNamespace(transcript="Room 204", text="Room 500", degraded="finisher_timeout", language_code="or-IN")
    def transcribe(**kwargs):
        captured.update(kwargs)
        return response
    client = SimpleNamespace(dictate=SimpleNamespace(transcribe=transcribe))
    service = SarvamExpansionService(settings, sarvam=SarvamService(settings, sdk_client=client))
    result = service.dictate_audio(generate_test_wav(0.6), language_code="od-IN")
    assert captured["language_code"] == "or-IN"
    assert result.language_code == "od-IN"
    assert result.raw_transcript == result.polished_text == "Room 204"
    response.transcript = ""
    with pytest.raises(Exception) as exc:
        service.dictate_audio(generate_test_wav(0.6), language_code="od-IN")
    assert exc.value.code == "malformed_response"


def test_pdf_structural_validation() -> None:
    kwargs = dict(content_type="application/pdf", max_bytes=2 * 1024 * 1024, max_pages=5)
    assert validate_pdf_upload(_minimal_pdf(5), **kwargs) == 5
    for payload, code in [(b"%PDF-1.7\n/Catalog\n/Pages /Count 99", "invalid_document"), (_minimal_pdf(6), "document_too_many_pages"), (_minimal_pdf(1, encrypted=True), "encrypted_document")]:
        with pytest.raises(Exception) as exc:
            validate_pdf_upload(payload, **kwargs)
        assert exc.value.code == code


def test_live_expansion_denies_nonlocal_and_forwarded_requests() -> None:
    settings = _settings(mock_sarvam=False, enable_faq_embeddings=True)
    client = TestClient(create_app(settings=settings))
    result = client.post("/faq/search", json={"query": "help"})
    assert result.status_code == 403 and result.json()["error"] == "live_expansion_local_only"
    client = TestClient(create_app(settings=settings), base_url="http://127.0.0.1", client=("127.0.0.1", 50500))
    result = client.post("/faq/search", json={"query": "help"}, headers={"X-Forwarded-For": "203.0.113.1"})
    assert result.status_code == 403


def test_live_dictate_requires_explicit_server_side_consent() -> None:
    settings = _settings(mock_sarvam=False, enable_dictate=True, sarvam_api_key="dummy-key")
    calls = []

    def transcribe(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(transcript="Room 204", text="Room 204.", language_code="en-IN", degraded=None)

    service = SarvamService(settings, sdk_client=SimpleNamespace(dictate=SimpleNamespace(transcribe=transcribe)))
    with TestClient(create_app(settings=settings, sarvam=service), base_url="http://127.0.0.1", client=("127.0.0.1", 50500)) as client:
        for data in ({}, {"consent_external_processing": "false"}):
            result = client.post("/dictate", files={"audio": ("reply.wav", generate_test_wav(0.6), "audio/wav")}, data=data)
            assert result.status_code == 400 and result.json()["error"] == "consent_required"
        assert not calls
        result = client.post("/dictate", files={"audio": ("reply.wav", generate_test_wav(0.6), "audio/wav")}, data={"consent_external_processing": "true"})
        assert result.status_code == 200 and len(calls) == 1


def test_expansion_smoke_fixture_and_mock_paths(monkeypatch) -> None:
    from pypdf import PdfReader
    from scripts.smoke_expansion import FEATURES, NOTICE, run_feature, synthetic_pdf

    def forbidden(*_, **__):
        pytest.fail("Mock smoke must never initialize a live SDK")

    monkeypatch.setattr(SarvamService, "_ensure_live_allowed", forbidden)
    text = PdfReader(io.BytesIO(synthetic_pdf())).pages[0].extract_text()
    assert all(line in text for line in NOTICE)
    for feature in FEATURES:
        result = run_feature(_settings(), feature, live=False)
        assert result


def test_prism_smoke_reports_failed_scores_without_raw_payload(monkeypatch) -> None:
    from scripts.smoke_expansion import SmokeFailure, run_feature
    from src.sarvam.schemas_expansion import PrismCheckResult

    outcomes = iter([
        PrismCheckResult(status="needs_review", model="prism", mode="mock", intent="request",
                         confidence=0.42, checks={"polarity_preserved": 0.98, "unexpected": "private"},
                         warnings=["raw payload should not be printed"]),
        PrismCheckResult(status="needs_review", model="prism", mode="mock", intent="negation",
                         confidence=0.9, checks={"polarity_preserved": 0.15}, warnings=["polarity"]),
        PrismCheckResult(status="needs_review", model="prism", mode="mock", intent="statement",
                         confidence=0.9, checks={"actor_action_preserved": 0.15}, warnings=["actor"]),
    ])
    monkeypatch.setattr(SarvamExpansionService, "check_draft_with_prism", lambda *_, **__: next(outcomes))
    with pytest.raises(SmokeFailure, match="prism_good_needs_review") as failure:
        run_feature(_settings(), "prism", live=False)
    details = failure.value.details
    assert details["valid_case"]["intent_confidence"] == 0.42
    assert details["reversed_case"]["checks"]["polarity_preserved"] == 0.15
    assert details["actor_reversed_case"]["checks"]["actor_action_preserved"] == 0.15
    assert "private" not in json.dumps(details) and "raw payload" not in json.dumps(details)


def test_real_doc_page_number_and_order() -> None:
    pages = _extract_doc_ai_pages({"documents": [{"pages": [{"page_num": 5, "blocks": [{"text": "second", "reading_order": 2}, {"text": "first", "reading_order": 1}]}]}]})
    assert pages[0].page == 5 and pages[0].text == "first\nsecond"


def test_document_fact_checker_flags_swapped_rooms_and_negation() -> None:
    source = "Room 204: 18 January 2027; Room 205: 19 January 2027. Do not pay."
    modified = "Room 205: 18 January 2027; Room 204: 19 January 2027. Pay."
    warnings = check_document_facts_preserved(source, modified, modified)
    assert any("association" in warning for warning in warnings)
    assert any("negative instruction" in warning for warning in warnings)


@pytest.mark.parametrize("index,embedding", [(1,[1.0]+[0.0]*767),(0,[0.0]*768),(0,[1.0,0.0]),(0,[True]+[0.0]*767)])
def test_invalid_embedding_contract_is_rejected(index, embedding) -> None:
    settings = _settings(mock_sarvam=False, enable_faq_embeddings=True, sarvam_api_key="dummy-key")
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": [{"index": index,"embedding": embedding}]}))
    with httpx.Client(transport=transport) as http_client:
        service = SarvamExpansionService(settings, sarvam=SarvamService(settings), http_client=http_client)
        with pytest.raises(Exception) as exc:
            service.embed_texts(["help"])
        assert exc.value.code == "malformed_response"


def test_document_reupload_after_delete() -> None:
    client = TestClient(create_app(settings=_settings(enable_doc_ai=True)))
    def upload():
        return client.post("/documents/parse", files={"document": ("n.pdf", _minimal_pdf(), "application/pdf")}, data={"session_id": "doc-retry", "consent_external_processing": "true"})
    first = upload()
    assert first.status_code == 200
    assert client.delete(f"/documents/{first.json()['job_id']}", params={"session_id":"doc-retry"}).json()["removed"] is True
    second = upload()
    assert second.status_code == 200 and second.json()["job_id"] != first.json()["job_id"]


def test_pending_document_can_be_cancelled_locally() -> None:
    settings = _settings(enable_doc_ai=True)
    started, finish = threading.Event(), threading.Event()
    def parse(_bytes, **kwargs):
        started.set()
        assert finish.wait(3)
        assert kwargs["is_cancelled"]()
        return DocAIJobResult(job_id="provider-job", session_id="s", filename="n.pdf", status="cancelled", mode="mock")
    pipeline = ConversationPipeline(settings, expansion=SimpleNamespace(parse_document=parse))
    with ThreadPoolExecutor(max_workers=1) as executor:
        work = executor.submit(pipeline.parse_document, session_id="s", pdf_bytes=b"test", filename="n.pdf", request_id="local-r1")
        try:
            assert started.wait(3)
            assert not pipeline.delete_document_job(session_id="other", job_id="local-r1")
            assert pipeline.delete_document_job(session_id="s", job_id="local-r1")
        finally:
            finish.set()
        with pytest.raises(Exception) as exc:
            work.result(timeout=3)
        assert exc.value.code == "stale_revision"
    assert pipeline.get_document_job(session_id="s", job_id="provider-job") is None


def test_dictate_raw_and_polished_distinct_degraded_and_live_adapter() -> None:
    s = _settings(enable_dictate=True)
    client = TestClient(create_app(settings=s))
    wav = generate_test_wav(0.6)

    for lang in ("en-IN", "hi-IN", "od-IN"):
        r = client.post(
            "/dictate",
            files={"audio": ("reply.wav", wav, "audio/wav")},
            data={"session_id": "d1", "language_code": lang},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["raw_transcript"] != data["polished_text"]
        assert "204" in data["polished_text"] and "2" in data["polished_text"]
        assert data["degraded"] is None

    # Degraded fallback keeps raw transcript and surfaces degraded reason
    svc = SarvamService(s)
    exp_deg = SarvamExpansionService(s, sarvam=svc, faults=ExpansionFaultConfig(dictate_degraded="finisher_timeout"))
    deg = exp_deg.dictate_audio(wav, language_code="en-IN")
    assert deg.degraded == "finisher_timeout" and deg.polished_text == deg.raw_transcript

    # Invalid audio rejected
    assert client.post("/dictate", files={"audio": ("bad.wav", b"not-wav", "audio/wav")}).status_code == 400

    # Live SDK adapter passes vocabulary and preserves raw vs polished
    seen: dict = {}

    class _FakeDictate:
        def transcribe(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(
                request_id="req-1",
                model="dictate-v1-2026-11-05",
                transcript="uh room two zero four",
                text="Room 204.",
                language_code="en-IN",
                degraded=None,
            )

    live_s = _settings(mock_sarvam=False, enable_dictate=True, sarvam_api_key="dummy-test-key")
    live_svc = SarvamService(live_s, sdk_client=SimpleNamespace(dictate=_FakeDictate()))
    live_res = SarvamExpansionService(live_s, sarvam=live_svc).dictate_audio(wav, language_code="en-IN")
    assert live_res.raw_transcript == "uh room two zero four"
    assert live_res.polished_text == "Room 204."
    assert len(seen["vocabulary"]) >= 5
    from sarvamai.types.dictate_vocabulary_entry import DictateVocabularyEntry
    assert all(set(entry) == {"word"} for entry in seen["vocabulary"])
    assert all(DictateVocabularyEntry.model_validate(entry).word == entry["word"] for entry in seen["vocabulary"])


def test_dictate_provider_error_exposes_only_safe_status() -> None:
    settings = _settings(mock_sarvam=False, enable_dictate=True, sarvam_api_key="dummy-key")

    class VendorError(Exception):
        status_code = 400

    def reject(**_):
        raise VendorError("raw provider response with private content")

    service = SarvamExpansionService(settings, sarvam=SarvamService(settings, sdk_client=SimpleNamespace(dictate=SimpleNamespace(transcribe=reject))))
    with pytest.raises(Exception) as failure:
        service.dictate_audio(generate_test_wav(0.6))
    assert failure.value.code == "dictate_provider_http_400"
    assert "private content" not in str(failure.value)


def test_doc_ai_consent_validation_isolation_explain_and_live_polling() -> None:
    s = _settings(enable_doc_ai=True, doc_ai_max_pages=5, doc_ai_max_bytes=1024 * 1024)
    client = TestClient(create_app(settings=s))

    # Missing explicit consent rejected
    r_no_consent = client.post(
        "/documents/parse",
        files={"document": ("notice.pdf", _minimal_pdf(1), "application/pdf")},
        data={"session_id": "doc-s1", "consent_external_processing": "false"},
    )
    assert r_no_consent.status_code == 400 and r_no_consent.json()["error"] == "consent_required"

    # Bad PDF / encrypted / too many pages rejected
    with pytest.raises(Exception):
        validate_pdf_upload(b"not-a-pdf", content_type="application/pdf", max_bytes=1024, max_pages=5)
    with pytest.raises(Exception):
        validate_pdf_upload(_minimal_pdf(1, encrypted=True), content_type="application/pdf", max_bytes=1024, max_pages=5)
    with pytest.raises(Exception):
        validate_pdf_upload(_minimal_pdf(6), content_type="application/pdf", max_bytes=2 * 1024 * 1024, max_pages=5)

    # Valid mock parse + provenance + session isolation + explain
    r_ok = client.post(
        "/documents/parse",
        files={"document": ("exam_notice.pdf", _minimal_pdf(1), "application/pdf")},
        data={"session_id": "doc-s1", "consent_external_processing": "true"},
    )
    assert r_ok.status_code == 200, r_ok.text
    job = r_ok.json()
    job_id = job["job_id"]
    assert job["pages"][0]["page"] == 1 and "18 January 2027" in job["extracted_text"]

    # Cross-session access returns 404
    assert client.get(f"/documents/{job_id}", params={"session_id": "other"}).status_code == 404
    assert client.post(f"/documents/{job_id}/explain", json={"session_id": "other"}).status_code == 404

    # Explain preserves dates/numbers
    exp = client.post(f"/documents/{job_id}/explain", json={"session_id": "doc-s1", "target_lang": "od-IN"})
    assert exp.status_code == 200
    assert "18 January 2027" in exp.json()["plain_language"]
    assert exp.json()["requires_confirmation"] is True

    # Deterministic fact check flags dropped numbers/dates
    warns = check_document_facts_preserved(
        "Exam rescheduled to 18 January 2027 in Room 204.",
        "Exam rescheduled soon.",
        "Exam rescheduled soon.",
    )
    assert any("204" in w for w in warns) and any("date" in w.lower() for w in warns)

    # Teardown / delete clears job
    assert client.delete(f"/documents/{job_id}", params={"session_id": "doc-s1"}).json()["removed"] is True
    assert client.get(f"/documents/{job_id}", params={"session_id": "doc-s1"}).status_code == 404

    # Live SDK polling adapter
    polls = {"n": 0}

    class _FakeDocAi:
        def parse(self, **_kwargs):
            return SimpleNamespace(job_id="job-live-1", status="pending")

        def get_status(self, _jid, **kwargs):
            assert kwargs["request_options"]["max_retries"] == 0
            polls["n"] += 1
            return SimpleNamespace(status="running" if polls["n"] == 1 else "completed")

        def get_results(self, _jid, format="json", **kwargs):
            assert format == "json"
            return {"documents": [{"pages": [{"page_number": 1, "markdown": "Notice Room 204 on 15 January 2027."}]}]}

    live_s = _settings(mock_sarvam=False, enable_doc_ai=True, sarvam_api_key="dummy-key", doc_ai_poll_interval_seconds=0.01)
    live_svc = SarvamService(live_s, sdk_client=SimpleNamespace(doc_ai=_FakeDocAi()))
    live_job = SarvamExpansionService(live_s, sarvam=live_svc).parse_document(
        _minimal_pdf(1),
        filename="live.pdf",
        session_id="ls",
        consent_external_processing=True,
    )
    assert live_job.status == "completed" and polls["n"] == 2 and "Room 204" in live_job.extracted_text


def test_token_factory_faq_grounded_abstention_and_live_embeddings() -> None:
    s = _settings(enable_faq_embeddings=True, faq_min_similarity=0.30)
    client = TestClient(create_app(settings=s))

    # Known question returns cited hit
    hit_resp = client.post("/faq/search", json={"query": "When is the student help desk open?", "explain": True})
    assert hit_resp.status_code == 200
    body = hit_resp.json()
    assert body["abstained"] is False and body["hits"][0]["id"] == "FAQ-01"
    assert "[FAQ-01]" in body["explanation"]

    # Out-of-scope query abstains cleanly
    abs_resp = client.post("/faq/search", json={"query": "quantum thermodynamics orbital decay"})
    assert abs_resp.status_code == 200
    assert abs_resp.json()["abstained"] is True and abs_resp.json()["hits"] == []

    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0

    # Live HTTP embeddings adapter uses /v2/embeddings + task prefixes + api-subscription-key
    captured_req: dict = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_req["url"] = str(request.url)
        captured_req["key_header"] = request.headers.get("api-subscription-key")
        captured_req["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "object": "list",
                "model": "embeddinggemma-2",
                "data": [
                    {"object": "embedding", "index": idx, "embedding": [1.0] + [0.0] * 767}
                    for idx in range(len(captured_req["body"]["input"]))
                ],
            },
        )

    live_s = _settings(mock_sarvam=False, enable_faq_embeddings=True, sarvam_api_key="dummy-key")
    http_client = httpx.Client(transport=httpx.MockTransport(_handler))
    live_exp = SarvamExpansionService(live_s, sarvam=SarvamService(live_s), http_client=http_client)
    vecs = live_exp.embed_texts(["Form 2 location"], task="document", titles=["Forms"])
    assert len(vecs) == 1 and vecs[0] == [1.0] + [0.0] * 767
    assert captured_req["url"].endswith("/v2/embeddings")
    assert captured_req["key_header"] == "dummy-key"
    assert captured_req["body"]["model"] == "embeddinggemma-2"
    assert captured_req["body"]["input"][0].startswith("title: Forms | text: ")


def test_faq_scope_gate_rejects_unrelated_high_similarity(monkeypatch) -> None:
    settings = _settings(enable_faq_embeddings=True, faq_min_similarity=0.35)
    service = SarvamExpansionService(settings, sarvam=SarvamService(settings))
    # Simulate a provider where all query/document pairs have cosine = 1.
    monkeypatch.setattr(service, "embed_texts", lambda texts, **_: [[1.0, 0.0] for _ in texts])
    for query in ("quantum chromodynamics gluon confinement", "help desk quantum physics", "Who is the campus football captain?"):
        result = service.search_faq(query, explain=True)
        assert result.abstained and result.best_similarity == 1.0
        assert result.scope_match_count == 0 and not result.hits and result.explanation is None
    for query in ("When is the student help desk open?", "Help desk hours", "When does the helpdesk close?"):
        result = service.search_faq(query)
        assert not result.abstained and result.scope_match_count == 1
        assert result.hits[0].id == "FAQ-01"
