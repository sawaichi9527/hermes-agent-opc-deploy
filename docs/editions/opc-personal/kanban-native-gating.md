# Kanban Native Gating（2026-12-13）

**適用**：hermes-agent v1.0.0（本機 `2e0157dd93`）＋ multi-profile OPC（secretary / coordinator / worker profiles）。
**取代**：`kanban-dispatch.md` 的「coordinator 活 run 輪詢」段落；該文件保留歷史。

## 1. 為什麼不再輪詢

舊 chain 讓 coordinator 在一個活 run 裡 `heartbeat` 等子卡，run 可存活 ~25 分鐘，佔住一個 worker slot。hermes 原生已有 dependency gating，不需要輪詢：

- `kanban_create --parent` / `kanban_link`：parent 全部 `done`/`archived` 後，dispatcher 才把 child 從 `todo` 升為 `ready`。
- 子卡 terminal 事件（completed/blocked/gave_up/...）由 notifier 送給訂閱者。
- `kanban_complete(artifacts=[...])` 會把 scratch 檔複製到 durable storage。

## 2. 卡拓樸

```
P（secretary 建，assignee=coordinator）
 ├─ W1..Wn（coordinator 建；inherit P 的訂閱）
 └─ M（coordinator 建，parents=[P, W1..Wn]；最終 merge 卡）
```

- **P**：派工卡。coordinator 建 W/M 後 `complete P`，result 寫 `dispatched; final=<M>; workers=…; eta=…`。
- **W**：worker 卡；只做被交付的工作。
- **M**：merge 卡；W 全 done/archived 後 dispatcher 自動喚醒 coordinator 做驗收與合併。

## 3. 訂閱路由（重要限制）

`kanban_notify_subs` 的 PK 是 `(task_id, platform, chat_id, thread_id)`：同一張卡、同一個 chat 只能有一個 notifier。

| 卡 | 建議訂閱 | 原因 |
|---|---|---|
| P | secretary `notify+wake` | 派工 ack（使用者可見） |
| W | secretary `notify`（passive） | 只做監控；不要讓 secretary 處理 W |
| M | secretary `notify+wake` | 最終回報 |

**Profile routes 限制**：若 gateway 的 `profile_routes` 把該 chat 固定給 secretary，`--notifier-profile coordinator --delivery-mode wake` 會 undelivered（gateway 會警告）。因此：

- 不要依賴 coordinator chat wake。
- W 失敗由 **watchdog 建復原卡 R**（assignee=coordinator），dispatcher 用正常卡片喚醒 coordinator。
- 這是「系統 → 經理」，不是 profile 之間直接溝通。

## 4. coordinator 的兩個 run

### Dispatch run（P）

1. 讀 P brief、驗收、交付路徑、是否指定 aeon/opencode。
2. 用 `kanban_create` 建 W（assignee 依任務），body 含目標／驗收／交付路徑／繁中。
3. 建 M，`parents=[P, W…]`，body 寫 merge 規則。
4. 把 W 訂閱改成 secretary `notify`（passive）；把 M 訂閱設回 secretary `notify+wake`。
5. `complete P`，result 含 `final=M`；**結束 run**。

### Merge run（M）

1. 讀 W 的 result/artifacts/comments。
2. 驗收；必要時 `kanban_block M`（交回人類/secretary）。
3. `complete M`，帶 summary + `artifacts`。

## 5. 失敗與復原

| 情境 | 處理 |
|---|---|
| W `blocked/gave_up` | M 保持 gated；watchdog 建 R（coordinator）→ 決定 unblock / archive / reassign / 升級 aeon-builder / 改派 opencode-researcher |
| W `archived` | gating 視為滿足，M 會自動 promote（放棄該 W） |
| coordinator dispatch run 失敗 | P blocked；secretary 收到 terminal event，建 R |
| M 驗收失敗 | `kanban_block M`；secretary 回報主人 |

**Watchdog 是必要補償**：官方 notifier 只送 terminal events，抓不到「活著但無進度」與「M 卡被失敗的 parent 卡住」。`scripts/kanban-report-watchdog.py` 每 5 分鐘掃 running 無心跳、gated、ready 未 claim；gated 時建 R。

## 6. 併發與設定

| Knob | 值 | 說明 |
|---|---:|---|
| `kanban.max_in_progress` | 3 | 全域 worker 上限（不含 secretary 互動） |
| `max_in_progress_per_profile` | leaf 2；coordinator/secretary 1 | 允許兩個同角色 worker 平行 |
| `delegation.max_concurrent_children` | 1 | 不讓 worker 內 delegate 繞過 board |
| `dispatch_interval_seconds` | 30 | 每個 hop 最多 30s |

Gufo 端是 6 sessions（4 基本 + 2 壓縮保留），所以 worker 上限 3、secretary 1，合計 4。

## 7. 實測

- 成功鏈：P done → W done → M done；P/M 訂閱 secretary，W passive。
- 失敗/復原鏈：W blocked → M gated → watchdog R（coordinator）→ archive W → M promoted → done。
- 強制 watchlist 命中：P2 由 coordinator 建立、dispatcher 29s 認領、34s 完成 test-only 卡。

## 8. 相關

- `cron-governance.md`：cron 只觸發、不自己做研究。
- `lark-boundary.md`：Lark 只在 secretary。
- `skill-allocation.md`：`chain-protocol`、`kanban-worker-contract`、`cron-prompt-templates`。
