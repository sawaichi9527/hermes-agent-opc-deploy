# OpenViking runtime remediation（2026-12-20，Hermes Agent v1.0.7）

> **2026-12-27 已被 v0.6.0 升級取代**；最新狀態見 [`openviking-v0.6.0-upgrade-20261227.md`](openviking-v0.6.0-upgrade-20261227.md)。本頁保留 2026-12-20 修復與 3.0.2/28 tools 歷史。

**Scope:** 8 named profiles；OpenViking v0.5.9；Hermes plugin 3.0.2；VLM `gufo-35b`；default profile remains built-in.
**Related:** [`openviking-memory-layer.md`](openviking-memory-layer.md)、[`skill-inventory-20261220.md`](skill-inventory-20261220.md)。

## 1. Symptom

After the Hermes plugin upgrade to 3.0.2, named profiles had OpenViking configured and `hermes memory status` reported `available`, but automatic context was off:

- missing `@openviking/hermes-plugin@3.0.2` Node bridge;
- missing `mcp_servers.openviking`;
- memory provider registered 0 tools;
- logs: `OpenViking automatic context is off` and `OpenViking tools are not connected`.

Separately, qwen3vl-2b memory extraction produced five `memory operations parse failed` events in about ten minutes.

## 2. Fix applied

- Installed the Node bridge into all 8 named profile plugin dirs.
- Added `mcp_servers.openviking` (HTTP `127.0.0.1:1933/mcp`, `trust: full`, account/user/actor headers, API-key placeholders).
- Preserved `OPENVIKING_AGENT=<profile>` and `OPENVIKING_RECALL_SCOPE=shared`.
- Did **not** rerun `hermes memory setup`: the wizard can remove the per-profile `OPENVIKING_AGENT` and reset recall scope.
- `ov.conf` is JSON; `memory.session_auto_commit.enabled=true`; idle scheduler runs at 600s.
- Switched `vlm` to `gufo-35b` (Qwen4-35B-A3B, multimodal) at `<LAN-IP>:1235/v1`; no separate extraction model exists in v0.5.9.
- Set `vlm.max_concurrent=2`, `max_tokens=131072`, `temperature=0.1`, `timeout=600`, `max_retries=2`, `extra_request_body.top_k=20`; `thinking` effectively false; `reasoning_effort`/`top_p` unset.
- Retired the local `llama-vk-qwen3vl2b` service (1935) and removed its model files; `llama-vk-m3` (bge-m3, 1934) remains.

## 3. Why these parameters

- Local `gufo-35b` slots are 4 primary + 2 overflow, each 512K context / 128K output. OV is background work; `max_concurrent=2` preserves 2 primary slots for agents and the 2 overflow slots for bursts.
- OpenViking issue [#2751](https://github.com/volcengine/OpenViking/issues/2751) / PR [#2755](https://github.com/volcengine/OpenViking/pull/2755): unset `max_tokens=32768` is a fallback/floor; explicit values are honored. 131072 matches this model's output cap and removes truncation risk for large memory rewrites.
- `temperature`/`top_k` affect sampling, not compute; load is governed by `max_concurrent`, actual generated tokens, and idle extraction.
- Default profile research: profiles are independent; the gateway serves default + named; named-profile compression uses each profile's own main model. Default is not a shared compression backend; it remains built-in. Add OV only if default/CLI becomes a real task entry point.

## 4. Verification

- 8/8 named profiles: `mcp test openviking` connects; 28 tools each.
- Memory provider: `openviking`, `available` for all 8.
- After the main-model switch: 0 new `memory operations parse failed`; 10 sessions and 114 memory operations; OpenViking API total 133 memories.
- Default remains built-in; qwen3vl-2b port 1935 closed; m3 healthy.
- Backups: `~/.hermes/backups/openviking-runtime-fix-20261220/`; qwen retirement backup `~/.backups/qwen3vl-retire-20261220/`.

## 5. Operational lesson

`hermes memory status` only reports provider availability. For external memory providers, verify **MCP tools, server logs, and actual memory results**. A plugin upgrade may require new bridge/MCP wiring even when the plugin version and provider state look healthy. Prefer targeted bridge/MCP repair over rerunning a setup wizard that can overwrite profile-specific env overrides.
