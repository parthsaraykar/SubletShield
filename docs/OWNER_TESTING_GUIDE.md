# Owner acceptance testing (local application)

## Start the app (two terminals)
```sh
# 1. Backend: real Boston records, HUD benchmarks, hosted Supabase + pgvector, Cloudflare Workers AI
cd backend && SUBLETSHIELD_AI_ENABLED=true uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Frontend (Pearl Glass): Next.js dev server
cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- -p 3000
```
- **App:** http://localhost:3000. API health: http://127.0.0.1:8000/ready, which should say `ai_models: Cloudflare Workers AI configured` and `guidance_retrieval: postgres FTS + pgvector`.
- **Locally there is no beta code or Turnstile step:** `backend/.env` has no Turnstile secret or beta digest. Production keeps both.
- **`SUBLETSHIELD_AI_ENABLED=true`** is passed on the command line because `backend/.env` keeps AI off by default.
- **If `npm` fails with EACCES:** prefix the command with `npm_config_cache=/tmp/npm-cache`.

**AI availability (2026-12-11).**
- **Rolling guard:** the app keeps rolling 24-hour usage under 9,000 neurons, and Cloudflare itself has been enforcing its allocation over a ~24-hour window (`docs/QUOTA_INVESTIGATION.md`).
- **When AI frees up:** about 20:00 UTC (3 pm ET), and comfortably after 21:00 UTC (4 pm ET).
- **Before then:** AI steps honestly show "Today's free AI allowance is used up" or "AI is temporarily unavailable"; everything else works.

**Synthetic screenshots:** `evaluation/production_smoke/inputs/`. Use `ad.png` (listing), `chat.png` (conversation) and `ad_incomplete.png` (missing details).

## A — Manual listing (no AI needed)
- **Steps:** Check a listing.
  1. Property address `249 Commonwealth Ave, Boston, MA 02116`, monthly rent `3400`, rental type *Entire apartment*, bedrooms `2`.
  2. Optional listing link `https://example.com/listing/249-comm`.
  3. Tick the acknowledgement, then Check this listing.
- **Expected (observed today):**
  - **Verdict:** **Proceed with caution**.
  - **Property records:** Passed, with City of Boston housing-condition records listed separately as *not scam indicators*.
  - **Rent:** Passed; the comparison shows $3,400 against the HUD $4,130 two-bedroom benchmark = 82% of the benchmark.
  - **Landlord authorization:** Not verified (no independent source exists).
  - **Listing photos:** Not verified.
- **Why "caution":** a passed property check never proves the landlord may rent the unit.

## B — Screenshot extraction (needs AI)
- **Steps:** under *Screenshots and messages*:
  1. Listing screenshots `ad.png`, chat screenshots `chat.png`.
  2. Tick the consent box, then **Read screenshots**.
- **Expected (real Gemma run, 2026-12-11):** status completed, 2 of 2 images read. Fields, each marked *unconfirmed*:
  - address `700 Boylston St, Boston, MA 02116`;
  - rent `1150`, bedrooms `2`;
  - rental type *entire unit*;
  - landlord `Daniel`, role *owner*;
  - deposit `1150`, payment *Zelle*;
  - 5 chat messages with speaker selectors set to *Not sure*.
- **Nothing invented:** no phone number or email appears.
- **Then:** set the speakers and click **Use these values**. The fields fill in and remain editable.
- **Missing information check:** read `ad.png` + `ad_incomplete.png`. Expected: "The screenshots disagree on: rental type"; that field is not auto-filled, and no address is invented for the incomplete ad.

## C — Suspicious conversation (AI optional; rules always run)
- **Listing:** address `249 Commonwealth Ave, Boston, MA 02116`, rent `1150`, *Entire apartment*, `2` bedrooms.
- **Messages** (*Both of us*):
  ```
  Landlord: Hi! I am overseas for work so I cannot show the place.
  Me: Can someone else show it to me?
  Landlord: No, but send the $1,150 deposit by Zelle today and I will mail the keys.
  Landlord: Other students are interested, so you need to decide in 2 hours.
  Me: I would like to see it first.
  ```
