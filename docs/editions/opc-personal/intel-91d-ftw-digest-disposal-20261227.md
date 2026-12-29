# 91d 定時情報推送：FTW / Digest / Disposal 完整機制

**初版：** 2026-12-27（Asia/Taipei）  
**最新更新：** 2026-12-29（更新 ownership、silent guard、health watchdog、FTW live、dependency-gating 修正）  
**狀態：** 已上線；2026-12-27 19:00 首次 Digest push、21:34 FTW immediate live 驗證完成；2026-12-29 11:35 現行狀態見 §9  
**範圍：** 只搭配 secretary profile 的 job `91d908e7d563`「定向情報推送」。其他 cron job 除非主人特別指定，預設不混用本機制。

> 2026-12-27 晚間的 M/M2 ownership、owner-facing silent guard、健康監控與 FTW 修正，詳見同目錄的 `intel-91d-ownership-silent-guard-20261227.md`；本文已併入其結論。

---

## 0. 2026-12-27 晚間至 12-29 的最新設計變更

| 變更 | 內容 |
|---|---|
| **M/M2 ownership（A 方案）** | M/M2 完成 wake 進**主 secretary owner chat session**，不是 `91d` cron；**91d cron 只負責每 3h 建 P 派掃描**。M 完成後由主 secretary 執行 `intel_store.py intake`、建 P2、FTW 即時交付、Digest 寫回。 |
| **Owner-facing silent guard** | gateway 對 internal notification / kanban machinery turn 改用寬鬆 `is_autonomous_silence_response()`；主 secretary 回「內部註記 + `[SILENT]`」不再外送。Human turn 仍 exact-only，避免誤吞真正答案。 |
| **FTW live 驗證** | 2026-12-27 20:58–21:34，CNN lead article one-shot target 經 91d → W probe → M intake → P2 → M2 → fulfill → owner 即時報告全鏈完成；FTW 清空、Disposal +1。 |
| **Health watchdog** | `81910c46118d` 改名 `cron-health-watchdog`（30m，`cron_health_watchdog.py`）：檢查 91d／Digest Push／Auto retention 的狀態、stale execution、逾期排程、watchlist/intel JSON。 |
| **失敗不再靜默** | Digest Push、Auto retention、cron-health-watchdog 的 `failure_deliver=feishu`；watchlist 載入失敗改 fail-loud，不再把所有 candidate 當非 watchlist。 |
| **FTW / probe 修正** | 同一 FTW 只保留一個 active hit；`hit`/`researching` 也會到期；晚到 M2 的 fulfill 會沿用既有 Disposal；probe 加 RSS／URL freshness；`intake` 支援 `body_snippet` fallback。 |
| **Digest Push 長度保護** | `MAX_MESSAGE_CHARS=3800`（env 可調）；active 清單太長時自動分多則 Feishu 訊息；全成功才更新 `last_push`。 |
| **依賴閘門 watchdog 修正（12-29）** | 預設 profile `kanban-report-watchdog` 不再把「等待 W 的 M」當成 coordinator 排隊中；只對真正可 claim 或 running 的卡做 digest。 |

---

## 1. 摘要

舊 91d 流程：

```text
每 90m 掃描
  ├─ watchlist 命中 → 立即 P2 → 立即推送
  ├─ 非 watchlist 高價值 → fallback queue（每日最多 5 條）
  └─ 其餘 → 靜默
```

問題：

- fallback queue 沒有真正到期機制；每日最多 5 條，實際積壓 117 條 pending。
- watchlist 命中直接 immediate push，沒有「主人是否真的要看」的中間閘門。
- 非 watchlist 高價值與 watchlist 混在同一條優先級，無法表達「我特別要追蹤某個目標」。
- 沒有 dedup memory；已處理、已忽略、已過期的資訊會反覆回來。
- M/M2 wake 實際進主 secretary，不是 91d cron；舊 prompt 把 M/M2 handler 放在 cron，造成 ownership 錯位與內部摘要外洩。

新機制：

