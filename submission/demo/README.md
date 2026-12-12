# SubletShield: recorded product demonstration (2026-12-12)

Everything here comes from **real browser runs of the final local application**. A Playwright script (`tools/capture_demo.mjs`) drove Chromium and saved the actual API responses. Nothing was edited, simulated or regenerated; the videos are only trimmed and captioned.

**Infrastructure:**
- Cloudflare Workers AI: gpt-oss-20b and Gemma 4 26B;
- hosted Supabase with pgvector (7 sources, 62 chunks);
- live City of Boston CKAN records;
- HUD FY2026 benchmarks.

**Data:**
- **Inputs:** synthetic, from `evaluation/production_smoke/inputs/ad.png` and `chat.png`. The address is a real public building, used for the property lookup.
- **Redaction:** the private owner name in the City record is redacted in the saved JSON. The app does not display it.
- **Version:** backend 0.2.1, ruleset 2026.12-p2.2, prompts `rental_guidance_v6` / `answer_revision_v3`.

| Run | When (UTC) | What it shows |
|---|---|---|
| `live_run/` | 01:39–01:43 | Home → upload both screenshots → **Gemma 4 extraction** → the user confirms speakers and applies the values → investigation **with the AI conversation check** → report (Likely scam, five checks, property records, HUD comparison, evidence, fired rules) |
| `live_assistant_run/` | 01:48–01:52 | The same listing typed in (report **without** AI) → **report follow-up** (could not be fully verified → cited source excerpts) → **Ask SubletShield**: "No, you should not pay a deposit before viewing the unit…" (verified, 3 of 3 statements) → agent and model trace |

`live_run`'s own assistant steps are **not** evidence: a wait condition in the first script version moved on before the answers arrived. That's fixed in `tools/capture_demo.mjs`. Results are in `live_assistant_run`.

## Contents
- `video/SubletShield_full_walkthrough.mp4` (4:36): `live_run` up to the report, then `live_assistant_run` from the follow-up. No overlays; the cut from the first run to the second is at 2:35. Stretches where the full-page screenshot step left the browser view grey are trimmed out.
- `video/SubletShield_demo_short_2x.mp4` (2:18): the same at double speed.
- `key_screenshots/`: 16 stages at 1600 px wide.
- `*/api/*.json`: the actual responses, sanitized:
  - `03_extractions.json`: model output and fields;
  - `04_analyses.json`: report, evidence, citations and execution trace;
  - `*_assistant.json`: answers, citations, validation and the agent/model trace.
- `*/run.json`: step timeline, start and finish times, and the API response index.
- **Replay in the app:** http://localhost:3000/replay/ renders these exact responses with the existing Pearl Glass components, under the recorded banner. It makes no API calls and is not linked from the navigation.
- `tools/make_videos.sh`: rebuilds the videos from the raw WebM captures. The raw captures are kept locally and not shipped.
