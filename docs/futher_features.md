# Further Features | SignSetu Backlog

Changes beyond Phase 0–1 scope. Preserved spelling `futher_features.md` per `guide.md` §7.

## P0 (Upcoming Phases)
- Phase 2: React + TypeScript conversation UI with manual chips, Undo/Replace/Clear, keyboard navigation, push-to-talk audio recorder, full caption view, and clip lookup.
- Phase 3: Verified 5-sign pilot (`I`, `NEED`, `HELP`, `YES`, `NO`) + background recordings, MediaPipe feature extraction `(30, 142)`, signer-disjoint splits, rights-cleared clips in `assets/sign_cards/`.
- Phase 4: Random Forest baseline (`710` features), validation-tuned rejection threshold, confusion matrix & reports in `models/reports/`.
- Phase 5: OpenCV local camera ownership in `src/vision/`, `WS /vision` live candidate/accepted/unknown state machine, release detection & latency profiling.
- Phase 6–7: Failure drills, accessibility audit, fresh README install test, demo recording, final submission.

## P1 / Later
- Expand vocabulary from 5 → 10–15 → 15–20 reliable signs if pilot metrics justify it.
- Top-three sign alternatives in UI.
- Optional PyTorch GRU or 1D CNN temporal alternative if sequence/direction errors dominate baseline.
- `ffmpeg` integration or browser-side PCM/WAV encoding for seamless non-WAV microphone uploads.
- Extra Indian languages beyond `en-IN`, `hi-IN`, `od-IN` once verified against Bulbul/Mayura/Saaras.
- Hosted manual-only demo (without server-side OpenCV camera access).
