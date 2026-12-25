"""Session state and safe teardown manager (no cross-session leakage)."""

from __future__ import annotations

import shutil
import tempfile
import threading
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
    requires_confirmation: bool = True
    cache_hit: bool = False
    mode: str = "mock"
    superseded: bool = False


@dataclass
class SessionState:
    session_id: str
    buffer: TokenBuffer
    cache: SessionCache = field(default_factory=SessionCache)
    drafts: dict[str, DraftRecord] = field(default_factory=dict)
    latest_draft_id: str | None = None
    temp_dir: Path | None = None
    last_caption: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def ensure_temp_dir(self) -> Path:
        if self.temp_dir is None or not self.temp_dir.exists():
            self.temp_dir = Path(tempfile.mkdtemp(prefix=f"signsetu_{self.session_id[:8]}_"))
        return self.temp_dir

    def invalidate_drafts(self) -> None:
        for rec in self.drafts.values():
            rec.superseded = True
        self.latest_draft_id = None

    def cleanup_temp(self) -> bool:
        removed = False
        if self.temp_dir is not None and self.temp_dir.exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)
            removed = True
        self.temp_dir = None
        return removed

    def teardown(self) -> dict[str, Any]:
        with self.lock:
            had_temp = self.cleanup_temp()
            draft_count = len(self.drafts)
            self.drafts.clear()
            self.latest_draft_id = None
            self.last_caption = None
            self.buffer.clear()
            self.cache.clear()
        return {
            "session_id": self.session_id,
            "drafts_cleared": draft_count,
            "temp_dir_removed": had_temp,
            "devices_released": True,
        }


class SessionManager:
    """In-memory session registry isolating buffers, drafts, caches, and temp files."""

    def __init__(self, default_target_lang: str = "od-IN") -> None:
        self._default_target_lang = default_target_lang
        self._sessions: dict[str, SessionState] = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None = None) -> SessionState:
        sid = (session_id or "").strip() or uuid.uuid4().hex
        with self._lock:
            state = self._sessions.get(sid)
            if state is None:
                state = SessionState(
                    session_id=sid,
                    buffer=TokenBuffer(target_lang=self._default_target_lang),
                )
                self._sessions[sid] = state
            return state

    def get(self, session_id: str) -> SessionState | None:
        with self._lock:
            return self._sessions.get(session_id)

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
