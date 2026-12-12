# Recording guide — SubletShield presentation (under 10 minutes)

- **Narration**, slide by slide, is in `submission/slides/presentation_script.md`.
- **Inputs** are synthetic. The address is a real public building, used only so the property check queries real City of Boston records.
- **Expected results** come from the verified runs on 2026-12-12: `evaluation/local_validation/RESULTS.md` and `submission/demo/`.

## 1. Set up (about 10 minutes before recording)
```bash
# Terminal 1: backend (AI enabled for this session only; backend/.env is not edited)
cd ~/Desktop/SubletShield/backend && SUBLETSHIELD_AI_ENABLED=true uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
# Terminal 2: frontend
cd ~/Desktop/SubletShield/frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- -p 3000
```

Then check these URLs:
- http://127.0.0.1:8000/ready should show `"ai_models":"Cloudflare Workers AI configured…"`.
- http://localhost:3000 is the app.
- http://localhost:3000/replay/ is the backup.

Before you start:
1. **AI availability.** Testing used up most of the free allowance. It frees up around **16:00–17:30 UTC on 2026-12-12** (11:00 AM–12:30 PM ET).
   - Check with **one** question on Ask SubletShield, with consent.
   - "AI is temporarily unavailable" means you should use the backup (§5).
2. **Screen.** Chrome at 100% zoom, window about 1280×800. Close other tabs.
   - Hide terminals, `backend/.env`, `.env.deploy` and any dashboard that shows account ids.
   - Do not show your name anywhere: browser profile, desktop or file paths.
3. **Files ready to upload:**
   - `evaluation/production_smoke/inputs/ad.png` (the listing ad);
   - `evaluation/production_smoke/inputs/chat.png` (the landlord chat).

## 2. Demonstration inputs
| Step | Value |
|---|---|
| Listing screenshot / chat screenshot | `ad.png` / `chat.png` (tick the image-consent box, then click **Read screenshots**) |
| Speakers | Messages 1, 3, 4 → **Landlord**; 2, 5 → **Me** |
| Address (replace the extracted one) | `249 Commonwealth Ave, Boston, MA 02116` |
| Step 4 | Tick **Optional AI check** and the acknowledgement, then click **Check this listing** |
| Report follow-up | "What does my report mean, and what should I do next?" |
| Ask SubletShield | "Should I pay a deposit before viewing?" |

Typed alternative to `chat.png`, with *Who wrote these messages?* set to **Both of us**:
```
Landlord: Hi! I am overseas for work so I cannot show the place.
Me: Can someone else show it to me?
Landlord: No, but send the $1,150 deposit by Zelle today and I will mail the keys.
Landlord: Other students are interested, so you need to decide in 2 hours.
Me: I would like to see it first.
```

## 3. Expected findings (verified)
- **Extraction, about 31 s with Gemma 4:**
  - fields: address 700 Boylston St (from the ad), rent $1,150, 2 bedrooms, entire unit, landlord "Daniel" (owner), deposit $1,150, Zelle;
  - 5 messages;
  - everything is marked *unconfirmed*, and no phone number or email is invented.
- **Report, about 11 s:** verdict **Likely scam**, labelled "Partial investigation" because the photo check is unavailable.
  - Most important finding: "Offers to mail the keys instead of meeting in person".
  - Also found: "Money is requested while an in-person viewing is not offered" and "Rent is 28% of the comparison benchmark".
  - Do this next: "Do not send money, gift cards, cryptocurrency or personal documents."
  - If you type the payment fields instead (deposit $1,150, Zelle, before viewing: Yes), the most important finding becomes "Security deposit requested before viewing via Zelle".
- **Five checks:**

  | Check | Result |
  |---|---|
  | Property records | **Passed**: matches a Boston record (APT 7-30 UNITS); 10 housing-condition records shown separately as *not scam indicators* |
  | Landlord authorization | **Not verified** |
  | Rent | **Warning**: 28% of the HUD benchmark |
  | Photos | **Not verified**: no paid reverse search |
  | Conversation | **High risk**: AI review completed |

- **Detailed evidence:**
  - *Messages as analysed*: your own lines are labelled as yours;
  - *How this verdict was decided*: rules LS-1 and CA-1 to CA-4.
- **Ask SubletShield, 25–45 s:** expected answer "No, you should not pay a deposit before viewing the unit…" with cited sources. Expand **How this answer was produced** to show gpt-oss-20b (Supervisor, drafting, revision) and Gemma 4 (verification).
- **Report follow-up, 40–60 s:** either a verified answer starting "Your report shows a Likely scam verdict…" or **Source excerpts**. Both happened in testing. If it is excerpts, say: *"When a claim can't be verified, it shows cited sources instead of publishing."*

## 4. Recording sequence and screen switching
| Time | Screen | Content |
|---|---|---|
| 0:00–1:05 | Slides 1–3 | Problem, idea, product flow |
| 1:05–1:20 | Browser: Home | "Home starts with trust." |
| 1:20–2:15 | Browser: Check a listing | Upload, read screenshots (cut the wait), set speakers, apply values, address, run |
| 2:15–3:20 | Browser: report | Verdict, five checks (open Property, Rent, Conversation), detailed evidence |
| 3:20–4:05 | Browser: assistant | Follow-up question, then Ask SubletShield (cut the waits) |
| 4:05–4:35 | Browser | Expand "How this answer was produced" |
| 4:35–9:20 | Slides 4–10 | Architecture, agents and models, RAG and rules, Validator V2, results, limits, contributions and AI disclosure |

Target: about 9 to 9½ minutes. Use QuickTime Player → File → New Screen Recording (⌘⇧5), and record the browser window only. Cut the model waits when editing.

## 5. Backup if live AI is unavailable
- **Option A: replay page.** http://localhost:3000/replay/ shows the exact saved responses from the successful run under a **"Recorded demonstration — results from a previous successful AI investigation."** banner:
  - the extraction;
  - the AI-assisted report, with the five checks and evidence;
  - two assistant answers.

  It makes no API calls. Say on camera: *"Live AI is unavailable right now, so this is a recorded run from 2026-12-12."*
- **Option B: video.** Play `submission/demo/video/SubletShield_full_walkthrough.mp4` (5 min) or `SubletShield_demo_short_2x.mp4` (2.5 min). Both carry the recorded banner.
- **The deterministic parts still work live:** the property, rent and rule-based conversation checks. Show these live and use the replay only for the AI steps.
