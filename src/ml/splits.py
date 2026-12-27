"""Signer-disjoint dataset splitting and aggregate reporting (guide.md §5).

Rules:
- Split by signer BEFORE generating windows or augmentations.
- Keep all derivatives of a recording (`recording_id`) in the same split.
- 3+ signers: disjoint train / val / test signers (unseen_signer_eval=True).
- 2 signers: reserve 1 signer exclusively for test; split the training signer's
  sessions into train and val (unseen_signer_eval=True, val is session holdout).
- 1 signer: session holdout only (unseen_signer_eval=False, report unavailable).
"""

from __future__ import annotations

from collections import Counter, defaultdict
import random
from dataclasses import dataclass
from typing import Any

from src.vision.metadata import RecordingMetadata


@dataclass
class SplitResult:
    strategy: str
    unseen_signer_eval_available: bool
    train: list[RecordingMetadata]
    val: list[RecordingMetadata]
    test: list[RecordingMetadata]
    warnings: list[str]

    def summary(self) -> dict[str, Any]:
        def _bucket_stats(items: list[RecordingMetadata]) -> dict[str, Any]:
            return {
                "clip_count": len(items),
                "recording_count": len({r.recording_id for r in items}),
                "signers": sorted({r.signer_id for r in items}),
                "sessions": sorted({f"{r.signer_id}:{r.session_id}" for r in items}),
                "class_counts": dict(sorted(Counter(r.label for r in items).items())),
            }

        return {
            "strategy": self.strategy,
            "unseen_signer_eval_available": self.unseen_signer_eval_available,
            "unseen_signer_note": (
                "Test split contains only signers unseen during training."
                if self.unseen_signer_eval_available
                else "Unavailable — only one signer present; results reflect session holdout only."
            ),
            "splits": {
                "train": _bucket_stats(self.train),
                "val": _bucket_stats(self.val),
                "test": _bucket_stats(self.test),
            },
            "disjoint_checks": verify_split_disjointness(self),
            "warnings": list(self.warnings),
        }


def verify_split_disjointness(split: SplitResult) -> dict[str, Any]:
    """Assert zero recording leakage and check signer separation."""
    train_recs = {r.recording_id for r in split.train}
    val_recs = {r.recording_id for r in split.val}
    test_recs = {r.recording_id for r in split.test}

    rec_overlap = sorted(
        (train_recs & val_recs) | (train_recs & test_recs) | (val_recs & test_recs)
    )

    train_signers = {r.signer_id for r in split.train}
    val_signers = {r.signer_id for r in split.val}
    test_signers = {r.signer_id for r in split.test}

    test_signer_overlap = sorted((train_signers & test_signers) | (val_signers & test_signers))
    val_signer_overlap = sorted(train_signers & val_signers)

    return {
        "zero_recording_leakage": len(rec_overlap) == 0,
        "overlapping_recordings": rec_overlap,
        "zero_test_signer_leakage": len(test_signer_overlap) == 0,
        "overlapping_test_signers": test_signer_overlap,
        "val_signers_disjoint_from_train": len(val_signer_overlap) == 0,
        "overlapping_val_signers": val_signer_overlap,
    }


