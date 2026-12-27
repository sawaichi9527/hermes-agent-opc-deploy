# Hermes Agent 升級驗證記錄（OPC-PERSONAL）

- **日期**：2026-10-22
- **升級前 baseline**：v0.22.0+119.canary（git checkout，2026-09-24）；deploy repo 鎖定 v0.21.5
- **升級後**：**v0.22.4 · stable**（git release commit `4d04303818b6`）
- **方式**：`hermes update --yes`（git pull + 重裝 venv + 重啟 gateway），重啟 PC
- **健康狀態**：✅ 全部通過（版本/gateway/9 profile/schema/v32/Lark/cron）
- **可重複檢查 skill**：`hermes-upgrade-verify`（devops 分類）
- **最新記錄**：§8 — 2026-12-27 v1.0.7→v1.1.1 升級（成功）＋ Firecrawl patch 還原、OV v0.6.0/plugin 3.0.7
- **每次 update 必重打本地 patch**：`firecrawl-v2-provider.patch`、`silent-guard-internal-wake-20261227.patch`（`patches/apply-local-patches.sh`；smoke 見 `post-upgrade-checklist.md` §0b）。

---

## 1. v0.22.1→v0.22.4 對 OPC 架構的影響評估

deploy repo 定義的 8-profile 架構（SOUL / routing / kanban / OpenViking / Runes）**活在 repo 自己的 `config/`、`editions/`、`scripts/`**，不是 hermes-agent 核心碼。更新核心不會覆寫你的 profile 定義。真正的風險在於 **v0.22.3 是一個未文件化的大滾動（~620 PR / 2,911 commits）**，直接動到架構依賴的領域。

### 三項最實質的變動

| 變動 | 影響領域 | 對你們架構的意義 |
|---|---|---|
| **State schema v31→v32**（`hermes_state_common.py`） | session store | 新增 `runtime_epoch`、`session_admissions`、`worker_executions`、`worker_receipts`。官方註解為 **additive、開檔自動 catch-up**，舊版本「永遠不會拒絕 newer schema」。→ 自動補表，先備份 state.db |
| **Multiplex in-place switch 重構**（`gateway/`，整批 commit） | default multiplexer（你們的核心） | 「serialize the in-place multiplex switch with reconcile」、「honour `gateway.auto_multiplex_migration=false`」。這些是把不穩機制修好，代表尚未 settle。**更新後要實際測多 profile 切換** |
| **Kanban worker delegation + cron authority** | dispatch / governance | `delegate_task` works in Kanban workers through owner-reserved children；cron 加 `scheduler_authority`/`scheduler_gateway_gate`。→ 直接影響 kanban-dispatch 與 cron-governance |

### 各版本風險分佈

| 版本 | 對架構影響 |
|---|---|
| v0.22.1 | **低**（多為 plugin catalog + gateway 內部 canonical authority 重構） |
| v0.22.2 | **中**（model seed 重構 + gateway boot 修復 + state 開變） |
| **v0.22.3** | **高（實質）**（schema v32 + multiplex switch 重構 + worker/cron authority） |
| v0.22.4 | **低**（Desktop UX 修補，不碰核心） |

### 結論

v0.22.2→v0.22.3 是狀態層 + gateway + worker 的大重構（4206 檔），變動砸在你們的 multiplex / session state / kanban dispatch / cron governance 四個領域，但多描述為 **additive/bugfix**。真正的未知數是 v0.22.3 未文件化滾動——需實際比對 deploy 依賴才能 100% 確定。

---

## 2. 升級 procedure（editable 安裝，已實測通過）

**安裝方式確認**：git checkout 原始碼 + `pip install -e .` editable 裝進獨立 venv（`/home/eye/.hermes/hermes-agent/venv`，Python 3.11）。不是純 git 跑源碼，也不是普通 pip 安裝。

### 一般使用者一行（推薦）
```bash
hermes update --yes      # 自己 pull git + 重裝 venv + 重啟 gateway
```
想鎖定 stable tag：`hermes update --channel stable --yes`

### 完整手動序列（開發者式，了解每步用）
```bash
# 0. 備份 state.db（schema v31→v32）
cp ~/.hermes/state.db ~/.hermes/state.db.bak-$(date +%Y%m%d)
# 1. 讀取檢查（不改東西）
hermes update --check
hermes update --plan
# 2. git 拉到目標版本
cd /home/eye/.hermes/hermes-agent && git fetch origin && git checkout main   # 或 git checkout v0.22.4
# 3. 重裝 editable（關鍵：讓 metadata+依賴跟 code 同步）
/home/eye/.hermes/hermes-agent/venv/bin/pip install -e . --no-deps
/home/eye/.hermes/hermes-agent/venv/bin/pip install -e .
# 4. 重啟 gateway（會中斷 secretary Lark 連線幾秒）
systemctl --user restart hermes-gateway
# 5. 驗證
hermes --version && hermes gateway status
```

