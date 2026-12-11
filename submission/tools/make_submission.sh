#!/bin/sh
# Build (1) the sanitized source archive used by the Colab notebook (no GitHub access needed) and
# (2) the submission candidate ZIP. Run from the repository root:  sh submission/tools/make_submission.sh
# The source archive is cut from a COMMIT (git archive), so untracked files (.env, .env.deploy, caches, node_modules,
# virtual environments) can never be included. Large screenshots, review bundles and the submission folder are left out.
set -eu
REV="${1:-HEAD}"
OUT=submission/source
mkdir -p "$OUT"
rm -f "$OUT/SubletShield-source.zip" submission/SubletShield_Submission.zip
git archive --format=zip --prefix=SubletShield/ -o "$OUT/SubletShield-source.zip" "$REV" -- . \
  ':(exclude)docs/screenshots' ':(exclude)docs/review' ':(exclude)submission' ':(exclude)frontend/public'
echo "source archive: $OUT/SubletShield-source.zip ($(git rev-parse --short "$REV"))"

# Links: real values only; otherwise an explicit PENDING marker (never a fabricated URL).
[ -f submission/Demo_Link.txt ] || echo "https://subletshield.pages.dev" > submission/Demo_Link.txt
[ -f submission/Colab_Link.txt ] || echo "PENDING: upload notebook/SubletShield_Demo.ipynb to Colab and paste the share link here" > submission/Colab_Link.txt
[ -f submission/Recorded_Presentation_Link.txt ] || echo "PENDING: record using slides/presentation_script.md and paste the unlisted link here" > submission/Recorded_Presentation_Link.txt

cd submission
zip -q -r SubletShield_Submission.zip \
  README.md SubletShield_Report.pdf SubletShield_Presentation.pptx SubletShield_Presentation.pdf \
  Demo_Link.txt Colab_Link.txt Recorded_Presentation_Link.txt \
  notebook/SubletShield_Demo.ipynb notebook/SubletShield_Demo_executed_offline.ipynb \
  report/SubletShield_Report.md slides/SubletShield_Slides.md slides/presentation_script.md \
  architecture evaluation source/SubletShield-source.zip
echo "submission candidate: submission/SubletShield_Submission.zip"
unzip -l SubletShield_Submission.zip | tail -1
