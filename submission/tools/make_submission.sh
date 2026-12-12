#!/bin/sh
# Build (1) the sanitized source archive (used by the Colab notebook; no GitHub access needed) and
# (2) SubletShield_Final_Submission.zip. Run from the repository root:  sh submission/tools/make_submission.sh
# The source archive is cut from a COMMIT (git archive), so untracked files (.env, .env.deploy, caches, node_modules,
# virtual environments) can never be included. Large screenshots, review bundles and the submission folder are left out.
set -eu
REV="${1:-HEAD}"
OUT=submission/source
mkdir -p "$OUT"
rm -f "$OUT/SubletShield-source.zip"
git archive --format=zip --prefix=SubletShield/ -o "$OUT/SubletShield-source.zip" "$REV" -- . \
  ':(exclude)docs/screenshots' ':(exclude)docs/review' ':(exclude)docs/redesign' ':(exclude)submission' ':(exclude)frontend/public'
echo "source archive: $OUT/SubletShield-source.zip ($(git rev-parse --short "$REV"))"

# Links: real values only; otherwise an explicit PENDING marker (never a fabricated URL).
for f in Demo_Link.txt Colab_Link.txt Recorded_Presentation_Link.txt; do
  [ -f "submission/$f" ] || { echo "missing submission/$f" >&2; exit 1; }
done

STAGE=$(mktemp -d)/SubletShield_Final_Submission
mkdir -p "$STAGE/evidence/results" "$STAGE/evidence/architecture" "$STAGE/evidence/docs"
cp submission/README.md submission/SubletShield_Report.pdf submission/SubletShield_Presentation.pptx \
   submission/SubletShield_Presentation.pdf submission/Colab_Link.txt submission/Demo_Link.txt \
   submission/Recorded_Presentation_Link.txt "$STAGE/"
cp submission/notebook/SubletShield_Demo.ipynb "$STAGE/SubletShield_Demo.ipynb"
# Recorded presentation (slides + demo, all three presenters), if present. Kept out of git (size).
[ -f submission/SubletShield_Presentation_Recording.mp4 ] && cp submission/SubletShield_Presentation_Recording.mp4 "$STAGE/"
cp submission/notebook/SubletShield_Demo_executed_offline.ipynb "$STAGE/evidence/"
# Sanitized_Source_Code.zip IS the git-archive source zip (upload it to Colab's /content as-is).
cp "$OUT/SubletShield-source.zip" "$STAGE/Sanitized_Source_Code.zip"
cp submission/report/SubletShield_Report.md "$STAGE/evidence/"
cp submission/slides/presentation_script_3_presenters.md "$STAGE/evidence/presentation_script.md"
cp -R submission/architecture/. "$STAGE/evidence/architecture/"
cp submission/evaluation/evidence_tables.md "$STAGE/evidence/"
cp docs/OWNER_TESTING_GUIDE.md docs/RECORDING_GUIDE.md docs/QUOTA_INVESTIGATION.md "$STAGE/evidence/docs/"
cp evaluation/local_validation/RESULTS.md "$STAGE/evidence/local_acceptance_RESULTS.md"
# Recorded product demonstration (real runs): videos, key screenshots, sanitized API responses, run timelines.
mkdir -p "$STAGE/demo"
cp -R submission/demo/README.md submission/demo/video submission/demo/key_screenshots submission/demo/tools "$STAGE/demo/"
for r in live_run live_assistant_run; do mkdir -p "$STAGE/demo/$r" && cp -R "submission/demo/$r/api" "submission/demo/$r/run.json" "$STAGE/demo/$r/"; done
for d in validator_v2 product_eval_v1 production_smoke local_validation; do
  [ -d "evaluation/$d/results" ] && mkdir -p "$STAGE/evidence/results/$d" && cp evaluation/$d/results/*.json "$STAGE/evidence/results/$d/"
done

# Secret guard: refuse to package env files or credential-looking strings.
if (cd "$STAGE" && find . -name '.env*' | grep -q .); then echo "env file in stage" >&2; exit 1; fi
if grep -rIlE '(CLOUDFLARE_API_TOKEN|SUPABASE_SERVICE_ROLE_KEY|TURNSTILE_SECRET)[[:space:]]*=[[:space:]]*[A-Za-z0-9_-]{12,}' "$STAGE"; then
  echo "credential-looking assignment in stage" >&2; exit 1; fi

rm -f submission/SubletShield_Final_Submission.zip submission/SubletShield_Submission.zip
(cd "$(dirname "$STAGE")" && zip -q -r "$OLDPWD/submission/SubletShield_Final_Submission.zip" SubletShield_Final_Submission)
echo "final package: submission/SubletShield_Final_Submission.zip"
unzip -l submission/SubletShield_Final_Submission.zip | tail -1
