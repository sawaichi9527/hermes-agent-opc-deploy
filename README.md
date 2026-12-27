# hermes-agent-opc-deploy

**現行基準：Hermes Agent v1.1.1（2026-12-27 校正）。** 本 repo 是 Freelancer 8-profile OPC 部署的藍圖、可重用修正與維運入口；它不定義新的 runtime / queue / router / daemon，Hermes Agent 仍是 runtime owner。

## 現況（current state）

| 項目 | 現值 |
|---|---|
| Hermes | v1.1.1（2026-12-27 更新；commit 4f19896848cf，stable） |
| Profiles | 8 個 named：secretary、coordinator、researcher、writer、builder、runes-holder、aeon-builder、opencode-researcher；default 為 built-in gateway profile |
| 主模型 | `gufo-35b` @ LiteLLM `<LAN-IP>:1235/v1`；6 sessions × 524,288；上游 `max_output=131072`（Hermes v1.1.1 不送 client output cap；legacy `agent.max_tokens` 已移除） |
| 併發 | 4 基本 slot + S5–S6 溢出；`max_in_progress=3`；leaf 2 只給 researcher/opencode；writer/builder/aeon/runes 1；tick 30 |
| 工作區 | `/home/eye/workspace-hermes/`；deployed service `~/workspace/`；Docker `~/docker-stacks/`；final `~/Downloads/<task>/` |
| Kanban | P/W/M native gating；dispatch-and-exit；M gated merge；不輪詢、不用 `kanban_link` 死鎖 |
| Cron | business cron 只在 secretary；91d 每 3h 只建 P，M 完成後由 intake 分流 FTW／Digest／Disposal；secretary active 5（91d、watchdog、max_tokens、Digest Push、3d retention）+ default watchdog |
| 記憶 | native memory（profile-local）+ OpenViking（8 named profiles；OV v0.6.0；plugin/bridge 3.0.7；18 MCP tools；`max_concurrent=2`、`max_tokens=131072`；default built-in）+ Runes（canonical，runes-holder + human approval） |
| Runes DB | `runes-memory-postgres`，PG 18.7 + pgvector 1.0.0，`127.0.0.1:5433`；embedding bge-m3 1024 |
| Docker 服務 | SearXNG `2026.12.26-34c191342`；Firecrawl build 2026-12-22 / Playwright build 2026-12-15；RabbitMQ `4.4.2-management-alpine`；llama.cpp `b13719`；OpenViking `v0.6.0`（plugin 3.0.7，2026-12-27）；llama-embed 僅 bge-m3（Qwen3-VL 2B 於 2026-12-20 退役） |
| Skills / plugins | drawio-skill 3.5.1；ppt-master v7.3.0+22；archify 3.4.0；humanizer 5.0.0（English）+ humanizer-zh-tw；mobile connector 2.0.4（disabled）；OpenViking Hermes plugin 3.0.7（manual；catalog 仍 pin 3.0.2）；4 個退役 official optional skill 已移除；詳見 [inventory](docs/editions/opc-personal/skill-inventory-20261220.md) |

## 接手指引

1. `docs/planning/handoff.md` — 交接與歷史 session log（historical context）。
2. `docs/editions/opc-personal/architecture-overview.md` — 多 profile + kanban + OpenViking 架構總覽。
3. `docs/editions/opc-personal/gateway-multiplex.md` — default multiplexer / 9 profile gateway。
4. `docs/editions/opc-personal/session-mechanism.md` — session 生命週期。
5. `docs/editions/opc-personal/kanban-native-gating.md` — P（任務派發）/W（工作執行）/M（合併驗收）與 gated merge；routine chain 背景、價值閘門。
6. `docs/editions/opc-personal/lark-boundary.md` — Lark 只由 secretary 處理。
7. `docs/planning/lessons-20261213.md` — 2026-12-13 起實作教訓（含 2026-12-20 OV runtime、2026-12-27 update/OV pin）。
8. [`docs/editions/opc-personal/skill-inventory-20261220.md`](docs/editions/opc-personal/skill-inventory-20261220.md) — skill/plugin 現況、退役元件與替代方案。
9. [`docs/editions/opc-personal/openviking-runtime-remediation-20261220.md`](docs/editions/opc-personal/openviking-runtime-remediation-20261220.md) — 2026-12-20 OV 修復、main model 與 qwen3vl-2b 退役、default profile 結論（historical）。
10. [`docs/editions/opc-personal/openviking-v0.6.0-upgrade-20261227.md`](docs/editions/opc-personal/openviking-v0.6.0-upgrade-20261227.md) — 2026-12-27 OV v0.6.0、plugin/bridge 3.0.7、18 tools、breaking changes 與 rollback。
11. [`docs/editions/opc-personal/intel-91d-ownership-silent-guard-20261227.md`](docs/editions/opc-personal/intel-91d-ownership-silent-guard-20261227.md) — 91d M/M2 由主 secretary 處理、FTW immediate、gateway silent guard 與 19:56 handoff。
11. [`docs/editions/opc-personal/intel-91d-ftw-digest-disposal-20261227.md`](docs/editions/opc-personal/intel-91d-ftw-digest-disposal-20261227.md)（[HTML 版](docs/editions/opc-personal/intel-91d-ftw-digest-disposal-20261227.html)）— 2026-12-27 91d 情報新流程：FTW／Digest／Disposal、07:00/19:00 push、3 天 TTL、舊 filter／fallback 退役。

## Editions

| | GENERIC | OPC-PERSONAL（本藍圖） |
|---|---|---|
| 角色 | 5 core profiles | 8 profiles（5 core + runes-holder/aeon-builder/opencode-researcher） |
| 算力 | 雲端 provider placeholder | Strix Halo 本機 `gufo-35b` @ LiteLLM :1235 + DGX aeon + OpenCode Go reference |
| secretary | 不綁 Lark | Lark/Feishu |
| 記憶 | native only | native + OpenViking + Runes |
| Cron | 無 / 簡化 | secretary 5 active + default watchdog；91d 新情報流程（FTW／Digest／Disposal） |
| 破壞性白名單 | L1/L2 簡化 | 三級完整，builder approvals deny |

## Repository layout

```text
README.md
VERSION
docs/planning/                 # handoff、lessons、歷史規劃
docs/shared/                   # guarded-apply contract、安全守則
docs/editions/opc-personal/    # 8-profile 架構、gating、gateway、session、cron
docs/editions/generic/         # 5-profile 一般版
editions/                      # profile templates / edition docs
scripts/                       # deploy / verify / setup（legacy 需逐項審核）
config/                        # shared defaults
archive/v0.16-v0.17/           # 舊版整批歷史
```

## 歷史段落

v0.20–v0.23 的舊狀態、`ornith @ :1234`、Plur、`per_profile=1`、K6 與舊 cron 流程仍可能出現在 `docs/planning/`、`docs/editions/` 與 `archive/` 的歷史文件中；**它們不是現行指令**。現行行為一律以本 README 的「現況」與 `docs/planning/lessons-20261213.md` 為準。

## 驗證

```bash
bash scripts/verify-repo-layout.sh
bash scripts/verify-profile-templates.sh
hermes --version
hermes -p secretary cron doctor
```

## 安全

- 不放入真 `.env` / API key / token / session DB / log / cache。
- 真 profile 變更、cleanup、Lark cutover 需 maintainer 明確批准。
- `hermes update` 會覆蓋 source patches；保留 patch 與版本紀錄。
