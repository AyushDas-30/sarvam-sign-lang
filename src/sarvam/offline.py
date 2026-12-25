"""Curated synthetic offline examples (strictly separate from mock tests and live mode)."""

from __future__ import annotations

from typing import Any

OFFLINE_EXAMPLES: list[dict[str, Any]] = [
    {
        "id": "offline-help-odia",
        "label": "College Help Desk — Request in Odia (Recorded Example)",
        "mode": "offline_demo",
        "live_recognition": False,
        "live_synthesis": False,
        "disclaimer": (
            "Offline curated example only. No live camera recognition, translation, "
            "or speech synthesis occurred."
        ),
        "glosses": ["I", "NEED", "HELP"],
        "source_sentence": "I need help.",
        "target_lang": "od-IN",
        "translated_text": "ମୋତେ ସାହାଯ୍ୟ ଦରକାର।",
        "staff_reply_caption": "ଆପଣଙ୍କର ଆପଏଣ୍ଟମେଣ୍ଟ ଗୁରୁବାର ଅପରାହ୍ନକୁ ଘୁଞ୍ଚାଯାଇଛି।",
        "staff_reply_english": "Your appointment has been rescheduled to Thursday afternoon.",
        "supported_clip_ids": [],
        "unsupported_spans": ["appointment", "rescheduled", "Thursday afternoon"],
    },
    {
        "id": "offline-form-hindi",
        "label": "College Help Desk — Form & Room in Hindi (Recorded Example)",
        "mode": "offline_demo",
        "live_recognition": False,
        "live_synthesis": False,
        "disclaimer": (
            "Offline curated example only. No live camera recognition, translation, "
            "or speech synthesis occurred."
        ),
        "glosses": ["I", "NEED", "FORM", "2"],
        "source_sentence": "I need form 2.",
        "target_lang": "hi-IN",
        "translated_text": "मुझे फॉर्म 2 चाहिए।",
        "staff_reply_caption": "कृपया कमरा 204 में फॉर्म जमा करें।",
        "staff_reply_english": "Please submit the form in room 204.",
        "supported_clip_ids": [],
        "unsupported_spans": ["submit", "room 204"],
    },
    {
        "id": "offline-negation-english",
        "label": "College Help Desk — Negation Check (Recorded Example)",
        "mode": "offline_demo",
        "live_recognition": False,
        "live_synthesis": False,
        "disclaimer": (
            "Offline curated example only. No live camera recognition, translation, "
            "or speech synthesis occurred."
        ),
        "glosses": ["I", "NO", "NEED", "WATER"],
        "source_sentence": "I do not need water.",
        "target_lang": "en-IN",
        "translated_text": "I do not need water.",
        "staff_reply_caption": "Okay, no problem. Let me know if you need anything else.",
        "staff_reply_english": "Okay, no problem. Let me know if you need anything else.",
        "supported_clip_ids": [],
        "unsupported_spans": ["no problem", "anything else"],
    },
]


def list_offline_examples() -> list[dict[str, Any]]:
    return [dict(item) for item in OFFLINE_EXAMPLES]


def get_offline_example(example_id: str) -> dict[str, Any] | None:
    for item in OFFLINE_EXAMPLES:
        if item["id"] == example_id:
            return dict(item)
    return None
