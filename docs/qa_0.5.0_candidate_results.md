# QA Handoff — `0.5.0-candidate` (`mirrored_raw_v1`)

Sanitized results from running Misbah's model rebuild and QA checklist against commit `a22612b857fca1a182afc433ffcbb2a8b06fc6cd` (28 Dec 2026 IST). No raw videos, landmark arrays, consent records, API keys, or model weights are included (`public_clip_rights_cleared: 0/244`, `weight_redistribution_cleared: 0/244`).

## Return to Ayush

- **Tested commit:** `a22612b857fca1a182afc433ffcbb2a8b06fc6cd`
- **Model / version:** `0.5.0-candidate` (kept separate from `0.4.0-s01`; private local bundle only — `metadata.json` 1,144 B + `model.joblib` 2,854,217 B, `bundle_reload_verified: true`)
- **Comparison:** `+7.1 pp` usable positives (`29/42` vs `26/42`), `I=8/8` (`100%`), `NEED=9/9` (`100%`), val Macro-F1 `0.804` vs `0.711`, **`BACKGROUND` rejection regressed `11/12 (91.7%) → 9/12 (75.0%)`**, `unseen_signer=false`
- **T07 reviewed:** `0/20` human-reviewed (`20/20` live responses received privately, `0` API errors; flagged `G07`, `G08`, `G10`, `G15`, `G20` for fluent review)
- **T16 checks:** `103/103` pytest (`0` warnings), `18/18` Vitest, `tsc --noEmit`, `vite build` (`1.56s`), `audit_repo.py`, `git diff --check`, and `GET /capabilities` probe passed (manual browser `I NEED HELP` click-through & Raymous live webcam test pending)
- **Hardware results received:** Pending Raymous
- **Blockers & fallback:** No unseen signer (`S01` only), `0` rights-cleared sign clips, public weight redistribution uncleared. Fallback: manual chip selection + full captions + keep `0.4.0-s01` intact until Raymous tests `0.5.0-candidate` live.

## Data & Re-extraction (`mirrored_raw_v1`)

- Archive verified: `244` MP4s, `244` unique index records, `0` missing, `0` bad consent (`training_consent_recorded: 244/244`; `S01/sess01 = 178`, `S01/sess02 = 66`).
- Label counts: `I=37`, `NEED=31`, `HELP=37`, `YES=54`, `NO=33`, `BACKGROUND=52`.
- Extraction (`scripts/extract_video_landmarks.py`):
  - 6-clip smoke test: passed (`0` failures; `2` accepted, `4` `rejected_low_evidence`).
  - Full 244-clip run: `attempted=244`, `0` failures, `181` accepted, `63` `rejected_low_evidence`, all `244/244` marked `detector_input=mirrored_raw_v1`.
  - Per-label accepted / rejected: `I` 29/8, `NEED` 26/5, `HELP` 31/6, `YES` 38/16, `NO` 29/4, `BACKGROUND` 28/24.
- Split ([dataset report](../models/reports/phase3_0.5.0_candidate_dataset_report.json)): `train=102`, `val=25`, `test=54` (`zero_recording_leakage: true`, only exclusion reason: `rejected_low_evidence`).

## Model Comparison: `0.4.0-s01` vs `0.5.0-candidate`

Source reports: [phase4_baseline_report.json](../models/reports/phase4_baseline_report.json) and [phase4_0.5.0_candidate_report.json](../models/reports/phase4_0.5.0_candidate_report.json).

