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
    "hi-IN": r"\d+\s*(?:(?:\u0938\u093e\u0932|\u0935\u0930\u094d\u0937)\s*(?:\u0915\u093e|\u0915\u0940|\u0915\u0947|\u0909\u092e\u094d\u0930)|\u0935\u0930\u094d\u0937\u0940\u092f)",
    "od-IN": r"\d+\s*(?:\u0b2c\u0b30\u0b4d\u0b37\u0b30|\u0b2c\u0b30\u0b4d\u0b37|\u0b2c\u0b5f\u0b38)",
}
_ENGLISH_AGE = r"\b(?:age|aged|years?\s+old|year[- ]old|y/o|\d+yo)\b"

# Spurious translated nouns observed in live Mayura outputs (e.g., G10 "No." -> "ନମ୍ବର ନାହିଁ।").
_SPURIOUS_NUMBER_WORDS = {
    "hi-IN": ("\u0928\u0902\u092c\u0930", "\u0938\u0902\u0916\u094d\u092f\u093e"),
    "od-IN": ("\u0b28\u0b2e\u0b4d\u0b2c\u0b30", "\u0b38\u0b02\u0b16\u0b4d\u0b5f\u0b3e"),
}

# Limited pilot-vocabulary anchors, not an automatic translation dictionary.
# Compare clause polarity only when the same item is unambiguously located in
# both texts. Unrecognized synonyms must be left to fluent human review.
_ITEM_TERMS = {
    "FOOD": {"en-IN": ("food", "meal", "meals"), "hi-IN": ("\u0916\u093e\u0928\u093e", "\u0916\u093e\u0928\u0947", "\u092d\u094b\u091c\u0928"), "od-IN": ("\u0b16\u0b3e\u0b26\u0b4d\u0b5f", "\u0b16\u0b3e\u0b07\u0b2c\u0b3e")},
    "WATER": {"en-IN": ("water",), "hi-IN": ("\u092a\u093e\u0928\u0940", "\u091c\u0932"), "od-IN": ("\u0b2a\u0b3e\u0b23\u0b3f", "\u0b1c\u0b33")},
    "HELP": {"en-IN": ("help", "assistance"), "hi-IN": ("\u092e\u0926\u0926", "\u0938\u0939\u093e\u092f\u0924\u093e"), "od-IN": ("\u0b38\u0b39\u0b3e\u0b5f\u0b24\u0b3e", "\u0b38\u0b3e\u0b39\u0b3e\u0b2f\u0b4d\u0b5f")},
    "FORM": {"en-IN": ("form",), "hi-IN": ("\u092b\u0949\u0930\u094d\u092e", "\u092a\u094d\u0930\u092a\u0924\u094d\u0930"), "od-IN": ("\u0b2b\u0b30\u0b4d\u0b2e",)},
}

_ROOM_ACTION_GLOSSES = frozenset(
    {"IN", "AT", "GO", "COME", "WAIT", "SUBMIT", "MEET", "FIND", "WHERE", "IS", "ARE", "VISIT"}
)
_INFERRED_LOCATION_VERB_RE = re.compile(
    r"\b(?:i\s+am|i['\u2019]m|we\s+are|please\s+(?:go|come|wait|meet|submit)|go\s+to|come\s+to|wait\s+(?:in|at)|meet\s+(?:in|at))\s+(?:in\s+|at\s+)?room\b",
    re.I,
)
_FIRST_PERSON_FUTURE_GENDER_HI = re.compile(
    r"(?:\u0915\u0930\u0942\u0901\u0917\u093e|\u0915\u0930\u0942\u0902\u0917\u093e|\u0915\u0930\u0942\u0901\u0917\u0940|\u0915\u0930\u0942\u0902\u0917\u0940|"
    r"\u091c\u093e\u090a\u0901\u0917\u093e|\u091c\u093e\u090a\u0902\u0917\u093e|\u091c\u093e\u090a\u0901\u0917\u0940|\u091c\u093e\u090a\u0902\u0917\u0940|"
    r"\u0906\u090a\u0901\u0917\u093e|\u0906\u090a\u0902\u0917\u093e|\u0906\u090a\u0901\u0917\u0940|\u0906\u090a\u0902\u0917\u0940|"
    r"\u0932\u0942\u0901\u0917\u093e|\u0932\u0942\u0902\u0917\u093e|\u0932\u0942\u0901\u0917\u0940|\u0932\u0942\u0902\u0917\u0940)"
)


def numeric_ids(value: str) -> set[str]:
    """Keep numeric identifiers (incl. leading zeros), normalizing Unicode digits."""
    return {
        "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in token)
        for token in re.findall(r"\d+(?:\.\d+)?", value)
    }


def _has_negation(value: str, lang: str) -> bool:
    if lang == "en-IN":
        # Common contractions, including "isn't" and "won't".
        return _has_negation_text(value) or bool(re.search(r"\b(?:neither|nor|\w+n['\u2019]t)\b", value.lower()))
    # Split on whitespace/punctuation, not ASCII word boundaries (Indic combining marks).
    return bool(_words(value) & set(_NEGATIVE_MARKERS.get(lang, ())))


