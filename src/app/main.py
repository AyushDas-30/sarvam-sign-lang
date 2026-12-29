"""Local FastAPI service for SignSetu (loopback-only, strict origin and privacy boundaries)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections import deque
from typing import Any, Callable, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from src.pipeline.conversation import ConversationPipeline
from src.sarvam.client import SarvamService
from src.sarvam.config import PROJECT_ROOT, Settings, load_settings
from src.sarvam.errors import SarvamIntegrationError, AudioValidationError
from src.sarvam.expansion_service import SarvamExpansionService
from src.sarvam.offline import get_offline_example, list_offline_examples
from src.sarvam.validators import load_clip_manifest
from src.vision.live import LiveVisionConfig, LiveVisionRunner, VisionSessionManager, inspect_model_bundle_status
from src.vision.browser import BrowserVisionRunner


class DraftRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    glosses: list[str] = Field(min_length=1, max_length=50)
    target_lang: Optional[str] = None
    context: Optional[str] = Field(default=None, max_length=200)
    formal: bool = False
    request_revision: Optional[int] = None


class SessionEditRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    glosses: Optional[list[str]] = Field(default=None, max_length=50)
    target_lang: Optional[str] = None
    resolved_camera_event_ids: list[str] = Field(default_factory=list, max_length=5000)


class DraftReviewRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    draft_id: str = Field(min_length=1, max_length=128)
    revision: int
    source_sentence: str = Field(min_length=1, max_length=500)
    translated_text: str = Field(min_length=1, max_length=500)
    meaning_confirmed: bool = False


class SpeakRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    draft_id: str = Field(min_length=1, max_length=128)
    revision: int
    confirmed: bool = False
    override_text: Optional[str] = Field(default=None, max_length=500)
    voice: Optional[str] = None
    pace: float = 1.0


class ConceptRequest(BaseModel):
    caption: str = Field(max_length=1000)
    vocabulary_version: Optional[str] = None


class DocExplainRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    target_lang: Optional[str] = None


class FAQSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    top_k: int = Field(default=3, ge=1, le=5)
    explain: bool = False


def create_app(
    settings: Settings | None = None,
    sarvam: SarvamService | None = None,
    vision_runner_factory: Callable[..., LiveVisionRunner] | None = None,
    allow_synthetic_bundle: bool = False,
    expansion: SarvamExpansionService | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    vision_manager = VisionSessionManager()
    pipeline = ConversationPipeline(cfg, sarvam=sarvam, vision_manager=vision_manager, expansion=expansion)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async def expire_sessions():
            while True:
                await asyncio.sleep(60)
                await asyncio.to_thread(pipeline.sessions.expire_idle)
        task = asyncio.create_task(expire_sessions())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            await asyncio.to_thread(pipeline.sessions.close_all)
            await asyncio.to_thread(vision_manager.stop_all)

    app = FastAPI(
        title="SignSetu Local Service",
        version="0.3.0-phase5",
        docs_url="/docs",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.pipeline = pipeline
    app.state.vision_manager = vision_manager
    # Expansion live smoke is intentionally local-only until a deployment has real auth.
    expansion_requests: deque[float] = deque()
    expansion_inflight = 0
    public_requests: deque[float] = deque()
    public_count = 0
    public_inflight = 0

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Session-ID"],
    )

    @app.middleware("http")
    async def check_local_origin(request: Request, call_next):
        nonlocal expansion_inflight, public_count, public_inflight
        origin = request.headers.get("origin")
        if origin is not None and origin not in cfg.allowed_origins:
            return JSONResponse(status_code=403, content={"detail": "Origin not allowed"})
        path = request.url.path
        expansion_route = path == "/dictate" or path.startswith("/documents/") or path == "/faq/search" or (path == "/draft" and cfg.enable_prism)
        live_expansion = cfg.active_mode == "live" and expansion_route
        if live_expansion:
            local = {"localhost", "127.0.0.1", "::1"}
            peer = request.client.host if request.client else None
            if (peer not in local or request.url.hostname not in local or cfg.app_host not in local
                    or any(h in request.headers for h in ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip"))
                    or (origin is not None and origin not in {"http://localhost:5173", "http://127.0.0.1:5173"})):
                return JSONResponse(status_code=403, content={"error": "live_expansion_local_only", "message": "Live expansion is restricted to local smoke tests until deployment access controls are configured."})
        if path in ("/documents/parse", "/dictate") and request.method == "POST":
            # Reject unbounded/chunked uploads before multipart parsing.
            length = request.headers.get("content-length")
            if not length or not length.isdecimal() or "transfer-encoding" in request.headers:
                return JSONResponse(status_code=411, content={"error": "length_required", "message": "A bounded upload length is required."})
        if path in ("/caption", "/dictate"):
            length = request.headers.get("content-length")
            if length and length.isdecimal() and int(length) > cfg.max_audio_bytes + 65536:
                return JSONResponse(status_code=413, content={"error": "audio_too_large", "message": "Upload exceeds size limit."})
        if path == "/documents/parse":
            length = request.headers.get("content-length")
            if length and length.isdecimal() and int(length) > cfg.doc_ai_max_bytes + 65536:
                return JSONResponse(status_code=413, content={"error": "document_too_large", "message": "PDF upload exceeds size limit."})
        if not live_expansion:
            # Browser origin checks are not authentication. Bound live paid calls globally.
            paid_public = (cfg.active_mode == "live" and cfg.app_host not in {"localhost", "127.0.0.1", "::1"}
                           and request.method == "POST" and path in {"/draft", "/speak", "/caption", "/concepts"})
            if not paid_public:
                return await call_next(request)
            now = time.monotonic()
            while public_requests and now - public_requests[0] >= 60:
                public_requests.popleft()
            if (public_count >= cfg.public_request_budget or len(public_requests) >= cfg.public_requests_per_minute
                    or public_inflight >= 3):
                return JSONResponse(status_code=429, content={"error": "demo_budget", "message": "Live demo request limit reached.",
                                    "recovery_action": "Keep your draft; try again later or contact the demo owner."}, headers={"Retry-After": "60"})
            public_requests.append(now)
            public_count += 1
            public_inflight += 1
            try:
                return await call_next(request)
            finally:
                public_inflight -= 1
        now = time.monotonic()
        while expansion_requests and now - expansion_requests[0] >= 60:
            expansion_requests.popleft()
        if expansion_inflight >= 2 or len(expansion_requests) >= 20:
            return JSONResponse(status_code=429, content={"error": "expansion_budget", "message": "Local expansion request budget reached. Retry later."})
        expansion_requests.append(now)
        expansion_inflight += 1
        try:
            return await call_next(request)
        finally:
            expansion_inflight -= 1

    @app.exception_handler(SarvamIntegrationError)
    async def sarvam_error_handler(_request, exc: SarvamIntegrationError):  # type: ignore[no-untyped-def]
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "active_mode": cfg.active_mode,
            "has_api_key": cfg.has_api_key,
            "phase": "phase-5-integration",
        }

    @app.get("/capabilities")
    def capabilities() -> dict[str, object]:
        return pipeline.get_capabilities()

    @app.get("/offline-examples")
    def offline_examples() -> dict[str, object]:
        return {
            "mode": "offline_demo",
            "live_recognition": False,
            "live_synthesis": False,
            "examples": list_offline_examples(),
        }

    @app.get("/offline-examples/{example_id}")
    def offline_example_detail(example_id: str) -> dict[str, object]:
        ex = get_offline_example(example_id)
        if ex is None:
            raise HTTPException(status_code=404, detail="Offline example not found.")
        return ex

    @app.post("/session/edit")
    def edit_session(req: SessionEditRequest) -> dict[str, object]:
        return pipeline.edit_session_tokens(
            session_id=req.session_id,
            glosses=req.glosses,
            target_lang=req.target_lang,
            resolved_camera_event_ids=req.resolved_camera_event_ids,
        )

    @app.post("/draft")
    def draft(req: DraftRequest) -> dict[str, object]:
        return pipeline.create_draft(
            session_id=req.session_id,
            glosses=req.glosses,
            target_lang=req.target_lang,
            context=req.context,
            formal=req.formal,
            request_revision=req.request_revision,
        )

    @app.post("/draft/review")
    def review_draft(req: DraftReviewRequest) -> dict[str, object]:
        return pipeline.review_draft(**req.model_dump())

    @app.post("/speak")
    def speak(req: SpeakRequest) -> dict[str, object]:
        result = pipeline.speak_confirmed_draft(
            session_id=req.session_id,
            draft_id=req.draft_id,
            revision=req.revision,
            confirmed=req.confirmed,
            override_text=req.override_text,
            voice=req.voice,
            pace=req.pace,
        )
        return result.model_dump()

    @app.post("/caption")
    async def caption(
        audio: UploadFile = File(...),
        session_id: str = Form("default-session"),
        source_hint: str = Form("auto"),
        mode: str = Form("transcribe"),
    ) -> dict[str, object]:
        try:
            audio_bytes = await audio.read(cfg.max_audio_bytes + 1)
        finally:
            await audio.close()
        if len(audio_bytes) > cfg.max_audio_bytes:
            raise AudioValidationError("Audio exceeds the configured upload limit.", code="audio_too_large")
        result = await asyncio.to_thread(
            pipeline.caption_audio,
            session_id=session_id,
            audio_bytes=audio_bytes,
            content_type=audio.content_type,
            source_hint=source_hint,
            stt_mode=mode,
        )
        return result.model_dump()

    @app.post("/concepts")
    def concepts(req: ConceptRequest) -> dict[str, object]:
        return pipeline.lookup_concepts(
            caption=req.caption,
            vocabulary_version=req.vocabulary_version,
        ).model_dump()

    @app.post("/dictate")
    async def dictate(
        audio: UploadFile = File(...),
        session_id: str = Form("default-session"),
        language_code: str = Form("en-IN"),
        mode: str = Form("transcribe"),
        consent_external_processing: bool = Form(False),
    ) -> dict[str, object]:
        try:
            if cfg.active_mode == "live" and cfg.enable_dictate and not consent_external_processing:
                raise SarvamIntegrationError(
                    "Explicit consent is required before sending audio to Dictate.",
                    code="consent_required", http_status=400,
                    recovery_action="Confirm Dictate processing consent or use a typed reply.",
                )
            audio_bytes = await audio.read(cfg.max_audio_bytes + 1)
        finally:
            await audio.close()
        if len(audio_bytes) > cfg.max_audio_bytes:
            raise AudioValidationError("Audio exceeds the configured upload limit.", code="audio_too_large")
        result = await asyncio.to_thread(
            pipeline.dictate_audio,
            session_id=session_id,
            audio_bytes=audio_bytes,
            content_type=audio.content_type,
            language_code=language_code,
            mode=mode,
        )
        return result.model_dump()

    @app.post("/documents/parse")
    async def parse_document(
        document: UploadFile = File(...),
        session_id: str = Form("default-session"),
        language: str = Form("en-IN"),
        consent_external_processing: bool = Form(False),
        request_id: Optional[str] = Form(None, max_length=128),
    ) -> dict[str, object]:
        try:
            pdf_bytes = await document.read(cfg.doc_ai_max_bytes + 1)
        finally:
            await document.close()
        if len(pdf_bytes) > cfg.doc_ai_max_bytes:
            raise SarvamIntegrationError(
                "PDF exceeds the configured upload limit.",
                code="document_too_large",
                http_status=413,
                recovery_action="Upload a smaller public notice PDF.",
            )
        result = await asyncio.to_thread(
            pipeline.parse_document,
            session_id=session_id,
            pdf_bytes=pdf_bytes,
            filename=document.filename or "notice.pdf",
            content_type=document.content_type,
            language=language,
            consent_external_processing=consent_external_processing,
            request_id=request_id,
        )
        return result.model_dump()

    @app.get("/documents/{job_id}")
    def get_document(
        job_id: str,
        session_id: Optional[str] = Query(default=None),
        x_session_id: Optional[str] = Header(default=None),
    ) -> dict[str, object]:
        sid = session_id or x_session_id
        if not sid:
            raise HTTPException(status_code=400, detail="session_id is required.")
        job = pipeline.get_document_job(session_id=sid, job_id=job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Document job not found for this session.")
        return job.model_dump()

    @app.delete("/documents/{job_id}")
    def delete_document(
        job_id: str,
        session_id: Optional[str] = Query(default=None),
        x_session_id: Optional[str] = Header(default=None),
    ) -> dict[str, object]:
        sid = session_id or x_session_id
        if not sid:
            raise HTTPException(status_code=400, detail="session_id is required.")
        removed = pipeline.delete_document_job(session_id=sid, job_id=job_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Document job not found for this session.")
        return {"job_id": job_id, "session_id": sid, "cancelled": True, "removed": removed, "provider_cancellation_confirmed": False}

    @app.post("/documents/{job_id}/explain")
    def explain_document(job_id: str, req: DocExplainRequest) -> dict[str, object]:
        result = pipeline.explain_document(
            session_id=req.session_id,
            job_id=job_id,
            target_lang=req.target_lang,
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Document job not found for this session.")
        return result.model_dump()

    @app.post("/faq/search")
    def faq_search(req: FAQSearchRequest) -> dict[str, object]:
        return pipeline.search_faq(
            query=req.query,
            top_k=req.top_k,
            explain=req.explain,
        ).model_dump()

    @app.get("/sign-clips/{clip_id}")
    def sign_clip(clip_id: str) -> FileResponse:
        """Serve ONLY rights-cleared, local manifest-listed sign clips (no path traversal)."""
        _version, clips = load_clip_manifest(cfg.manifest_path)
        meta = clips.get(clip_id)
        if meta is None:
            raise HTTPException(status_code=404, detail="Verified sign clip not found.")
        base_dir = cfg.manifest_path.parent.resolve()
        candidate = (base_dir / meta["asset_path"]).resolve()
        try:
            candidate.relative_to(base_dir)
        except ValueError:
            raise HTTPException(status_code=403, detail="Clip path escapes sign cards directory.")
        if not candidate.is_file():
            raise HTTPException(status_code=404, detail="Verified sign clip file is missing.")
        return FileResponse(path=candidate)

    @app.delete("/session")
    def delete_session(
        session_id: Optional[str] = Query(default=None),
        x_session_id: Optional[str] = Header(default=None),
    ) -> dict[str, object]:
        sid = session_id or x_session_id
        if not sid:
            raise HTTPException(
                status_code=400,
                detail="session_id query parameter or X-Session-ID header is required.",
            )
        return pipeline.close_session(sid)

    @app.websocket("/vision")
    async def vision_ws(ws: WebSocket) -> None:
        """Origin-checked local camera + recognition WebSocket (Phase 5).

        All frames, landmarks, and classifier inference remain strictly on this device.
        Accepts JSON actions: `start`, `stop`, `reset`, `ping`.
        Always releases local OpenCV/MediaPipe resources on stop or disconnect.
        """
        origin = ws.headers.get("origin")
        if origin is not None and origin not in cfg.allowed_origins:
            await ws.close(code=1008, reason="Origin not allowed")
            return
        await ws.accept()

        loop = asyncio.get_running_loop()
        outbound_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        preview = None
        wake = asyncio.Event()
        overflow = False
        send_lock = asyncio.Lock()
        active_session_id: Optional[str] = None
        active_runner: Optional[LiveVisionRunner] = None
        camera_generation = 0
        sender_task: Optional[asyncio.Task[None]] = None

        async def _safe_send(payload: dict[str, Any]) -> None:
            async with send_lock:
                await ws.send_json(payload)

        def _enqueue_event(payload: dict[str, Any], generation: int) -> None:
            def _put() -> None:
                nonlocal preview, overflow
                if generation != camera_generation or payload.get("session_id") != active_session_id or vision_manager.get(active_session_id) is not active_runner:
                    return
                if "reset_generation" in payload and payload["reset_generation"] != getattr(active_runner, "reset_generation", None):
                    return
                event = payload.get("event")
                if event == "accepted" and payload.get("event_id") and payload.get("label"):
                    if outbound_queue.full():
                        overflow = True
                    else:
                        update = pipeline.record_camera_event(
                            session_id=str(payload["session_id"]), event_id=str(payload["event_id"]),
                            label=str(payload["label"]), allow_create=False,
                            uncertain=bool(payload.get("uncertain")),
                        )
                        if update["appended"]:
                            outbound_queue.put_nowait(payload)
                        elif len(update["glosses"]) >= 50:
                            overflow = True
                elif event in ("status", "camera_lost", "error", "released", "suggest_review"):
                    if not outbound_queue.full():
                        outbound_queue.put_nowait(payload)
                else:
                    # Only the newest disposable preview/candidate is useful.
                    preview = payload
                wake.set()
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(_put)

        async def _drain_outbound() -> None:
            nonlocal preview, overflow
            while True:
                await wake.wait()
                wake.clear()
                async with send_lock:
                    while not outbound_queue.empty():
                        await ws.send_json(outbound_queue.get_nowait())
                    if overflow:
                        overflow = False
                        await ws.send_json({"event": "error", "reason": "Camera token buffer full. Review the existing tokens and reconnect.", "fallback": "manual_selection"})
                        await ws.close(code=1013)
                        return
                    if preview is not None:
                        msg, preview = preview, None
                        await ws.send_json(msg)

        caps = pipeline.get_capabilities()
        sender_task = asyncio.create_task(_drain_outbound())
        try:
            await _safe_send(
                {
                    "event": "status",
                    "camera_active": False,
                    "camera_recognition_available": caps["camera_recognition_available"],
                    "recognizable_labels": caps["recognizable_labels"],
                    "reason": caps["camera_status_reason"],
                    "fallback": "manual_selection",
                }
            )
            while True:
                # Bound the JSON envelope before decoding any numeric landmarks.
                try:
                    incoming = await asyncio.wait_for(ws.receive(), timeout=45) if isinstance(active_runner, BrowserVisionRunner) else await ws.receive()
                except asyncio.TimeoutError:
                    await ws.close(code=1000, reason="Camera idle timeout")
                    return
                if incoming["type"] == "websocket.disconnect":
                    return
                raw = incoming.get("text")
                if not isinstance(raw, str):
                    await ws.close(code=1003, reason="Only JSON text is accepted")
                    return
                if len(raw) > 16384:
                    await ws.close(code=1009, reason="Message too large")
                    return
                try:
                    msg = json.loads(raw)
                except (ValueError, TypeError):
                    await ws.close(code=1003, reason="Invalid JSON")
                    return
                action = msg.get("action") if isinstance(msg, dict) else None
                if action == "landmarks":
                    if not isinstance(active_runner, BrowserVisionRunner) or vision_manager.get(active_session_id) is not active_runner:
                        await _safe_send({"event": "error", "reason": "Start browser camera first.", "fallback": "manual_selection"})
                        continue
                    if time.monotonic() - (active_runner.stats.started_at_s or time.monotonic()) > 300:
                        await _safe_send({"event": "error", "reason": "Five-minute camera session ended. Restart if needed.", "fallback": "manual_selection"})
                        await ws.close(code=1000)
                        return
                    try:
                        await asyncio.to_thread(active_runner.ingest, msg)
                    except ValueError:
                        await ws.close(code=1003, reason="Invalid landmark envelope")
                        return
                    except Exception:
                        await _safe_send({"event": "error", "reason": "Recognition unavailable. Use manual selection.", "fallback": "manual_selection"})
                        await ws.close(code=1011)
                        return
                    continue

                if action == "stop":
                    if active_session_id is not None:
                        sid = active_session_id
                        camera_generation += 1
                        stopped = await asyncio.to_thread(vision_manager.stop_session, sid)
                        stopped.setdefault("event", "stopped")
                        if stopped.get("devices_released"):
                            active_session_id = None
                            active_runner = None
                    else:
                        stopped = {"event": "stopped", "camera_active": False, "devices_released": True}
                    async with send_lock:
                        while not outbound_queue.empty():
                            await ws.send_json(outbound_queue.get_nowait())
                        preview = None
                        await ws.send_json(stopped)
                    continue

                if action == "reset":
                    if active_session_id is not None:
                        runner = vision_manager.get(active_session_id)
                        if runner is not None:
                            if hasattr(runner, "reset"):
                                runner.reset()
                            else:
                                runner.engine.reset()
                    # Accepted tokens already recorded before reset are retained; send
                    # them before the acknowledgment rather than after it.
                    async with send_lock:
                        preview = None
                        while not outbound_queue.empty():
                            await ws.send_json(outbound_queue.get_nowait())
                        await ws.send_json({"event": "reset_ok", "session_id": active_session_id})
                    continue

                if action == "ping":
                    await _safe_send({"event": "pong"})
                    continue

                if action == "start":
                    req_sid = str(msg.get("session_id") or "").strip() or "default-vision"
                    if len(req_sid) > 128 or (cfg.camera_mode == "browser" and msg.get("source") != "browser"):
                        await _safe_send({"event": "error", "reason": "Invalid camera session or source.", "fallback": "manual_selection"})
                        continue
                    bundle_info = inspect_model_bundle_status(
                        cfg.model_dir, allow_synthetic=allow_synthetic_bundle
                    )
                    if not bundle_info["available"] or bundle_info["bundle"] is None:
                        await _safe_send(
                            {
                                "event": "status",
                                "session_id": req_sid,
                                "camera_active": False,
                                "camera_recognition_available": False,
                                "recognizable_labels": [],
                                "reason": bundle_info["reason"],
                                "fallback": "manual_selection",
                            }
                        )
                        continue

                    if active_session_id is not None:
                        camera_generation += 1
                        stopped = await asyncio.to_thread(vision_manager.stop_session, active_session_id)
                        if not stopped.get("devices_released"):
                            await _safe_send({"event": "error", "reason": "Previous camera release not confirmed.", "fallback": "manual_selection"})
                            continue
                    if vision_manager.get(req_sid) is not None:
                        await _safe_send({"event": "error", "reason": "This session already has a camera connection.", "fallback": "manual_selection"})
                        continue
                    if cfg.camera_mode == "browser" and vision_manager.count() >= 2:
                        await _safe_send({"event": "error", "reason": "Hosted camera is busy. Try manual selection or retry later.", "fallback": "manual_selection"})
                        continue
                    camera_generation += 1
                    generation = camera_generation

                    active_session_id = req_sid
                    raw_min_conf = msg.get("min_confidence")
                    min_conf_val = None
                    if raw_min_conf is not None:
                        try:
                            min_conf_val = max(0.25, min(0.95, float(raw_min_conf)))
                        except (TypeError, ValueError):
                            min_conf_val = None
                    if cfg.camera_mode == "browser" and min_conf_val is not None:
                        min_conf_val = max(bundle_info["bundle"].min_confidence, min_conf_val)
                    try:
                        camera_index = int(msg.get("camera_index", 0))
                    except (ValueError, TypeError):
                        await _safe_send({"event": "error", "reason": "Invalid camera index.", "fallback": "manual_selection"})
                        continue
                    vcfg = LiveVisionConfig(
                        camera_index=camera_index,
                        camera_backend=str(msg.get("camera_backend", "auto")),
                        mirrored_preview=bool(msg.get("mirrored_preview", True)),
                        send_preview=bool(msg.get("send_preview", True)),
                        min_confidence=min_conf_val,
                    )
                    factory = vision_runner_factory or (BrowserVisionRunner if cfg.camera_mode == "browser" else LiveVisionRunner)
                    runner = factory(
                        session_id=req_sid,
                        bundle=bundle_info["bundle"],
                        config=vcfg,
                        on_event=lambda payload, gen=generation: _enqueue_event(payload, gen),
                    )
                    active_runner = runner
                    pipeline.sessions.get_or_create(req_sid)
                    vision_manager.register(req_sid, runner)
                    try:
                        await asyncio.to_thread(runner.start)
                    except Exception:
                        stopped = await asyncio.to_thread(vision_manager.stop_session, req_sid)
                        await _safe_send({"event": "error", "camera_active": False, "reason": "Camera or landmark extractor unavailable. Use manual selection.", "fallback": "manual_selection", "devices_released": stopped.get("devices_released")})
                        if stopped.get("devices_released"):
                            active_session_id = None
                            active_runner = None
                    continue

                await _safe_send(
                    {
                        "event": "status",
                        "camera_active": active_session_id is not None,
                        "camera_recognition_available": caps["camera_recognition_available"],
                        "reason": caps["camera_status_reason"],
                        "fallback": "manual_selection",
                    }
                )
        except WebSocketDisconnect:
            return
        finally:
            if sender_task is not None:
                sender_task.cancel()
            if active_session_id is not None and vision_manager.get(active_session_id) is active_runner:
                await asyncio.to_thread(vision_manager.stop_session, active_session_id)

    frontend_dist = (PROJECT_ROOT / "frontend" / "dist").resolve()
    if frontend_dist.is_dir() and (frontend_dist / "index.html").is_file():
        api_prefixes = (
            "health",
            "capabilities",
            "offline-examples",
            "session",
            "draft",
            "speak",
            "caption",
            "concepts",
            "dictate",
            "documents",
            "faq",
            "sign-clips",
            "vision",
            "docs",
            "redoc",
            "openapi.json",
        )

        @app.get("/", include_in_schema=False)
        def serve_spa_root() -> FileResponse:
            return FileResponse(frontend_dist / "index.html")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa_or_asset(full_path: str) -> FileResponse:
            if any(full_path == p or full_path.startswith(f"{p}/") for p in api_prefixes):
                raise HTTPException(status_code=404, detail="Not found.")
            candidate = (frontend_dist / full_path).resolve()
            try:
                candidate.relative_to(frontend_dist)
            except ValueError:
                raise HTTPException(status_code=403, detail="Forbidden.")
            if candidate.is_file():
                return FileResponse(candidate)
            if full_path.startswith(("assets/", "vision-assets/")):
                raise HTTPException(status_code=404, detail="Asset not found.")
            return FileResponse(frontend_dist / "index.html")

    return app


app = create_app()
