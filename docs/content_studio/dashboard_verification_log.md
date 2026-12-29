# Content Studio dashboard smoke test — 29 Dec 2026

**Result:** PASS for stock-voice English TTS, audio upload, English-to-Hindi/Odia dubbing job completion and WAV export. Full onboarding video, subtitle alignment, semantic/audio quality, fluent review and sharing remain pending. This is a standalone dashboard artifact, not a code-backed integration.

## Live run

- Signed-in Content Studio dashboard: https://indus.sarvam.ai/creator-studio/dubbing
- Free plan; dashboard initially displayed 1,097 credits and 30 minutes free dubbed output. Upload form stated free dub includes a “Dubbed by Sarvam” watermark. No upgrade or payment was made.
- Synthetic excerpt (122 characters): `Welcome to SignSetu, a college help desk. This is a mock demonstration. Staff can type a reply: Submit Form 2 at Room 204.`
- TTS settings: English, Aarti stock voice, Bulbul v4 Flash, standard (UI: 24 kHz), 1×, medium pitch. Player reached 0:09/0:09 and WAV download succeeded; actual file is mono 48 kHz, 9.408 seconds.
- Dubbing accepted that local WAV (UI limit audio or video up to 2 GB/1 hour); source English, one speaker, Hindi and Odia targets, Use Sarvam voices (Shubh), Sarvam Auto translation, Urban colloquial. No voice cloning. Translation guidelines: `Use short and clear language appropriate for a college help desk. Keep SignSetu as the product name. Preserve the mock demonstration disclaimer. Preserve Form 2 and Room 204 exactly in meaning and numbers. Do not add policy or claims.`
- Dashboard created **Signsetu Smoke En**, two separate entries. Both progressed from In Progress to Completed. Hindi status history showed video processing, transcription, translation and audio generation completed. Both WAV downloads succeeded. MP4 download was disabled for audio input. No caption export or share link verified. No Share action taken.

## Local evidence (ignored media, do not force add)

| Local filename (relative to this directory) | Duration | Channels / sample rate | Bytes | SHA-256 |
|---|---:|---|---:|---|
| `signsetu_smoke_en.wav` | 9.408 s | 1 / 48000 Hz | 903212 | `21845ea85dca92ef614f3743c093c1c5fdb583ed8a978579c3d965cdf3b73b40` |
| `signsetu_smoke_hi.wav` | 9.408 s | 2 / 44100 Hz | 2489460 | `7522073eec7031be736086282dbdd3b4addb7062769c04ff3694eb7f99ec631a` |
| `signsetu_smoke_od.wav` | 9.408 s | 2 / 44100 Hz | 2489460 | `f790b420f5219b99decc9c74379e8a642f3e2bc84d40df2b48ff11289861e71d` |

Python WAV header parsing verified all three files. This does not verify intelligibility, translation accuracy, product pronunciation, Form 2/Room 204 preservation, or silence/watermark content. A fluent reviewer must listen to and compare each dub with the source. Actual screen footage is still needed before final tutorial production. No real student data used. No public sharing, deployment, source code changes, staging, commits or pushes.