> ⚠️ `hermes update` 會重啟 `hermes-gateway.service`，過程中 Lark 中斷幾秒。想延後重啟加 `--no-gateway-restart`，完再手動 restart。

---

## 3. 升級後驗證結果（2026-10-22 實測）

| 項目 | 結果 |
|---|---|
| **版本** | v0.22.4 · stable，git 在官方發布點 `4d04303818b6` ✓ |
| **Gateway** | default multiplexer running（PID 2027），重啟後自動起來、enabled ✓ |
| **9 Profile serve** | default + aeon-builder / builder / coordinator / opencode-researcher / researcher / runes-holder / secretary / writer ✓ |
| **Parked profiles** | `{}` 空，沒有被 park 的 ✓ |
| **Schema v32** | `session_admissions`/`worker_executions`/`worker_receipts` 三表都在（遷移成功）✓ |
| **Feishu/Lark** | `state: connected, error_code: null, needs_attention: false` ✓ |
| **Cron scheduler** | ticker 心跳正常、`doctor found no issues`、5 job active ✓ |

### Cron 冒煙測試（v0.22.3 authority/gating 路徑）
觸發 agent job `定向情報推送`（91d908e7d563）：直接觸發 → 派工 → **completed** → 產出 ~9KB 真實情報報告（`2026-10-22_17-07-05.md`）。no-agent 過濾器 job 17:00 completed。無新 incident（只有 10-14 舊 resolved）。

> **Gotcha**：手動 `hermes cron run` 若用 foreground CLI 且超時/提前退出，owner 丟失 → 執行標 `failed: Fire claim ownership lost` / `unknown`。**這不是 v0.22.3 regression，是觸發方式 artifact**。乾淨做法：`terminal(background=true, notify_on_complete=true)` 讓 owner 活到跑完，或直接看定時跑（`source=builtin`）history。

### 無害 cosmetic note
`pip show` / `importlib.metadata` 可能回報 `0.0.0` 或舊版（本 repo pyproject `version="0.0.0"`，實際版本由 git tag 動態推導）。**執行碼以 `hermes --version` + git describe 為準**，metadata 落後不影響運行。

---

## 4. 快速驗證序列（未來更新後跑這組，全部讀取）

```bash
HM=/home/eye/.hermes/hermes-agent/venv/bin/hermes
$HM --version | head -1                                   # 版本
cd /home/eye/.hermes/hermes-agent && git describe --tags  # 發布點
$HM gateway status                                        # multiplex
grep -oE '"served_profiles"[^]]*|"parked_profiles"[^}]*}' ~/.hermes/gateway_state.json
$HM cron status | head -6; $HM cron doctor | head -3     # cron 健康
```

完整指令、每項預期結果、cron 冒煙細節見 skill **`hermes-upgrade-verify`**（devops 分類）。

---

## 5. 更新前檢查清單（下次升級直接用）

- [ ] 備份 state.db：`cp ~/.hermes/state.db ~/.hermes/state.db.bak-$(date +%Y%m%d)`
- [ ] 確認 `multiplex_profiles: true` 仍在 `~/.hermes/config.yaml`
- [ ] 跑 `hermes update --check` + `--plan`（read-only）
- [ ] 升級後用 §4 序列驗證；agent job 冒煙建議 background 觸發
- [ ] 有任何 profile 被 park = 該 profile state.db 打不開，需排查

---

## 6. v0.23.6 升級自檢記錄（2026-12-06，secretary 實測，全 PASS）

- **升級前**：v0.23.5（deploy repo 當時對齊 v0.23.2 docs）
- **升級後**：**v0.23.6 · stable**（local commit `a6d60eda2aa6`，2026-12-04 22:41 checkout）
- **自檢時間**：2026-12-06 00:26
- **架構變動**：新增 `tools/toolsets.py` 解析層、平台移出 core 外掛化（`tools/` 322 檔、−67,313 行）；本地 compactor（127.0.0.1:1936）移除。細節見 `hermes-upgrade-v0236.md`。

### 6.1 自檢結果

