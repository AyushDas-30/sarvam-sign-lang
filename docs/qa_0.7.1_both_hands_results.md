# QA Handoff — `0.7.1-both-hands` (`YES` and `NO` Fixed, Both Hands)

Sanitized aggregate results for SignSetu bundle `0.7.1-both-hands`, trained on commit `6f79d43db64c49acbbdd685f0044fc93fe9faf0` (`mirrored_raw_v1`, updated `augment_training_window` chain-rule velocity and valid-only interpolation). Earlier bundles (`0.4.0-s01`, `0.5.0-candidate`, `0.6.0-candidate`, `0.7.0-clean-yn`, `0.7.0-all`) remain intact locally.

No raw videos, landmark arrays, clip IDs, consent records, API keys, or model weights are committed (`weight_redistribution_cleared: 0/244` on the original archive; new `2026-12-29` clips are also private).

## Summary of Fix

Earlier `YES`/`NO` confusion (`0.4.0-s01`–`0.6.0-candidate`) came from inconsistent hand usage across `Dec 26–28` recordings (`YES` and `NO` mixed left, right, and both hands across `sess01` and `sess02`).

1. **Round 1 (`0.7.0-clean-yn`, left hand):** Replacing mixed `YES`/`NO` with `50` clean left-hand `YES`/`NO` clips (`49` accepted) jumped held-out `NO` recall to `100.0%` and `YES` recall to `80.0%`, but only covered the left-hand slot.
2. **Round 2 (`0.7.1-both-hands`, left + right hands):** Added `71` clean right-hand `YES`/`NO` clips (`66` accepted) alongside Round 1 (`121` total clean `YES`/`NO` clips, `115` accepted) while keeping the `mirrored_raw_v1` `I`, `NEED`, `HELP`, and `BACKGROUND` clips (`278` total indexed, `229` usable, `49` `rejected_low_evidence`, `0` unaligned clips).
3. **Result:** On held-out `S01/sess02` (`n=77`), **`NO` hit `19/20 (95.0%)` raw recall (`F1=0.927`)** and **`YES` hit `18/20 (90.0%)` raw recall (`100.0%` precision, `F1=0.947`)**, with **`0` wrong rejection-gated predictions across all `40` `YES`/`NO` clips** (both left and right hands) and **`0` `YES`/`NO` false accepts on `BACKGROUND`**.

## Model Progression (`S01/sess02` Held-Out)

Source reports: [phase4_baseline_report.json](../models/reports/phase4_baseline_report.json), [phase4_0.5.0_candidate_report.json](../models/reports/phase4_0.5.0_candidate_report.json), [phase4_0.6.0_candidate_report.json](../models/reports/phase4_0.6.0_candidate_report.json), [phase4_0.7.0_clean_yn_report.json](../models/reports/phase4_0.7.0_clean_yn_report.json), and [phase4_0.7.1_both_hands_report.json](../models/reports/phase4_0.7.1_both_hands_report.json).

> Note: Held-out `YES`/`NO` support grew from `10/7` (`0.4.0`–`0.6.0`) to `10/10` (`0.7.0-clean-yn`) and `20/20` (`0.7.1-both-hands`), so compare per-class metrics alongside overall accuracy.

| Metric | `0.4.0-s01` | `0.5.0-candidate` | `0.6.0-candidate` | `0.7.0-clean-yn` (L only) | `0.7.1-both-hands` (L + R) |
|---|---:|---:|---:|---:|---:|
| Usable / indexed clips | `180 / 244` | `181 / 244` | `181 / 244` | `163 / 207` | `229 / 278` |
| Train / val / test | `100 / 26 / 54` | `102 / 25 / 54` | `102 / 25 / 54` | `85 / 21 / 57` | `122 / 30 / 77` |
| Val raw top-1 / Macro-F1 | `69.2% / 0.711` | `80.0% / 0.804` | `80.0% / 0.804` | `81.0% / 0.809` | `70.0% / 0.670` |
| Test raw top-1 | `64.8%` | `64.8%` | `66.7%` | `80.7%` | **`83.1%`** |
| Test raw top-3 | `98.2%` | `98.2%` | `98.2%` | `98.2%` | **`98.7%`** |
| Test raw Macro-F1 | `0.641` | `0.636` | `0.658` | `0.803` | **`0.787`** |
| Usable positive gated correct | `26/42 (61.9%)` | `29/42 (69.0%)` | `30/42 (71.4%)` | `37/45 (82.2%)` | **`51/65 (78.5%)`** |
| Holdout quality-gate positive correct | `26/50 (52.0%)` | `29/50 (58.0%)` | `30/50 (60.0%)` | `37/50 (74.0%)` | **`51/70 (72.9%)`** |
| `BACKGROUND` rejected (`n=12`) | `11/12 (91.7%)` | `9/12 (75.0%)` | `8/12 (66.7%)` | `10/12 (83.3%)` | `9/12 (75.0%)` |
| Positive false rejections | `13` | `9` | `8` | `6` | `12` |
| `NO` raw recall (F1) | `42.9% (0.400)` | `42.9% (0.400)` | `57.1% (0.500)` | `100.0% (0.909)` | **`95.0% (0.927)`** |
| `YES` raw recall (F1) | `60.0% (0.632)` | `50.0% (0.556)` | `50.0% (0.588)` | `80.0% (0.889)` | **`90.0% (0.947)`** |
| `I` / `NEED` / `HELP` raw recall | `88.9 / 100 / 87.5%` | `100 / 100 / 75.0%` | `100 / 100 / 75.0%` | `100 / 100 / 75.0%` | `100 / 100 / 75.0%` |
| Thresholds (val-only) | `0.45 / 0.05` | `0.45 / 0.05` | `0.45 / 0.05` | `0.45 / 0.25` | `0.45 / 0.25` |
| Unseen signer evaluated | No | No | No | No | No (`S01` only) |

