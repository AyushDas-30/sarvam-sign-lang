"""Regression tests for actual meaning failures and the manual-review gate."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app
from src.sarvam.client import SarvamService
from src.sarvam.config import Settings
from src.sarvam.meaning import check_meaning, generated_advisories, numeric_ids
from src.sarvam.mocks import MockFaultConfig


@pytest.mark.parametrize("glosses,lang,source,target,correct_source,correct_target,issue", [
    (["NAME", "AARAV", "I", "NEED", "FORM"], "en-IN",
     "Aarav, I need a form.", "Aarav, I need a form.",
     "My name is Aarav. I need a form.", "My name is Aarav. I need a form.", "speaker's name"),
    (["NO", "FOOD", "WATER", "PLEASE"], "hi-IN",
     "No food, water, please.", "\u0915\u094b\u0908 \u092d\u094b\u091c\u0928, \u092a\u093e\u0928\u0940, \u0915\u0943\u092a\u092f\u093e \u0928\u0939\u0940\u0902\u0964",
     "No food. Water, please.", "\u0916\u093e\u0928\u093e \u0928\u0939\u0940\u0902 \u091a\u093e\u0939\u093f\u090f\u0964 \u092a\u093e\u0928\u0940 \u091a\u093e\u0939\u093f\u090f\u0964", "Negation scope"),
    (["I", "NEED", "OFFICE", "HELP", "PRIYA", "12"], "od-IN",
     "I need office help, Priya 12.", "\u0b2e\u0b4b\u0b24\u0b47 \u0b38\u0b3e\u0b39\u0b3e\u0b2f\u0b4d\u0b5f, \u0b2a\u0b4d\u0b30\u0b3f\u0b5f\u0b3e 12 \u0b2c\u0b30\u0b4d\u0b37\u0b30\u0964",
     "I need office help, Priya 12.", "\u0b2e\u0b4b\u0b24\u0b47 \u0b38\u0b3e\u0b39\u0b3e\u0b2f\u0b4d\u0b5f, \u0b2a\u0b4d\u0b30\u0b3f\u0b5f\u0b3e 12\u0964", "introduce an age"),
    (["I", "NEED", "FORM", "2"], "en-IN",
     "I need to form two.", "I need to form two.", "I need form 2.", "I need form 2.", "numeric identifiers"),
    (["YES", "I", "UNDERSTAND"], "en-IN",
     "I understand.", "I understand.", "Yes, I understand.", "Yes, I understand.", "YES acknowledgment"),
])
def test_risky_draft_requires_corrected_pair(monkeypatch, glosses, lang, source, target, correct_source, correct_target, issue):
    settings = Settings(mock_sarvam=True)
    faults = MockFaultConfig(custom_draft_raw=json.dumps({
        "sentence": source, "glosses": glosses, "requires_confirmation": True,
        "ambiguity_warnings": [], "unsupported_concepts": [],
    }))
    svc = SarvamService(settings, faults=faults)
    monkeypatch.setattr(svc, "translate", lambda *args, **kwargs: SimpleNamespace(translated_text=target))
    client = TestClient(create_app(settings=settings, sarvam=svc))
    draft = client.post("/draft", json={"session_id": "risk", "glosses": glosses, "target_lang": lang}).json()
    assert draft["review_required"]
    assert any(issue in warning for warning in draft["warnings"])
    base = {"session_id": "risk", "draft_id": draft["draft_id"], "revision": draft["revision"]}
    for override in (None, correct_target):
        response = client.post("/speak", json={**base, "confirmed": True, "override_text": override})
        assert response.status_code == 400
        assert response.json()["error"] == "meaning_review_required"
    unchanged = client.post("/draft/review", json={**base, "source_sentence": source, "translated_text": target, "meaning_confirmed": True})
    assert unchanged.status_code == 400
    assert unchanged.json()["error"] == "meaning_correction_required"
    no_consent = client.post("/draft/review", json={**base, "source_sentence": correct_source, "translated_text": correct_target})
    assert no_consent.status_code == 400
    assert faults.call_counts.get("tts", 0) == 0
    reviewed = client.post("/draft/review", json={**base, "source_sentence": correct_source, "translated_text": correct_target, "meaning_confirmed": True})
    assert reviewed.status_code == 200, reviewed.json()
    approved = reviewed.json()
    assert approved["manually_reviewed"] and not approved["review_required"]
    assert approved["draft_id"] != draft["draft_id"]
    assert approved["source_sentence"] == correct_source
    assert approved["translated_text"] == correct_target
    assert faults.call_counts.get("tts", 0) == 0
    assert client.post("/speak", json={**base, "confirmed": True}).status_code == 409
    approved_base = {**base, "draft_id": approved["draft_id"]}
    assert client.post("/speak", json={**approved_base, "confirmed": False}).status_code == 400
    assert client.post("/speak", json={**approved_base, "confirmed": True}).status_code == 200
    assert faults.call_counts.get("tts", 0) == 1


def test_advisory_requires_review_but_verified_unchanged_text_allowed():
    settings = Settings(mock_sarvam=True)
    svc = SarvamService(settings, faults=MockFaultConfig(custom_draft_raw=json.dumps({
        "sentence": "I need help.", "glosses": ["I", "NEED", "HELP"],
        "ambiguity_warnings": ["Type of help unspecified."], "requires_confirmation": True,
    })))
    client = TestClient(create_app(settings=settings, sarvam=svc))
    draft = client.post("/draft", json={"session_id": "s", "glosses": ["I", "NEED", "HELP"], "target_lang": "en-IN"}).json()
    base = {"session_id": "s", "draft_id": draft["draft_id"], "revision": draft["revision"]}
    assert draft["review_required"]
    assert client.post("/speak", json={**base, "confirmed": True}).status_code == 400
    review = {**base, "source_sentence": "I need help.", "translated_text": "I need help.", "meaning_confirmed": True}
    assert client.post("/draft/review", json={**review, "session_id": "other"}).status_code == 404
    approved = client.post("/draft/review", json=review)
    assert approved.status_code == 200
    assert not approved.json()["review_required"]
    assert client.post("/draft/review", json=review).status_code == 409


def test_unknown_cannot_be_reviewed_away():
    client = TestClient(create_app(settings=Settings(mock_sarvam=True)))
    draft = client.post("/draft", json={"session_id": "s", "glosses": ["UNKNOWN"], "target_lang": "en-IN"}).json()
    r = client.post("/draft/review", json={"session_id": "s", "draft_id": draft["draft_id"],
        "revision": draft["revision"], "source_sentence": "Hello.", "translated_text": "Hello.", "meaning_confirmed": True})
    assert r.status_code == 400
    assert r.json()["error"] == "unknown_token"


def test_numeric_digits_and_gender_advisory():
    assert numeric_ids("Room 0204, \u0968\u0966\u096a, \u0b67\u0b68") == {"0204", "204", "12"}
    assert check_meaning(["ROOM", "204"], "Room 204.", "Room 205.", "en-IN")
    assert generated_advisories("I help you.", "\u092e\u0948\u0902 \u0906\u092a\u0915\u0940 \u092e\u0926\u0926 \u0915\u0930\u0924\u0940 \u0939\u0942\u0901\u0964", "hi-IN")