| 項目 | 結果 |
|---|---|
| **版本** | v0.23.6 @ `a6d60eda2aa6`、git on-tag、tree clean（僅已知 `.bak`）、diff 空（R3 ✓） |
| **Gateway** | active；9 profiles served / 0 parked；feishu connected（error null）✓ |
| **Cron** | ticker 21s、doctor clean（6 active jobs）、model pins = 0（R6 ✓） |
| **Kanban** | `max_in_progress_per_profile=1`、`dispatch_in_gateway=true`、60s ✓；janitor 乾跑 "nothing to do" ✓ |
| **LM Studio .217** | 恰好 1 個模型載入（qwen4-35b-a3b-abliterated-ud = 現行主模型）✓；fallback 頂層 OK（→ aeon @ .215）✓ |
| **Toolsets** | feishu 16 toolsets → 24 tools（terminal/skills_list ✓）；cli 20；telegram 17；homeassistant 1（未使用） |
| **壓縮** | global + 6 本地 profile provider=main / timeout=300 / max_tokens=32768 / 無 threshold_tokens ✓；aeon-builder + opencode-researcher 無 max_tokens（設計如此）✓ |
| **Schema v32** | 三表 OK ✓；secretary profile 24h tool rows = 225（最新 = 當前時刻）→ feishu 工具鏈正常 ✓ |

### 6.2 與新檢查點的融合說明

上表自檢項已全數融入 `post-upgrade-checklist.md`，之後每次 `hermes update` 依該清單執行即可：

| 本次自檢項 | 對應清單位置 |
|---|---|
| feishu 工具集解析 > 0（24 tools） | §4「平台工具集解析」（`_get_platform_tools` 指令） |
| 壓縮 provider=main / 無 threshold_tokens / timeout 300 | §4「壓縮設定」 |
| `agent.max_tokens: 32768`（7 份本地設定） | §4「`agent.max_tokens`」 |
| cron model pins = 0（R6） | §4「cron 釘選掃描」 |
| fallback 頂層（aeon @ .215） | §4「`fallback_providers` 是頂層 key」 |
| git tree clean / diff 空（R3） | §4「R3 重複行檢查」 |
| janitor 乾跑正常 | §1「janitor 乾跑」 |
| LM Studio 載入狀態 + 主模型抽測 | §6「驗證收尾」（`/api/v0/models` 的 `state` 欄） |

### 6.3 附註（如實標注）

| # | 附註 |
|---|---|
| ① | `compaction-metrics.jsonl` 最後一筆為 2026-11-30（舊 backend `compactor-4B(local)`）——**新壓縮路徑尚未觸發過**（觸發點 172,032 高，無 session 達過），待觀察；第一次觸發後檢查該檔 `backend` 欄位 |
| ② | qqbot plugin 顯示 enabled，與 2026-12-05 handoff「已停用」記錄不符（handoff §2.7 記 22:42 已 `hermes plugins disable`）——狀態來源待查（`hermes plugins list`） |
| ③ | `feishu_doc` / `feishu_drive` 不在靜態 toolset 解析結果（總數 24 相符）——外掛工具動態註冊，運行時可用，非設定缺口 |
| ④ | cron incidents 12 個全是 9 月舊帳，無新 incident |

---

## 7. v1.0.3→v1.0.7 手動升級冒煙記錄（2026-12-19，全 PASS）

- **升級前 baseline**：v1.0.3（deploy repo 當時基準）
- **升級後**：**v1.0.7 · stable**（commit `364f6582025d`）
- **方式**：主人手動 `hermes update`；secretary 依 `hermes-upgrade-verify` skill 跑完整冒煙
- **健康狀態**：✅ 全部通過

### 7.1 冒煙結果

| 項目 | 結果 |
|---|---|
| Gateway | 9-profile multiplex 正常 ✓ |
| Schema | 三表（session_admissions／worker_executions／worker_receipts）✓ |
| Feishu plugin | enabled、websocket connected ✓ |
| LiteLLM 路由 | chat completions 實測 200 ✓ |
| Firecrawl patch | already-applied（`hermes update` 未蓋掉）✓ |
| SearXNG／Firecrawl | 200 ✓ |
| web_extract | 實測通過 ✓ |
| Skills | `skills list` 30 enabled ✓ |
| Skill 測試層 | 128/128 全過 ✓ |

### 7.2 升級 artifact：gateway draining 使排程 job last run 失敗（非 regression）

手動升級期間 gateway 會 draining（`update_paused`）。此時觸發的排程 job，其 last run 會失敗：

