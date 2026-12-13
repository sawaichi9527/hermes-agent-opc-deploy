# OPC-PERSONAL edition

本藍圖（Hermes OPC 5+2 / 8-profile）的個人 edition。**現行基準：Hermes Agent v1.0.0（2026-12-13）**；以下 v0.20.0/D3 嚴格序列、`ornith`、Plur 等段落為歷史，與現況衝突時以本節為準。

> 現況：工作區 `/home/eye/workspace-hermes/`；P/W/M native gating、bounded leaf 2；`gufo-35b @ :1235`；OV 中間層 + Runes canonical；cron 只觸發。

## 角色（8 profiles）

```text
secretary      Lark-facing 入口（D14 cron 雙檔）
coordinator    P/W/M 路由（預設序列；independent I/O 可 leaf 2）
researcher     查證蒐證（D22 事實判斷分工）
writer         寫作（含 ppt-master skill，D17）
builder        本機實作（L3 白名單硬熔斷，D18）
runes-holder   Runes 治理取證（D2 專職保留）
aeon-builder   遠端 DGX vLLM 端點重型實作（D4/D8/D13）
opencode-researcher 獨立第 8 profile，內部 MoA（D5/D5a/D5b）
```

## 特性（對比 GENERIC）

- 記憶：3 層（native + OpenViking + Runes；plur 2026-11-26 移除，詳 `editions/opc-personal/openviking-memory-layer.md`）
- 破壞性白名單：三級完整（L3 硬熔斷需 K6 wrapper，caveat 1）
- cron 治理：雙檔 `rss_seeds.json`/`rss_suggestions.json` + pre_approved + governance audit cron
- MoA / A2A：opencode-researcher 內部 MoA；A2A 留給未來 Pi 5（D6/D21）
- 算力：Strix Halo 本機 `gufo-35b` @ LiteLLM `:1235` + DGX/OpenCode Go 遠端顧問

## 目錄

```text
roles.txt                       角色清單（8）
profiles/<role>/SOUL.md.template   角色 SOUL 模板（M8 填實 v4.1；2026-08-15 refine 統一結構/語言政策）
config/rss_seeds.json.example    cron 種子檔範例（D14）
```

## 文件與腳本

- `docs/editions/opc-personal/`：8 篇（opencode-researcher-moa-profile / aeon-builder-remote-endpoint / plur-memory-layer / a2a-expansion-pi5 / observability-jobs-json / degradation-matrix / cron-governance / destruction-whitelist）+ `soul-vs-agents.md`（SOUL.md = per-profile identity；AGENTS.md = cwd/HERMES_HOME project context，非 profile 模板）+ `session-mechanism.md`（gateway 持久 per-chat vs `-z` oneshot 每任務新 session）。
- setup 腳本（K6 執行）：`scripts/setup-plur.sh`、`scripts/setup-feishu-gateway.sh`、`scripts/setup-opencode-moa-profile.sh`、`scripts/jobs-json-init.sh`、`scripts/approvals-deny-init.sh`、`scripts/set-local-model-name.sh`（aeon-builder 切換 + 身分驗證）+ **`scripts/align-secretary-model.sh`（secretary→coordinator/builder/writer/researcher 模型對齊，與 secretary 一致）**。

## 模型一致性政策（2026-08-24）

- **coordinator / builder / writer / researcher / runes-holder / opencode-researcher 6 角色必須與 secretary 使用同一模型**（provider / base_url / default 全對齊）；**aeon-builder 除外**（DGX Spark 專用 `aeon`）。
- opencode-researcher 的 MoA preset `aggregator.model` 同步為 secretary 模型；`reference_models` 走 OpenCode Go（reference provider 可抽換，見 `opencode-researcher-moa-profile.md`）。
- 對齊工具：`scripts/align-secretary-model.sh` 讀 `~/.hermes/profiles/secretary/config.yaml` 的 `model:` 區塊原樣寫入目標，並同步 `.env` 的 `HERMES_CUSTOM_192_168_23_217_1234_API_KEY`（dry-run 預設，`--apply` 寫檔，自動 backup）。
- K6 執行：`bash scripts/align-secretary-model.sh --apply`（驗證：`for p in secretary coordinator builder writer researcher runes-holder opencode-researcher; do echo "== $p =="; grep -A6 "^model:" ~/.hermes/profiles/$p/config.yaml | head -10; done`）。

## 狀態

- 階段一（骨架）：完成
- 階段二（M8）：完成 — 8 SOUL 模板 + 8 docs + setup 腳本已填 v4.1 驗證內容
- **v0.20.1 refine（2026-08-15）**：8 SOUL 統一結構/繁中為主語言政策、補 Plur scope 紀律與 Fact Division、去冗（chars −13.7%，tokens +23% 因繁中化）；token 對照見 `docs/soul-token-audit.md`

## 安全守則

請勿在本 repo 放入真 `.env`、API key、token、password、credential、runtime session DB、log/cache 或複製 hermes/runes 內容。SSH 憑證走 Hermes Secrets Store（D19）。
