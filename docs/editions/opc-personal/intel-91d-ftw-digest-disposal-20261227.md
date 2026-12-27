# 91d 定時情報推送：FTW / Digest / Disposal 完整機制

**日期：** 2026-12-27（Asia/Taipei）  
**狀態：** 已上線；2026-12-27 17:40–19:00 首次 live 驗證通過  


> **2026-12-27 晚間所有權校正**：M/M2 完成 wake 進的是**主 secretary**（internal notification），不是 91d cron；91d cron 只負責每 3h 建 P 派掃描。M/M2 handler（intake／P2／FTW immediate／Digest attach）由主 secretary 處理。Gateway 已加 owner-facing silent guard（internal notification 套用寬鬆 `[SILENT]`）。詳見 [`intel-91d-ownership-silent-guard-20261227.md`](intel-91d-ownership-silent-guard-20261227.md)；本文 §5、§9、§11 的「91d M handler」描述以校正後為準。
**範圍：** 只搭配 secretary profile 的 job `91d908e7d563`「定向情報推送」。其他 cron job 除非主人特別指定，預設不混用本機制。

---

## 1. 摘要

原本的 91d 情報流程是：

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

新機制改為三個明確角色：

| 角色 | 名稱 | 行為 |
|---|---|---|
| 主動（active） | 91d cron | 每 3h 掃描；不自己研究；只派工與分流 |
| 被動（passive） | Watchlist | 主人長期興趣 topics；命中只進 Digest |
| 半主動（semi-active） | **Fast-Track Watchlist（FTW）** | 主人額外指定、即時響應的追蹤目標；命中立即 P2／報告 |

以及兩個狀態清單：

```text
Digest（active，D0 固定；D0+72h → Disposal）
Disposal（dedup memory；預設 30 天；keep=true 不自動過期）
```

---

## 2. 現行 cron 與頻率

| Job | ID | 頻率 | 狀態 |
|---|---|---|---|
| 定向情報推送 | `91d908e7d563` | **every 3h**（原 every 90m） | active |
| Digest Push (91d) 07/19 | `c0873d88e5f1` | `0 7,19 * * *` | active（no-agent） |
| Auto investigation expiry (3d) | `d45d114d1753` | `0 4 * * *` | active（no-agent） |
| cron-watchdog-91d | `81910c46118d` | every 30m | active（保留） |
| max_tokens 截斷監測 | `c0921a907465` | `0 9 * * *` | active（保留） |
| 繁中後置過濾器（純腳本） | `4e1a92d56868` | every 60m | **paused／退役** |
| 繁中後置過濾器（Forge） | `3c4b65e4a2c6` | every 60m | paused（先前已停） |
| Fallback Digest Queue | `f1d2e3a4b5c6` | every 15m | **paused／退役** |

### 附屬 job 的目的

| Job | 目的 | 為何是這個設定 |
|---|---|---|
| 繁中後置過濾器 | 舊架構：讀 91d 最新輸出、檢查完整英文句、直接由 bot 發飛書；也寫 `pushed_items`、做 `auto_routing_pending` 提醒、保留 3 天輸出 | 60m 是舊 91d 直接推送時代的節奏；新流程已無角色，且會繞過 Digest/Disposal，因此退役 |
| cron-watchdog | 讀 `jobs.json` 的 `last_status`／`failure_streak` 與 executions；健康時空 stdout、失敗才通知 | 30m 讓 91d 卡死時及早發現；保留不變 |
| max_tokens 截斷監測 | 掃所有 DB 過去 7 天 assistant `finish_reason='length'`，有截斷才警告 | 屬趨勢監測，不需即時；每日 09:00 一次 |
| Digest Push | 07:00 / 19:00 推送全部 active Digest；無 5 條上限 | 新流程的逐級確認節奏；D0+72h 到期 |
| Auto investigation expiry | 清 >3 天的自動調查 sessions／報告／work candidates；`.keep` 保護 | 主人決定自動調查資訊 TTL=3 天 |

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
- 同時保存 `dedup_key`、`url_key`、`title_key`；由任一個 key 命中即視為同項目。
- Disposal 記錄可保存多個 `dedup_keys`；FTW 請求到期／取消用 `ftw:<id>` 避免阻擋未來的新資訊。

---

