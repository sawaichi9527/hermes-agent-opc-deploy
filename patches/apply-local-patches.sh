#!/usr/bin/env bash
# Check/reapply local Hermes patches after `hermes update`.
set -euo pipefail
REPO="${HERMES_AGENT_REPO:-/home/eye/.hermes/hermes-agent}"
PATCH="${1:-/home/eye/workspace-hermes/repo-projects/github/hermes-agent-opc-deploy/patches/firecrawl-v2-provider.patch}"
cd "$REPO"

if git apply --reverse --check "$PATCH" 2>/dev/null; then
    echo "firecrawl-v2-provider: already applied"
    exit 0
fi
if git apply --check "$PATCH" 2>/dev/null; then
    git apply "$PATCH"
    echo "firecrawl-v2-provider: applied (restart gateway to load)"
    exit 0
fi
echo "firecrawl-v2-provider: CONFLICT — upstream changed; review patch before applying" >&2
exit 2
