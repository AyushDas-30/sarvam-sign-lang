"""Deterministic, zero-network mocks for Prism, Dictate, Document AI, and Token Factory Embeddings."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

from src.sarvam.errors import (
    AuthError,
    DepletedCreditsError,
    MalformedResponseError,
    RateLimitError,
    TimeoutError_,
)
from src.sarvam.meaning import numeric_ids
from src.sarvam.schemas_expansion import DocAIPageBlock
from src.sarvam.validators import _has_negation_text


@dataclass
class ExpansionFaultConfig:
    """Optional fault injection hooks for automated expansion tests."""

    prism_error: str | None = None
    dictate_error: str | None = None
    doc_ai_error: str | None = None
    embeddings_error: str | None = None
    prism_low_confidence: bool = False
    dictate_degraded: str | None = None
    doc_ai_malformed: bool = False
    prism_calls: int = 0
    dictate_calls: int = 0
    doc_ai_calls: int = 0
    embeddings_calls: int = 0

    def maybe_raise(self, fault: str | None, service: str) -> None:
        if not fault:
            return
        if fault == "auth":
            raise AuthError(f"Simulated auth failure in {service}.", recovery_action="Check API key.")
        if fault == "credits":
            raise DepletedCreditsError(f"Simulated credit depletion in {service}.", recovery_action="Check balance.")
        if fault == "rate_limit":
            raise RateLimitError(f"Simulated 429 in {service}.", retry_after_seconds=0.01)
        if fault == "timeout":
            raise TimeoutError_(f"Simulated timeout in {service}.")
        if fault == "malformed":
            raise MalformedResponseError(f"Simulated malformed payload from {service}.")


def mock_prism_response(
    glosses: list[str],
    sentence: str,
    *,
    low_confidence: bool = False,
) -> dict[str, object]:
    """Build a realistic Decisions API `/v2/systemone` response locally."""
    norm = [g.strip().upper() for g in glosses]
    has_gloss_neg = bool({"NO", "NOT"} & set(norm))
    has_sent_neg = _has_negation_text(sentence) or bool(re.search(r"\b(?:neither|nor|\w+n['\u2019]t)\b", sentence.lower()))
    polarity_ok = has_gloss_neg == has_sent_neg

    expected_nums = numeric_ids(" ".join(glosses))
    actual_nums = numeric_ids(sentence)
    numbers_ok = expected_nums == actual_nums

    lower_sent = sentence.casefold()
    omitted = False
    for tok in ("HELP", "WATER", "FOOD", "FORM", "OFFICE", "ROOM"):
        if tok in norm and tok.casefold() not in lower_sent:
            omitted = True
            break

    actor_ok = True
    # Narrow, deterministic subject reversal examples for the smoke fixture.
    if norm and norm[0] in {"I", "YOU"}:
        opposite = "you" if norm[0] == "I" else "i"
        if re.match(r"^" + opposite + r"\b", lower_sent.strip()):
            actor_ok = False
    for i, tok in enumerate(norm):
        if tok == "NAME" and i + 1 < len(norm) and "YOU" not in norm:
            nxt = glosses[i + 1].strip()
            if re.fullmatch(r"[A-Za-z][A-Za-z'-]+", nxt):
                if not re.search(r"\b(?:my name(?:\s+is|['\u2019]s)|i am|i['\u2019]m)\s+" + re.escape(nxt) + r"\b", sentence, re.I):
                    actor_ok = False

    if "?" in sentence or ({"WHERE", "WHO", "WHEN", "WHY", "HOW", "WHAT"} & set(norm)):
        intent = "question"
    elif has_sent_neg:
        intent = "negation"
    elif "YES" in norm:
        intent = "acknowledgment"
    elif any(k in norm for k in ("NEED", "WANT", "HELP", "PLEASE")):
        intent = "request"
    else:
        intent = "statement"

    conf = 0.42 if low_confidence else 0.90
    return {
        "model": "sarvam-prism",
        "answers": {
            "polarity_preserved": {"type": "noul", "noul": 0.93 if polarity_ok else 0.14},
            "actor_action_preserved": {"type": "noul", "noul": 0.91 if actor_ok else 0.22},
            "numbers_preserved": {"type": "noul", "noul": 0.95 if numbers_ok else 0.12},
            "no_omitted_tokens": {"type": "noul", "noul": 0.90 if not omitted else 0.25},
            "intent": {
                "type": "choice",
                "choice": intent,
                "confidence": conf,
                "probabilities": {intent: round(conf, 4), "ambiguous": round(1.0 - conf, 4)},
            },
        },
        "usage": {"input_tokens": 32, "output_tokens": 0},
    }


def mock_dictate_response(
    language_code: str,
    *,
    degraded: str | None = None,
) -> tuple[str, str, str | None]:
    """Return deterministic (raw_transcript, polished_text, degraded)."""
    if language_code == "hi-IN":
        raw = "उम कृपया कमरा दो सौ चार में फॉर्म दो जमा करें"
        polished = "कृपया Room 204 में Form 2 जमा करें।"
    elif language_code == "od-IN":
        raw = "ଅଁ ଦୟାକରି ରୁମ୍ ଦୁଇ ଶହ ଚାରି ରେ ଫର୍ମ ଦୁଇ ଦାଖଲ କରନ୍ତୁ"
        polished = "ଦୟାକରି Room 204 ରେ Form 2 ଦାଖଲ କରନ୍ତୁ।"
    else:
        raw = "uh please go to room two zero four and submit form two um thanks"
        polished = "Please go to Room 204 and submit Form 2. Thanks."
    if degraded:
        return raw, raw, degraded
    return raw, polished, None


def mock_doc_ai_pages(filename: str) -> list[DocAIPageBlock]:
    """Return deterministic synthetic college exam notice blocks for mock mode."""
    return [
        DocAIPageBlock(
            page=1,
            text=(
                f"[MOCK PARSE: {filename}] Notice No. 2026/EX-14 — "
                "Semester Examination rescheduled from 12 January 2027 to 18 January 2027. "
                "Report to Academic Office Room 204 with Form 2 by 4:00 PM on 15 January 2027."
            ),
            source_type="parse_mock",
        )
    ]


def mock_embed_text(text: str, dim: int = 64) -> list[float]:
    """Deterministic L2-normalized local hash embedding for zero-network cosine tests."""
    vec = [0.0] * dim
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.casefold())
    tokens = [t for t in cleaned.split() if len(t) > 1]
    if not tokens:
        return vec
    features = list(tokens)
    for tok in tokens:
        if len(tok) >= 3:
            for i in range(len(tok) - 2):
                features.append(f"c:{tok[i:i+3]}")
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 0.35 if feat.startswith("c:") else 1.5
        vec[idx] += sign * weight
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0.0:
        vec = [v / norm for v in vec]
    return vec
