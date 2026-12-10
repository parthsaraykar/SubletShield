#!/usr/bin/env bash
# Build the sanitized Phase 1 review bundle (folder + ZIP) with a SHA-256 manifest.
# Copies only git-tracked files (so .env*, node_modules, .venv, caches, build output and model weights — all
# git-ignored — can never be included), then runs a secret-pattern scan over the bundle.
# Usage: scripts/make_review_bundle.sh [phase_NN]   (default phase_01)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PHASE="${1:-phase_01}"
NN="${PHASE#phase_}"
OUT="$ROOT/docs/review/${PHASE}_bundle"
ZIP="$ROOT/docs/review/SubletShield_${PHASE}_review_bundle.zip"
cd "$ROOT"

case "$OUT" in "$ROOT"/docs/review/phase_*_bundle) ;; *) echo "refusing to use unexpected output path $OUT" >&2; exit 1;; esac
rm -rf "$OUT" "$ZIP"
mkdir -p "$OUT"

# 1. tracked files only, excluding prior bundle artifacts
git ls-files -z | while IFS= read -r -d '' f; do
  case "$f" in docs/review/phase_*_bundle/*|*.zip) continue;; esac
  mkdir -p "$OUT/$(dirname "$f")"
  cp -p "$f" "$OUT/$f"
done

# 2. forbidden content checks
if find "$OUT" \( -name '.env' -o -name '.env.*' ! -name '.env.example' -o -name node_modules -o -name .venv \
     -o -name '__pycache__' -o -name '*.gguf' -o -name '*.safetensors' -o -name '*.pem' \) | grep -q .; then
  echo "forbidden files present in bundle" >&2; exit 1
fi
if grep -rIlE '(sk_live_[0-9a-zA-Z]{10,}|eyJhbGciOi[0-9A-Za-z_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|SUPABASE_SERVICE_ROLE_KEY=[^[:space:]]+|CLOUDFLARE_API_TOKEN=[^[:space:]]+|accounts/[0-9a-f]{32})' \
     --exclude=make_review_bundle.sh "$OUT"; then  # the scanner's own patterns would self-match
  echo "possible secret found in bundle (see files above)" >&2; exit 1
fi

# 2b. database URLs with embedded passwords (only the documented dummy test passwords are allowed)
if grep -rIhoE 'postgres(ql)?://[^:/[:space:]]+:[^@/[:space:]]+@' --exclude=make_review_bundle.sh "$OUT" \
     | grep -vE '://[^:]+:(pw|x|pass|p%2Fw%2B)@$' | grep -q .; then
  echo "database URL with a non-dummy password found in bundle" >&2; exit 1
fi

# 3. manifest
{
  echo "# SubletShield ${PHASE} review bundle — manifest"
  echo
  echo "Generated: $(date -u +%Y-%m-%dT%H:%M:%SZ)  ·  git commit: $(git rev-parse --short HEAD)$(git diff --quiet && echo '' || echo ' (+ uncommitted changes)')"
  echo
  echo "Start here: docs/progress/PHASE_${NN}.md, docs/review/PHASE_${NN}_SELF_REVIEW.md, docs/MASTER_PROGRESS_REPORT.md."
  echo "Test logs: docs/review/${PHASE}_logs/. Screenshots: docs/screenshots/. Probe evidence: data/manifests/."
  echo "Recorded real API responses: data/fixtures/recorded/. Prompts: prompts/. Dev evaluation: evaluation/dev/."
  echo "Not included: third-party page text (data/knowledge/cache, git-ignored; checksums in data/knowledge/manifest_*.json)."
  echo "Excluded by construction: anything git-ignored (.env*, node_modules, .venv, caches, build output, weights)."
  echo
  echo "| Path | Bytes | SHA-256 |"
  echo "|---|---:|---|"
  (cd "$OUT" && find . -type f ! -name MANIFEST.md | sed 's|^\./||' | LC_ALL=C sort | while IFS= read -r f; do
     printf '| %s | %s | %s |\n' "$f" "$(wc -c < "$f" | tr -d ' ')" "$(shasum -a 256 "$f" | cut -d' ' -f1)"
   done)
} > "$OUT/MANIFEST.md"

# 4. zip
(cd "$(dirname "$OUT")" && zip -qr "$ZIP" "$(basename "$OUT")")
echo "bundle: $OUT ($(find "$OUT" -type f | wc -l | tr -d ' ') files)"
echo "zip:    $ZIP ($(du -h "$ZIP" | cut -f1))"
