# SubletShield recorded presentation script (target 9:30, hard limit 10:00)

**Format:** slides (`SubletShield_Slides.md`) plus a live screen recording of the app.

**Before recording:**
1. Start the backend and frontend locally (README "Local development"), or use the deployed site https://subletshield.pages.dev (AI needs the beta code and the human check).
2. Enable AI only for the run, with consent ticked in the UI.
3. Have one listing screenshot ready. Use a synthetic one, such as those in the dev benchmark; do not show a real person's data.
4. Close other tabs and hide `backend/.env`, terminals that print environment values, and dashboards that show account ids.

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
> "Hi, I'm [name]. This is SubletShield: check before you rent. Students hunting for sublets are often asked by a stranger
> to send a deposit before they can see the place. Scams copy real addresses, under-price the rent and ask for wires, gift
> cards or payment apps. The evidence to catch them exists, in city records, HUD rent data and FTC and City guidance, but
> it's scattered. And a plain chatbot can sound confident without evidence. My question: does a system of tools, retrieval
> and deterministic rules around LLMs do better than a standalone LLM?"

## 2. Product flow (0:45–1:05), slide 3
> "Here's the flow you'll see live: enter a listing and a screenshot, get a report with five checks and a verdict, ask the
> assistant a question, and inspect exactly which agents ran. AI runs only if you consent."

## 3. Live demo (1:05–4:35), screen recording
1. **Landing page (1:05–1:25).**
   - Scroll once.
   > "The landing page says what we check and, just as important, what we can't prove: a real address doesn't make a listing
   > legitimate."
2. **Check a listing with a screenshot (1:25–2:20).**
   - Open **Check a listing**. Tick the AI consent box and upload the listing screenshot.
   - Wait for extraction, which took about 10 s in real runs.
   > "The Multimodal Extraction Agent, Gemma 4 vision, reads the screenshot into fields. Nothing is final until I confirm
   > it, and fields it can't see stay empty instead of being guessed."
   - Confirm the fields and paste the landlord messages, for example a deposit request by gift card before a viewing.
     Submit.
3. **Report (2:20–3:20).** Investigations took about 15 s on real infrastructure.
   - Point to the verdict.
   > "The verdict comes from versioned deterministic rules, not from the model. Here rule LS-1 fired: a direct scam
   > indicator. LIKELY_SCAM is a risk assessment, not an accusation."
   - Point to each check.
   > "Property is checked against real City of Boston records. Rent is compared with HUD's FY2027 benchmark for this ZIP.
   > Image search is UNKNOWN, because we don't pay for reverse image search, and UNKNOWN never counts as passed. The
   > conversation check combines rules with the Scam Analysis Agent, which must quote the message it relies on."
   - Scroll to the cited guidance and the questions to ask the landlord.
4. **Ask the assistant (3:20–4:05).** In the assistant panel under the report, ask: *"Is it normal to pay a deposit before
   viewing an apartment?"* A verified answer took about 30 s in the measurements. This question published verified in the
   post-fix smoke test, but answers vary run to run, so **be ready for the fallback** and present it as the safety behaviour.
   On the deployed site, tick AI, enter the beta code and complete the human check first.
   > "While it checks: the Supervisor Agent routes the question with a native tool call, retrieval pulls authoritative
   > passages, the Rental Guidance Agent drafts an answer, and Validator V2 checks every claim before anything is shown."
   - Show the answer with its citations.
   - **If the result is the excerpts fallback, say so:**
   > "When a claim can't be verified, it falls back to cited excerpts instead of publishing."
5. **Verification trace (4:05–4:35).**
   - Expand the agent trace and the verification badge.
   > "Each step shows the agent, the model, gpt-oss-20b or Gemma 4, the time and the validation status. The trace never
   > stores my question or the model's reasoning."

## 4. Architecture and agents (4:35–6:05), slides 4–5
> "The backend is FastAPI with a LangGraph investigation graph. It validates, plans, fans out to five checks, aggregates,
> and then a deterministic engine decides. Failed tools become UNKNOWN, never PASSED. Data lives in Supabase with
> row-level security and a least-privilege role. Models run on Cloudflare Workers AI's free tier."

> "Six model-driven agents use two LLMs. gpt-oss-20b handles routing, grounded answers and revision. Gemma 4 handles vision,
> scam analysis and claim verification. Record lookups and rules are deterministic workers, and I don't call them agents.
> The routing was measured. On 12 held-out chats, Gemma completed 12 of 12 and found signs in 4 of 4 scam chats, at 4.7
> seconds and 109 neurons. gpt-oss completed 9 of 12 and found 1 of 4, at 604 neurons."

## 5. RAG, safety and Validator V2 (6:05–7:35), slides 6–7
> "Retrieval is hybrid full-text plus pgvector over 31 chunks from FTC and City of Boston guidance. Each fix came from a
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
> End to end with V2, 6 of 8 answers were published fully verified, at a median of 29.5 seconds. Separate
> smoke tests: the first release check published 0 of 3, then 1 of 3 after fixes; after the production fixes, a fresh
> 8-question set published 5 of 8 verified, with safe fallbacks for the rest. AI is a private beta for now. All of these are small,
> synthetic sets I wrote myself, so they're development measurements, not real-world accuracy."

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
- **Backend cold start** (Render Free sleeps after 15 minutes; about 1 minute to wake): open `/health` before recording.
