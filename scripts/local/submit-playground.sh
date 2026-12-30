#!/usr/bin/env bash
# Sign and push a local-model playground branch for GitHub Actions evaluation.
# Usage: EVAL_SIGNING_KEY=... ./scripts/local/submit-playground.sh <model-name> <specs> [remote]

set -euo pipefail

MODEL_NAME="${1:?usage: submit-playground.sh <model-name> <specs> [remote]}"
SPECS="${2:?usage: submit-playground.sh <model-name> <specs> [remote]}"
REMOTE="${3:-origin}"

: "${EVAL_SIGNING_KEY:?set EVAL_SIGNING_KEY to the repository secret}"

slug="$(printf '%s-%s' "$MODEL_NAME" "$SPECS" | tr '[:space:]' '-')"
branch="playground/$slug"

git rev-parse --verify HEAD >/dev/null
if ! git show-ref --verify --quiet "refs/heads/$branch"; then
    git checkout -b "$branch"
else
    git checkout "$branch"
fi

sha="$(git rev-parse HEAD)"
hmac="$(printf '%s' "$sha" | openssl dgst -sha256 -hmac "$EVAL_SIGNING_KEY" -binary | od -An -tx1 | tr -d ' \n')"
generated_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

cat > .eval-attestation.json <<EOF
{"commit_sha": "$sha", "hmac": "$hmac", "generated_at": "$generated_at"}
EOF

git add .eval-attestation.json
if ! git diff --cached --quiet; then
    git commit -m "Attest playground branch $branch for evaluation"
fi

git push -u "$REMOTE" "$branch"
echo "Pushed $branch (commit $sha)."
echo "Actions will create eval/$slug and open a PR with the evaluation report."