| 角色 | 名稱 | 行為 |
|---|---|---|
| 主動（active） | 91d cron | 每 3h 掃描；**只建 P 派掃描**；不 intake、不建 P2、不送 Digest |
| 被動（passive） | Watchlist | 主人長期興趣 topics；命中只進 Digest |
| 半主動（semi-active） | **Fast-Track Watchlist（FTW）** | 主人額外指定、即時響應的追蹤目標；命中立即 P2／報告 |
| 協調與交付 | 主 secretary | M/M2 完成後 intake、建 P2、FTW immediate、Digest 寫回、owner 交付 |

兩個狀態清單：

```text
Digest（active，D0 固定；D0+72h → Disposal）
Disposal（dedup memory；預設 30 天；keep=true 不自動過期）
```

---

## 2. 現行 cron 與頻率

| Job | ID | Profile | 頻率 | 狀態／備註 |
|---|---|---|---|---|
| 定向情報推送 | `91d908e7d563` | secretary | **every 3h** | active；只建 P 派掃描；`deliver=local` |
| Digest Push (91d) 07/19 | `c0873d88e5f1` | secretary | `0 7,19 * * *` | active；no-agent；`failure_deliver=feishu` |
| Auto investigation expiry (3d) | `d45d114d1753` | secretary | `0 4 * * *` | active；no-agent；`failure_deliver=feishu` |
| cron-health-watchdog | `81910c46118d` | secretary | every 30m | active；no-agent；監控 91d／Digest Push／Auto retention／JSON |
| max_tokens 截斷監測 | `c0921a907465` | secretary | `0 9 * * *` | active；no-agent |
| kanban-report-watchdog | `a323c2a3be84` | default | every 5m | active；no-agent；預設 board watchdog |
| 繁中後置過濾器（純腳本） | `4e1a92d56868` | secretary | every 60m | **paused／退役** |
| 繁中後置過濾器（Forge） | `3c4b65e4a2c6` | secretary | every 60m | paused（先前已停） |
| Fallback Digest Queue | `f1d2e3a4b5c6` | secretary | every 15m | **paused／退役** |

### 附屬 job 的目的

| Job | 目的 | 設定原因 |
|---|---|---|
| 繁中後置過濾器 | 舊架構：讀 91d 最新輸出、英檢、直接 bot 送飛書；寫 `pushed_items`、`auto_routing_pending` 提醒、3 天輸出保留 | 舊 91d 直接推送時代；新流程已無角色，且會繞過 Digest/Disposal；退役 |
| cron-health-watchdog | 監控 91d／Digest Push／Auto retention 的 last_status、failure_streak、逾期 next_run、卡住 execution、watchlist/intel JSON；健康時 silent | 舊 91d watchdog 只檢查單一 job；新流程有多個 job 與 JSON 狀態 |
| max_tokens 截斷監測 | 掃所有 DB 過去 7 天 assistant `finish_reason='length'` | 趨勢監測；每日 09:00 一次 |
| Digest Push | 07:00／19:00 推送全部 active Digest | 新流程的逐級確認節奏；D0+72h 到期 |
| Auto investigation expiry | 清 >3 天自動調查 sessions／報告／work candidates；`.keep` 保護 | 主人決定自動調查資訊 TTL=3 天 |
| kanban-report-watchdog | board 卡 stale heartbeat、blocked、dependency-gated、ready unclaimed、長執行 digest；必要時建 recovery 卡 | 獨立於 91d；12-29 修正 dependency-gating 誤報 |

---

## 3. 資料與不變量

### 檔案

```text
/home/eye/workspace-hermes/cron/shared/topic-watchlist.json
/home/eye/workspace-hermes/cron/shared/topic-exclusions.json
/home/eye/workspace-hermes/cron/shared/intel/fast-track-watchlist.json
/home/eye/workspace-hermes/cron/shared/intel/digest-list.json
/home/eye/workspace-hermes/cron/shared/intel/disposal-list.json
/home/eye/workspace-hermes/cron/shared/intel/intel-events.jsonl
```

### 不變量

```text
同一個 dedup_key 最多在 Digest 或 Disposal 其中一個清單
Digest → Disposal 只單向移動
Disposal 命中優先權高於 watchlist
D0 永不因重複出現／material update／Digest push 而改變
```

### dedup key