| Check | `0.4.0-s01` | `0.5.0-candidate` | Delta |
|---|---:|---:|---:|
| Usable / indexed | `180 / 244` | `181 / 244` | +1 |
| Train / val / test | `100 / 26 / 54` | `102 / 25 / 54` | — |
| Validation raw top-1 / Macro-F1 | `69.2% / 0.711` | `80.0% / 0.804` | `+10.8 pp / +0.093` |
| Positive trials correct after both gates (`n=50`) | `26 / 50 (52.0%)` | `29 / 50 (58.0%)` | `+6.0 pp` |
| Correct among usable positive trials (`n=42`) | `26 / 42 (61.9%)` | `29 / 42 (69.0%)` | `+7.1 pp` |
| Positive false rejections (`n=42`) | `13` | `9` | `−4` |
| `BACKGROUND` rejected (usable `n=12`) | `11 / 12 (91.7%)` | `9 / 12 (75.0%)` | `−16.7 pp` |
| Raw top-1 / top-3 (`n=54`) | `64.8% / 98.1%` | `64.8% / 98.1%` | `0` |
| Raw Macro-F1 (`n=54`) | `0.6414` | `0.6355` | `−0.006` |
| `I` / `NEED` / `HELP` recall | `8/9` · `8/8` · `7/8` | `8/8` · `9/9` · `6/8` | `I` & `NEED` `100%` |
| `YES` / `NO` recall (`YES->NO` / `NO->YES`) | `6/10` · `3/7` (`2` / `2`) | `5/10` · `3/7` (`3` / `2`) | slight trade-off |
| Thresholds (val-only) | `0.45 / 0.05` | `0.45 / 0.05` | same |
| Unseen signer evaluated | No | No | `S01` only |

## Live `T07` Golden-Case Findings (Human Review Pending `0/20`)

A fresh private worksheet (`data/private/0.5.0-candidate/golden-review.md`, gitignored) collected `20/20` live synthetic-fixture responses (`0` API errors). All cases remain **`PENDING`** until fluent human reviewers sign off:

- **`G20` (`od-IN`) — invented age:** `mayura:v1` translated `PRIYA 12` as implying age 12 ("12 years old"); flagged by `meaning.py`.
- **`G10` (`od-IN`) — hallucinated word:** `mayura:v1` translated `"No."` as `"No number"` (`ନମ୍ବର ନାହିଁ।`).
- **`G08` (`hi-IN`) — negation scope error:** rendered `NO FOOD WATER PLEASE` as negating both food and water (`कृपया भोजन, पानी नहीं।`).
- **`G07` (`en-IN`) — role inversion:** drafted `"Aarav, I need form."` instead of `"My name is Aarav..."`; flagged by `meaning.py`.
- **`G15` (`hi-IN`) — gender assumption:** feminine first-person Hindi (`करती हूँ`); flagged by `meaning.py`.
- **`G04`, `G13`, `G19` (`en-IN`) — raw/partial drafts** (`G19` marked `WATER`, `NO`, `PLEASE` unsupported).
- **`G12` (`od-IN`) — inferred verb:** `"I am in room 105."`

**Bulbul note:** `bulbul:v4-flash` rejects bare speaker names (`"shubh"`) with HTTP `400`; full `<name>_<lang>_<style>` IDs (`subhashree_or_customer`, `shubh_hi_customer`, `shubh_en_narration`, etc.) were already fixed and live-verified in commit `ce53899`.

## `T16` Release Verification (`MODEL_DIR=models/current/0.5.0-candidate`)

- `pytest -q`: `103 passed in 18.64s` (`0` warnings)
- `frontend` `typecheck`: passed
- `frontend` `vitest run`: `4` files, `18/18` passed *(note: sandbox emitted a non-fatal `EPERM` package-scope lookup notice for `jsdom`)*
- `frontend` `build`: passed in `1.56s` (`dist/assets/index-Cb3dq3o9.js` `292.97 kB`)
- `scripts/audit_repo.py` ([audit report](../models/reports/phase6_0.5.0_candidate_audit.json)): `security_checks_passed: true`, `all_links_resolved: true` (`0` secrets, `0` forbidden files, `0` emails, `0` broken links)
- `GET /capabilities` loopback probe: `camera_recognition_available: true`, `bundle_version: "0.5.0-candidate"`, `feature_version: "1.0.0"`, `recognizable_labels: ["HELP","I","NEED","NO","YES"]`, `thresholds: {min_confidence: 0.45, min_margin: 0.05}`, `hi-IN` & `od-IN` `tested_live: true`, `en-IN` `tested_live: false`, `persist_audio: false`.
