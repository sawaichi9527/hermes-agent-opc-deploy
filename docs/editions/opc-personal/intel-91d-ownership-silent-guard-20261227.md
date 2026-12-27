# 91d M/M2 ownership 校正與 owner-facing silent guard（2026-12-27 晚間）

**範圍：** job `91d908e7d563` 的 M/M2 流程；不改 M wake 路由（採 A 方案：主 secretary 處理）。
**狀態：** gateway patch 已寫入、36 項 silence 測試通過、gateway 已於 20:28 重啟；19:56 chain 已完成並由主 secretary 正確 intake。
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

## 5. 19:56 live 驗證

- W `t_ed5801d2` 20:16 完成；M `t_41b1763a` 20:23 完成。
- M wake 進新主 session `20261227_185534_2eec5240`；主 secretary 跑 `intel_store.py intake`：2 候選（MIT floral、SHA-512 collision）皆非 watchlist → Disposal；Disposal 177 → 179。
- 主 secretary 最終 response 為 **精確 `[SILENT]`**，gateway 20:27:55 記錄 `Suppressing intentional silence marker`；owner chat 未收到內部摘要。
- Gateway 20:28:13 重啟，PID 2845021；20:29:07 Lark 重新連線；cron scheduler 5 active jobs；silent guard 從此生效。

## 6. 額外修正

- **Intake body_snippet**：19:56 驗證時發現候選 schema 用 `why`／`summary`，但 `watchlist_match` 只讀 `body_snippet`；若只在內文命中會漏判。已修 `intel_store.intake`：缺少 `body_snippet` 時以 `body`／`why`／`summary` 補上；FTW 匹配也納入 `why`。temp test：title 無關鍵字、why 有 `secretbodykw` → `new_digest=1`。
- **info-scan-triage 退役**：舊 28KB triage skill 仍會被 M wake 載入（含 fallback queue 舊流程）；已備份並改寫為 `intel-91d-flow` redirect。91d job README 同步改為 3h／新流程。
- `hermes-agent-opc-deploy/patches/silent-guard-internal-wake-20261227.patch` 與 `apply-local-patches.sh` 已同步；`hermes update` 後可重套。

## 7. 後續修正（2026-12-27 晚間）

- **FTW state machine**：
  - 同一 FTW 只保留一個 active hit；`hit`/`researching` 期間第二個匹配 signal 記為 `ftw_existing` + `additional_signals`，不另建 P2。
  - `sweep` 現在也讓 `hit`/`researching` 在 `expires_at` 後到期；`fulfill` 若 FTW 已到期／取消，會沿用既有 `ftw:<id>` Disposal 並回 `already_disposed`，不會讓晚到的 M2 失敗。
  - Temp 測試：2 個匹配 candidate → `ftw_hit=1, ftw_existing=1`、hits 長度 1；過期 sweep → `ftw_expired=1`；過期後 fulfill → `already_disposed=true`。
- **Probe 邊界**：`url:` 與裸 `https://...` 都能正確 probe；RSS 加入 `_fresh` 過濾（含 RFC 822 `pubDate` 解析），避免舊文章觸發 FTW。`probe_url` 現在也會用 HTTP `Last-Modified` 做 freshness；若伺服器完全不給日期，只剩內容比對，列為殘餘風險。
- **失敗監控**：`Digest Push` (`c0873d88e5f1`)、`Auto retention` (`d45d114d1753`)、`cron-watchdog` (`81910c46118d`) 的 `failure_deliver` 已設為 `feishu`；前者失敗時會由 cron 失敗通知送出，不再只靜默。
- `hermes-workspace/src/{intel_store,fast_track_watch,fast_track_probe}.py` 已同步 live 版本。

## 8. 第二梯修正（2026-12-27 晚間）