- 正規化 URL：去掉 fragment 與 `utm_*` / `fbclid` / `gclid` 等追蹤參數。
- 正規化 title：NFKC、casefold、去標點、壓縮空白。
- 同時保存 `dedup_key`、`url_key`、`title_key`；任一個命中即同項目。
- Disposal 可存多個 `dedup_keys`；FTW 到期／取消用 `ftw:<id>` 避免阻擋未來新資訊。
- `intake` 在缺少 `body_snippet` 時以 `body`／`why`／`summary` 補上，避免只在內文命中的 watchlist／FTW 候選漏判。

---

## 4. 掃描與分流（1a–1d、2）

### 第一段：91d 派工（唯一工作）

91d 每 3h 建 P（assignee=coordinator），要求掃描：

- HN front page、訂閱 RSS、llama.cpp / MCP SDK / Ollama releases。
- **FTW 定向探測**：讀 `fast-track-watchlist.json`，對 `watching` target 執行 `fast_track_probe.py`；支援：
  - `huggingface:org/model`
  - `github:owner/repo`
  - `rss:https://...`（含 RFC 822 pubDate freshness）
  - `url:https://...`（優先使用 `Last-Modified`；沒有日期時列為殘餘風險）
  - `hn`（沿用一般掃描）
- FTW probe 命中併入同一份 candidates JSONL，帶 `ftw_ids`。
- **不為任何 FTW target 新增 cron job**。
- P body 必須保留「**後續（給 secretary）**」handoff：M 完成後由主 secretary 執行 intake、FTW/Digest 分流與嚴格 `[SILENT]`。

### 第二段：M 完成後（主 secretary，不是 91d cron）

```text
M wake → 主 secretary owner chat session
  → 讀 M 結果與最新 candidates
  → intel_store.py intake
```

Lookup 順序：

```text
Disposal 命中 → 丟棄（1c）
FTW active 命中 → ftw_hit（唯一 immediate）
Digest 命中 → 保留 D0；material_update=true 才 digest_update
watchlist 命中（未排除）→ new_digest（D0=now；自動 P2）
watchlist exclusion → Disposal（watchlist_excluded）
非 watchlist → Disposal（not_watchlist）
```

- **1a**：watchlist 命中、Digest/Disposal 皆無 → 新 Digest D0 + 自動調查 P2。
- **1b**：watchlist 命中、Digest 已有 → 不重設 D0；只有 material update 才派更新 P2。
- **1c**：watchlist 命中、Digest 無、Disposal 有 → 直接丟棄。
- **1d**：不在 watchlist → Disposal；不調查、不推送。
- **2**：Digest 已有者沿用原 D0；比對先前調查內容，決定是否重啟／更新調查。

### material update 判定

只有新事實才算：

- 新版本／release／breaking change
- 新 CVE／security advisory／在野利用／修補
- 新實測／benchmark／可重現結果
- 重大政策、法規、官方公告
- 前次調查錯誤、撤回、重大更正
- 前次調查失敗或證據不足，需補查

單純分數上升、同文轉載、相似轉述不算。

---

## 5. Digest 與主人回覆

### 推送

```text
每日 07:00、19:00
推送全部 active Digest（不限制 5 條）
```

- 每則顯示 D0、D+3 到期、調查狀態、摘要、來源、報告路徑。
- 每次推送更新 `notified_at`、`notification_count`、`last_push_ids`；**不改 D0**。
- 長度保護：`MAX_MESSAGE_CHARS=3800`（env `HERMES_DIGEST_MAX_CHARS` 可調）；超過時自動切成多則 Feishu 訊息，編號維持全域；任何一則失敗回 1，全部成功才更新 `last_push`。
- **不設 5 條上限**；D0+72h 到期。

### 主人回覆（主 secretary 呼叫 `intel_store.py action --text`）

| 回覆 | 行為 |
|---|---|
| `閱`／`已閱` | 全部 active → Disposal（`user_ack`） |
| `已閱 N` | 指定項 → Disposal |
| `深研 N` | 標 `processing`；建 P2（`mode: digest_research`, `origin: secretary_main`）；完成後移 Disposal 並交付 |
| `保留 N` | Disposal `keep=true`；不自動過期；報告加 `.keep` |
| `忽略 N`／不用 N | Disposal（`user_ignored`） |
| `已處理 N`／完成 N | Disposal（`user_processed`） |
| 其他含編號指示 | 依指示處理；完成後移 Disposal |
| 無回覆 | D0+72h → Disposal（`ttl_expired`） |