## 4. 掃描與分流（1a–1d、2）

### 第一段：91d 派工

91d 每 3h 建 P（assignee=coordinator），要求掃描：

- HN front page、訂閱 RSS、llama.cpp / MCP SDK / Ollama releases。
- **FTW 定向探測**：讀 `fast-track-watchlist.json`，對 `watching` 的 target 執行 `fast_track_probe.py`；支援：
  - `huggingface:org/model`
  - `github:owner/repo`
  - `rss:https://...`
  - `url:https://...`
  - `hn`（沿用一般掃描）
- FTW probe 命中併入同一份 candidates JSONL，帶 `ftw_ids`。
- 不為任何 FTW target 新增 cron job；所有目標共用 91d 的 3h 掃描。

### 第二段：M 完成後 `intel_store.py intake`

```text
lookup dedup_key
├─ Disposal 命中 → 丟棄（1c）；更新 skip counter
├─ FTW active 命中 → ftw_hit（即時 P2，唯一 immediate）
│    └─ 已在 Digest → 從 Digest 移除並升格 FTW
├─ Digest 命中 → 保留 D0；last_seen_at 更新
│    ├─ material_update=true → digest_update（建更新 P2）
│    └─ 否則 → digest_existing（不動作）
└─ 兩者皆無
     ├─ watchlist 命中（未排除）→ new_digest（D0=now；自動 P2）
     ├─ watchlist exclusion → Disposal（watchlist_excluded）
     └─ 非 watchlist → Disposal（not_watchlist，不研究、不推送）
```

- **1a**：watchlist 命中、Digest/Disposal 皆無 → 新 Digest D0 + 自動初步調查 P2。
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
每則標示 D0、D+3 到期、調查狀態、摘要、來源、報告路徑
```

每次推送：

- 更新 item `notified_at`、`notification_count`；
- 更新 digest `last_push_id` / `last_push_ids`；
- **不改 D0**。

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
- `processing` 項目不參與自動 D+3 到期，避免主人已要求深研卻在途中被移走。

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
| 通知 | 只進 Digest，等 07:00/19:00 | 命中即時 P2／報告 |
| 期限 | 無（由 topic 狀態控制） | 預設 30 天，可自訂 `expires_at` |
| 目的 | 被動過濾 | 針對日期不確定的目標（如新模型發布）做即時響應 |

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
- 其餘命令：`list`、`extend --id ... --until ...`、`cancel --id ...`、`keep --id ...`。

### 生命週期

```text
watching
  ├─ 命中 → hit → researching → fulfilled → Disposal
  ├─ 逾期未命中 → expired → Disposal
  ├─ 主人取消 → cancelled → Disposal
  └─ 主人保留 → kept → Disposal(keep=true)