```text
GatewayUnavailableError: Gateway draining: update_paused
```

- **非 regression**：升級完成、gateway 恢復後，下次排程或手動 fresh run 自愈。
- **驗證方式**：`hermes cron runs <id>` 看 history ＋ `hermes cron doctor`；必要時手動 `hermes cron run <id>`，確認 success 且 `delivery=delivered`。

### 7.3 cron deliver 格式（本回合實際修復）

`deliver=platform:oc_...` **不合法**：`platform` 會被當成平台名稱。合法格式是 `<platform>`（該 profile 的 home channel，如 `feishu`）或 `<platform>:<chat_id>`（可再加 `:thread_id`）。

- **修法**：`hermes cron edit <job_id> --deliver feishu --failure-deliver feishu`
  - `deliver` 與 `failure_deliver` 都要改；只改前者會留下一樣的壞目標給失敗通知。
- **驗證**：有輸出的 fresh run 顯示 `delivery=delivered`。
- **Known gotcha**：修正後 `cron doctor` 會繼續報舊 `last_delivery_error`，直到下一次**有輸出並實際嘗試送達**的 run；silent run（`delivery=nothing sent`）不會清掉它——不要據此反推「沒修好」。
- 實測：
  - secretary watchdog job `81910c46118d`（2026-12-19）：`deliver=feishu` 後驗證 delivered。
  - default watchdog job `a323c2a3be84`（2026-12-20）：`deliver`/`failure_deliver` 由 `platform:oc_477...` 改為 `feishu`；default 的 `FEISHU_HOME_CHANNEL` 即原本目標 chat。當下 watchdog 無 active card，fresh run 為 silent，待下次有輸出時驗證 delivered；doctor 會留舊錯到那時。

### 7.4 LiteLLM key 位置（冒煙腳本 401 陷阱）

- 主模型 key 存於**各 profile `.env`** 的 `HERMES_CUSTOM_192_168_23_217_1235_API_KEY`（變數名含 LiteLLM endpoint）。
- 主 `~/.hermes/.env` **無** `OPENAI_API_KEY`。
- 冒煙腳本讀錯檔（只讀主 `.env`）會 401；檢查 LiteLLM 路由時要讀 profile 層 `.env` 的該變數。

### 7.5 工具鏈陷阱（agent 執行層）

1. **Secret 遮罩摧毀 `XXX_KEY=*** 形式的腳本內容**：以 bash heredoc／echo 寫入含 `XXX_KEY=*** 的檔案時，agent 執行層的 secret 遮罩會改寫內容——`$(...)` 變成 `***`、正則 `(.*)` 被吃掉。**解法**：改用 write_file 工具或 Python（`line.split("=")` 解析），或避開 `_KEY=<value>` 命名；寫完後以 grep／diff 驗證內容未被遮罩。
2. **系統 `python3` 無 `yaml`**：staged 系統 Python 3.14 無 `yaml` 模組；config 檢查腳本要用 hermes venv python：`/home/eye/.hermes/hermes-agent/venv/bin/python`。

## 8. v1.0.7→v1.1.1 升級記錄（2026-12-27）

- **第一次嘗試**：01:16:34 開始，等待 in-flight managed run（`47362`）；gateway 暫停、本地 Firecrawl patch 被 stash；01:34:13 failed（pre/post 仍 1.0.7）。
- **重試**：01:34:51 → 02:03:22，receipt `outcome: success`；pre `364f6582025d`（v1.0.7）→ post `4f19896848cf`（v1.1.1）；gateway restart 成功、無 failed unit；8 個 profile config v59→v61。
- **Update 期間**：`.217` 主模型被停用讓 in-flight run 結束；`pre_update_backup` skipped（`updates.pre_update_backup=off`）；release-history tag fetch 30s timeout；Node 下載偏慢；TUI/web build 成功。
- **更新後**：Firecrawl local patch 仍在 stash，手動 `git stash apply` 還原；重啟 gateway；`web_extract` one-shot 回 `Example Domain`。
- **OV 0.6.0**：server v0.6.0、plugin/bridge 3.0.7、MCP 18 tools；既有資料保留；plugin catalog 仍 pin 3.0.2，暫勿執行 plugin update。詳 `openviking-v0.6.0-upgrade-20261227.md`。
- **備註**：gateway 重啟 drain 180s（0 active agent）後才完成；Lark 於新 PID 連線。`.217` 恢復後 model chat 與 web_extract smoke 通過。
