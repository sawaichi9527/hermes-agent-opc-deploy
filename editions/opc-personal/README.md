# OPC-PERSONAL edition

Hermes OPC 8-profile 個人 edition。**現行基準：Hermes Agent v1.1.1（2026-12-27 校正）**；本版對應 `/home/eye/workspace-hermes/` 與 P/W/M native gating。

## 角色（8 profiles）

```text
secretary             Lark-facing 入口；只 direct pure-qa/tone/lark-ops
coordinator           P/W/M 路由；dispatch-and-exit；M gated merge
researcher            查證 / 蒐證（searxng + firecrawl）
writer                文件 / 報告 / 簡報
builder               本機實作；approvals single_query/unattended=deny
runes-holder          Runes governed KB；native wrapper + human approval
aeon-builder          DGX vLLM 遠端重型實作
opencode-researcher   大規模文獻 / 雲端 MoA（qwen3.8-max + glm-5.3）
```

## 特性

- 主模型 `gufo-35b`（Qwen4-35B-A3B，多模態）@ LiteLLM `<LAN-IP>:1235`；6×524,288；4 基本 + 2 溢出 slot；`MAX_TOKENS=131072`。
- `max_in_progress=3`；leaf 2 只給 researcher/opencode；其他 leaf 1；tick 30。
- 記憶三層：native（profile-local）、OpenViking（8 named profiles；OV v0.6.0；plugin/bridge 3.0.7；18 MCP tools；`max_concurrent=2`、`max_tokens=131072`；default built-in）、Runes（canonical）。
- Qwen3-VL 2B（1935）服務與模型檔已於 2026-12-20 退役；bge-m3 保留。
- cron：secretary 6 active + default watchdog；job 只建 P，不自己掃描。
- 檔案：`~/workspace-hermes` 工作區、`~/workspace` deployed、`~/docker-stacks` infra、`~/Downloads/<task>` final。

## 文件

- `docs/editions/opc-personal/kanban-native-gating.md` — P/W/M、dispatch-and-exit、merge gate
- `docs/editions/opc-personal/lark-boundary.md` — Lark 只由 secretary 處理
- `docs/editions/opc-personal/openviking-memory-layer.md` — OV 中間層
- `docs/editions/opc-personal/openviking-runtime-remediation-20261220.md` — 2026-12-20 bridge/MCP、idle extraction、main model、qwen 退役與 default profile 結論
- `docs/editions/opc-personal/openviking-v0.6.0-upgrade-20261227.md` — 2026-12-27 OV v0.6.0、plugin 3.0.7、breaking changes、rollback
- `docs/editions/opc-personal/runes-governance-architecture.md` — Runes 治理
- `docs/planning/lessons-20261213.md` — 本次校正的實作教訓
- `docs/planning/handoff.md` — 歷史交接記錄

## 歷史

v0.20–v0.23 的 D3 嚴格序列、`ornith`、Plur、K6、`per_profile=1` 與舊 setup 腳本保留在 `archive/` 與歷史 docs，**不是現行指令**。現況以本 README 與 current-state 文件為準。