def split_by_signer(
    records: list[RecordingMetadata],
    *,
    test_signer: str | None = None,
    val_signer: str | None = None,
) -> SplitResult:
    """Split recordings deterministically by signer/session while keeping recording_id groups intact."""
    if not records:
        return SplitResult(
            strategy="empty",
            unseen_signer_eval_available=False,
            train=[],
            val=[],
            test=[],
            warnings=["No recordings provided."],
        )

    warnings: list[str] = []

    # Group strictly by recording_id so all derivatives/windows travel together.
    by_recording: dict[str, list[RecordingMetadata]] = defaultdict(list)
    for rec in records:
        by_recording[rec.recording_id].append(rec)

    # Validate each recording_id belongs to a single signer & session.
    recording_signer: dict[str, str] = {}
    recording_session: dict[str, tuple[str, str]] = {}
    for rid, items in by_recording.items():
        signers = {r.signer_id for r in items}
        sessions = {(r.signer_id, r.session_id) for r in items}
        if len(signers) > 1:
            raise ValueError(f"recording_id '{rid}' spans multiple signers: {sorted(signers)}")
        if len(sessions) > 1:
            raise ValueError(f"recording_id '{rid}' spans multiple sessions: {sorted(sessions)}")
        recording_signer[rid] = next(iter(signers))
        recording_session[rid] = next(iter(sessions))

    signers_sorted = sorted(set(recording_signer.values()))
    train: list[RecordingMetadata] = []
    val: list[RecordingMetadata] = []
    test: list[RecordingMetadata] = []

    def _add_rids(rids: list[str], dest: list[RecordingMetadata]) -> None:
        for rid in sorted(rids):
            dest.extend(by_recording[rid])

    if len(signers_sorted) >= 3:
        # Fully disjoint train / val / test signers.
        chosen_test = test_signer if test_signer in signers_sorted else signers_sorted[-1]
        remaining = [s for s in signers_sorted if s != chosen_test]
        chosen_val = val_signer if val_signer in remaining else remaining[-1]
        train_signers = set(s for s in remaining if s != chosen_val)

        for rid, s in recording_signer.items():
            if s == chosen_test:
                test.extend(by_recording[rid])
            elif s == chosen_val:
                val.extend(by_recording[rid])
            elif s in train_signers:
                train.extend(by_recording[rid])

        strategy = "signer_disjoint_3way"
        unseen_ok = True

    elif len(signers_sorted) == 2:
        # Reserve 1 signer exclusively for final test; split training signer's sessions into train/val.
        chosen_test = test_signer if test_signer in signers_sorted else signers_sorted[-1]
        train_signer = next(s for s in signers_sorted if s != chosen_test)

        train_signer_rids = sorted(rid for rid, s in recording_signer.items() if s == train_signer)
        test_rids = sorted(rid for rid, s in recording_signer.items() if s == chosen_test)
        _add_rids(test_rids, test)

        sessions = sorted({recording_session[rid][1] for rid in train_signer_rids})
        if len(sessions) >= 2:
            val_sess = sessions[-1]
            for rid in train_signer_rids:
                if recording_session[rid][1] == val_sess:
                    val.extend(by_recording[rid])
                else:
                    train.extend(by_recording[rid])
            warnings.append(
                f"2 signers available: test signer '{chosen_test}' is unseen; "
                f"validation uses session '{val_sess}' of training signer '{train_signer}'."
            )
        else:
            # Only 1 session for training signer -> deterministic recording holdout (keep groups intact).
            if len(train_signer_rids) >= 2:
                cut = max(1, int(len(train_signer_rids) * 0.8))
                _add_rids(train_signer_rids[:cut], train)
                _add_rids(train_signer_rids[cut:], val)
            else:
                _add_rids(train_signer_rids, train)
            warnings.append(
                f"Training signer '{train_signer}' has only 1 session; validation split falls back "
                "to recording-level holdout within that signer."
            )

        strategy = "signer_holdout_2way_session_val"
        unseen_ok = True

    else:
        # 1 signer -> session holdout ONLY, unseen-signer evaluation unavailable!
        only_signer = signers_sorted[0]
        all_rids = sorted(by_recording.keys())
        sessions = sorted({recording_session[rid][1] for rid in all_rids})

        if len(sessions) >= 3:
            test_sess = sessions[-1]
            val_sess = sessions[-2]
            for rid in all_rids:
                sess = recording_session[rid][1]
                if sess == test_sess:
                    test.extend(by_recording[rid])
                elif sess == val_sess:
                    val.extend(by_recording[rid])
                else:
                    train.extend(by_recording[rid])
        elif len(sessions) == 2:
            test_sess = sessions[-1]
            for rid in all_rids:
                if recording_session[rid][1] == test_sess:
                    test.extend(by_recording[rid])
                else:
                    train.extend(by_recording[rid])
            # Preserve the later session for final testing. Reserve recording
            # groups from the earlier session for class-stratified validation.
            grouped = defaultdict(list)
            for rec in train:
                grouped[rec.label].append(rec.recording_id)
            rng = random.Random(42)
            validation_ids = set()
            for label in sorted(grouped):
                ids = sorted(set(grouped[label]))
                rng.shuffle(ids)
                if len(ids) >= 2:
                    validation_ids.update(ids[:max(1, round(len(ids) * 0.2))])
            val = [r for r in train if r.recording_id in validation_ids]
            train = [r for r in train if r.recording_id not in validation_ids]
            warnings.append(
                f"Single signer '{only_signer}' with 2 sessions: test uses session '{test_sess}'; "
                "validation holds out recording groups within the earlier session."
            )
        else:
            # Single session -> deterministic recording holdout only.
            n = len(all_rids)
            if n >= 3:
                t_cut = max(1, int(n * 0.6))
                v_cut = max(t_cut + 1, int(n * 0.8))
                _add_rids(all_rids[:t_cut], train)
                _add_rids(all_rids[t_cut:v_cut], val)
                _add_rids(all_rids[v_cut:], test)
            elif n == 2:
                _add_rids([all_rids[0]], train)
                _add_rids([all_rids[1]], test)
            else:
                _add_rids(all_rids, train)
            warnings.append(
                f"Single signer '{only_signer}' with 1 session: recording-level holdout only."
            )

        warnings.append(
            "Unseen-signer performance is UNAVAILABLE with only one signer. "
            "Do not report this split as unseen-signer generalization."
        )
        strategy = "session_holdout_1signer"
        unseen_ok = False

    # Warn about class coverage mismatches across splits.
    train_classes = {r.label for r in train}
    val_classes = {r.label for r in val}
    test_classes = {r.label for r in test}
    if val and not test_classes.issubset(train_classes):
        warnings.append(f"Test split has classes absent from train: {sorted(test_classes - train_classes)}")
    if val and not val_classes.issubset(train_classes):
        warnings.append(f"Val split has classes absent from train: {sorted(val_classes - train_classes)}")

    result = SplitResult(
        strategy=strategy,
        unseen_signer_eval_available=unseen_ok,
        train=sorted(train, key=lambda r: r.clip_id),
        val=sorted(val, key=lambda r: r.clip_id),
        test=sorted(test, key=lambda r: r.clip_id),
        warnings=warnings,
    )

    checks = verify_split_disjointness(result)
    if not checks["zero_recording_leakage"]:
        raise RuntimeError(f"Recording leakage detected: {checks['overlapping_recordings']}")
    if unseen_ok and not checks["zero_test_signer_leakage"]:
        raise RuntimeError(f"Test signer leakage detected: {checks['overlapping_test_signers']}")
    return result
