# SignSetu | Test and submission checklist

Use with [guide.md](guide.md). Leave boxes open until evidence exists. Record dates in IST. Keep registration email, receipts and participant consent records private.

## 1. Event checks

Rules snapshot from the 25 December 2026 review. Recheck the [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq), [event page](https://www.sarvam.ai/year-end-hackathon) and [Discord](https://discord.com/invite/5rAsykttcs) for changes, particularly final form details, demo limits and third-party tool restrictions.

- [ ] Confirm every competitor registered on Luma. Solo or up to four people. Use the same team name throughout and complete the team form when released.
- [ ] Select **Open Initiative** as the single proposed track. Record the final roster, problem statement and project overview.
- [ ] Verify [Indus](https://indus.sarvam.ai/key-management) access and actual allocation. The FAQ mentions 1,000 event credits. Do not convert them to rupees by assumption.
- [ ] Make GitHub public and demonstrate at least one genuine Sarvam integration in code. Verify access in a signed-out browser.
- [ ] Send a [progress update](https://www.sarvam.ai/year-end-hackathon#update) with registered email, team name, public repo and products used. Repeat with working demo evidence. These updates earn leaderboard points only.
- [ ] Commit meaningful work each active day, 25–29 Dec. Submit updates early. Review typically takes about three hours with a midnight–08:00 IST pause.

### Optional points

Judges account for 90% and the leaderboard for 10%. The live FAQ reviewed on 25 Dec lists no overall point cap and breaks leaderboard ties by earliest first update or post. The supplied hackathon summary's fixed 100-point model conflicts with this. Avoid calculating a final score from raw points.

- [ ] Share genuine milestones such as the first Odia voice output, false activation fix, sign verification, full conversation or final demo. The reviewed FAQ allows up to five posts per day at four points each, resetting at midnight IST.
- [ ] Follow the current form instructions. The supplied reference requests `@SarvamAI`, `@SarvamForDevs` and `#SarvamYearEndHackathon`. Submit each URL separately and confirm attribution.
- [ ] Submit [one detailed product feedback report](https://tally.so/r/EqK2bo) with model, setup, minimal sanitized example, reproduction steps, expected behavior, observed behavior and suggested improvement. Use an actual observation.
- [ ] Verify approved points. Prioritize the working conversation over extra posts.

## 2. Acceptance tests

Run network-free tests first, then explicit live checks. Use synthetic inputs or consented samples. Capture the commit, model version, device and outcome for each failure.

| ID | Action | Expected behavior |
|---|---|---|
| T01 | Start with no API key in mock mode | UI and fixtures run without outbound requests. |
| T02 | Deny camera permission or remove model | Manual selection works and the reason is visible. |
| T03 | Hold one supported sign for three seconds | One token appears. Release, then repeat to obtain two. |
| T04 | Scratch face, wave unrelated objects, move between signs | Ambiguous motion can be rejected. Count false tokens. No automatic speech. |
| T05 | Hide one hand, lose shoulder tracking, mirror preview | Missing data remains finite and marked. Predictions stay stable or abstain. |
| T06 | Edit a token during a slow draft request | Late text cannot replace the new draft or authorize speech. |
| T07 | Compare affirmative and negative requests, names and room numbers | Preserve meaning. Flag contradictions, allow correction and require confirmation. |
| T08 | Switch Hindi, Odia and English, then try an unsupported voice | Only tested choices play. Text remains readable when speech is unavailable. |
| T09 | Say “Your appointment has been rescheduled to Thursday afternoon.” | Full caption is preserved. Missing concepts remain visible. No invented signs. |
| T10 | Use silence, deny mic permission or upload malformed audio | A clear recovery action appears. No invented caption. |
| T11 | Simulate authentication failure, rate limit, malformed JSON, timeout and TTS failure | No retry loop, no lost draft, no stale audio. |
| T12 | Open two sessions, change voice and edit text | No cross-session playback or reused audio for changed text. |
| T13 | Disconnect network, then select a curated example | Explicit offline label. No claims of live recognition or synthesis for recorded stages. |
| T14 | Navigate by keyboard with audio muted | Visible focus, captions, recording status, errors and correction controls remain usable. |
| T15 | Close session and inspect local files and requests | Devices released, temporary files cleared and no camera frames sent off device. |
| T16 | Install from README in a clean directory | Model loads with the correct label order, example works and all links open. |

### Measurements to enter in the build log

Record actual sample counts. Use “unmeasured” for missing results. Keep validation and final test results separate.

| Measurement | How to report | Result |
|---|---|---|
| Coverage | Trained / live-tested / manual-only / verified clip counts | Unmeasured |
| Data | Clips by class, signers by split and unseen-signer status | Unmeasured |
| Classification | Macro-F1, per-class precision and recall, top-1 and top-3, confusion matrix | Unmeasured |
| Unknown rejection | Rejected unrelated trials / total unrelated trials | Unmeasured |
| False activations | Unintended accepted tokens / observed idle and transition minutes | Unmeasured |
| Phrase accuracy | Exact intended sequences before correction / attempted sequences | Unmeasured |
| Correction rate | Turns needing edits / attempted turns | Unmeasured |
| Meaning | Human review of 20 golden cases, including negation, numbers, ambiguity and unknowns | Unmeasured |
| Speed | FPS and median / p95 stage and end-to-end latency, sample size, hardware and cache state | Unmeasured |
| Credits | Live calls, measured balance change and cache hits by operation | Unmeasured |

Review each golden case for preserved intent, missing information and invented details. Use a fluent reviewer for each language where possible. Document unreviewed outputs. Word overlap alone cannot establish accuracy. A single successful rehearsal does not establish generalization.

## 3. Demo run sheet

1. **Introduce the setting.** A Deaf student needs help at a college office. Show the supported vocabulary and selected output language.
2. **Demonstrate the camera.** Perform a verified short request. Show detected chips and replace a deliberately incorrect selection. Keep the source of each input clear.
3. **Give control to the student.** Review the proposed sentence and Odia translation, then press Speak. Show one real uncached call with no credentials visible.
4. **Show the reply.** Record a consented Odia response. Display the complete caption immediately after transcription. Play a verified clip individually. Show what happens for an unsupported concept.
5. **Change languages.** Repeat a short turn in Hindi. Label cached examples and manual input. Include subtitles in the recording.
6. **Close with evidence.** Give tested vocabulary size, signer count, typical latency and one honest limitation. Mention the next improvement.

If a live service fails, keep the draft and show an explicitly labeled previous recording. Keep a local copy of the demo. Check any organizer duration or format restrictions before export.

## 4. Final handoff

- [ ] README includes problem, track, team, four product roles actually implemented, architecture, dependencies, install commands, key setup, model download, run commands, test example, expected outcome, privacy, licenses, limitations and links.
- [ ] Review Git history for secrets and private media. Verify redistribution rights for clips and weights. Check the released model on a clean checkout.
- [ ] Open the public repo and demo link signed out. Verify captions, playback and any optional hosted link. Clearly describe whether the hosted version has camera support.
- [ ] Check Discord for the **separate final submission**. Send the correct entry and verify receipt. Target **29 Dec at 18:00 IST**. Official deadline **30 Dec 2026 at 00:00 IST**.
- [ ] Keep the submitted commit, timestamp and receipt privately. If confirmation is missing, contact the organizers before the deadline.