- 編號 N 對應最近一次 Digest push 的 `[1]…[N]`；腳本以 `last_push_ids` 對應。
- `processing` 項目不參與自動 D+3 到期。
- Digest 自動調查的 P2（`mode: digest_auto`）完成後只寫回 Digest（`attach-report`），**不 immediate 推送**；等下一次 07:00/19:00 push。
- 主人 `深研 N` 由主 secretary 建 P2；M2 完成後 attach + dispose + 交付報告。

---

## 6. Fast-Track Watchlist（FTW，半主動）

### 名稱

- 正式：**Fast-Track Watchlist（FTW）**
- 中文：**快速通道追蹤清單**
- 入口：`/home/eye/workspace-hermes/cron/scripts/fast_track_watch.py`
- 清單：`/home/eye/workspace-hermes/cron/shared/intel/fast-track-watchlist.json`

### 跟 Watchlist 的差異

| | Watchlist（被動） | FTW（半主動） |
|---|---|---|
| 來源 | 主人長期興趣 topics | 主人臨時指定：「幫我追蹤 X」 |
| 通知 | 只進 Digest，等 07:00/19:00 | 命中即時 P2／報告（由主 secretary 交付） |
| 期限 | 無（由 topic 狀態控制） | 預設 30 天，可自訂 `expires_at` |
| 目的 | 被動過濾 | 日期不確定的目標（如新模型發布）即時響應 |

### 註冊

```bash
python3 /home/eye/workspace-hermes/cron/scripts/fast_track_watch.py add \
  --target "Qwen4-27B" \
  --aliases "Qwen4,Qwen 4 27B" \
  --sources "huggingface:Qwen/Qwen4-27B,github:QwenLM/Qwen" \
  --until 2027-01-31
```

- 預設 30 天；不指定 `--until` 即 30 天。
- **不建立新 cron**。
- 回傳 FTW id、期限；若近期已有相符的 Digest／Disposal，回報 `existing_digest` / `existing_disposal`。
- 其他命令：`list`、`extend`、`cancel`、`keep`。

### 生命週期

```text
watching
  ├─ 命中 → hit → researching → fulfilled → Disposal
  ├─ 逾期未命中 → expired → Disposal
  ├─ 主人取消 → cancelled → Disposal
  └─ 主人保留 → kept → Disposal(keep=true)
```

- 命中 → 主 secretary 建 P2（`mode: ftw_immediate`）→ `mark-researching`。
- M2 完成後主 secretary `fulfill` → FTW 與命中移到 Disposal；實質報告立即交付 owner。
- 無實質內容：仍 fulfill，但 `[SILENT]`。
- 同一 FTW 只保留一個 active hit；`hit`/`researching` 期間第二個 signal 記為 `ftw_existing`（`additional_signals`），不另建 P2。
- `sweep` 也讓 `hit`/`researching` 在 `expires_at` 後到期；晚到的 M2 fulfill 會沿用既有的 `ftw:<id>` Disposal（`already_disposed`）。
- FTW 到期／取消不阻擋未來相同 target 的新資訊。
- 命中已在 Digest：升格 FTW 並從 Digest 移除，避免重複。

### Live 驗證（2026-12-27 21:34）

- target：CNN 2026-12-27 politics lead article（one-shot，`url:` source）。
- 20:58 手動觸發 91d → P `t_f3c047aa`；W probe 命中；M `t_580fdbd2` 21:14 完成。
- 主 secretary 21:14 intake `ftw_hit=1`；21:16 建 P2 `t_160a3eb1`；W2 21:28 完成報告；M2 `t_0445a838` 21:33 完成（29/29 PASS）。
- 21:34 `fulfill` → Disposal；最新 FTW list 清空；**21:34:56 owner chat 收到 FTW 即時報告**。
- 結論：FTW add → 91d probe → M intake → P2 → M2 → fulfill → owner immediate 全鏈 live 驗證通過。

---

## 7. Disposal 與 TTL

### Disposal 欄位

