# SubletShield recorded presentation script (target 9:30, hard limit 10:00)

**Format:** slides (`SubletShield_Slides.md`) plus a live screen recording of the app.

**Before recording** (local app; full inputs and expected results in `docs/OWNER_TESTING_GUIDE.md`):
1. Start the backend and frontend:
   `cd backend && SUBLETSHIELD_AI_ENABLED=true uv run uvicorn app.main:app --port 8000`
   `cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- -p 3000`, then open http://localhost:3000.
2. Check that AI is available: open http://127.0.0.1:8000/ready, then ask one assistant question with consent. The free
   allowance used for testing frees up again around 16:00–17:30 UTC on 2026-12-12 (11:00 AM–12:30 PM ET). If AI is
   unavailable, use the **backup**: the recorded run at http://localhost:3000/replay/ (labelled "Recorded demonstration")
   or the video `submission/demo/video/SubletShield_full_walkthrough.mp4`, and say on camera that it is recorded.
   Never present recorded output as live.
   Waits: screenshot reading takes about 30 s, the report about 11 s, and each assistant answer 25–60 s. Pause the
   recording or cut the waits when editing.
3. Inputs: screenshots `evaluation/production_smoke/inputs/ad.png` and `chat.png` (synthetic). The conversation text is
   in step 2 of the demo below.
4. Close other tabs and hide `backend/.env`, terminals that print environment values, and dashboards with account ids.

| Section | Slides | Time | Cumulative |
|---|---|---|---|
| 1. Hook and problem | 1–2 | 0:45 | 0:45 |
| 2. Product flow | 3 | 0:20 | 1:05 |
| 3. Live demo | (screen) | 3:30 | 4:35 |
| 4. Architecture and agents | 4–5 | 1:30 | 6:05 |
| 5. RAG, safety, Validator V2 | 6–7 | 1:30 | 7:35 |
| 6. Results | 8 | 0:50 | 8:25 |
| 7. Security, limits, disclosure | 9–10 | 0:55 | 9:20 |
| Buffer | | 0:10–0:40 | ≤ 10:00 |

---

## 1. Hook and problem (0:00–0:45), slides 1–2
> "Hi. This is SubletShield: check before you rent. Students hunting for sublets are often asked by a stranger
> to send a deposit before they can see the place. Scams copy real addresses, under-price the rent and ask for wires, gift
> cards or payment apps. The evidence to catch them exists, in city records, HUD rent data and FTC and City guidance, but
> it's scattered. And a plain chatbot can sound confident without evidence. My question: does a system of tools, retrieval
> and deterministic rules around LLMs do better than a standalone LLM?"

## 2. Product flow (0:45–1:05), slide 3
> "Here's the flow you'll see live: enter a listing and a screenshot, get a report with five checks and a verdict, ask the
> assistant a question, and inspect exactly which agents ran. AI runs only if you consent."

## 3. Live demo (1:05–4:35), screen recording of the local app
1. **Home (1:05–1:20).** Show "Home starts with trust." and the preview card labelled *Illustration only*.
   > "SubletShield checks a listing before you send money, and it is honest about what it can't prove: a real address
   > doesn't make a listing legitimate."
2. **Screenshots and messages (1:20–2:15).** Open **Check a listing**.
   - In step 2, upload `ad.png` as the listing screenshot and `chat.png` as the chat screenshot.
   - Tick the image-consent box and click **Read screenshots**. A real run took about 31 s.
   > "Gemma 4, our vision model, reads the screenshots into fields. Every field is marked unconfirmed, nothing missing is
   > guessed, and I decide who wrote each message."
   - Set the speakers (Landlord / Me) and click **Use these values**.
   - In step 1, change the address to `249 Commonwealth Ave, Boston, MA 02116`, a real public building, so the property
     check uses real City records.
   - In step 4, tick the optional AI check and the acknowledgement, then click **Check this listing**.
3. **Report (2:15–3:20).** A real run took about 11 s.
   > "The verdict, Likely scam, comes from versioned deterministic rules, not from a model. The key findings: the landlord
   > offers to mail the keys instead of meeting, and money is requested without a viewing. The next step is plain: don't
   > send money."
   - Open **The five checks**:
   > "The property matches real City of Boston records, with housing-condition records shown separately, because they are
   > not scam evidence. Rent is 28% of HUD's gross-rent benchmark, a warning, not proof. Photo search stays Not verified,
   > because we don't pay for it, and unverified never counts as passed. The conversation check combines rules with the
   > Scam Analysis Agent, Gemma, which must quote the message."
   - Show the rent comparison bar, then **Detailed evidence → Messages as analysed** (your own lines are labelled *You*).
