# cron 治理（D14 / D15 / D16 / D21，M3–M4 實測）

> **2026-12-27 更新（91d 情報新流程；只套用 91d）**：
> - `91d908e7d563` 改 **every 3h**；原「掃描→watchlist 命中→立即 P2」改為 **M 完成後 `intel_store.py intake`**：FTW 即時、watchlist 進 Digest、其餘 Disposal。
> - 新增 no-agent jobs：`c0873d88e5f1` Digest Push (91d) `0 7,19 * * *`（全部 active，不設 5 條上限）；`d45d114d1753` Auto investigation expiry (3d) `0 4 * * *`。
> - 退役並 pause：`4e1a92d56868` 繁中後置過濾器、`f1d2e3a4b5c6` Fallback Digest Queue；`pushed_items`／`auto_routing_pending`／fallback queue 退役（fallback 173 條轉 Disposal metadata）。
> - 保留：`81910c46118d` watchdog 30m、`c0921a907465` max_tokens 每日 09:00。`agent.max_tokens` legacy 設定已移除；gufo-35b 上游 max_output=131072。
> - **M/M2 owner 校正（2026-12-27 晚間）**：M/M2 wake 進主 secretary；91d cron 只建 P 派掃描；FTW immediate 由主 secretary 交付。詳 [`intel-91d-ownership-silent-guard-20261227.md`](intel-91d-ownership-silent-guard-20261227.md)。
> - **Silent guard**：gateway 對 internal notification / kanban wake 套用寬鬆 `[SILENT]`；舊繁中後置過濾器仍退役，不復活。
> - **失敗／掛起監控（2026-12-27 晚間）**：`Digest Push` c0873d88e5f1、`Auto retention` d45d114d1753 的 `failure_deliver=feishu`；`81910c46118d` 改名 `cron-health-watchdog`（`cron_health_watchdog.py`，30m），監控 91d／Digest Push／Auto retention 的狀態、stale execution、逾期排程與 watchlist/intel JSON；watchdog 本身 `failure_deliver=feishu`。
> - **FTW live 驗證（2026-12-27 21:34）**：CNN lead article one-shot target 經 91d → probe → intake → P2 → M2 → fulfill 全鏈完成，owner 即時收到報告；FTW list 清空，Disposal 180。
> - 細節與 live 驗證：[`intel-91d-ftw-digest-disposal-20261227.md`](intel-91d-ftw-digest-disposal-20261227.md)。**不要套用到其他 cron job**，除非主人特別指定。
>
> **2026-12-13 更新（官方邊界）**：
> - **Cron 屬於 agent（profile）邊界**：每個 profile 自己的 `cron/jobs.json`；job 使用該 profile 的 model/credentials/delivery。官方明確 profile clone **不複製 cron**（避免同一 job 被兩個 gateway 跑兩次）。
> - **模型解析**（每次 fire）：per-job pin → `cron.model`/`cron.model_provider` → profile 主模型（`model.default`）→ `HERMES_MODEL`/trial。
> - **不要重複**：不要在兩個 profile 各放一份同一 job。
> - **路由標籤**：`[cron-route: coordinator]`（預設，派 P）／`[cron-route: secretary-direct]`（只限格式/語氣/Lark 操作/唯讀監控）／`no_agent`。
> - **模板**：`skill cron-prompt-templates`；91d Template D（cron 只掃描派 P；M/M2 由主 secretary 處理）。
> - **清理**：disabled/completed 舊 chain 追蹤 job 要刪；`cron doctor` 只掃所選 profile（`hermes -p <p>`）。

> **2026-12-19 更新（v1.0.7 升級冒煙＋cron 處置實測）**：
> - **deliver 值格式**：`deliver` 合法格式是 `<platform>`（profile home channel，如 `feishu`）或 `<platform>:<chat_id>`；`platform:oc_...` 不合法（`platform` 被當平台名）。
>   修法 `hermes cron edit <job_id> --deliver feishu --failure-deliver feishu`；`failure_deliver` 也要一起改。
>   驗證＝有輸出的 fresh run 顯示 `delivery=delivered`。
>   實測：watchdog job `81910c46118d` 修復後驗證 delivered。
> - **doctor known gotcha**：修正 deliver 後 `cron doctor` 會繼續報舊 `last_delivery_error`，直到下一次有輸出並實際送達的 run；silent run 不會清掉它——不要據此反推「沒修好」。
> - **升級 draining artifact**：手動 `hermes update` 期間 gateway draining（`update_paused`）使排程 job 的 last run
>   失敗（`GatewayUnavailableError: Gateway draining: update_paused`）——非 regression，下次排程或手動 fresh run 自愈。