```json
{
  "id": "dp-...",
  "kind": "item | ftw_request",
  "dedup_key": "...",
  "dedup_keys": ["..."],
  "title": "...",
  "url": "...",
  "original_d0": "...",
  "disposed_at": "...",
  "dispose_reason": "not_watchlist | already_disposed | user_ack | user_ignored | user_processed | ttl_expired | ftw_fulfilled | ftw_expired | ftw_cancelled | ...",
  "keep": false,
  "report_ref": "...",
  "ttl_expires_at": "..."
}
```

### TTL 總結

| 資料 | TTL |
|---|---|
| Digest | D0 + 72h → Disposal |
| Disposal metadata | 30 天（keep=true 除外） |
| FTW request | 預設 30 天，可自訂 |
| 自動調查報告／sessions／work candidates | 3 天（`.keep`／pinned 保護） |
| Owner chat session | 不自動刪 |

### 為何 Disposal 是 30 天

- 常見 news dedup window 為 14–30 天；30 天可跨過大多數一週後重複轉載。
- 閱讀佇列常見「30 天未動就 archive」。
- Pub/Sub 類 message retention 預設 7、最大 31 天。
- Disposal 只存 metadata，不存完整報告；成本低。
- 7 天容易讓同一事件再次進來；30 天較能從源頭攔掉重複雜訊。

---

## 8. 可靠性、監控與退役

### Owner-facing silent guard（2026-12-27 晚間）

- **問題**：主 secretary 在 M/M2 wake 後曾送出「內部摘要 + `[SILENT]`」；response 492/428 chars，gateway 仍送出 482/418 chars。舊繁中後置過濾器保護不到主 session 的 M wake，且直接繞過 gateway。
- **修法**：gateway 對 internal notification / machinery turn 使用寬鬆 `is_autonomous_silence_response()`；human turn 維持 exact-only。
  - `gateway/response_filters.py`：`is_intentional_silence_agent_result(..., machinery=False)`；machinery 使用寬鬆判斷。
  - `gateway/run_turn_persistence.py`、`run_turn.py`、`reply_delivery.py` 傳入 terminal display kind。
  - internal wake 回 `private note + [SILENT]` → 不送出，transcript 保留；human 回「答案 + `[SILENT]`」仍送出答案。
- **驗證**：`test_gateway_silence_tokens.py`、`test_response_filters.py`、`test_completion_silence_verdict.py` 共 **36 passed**；19:56 live 主 secretary 精確 `[SILENT]`，gateway 記錄 `Suppressing intentional silence marker`；owner 未收到內部摘要。
- Patch：`hermes-agent-opc-deploy/patches/silent-guard-internal-wake-20261227.patch`；`apply-local-patches.sh` 同時檢查 Firecrawl 與 silent guard。

### 3 天自動清理

`auto_retention_3d.py`（每日 04:00）：

- `sessions prune --older-than 3d`：`cron` / `kanban` / `subagent` session；pinned／archived 不動。
- 報告目錄：`eval-*`、`*-eval`、`forge-guardrails-*`、`exl3-*`；`.keep` 保護。
- 報告檔：`eval_*.md`、`forge-guardrails-scan-*.md`；`.keep` 保護。
- `work/candidates-*`、`raw-*`：3 天。
- 不動 owner chat；不刪 Disposal metadata；不刪 `hermes-session-archive`（手動 archive 例外）。

### 健康監控與失敗告警

- `cron-health-watchdog` 取代舊 `cron-watchdog-91d`；檢查 91d／Digest Push／Auto retention 的 `last_status`、`failure_streak`、逾期 `next_run_at`、卡在 claimed/running 的 execution、latest unknown、watchlist/intel JSON 健康。
- Digest Push、Auto retention、cron-health-watchdog 的 `failure_deliver=feishu`。
- Watchlist 載入失敗改 fail-loud；`intake` 回 JSON error + exit 1，不再把所有 candidate 當非 watchlist 丟 Disposal。
- `kanban-report-watchdog`（default profile，5m）：dependency-gated 的 todo/ready（等待 running parent W）不再被當成 coordinator 排隊中；真正可 claim／running 的 digest 保留。

### 依賴閘門 watchdog 修正（2026-12-29）

