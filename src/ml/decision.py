"""Live gesture decision state machine (guide.md §5).

State flow:
    Idle -> Candidate -> Accepted -> Idle (only after sustained neutral release)
    Idle -> Review suggestion (on idle timeout when tokens exist; NEVER auto-speaks)

Guarantees:
- Emits ONE accepted token event per hold (with unique event_id).
- Requires sustained stable evidence (~250 ms) before accepting.
- Requires sustained neutral release before accepting the same sign again.
- Rejects background, low-confidence, and ambiguous-margin predictions.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal, Optional

DecisionState = Literal["Idle", "Candidate", "Accepted", "Review"]
DecisionEventType = Literal["none", "candidate", "accepted", "unknown", "released", "suggest_review"]


@dataclass(frozen=True)
class DecisionEvent:
    event_type: DecisionEventType
    state: DecisionState
    timestamp_s: float
    event_id: Optional[str] = None
    label: Optional[str] = None
    confidence: float = 0.0
    margin: float = 0.0
    reason: Optional[str] = None


class GestureDecisionEngine:
    """Deterministic temporal gate turning per-window probabilities into safe token events."""

    def __init__(
        self,
        *,
        min_confidence: float = 0.75,
        min_margin: float = 0.15,
        background_label: str = "BACKGROUND",
        min_stable_ms: float = 250.0,
        neutral_release_ms: float = 300.0,
        idle_review_timeout_s: float = 2.0,
    ) -> None:
        self.min_confidence = float(min_confidence)
        self.min_margin = float(min_margin)
        self.background_label = background_label
        self.min_stable_s = min_stable_ms / 1000.0
        self.neutral_release_s = neutral_release_ms / 1000.0
        self.idle_review_timeout_s = float(idle_review_timeout_s)

        self.state: DecisionState = "Idle"
        self._candidate_label: Optional[str] = None
        self._candidate_since_s: Optional[float] = None
        self._accepted_label: Optional[str] = None
        self._neutral_since_s: Optional[float] = None
        self._idle_since_s: Optional[float] = None
        self._review_suggested: bool = False
        self._tracking_gap_since_s: Optional[float] = None
        self._last_update_s: Optional[float] = None
        self.has_tokens: bool = False
        self.accepted_count: int = 0
        self.rejected_count: int = 0

    def reset(self) -> None:
        self.state = "Idle"
        self._candidate_label = None
        self._candidate_since_s = None
        self._accepted_label = None
        self._neutral_since_s = None
        self._idle_since_s = None
        self._review_suggested = False
        self._tracking_gap_since_s = None
        self._last_update_s = None

    def _classify_frame(self, probs: dict[str, float]) -> tuple[Optional[str], float, float, str]:
        if not probs:
            return None, 0.0, 0.0, "empty_probabilities"
        ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        top_label, top_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0.0
        margin = top_score - second_score

        if top_label == self.background_label:
            return None, top_score, margin, "background"
        if top_score < self.min_confidence:
            return None, top_score, margin, "low_confidence"
        if margin < self.min_margin:
            return None, top_score, margin, "ambiguous_margin"
        return top_label, top_score, margin, "valid"

    def tracking_gap(self, timestamp_s: float, *, sustained: bool = False) -> DecisionEvent:
        """Pause a candidate; never accept on missing evidence or count it as classifier rejection."""
        if self._tracking_gap_since_s is None:
            self._tracking_gap_since_s = self._last_update_s if self._last_update_s is not None else timestamp_s
        if self.state == "Accepted" and self._neutral_since_s is None:
            self._neutral_since_s = timestamp_s
        if sustained:
            # Sustained loss can release a held gesture and clears a pending candidate.
            # Preserve the first missing timestamp for neutral timing.
            event = self.update(timestamp_s, {}, count_rejection=False)
            if event.event_type in {"released", "suggest_review"}:
                return event
        return DecisionEvent("none", self.state, timestamp_s, reason="tracking_gap")

    def update(self, timestamp_s: float, probs: dict[str, float], *, count_rejection: bool = True) -> DecisionEvent:
        """Advance decision state for one prediction timestamp."""
        label, conf, margin, status = self._classify_frame(probs)
        if self._tracking_gap_since_s is not None:
            gap = max(0.0, timestamp_s - self._tracking_gap_since_s)
            if self._candidate_since_s is not None:
                # Exclude all elapsed time between last observed evidence and
                # resumption; at low FPS a long gap restarts stabilization.
                if gap <= 0.35 and label == self._candidate_label:
                    self._candidate_since_s += gap
                else:
                    self._candidate_label = None
                    self._candidate_since_s = None
            self._tracking_gap_since_s = None
        self._last_update_s = timestamp_s

        if self.state == "Accepted":
            if label is None:
                if self._neutral_since_s is None:
                    self._neutral_since_s = timestamp_s
                if (timestamp_s - self._neutral_since_s) >= self.neutral_release_s:
                    self.state = "Idle"
                    self._accepted_label = None
                    self._neutral_since_s = None
                    self._idle_since_s = timestamp_s
                    return DecisionEvent(
                        event_type="released",
                        state=self.state,
                        timestamp_s=timestamp_s,
                        confidence=conf,
                        margin=margin,
                        reason="neutral_release",
                    )
                return DecisionEvent(
                    event_type="none",
                    state=self.state,
                    timestamp_s=timestamp_s,
                    label=self._accepted_label,
                    confidence=conf,
                    margin=margin,
                    reason="awaiting_neutral_release",
                )

            # Valid gesture still present (either same sign held or transition without release).
            self._neutral_since_s = None
            return DecisionEvent(
                event_type="none",
                state=self.state,
                timestamp_s=timestamp_s,
                label=self._accepted_label,
                confidence=conf,
                margin=margin,
                reason="hold_suppressed" if label == self._accepted_label else "awaiting_release_before_new_sign",
            )

        # Idle or Candidate (or Review returning to signing)
        if label is None:
            if count_rejection:
                self.rejected_count += 1
            was_candidate = self.state == "Candidate"
            self._candidate_label = None
            self._candidate_since_s = None
            self.state = "Idle"
            if self._idle_since_s is None:
                self._idle_since_s = timestamp_s

            if (
                self.has_tokens
                and not self._review_suggested
                and (timestamp_s - self._idle_since_s) >= self.idle_review_timeout_s
            ):
                self.state = "Review"
                self._review_suggested = True
                return DecisionEvent(
                    event_type="suggest_review",
                    state=self.state,
                    timestamp_s=timestamp_s,
                    confidence=conf,
                    margin=margin,
                    reason="idle_timeout_review_only_no_auto_speech",
                )

            return DecisionEvent(
                event_type="unknown" if was_candidate or status != "background" else "none",
                state=self.state,
                timestamp_s=timestamp_s,
                confidence=conf,
                margin=margin,
                reason=status,
            )

        # Valid positive candidate seen!
        self._idle_since_s = None
        self._review_suggested = False
        if self._candidate_label != label:
            self._candidate_label = label
            self._candidate_since_s = timestamp_s
            self.state = "Candidate"
            return DecisionEvent(
                event_type="candidate",
                state=self.state,
                timestamp_s=timestamp_s,
                label=label,
                confidence=conf,
                margin=margin,
            )

        assert self._candidate_since_s is not None
        if (timestamp_s - self._candidate_since_s) >= self.min_stable_s:
            self.state = "Accepted"
            self._accepted_label = label
            self._candidate_label = None
            self._candidate_since_s = None
            self._neutral_since_s = None
            self.has_tokens = True
            self.accepted_count += 1
            return DecisionEvent(
                event_type="accepted",
                state=self.state,
                timestamp_s=timestamp_s,
                event_id=uuid.uuid4().hex,
                label=label,
                confidence=conf,
                margin=margin,
            )

        self.state = "Candidate"
        return DecisionEvent(
            event_type="candidate",
            state=self.state,
            timestamp_s=timestamp_s,
            label=label,
            confidence=conf,
            margin=margin,
            reason="stabilizing",
        )