> **2026-12-20 更新（default profile 同類修復）**：
> - default `kanban-report-watchdog` job `a323c2a3be84` 的 `deliver`/`failure_deliver` 原本也是 `platform:oc_...`；已改為 `feishu`。
> - default 的 `FEISHU_HOME_CHANNEL` 就是原本目標 `oc_477...`，所以 `feishu` 等值送到同一 chat。
> - 修正後連續 silent run（board 沒有 active card），待下次有輸出時驗證 delivered；`cron doctor` 會留舊錯到那時。

**適用 hermes-agent v1.1.1（2026-12-27 校正）**。cron 入口 owner = **secretary**；雙檔 rss 種子 + governance audit cron；排程任務走同機序列（不用 A2A）。Gateway 現行架構見 `gateway-multiplex.md`（default-profile multiplexer 統一服務 9 profile，secretary 無獨立 service）。

## cron 雙檔（D14，secretary 沙盒目錄）

```text
~/.hermes/opc/secretary/
├── rss_seeds.json          # 正式，唯讀排程用
└── rss_suggestions.json    # 影子建議（不進 Runes）
```

- 刻意**不進 Runes**：降治理重量換機讀性。
- 範例見 `editions/opc-personal/config/rss_seeds.json.example`。

## 排程任務流程（D21，同機序列）

```text
cron(owner=secretary) -> secretary 組 brief -> coordinator -> 同機序列 researcher/writer
                    -> secretary 推 Lark card
```

- **不用 A2A**（同機；跨機才用，見 a2a-expansion-pi5）。
- 現行：91d 情報掃描 every 3h + 07/19 Digest push + 04:00 auto retention；M/M2 由主 secretary 處理。

## pre_approved tag（D15）

- jobs.json `approval_state: pre_approved`：排程任務走免審批通路。

## governance audit cron（D16）

- **頻率 per-job 可配置**（非固定週五）。
- 流程：coordinator 比對 seeds/suggestions → Lark 互動卡片 [批准更新]/[駁回] → 點批准才喚 builder 寫入 `rss_seeds.json`。

## M3 實測結果（cron 遷移）— 歷史（2026-08-14，已被 multiplex 取代）

> ⚠️ 以下為 M3 舊架構記錄，**現行架構已改走 default-profile multiplexer**（見 `gateway-multiplex.md`）。保留此段作為演進史。

- default gateway 停用；secretary gateway 啟用（`hermes-gateway-secretary.service` + systemd linger）。
- cron 2 jobs 遷移至 secretary，正常排程推送（21:34 run ok）。
- Feishu 設定（`.env` FEISHU_*）+ plugins（feishu/plur/rtk-rewrite）+ approvals/security 已複製 secretary。

## 現行架構：multiplex（2026-09-27）

- `hermes gateway migrate --multiplex` → `gateway.multiplex_profiles: true`。
- default multiplexer（`hermes-gateway.service`，systemd user）統一服務全部 9 profile，含 secretary。
- secretary 獨立 gateway service 已 stop + uninstall；cron jobs 仍 owner=secretary（執行形態不變）。
- 詳 `gateway-multiplex.md`。

## 設定腳本

```bash
bash scripts/setup-feishu-gateway.sh    # secretary gateway 接管（env 複製 + plugins + approvals + cron 遷移）
bash scripts/jobs-json-init.sh          # jobs.json 初始化（含 approval_state 欄）
```

## 驗證（M3–M4 PASS）

- secretary gateway Lark websocket 連線成功。
- cron 端到端 succeeded + deliver origin。
- approvals/security 同步 secretary。