- 08:25 出現一則 `coordinator 排隊中（15 分）`：M `t_0f298f9b` 08:09:53 建立，parent W `t_878461dd` 08:10–08:25:57 執行中；M 08:26:04 才開始。
- 舊 watchdog 把 todo M 誤標成 coordinator queue；修正為：`todo`/`ready` 若有未完成 parent，跳過 queue digest。
- 測試：dependency-gated M 不再輸出；parent 已 done 的真正排隊卡仍輸出。
- Live：11:25 run silent；11:30 W 完成後 M 立即開始。

### 退役

| 退役項目 | 處置 |
|---|---|
| `4e1a92d56868` 繁中後置過濾器 | paused；腳本與狀態備份 |
| `f1d2e3a4b5c6` Fallback Digest Queue | paused |
| `fallback-queue.json` | 173 條非 watchlist → Disposal metadata；原檔改名 `.retired-20261227.json` |
| `pushed_items.json` | 改名 `.retired-20261227.json`；不再讀寫 |
| `auto_routing_pending.json` | 改名 `.retired-20261227.json`；不再讀寫 |
| 3 天 91d 輸出保留 | 隨過濾器退役 |
| 舊 >3 天 eval 報告 | 38 項先移到 `hermes-retired/20261227-old-evals/`，未直接刪 |
| `info-scan-triage` 舊 skill | 已備份到 `~/.backups/archive/info-scan-triage-20261227/`（預計 30 天後刪）；改為 `intel-91d-flow` redirect |

### max_tokens 校正

- `model.context_length`：524288（512K）。
- LiteLLM gufo-35b：`max_input_tokens=524288`、`max_output_tokens=131072`（128K）。
- Hermes v1.1.1 不再讀 `agent.max_tokens` / `model.max_tokens` 等 client output cap；legacy `agent.max_tokens`（global 32768、profiles 65536）已移除並備份。
- `check_max_tokens_truncation.py` 原常數（32768/65536/262144）過期，已校正為 512K/128K；過去 7 天 0 次 `finish_reason='length'`。

### 測試

- `tests/test_intel_flow.py`（7 tests）：body_snippet、watchlist 失敗 fail-loud、FTW 單一 active hit／逾期／idempotent fulfill、probe URL scheme／Last-Modified／RFC822 RSS、Digest 分段、watchdog stale+bad watchlist。
- gateway silent guard：36 passed。
- `intel_store.py` temp tests：1a、1b D0 保留、1c、1d、FTW hit／fulfill、保留、D+3 sweep、FTW 30d、Digest push dry-run、RSS／URL probe。
- `hermes -p secretary cron doctor`：no issues（5 active）。

---

## 9. Live 驗證與現行狀態

### 時間線

| 時間 | 事件 |
|---|---|
| 12-27 16:58 | 新 prompt 建 P；P `t_821f2a7f` |
| 12-27 17:25／17:40 | W `t_879f1495` 完成；M `t_ddbe33e8` 完成 |
| 12-27 17:43 | M handler intake：1 候選 → Disposal；Digest 1 active |
| 12-27 19:00 | 第一次 Digest Push 實際發送（`dg-20261227-c78b5f64`，`notification_count=1`） |
| 12-27 19:56 | ownership 校正後 live：M `t_41b1763a` wake 進主 secretary；intake 2 候選 → Disposal；最終精確 `[SILENT]`，owner 未收到內部摘要 |
| 12-27 20:28 | gateway 重啟，silent guard 生效；cron scheduler 5 active |
| 12-27 20:58–21:34 | FTW one-shot live：probe → intake → P2 → M2 → fulfill → owner 即時報告；FTW 清空、Disposal 180 |
| 12-28 05:20／14:38 | 新 Digest 自動 P2：`dg-20261228-871d1d26`、`dg-20261228-e28a3d6a`；報告完成 |
| 12-28 07:00／19:00、12-29 07:00 | Digest Push 實際發送（1→2→2 則） |
| 12-29 08:25 | `kanban-report-watchdog` 誤報 M 等待 W 為 coordinator 排隊 |
| 12-29 11:25 | watchdog 修正後 live silent；11:30 W 完成後 M 立即開始 |
| 12-29 11:35 | 新 Digest `dg-20261229-701236bd` 自動 P2 啟動（`t_bcdc4b3d`） |

