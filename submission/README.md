# SubletShield: final submission package (candidate, 2026-12-11)

Author: **Parth Saraykar**. This directory holds the academic deliverables, kept separate from the engineering content.
Every number is copied from a repository file and cited; links that do not exist yet are marked **PENDING** (never
invented). Results come from small, synthetic, designer-authored datasets and are **not** real-world accuracy.

## Required final structure (the submitted ZIP)

```
SubletShield_Submission/
├── SubletShield_Demo.ipynb             # executable notebook (from notebook/)
├── Colab_Link.txt                      # PLACEHOLDER: shared Colab URL (owner)
├── SubletShield_Report.pdf             # 3–5 page report (converted from report/SubletShield_Report.md)
├── SubletShield_Presentation.pptx/.pdf # 10 slides (exported from slides/SubletShield_Slides.md)
├── Demo_Link.txt                       # PLACEHOLDER: public demo URL (owner; blocked until deployment is authorized)
├── Recorded_Presentation_Link.txt      # PLACEHOLDER: video URL, ≤ 10 min (owner records it)
├── architecture/                       # diagrams.md (Mermaid) + rendered PNG/SVG exports
├── evaluation/                         # evidence_tables.md + copies of the result JSON files
└── source/                             # SubletShield_source.zip produced with git archive (see below)
```

## What exists now and what the owner must do

| Item | Draft in this directory | Status | Owner action |
|---|---|---|---|
| `SubletShield_Demo.ipynb` | `notebook/SubletShield_Demo.ipynb` | Ready. The offline cells were executed locally (see below); the real-inference cells were **not** run | Set `REPO_URL` in the setup cell, open it in Colab, add the two Colab Secrets, run once with `RUN_REAL = True` |
| `Colab_Link.txt` | `Colab_Link.txt` | **PENDING (owner)** | Upload `notebook/SubletShield_Demo.ipynb` to Colab and share it as "anyone with the link can view"; readers upload `source/SubletShield-source.zip` to Colab's file panel (no GitHub access needed); paste the URL |
| `SubletShield_Report.pdf` | `report/SubletShield_Report.md` | Draft, about 2,300 words of prose plus 5 tables | Fill in the author name and demo URL; convert, e.g. `pandoc report/SubletShield_Report.md -o SubletShield_Report.pdf` (needs a PDF engine), then check that it is 3–5 pages |
| `SubletShield_Presentation.pptx/.pdf` | `slides/SubletShield_Slides.md` (Marp, 10 slides, speaker notes as HTML comments) | Draft | Fill in the name; export, e.g. `npx @marp-team/marp-cli slides/SubletShield_Slides.md --pptx` (or `--pdf`) |
| `Demo_Link.txt` | `Demo_Link.txt` | **Done:** https://subletshield.pages.dev (free tier; public AI off until the release gates pass) | none |
| `Recorded_Presentation_Link.txt` | `slides/presentation_script.md` (script, ≤ 10 min, with timings and the live demo) | **PENDING (owner)** | Record it, upload as unlisted, paste the URL |
| `architecture/` | `architecture/diagrams.md` (3 Mermaid diagrams) | Draft | Optionally render to PNG/SVG (e.g. `npx @mermaid-js/mermaid-cli -i diagrams.md`) |
| `evaluation/` | `evaluation/evidence_tables.md` | Draft | Copy `evaluation/product_eval_v1/results/*.json`, `evaluation/validator_v2/results/*.json` and `evaluation/product_eval_v1/RESULTS.md` next to it |
| `source/` | none | To be produced | Run the `git archive` command below |

**Status (2026-12-11).**
- **Author:** Parth Saraykar.
- **Report:** final, 5 pages.
- **Slides:** 10, with PPTX and PDF validated.
- **Notebook:** executed 15/15 code cells from the sanitized source archive in a clean Python 3.12 environment (`notebook/SubletShield_Demo_executed_offline.ipynb`).
- **Source archive:** `source/SubletShield-source.zip`, built with `sh submission/tools/make_submission.sh` from a commit. It contains no secrets or env files. Owner names in recorded public data are redacted, and the recordings are labelled as replay fixtures, not live data.
- **Submission candidate:** `SubletShield_Submission.zip`.
- **Genuinely outstanding:** the Colab link and the recording link (files marked PENDING).

## How `source/` is produced (from git, excluding secrets)

`git archive` packages **committed, tracked files only**. Git-ignored files are excluded automatically, including:
- `backend/.env` and `backend/.env.bak-*`;
- `data/raw/`, which holds the HUD workbook;
- `data/knowledge/cache/`, the third-party City of Boston text;
- virtual environments, `node_modules` and the review-bundle ZIPs.

```bash
cd /path/to/SubletShield
git status --short                     # 1. commit (or deliberately leave out) any work in progress first
git ls-files | grep -iE '(^|/)\.env' # 2. expect only .env.example (tracked template; confirm it holds no real values)
mkdir -p submission_build/source
git archive --format=zip --prefix=SubletShield/ -o submission_build/source/SubletShield_source.zip HEAD \
  ':(exclude)submission'               # the submission drafts are packaged separately
unzip -l submission_build/source/SubletShield_source.zip | grep -iE '\.env|secret' # 3. expect only .env.example
```

**Notes:**
- **Uncommitted changes are left out.** `git archive` uses `HEAD`, so uncommitted working-tree changes are **not**
  included. While these drafts were written, other release fixes were in progress as uncommitted working-tree changes (backend and
  frontend). Commit them, or
  deliberately leave them out, before archiving.
- **Secret scan:** `docs/MASTER_PROGRESS_REPORT.md` M38 records 0 hits for the real secret values in tracked files and the
  full git history. Re-run your own scan before submitting.

## Notebook execution record (drafting run, 2026-12-10)

**How it was run:**
- **Machine and code:** locally, Python 3.12 (`uv run`), from `backend/`, against the working tree.
- **Settings:** `SUBLETSHIELD_IGNORE_DOTENV=1` and `SUBLETSHIELD_BOSTON_DATA_ENABLED=false`, with no network and no
  credentials.
- **Execution:** the cells were executed one after another in one namespace and one event loop, the way IPython runs
  top-level `await`.

**Executed, with no errors:**
- **Environment cell.**
- **§4 Investigation:** `high_risk_payment_scam` gave `mode=FIXTURE`, `LIKELY_SCAM`, rules LS-1, LS-2, LS-3 and CA-1 to
  CA-4, and a 14-node trace.
- **§5 Risk engine:** the rules table, and verdicts for all 8 demonstration scenarios.
- **§6 Validator V2 with MockVerifier:**
  - V1 accepted all 5 bypasses; V2 rejected all 5.
  - The grounded answer was VERIFIED, 3/3 claims.
  - An invented $5,000 was rejected with NUMERIC_UNSUPPORTED.
- **§7 Assistant without consent:** EXCERPTS_ONLY, with the deterministic router.
- **§9 Evaluation tables:** loaded from the JSON files.

**Executed in their no-credential branch only** (they print "Skipped"): the §8 real-inference cells. Their configuration path
was checked separately with a mocked HTTP transport: settings parse, AI reports as configured, and the Supervisor call
reaches the gpt-oss-20b endpoint.

**Not executed:** the clone and install cells, which need network access. **No real Workers AI call was made.**
