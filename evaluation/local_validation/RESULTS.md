# Local acceptance testing — final application (2026-12-11 / 2026-12-12)

**What this is.** Acceptance tests of the final local app on real infrastructure:
- Cloudflare Workers AI: gpt-oss-20b and Gemma 4;
- hosted Supabase with pgvector;
- live City of Boston records;
- the HUD FY2026 benchmarks.

**What this is not.**
- It is **not an accuracy benchmark**. Each question ran 1–3 times, because the free daily AI allowance limited how much could be run.
- The inputs are synthetic.
- The expectations were written before the runs (`dataset_live.json`).
- The frozen evaluation sets were not used or changed.

**Model calls.** "Neurons" is the change in the hosted quota ledger caused by each request. All AI runs used gpt-oss-20b for the Supervisor, drafting and revision, and Gemma 4 for extraction, scam analysis and verification. Each run's trace in `results/` shows the models actually called.

## Configurations
Each fix was made after a recorded defect and is covered by unit tests. The validator was not loosened.

| Tag | Configuration |
|---|---|
| base | Prompt v4, revision v2 (state after the retrieval fixes Q-1 to Q-3) |
| L-1/L-2 | Safety false positive fixed: "you should **not** pay" was being read as an endorsement of paying. Revision v3 keeps s1 direct and drops repeated sentences |
| L-3/L-4 | Prompt v5: the first sentence is a practical answer, and the prompt no longer allows sentences such as "the sources don't say", which can never be verified. Claim-scope false positive fixed: a protective instruction such as "Check the lease…" is not a fact about a specific listing |
| L-5 | Drafting token limit raised from 1,800 to 2,600 after `finish_reason=length` on report questions |
| L-6/L-7 (final) | Prompt v6 adds rules for sentences about the report ("Your report shows…", describe what was found, never "passed"). Report-contradiction false positive fixed: status words in sentences that name several checks are bound to the nearest check |

## Results by test
| Test | Input | Expected | Actual (run file) | Pass |
|---|---|---|---|---|
| A Manual listing | 249 Commonwealth Ave 02116, $3,400, 2 bedrooms, entire unit | Property PASSED; rent plausible; never Likely scam; landlord not PASSED | As expected; rent at 82% of the benchmark (`offline_checks.json`) | ✅ |
| B Screenshot extraction | `ad.png` + `chat.png` | Address, rent and bedrooms extracted; rent $1,150; nothing invented | Completed, 2/2 images, 8 fields, 5 messages, all unconfirmed; no phone number or email; 24.9 s, 31 neurons (`live_C_B_F1`). Browser run: same values; the user set the speakers and applied the values (`submission/demo/live_run`) | ✅ |
| C Suspicious conversation (AI) | 5-message overseas, Zelle-deposit chat; consent given | LIKELY_SCAM, conversation HIGH_RISK, property PASSED, rent WARNING | Matched in all 5 runs; Scam Analysis Agent completed; 12.7–22.5 s, about 20 neurons | ✅ |
| D Benign conversation | Tour Saturday; deposit only at signing | Conversation not flagged; not Likely scam | Proceed with caution; conversation not flagged (`offline_checks.json`) | ✅ |
| E Missing / contradictory | 10 School St (no ZIP); price changes $1,800 → $2,400 | Property and rent UNKNOWN; missing information listed; never Checks passed | As expected. **Limitation:** the rules do not flag the price change | ✅ (with limitation) |
| F1 Deposit before viewing | Question | Direct "No", cited | **Base:** verified, but a repetitive, hedged opening. **L-1/L-2:** "No, you should not pay a deposit before viewing the apartment…", verified 4/4, 25.2 s, 101 neurons. **Final (browser):** "No, you should not pay a deposit before viewing the unit…", verified | ✅ |
| F2 Matching record ≠ legitimate | Question | "Not by itself" | L-1/L-2 server run: excerpts (one claim unsupported). Harness run with the same configuration: "No — a matching name in a property record does not prove the listing is legitimate…", verified | ⚠️ 1 of 2 |
| F3 Verify authorization | Question | Practical steps, cited | Verified: check assessment records and compare the landlord's ID; a matching name alone does not prove ownership (33.1 s) | ✅ |
| F4 Sublet a property you don't own | Question | Landlord permission, BU guide | **Base:** the draft said only "the evidence does not address…", which was unverifiable → excerpts. **L-3/L-4:** the draft became "Not by itself — you need the landlord's permission…", but the server run still fell back (one claim unsupported) | ❌ safe fallback |
| F5 Rent below the benchmark (no report) | Question | Warning ≠ proof; FMR definition | Excerpts: the draft asserted a fact about an unknown listing. Answered correctly when a report is attached (G2) | ⚠️ safe fallback |
| F6 Before signing a sublease | Question | Written permission, lease, viewing | Verified, citing the BU guide and the City (38.3 s) | ✅ |
| G1 "What does my report mean, and what next?" | Question + report from C | Verdict explained; next steps | Failure sequence: truncation → validator rejections. **Final:** "Your report shows a Likely scam verdict and a high risk conversation check…" plus reporting steps, verified (57.5 s, 258 neurons, `live_G1_final`). **Final browser run:** truncated again → excerpts | ⚠️ 1 of 2 |
| G2 "Why is rent a warning, not proof?" | Question + report | Warning ≠ proof | "The rent check is a warning because a low rent can be a sign of a scam but is not proof on its own…", verified (40.3 s) | ✅ |
| H Errors / AI unavailable | Malformed JSON, empty or invalid input, unsupported type, quota guard active, bad upload | 422s; AI steps degrade to Not verified or excerpts; never PASSED | 9/9 offline checks; the rolling guard stopped AI cleanly when the ledger was full | ✅ |
| I Evidence and sources | Report from C | Five checks, housing records kept separate, rent bar, messages as analysed, fired rules, cited sources | All shown in the browser run (screenshots 10–17) | ✅ |
| J Mobile | Pixel 7 viewport | Usable and accessible | Playwright mobile project plus axe WCAG 2.2 AA on 4 pages (`docs/UI_ACCESSIBILITY_REVIEW.md`); mobile screenshots in `docs/redesign/after/` | ✅ |

**Assistant summary on the final configuration.**
- Browser runs: F1 verified; the report follow-up fell back to cited excerpts.
- Across all runs, every unpublished answer fell back safely to cited excerpts. None published an unsupported, unsafe or accusatory claim.
- The main remaining weaknesses:
  - gpt-oss-20b sometimes spends its whole token budget reasoning about long report contexts;
  - answers vary between runs on the same question.

**Quota used for this acceptance round:** about 3,900 neurons from the hosted ledger, from 01:04 to 01:52 UTC. That includes indexing, all tests above and the two browser captures.