### 截至 2026-12-29 11:35 的狀態

```text
Digest: 3 active（2 份報告已完成，1 份調查中）
Disposal: 227
FTW: 0
```

- 2 份已完成報告：`dg-20261228-871d1d26`、`dg-20261228-e28a3d6a`。
- 1 份調查中：`dg-20261229-701236bd`。
- 12-28 的 intake 顯示新 Digest 自動 P2 已 live 走通；FTW immediate 已於 12-27 21:34 live 走通。

### 尚未 live 驗證／殘餘風險

- `digest_push` 多則分段：`MAX_MESSAGE_CHARS=3800` 與分段邏輯已上線、有測試；尚未有 >3800 字的 live case。
- `probe_url`：若伺服器完全不提供 `Last-Modified`，仍有首次誤命中風險（RSS／HF／GitHub 已有 freshness）。
- 下一次 FTW one-shot 由主人再指定。
- `info-scan-triage` 舊備份預計 2027-01-26 後刪除。

---

## 10. 前導清理（2026-12-27 同日）

- 舊 Lark 主 session `20261220_023025_5cd70d13`：
  - 1,892 raw messages；匯出 JSONL 與 Forge Guardrails rendered MD 後刪除。
  - state.db 712.1 MB → 512.5 MB（optimize-storage 回收 199.6 MB）。
- secretary 舊 cron sessions：
  - 2,654 sessions / 51,868 messages；先匯出 2,634 sessions / 443 MB JSONL。
  - prune 1,416 sessions / 26,535 messages；保留 1,238 / 25,333。
  - state.db 516.1 MB → 322.0 MB（FTS + VACUUM 回收 194.1 MB）。
- 備份在 `/home/eye/Downloads/hermes-session-archive/`；3 天 TTL 只影響新自動調查產物，不自動刪此 archive。

---

## 11. 操作入口

```bash
# 狀態
python3 /home/eye/workspace-hermes/cron/scripts/intel_store.py status

# intake（M 完成後，主 secretary）
python3 /home/eye/workspace-hermes/cron/scripts/intel_store.py intake --file <candidates.jsonl>

# 主人 Digest 回覆
python3 /home/eye/workspace-hermes/cron/scripts/intel_store.py action --text "閱"

# FTW
python3 /home/eye/workspace-hermes/cron/scripts/fast_track_watch.py add \
  --target "Qwen4-27B" --aliases "Qwen4,Qwen 4 27B" \
  --sources "huggingface:Qwen/Qwen4-27B,github:QwenLM/Qwen" --until 2027-01-31
python3 /home/eye/workspace-hermes/cron/scripts/fast_track_watch.py list

# Sweep（Digest D+3、FTW 到期、Disposal 30d）
python3 /home/eye/workspace-hermes/cron/scripts/intel_store.py sweep
```

- Skill：`~/.hermes/profiles/secretary/skills/intel-91d-flow/SKILL.md`
- 91d prompt：`/home/eye/Downloads/91d-prompt-v2.md`（僅 P 派工；M/M2 handler 在主 secretary／skill）
- 本機摘要：`/home/eye/Downloads/91d-new-flow-20261227.md`
- Ownership／silent guard 專文：`intel-91d-ownership-silent-guard-20261227.md`（workspace／opc-deploy 同步）

---

## 12. 已知限制

1. 新機制只服務 91d；不要把 FTW／Digest／Disposal 套進其他 cron job。
2. `display_mode`（quiet/digest/trace）只保留舊設定，不改變 91d 新流程的 FTW／Digest 分流。
3. Digest 多則分段尚未有 >3800 字 live case；已測試。
4. `probe_url` 沒有 `Last-Modified` 時仍有首次誤命中風險。
5. `info-scan-triage` 舊備份暫留 30 天；`hermes-session-archive` 不在 3 天 auto retention 內。
6. `Cronjob Response: ...` 的來源要分清楚：91d / Digest Push / Auto retention / cron-health-watchdog 屬 secretary；`kanban-report-watchdog` 屬 default profile，負責 board 卡，不是 91d 情報流程。
7. 依賴閘門的 watchdog 誤報已修正；running／真正可 claim 的 progress digest 仍保留（若不要 progress digest，可再改成只寫 log）。
