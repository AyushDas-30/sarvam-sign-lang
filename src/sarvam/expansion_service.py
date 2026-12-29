"""Optional Phase 1-4 Sarvam expansion adapters (Prism, Dictate, Document AI, Token Factory FAQ).

All four integrations are feature-flagged OFF by default, enforce server-only credentials,
isolate mock/offline modes cleanly, and never weaken SignSetu's human confirmation invariants.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import math
import re
import threading
import time
import uuid
import unicodedata
from pathlib import Path
from typing import Any, Callable, Literal

import httpx

from src.sarvam.client import SarvamService, _classify_sdk_error
from src.sarvam.config import Settings
from src.sarvam.errors import (
    AuthError,
    MalformedResponseError,
    NetworkBlockedError,
    OfflineModeError,
    SarvamIntegrationError,
    UnsupportedOptionError,
)
from src.sarvam.meaning import numeric_ids
from src.sarvam.mocks_expansion import (
    ExpansionFaultConfig,
    mock_dictate_response,
    mock_doc_ai_pages,
    mock_embed_text,
    mock_prism_response,
)
from src.sarvam.schemas_expansion import (
    DictateResult,
    DocAIJobResult,
    DocAIPageBlock,
    FAQHit,
    FAQSearchResult,
    PrismCheckResult,
)
from src.sarvam.validators import validate_wav_audio

logger = logging.getLogger("signsetu.expansion")

_DATE_TOKEN_RE = re.compile(
    r"\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    re.I,
)
_DOC_AI_TERMINAL_STATES = frozenset({"completed", "partially_completed", "failed", "rejected"})
_ALLOWED_DICTATE_LANGS = frozenset({"en-IN", "hi-IN", "od-IN", "auto"})
_PRISM_INTENTS = frozenset({"request", "question", "statement", "acknowledgment", "negation", "ambiguous"})


def _valid_probability(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Return cosine similarity between two equal-length vectors (0.0 on degenerate inputs)."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0 or not math.isfinite(dot):
        return 0.0
    return float(dot / (na * nb))


def load_campus_vocab(path: Path) -> list[str]:
    """Load public/synthetic campus vocabulary terms for Dictate polishing."""
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    terms = data.get("terms", [])
    return [t.strip() for t in terms if isinstance(t, str) and 1 <= len(t.strip()) <= 64][:200]


def load_campus_faq(path: Path) -> tuple[str, list[dict[str, Any]]]:
    """Load approved public/synthetic FAQ entries and version metadata."""
    if not path.is_file():
        return "missing", []
    data = json.loads(path.read_text(encoding="utf-8"))
    version = str(data.get("dataset_version", "unknown"))
    entries = data.get("entries", [])
    cleaned: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        eid = str(entry.get("id", "")).strip()
        q = str(entry.get("question", "")).strip()
        a = str(entry.get("answer", "")).strip()
        if not (eid and q and a):
            continue
        cleaned.append(
            {
                "id": eid,
                "title": str(entry.get("title", eid)).strip(),
                "category": str(entry.get("category", "general")).strip(),
                "question": q,
                "answer": a,
                "citation": str(entry.get("citation", eid)).strip(),
                "scope_terms": entry.get("scope_terms", []),
            }
        )
    return version, cleaned


def faq_scope_matches(query: str, groups: Any) -> bool:
    """Conservative lexical corroboration for each approved topic/intent group.

    Embedding similarity is not relevance confidence. Missing or invalid scope
    metadata fails closed; this English pilot may abstain on valid paraphrases.
    """
    if not isinstance(groups, list) or len(groups) < 2:
        return False
    normalized = " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", query).casefold()))
    for group in groups:
        if not isinstance(group, list) or not group or not all(isinstance(term, str) and re.fullmatch(r"[a-z0-9]+(?: [a-z0-9]+)*", term) for term in group):
            return False
        if not any(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", normalized) for term in group):
            return False
    return True


def validate_pdf_upload(
    pdf_bytes: bytes,
    *,
    content_type: str | None,
    max_bytes: int,
    max_pages: int,
) -> int:
    """Validate PDF header, byte cap, encryption rejection, and page cap; return page count."""
    if not pdf_bytes:
        raise UnsupportedOptionError(
            "Uploaded document is empty.",
            code="invalid_document",
            recovery_action="Select a readable public/synthetic PDF notice.",
        )
    if len(pdf_bytes) > max_bytes:
        raise UnsupportedOptionError(
            f"PDF exceeds the {max_bytes // (1024 * 1024)} MiB upload limit.",
            code="document_too_large",
            http_status=413,
            recovery_action="Upload a smaller one-to-five page public notice PDF.",
        )
    ct = (content_type or "").split(";", 1)[0].strip().lower()
    if ct and ct not in {"application/pdf", "application/x-pdf", "application/octet-stream"}:
        raise UnsupportedOptionError(
            "Only PDF files are supported for Document AI parsing.",
            code="unsupported_document_type",
            recovery_action="Convert the public notice to a standard PDF before uploading.",
        )
    if not pdf_bytes.startswith(b"%PDF-"):
        raise UnsupportedOptionError(
            "File does not have a valid PDF header.",
            code="invalid_document",
            recovery_action="Upload a valid, uncorrupted PDF file.",
        )
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise UnsupportedOptionError(
            "Document AI requires the optional PDF validation dependency.",
            code="pdf_dependency_missing", http_status=503,
            recovery_action="Install the project's requirements before using Document AI.",
        ) from exc
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=True)
        if reader.is_encrypted:
            raise UnsupportedOptionError(
                "Password-protected or encrypted PDFs are not accepted.",
                code="encrypted_document",
                recovery_action="Upload an unencrypted public notice PDF.",
            )
        page_count = len(reader.pages)
        if page_count < 1:
            raise ValueError("Empty page tree")
    except UnsupportedOptionError:
        raise
    except Exception as exc:
        raise UnsupportedOptionError(
            "Could not verify the uploaded PDF structure and page count.",
            code="invalid_document",
            recovery_action="Export a standard, readable PDF notice.",
        ) from exc
    if page_count > max_pages:
        raise UnsupportedOptionError(
            f"PDF has {page_count} pages, exceeding the {max_pages}-page limit.",
            code="document_too_many_pages",
            recovery_action=f"Upload a public notice with at most {max_pages} pages.",
        )
    return page_count


def check_document_facts_preserved(source_text: str, explanation: str, translated_text: str) -> list[str]:
    """Deterministically flag dropped/changed numbers or dates in simplified notice text."""
    warnings: list[str] = []
    src_nums = numeric_ids(source_text)
    exp_nums = numeric_ids(explanation)
    missing_in_exp = sorted(src_nums - exp_nums)
    extra_in_exp = sorted(exp_nums - src_nums)
    if missing_in_exp:
        warnings.append(f"Explanation omitted number(s) from the source notice: {', '.join(missing_in_exp[:6])}.")
    if extra_in_exp:
        warnings.append(f"Explanation introduced number(s) not seen in the source notice: {', '.join(extra_in_exp[:6])}.")
    def ordered_numbers(value: str) -> list[str]:
        return ["".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in token) for token in re.findall(r"\d+(?:\.\d+)?", value)]
    if src_nums == exp_nums and ordered_numbers(source_text) != ordered_numbers(explanation):
        warnings.append("Order or repetition of notice numbers changed; verify each room, date and form association.")
    negative = re.compile(r"\b(?:no|not|never|neither|nor|without|prohibited|forbidden)\b|\b\w+n['’]t\b", re.I)
    if bool(negative.search(source_text)) != bool(negative.search(explanation)):
        warnings.append("Possible change to a negative instruction; check the exact source wording.")
    tr_nums = numeric_ids(translated_text)
    if exp_nums != tr_nums:
        warnings.append("Translated notice numbers differ from the English summary. Verify dates, times, and room IDs.")
    src_dates = {m.casefold() for m in _DATE_TOKEN_RE.findall(source_text)}
    exp_dates = {m.casefold() for m in _DATE_TOKEN_RE.findall(explanation)}
    if src_dates and not src_dates.issubset(exp_dates):
        warnings.append("One or more dates from the source notice may be missing or reformatted. Verify carefully.")
    return warnings


def _obj_to_dict(obj: Any) -> dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        dumped = obj.model_dump()
        return dumped if isinstance(dumped, dict) else {}
    if hasattr(obj, "__dict__"):
        return {k: v for k, v in vars(obj).items() if not k.startswith("_")}
    return {}


def _extract_doc_ai_pages(raw_results: Any) -> list[DocAIPageBlock]:
    data = _obj_to_dict(raw_results)
    pages: list[DocAIPageBlock] = []
    docs = data.get("documents") or []
    for doc in docs:
        doc_d = _obj_to_dict(doc)
        doc_pages = doc_d.get("pages") or []
        for idx, page in enumerate(doc_pages, start=1):
            p_d = _obj_to_dict(page)
            page_num = p_d.get("page_num", p_d.get("page_number", p_d.get("page")))
            if type(page_num) is not int or page_num < 1:
                raise MalformedResponseError("Document AI returned an invalid or missing page number.")
            parts: list[str] = []
            for key in ("markdown", "md", "text", "content"):
                val = p_d.get(key)
                if isinstance(val, str) and val.strip():
                    parts.append(val.strip())
                    break
            if not parts:
                blocks = [_obj_to_dict(block) for block in (p_d.get("blocks") or p_d.get("elements") or [])]
                if all(type(block.get("reading_order")) is int for block in blocks):
                    blocks.sort(key=lambda block: block["reading_order"])
                for b_d in blocks:
                    text = b_d.get("text") or b_d.get("content")
                    if isinstance(text, str) and text.strip():
                        parts.append(text.strip())
            if parts:
                pages.append(DocAIPageBlock(page=page_num, text="\n".join(parts), source_type="doc_ai_parse"))
    if not pages:
        # Fallback for flatter result payloads (`result: [{page, text}]`).
        for idx, item in enumerate(data.get("result") or [], start=1):
            r_d = _obj_to_dict(item)
            text = r_d.get("text") or r_d.get("markdown") or r_d.get("content")
            if isinstance(text, str) and text.strip():
                pages.append(DocAIPageBlock(page=int(r_d.get("page") or idx), text=text.strip(), source_type="doc_ai_parse"))
    if len({p.page for p in pages}) != len(pages):
        raise MalformedResponseError("Document AI returned duplicate page numbers.")
    return sorted(pages, key=lambda p: p.page)


class SarvamExpansionService:
    """Cohesive adapter for Prism, Dictate, Document AI, and Token Factory Embeddings."""

    def __init__(
        self,
        settings: Settings,
        *,
        sarvam: SarvamService,
        faults: ExpansionFaultConfig | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self.sarvam = sarvam
        self.faults = faults or ExpansionFaultConfig()
        self._http_client = http_client
        self._faq_cache_lock = threading.Lock()
        self._faq_cache: tuple[tuple[str, str, str], list[dict[str, Any]], list[list[float]]] | None = None

    def _require_flag(self, enabled: bool, feature_name: str, env_var: str) -> None:
        if not enabled:
            raise UnsupportedOptionError(
                f"{feature_name} is disabled by default.",
                code="feature_disabled",
                http_status=403,
                recovery_action=f"Set {env_var}=true on the server to enable this optional integration.",
            )

    def _require_non_offline(self, feature_name: str) -> None:
        if self.settings.active_mode == "offline_demo":
            raise OfflineModeError(
                f"{feature_name} is disabled in offline demo mode.",
                recovery_action="Disable OFFLINE_DEMO_MODE or browse curated offline examples.",
            )

    # ------------------------------------------------------------------ #
    # Phase 1: Prism advisory meaning & intent checks (POST /v2/systemone)
    # ------------------------------------------------------------------ #
    def check_draft_with_prism(
        self,
        glosses: list[str],
        sentence: str,
        *,
        target_lang: str = "en-IN",
        context: str | None = None,
    ) -> PrismCheckResult:
        if not self.settings.enable_prism:
            return PrismCheckResult(
                status="disabled",
                model=self.settings.prism_model,
                mode=self.settings.active_mode,
            )
        if self.settings.active_mode == "offline_demo":
            return PrismCheckResult(
                status="unavailable",
                model=self.settings.prism_model,
                warnings=["Prism advisory check unavailable in offline demo mode; manual review required."],
                mode=self.settings.active_mode,
            )

        started = time.perf_counter()
        self.faults.prism_calls += 1
        state: dict[str, Any] = {
            "glosses": [g.strip() for g in glosses if g.strip()],
            "draft_english": sentence.strip(),
            "declared_language": target_lang,
        }
        if context and context.strip():
            state["context"] = context.strip()[:200]

        questions: dict[str, Any] = {
            "polarity_preserved": {
                "type": "noul",
                "instructions": "Does the English draft faithfully preserve affirmation and negation from the glosses without reversing or widening negation scope?",
            },
            "actor_action_preserved": {
                "type": "noul",
                "instructions": (
                    "Compare the gloss sequence to the English draft. Is the same person performing or "
                    "requesting the same action, without any invented actor or action? Evaluate only roles "
                    "and actions actually expressed by the glosses. A name or addressee is not required "
                    "when none is expressed. Ordinary English grammar and faithful paraphrases are allowed."
                ),
                "criteria": {
                    "true": "The actor and action match the glosses, with no unsupported change. An absent NAME or addressee is not an error. If NAME expresses self-introduction, preserve the speaker's identity.",
                    "false": "The draft swaps the speaker and addressee, changes who performs or requests an action, invents an unsupported identity or action, or misrepresents an expressed self-introduction.",
                },
            },
            "numbers_preserved": {
                "type": "noul",
                "instructions": "Are all numeric identifiers and room/form numbers preserved identically without turning bare numbers into ages?",
            },
            "no_omitted_tokens": {
                "type": "noul",
                "instructions": "Are all meaningful gloss concepts represented in the English draft without dropping important tokens?",
            },
            "intent": {
                "type": "choice",
                "instructions": "Classify the primary communicative intent of the gloss sequence and draft.",
                "criteria": {
                    "request": "Asking for help, item, or action",
                    "question": "Requesting information",
                    "statement": "Providing factual information or introduction",
                    "acknowledgment": "Yes/confirmation/thanks",
                    "negation": "Declining or negating something",
                    "ambiguous": "Unclear or contradictory intent",
                },
            },
        }

        try:
            self.faults.maybe_raise(self.faults.prism_error, "prism")
            if self.settings.active_mode == "mock":
                raw = mock_prism_response(
                    glosses,
                    sentence,
                    low_confidence=self.faults.prism_low_confidence,
                )
            else:
                client = self.sarvam._ensure_live_allowed()
                resp = client.decisions.create(
                    model=self.settings.prism_model,
                    state=state,
                    questions=questions,
                    request_options=self.sarvam._request_options(),
                )
                raw = _obj_to_dict(resp)
        except Exception as exc:
            err = _classify_sdk_error(exc, "prism")
            self.sarvam._record_usage(service="prism", model=self.settings.prism_model, started=started, status="error")
            return PrismCheckResult(
                status="unavailable",
                model=self.settings.prism_model,
                warnings=[f"Prism advisory check unavailable ({err.code}); verify draft manually."],
                latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                mode=self.settings.active_mode,
            )

        answers = raw.get("answers")
        if not isinstance(answers, dict) or not answers:
            self.sarvam._record_usage(service="prism", model=self.settings.prism_model, started=started, status="malformed")
            return PrismCheckResult(
                status="unavailable",
                model=self.settings.prism_model,
                warnings=["Prism returned an incomplete decision response; manual review required."],
                latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
                mode=self.settings.active_mode,
            )

        threshold = self.settings.prism_confidence_threshold
        warnings: list[str] = []
        checks: dict[str, Any] = {}
        label_map = {
            "polarity_preserved": "Prism flagged possible polarity/negation mismatch.",
            "actor_action_preserved": "Prism flagged possible speaker role or invented action issue.",
            "numbers_preserved": "Prism flagged possible numeric identifier or age distortion.",
            "no_omitted_tokens": "Prism flagged possible omitted sign concept.",
        }
        needs_review = False
        for key, warning_msg in label_map.items():
            ans = _obj_to_dict(answers.get(key))
            prob = ans.get("noul")
            if _valid_probability(prob):
                val = float(prob)
                checks[key] = round(val, 4)
                if val < threshold:
                    needs_review = True
                    warnings.append(warning_msg)
            else:
                needs_review = True
                checks[key] = None
                warnings.append(f"Prism check '{key}' returned an invalid or missing score; verify manually.")

        intent_ans = _obj_to_dict(answers.get("intent"))
        choice = intent_ans.get("choice")
        intent = choice if isinstance(choice, str) and choice in _PRISM_INTENTS else None
        raw_conf = intent_ans.get("confidence")
        confidence = float(raw_conf) if _valid_probability(raw_conf) else None
        if intent is None:
            needs_review = True
            warnings.append("Prism returned an invalid or missing intent; verify manually.")
        elif intent == "ambiguous":
            needs_review = True
            warnings.append("Prism classified draft intent as ambiguous.")
        elif confidence is None or confidence < threshold:
            needs_review = True
            warnings.append("Prism intent confidence is low; verify meaning carefully.")

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        self.sarvam._record_usage(
            service="prism",
            model=self.settings.prism_model,
            started=started,
            status="needs_review" if needs_review else "ok",
        )
        return PrismCheckResult(
            status="needs_review" if needs_review else "ok",
            advisory=True,
            model=str(raw.get("model") or self.settings.prism_model),
            intent=intent,
            confidence=round(confidence, 4) if confidence is not None else None,
            checks=checks,
            warnings=warnings,
            latency_ms=latency_ms,
            mode=self.settings.active_mode,
        )

    # ------------------------------------------------------------------ #
    # Phase 2: Dictate polished staff replies (POST /v2/dictate)
    # ------------------------------------------------------------------ #
    def dictate_audio(
        self,
        audio_bytes: bytes,
        *,
        content_type: str | None = "audio/wav",
        language_code: str = "en-IN",
        mode: str = "transcribe",
    ) -> DictateResult:
        self._require_flag(self.settings.enable_dictate, "Dictate polishing", "ENABLE_DICTATE")
        self._require_non_offline("Dictate polishing")

        duration_s = validate_wav_audio(
            audio_bytes,
            content_type=content_type,
            max_bytes=self.settings.max_audio_bytes,
            max_seconds=self.settings.max_audio_seconds,
        )
        lang = (language_code or "en-IN").strip()
        if lang not in _ALLOWED_DICTATE_LANGS:
            raise UnsupportedOptionError(
                f"Unsupported Dictate language '{lang}'.",
                code="unsupported_language",
                recovery_action="Choose en-IN, hi-IN, od-IN, or auto.",
            )

        vocab_terms = load_campus_vocab(self.settings.campus_vocab_path)
        started = time.perf_counter()
        self.faults.dictate_calls += 1
        try:
            self.faults.maybe_raise(self.faults.dictate_error, "dictate")
            if self.settings.active_mode == "mock":
                raw_transcript, polished_text, degraded = mock_dictate_response(
                    lang,
                    degraded=self.faults.dictate_degraded,
                )
                request_id = f"mock-dictate-{uuid.uuid4().hex[:8]}"
                model_name = self.settings.dictate_model
                detected_lang = "en-IN" if lang == "auto" else lang
            else:
                client = self.sarvam._ensure_live_allowed()
                dictate_kwargs: dict[str, Any] = {
                    "file": ("reply.wav", io.BytesIO(audio_bytes), "audio/wav"),
                    "model": self.settings.dictate_model,
                    "request_options": self.sarvam._request_options(),
                }
                if lang != "auto":
                    dictate_kwargs["language_code"] = "or-IN" if lang == "od-IN" else lang
                if mode and mode in {"transcribe", "codemix", "verbatim", "translit"}:
                    dictate_kwargs["mode"] = mode
                if vocab_terms:
                    # The Dictate SDK requires `word`, not `term`, in its vocabulary entries.
                    dictate_kwargs["vocabulary"] = [{"word": t} for t in vocab_terms]
                dictate_kwargs["context"] = {"text": "College help desk response with room numbers and form IDs."}
                resp = client.dictate.transcribe(**dictate_kwargs)
                raw_value = getattr(resp, "transcript", None)
                polished_value = getattr(resp, "text", None)
                raw_transcript = raw_value.strip() if isinstance(raw_value, str) else ""
                polished_text = polished_value.strip() if isinstance(polished_value, str) else ""
                degraded = getattr(resp, "degraded", None)
                if degraded is not None:
                    degraded = str(degraded)
                request_id = getattr(resp, "request_id", None)
                model_name = str(getattr(resp, "model", None) or self.settings.dictate_model)
                detected_lang = str(getattr(resp, "language_code", None) or lang)
                if detected_lang == "or-IN":
                    detected_lang = "od-IN"
                if not raw_transcript:
                    raise MalformedResponseError(
                        "Dictate returned an empty transcript.",
                        recovery_action="Use Saaras raw captioning or type the reply manually.",
                    )
                if degraded or not polished_text:
                    polished_text = raw_transcript
                    degraded = degraded or "empty_polished_fallback"
        except Exception as exc:
            err = _classify_sdk_error(exc, "dictate")
            upstream_status = getattr(exc, "status_code", None)
            if not isinstance(exc, SarvamIntegrationError) and type(upstream_status) is int:
                if upstream_status in (400, 413, 422) or (500 <= upstream_status <= 599 and err.code == "sarvam_error"):
                    err = SarvamIntegrationError(
                        f"Dictate provider rejected or failed the request (HTTP {upstream_status}).",
                        code=f"dictate_provider_http_{upstream_status}",
                        http_status=502,
                        recovery_action="Check Dictate request options or use Saaras raw captions. No automatic retry.",
                    )
            self.sarvam._record_usage(service="dictate", model=self.settings.dictate_model, started=started, status="error")
            raise err

        self.sarvam._record_usage(
            service="dictate",
            model=model_name,
            started=started,
            status="degraded" if degraded else "ok",
        )
        return DictateResult(
            request_id=request_id,
            raw_transcript=raw_transcript,
            polished_text=polished_text,
            language_code=detected_lang,
            degraded=degraded,
            model=model_name,
            duration_seconds=round(duration_s, 2),
            mode=self.settings.active_mode,
        )

    # ------------------------------------------------------------------ #
    # Phase 3: Document AI accessible notice reader (POST /doc-ai/v1/job/parse)
    # ------------------------------------------------------------------ #
    def parse_document(
        self,
        pdf_bytes: bytes,
        *,
        filename: str,
        session_id: str,
        content_type: str | None = "application/pdf",
        language: str = "en-IN",
        consent_external_processing: bool = False,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> DocAIJobResult:
        self._require_flag(self.settings.enable_doc_ai, "Document AI notice reader", "ENABLE_DOC_AI")
        self._require_non_offline("Document AI notice reader")
        if not consent_external_processing:
            raise UnsupportedOptionError(
                "Explicit external-processing consent is required before uploading a PDF.",
                code="consent_required",
                recovery_action="Confirm that the PDF is a public/synthetic notice with no private student data.",
            )
        if language not in {"en-IN", "hi-IN", "od-IN"}:
            raise UnsupportedOptionError("Select the notice's source language (English, Hindi, or Odia).", code="unsupported_language")

        page_count = validate_pdf_upload(
            pdf_bytes,
            content_type=content_type,
            max_bytes=self.settings.doc_ai_max_bytes,
            max_pages=self.settings.doc_ai_max_pages,
        )
        safe_name = Path(filename or "notice.pdf").name[:80] or "notice.pdf"
        # Unique per intentional upload; stable for this SDK request's retries.
        idempotency_key = hashlib.sha256(f"{session_id}:{language}:{uuid.uuid4().hex}:".encode("utf-8") + pdf_bytes).hexdigest()[:32]
        started = time.perf_counter()
        self.faults.doc_ai_calls += 1

        try:
            self.faults.maybe_raise(self.faults.doc_ai_error, "doc_ai")
            if self.settings.active_mode == "mock":
                if self.faults.doc_ai_malformed:
                    raise MalformedResponseError(
                        "Simulated malformed Document AI result.",
                        recovery_action="Retry with a clean public PDF or enter the notice text manually.",
                    )
                job_id = f"mock-doc-{idempotency_key[:12]}"
                pages = mock_doc_ai_pages(safe_name)
                status_str: Literal["completed", "partially_completed", "failed", "rejected", "cancelled"] = "completed"
                warnings: list[str] = ["Mock parse result — no external PDF upload occurred."]
            else:
                client = self.sarvam._ensure_live_allowed()
                deadline = time.monotonic() + self.settings.doc_ai_poll_timeout_seconds
                def doc_request_options() -> dict[str, int]:
                    remaining = min(self.settings.timeout_seconds, deadline - time.monotonic())
                    if remaining < 1:
                        raise SarvamIntegrationError("Document AI request budget exhausted.", code="doc_ai_timeout", http_status=504)
                    return {"timeout_in_seconds": max(1, math.floor(remaining)), "max_retries": 0}
                start_resp = client.doc_ai.parse(
                    idempotency_key=idempotency_key,
                    file=[(safe_name, io.BytesIO(pdf_bytes), "application/pdf")],
                    language=language or "en-IN",
                    output_format="json",
                    request_options=doc_request_options(),
                )
                job_id = str(getattr(start_resp, "job_id", "") or "").strip()
                if not job_id:
                    raise MalformedResponseError(
                        "Document AI did not return a job ID.",
                        recovery_action="Retry later or paste the notice text manually.",
                    )
                status_str = "pending"  # type: ignore[assignment]
                while True:
                    if is_cancelled and is_cancelled():
                        return DocAIJobResult(
                            job_id=job_id,
                            session_id=session_id,
                            filename=safe_name,
                            status="cancelled",
                            page_count=page_count,
                            warnings=["Document parsing cancelled because the session or job was closed."],
                            mode=self.settings.active_mode,
                        )
                    st = client.doc_ai.get_status(job_id, request_options=doc_request_options())
                    cur = str(getattr(st, "status", "") or "").lower()
                    if cur in _DOC_AI_TERMINAL_STATES:
                        status_str = cur  # type: ignore[assignment]
                        break
                    if time.monotonic() >= deadline:
                        raise SarvamIntegrationError(
                            "Document AI parsing timed out while polling job status.",
                            code="doc_ai_timeout",
                            http_status=504,
                            retryable=True,
                            recovery_action="Retry with a smaller one-page PDF or paste text manually.",
                        )
                    time.sleep(min(self.settings.doc_ai_poll_interval_seconds, max(0.05, deadline - time.monotonic())))

                if status_str in {"failed", "rejected"}:
                    raise SarvamIntegrationError(
                        f"Document AI job ended with status '{status_str}'.",
                        code="doc_ai_job_failed",
                        http_status=502,
                        recovery_action="Verify the PDF is readable and contains a public/synthetic notice.",
                    )
                raw_results = client.doc_ai.get_results(job_id, format="json", request_options=doc_request_options())
                pages = _extract_doc_ai_pages(raw_results)
                if not pages:
                    raise MalformedResponseError(
                        "Document AI returned no readable text blocks.",
                        recovery_action="Check that the PDF is legible or type the notice manually.",
                    )
                warnings = (
                    ["Only part of the document could be parsed; check all pages against the original."]
                    if status_str == "partially_completed"
                    else []
                )
                if {p.page for p in pages} != set(range(1, page_count + 1)):
                    status_str = "partially_completed"
                    warnings.append("Parsed page coverage differs from the uploaded PDF; review the original notice.")
        except Exception as exc:
            err = _classify_sdk_error(exc, "doc_ai")
            self.sarvam._record_usage(service="doc_ai", model="doc-ai:v1", started=started, status="error")
            raise err

        extracted_text = "\n\n".join(f"[Page {p.page}] {p.text}" for p in pages)
        self.sarvam._record_usage(
            service="doc_ai",
            model="doc-ai:v1",
            started=started,
            status=status_str,
            input_units=page_count,
        )
        return DocAIJobResult(
            job_id=job_id,
            session_id=session_id,
            filename=safe_name,
            status=status_str,
            page_count=len(pages) or page_count,
            source_lang="en-IN" if self.settings.active_mode == "mock" else language,
            pages=pages,
            extracted_text=extracted_text,
            warnings=warnings,
            provider_notice=("Mock parse only; no PDF was uploaded externally." if self.settings.active_mode == "mock" else
                "Document bytes were submitted for external Document AI parsing. Do not upload private student data; provider-side deletion is not guaranteed."),
            mode=self.settings.active_mode,
        )

    # ------------------------------------------------------------------ #
    # Phase 4: Token Factory Embeddings & Grounded FAQ (POST /v2/embeddings)
    # ------------------------------------------------------------------ #
    def embed_texts(
        self,
        texts: list[str],
        *,
        task: Literal["document", "query"] = "query",
        titles: list[str] | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []
        self._require_non_offline("Token Factory Embeddings")
        prefixed: list[str] = []
        for idx, text in enumerate(texts):
            if task == "document":
                title = (titles[idx] if titles and idx < len(titles) else "none") or "none"
                prefixed.append(f"title: {title} | text: {text}")
            else:
                prefixed.append(f"task: search result | query: {text}")

        started = time.perf_counter()
        self.faults.embeddings_calls += 1
        try:
            self.faults.maybe_raise(self.faults.embeddings_error, "embeddings")
            if self.settings.active_mode == "mock":
                vectors = [mock_embed_text(t) for t in texts]
            else:
                if not self.settings.has_api_key and self._http_client is None:
                    raise AuthError(
                        "SARVAM_API_KEY is missing for Token Factory embeddings.",
                        recovery_action="Set SARVAM_API_KEY in .env or stay in mock mode.",
                    )
                headers = {
                    "api-subscription-key": self.settings.sarvam_api_key,
                    "Content-Type": "application/json",
                }
                body = {
                    "model": self.settings.embeddings_model,
                    "input": prefixed,
                    "encoding_format": "float",
                }
                if self._http_client is not None:
                    resp = self._http_client.post(self.settings.embeddings_url, headers=headers, json=body)
                else:
                    with httpx.Client(timeout=self.settings.timeout_seconds) as client:
                        resp = client.post(self.settings.embeddings_url, headers=headers, json=body)
                if resp.status_code in (401, 403):
                    raise AuthError("Embeddings authentication failed.", recovery_action="Verify SARVAM_API_KEY.")
                if resp.status_code == 402:
                    raise SarvamIntegrationError("Credits depleted for embeddings.", code="credits_depleted", http_status=402)
                if resp.status_code == 429:
                    raise SarvamIntegrationError("Embeddings rate limited.", code="rate_limited", http_status=429, retryable=True)
                if resp.status_code >= 400:
                    raise SarvamIntegrationError(
                        f"Embeddings request failed (HTTP {resp.status_code}).",
                        code="embeddings_failed",
                        http_status=502,
                    )
                payload = resp.json()
                rows = payload.get("data")
                if not isinstance(rows, list) or len(rows) != len(texts):
                    raise MalformedResponseError(
                        "Embeddings response did not match input count.",
                        recovery_action="Retry FAQ search later.",
                    )
                if not all(isinstance(row, dict) and type(row.get("index")) is int for row in rows) or {row["index"] for row in rows} != set(range(len(texts))):
                    raise MalformedResponseError("Embeddings response contained invalid or duplicate indexes.")
                ordered = sorted(rows, key=lambda r: r["index"])
                vectors = []
                for row in ordered:
                    emb = row.get("embedding")
                    if (not isinstance(emb, list) or len(emb) != 768 or not all(type(v) in (int, float) and math.isfinite(v) for v in emb)
                            or not math.isfinite(math.hypot(*emb)) or math.hypot(*emb) == 0):
                        raise MalformedResponseError("Embeddings response contained invalid vector values.")
                    vectors.append([float(v) for v in emb])
        except Exception as exc:
            err = _classify_sdk_error(exc, "embeddings")
            self.sarvam._record_usage(service="embeddings", model=self.settings.embeddings_model, started=started, status="error")
            raise err

        self.sarvam._record_usage(
            service="embeddings",
            model=self.settings.embeddings_model,
            started=started,
            status="ok",
            input_units=len(texts),
        )
        return vectors

    def search_faq(
        self,
        query: str,
        *,
        top_k: int = 3,
        explain: bool = False,
    ) -> FAQSearchResult:
        self._require_flag(self.settings.enable_faq_embeddings, "Token Factory FAQ search", "ENABLE_FAQ_EMBEDDINGS")
        self._require_non_offline("Token Factory FAQ search")

        cleaned = (query or "").strip()
        if not cleaned:
            raise UnsupportedOptionError(
                "FAQ search query cannot be empty.",
                code="empty_query",
                recovery_action="Type a campus help-desk question to search approved FAQs.",
            )
        version, entries = load_campus_faq(self.settings.campus_faq_path)
        if not entries:
            return FAQSearchResult(
                query=cleaned,
                model=self.settings.embeddings_model,
                abstained=True,
                reason="No approved FAQ corpus entries are available.",
                threshold=self.settings.faq_min_similarity,
                mode=self.settings.active_mode,
            )

        digest = hashlib.sha256(json.dumps(entries, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        cache_key = (f"{version}:{digest}", self.settings.embeddings_model, self.settings.active_mode)
        with self._faq_cache_lock:
            if self._faq_cache is None or self._faq_cache[0] != cache_key:
                doc_texts = [f"{e['question']} {e['answer']}" for e in entries]
                doc_titles = [e["title"] for e in entries]
                doc_vecs = self.embed_texts(doc_texts, task="document", titles=doc_titles)
                self._faq_cache = (cache_key, entries, doc_vecs)
            _, cached_entries, cached_vecs = self._faq_cache

        query_vec = self.embed_texts([cleaned], task="query")[0]
        scored = [
            (cosine_similarity(query_vec, vec), entry)
            for vec, entry in zip(cached_vecs, cached_entries)
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        threshold = self.settings.faq_min_similarity
        best_similarity = round(scored[0][0], 4) if scored else None
        scoped = [(score, entry) for score, entry in scored if faq_scope_matches(cleaned, entry.get("scope_terms"))]
        top_hits = [
            FAQHit(**{key: value for key, value in entry.items() if key != "scope_terms"}, score=round(score, 4))
            for score, entry in scoped[: max(1, min(top_k, 5))]
            if score >= threshold
        ]
        if not top_hits:
            return FAQSearchResult(
                query=cleaned,
                model=self.settings.embeddings_model,
                abstained=True,
                reason=("No approved English FAQ topic and request matched. Try a more specific English question or ask staff." if not scoped else
                        "No approved FAQ entry matched strongly enough. Please ask help-desk staff directly."),
                threshold=threshold,
                best_similarity=best_similarity,
                scope_match_count=len(scoped),
                mode=self.settings.active_mode,
            )

        explanation: str | None = None
        warnings: list[str] = ["Synthetic sample FAQ — verify policies with your college office."]
        if explain:
            if self.settings.active_mode == "mock":
                best = top_hits[0]
                explanation = f"Based on [{best.id}] ({best.citation}): {best.answer}"
            else:
                try:
                    client = self.sarvam._ensure_live_allowed()
                    sources = "\n".join(f"[{h.id}] {h.title} ({h.citation}): {h.answer}" for h in top_hits)
                    resp = client.chat.completions(
                        model=self.settings.llm_model,
                        messages=[
                            {
                                "role": "system",
                                "content": (
                                    "Answer the student's question in 1-2 short, plain-language sentences using ONLY "
                                    "the provided FAQ entries. Cite the entry ID(s) like [FAQ-01]. Preserve all times, "
                                    "days, and room numbers exactly. Never invent policies."
                                ),
                            },
                            {"role": "user", "content": f"Question: {cleaned}\n\nApproved FAQ:\n{sources}"},
                        ],
                        temperature=0.0,
                        max_tokens=160,
                        request_options=self.sarvam._request_options(),
                    )
                    choices = getattr(resp, "choices", None) or []
                    if choices:
                        msg = getattr(choices[0], "message", None)
                        content = getattr(msg, "content", None)
                        if isinstance(content, str) and content.strip():
                            # Only accept an extractive answer with a real citation; arbitrary
                            # model paraphrases cannot be mechanically certified as policy facts.
                            candidate = content.strip()
                            cited = re.findall(r"\[(FAQ-[^\]]+)\]", candidate)
                            candidate_body = re.sub(r"\[FAQ-[^\]]+\]", "", candidate).strip(" :.-\n")
                            if cited and all(cid in {h.id for h in top_hits} for cid in cited) and any(candidate_body == h.answer.strip(" :.-\n") and h.id in cited for h in top_hits):
                                explanation = candidate
                            else:
                                best = top_hits[0]
                                explanation = f"[{best.id}] {best.answer}"
                                warnings.append("Generated explanation was not verifiably extractive; showing the cited FAQ text instead.")
                except Exception as exc:
                    err = _classify_sdk_error(exc, "faq_explain")
                    warnings.append(f"Plain-language FAQ explanation unavailable ({err.code}); read cited source below.")

        return FAQSearchResult(
            query=cleaned,
            model=self.settings.embeddings_model,
            abstained=False,
            threshold=threshold,
            best_similarity=best_similarity,
            scope_match_count=len(scoped),
            hits=top_hits,
            explanation=explanation,
            warnings=warnings,
            mode=self.settings.active_mode,
        )
