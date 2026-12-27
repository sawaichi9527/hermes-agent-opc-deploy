# 91d M/M2 ownership 校正與 owner-facing silent guard（2026-12-27 晚間）

**範圍：** job `91d908e7d563` 的 M/M2 流程；不改 M wake 路由（採 A 方案：主 secretary 處理）。  
**狀態：** gateway patch 已寫入並通過 36 項 silence 測試；live 生效需重啟 gateway。  
**相關：** [`intel-91d-ftw-digest-disposal-20261227.md`](intel-91d-ftw-digest-disposal-20261227.md)

## 1. 為什麼要校正

實際 wake 路徑與原文件不同：

- M/M2 完成通知（`internal=True`、`display_kind=internal_notification`、`turn_origin=kanban_wake`）進**主 secretary** 的 owner chat session，不是 `91d` cron job。
- 2026-12-27 17:40 M `t_ddbe33e8`、17:29 舊 P2 M2 都由主 session `20261227_133139_cfcb0169` 處理；`91d` cron 沒有對應 run。
- `91d` job `deliver=local`，所有 run 都是 `delivery=nothing sent`；就算 FTW M2 在 91d 執行，也不會送到主人。
- 原 prompt／skill／設計文件卻寫「M/M2 由 91d 處理」，且 `intel-91d-flow` 叫主 session 不要處理 `origin: 91d_cron`。

**決策（A 方案）：** M/M2 由主 secretary 處理；91d cron 只負責每 3h 建 P 派掃描。FTW immediate 由主 secretary 在 M2 完成後交付。

## 2. 19:56 live chain 的 handoff 缺口

- 16:58 P `t_821f2a7f` 有「後續（給 secretary）」；M `t_ddbe33e8` 有 `intake` 指示。
- 19:56 P `t_f03c4381` 缺該行；M `t_41b1763a` 原 body 完全沒有 `intake`，只說「由 secretary 決定靜默或交付」。
- 已補：91d prompt P body 加回「後續（給 secretary）」；M `t_41b1763a` body 追加 M 完成後由主 secretary 執行 intake、FTW/Digest 分流與嚴格 `[SILENT]` 指示；coordinator SOUL 加 M/M2 handoff 規則。

## 3. Owner-facing silent guard

### 問題

主 secretary 在 M/M2 wake 後曾送出「內部摘要 + `[SILENT]`」：

- 17:29：M2 處置摘要 + `[SILENT]`，response 492 chars，gateway 送出 482 chars。
- 17:44：1658 chain／處置摘要 + `[SILENT]`，response 428 chars，gateway 送出 418 chars。
- 更早 15:21、16:46 亦有同類訊息。

舊繁中後置過濾器是 cron 輸出後製，保護不到主 session 的 M wake，且繞過 gateway，不適合復活。

### Gateway patch

Hermes 已有 `is_autonomous_silence_response()` 寬鬆判斷（允許 marker 在首行／末行，前面有短註記），但原本只套用於 cron / webhook。M wake 是 internal notification，原本只走 exact-only `is_intentional_silence_response()`，所以「內部註記 + 最後一行 `[SILENT]`」照樣送出。

調整：

- `gateway/response_filters.py`：`is_intentional_silence_agent_result(..., machinery=False)`；machinery turn 額外使用 `is_autonomous_silence_response()`。
- `gateway/run_turn_persistence.py`：主 delivery 路徑傳入 `display_kind`；internal notification 套用 machinery 判斷。
- `gateway/run_turn.py`：queued follow-up 路徑同樣傳入 terminal display kind。
- `gateway/reply_delivery.py`：local silence verdict 同步。
- Human turn 維持 exact-only：真人在回答末尾提到 `[SILENT]` 不會被誤吞。

### 驗證

- 新增測試：
  - internal wake 回 `private note + [SILENT]` → `response == ""`（不送出），transcript 保留。
  - human turn 回 `答案 + [SILENT]` → 仍送出答案。
- `tests/gateway/test_gateway_silence_tokens.py`、`test_response_filters.py`、`test_completion_silence_verdict.py`：**36 passed**。
- Patch 存於 `hermes-agent-opc-deploy/patches/silent-guard-internal-wake-20261227.patch`；`apply-local-patches.sh` 已同時檢查 Firecrawl 與 silent guard 兩個 patch。

## 4. 已同步的 live 設定

- `secretary/SOUL.md`：M/M2 由主 secretary；FTW immediate 由主 secretary；Digest M2 silent；silent guard。
- `skills/intel-91d-flow/SKILL.md`：新增 base M 與 M2 handler；移除「主 session 不要處理 origin 91d_cron」。
- `skills/cron-shared-rules/SKILL.md`、`skills/cron-prompt-templates/SKILL.md`、`skills/kanban-chain-monitoring/SKILL.md`：owner、handoff、silent guard、auto_subscribe 現況更新。
- `coordinator/SOUL.md`：91d P → M body 必須保留 intake handoff；P2 → M2 保留 mode/origin。
- `AGENTS.md`（Hermes home、workspace）：91d cron／主 secretary 分工、silent guard。
- `91d` cron prompt：只保留第一段派掃描；P body 加 handoff；M/M2 handler 不再置於 cron prompt。
- 19:56 M `t_41b1763a`：已補 intake handoff 與嚴格 `[SILENT]`。

## 5. 尚未完成

- Gateway 重啟以載入 silent guard（需避開 active worker；本次 19:56 W 仍在跑）。
- FTW 完整 live 驗證（仍有待第一個真實 FTW 命中）。
- `digest_push` / `auto_retention` 失敗監控（見先前的 P1 清單）。
