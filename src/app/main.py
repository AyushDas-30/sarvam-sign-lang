"""Local FastAPI service for SignSetu (loopback-only, strict origin and privacy boundaries)."""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from src.pipeline.conversation import ConversationPipeline
from src.sarvam.client import SarvamService
from src.sarvam.config import Settings, load_settings
from src.sarvam.errors import SarvamIntegrationError
from src.sarvam.offline import get_offline_example, list_offline_examples
from src.sarvam.validators import load_clip_manifest


class DraftRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    glosses: list[str] = Field(min_length=1, max_length=50)
    target_lang: Optional[str] = None
    context: Optional[str] = Field(default=None, max_length=200)
    formal: bool = False
    request_revision: Optional[int] = None


class SessionEditRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)
    glosses: Optional[list[str]] = None
    target_lang: Optional[str] = None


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


def create_app(
    settings: Settings | None = None,
    sarvam: SarvamService | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    pipeline = ConversationPipeline(cfg, sarvam=sarvam)

    app = FastAPI(
        title="SignSetu Local Service",
        version="0.2.0-phase2",
        docs_url="/docs",
    )
    app.state.settings = cfg
    app.state.pipeline = pipeline

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Session-ID"],
    )

    @app.exception_handler(SarvamIntegrationError)
    async def sarvam_error_handler(_request, exc: SarvamIntegrationError):  # type: ignore[no-untyped-def]
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "active_mode": cfg.active_mode,
            "has_api_key": cfg.has_api_key,
            "phase": "phase-2-interface",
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
        audio_bytes = await audio.read()
        result = pipeline.caption_audio(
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
        """WebSocket contract stub for Phase 1 with strict origin validation."""
        origin = ws.headers.get("origin")
        if origin is not None and origin not in cfg.allowed_origins:
            await ws.close(code=1008, reason="Origin not allowed")
            return
        await ws.accept()
        caps = pipeline.get_capabilities()
        try:
            await ws.send_json(
                {
                    "event": "status",
                    "camera_recognition_available": caps["camera_recognition_available"],
                    "reason": caps["camera_status_reason"],
                    "fallback": "manual_selection",
                }
            )
            while True:
                msg = await ws.receive_json()
                action = msg.get("action") if isinstance(msg, dict) else None
                if action == "stop":
                    await ws.send_json({"event": "stopped", "devices_released": True})
                    await ws.close()
                    return
                await ws.send_json(
                    {
                        "event": "status",
                        "camera_recognition_available": caps["camera_recognition_available"],
                        "reason": caps["camera_status_reason"],
                        "fallback": "manual_selection",
                    }
                )
        except WebSocketDisconnect:
            return

    return app


app = create_app()