```

- 命中 → 建 P2（`mode: ftw_immediate`）→ `mark-researching`。
- M2 完成後 `fast_track_watch.py fulfill` → FTW 與命中移到 Disposal；實質報告立即交付。
- 無實質內容：仍 fulfill，但 `[SILENT]`。
- FTW 到期／取消不阻擋未來相同 target 的新資訊（dedup key 只用 `ftw:<id>`）。
- 命中已在 Digest：升格 FTW 並從 Digest 移除，避免重複。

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

## 8. Auto retention 與退役

### 3 天自動清理

`auto_retention_3d.py`（每日 04:00）：

- `sessions prune --older-than 3d`：`cron` / `kanban` / `subagent` session；pinned／archived 不動。
- 報告目錄：`eval-*`、`*-eval`、`forge-guardrails-*`、`exl3-*`；`.keep` 保護。
- 報告檔：`eval_*.md`、`forge-guardrails-scan-*.md`；`.keep` 保護。
- `work/candidates-*`、`raw-*`：3 天。
- 不動 owner chat；不刪 Disposal metadata；不刪 `hermes-session-archive`（手動 archive 例外）。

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

### max_tokens 校正

- `model.context_length`：524288（512K）。
- LiteLLM gufo-35b：`max_input_tokens=524288`、`max_output_tokens=131072`（128K）。
- Hermes v1.1.1 不再讀 `agent.max_tokens` / `model.max_tokens` 等 client output cap；legacy `agent.max_tokens`（global 32768、profiles 65536）已移除並備份。
- `check_max_tokens_truncation.py` 原常數（32768/65536/262144）過期，已校正為 512K/128K；過去 7 天 0 次 `finish_reason='length'`。

---

## 9. 2026-12-27 live 驗證

| 時間 | 事件 |
|---|---|
| 16:45–16:54 | 舊 `fallback-queue` 173 條遷移到 Disposal；舊 filter／fallback digest paused |
| 16:58 | 手動觸發 91d 新 prompt；P `t_821f2a7f` 建立 |
| 17:09 | 舊流程 P2 的 M2 完成；新 91d session 接手，將報告寫回 Digest |
| 17:22 | intake 命中 3 個候選：1 個新 Digest（LM Studio Bionic）、2 個 Disposal；P2 報告 attach 到 Digest |
| 17:25 | 新掃描 W `t_879f1495` 完成；candidates 3105 bytes |
| 17:40 | 新掃描 M `t_ddbe33e8` 完成 |
| 17:43 | 新 M handler intake：1 個候選 → Disposal；Digest 仍為 1 active |
| 19:00 | Digest Push 實際發送，`dg-20261227-c78b5f64`；`notified_at=19:00:06`、`notification_count=1` |
| 之後 | 下一次 Digest Push 2026-12-28 07:00；下一次 91d 19:55 |

截至目前：

```text
Digest: 1 active
Disposal: 176
FTW: 0
```

驗證方式：

- `hermes -p secretary cron doctor`：no issues（5 active）。
- `intel_store.py` temp tests：1a、1b D0 保留、1c、1d、FTW hit／fulfill、保留、D+3 sweep、FTW 30d、Digest push dry-run、RSS／URL probe。
- Live：91d 新 prompt、P/W/M、M handler intake、M2 報告 attach、Digest push 均已實際跑過。

### 尚未 live 驗證

- **FTW 即時命中**：還沒有實際 FTW target 命中；CLI、probe、intake、fulfill 已用 temp 測試。
- **新 Digest 自動 P2**：第一次 live Digest（LM Studio）是由舊流程 P2 報告轉入，非由新 `digest_auto` P2 產生；流程與 prompt 已在，但需下一個新 watchlist 命中才會首次走完整路徑。
- **FTW M2 immediate 輸出**：與 FTW 命中綁定，尚未 live 驗證。

---

## 10. 前導清理（2026-12-27 同日）

同一日較早完成：

- 舊 Lark 主 session `20261220_023025_5cd70d13`：
  - 1,892 raw messages；匯出 JSONL 與 Forge Guardrails rendered MD 後刪除。
  - state.db 712.1 MB → 512.5 MB（optimize-storage 回收 199.6 MB）。
- secretary 舊 cron sessions：
  - 2,654 sessions / 51,868 messages。
  - 保留：高價值 old watchlist/P2/深研、近期、Forge、other；先匯出 2,634 sessions / 443 MB JSONL。
  - prune 1,416 sessions / 26,535 messages；保留 1,238 / 25,333。
  - state.db 516.1 MB → 322.0 MB（FTS + VACUUM 回收 194.1 MB）。
- 這些備份在 `/home/eye/Downloads/hermes-session-archive/`；3 天 TTL 只影響新自動調查產物，不自動刪此 archive。

---

## 11. 操作入口

```bash
# 狀態
python3 /home/eye/workspace-hermes/cron/scripts/intel_store.py status

# intake（91d M handler 用）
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
- 91d prompt：`/home/eye/Downloads/91d-prompt-v2.md`
- 本機摘要：`/home/eye/Downloads/91d-new-flow-20261227.md`

---

## 12. 已知限制

1. 新機制只服務 91d；不要把 FTW／Digest／Disposal 套進其他 cron job。
2. `display_mode`（quiet/digest/trace）只保留舊設定，不改變 91d 新流程的 FTW／Digest 分流。
3. 下一次 Digest push 是 2026-12-28 07:00；目前 19:00 剛完成第一次實際推送。
4. Auto retention 第一次執行是 2026-12-28 04:00；本次只做 dry-run，尚未實際 prune 舊 sessions。
5. `hermes-session-archive` 不在 3 天 auto retention 內（手動 archive）。
6. FTW／新 Digest 自動 P2 的 live 首次路徑仍待下一個命中驗證（見 §9）。