- **Live FTW target**：已加入 `ftw-20261227-lame-duck-time-for-the-boomers`（CNN 2026-12-27 politics lead：`https://edition.cnn.com/2026/12/27/politics/trump-biden-clinton-baby-boomer-presidents-vis`；`url:` source；到期 2026-12-29 23:59）。`fast_track_probe` 已實際命中 1 個 candidate；20:58 手動觸發 91d（`t_f3c047aa`）走 live FTW 驗證。
- **Watchlist 失敗不再靜默**：`intel_store.intake` 在 watchlist 載入失敗時 raise（`cmd_intake` 回 JSON error + exit 1），不再把所有 candidate 當非 watchlist 丟 Disposal。`cron-health-watchdog` 也檢查 watchlist 與 intel JSON。
- **Watchdog 掛起偵測**：job `81910c46118d` 改名 `cron-health-watchdog`、改用 `cron_health_watchdog.py`（每 30m）：監控 91d／Digest Push／Auto retention 的 `last_status`、`failure_streak`、逾期 `next_run_at`、卡在 `claimed/running` 超過門檻的 execution、latest `unknown`、watchlist/intel JSON 健康。
- **Digest Push 長度保護**：`MAX_MESSAGE_CHARS=3800`（env `HERMES_DIGEST_MAX_CHARS` 可調）；active 清單自動切成多則 Feishu 訊息，編號維持全域；任何一則失敗回 1，全部成功才更新 `last_push`。
- **正式回歸測試**：`hermes-workspace/tests/test_intel_flow.py`（7 tests）：body_snippet、watchlist 失敗 fail-loud、FTW 單一 active hit／逾期／idempotent fulfill、probe URL scheme／Last-Modified／RFC822 RSS、Digest 分段、watchdog stale+bad watchlist。
- **Upgrade smoke 提醒**：`hermes-upgrade-verify` skill、`post-upgrade-checklist.md` §0b、`patches/README.md` 都已加入「每次 update 必重打 Firecrawl + silent guard patch、check stash、smoke、restart gateway」。
- `cron-governance` 的 job 名稱與監控說明同步為 `cron-health-watchdog`。

## 9. FTW live 驗證結果（2026-12-27 21:34，完成）

- FTW target：`ftw-20261227-lame-duck-time-for-the-boomers`（CNN 2026-12-27 politics lead article `https://edition.cnn.com/2026/12/27/politics/trump-biden-clinton-baby-boomer-presidents-vis`；owner 20:54 建立、one-shot、notify=immediate）。
- 20:58 手動觸發 91d → P `t_f3c047aa`；W `t_4e5737e4` 跑 `fast_track_probe.py` 命中（ftw-20261227-2058.jsonl，1 行）；M `t_580fdbd2` 21:14 完成。
- 主 secretary 21:14 intake：`ftw_hit=1`；21:16 建 P2 `t_160a3eb1`，`mark-researching`；P2 該 turn 為精確 `[SILENT]`，gateway 抑制，owner 未收到內部摘要。
- W2 `t_55935b08` 21:28 完成報告 `/home/eye/Downloads/ftw-lame-duck-boomers/report.md`；M2 `t_0445a838` 21:33 完成（29/29 PASS）。
- 主 secretary 21:34 `fast_track_watch.py fulfill` → Disposal `dp-20261227-fbbd2d0b`（`ftw_fulfilled`）；FTW list 清空；**21:34:56 owner chat 收到 FTW 即時報告**（1200 chars，含完整 chain footer；Feishu `Sending response` 已確認）。
- 結果：FTW add → 91d probe → intake `ftw_hit` → P2 → 深研 → M2 → fulfill → owner immediate 全鏈 live 驗證通過。Disposal 179 → 180；FTW 0。
- 備註：CNN `rss.cnn.com` 目前回 2023 舊資料，因此使用 CNN homepage 當下的 lead politics article URL；FTW URL probe 以 `Last-Modified` + alias 命中。

## 10. 尚未完成

- FTW 下一次 live 目標由主人再指定（本次 one-shot 已 fulfill）。
- `digest_push` 下一次 07:00 才會測到新的多則分段路徑（目前 active 0）。
- `info-scan-triage` 舊內容已搬到 `~/.backups/archive/info-scan-triage-20261227/`；預計 2027-01-26 後刪除。
- `probe_url` 在伺服器完全不提供 `Last-Modified` 時仍有首次誤命中風險（RSS／HF／GitHub 已有 freshness）。
