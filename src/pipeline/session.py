"""Session state and safe teardown manager (no cross-session leakage)."""

from __future__ import annotations

import shutil
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.pipeline.buffer import TokenBuffer
from src.pipeline.cache import SessionCache


@dataclass
class DraftRecord:
    draft_id: str
    session_id: str
    revision: int
    glosses: list[str]
    source_sentence: str
    translated_text: str
    target_lang: str
    warnings: list[str]
    unsupported_concepts: list[str]
    review_required: bool = False
    manually_reviewed: bool = False
    requires_confirmation: bool = True
    cache_hit: bool = False
    mode: str = "mock"
    superseded: bool = False
    prism_review: dict[str, Any] | None = None


@dataclass
class SessionState:
    session_id: str
    buffer: TokenBuffer
    pending_camera_event_ids: set[str] = field(default_factory=set)
    cache: SessionCache = field(default_factory=SessionCache)
    drafts: dict[str, DraftRecord] = field(default_factory=dict)
    doc_jobs: dict[str, Any] = field(default_factory=dict)
    pending_doc_requests: set[str] = field(default_factory=set)
    cancelled_doc_jobs: set[str] = field(default_factory=set)
    latest_draft_id: str | None = None
    temp_dir: Path | None = None
    last_caption: str | None = None
    generation: int = 0
    caption_generation: int = 0
    closed: bool = False
    last_activity: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def ensure_temp_dir(self) -> Path:
        if self.temp_dir is None or not self.temp_dir.exists():
            self.temp_dir = Path(tempfile.mkdtemp(prefix="signsetu_"))
        return self.temp_dir

    def invalidate_drafts(self) -> None:
        self.generation += 1
        for rec in self.drafts.values():
            rec.superseded = True
        self.latest_draft_id = None

    def cleanup_temp(self) -> bool:
        removed = False
        if self.temp_dir is not None and self.temp_dir.exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)
            removed = not self.temp_dir.exists()
            if not removed:
                return False
        self.temp_dir = None
        return removed

    def teardown(self) -> dict[str, Any]:
        with self.lock:
            self.closed = True
            self.generation += 1
            self.caption_generation += 1
            had_temp = self.cleanup_temp()
            draft_count = len(self.drafts)
            self.drafts.clear()
            self.cancelled_doc_jobs.update(self.doc_jobs.keys())
            self.doc_jobs.clear()
            self.pending_doc_requests.clear()
            self.latest_draft_id = None
            self.last_caption = None
            self.buffer.clear()
            self.pending_camera_event_ids.clear()
            self.cache.clear()
        return {
            "session_id": self.session_id,
            "drafts_cleared": draft_count,
            "temp_dir_removed": had_temp,
            "devices_released": True,
        }


class SessionManager:
    """In-memory session registry isolating buffers, drafts, caches, and temp files."""

    def __init__(self, default_target_lang: str = "od-IN", *, max_sessions: int = 64, idle_seconds: float = 1800, on_evict=None) -> None:
        self._default_target_lang = default_target_lang
        self._max_sessions = max_sessions
        self._idle_seconds = idle_seconds
        self._on_evict = on_evict
        self._sessions: dict[str, SessionState] = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None = None) -> SessionState:
        sid = (session_id or "").strip() or uuid.uuid4().hex
        now = time.monotonic()
        evicted = []
        with self._lock:
            for key, value in list(self._sessions.items()):
                if now - value.last_activity >= self._idle_seconds:
                    evicted.append(self._sessions.pop(key))
            state = self._sessions.get(sid)
            if state is None:
                if len(self._sessions) >= self._max_sessions:
                    oldest = min(self._sessions, key=lambda k: self._sessions[k].last_activity)
                    evicted.append(self._sessions.pop(oldest))
                state = SessionState(session_id=sid, buffer=TokenBuffer(target_lang=self._default_target_lang))
                self._sessions[sid] = state
            state.last_activity = now
        for old in evicted:
            if self._on_evict:
                self._on_evict(old.session_id)
            old.teardown()
        return state

    def get(self, session_id: str) -> SessionState | None:
        with self._lock:
            state = self._sessions.get(session_id)
            if state is not None:
                now = time.monotonic()
                if now - state.last_activity >= self._idle_seconds:
                    return None
                state.last_activity = now
            return state

    def expire_idle(self) -> int:
        now = time.monotonic()
        with self._lock:
            expired = [self._sessions.pop(key) for key, value in list(self._sessions.items())
                       if now - value.last_activity >= self._idle_seconds]
        for state in expired:
            if self._on_evict:
                self._on_evict(state.session_id)
            state.teardown()
        return len(expired)

    def close_all(self) -> None:
        with self._lock:
            states = list(self._sessions.values())
            self._sessions.clear()
        for state in states:
            if self._on_evict:
                self._on_evict(state.session_id)
            state.teardown()

    def delete(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._sessions.pop(session_id, None)
        if state is None:
            return {
                "session_id": session_id,
                "found": False,
                "drafts_cleared": 0,
                "temp_dir_removed": False,
                "devices_released": True,
            }
        result = state.teardown()
        result["found"] = True
        return result
