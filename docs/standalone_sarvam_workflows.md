# Standalone Sarvam Workflows (Phases 5–7)

These three workflows are **separate, dashboard-configured companion artifacts** linked to SignSetu. Per the local `sarvam_products_expansion_plan.md` plan, they are **not** embedded as in-app widgets, APIs, or connectors, and **must not be counted as code-backed product integrations** without explicit organizer confirmation.

> **Status notice (29 Dec 2026):** Cowork underwent authorized Playground smoke tests on 29 Dec 2026 but is NOT ACCEPTED owing to persistent critical negation failure; see its verification log. Content Studio passed an audio smoke test; full tutorial and Voice Agents acceptance remain pending. No public share links are claimed.

---

## Phase 5 — Voice Agents (Staff / Hearing-Visitor FAQ Assistant)

- **Status:** `PENDING AUTHORIZED DASHBOARD ACCESS`
- **Prepared configuration and test matrix:** [voice_agent_setup.md](voice_agent_setup.md). Dashboard access from the managed browser returned HTTP 403 on 29 Dec 2026; creation and verification remain pending.
- **Source corpus:** [campus_faq.json](../data/metadata/campus_faq.json) (synthetic sample data — replace with institution-approved policies before any real deployment).
- **Primary accessibility rule:** Text and signing remain primary inside SignSetu. This voice agent is strictly optional for hearing visitors or staff; zero telephony rental, outbound calling, or real student PII.
- **Dashboard setup steps:**
  1. Create a test agent in the Sarvam Voice Agents dashboard (browser test mode only).
  2. Paste the approved entries from `campus_faq.json` as its knowledge source.
  3. System instructions: answer strictly from the FAQ, cite the entry ID (`FAQ-01`–`FAQ-08`), refuse to invent opening hours/rules, and hand off politely to Counter 2 when unknown.
  4. Enable opt-in start/stop only; keep text fallback visible.
- **Verification checklist (to record after live test):**
  - [ ] Known query: *"When is the student help desk open?"* → cites `FAQ-01` (Mon–Fri, 9:30 AM–5:00 PM).
  - [ ] Out-of-scope query: *"What is my exam grade?"* → abstains, hands off to human staff.
  - [ ] Language check: English + Hindi/Odia test if enabled.
  - [ ] Cost/credit usage and permitted share link recorded (sanitized, no PII).

---

## Phase 6 — Content Studio (Accessible Multilingual Onboarding Walkthrough)

- **Status:** PASS — LIVE AUDIO SMOKE; FULL VIDEO / CAPTION ACCEPTANCE PENDING. See [dashboard verification log](content_studio/dashboard_verification_log.md).
- **Purpose:** Produce short team-created tutorial videos showing SignSetu's draft → meaning review → explicit confirm-and-speak workflow, with dubbed/captioned Hindi and Odia variants.
- **Privacy & rights rule:** Use consented narration or documented synthetic voices only. Do **not** clone voices without authorization, and do **not** generate synthetic sign-language clips.
- **English recording draft:** See [Content Studio tutorial package](content_studio/README.md). Use a clearly labeled mock run, manual chips instead of camera recognition, text review and explicit **Confirm & Speak**, then a typed staff reply and visible caption. Do not imply optional features or privacy guarantees were verified. Revise captions against real footage. Hindi/Odia versions are superseded drafts pending fresh translation and fluent review.
- **Verification checklist (to record after Studio run):**
  - [ ] Captions match English source wording and preserve `Form 2` / `Room 204`.
  - [ ] Fluent human reviewer checks Hindi and Odia dub/caption translations.
  - [ ] Playback, caption toggle, and share link verified signed-out.
  - [ ] Clearly labeled as a **Studio-produced tutorial artifact**, not a code-backed API integration.

---

## Phase 7 — Cowork (Staff Draft-Only Escalation Workflow)

- **Status:** `PENDING AUTHORIZED DASHBOARD ACCESS`
- **Source corpus:** [campus_faq.json](../data/metadata/campus_faq.json) + synthetic sample notices.
- **Safety rule:** Draft-only output reviewed by human staff. Do **not** connect private college email, calendars, Slack, or real student records without written authorization. Never send student messages automatically.
- **Detailed draft-only prompt and dashboard plan:** [Cowork specification](cowork/cowork_agent_spec.md). Use only `0.2.0-synthetic` FAQ, verify connectors are off, and require human review for every output. Record all 8 actual dashboard cases in [verification log](cowork/dashboard_verification_log.md).
- **Workflow prompt / setup:**
  1. Ground the Cowork agent on the approved public/synthetic FAQ entries.
  2. Configure output template: `Summary`, `Matched FAQ ID(s)`, `Missing Information`, `Draft Staff Reply (Review Required)`, `Escalation Destination`.
  3. Explicitly instruct the agent to flag conflicting policies and abstain on private student queries.
- **Synthetic test cases (to run in Cowork dashboard):**
  - [ ] **Known:** *"Student asks where to submit Form 2."* → references `FAQ-02` (Room 204, 10 AM–4 PM).
  - [ ] **Unanswerable:** *"Will the semester fee waiver apply to me?"* → abstains, generates draft escalation checklist.
  - [ ] **Conflicting policy:** Provide two notices with different dates → highlights conflict instead of picking one.
  - [ ] **PII guard:** Redact any sample name/ID before generating escalation notes.
- **Verification checklist:** Record permitted share link or reproducible dashboard screenshot + reviewed draft examples (sanitized). Label strictly as a **separate Cowork workflow**.
