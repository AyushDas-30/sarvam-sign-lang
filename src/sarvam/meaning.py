"""Conservative local meaning checks, not a multilingual semantic verifier."""
from __future__ import annotations

import re
import unicodedata

from src.sarvam.validators import COMMON_GLOSSES, _has_negation_text

# These are deliberately limited, observable checks; no model call or inferred intent.
_NEGATIVE_MARKERS = {
    "hi-IN": ("\u0928\u0939\u0940\u0902", "\u0928\u0939\u0940\u0901", "\u092e\u0924", "\u0928\u093e", "\u0928"),
    "od-IN": ("\u0b28\u0b3e\u0b39\u0b3f\u0b01", "\u0b28\u0b3e\u0b39\u0b3f\u0b02", "\u0b28\u0b41\u0b39\u0b47\u0b01", "\u0b28\u0b41\u0b39\u0b47\u0b02", "\u0b28\u0b3e", "\u0b28"),
}
_AGE_MARKERS = {
    "hi-IN": r"\d+\s*(?:\u0938\u093e\u0932|\u0935\u0930\u094d\u0937)\s*(?:\u0915\u093e|\u0915\u0940|\u0915\u0947|\u0909\u092e\u094d\u0930)",
    "od-IN": r"\d+\s*(?:\u0b2c\u0b30\u0b4d\u0b37\u0b30|\u0b2c\u0b5f\u0b38)",
}
_ENGLISH_AGE = r"\b(?:age|aged|years?\s+old|year[- ]old)\b"


def numeric_ids(value: str) -> set[str]:
    """Keep numeric identifiers (incl. leading zeros), normalizing Unicode digits."""
    return {
        "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in token)
        for token in re.findall(r"\d+(?:\.\d+)?", value)
    }


def _has_negation(value: str, lang: str) -> bool:
    if lang == "en-IN":
        # Common contractions, including "isn't" and "won't".
        return _has_negation_text(value) or bool(re.search(r"\b\w+n['\u2019]t\b", value.lower()))
    # Split on whitespace/punctuation, not ASCII word boundaries (Indic combining marks).
    words = re.split(r"[\s,.;:!?\u0964\u0965]+", value)
    return any(word in _NEGATIVE_MARKERS.get(lang, ()) for word in words)


def _clauses(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;.!?\u0964\u0965]+", text) if part.strip()]


def check_meaning(glosses: list[str], source: str, target: str, lang: str, *, mock: bool = False) -> list[str]:
    """Return correction-required issues; silent success does NOT prove meaning fidelity."""
    issues: list[str] = []
    norm = [g.strip().upper() for g in glosses]
    source_numbers = numeric_ids(source)
    expected = numeric_ids(" ".join(glosses))
    # Mock fallback text includes a provider label, not a user utterance.
    target_body = target
    target_lang = lang
    if mock and target.startswith("[MOCK ") and "] " in target:
        target_body = target.split("] ", 1)[1]
        target_lang = "en-IN"
    if expected != source_numbers:
        issues.append("English numeric identifiers differ from the selected tokens. Preserve exact digits or edit the tokens.")
    if numeric_ids(target_body) != source_numbers:
        issues.append("Target-language numeric identifiers differ from the English text. Preserve their exact digits.")
    source_neg = _has_negation(source, "en-IN")
    if bool({"NO", "NOT"} & set(norm)) != source_neg:
        issues.append("English negation differs from the selected signs.")
    if "YES" in norm and not re.search(r"\b(?:yes|yeah|yep)\b", source, re.I):
        issues.append("English draft omitted the explicit YES acknowledgment.")
    if target_lang == "en-IN":
        if source.strip() != target_body.strip():
            issues.append("English target text must match the corrected English sentence.")
    elif source_neg != _has_negation(target_body, target_lang):
        issues.append("Target-language negation may differ from the English text. Correct or clarify the polarity.")
    # For a negative clause followed by a separate positive clause, keep clause scope
    # explicit. This is a conservative punctuation-based check, not a grammar parser.
    source_clauses = _clauses(source)
    if target_lang != "en-IN" and len(source_clauses) > 1:
        scope = [_has_negation(c, "en-IN") for c in source_clauses]
        meaningful_tail = any(c.lower() not in {"please", "thanks", "thank you"} for c in source_clauses[1:])
        if scope[0] and not any(scope[1:]) and meaningful_tail:
            target_clauses = _clauses(target_body)
            target_scope = [_has_negation(c, target_lang) for c in target_clauses]
            if not target_scope or not target_scope[0] or any(target_scope[1:]) or len(target_scope) < 2:
                issues.append("Negation scope across clauses may have changed. Separate the negative and positive clauses in both texts.")
    if source_numbers and lang in _AGE_MARKERS and re.search(_AGE_MARKERS[lang], target_body) and not re.search(_ENGLISH_AGE, source, re.I):
        issues.append("Target text appears to introduce an age that the English text does not specify.")
    if re.search(_ENGLISH_AGE, source, re.I) and source_numbers and not ({"AGE", "YEAR", "YEARS", "OLD"} & set(norm)):
        issues.append("English text introduces an age; add explicit age signs if that is intended.")
    # Preserve likely names in the English text. NAME + name without an explicit
    # alternative role is conservatively treated as a self-introduction cue.
    for i, token in enumerate(glosses):
        name = token.strip()
        if name.upper() not in COMMON_GLOSSES and re.fullmatch(r"[A-Za-z][A-Za-z'-]+", name):
            if not re.search(r"(?<![\w'-])" + re.escape(name) + r"(?![\w'-])", source, re.I):
                issues.append("A name or custom term from the tokens is missing in the English text.")
        if token.strip().upper() == "NAME" and i + 1 < len(glosses) and "YOU" not in norm:
            next_name = glosses[i + 1].strip()
            if next_name.upper() not in COMMON_GLOSSES and re.fullmatch(r"[A-Za-z][A-Za-z'-]+", next_name):
                if not re.search(r"\b(?:my name is|i am|i['\u2019]m)\s+" + re.escape(next_name) + r"\b", source, re.I):
                    issues.append("NAME may have been interpreted as addressing someone else. Clarify the speaker's name in English.")
    if {"WHERE", "WHO", "WHEN", "WHY", "HOW", "WHAT"} & set(norm) and "?" not in source:
        issues.append("English text lost the question indicated by the selected signs.")
    return list(dict.fromkeys(issues))


def generated_advisories(source: str, target: str, lang: str) -> list[str]:
    """Advisories that a fluent reviewer can resolve, including gender uncertainty."""
    if (lang == "hi-IN" and re.search(r"\bI\b", source, re.I)
            and re.search(r"(?:\u0924\u093e|\u0924\u0940|\u0917\u093e|\u0917\u0940)\s+\u0939\u0942[\u0901\u0902]", target)):
        return ["Hindi uses a gender-marked first-person expression. Verify that it represents the speaker."]
    return []