def _words(value: str) -> set[str]:
    """Tokenize letters and combining marks together; punctuation is a separator."""
    normalized = unicodedata.normalize("NFC", value.casefold())
    separated = "".join(ch if unicodedata.category(ch)[0] in {"L", "M", "N"} else " " for ch in normalized)
    return set(separated.split())


def _clauses(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;.!?\u0964\u0965]+", text) if part.strip()]


def _negation_segments(text: str) -> list[str]:
    # A comma before a conjunction or courtesy phrase does not end its scope.
    # Strong punctuation and explicit contrasts can separate negative/positive intentions.
    return [part.strip() for part in re.split(r"[;.!?\u0964\u0965]+|\b(?:but|however)\b", text, flags=re.I) if part.strip()]


def _item_polarity(clauses: list[str], item: str, lang: str) -> bool | None:
    terms = _ITEM_TERMS[item].get(lang, ())
    matches = [clause for clause in clauses if _words(clause) & set(terms)]
    if len(matches) != 1:
        return None
    return _has_negation(matches[0], lang)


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
    # Catch single-clause English merging of `NO <item1> <item2>` into `"no X and/or Y"` (e.g. G08).
    if {"NO", "NOT"} & set(norm):
        no_indices = [idx for idx, tok in enumerate(norm) if tok in {"NO", "NOT"}]
        if len(no_indices) == 1:
            after_no = [
                tok for tok in norm[no_indices[0] + 1 :]
                if tok not in {"PLEASE", "THANK_YOU", "I", "YOU", "NEED", "WANT", "HELLO"}
            ]
            if len(after_no) >= 2 and any(
                _has_negation(segment, "en-IN") and re.search(r"\b(?:and|or|nor)\b", segment, re.I)
                for segment in _negation_segments(source)
            ):
                issues.append(
                    "Negation scope may cover multiple items unintentionally. Separate negative and positive clauses if only one item is negated."
                )
    # A negative clause followed by a positive clause is not enough: the
    # translator may swap their objects. Check known item anchors separately.
    if target_lang != "en-IN" and source_neg and len(source_clauses) > 1:
        target_clauses = _clauses(target_body)
        for item in sorted(set(norm) & _ITEM_TERMS.keys()):
            source_polarity = _item_polarity(source_clauses, item, "en-IN")
            target_polarity = _item_polarity(target_clauses, item, target_lang)
            if source_polarity is not None and target_polarity is not None and source_polarity != target_polarity:
                issues.append(f"Negation scope changed for {item}. Correct the item that is negated before speaking.")
    # Catch spurious "number" nouns injected during translation when no numbers/number glosses exist (e.g. G10).
    if (
        not source_numbers
        and target_lang in _SPURIOUS_NUMBER_WORDS
        and not re.search(r"\b(?:number|num|digit|phone)\b", source, re.I)
        and not ({"NUMBER", "NUM", "PHONE"} & set(norm))
    ):
        target_words = _words(target_body)
        if any(word in _SPURIOUS_NUMBER_WORDS[target_lang] for word in target_words):
            issues.append(
                "Target text appears to invent a 'number' word not present in the English text. Verify or remove it before speaking."
            )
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
                if not re.search(r"\b(?:my name(?:\s+is|['\u2019]s)|i am|i['\u2019]m)\s+" + re.escape(next_name) + r"\b", source, re.I):
                    issues.append("NAME may have been interpreted as addressing someone else. Clarify the speaker's name in English.")
    if {"WHERE", "WHO", "WHEN", "WHY", "HOW", "WHAT"} & set(norm) and "?" not in source:
        issues.append("English text lost the question indicated by the selected signs.")
    return list(dict.fromkeys(issues))


def generated_advisories(
    source: str,
    target: str,
    lang: str,
    *,
    glosses: list[str] | None = None,
) -> list[str]:
    """Advisories that a fluent reviewer can resolve, including gender and inferred location verbs."""
    advisories: list[str] = []
    if lang == "hi-IN" and re.search(r"\bI\b", source, re.I):
        if (
            re.search(r"(?:\u0924\u093e|\u0924\u0940|\u0917\u093e|\u0917\u0940)\s+\u0939\u0942[\u0901\u0902]", target)
            or _FIRST_PERSON_FUTURE_GENDER_HI.search(target)
        ):
            advisories.append(
                "Hindi uses a gender-marked first-person expression. Verify that it represents the speaker."
            )
    if glosses is not None:
        norm = {g.strip().upper() for g in glosses}
        if "ROOM" in norm and not (norm & _ROOM_ACTION_GLOSSES) and _INFERRED_LOCATION_VERB_RE.search(source):
            advisories.append(
                "English draft may have inferred a location or action verb for a room number. Verify speaker intent."
            )
    return advisories