*(For reference, mixing old and Round-1 `YES`/`NO` together in local experiment `0.7.0-all` dropped test Macro-F1 to `0.684` and positive gated accuracy to `37/62 (59.7%)`, confirming that replacing the inconsistent `YES`/`NO` clips was essential.)*

## Per-Hand Held-Out Breakdown (`0.7.1-both-hands`, `S01/sess02`)

Mean hand-presence validity ratios confirm clean left vs right separation (`bundle` thresholds: `min_confidence=0.45`, `min_margin=0.25`, `background_label="BACKGROUND"`):

| Slice | Accepted / Indexed | Mean L / R Presence | Raw Correct | Gated Correct | Gated Rejected | Wrong Gated |
|---|---:|---:|---:|---:|---:|---|
| `NO` (left, Round 1) | `10 / 10` | `0.92 / 0.01` | `10/10 (100.0%)` | `9/10 (90.0%)` | `1` (`ambiguous_margin`) | none |
| `NO` (right, Round 2) | `10 / 10` | `0.03 / 0.75` | `9/10 (90.0%)` | `7/10 (70.0%)` | `3` (`2` low_conf, `1` margin) | none |
| `YES` (left, Round 1) | `10 / 10` | `0.69 / 0.04` | `9/10 (90.0%)` | `7/10 (70.0%)` | `3` (`2` low_conf, `1` margin) | none |
| `YES` (right, Round 2) | `10 / 10` | `0.04 / 0.79` | `9/10 (90.0%)` | `7/10 (70.0%)` | `3` (`3` margin) | none |
| `I` | `8 / 10` | `0.77 / 0.25` | `8/8 (100.0%)` | `7/8 (87.5%)` | `1` (`margin`) | none |
| `NEED` | `9 / 10` | `0.42 / 0.35` | `9/9 (100.0%)` | `9/9 (100.0%)` | `0` | none |
| `HELP` | `8 / 10` | `0.75 / 0.36` | `6/8 (75.0%)` | `5/8 (62.5%)` | `1` (`low_conf`) | `2` (`NEED`) |
| `BACKGROUND` | `12 / 16` | `0.85 / 0.62` | `4/12 (33.3%)` | `9/12 (75.0%)` rej | — | `3` (`1` NEED, `1` HELP, `1` I; **`0` YES/NO**) |

Dataset split counts (`278` total, `zero_recording_leakage: true`, all `278` extracted with `detector_input=mirrored_raw_v1`):

- `S01/sess01` (`192` indexed → `122` train + `30` val): `BACKGROUND=36`, `HELP=27`, `I=27`, `NEED=21`, `NO=36`, `YES=45`
- `S01/sess02` (`86` indexed → `77` test): `BACKGROUND=16`, `HELP=10`, `I=10`, `NEED=10`, `NO=20`, `YES=20`
- Per-label accepted / rejected: `I` 29/8, `NEED` 26/5, `HELP` 31/6, `YES` 63/2, `NO` 52/4, `BACKGROUND` 28/24

## Honest Caveats & Open Items

- **Single signer only (`unseen_signer_eval_available: false`):** All clips are from `S01`.
- **Same-day back-to-back `YES`/`NO` sessions:** The `2026-12-29` `sess01` and `sess02` `YES`/`NO` clips were recorded minutes apart in the same lighting/framing, so accuracy on new lighting, backgrounds, or unseen signers may be lower.
- **`BACKGROUND` rejection (`9/12`, `75.0%`) & val threshold warning:** Matches `0.5.0-candidate` (`75.0%`), below `0.7.0-clean-yn` (`83.3%`) and `0.4.0-s01` (`91.7%`). Validation had only `3` `BACKGROUND` samples and selected the grid-floor confidence `0.45` (`min_margin=0.25`); verify false activations on live webcam.
- **T07 human review:** Remains `0/20 PENDING` (see [qa_0.5.0_candidate_results.md](qa_0.5.0_candidate_results.md)).
- **Private bundle sharing:** `models/current/0.7.1-both-hands/{metadata.json,model.joblib}` (`1,145 B` / `2,732,297 B`, `bundle_reload_verified: true`) is gitignored and must be shared privately with Raymous, never committed.

## Verification (`MODEL_DIR=models/current/0.7.1-both-hands`)

- `pytest -q`: `117 passed in 19.58s` (`0` warnings)
- `frontend` `typecheck` (`tsc --noEmit`): passed
- `frontend` `build` (`tsc -b && vite build`): passed in `958ms` (`dist/assets/index-DyA79QWP.js` `294.72 kB`)
- `GET /capabilities` probe: HTTP `200`, `active_mode: "live"`, `camera_recognition_available: true`, `bundle_version: "0.7.1-both-hands"`, `thresholds: {min_confidence: 0.45, min_margin: 0.25}`, `recognizable_labels: ["HELP","I","NEED","NO","YES"]`, `hi-IN` & `od-IN` `tested_live: true`, `persist_audio: false`
