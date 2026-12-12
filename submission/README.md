# SubletShield: Check Before You Rent (final submission)

**Group 4 project submission** · Parth Saraykar, Samruddhi Bansod, Rutuja Jadhav

Applied Generative AI (IE5374), Professor Mohammad Dehghani.

SubletShield screens a rental listing before a student sends money. You give it whatever you have: the address, rent,
screenshots and landlord messages. It checks property records, landlord authorization, rent, photos and the
conversation, and a deterministic rule set gives a transparent verdict: *Checks passed*, *Proceed with caution* or
*Likely scam*. A multi-agent assistant answers rental questions from cited, authoritative sources.

The agents run on Cloudflare Workers AI's free tier:
- **gpt-oss-20b** acts as Supervisor, drafter and reviser;
- **Gemma 4** handles vision extraction, scam analysis and verification;
- **Validator V2** runs on every answer.

**Source code:** https://github.com/parthsaraykar/SubletShield (public repository; the package also includes `Sanitized_Source_Code.zip`).

## Package contents
| File | What it is |
|---|---|
| `SubletShield_Report.pdf` | 5-page report: problem, solution, process, design decisions, results, limitations, screenshots |
| `SubletShield_Presentation.pptx` / `.pdf` | 12 slides with speaker notes; the recorded demo video is embedded on slide 4 (the PDF shows its poster frame); includes Contributions and AI disclosure |
| `SubletShield_Demo.ipynb` | Colab notebook that runs the project's own code; offline and live sections are marked |
| `Sanitized_Source_Code.zip` | Source code cut from a git commit; no secrets, env files or private data |
| `SubletShield_Presentation_Recording.mp4` | Recorded presentation (9:53): all three presenters, slides, recorded demo, architecture and main insight |
| `Colab_Link.txt`, `Demo_Link.txt`, `Recorded_Presentation_Link.txt` | Where to find the notebook, the public site and repository, and the recording |
| `demo/` | Recorded product demonstration from real runs on 2026-12-12: 4:36 walkthrough video and a 2:18 double-speed version, key screenshots, sanitized API responses and model/agent traces (see `demo/README.md`) |
| `evidence/` | Executed offline notebook, report source, recording script and guide, diagrams, result JSON files, quota investigation |

## Running the notebook (Colab)
1. Open `SubletShield_Demo.ipynb` in Colab.
2. Upload `Sanitized_Source_Code.zip` to the file panel (`/content`).
3. Run all cells.

Sections 4–7 and 9 are **offline**: there are no model calls, and anything that looks like model output is a labelled
fixture or mock. Section 8 makes **live** calls only if you set `RUN_REAL = True` and add your own free Workers AI
credentials as Colab Secrets.

Verified on 2026-12-11: 15/15 code cells ran offline using the archive's code
(`evidence/SubletShield_Demo_executed_offline.ipynb`).

## Run locally (the final version)
You need Python 3.12 with `uv`, and Node 24.
```bash
unzip Sanitized_Source_Code.zip && cd SubletShield
cp .env.example backend/.env           # deterministic checks work without credentials
(cd backend && uv sync && uv run uvicorn app.main:app --port 8000)
(cd frontend && npm ci && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- -p 3000)   # second terminal
```
Then open http://localhost:3000. A labelled replay of the recorded run is at http://localhost:3000/replay/.
- **Live AI** needs a free Cloudflare account and token in `backend/.env`.
- **The hosted knowledge base and quota** need a Supabase database URL.

Without these, the AI steps show *Not verified* and the assistant shows cited excerpts. That is how the app degrades
by design, not a bug.

## How to read the results honestly
- Evaluation sets are **small, synthetic and designed by the author**. These results are not real-world accuracy.
- Software tests:
  - backend: 2,622 passed and 3 skipped;
  - Playwright: 32/32, including accessibility checks.
- **Model and Validator V2 results:** see the report (§9) and `evidence/results/`.
- **Final local acceptance test (A–J):** `evidence/local_acceptance_RESULTS.md`.
- **Live inference vs recorded vs fixture:** the report and notebook label each one. Fixture output is never presented
  as real verification.
- **Known limitations:**
  - a small knowledge base;
  - a free AI allowance that can run out for about 24 hours;
  - a price change *within* a conversation is not flagged by the rules;
  - photos are not reverse-searched (the photo check stays *Not verified*);
  - not deployed with the final changes, and not load-tested.

## Contributions and AI-assistance disclosure
Group 4: Parth Saraykar, Samruddhi Bansod and Rutuja Jadhav.
All three members contributed equally to the project.
- **Parth Saraykar (project lead):** product direction, requirements, architecture and model decisions, accounts and data; presented the problem, product flow and demo.
- **Samruddhi Bansod:** presented the architecture, agents, RAG and Validator V2.
- **Rutuja Jadhav:** presented the evaluation, security and limitations.
- **Claude Code (Anthropic)** implemented the code, tests, evaluation runners and documentation under the team's direction.
- **ChatGPT (OpenAI)** independently reviewed the architecture, code, tests and methodology.
