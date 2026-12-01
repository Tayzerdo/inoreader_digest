#!/usr/bin/env bash
# Upload every non-empty value in your private secrets file to GitHub Actions secrets.
# Requires the GitHub CLI (brew install gh && gh auth login).
# Usage: scripts/push_github_secrets.sh <github-user>/<repo>
set -euo pipefail

REPO="${1:?Usage: $0 <github-user>/<repo>}"
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SIBLING="$PROJECT_DIR/../info/Inoreader/secrets.env"
if [ -n "${INOREADER_DIGEST_SECRETS_FILE:-}" ]; then FILE="$INOREADER_DIGEST_SECRETS_FILE"
elif [ -f "$SIBLING" ]; then FILE="$SIBLING"
else FILE="$HOME/.config/inoreader_digest/secrets.env"; fi

[ -f "$FILE" ] || { echo "No secrets file at $FILE. Run: python scripts/setup_secrets.py"; exit 1; }

TMP="$(mktemp)"; trap 'rm -f "$TMP"' EXIT
grep -E '^[A-Z_]+=.+' "$FILE" > "$TMP" || true
gh secret set --repo "$REPO" --env-file "$TMP"
echo "Uploaded: $(cut -d= -f1 "$TMP" | tr '\n' ' ')"