- **Expected (observed):**
  - **Verdict:** **Likely scam**.
  - **Most important finding:** a deposit is requested before viewing.
  - **Conversation:** High risk. With AI, "contextual AI: completed"; open *Messages as analysed* to see that your own lines are labelled *You*.
  - **Rent:** Warning, 28% of the benchmark. A low price alone is not proof.

## D — Benign conversation (no AI needed)
- **Messages** (*Both of us*):
  ```
  Landlord: Hi! You can tour the apartment on Saturday at 11am.
  Me: Great. Is the deposit due before the tour?
  Landlord: No, you only pay the first month and security deposit when we sign the lease at our office.
  ```
- **Expected (observed):** conversation **not** flagged, verdict **Proceed with caution** (authorization is still unverified), and no accusation anywhere.

## E — Ambiguous / incomplete
- **Input:** address `10 School St, Boston, MA` (no ZIP; exists in two ZIPs); no rent. Messages (*Only the landlord*):
  ```
  Landlord: Rent is $1,800.
  Landlord: Sorry, it is $2,400 now because of demand.
  ```
- **Expected (observed):** property **Not verified** (ambiguous), rent **Not verified** (details missing), the missing information listed, and never "Checks passed".
- **Known limitation:** the rules do not flag the changed price; only the AI conversation review might.

> **Verified results for every test (2026-12-12):** `evaluation/local_validation/RESULTS.md`. Recorded runs: `submission/demo/`;
> replay at http://localhost:3000/replay/.

## F — Rental assistant (needs AI for written answers; otherwise cited excerpts)
Go to **Ask SubletShield**, tick the consent box and ask, one at a time:
1. Should I pay a deposit before viewing?
2. Does a matching property record prove the listing is legitimate?
3. How can I verify landlord authorization?
4. Can someone legally sublet a property they do not own?
5. Why is the advertised rent below the benchmark?
6. What should I ask before signing a sublease?

**Expected:**
- **If the answer is published:** it opens with a direct answer, gives a short reason, then practical steps with numbered sources.
- **Otherwise:** "Source excerpts" with the reason shown.
- **What the sources now cover:** the City's *Apartment scams* page (verify the landlord), the BU subletting guide (landlord permission, put it in writing) and 24 CFR 888.113 (an FMR is a 40th-percentile gross rent, rent plus utilities).
- **What a good answer contains:**
  - Q1: "No".
  - Q2: "Not by itself — scammers copy public records".
  - Q4: depends on the lease and the landlord's permission.
  - Q5: the benchmark is a gross-rent program standard, and a low price alone is not proof.
- **Open "How this answer was produced":** gpt-oss-20b runs the supervisor and guidance steps, and gemma-4-26b runs verification.
- **Any single question may fall back:** outputs vary between runs.

## G — Report follow-up (needs AI)
- **Steps:** after test C, use **Ask about this report** with *"What does my report mean, and what should I do next?"*
- **Expected:** "About your report"; it restates the report's own verdict and findings (attributed "Your report shows…") and invents no evidence. Or cited excerpts.

## H — Failure handling (no AI needed)
| Action | Expected |
|---|---|
| Submit an empty form | "Check the form — Add at least one of…" |
| Upload `not_an_image.png` | "Only JPEG, PNG and WebP images are accepted." |
| Stop the backend, then run an example | "The check could not be completed — Could not reach the SubletShield server…"; your entries are kept |
| AI while the allowance is used up | Report: "Today's free AI allowance is used up, so only rule-based conversation checks ran." Assistant: "Source excerpts — AI is temporarily unavailable" |

## Known limitations
- **Coverage gaps:**
  - The knowledge base is small (7 sources), so some questions get partial or excerpt-only answers.
  - MassLegalHelp and mass.gov block automated access and are not included.
- **Authorization and photos:** landlord authorization cannot be independently verified; reverse image search is unavailable.
- **Speed and variability:**
  - Verified answers take about 30–60 s.
  - Outputs vary between runs.
  - Gemma timeouts (30 s) fall back safely.
- **Rule blind spots:** the rules miss some phrasings (e.g. a changed price) that only the AI review may catch.