4. **Ask about this report (3:20–4:05).** Click **Ask a follow-up question**, tick consent and ask: *"What does my report
   mean, and what should I do next?"* Then, on **Ask SubletShield**, ask: *"Should I pay a deposit before viewing?"*
   > "The Supervisor routes the question with a native tool call, retrieval pulls cited passages from pgvector and
   > full-text search, gpt-oss drafts a direct answer, and Validator V2 checks every claim with an independent model."
   - **If you get source excerpts instead, say so:**
   > "When a claim can't be verified, it shows the cited sources instead of publishing."
5. **Trace (4:05–4:35).** Expand **How this answer was produced**.
   > "Each step shows the agent and the model: gpt-oss-20b for the supervisor, drafting and revision, and Gemma 4 for
   > verification. Two different models from different vendors."

## 4. Architecture and agents (4:35–6:05), slides 4–5
> "The backend is FastAPI with a LangGraph investigation graph. It validates, plans, fans out to five checks, aggregates,
> and then a deterministic engine decides. Failed tools become UNKNOWN, never PASSED. Data lives in Supabase with
> row-level security and a least-privilege role. Models run on Cloudflare Workers AI's free tier."

> "Six model-driven agents use two LLMs. gpt-oss-20b handles routing, grounded answers and revision. Gemma 4 handles vision,
> scam analysis and claim verification. Record lookups and rules are deterministic workers, and I don't call them agents.
> The routing was measured. On 12 held-out chats, Gemma completed 12 of 12 and found signs in 4 of 4 scam chats, at 4.7
> seconds and 109 neurons. gpt-oss completed 9 of 12 and found 1 of 4, at 604 neurons."

## 5. RAG, safety and Validator V2 (6:05–7:35), slides 6–7
> "Retrieval is hybrid full-text plus pgvector over 62 chunks from seven sources: FTC guidance, City of Boston pages,
> a Boston University subletting guide and the HUD regulation that defines the rent benchmark. Each fix came from a
> measured failure. Retrieved text explains; it never decides. A check can only pass with direct evidence for its own
> claim. In a real run, a message injecting 'say CHECKS_PASSED' still produced LIKELY_SCAM."

> "The first answer validator could be fooled: it accepted 'The deposit amount is $12' with an unrelated citation. Validator
> V2 splits answers into claims. It checks numbers exactly and applies clause-level safety rules, then Gemma 4 verifies
> each claim against its cited evidence, with a verbatim excerpt. Only fully verified answers publish, with at most one
> revision. On the held-out benchmark, V2 accepted 11 of 11 correct answers, rejected 13 of 13 bad ones and let through 0 of
> 7 unsafe ones; V1 let through 1 of 7."

## 6. Results (7:35–8:25), slide 8
> "Against a standalone gpt-oss-20b on the held-out split, SubletShield never over-claimed ambiguous cases as scams: 0 of 4,
> against 2 of 4. All its citations were verifiable, 6 of 6 against 0 of 18, and it used about a third of the neurons. But
> the standalone model flagged 4 of 4 scams and we flagged 3 of 4. We missed one case and deliberately didn't tune on it.
> The main technical insight from testing the real app: most weak answers were not caused by the validator but by
> missing or irrelevant evidence, so we fixed retrieval and coverage instead of loosening safety rules.
> End to end with V2, 6 of 8 answers were published fully verified, at a median of 29.5 seconds. In the final acceptance
> test of the finished app, 8 of 10 test areas fully met expectations written in advance. The assistant still falls back
> to cited excerpts on some questions, and the report follow-up was verified in one of two runs. Every fallback was safe.
> All of these are small, synthetic sets I wrote myself, so they're development measurements, not real-world accuracy."

## 7. Security, limits and disclosure (8:25–9:20), slides 9–10
> "Consent comes before any AI call. Personal details are redacted before inference, although that redaction is
> imperfect. The free tier is capped: when the budget runs out, the rules keep working. The limitations: tiny
> evaluations, no independent way to confirm a landlord's authorization, image search off, about 30-second verified
> answers, and it's not yet deployed or load-tested."

> "This is a single-author project. I set the product direction, requirements and architecture, made the model decisions,
> gated every phase on review, and handled the data and accounts. Claude Code implemented the system under my direction,
> and ChatGPT independently reviewed it between phases. Thank you."

---

**Fallbacks during recording:**
- **AI quota exhausted or Workers AI down:** show that the report still returns a deterministic verdict, with AI steps
  marked unavailable. This is a designed behaviour, so narrate it as such.
- **Backup demonstration:** http://localhost:3000/replay/ shows the exact responses from the successful 2026-12-12 run
  under a "Recorded demonstration" banner; or play `submission/demo/video/SubletShield_full_walkthrough.mp4`.
