"""Unit tests for TokenBuffer deduplication and revision invalidation."""

from __future__ import annotations

from src.pipeline.buffer import TokenBuffer


def test_buffer_deduplicates_event_ids() -> None:
    buf = TokenBuffer()
    assert buf.append("I", event_id="evt-1", source="camera") is True
    assert buf.append("I", event_id="evt-1", source="camera") is False
    assert buf.gloss_list() == ["I"]
    assert buf.revision == 1


def test_buffer_edits_bump_revision() -> None:
    buf = TokenBuffer(target_lang="od-IN")
    buf.replace_all(["I", "NEED", "HELP"])
    r1 = buf.revision
    buf.replace_at(1, "NO")
    r2 = buf.revision
    assert r2 > r1
    assert buf.gloss_list() == ["I", "NO", "HELP"]

    buf.set_target_lang("hi-IN")
    r3 = buf.revision
    assert r3 > r2

    removed = buf.undo()
    assert removed is not None and removed.gloss == "HELP"
    assert buf.revision > r3

    buf.clear()
    assert buf.gloss_list() == []
    assert buf.revision > r3 + 1
