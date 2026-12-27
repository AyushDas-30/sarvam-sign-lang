"""Unified editable token buffer with event deduplication and revision tracking."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TokenEvent:
    event_id: str
    gloss: str
    source: str = "manual"  # "manual" or "camera"


@dataclass
class TokenBuffer:
    """Single source of truth for manual and camera tokens in one session."""

    tokens: list[TokenEvent] = field(default_factory=list)
    seen_event_ids: set[str] = field(default_factory=set)
    revision: int = 0
    target_lang: str = "od-IN"

    def append(self, gloss: str, *, event_id: str | None = None, source: str = "manual") -> bool:
        """Append a token if event_id has not been processed. Returns True if appended."""
        cleaned = gloss.strip()
        if not cleaned:
            return False
        if event_id is not None:
            if event_id in self.seen_event_ids:
                return False
            self.seen_event_ids.add(event_id)
        eid = event_id or f"{source}-{self.revision + 1}-{len(self.tokens) + 1}"
        self.tokens.append(TokenEvent(event_id=eid, gloss=cleaned, source=source))
        self.revision += 1
        return True

    def replace_all(self, glosses: list[str], *, source: str = "manual") -> int:
        """Replace token list atomically and bump revision if anything changed."""
        cleaned = [g.strip() for g in glosses if g and g.strip()]
        current = [t.gloss for t in self.tokens]
        if cleaned != current:
            self.tokens = [
                TokenEvent(event_id=f"{source}-{self.revision + 1}-{i}", gloss=g, source=source)
                for i, g in enumerate(cleaned)
            ]
            self.revision += 1
        return self.revision

    def replace_at(self, index: int, gloss: str) -> int:
        """Correct a token in place and bump revision."""
        if not (0 <= index < len(self.tokens)):
            raise IndexError("Token index out of range.")
        cleaned = gloss.strip()
        if not cleaned:
            raise ValueError("Replacement gloss cannot be empty.")
        old = self.tokens[index]
        self.tokens[index] = TokenEvent(event_id=old.event_id, gloss=cleaned, source="manual")
        self.revision += 1
        return self.revision

    def undo(self) -> TokenEvent | None:
        """Remove last token and bump revision."""
        if not self.tokens:
            return None
        removed = self.tokens.pop()
        self.revision += 1
        return removed

    def clear(self) -> None:
        """Clear all tokens and bump revision."""
        self.tokens.clear()
        self.seen_event_ids.clear()
        self.revision += 1

    def set_target_lang(self, target_lang: str) -> int:
        """Changing target language invalidates prior drafts by bumping revision."""
        if target_lang != self.target_lang:
            self.target_lang = target_lang
            self.revision += 1
        return self.revision

    def gloss_list(self) -> list[str]:
        return [t.gloss for t in self.tokens]
