# Sarvam AI Year-End Hackathon 2026

> **Updated 25 December 2026 (IST).** This participant reference supersedes the earlier 24 December PDF where the rules have changed. Consult the [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq) and [Discord](https://discord.com/invite/5rAsykttcs) for any further updates.

## 1. Quick overview and rules

| Item | Details |
|---|---|
| Format | Fully online |
| Start | 25 December 2026, 12:00 AM IST |
| **Final deadline** | **30 December 2026, 12:00 AM IST** (midnight between 29 and 30 December) |
| Last full development day | 29 December |
| Participation | Solo or teams of up to 4 |
| Registration | **Closed**. Only previously registered Luma participants may compete. |
| Technology requirement | At least one Sarvam AI product genuinely integrated into the project |
| Repository | Public GitHub repository |
| Tracks and prizes | 9 tracks, one winner per track; a team can win one track |
| Cash prize, certificates, swag | Mystery rewards; the exact reward and other perks are not yet disclosed |
| API credits | 1,000 hackathon credits stated in the official FAQ |
| Judging | 90% judges' review; 10% leaderboard |
| Results | After 30 December, by Discord and email |

Use the official cutoff above rather than interpreting the event's Dec 25–30 date range as allowing all of Dec 30.

## 2. Registration and team rules

- Every team member must already have registered individually on Luma.
- Search the [leaderboard](https://www.sarvam.ai/year-end-hackathon#leaderboard) using the Luma registration email. Participants start at zero; a ranking appears after approved points are awarded.
- Use the same team name for all members' progress updates.
- The organizers expect to share a team registration form one or two days before the event ends.
- The final submission determines the teammates, project/problem statement and selected track that count for judging. Working on separate projects in the meantime does not mean multiple projects will count toward one final entry.
- Join the [official Discord](https://discord.com/invite/5rAsykttcs). Use #find-a-teammate if needed, #rules for event rules and #community-corner for help.
- Obtain an API key using [Indus](https://indus.sarvam.ai/key-management).

## 3. All nine tracks

| # | Official track | Focus | Example project (suggestion) |
|---:|---|---|---|
| 1 | Read More Books | Reading and retention | Multilingual reading coach with recall quizzes |
| 2 | Hit the Gym | Exercise and healthy habits | Voice workout log and practice feedback |
| 3 | Save More Money | Spending awareness and saving | Receipt extraction and personal spending summaries |
| 4 | Learn a New Skill | Learning and practice | Interactive spoken-language tutor |
| 5 | Stop Procrastinating | Everyday task automation | Agent that organizes notes into an actionable schedule |
| 6 | Call Family More | Connection with relatives and friends | Multilingual voice-message assistant |
| 7 | Post More Online | Creative sharing of the build journey | Engaging demonstration or development story |
| 8 | Open Initiative | An original idea outside the resolution themes | Any working app integrating Sarvam |
| 9 | Beta Testers | Experimentation with unreleased Sarvam models | Creative prototype or focused test harness |

Select **one** primary track when submitting. Beta Testers access details will be sent by email; do not assume access to a particular unreleased model until confirmed.

## 4. Point system

### Final judging

The leaderboard contributes 10% of the overall score; judges review every submission for the remaining 90%.

Assuming scores are on a 100-point scale:

`Final score = 0.90 × judges' score + 0.10 × leaderboard score`

### Leaderboard points (100 total)

| Category | How to earn | Maximum | Maximum final-score contribution |
|---|---|---:|---:|
| Progress | Reach the highest verified milestone | 25 | 2.5 |
| Sarvam products | 10 per distinct product genuinely used, up to 3 | 30 | 3.0 |
| Daily commits | 3 per separate commit day, up to 5 days | 15 | 1.5 |
| Social posting | **4 per approved post, up to 5 posts** | 20 | 2.0 |
| Product feedback | One useful, detailed feedback submission | 10 | 1.0 |
| **Total** | | **100** | **10.0** |

**Updated social scoring:** The earlier rule was 10 points per post (maximum 2). As of 25 Dec, the live rules give 4 points per post (maximum 5). Five approved posts now earn the full 20 leaderboard points (2 final points).

### Development milestones

| Stage | Proof | Points |
|---|---|---:|
| Started | Public repository and a Sarvam API integration in the code | 5 |
| Building | Main feature demonstrated in a working app or demo clip | 15 |
| Shipped | Final submission completed, with README and working link or demo | 25 |

Stages are not cumulative: the maximum progress score is 25, not 45.

### Build streak

Commit meaningful work on each of Dec 25, 26, 27, 28 and 29. The repository must be public for the organizers to inspect its usage and commit activity. Multiple commits on the same day do not increase the daily score.

## 5. Sarvam product options

The official event lists the following products. More than three can be integrated if useful, but the product-scoring cap is 30 points.

| Product | Use |
|---|---|
| Sarvam 105B | LLM for text reasoning, dialogue and tool invocation |
| Token Factory | Access to open-weight LLMs through an OpenAI-compatible interface |
| Sarvam Prism | Structured choices, classification and probability-based scoring |
| Saaras | Speech recognition and speech translation |
| Bulbul | Indian-language speech synthesis |
| Dictate | Convert dictation or recordings into clean text |
| Mayura / Sarvam Translate | Translation, script conversion and language identification |
| Document AI | Document parsing, extraction and translation |
| Voice Agents | Develop and operate voice assistants |
| Content Studio | Dubbing and voice cloning tools |
| Cowork | Build and deploy work-oriented agents |

**API guidance:**

- Use the [API docs](https://docs.sarvam.ai/) and dashboard at [Indus](https://indus.sarvam.ai/).
- The event FAQ promises 1,000 credits. Check actual allocation and usage in the dashboard. The FAQ does not specify whether credits are pooled across teammates or how they map to rupees.
- LangChain and LangGraph are MIT-licensed orchestration libraries; they do not require LangSmith. Model-provider or hosted-service charges are separate. Third-party tools must satisfy any additional contest rules announced on Discord.
- Keep API keys in environment variables, provide a sample configuration (e.g. `.env.example`), exclude real credentials from the public repo, and avoid publishing private user data.
- Aim for meaningful integrations rather than invoking unrelated products solely for points.

## 6. Progress updates and review times

Go to [Send an update](https://www.sarvam.ai/year-end-hackathon#update).

Provide:

- Luma-registered email (required)
- Name, team name if applicable, Discord username
- Public GitHub repository link (required)
- At least one Sarvam product used (required)
- Live app link and/or demo video (optional during progress tracking)

Updates typically take roughly 3 hours for review. The organizers do not review updates between 12:00 AM and 8:00 AM IST. Approved points then appear on the leaderboard. If registration is not found, search using the original Luma email and ask in Discord if needed.

**A progress update is not your final submission.**

## 7. Social posts

- Not mandatory for general participation; posts earn optional leaderboard points. The Post More Online track focuses on social sharing.
- Share up to **five distinct build updates** to maximize the social category.
- Tag `@SarvamAI` and `@SarvamForDevs` and include `#SarvamYearEndHackathon`.
- Submit each post URL separately using the [Add a social post form](https://www.sarvam.ai/year-end-hackathon#update) and your registered email.
- Each accepted post counts once and approved entries appear on the [hackathon wall](https://www.sarvam.ai/year-end-hackathon/wall).
- Supported platforms: X, LinkedIn, Instagram, Threads, YouTube, Facebook, Bluesky, Reddit, Medium, DEV and Hashnode.
- No public rule says every teammate must post. Having one team member handle posting is reasonable, but ask organizers to confirm team-level attribution and verify points on the leaderboard.

## 8. Product feedback

Provide genuine feedback about a Sarvam product you used. Examples: an unexpected transcription error, language-specific pronunciation issue, API behavior, documentation gap, or practical product improvement.

Include the product, relevant setup/model, steps to reproduce, expected and actual behavior, and a small example with sensitive details removed. A detailed submission earns 10 points once.

[Official feedback form](https://tally.so/r/EqK2bo)

## 9. Final submission requirements

The organizers will share the **separate final submission process** on Discord before the deadline. The public FAQ confirms that the entry names the teammates, problem statement and chosen track. The Shipped milestone specifies a README with setup instructions and a working app link or demo video.

Prepare:

- [ ] Registered teammate details and exact team name
- [ ] Chosen track, problem statement and project overview
- [ ] Public GitHub repository with code and commit history
- [ ] README with dependencies, configuration and run instructions
- [ ] At least one demonstrably working Sarvam integration
- [ ] Working live link or demo video (ideally both if feasible)
- [ ] Test data/example walkthrough and expected results
- [ ] No hard-coded credentials or private user data
- [ ] Submit through the official final form when released
- [ ] Verify receipt of the final submission before **12:00 AM IST, Dec 30**

Suggested README sections: problem, features, track, architecture, Sarvam products used and why, installation, environment configuration, demo/testing, limitations, team and links. These are recommendations, not a mandated template.

## 10. Suggested five-day schedule

| Day | Deliverable |
|---|---|
| Dec 25 | Project scope and track; public repo; first integration and Started update |
| Dec 26 | Functional core workflow; second integration if useful; Building update |
| Dec 27 | Complete core integration, UI and basic testing |
| Dec 28 | Polish, test failure cases, complete docs and prepare demo |
| Dec 29 | Finalize README, demo, feedback, points and official submission **well before midnight IST** |

Make meaningful commits each day, and share optional build posts across the sprint.

## 11. What is not yet publicly confirmed

- Exact reward contents or cash value, certificates, merchandise.
- Full judge rubric and tie-break procedure.
- Exact final form/link, team form and any demo length or format limits.
- Details of early-access model availability, credit pooling and additional credit terms.
- Rules for pre-existing projects and third-party tools beyond the published requirement to integrate Sarvam.
- Whether social points are pooled across different registered team accounts.

Check Discord #rules and announcements for authoritative updates. Do not assume rules from another hackathon apply.

## 12. Official links

- [Event website, leaderboard, tracks and scoring](https://www.sarvam.ai/year-end-hackathon)
- [Updated FAQ — dates, credits, teams, tracks, submissions](https://www.sarvam.ai/year-end-hackathon/faq)
- [Discord — rules and final submission announcements](https://discord.com/invite/5rAsykttcs)
- [Luma registration page (registration closed)](https://luma.com/b6qvpfh5)
- [Leaderboard update and social post forms](https://www.sarvam.ai/year-end-hackathon#update)
- [Hackathon wall](https://www.sarvam.ai/year-end-hackathon/wall)
- [Product feedback](https://tally.so/r/EqK2bo)
- [Sarvam API docs](https://docs.sarvam.ai/)
- [Indus API key management](https://indus.sarvam.ai/key-management)
- [Sarvam API pricing and credits](https://docs.sarvam.ai/api/getting-started/pricing)

*This is an independently summarized participant guide based on the public event page and organizer FAQ reviewed on 25 Dec 2026, not an official organizer-issued document.*
