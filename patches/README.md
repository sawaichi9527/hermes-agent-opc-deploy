# Local Hermes patches

## firecrawl-v2-provider.patch

**Base:** Hermes Agent v1.0.3 (`0d1146454c`), `plugins/web/firecrawl/provider.py`.
**Current validation (2026-12-27):** applied on Hermes Agent v1.1.1 (`4f19896848cf`) after update; reverse check passes. Stash `aec57604…` retained; `web_extract` one-shot smoke passed.

**Purpose:** self-hosted Firecrawl v2 compatibility. The bundled SDK sends v1-era `storeInCache` / `maxAge` keys, which v2 rejects with HTTP 400. The patch uses a minimal REST client for self-hosted `api_url` and preserves API-key auth; keyless cloud mode remains unchanged.

### Smoke integration

`hermes-upgrade-verify` runs this script as quick-check step 8 and as Web Stack smoke step 0. Its expected result is `already applied` or `applied`; `CONFLICT` must be reviewed before any gateway restart.

### Apply / check

One-command post-update check/reapply:

```bash
/home/eye/workspace-hermes/repo-projects/github/hermes-agent-opc-deploy/patches/apply-local-patches.sh
```

Outputs: `already applied`, `applied`, or `CONFLICT` (review upstream before forcing). The script never force-applies a patch that no longer matches.

Manual:

Run from the Hermes checkout:

```bash
cd /home/eye/.hermes/hermes-agent
PATCH=/home/eye/workspace-hermes/repo-projects/github/hermes-agent-opc-deploy/patches/firecrawl-v2-provider.patch

# already applied?
git apply --reverse --check "$PATCH"

# apply only if needed
git apply --check "$PATCH" && git apply "$PATCH"
```

If `--reverse --check` fails and `--check` also fails, the upstream provider changed; replay manually against the new file. Do not force-apply over a conflict.

### After applying

Restart the gateway (requires owner approval) and run the `web_extract` smoke test from `hermes-upgrade-verify`. A direct Firecrawl `/v2/scrape` curl passing is not sufficient; the agent tool path must pass.

### Rollback

```bash
git -C /home/eye/.hermes/hermes-agent checkout -- plugins/web/firecrawl/provider.py
```

The pre-patch backup is also retained at:

```text
/home/eye/.hermes/backups/local-web-20261213/firecrawl-provider.py
```
