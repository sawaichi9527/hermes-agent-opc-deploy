#!/usr/bin/env bash
# Check/reapply local Hermes patches after `hermes update`.
set -euo pipefail
REPO="${HERMES_AGENT_REPO:-/home/eye/.hermes/hermes-agent}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCHES=(
  "$DIR/firecrawl-v2-provider.patch"
  "$DIR/silent-guard-internal-wake-20261227.patch"
)
if [ "$#" -gt 0 ]; then
  PATCHES=("$@")
fi
cd "$REPO"
status=0
for PATCH in "${PATCHES[@]}"; do
  name="$(basename "$PATCH" .patch)"
  if git apply --reverse --check "$PATCH" 2>/dev/null; then
    echo "$name: already applied"
  elif git apply --check "$PATCH" 2>/dev/null; then
    git apply "$PATCH"
    echo "$name: applied (restart gateway to load)"
  else
    echo "$name: CONFLICT — upstream changed; review patch before applying" >&2
    status=2
  fi
done
exit "$status"
