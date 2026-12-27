# Local Hermes patches

> **每次 `hermes update` 後必做**：執行 `apply-local-patches.sh`，確認以下兩個 patch 都是 `already applied` 或 `applied`；不要 force apply `CONFLICT`。若 update 曾失敗／重試，先查 `git stash list`（patch 可能留在 stash）。Patch 後需重啟 gateway 才生效。
>
> 1. `firecrawl-v2-provider.patch` — 自架 Firecrawl v2 provider；smoke：`web_extract` 回 Example Domain。
> 2. `silent-guard-internal-wake-20261227.patch` — internal notification / kanban wake 的 owner-facing `[SILENT]` guard；smoke：三檔 gateway silence tests（36 passed baseline）。
>
> 完整升級檢查見 `docs/editions/opc-personal/post-upgrade-checklist.md` §0b 與 `hermes-upgrade-verify` skill。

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

## silent-guard-internal-wake-20261227.patch

**Base:** Hermes Agent v1.1.1 (`4f19896848cf`), `gateway/response_filters.py`, `gateway/run_turn_persistence.py`, `gateway/run_turn.py`, `gateway/reply_delivery.py`, and the silence test.
**Purpose:** owner-facing silent guard for internal notification / kanban-wake turns. M/M2 wakes reach the main secretary as `internal_notification`; a private handoff note ending with `[SILENT]` must suppress delivery (the loose autonomous-lane rule), while human turns keep exact-only silence.

**Apply / check (after `hermes update`):**

```bash
/home/eye/workspace-hermes/repo-projects/github/hermes-agent-opc-deploy/patches/apply-local-patches.sh
```

`apply-local-patches.sh` now checks both `firecrawl-v2-provider.patch` and `silent-guard-internal-wake-20261227.patch`. A matching upstream change can cause CONFLICT; review before forcing. Restart the gateway to load the guard.

**Validation:** `tests/gateway/test_gateway_silence_tokens.py`, `test_response_filters.py`, `test_completion_silence_verdict.py` → 36 passed. Backup / raw diff: `~/.backups/hermes-silent-guard-20261227/`.

**Rollback:**

```bash
git -C /home/eye/.hermes/hermes-agent checkout -- gateway/response_filters.py gateway/run_turn_persistence.py gateway/run_turn.py gateway/reply_delivery.py tests/gateway/test_gateway_silence_tokens.py
```
