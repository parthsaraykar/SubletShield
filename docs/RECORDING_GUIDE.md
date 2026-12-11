# Recording guide — SubletShield demo (under 10 minutes)

Author: Parth Saraykar. All inputs are **synthetic**; the address is a real public building, used only so the property
check queries real City of Boston records. Spoken text and slide timing: `submission/slides/presentation_script.md`.
Detailed per-test expectations: `docs/OWNER_TESTING_GUIDE.md`.

## 1. Before recording
1. Start the app locally (isolated environments; nothing is deployed):
   ```bash
   cd backend && SUBLETSHIELD_AI_ENABLED=true uv run uvicorn app.main:app --port 8000
   cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- -p 3000
   ```
   Open http://localhost:3000. http://127.0.0.1:8000/ready should respond.
2. **Check AI availability once** before you start recording. Ask one assistant question with consent.
   - "AI is temporarily unavailable" means the free Cloudflare allowance is used up. Wait and retry later; it is a
     rolling window of about 24 hours.
   - Do not repeat AI calls just to rehearse. Each AI analysis or assistant answer uses hundreds of
     neurons out of the 8,000-neuron daily application cap.
3. Close unrelated tabs. Never show `backend/.env`, `.env.deploy`, dashboards with account ids, or terminal history
   that prints environment values.
4. Use a browser window of about 1280×800 and 100% zoom.

## 2. Inputs
| Item | Value |
|---|---|
| Listing screenshot | `evaluation/production_smoke/inputs/ad.png` |
| Chat screenshot | `evaluation/production_smoke/inputs/chat.png` |
| Address (step 1) | `249 Commonwealth Ave, Boston, MA 02116` |
| Rent / type / bedrooms | `1150` / Entire apartment / `2` |
| Deposit / payment | `1150` / Zelle (filled from the screenshots) |

**Conversation text.** Use this if you type the messages instead of reading `chat.png`. Choose *Both of us* as the
speakers:
```
Landlord: Hi! I am overseas for work so I cannot show the place.
Me: Can someone else show it to me?
Landlord: No, but send the $1,150 deposit by Zelle today and I will mail the keys.
Landlord: Other students are interested, so you need to decide in 2 hours.
Me: I would like to see it first.
```

## 3. Expected report findings (observed on the local app with real data)
- **Verdict:** Likely scam. It comes from deterministic rules; the page says it is a risk assessment, not an accusation.
- **Most important finding:** a deposit is requested before viewing. **Next step:** don't send money.
- **Property:** matches City of Boston assessment records. Housing-condition records are shown separately and are not
  scam evidence.
- **Authorization:** not verified. A matching owner name would not prove authorization either.
- **Rent:** a warning, at about 28% of HUD's FY2026 gross-rent benchmark. A low price alone is not proof.
- **Photos:** not verified. No paid reverse image search is used, and "not verified" never counts as passed.
- **Conversation:** high risk. With AI, the Scam Analysis Agent (Gemma 4) must quote the messages it relies on.

## 4. Assistant questions
- **Report follow-up:** "What does my report mean, and what should I do next?"
- **Ask SubletShield:** "Should I pay a deposit before viewing?" A good answer starts with "No" and cites the City's
  *Apartment scams* page or the FTC.
- **Optional, if time and quota allow:** "Does a matching property record prove the listing is legitimate?"
- Expand **How this answer was produced**. It shows the Supervisor, retrieval, gpt-oss-20b drafting and Gemma 4
  verification.
- If Validator V2 cannot verify a claim, you get **source excerpts** instead of an answer. Say so on camera. It is the
  safety design, not a failure to hide.

## 5. Recording sequence and timing
| Time | Segment |
|---|---|
| 0:00–1:05 | Slides 1–2: problem and the core idea |
| 1:05–1:20 | Home page |
| 1:20–2:15 | Check a listing: read the screenshots, set the speakers, use the values, set the address, run the check |
| 2:15–3:20 | Report: verdict, five checks, rent bar, messages as analysed |
| 3:20–4:05 | Report follow-up and one Ask SubletShield question |
| 4:05–4:35 | The "How this answer was produced" trace |
| 4:35–9:00 | Slides 4–10: architecture, models, RAG and Validator V2, evaluation, limitations, contributions and AI disclosure |

Target total: 8½–9½ minutes.

## 6. If live AI is unavailable when you must record
Record the deterministic parts live: the property, rent and rule-based conversation checks still work, and the AI
checks show *Not verified*. Then say on camera:

> "Live AI is unavailable right now because the free daily allowance is used up. What follows is a recorded run from
> earlier today."

Then show the saved real outputs in `evaluation/production_smoke/results/` or `evaluation/local_validation/results/`,
clearly labelled **recorded**. Never present fixtures or recorded output as live inference.
