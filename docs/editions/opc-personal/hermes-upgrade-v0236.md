# hermes upgrade v0.23.6 — 平台工具集靜默變空、壓縮架構變革、輸出預算與 fallback 對齊

**適用 hermes-agent v0.23.6**（2026.9.24 · stable，local commit `a6d60eda2aa6`，2026-12-04 22:41 checkout）｜記錄日期：2026-12-06
**背景**：v0.23.6 是大滾動更新——`tools/` 322 檔變動（−67,313 行）、平台移出 core 外掛化、新增 `tools/toolsets.py` 解析層。本次升級踩到四個結構性陷阱：**Feishu 平台工具靜默變空（最大陷阱）、壓縮架構變革、reasoning 模型輸出預算吃光、fallback key 位置陷阱**，並在 2026-12-05 事故中歸納出六條維護規則（R1–R6）。本文記錄問題→根因→修法→驗證，作重灌與接手參考。自檢記錄見 `hermes-upgrade-verify.md` §6。

---

## 1. 最大陷阱：平台工具集靜默變空（Feishu 0 工具）

### 1.1 症狀

Feishu 對話中，模型只「說要做」而不執行——輸出 `Bash: ls -la /home/eye/.hermes/skills/ ...` 這類文字後，LM Studio 端**沒有任何 prefill/decode**：hermes 把那個 `finish_reason=stop` 當成最終答案。**全程不報錯。**

### 1.2 根因

| 層 | 事實 |
|---|---|
| v0.23.5 → v0.23.6 | v0.23.5 **沒有** `tools/toolsets.py`；v0.23.6 新增這一層，平台預設工具集改成複合名 `hermes-<platform>` |
| feishu 移出 core | feishu 外掛只註冊了 `feishu_doc` / `feishu_drive` 兩個**工具**，沒有註冊**複合工具集** |
| 解析結果 | `resolve_toolset('hermes-feishu')` → **空集合** → `agent.tools = []` → 模型收到 0 個工具，只能「講得像有工具」 |

各平台解析結果對照（2026-12-05 稽核實測）：

| 平台 | 預設設定 | 解析出的工具數 |
|---|---|---|
| telegram / discord / weixin / qqbot | `hermes-<platform>` | 41–43（複合有註冊） |
| **feishu** | `hermes-feishu` | **0** |
| **homeassistant** | `hermes-homeassistant` | **0**（同一個缺口；使用者確認未使用，故不補設定） |
| cli | 明確清單（`platform_toolsets.cli`） | 31 |

CLI 不受影響，因為 `platform_toolsets.cli` 有完整清單——**CLI 正常不代表 gateway 正常**。

時間軸（不是當天改壞的，也不是模型問題）：

| 時間 | 事件 |
|---|---|
| 2026-08-15 起 | Feishu session 累積 **5,641 次**工具呼叫 |
| 2026-12-04 22:41 | `git reflog`：checkout 到 `a6d60eda`（v0.23.6） |
| 2026-12-04 22:58 | 仍有一次 Feishu session 正常（70 次工具）——但那是 **12-01 建立的舊 session 續接**，沿用舊工具快照 |
| 2026-12-05 | 新開的 7 個 Feishu session **全部 0 工具** |

### 1.3 修法

在 7 份設定（default + 6 profiles）加入明確的 Feishu 工具集：

```yaml
platform_toolsets:
  feishu:
    - skills
    - terminal
    - file
    - web
    - memory
    - todo
    - session_search
    - browser
    - code_execution
    - vision
    - delegation
    - cronjob
    - feishu_doc
    - feishu_drive
    - connections
    - clarify
```

驗證（2026-12-06 自檢）：`_get_platform_tools(cfg,'feishu')` → 16 個 toolset → **24 個 tools**（含 `terminal`、`skills_list`）。備份：`*.bak-20261205-feishu-tools`。

> ⚠️ 注意：`feishu_doc` / `feishu_drive` 不會出現在靜態 toolset 解析結果（2026-12-06 自檢總數 24 相符）——它們是**外掛工具、動態註冊**，運行時实际可用；不要誤判為「設定漏了」。

### 1.4 判斷法（比看模型回覆可靠）

查 session 的 `messages` 有沒有 `role='tool'`：

```bash
# 實際 session store 是 per-profile state.db：
sqlite3 ~/.hermes/profiles/<name>/state.db \
  "SELECT COUNT(*) FROM messages WHERE role='tool';"
# ⚠️ 全域 ~/.hermes/state.db 的 messages 是 legacy，不要用它判斷。
```

三條教訓：

1. **平台工具集是獨立設定**：`toolsets` / `platform_toolsets.<platform>` 決定每個介面拿到什麼工具；CLI 正常不代表 gateway 正常。
2. 複合工具集（`hermes-<platform>`）解析不到時會**靜默變成 0 個工具**——模型不會報錯，只會「講得像有工具」。
3. 重啟後若某平台忽然「只說不做」，先用平台工具矩陣比對該平台的工具數（檢查點已融入 `post-upgrade-checklist.md` §4）。

---

## 2. 壓縮架構變革

### 2.1 本地 compactor 移除

原 `llama-vk-compactor`（Qwen3.5-4B @ `127.0.0.1:1936`，ctx 32768）2026-12-05 移除（容器/映像/2.6 GB 模型刪除，`image prune` 回收 6.4 GB）。**本機 llama 已不承擔任何壓縮工作。**移除前 `auxiliary.compression` 仍指向 1936 → 每次壓縮先失敗一次再回退主模型；且主模型 `.217` 是單槽，會跟對話搶。

### 2.2 最終狀態：`provider: main` + 純比例門檻

```yaml
compression:
  enabled: true
  threshold: 0.75          # 256K 視窗 = 官方 floor（raise-only）
  # threshold_tokens 已移除（預設 null = 純比例）
auxiliary:
  compression:
    provider: main         # 跟隨該 profile 自己的主模型
    timeout: 300
```

- **`provider: main` = 「不要另外指定，跟主模型走」**——跟隨**該 profile 自己的**主模型（不是跟隨 default）。8 個 profile 統一為 `provider: main` / `timeout: 300`（2026-12-05 22:44）。每次換主模型，壓縮的執行模型都自動跟著換，不需要再單獨改一次。
  - aeon-builder → `aeon`（.215）；opencode-researcher → `deepseek-v4.1-flash`（opencode-go）；其餘 6 個 → `qwen4-35b-a3b-abliterated-ud`（.217）
- **`threshold_tokens` 移除**：原本的 `32000` 是配合已移除 compactor 的 32K 視窗，導致壓縮比建議值早約 6 倍觸發。設了它就變成「比例與此值取低者」、讓壓縮提早發生——**只在需要絕對上限時才設**。
- **觸發點**：`(262,144 − 32,768) × 0.75 = 172,032 tokens`（32,768 = `agent.max_tokens` 的輸出保留量；無輸出保留時為 `262,144 × 0.75 = 196,608`）。
- `hermes doctor` 把 `provider 'main'` 判為無法解析是**已知誤報**（Issue #132536，修復 PR #132539）；改用 `auto` 反而會踩 Issue #143315——**維持 `main`**。

> ⚠️ 待觀察：2026-12-06 自檢時 `~/.hermes/compaction-metrics.jsonl` 最後一筆仍是 2026-11-30（舊 backend `compactor-4B(local)`）——**新壓縮路徑尚未觸發過**（觸發點 172,032 很高，沒有 session 累積到那個長度）。第一次觸發後檢查該檔的 `backend` 欄位；若壓縮拖慢對話，把 `auxiliary.compression` 改指專用小模型（例如本地 1935），而不是改回另開服務。

### 2.3 壓縮三事實（R5）

1. **小於 512K 的視窗有 0.75 地板**（raise-only）：`_SMALL_CTX_WINDOW_LIMIT = 512_000` / `_SMALL_CTX_THRESHOLD_PERCENT = 0.75`。官方文件兩處舊敘述「262,144 × 0.50 = 131,072」與程式碼不符——**以程式碼為準**。
2. **摘要模板有 14 個區段**（`_summary_template_sections`），含 `Errors & Fixes`、`Critical Context`、lean session log、`Pruned Skills`。不要用硬編子集覆寫它——先前本地補丁 `_COMPACTOR_MANDATORY_FORMAT` 硬編 8 個標題、漏了 2 個區段，本次升級已還原 `agent/context_compressor.py` 回上游。
3. **`threshold_tokens` 只在需要絕對上限時設定**（見 2.2）。

---

## 3. `agent.max_tokens: 32768`（輸出預算被思考吃光）

### 3.1 症狀與根因

主模型反覆「無回覆」，最終升級為 fallback（aeon 接手）。用量證據（secretary profile）：6 次 API 呼叫、輸入 42,598 / 輸出 3,566（reasoning 2,948）→ **0 個可用內容**。不是連線失敗，是 **6 次重試都拿不到 content**。

對照實驗（同一句「檢查本機自行建立的 skill 清單」）：

| `max_tokens` | 結果 | content | reasoning |
|---|---|---|---|
| 256 | `finish=length` | **0 字** | 1,079 |
| 1024 | `finish=stop` | 107 字 | 336 |
| 4096 | `finish=stop` | **1,115 字** | 1,686 |
| 8192 | 正常 | — | — |

**機制**：Qwen4 是重 reasoning 模型，會先寫 1,000–1,900 字的思考；輸出預算太小時，思考就吃光額度，`content` 停在空字串，API 仍回 200。**hermes 主對話預設不送 `max_tokens`**（`agent.max_tokens` 未設），於是 LM Studio 套用自己的預設值（實測約 512–1024）→ 幾乎每次都被 reasoning 吃光。

### 3.2 修法

7 份本地設定（default + 6 個打本地後端的 profile）加入：

```yaml
agent:
  max_tokens: 32768
```

- `agent.max_tokens` 會流進請求建構（`max_tokens=agent.max_tokens`），同時作為壓縮時的輸出保留量（見 §2.2 觸發點）。
- **為什麼是 32768 而不是 8192**：unsloth 模型卡官方 benchmark 在 high 模式用 `max_tokens=12288`、仍有 5% 撞上限；社群實錄明言「調高到 16384」（預設 2048/4096 會讓思考陷入自我校驗迴圈、`finish_reason: length`、正文為空）；hermes Docker 範例設定對 thinking 模型用 65536。8192 太緊。
- **aeon-builder / opencode-researcher 刻意不加**——非 Qwen4 本地後端（DGX vLLM 遠端 / opencode-go 雲端），沒有這個題目。
- 備份：`~/.hermes/profiles/*/config.yaml.bak-20261205-qwen4` 等。

> 教訓：本地 reasoning 模型回空，先確認預算夠不夠（16384–32768），不要直接歸咎模型或 abliteration。先做**同提示的 A/B 對照**——abliterated 版與標準版同一基底（912 個張量中 834 個 byte-identical），輸出格式一致、差異在內容傾向（拒答率），「工具呼叫時 content 為空」是 agent 模式的正常行為。

---

## 4. `fallback_providers` 必須是頂層 key

- **放在 `model:` 底下完全無效**——hermes 只讀頂層 key。舊的 `model.fallback_providers: [nvidia]` 因此一直是靜默無效的（2026-12-05 20:58 發現）。
- 本機 fallback 鏈 = **aeon @ `192.168.23.215:1234/v1`**（2026-12-05 21:00 設定；`hermes fallback check --live` 通過，1080 ms）。
- 一律用頂層 key，並以 `hermes fallback list` / `hermes fallback check --live` 確認。
- 已知風險：`.215` 停機時，主模型失敗將無備援。

---

## 5. 六條維護規則（R1–R6，2026-12-05 事故歸納）

### R1 — 不要發明狀態；`archived` 是唯一的「終止但離板」

`tasks.status` 的合法值來自 `hermes_cli/kanban_workflow.py`：

```
DEFAULT_STATUSES = {triage, todo, scheduled, ready, running, blocked, review, done} | {archived}
```

- **不在清單裡的狀態會靜默落進 Todo**：看板渲染是 `columns[t.status if t.status in columns else "todo"].append(d)`。
- `archived` 是保留狀態（明文禁止當欄位）、預設被看板隱藏、**可逆**（`archived → triage/todo/ready`）、且在 `VALID_STATUSES` 內（CLI `--status` 篩得到、`update` 不會 raise）；歸檔是唯一無條件允許的轉移（`Workflow.can_move` 對 `dst == ARCHIVED` 直接回 `True`）。

> 判準：任何「這張卡不會再動了」的需求 → `hermes kanban archive <id>` + comment 寫原因，不要新增狀態、不要直接 UPDATE DB。

### R2 — 擴充功能不要住進核心；用外部腳本 + 公開 CLI + 唯讀 DB

原本的自動歸檔是 100 行核心補丁；現在是 `~/.hermes/janitors/kanban_abandoned.py`：

- 讀 DB **唯讀**（`file:...?mode=ro`）
- 動作走**公開 CLI**：`hermes kanban comment` / `hermes kanban archive`
- 放在 git checkout 之外 → `hermes update` 永遠不會碰它
- 乾跑為預設、`--apply` 才動作；systemd user timer 每 6 小時（`Persistent=true`）

判死條件（全部成立才歸檔）：`status IN ('blocked','unknown')` + `current_run_id IS NULL` + `claim_lock` / `worker_pid` 為空 + `last_heartbeat_at` 非空且超過 `--hours` + 近 `--hours` 無任何 `task_events` / `task_comments`（預設 24h）。歸檔前會留 comment 說明原因，並保留 `archived` 事件與 run outcome。

> 判準：想加自動化時，先問「能不能用 CLI 完成？」能就不要改核心。真的非改不可，把改動壓到最小並留測試。

### R3 — 任何本地修改都會被 update 的 stash/restore 處理，會產生靜默 bug

`hermes update` 遇到 local changes 時會 `stash → checkout 新 commit → apply`。若上游也改了同一處，就會疊成重複程式碼。實測實例：restore 後 `reclaimed.append(tid)` 出現兩次——不會報錯，只是讓 `Stale:` 清單重複列印、計數 ×2。

> 判準：**每次 `hermes update` 後必跑 `git status` + `git diff`**，特別檢查「同一行出現兩次」。v0.23.6 起核心零本地修改（還原的補丁保存在 `~/.hermes/patches/local-modifications-20261205/`：`context_compressor.patch`、`kanban_db_dispatch.patch`，可 `git apply` 回歸）；長期而言，本地補丁應逐步移到外部（R2）。

### R4 — 設定檔 vs 程式碼的生效語意不同

| 類型 | 生效方式 |
|---|---|
| `config.yaml`（含 `auxiliary.*`） | **每次呼叫讀取**，以檔案 mtime 失效快取 → 改完即生效 |
| Python 程式碼 | **程序記憶體內** → 必須 `hermes gateway restart` |
| 主模型（agent 建立時綁定） | 新 session 才生效；既有 session 保留舊模型 |

> 註：`_worker_config_snapshot()` 只影響 safe worker（子代理沙箱），不影響 gateway 主程序。

### R5 — 壓縮三事實

見 §2.3：0.75 地板（<512K 視窗 raise-only）／14 區段摘要模板／`threshold_tokens` 語義（只在需要絕對上限時設）。

### R6 — 換主模型時，cron 任務的 model 釘選不會跟著換

cron job 可以被 `--model` / `--pin` 釘在特定模型（user-owned），此時 profile 的 `model.default` 對它**完全無效**。實測實例：7 份設定切換並重啟後，使用者仍看到舊模型 `ornith-1.5-35b-a3b` 在跑——secretary profile 有 2 個 cron job 釘在 `ornith-1.5-35b-a3b@q4_k_m`（定向情報推送 / Forge Guardrails 專案追蹤）。

```bash
# 排查：找釘選
grep -n '"model"' ~/.hermes/profiles/*/cron/jobs.json
HERMES_HOME=~/.hermes/profiles/secretary hermes cron list     # 該 profile 的任務

# 修正：hermes cron edit 預設操作 default profile，
# 必須用 HERMES_HOME 指到目標 profile，否則會回 "Job not found"
HERMES_HOME=~/.hermes/profiles/secretary hermes cron edit <job_id> --unpin
```

`--unpin` 會清掉 model 與 provider，任務改為跟隨 `cron.model` → 主模型。目前全 profile 0 個釘選（2026-12-06 自檢）。

> 相關陷阱：`custom_providers` 條目也會帶 `model:` 欄位，但只在「session 明確選用該具名 provider」時才生效，不影響主模型路由——不過會讓 grep 結果看起來很嚇人。

---

## 6. LM Studio 端陷阱

| 陷阱 | 說明 |
|---|---|
| **模型層取樣預設優先於請求參數** | 客戶端送合法值也救不回來。實測：LM Studio 的 `Repeat Penalty` 被設成 0 → 所有請求 400 `Failed to initialize samplers: penalty_repeat must be finite and greater than 0`（llama.cpp 取樣器初始化錯誤，**發生在生成之前**，不是內容或預算問題），連明確送 `repetition_penalty: 1.0` 都同樣 400。修法：LM Studio → 該模型 → 推論設定 → **Repeat Penalty 改回 `1.0`** → 重新載入模型。Qwen4 官方取樣：temperature 1.0 / top_p 0.95 / top_k 20 / min_p 0.0 / presence_penalty 0.0 / repetition_penalty **1.0（不可為 0）** |
| **查載入狀態** | 用 `GET http://192.168.23.217:1234/api/v0/models` 看 **`state` 欄位**；`/v1/models` 只看得到可用清單、看不出載入狀態（且現在需要 Bearer token） |
| **`@quant` 後綴** | 是 **variant 選擇子**，不是獨立模型。`qwen4-35b-a3b@q4_k_m` 即使不在目錄中仍可推論，回應的 `model` 欄位是 base id。不要相信「不在清單 = 不存在」 |
| **Link peer（.207）** | `.217` 的模型目錄會**即時併入 Link peer 的模型**——「看到」不等於「在 `.217` 上」。API **沒有來源欄位**（`/api/v0/models`、`/api/v0/models/{id}`、`/api/v1/models` 全都沒有 host / peer / link 欄位）。辨識法：關掉 peer 後重新查目錄，消失的就是 peer 的；再用推論呼叫確認是否回 `Invalid model identifier ... not a downloaded model` |
| **串流 reasoning 分割** | LM Studio 會把回覆拆成 `reasoning_content` / `content`；若整段落在思考區，content 會是空的（已知問題 lmstudio-bug-tracker #1602） |
| **Qwen4 關思考** | `reasoning_effort: "off"` 會回 500（`Conflicting thinking settings`）；必須送 `chat_template_kwargs: {"enable_thinking": false}`；只認 `xhigh / high / low / off`（`medium` 等值會 500）。hermes 只在 Kimi / TokenHub 路由轉發 top-level `reasoning_effort`，**自訂端點（LM Studio）不會收到** |

---

## 7. 升級後稽核（v0.23.6 實測）

平台工具矩陣（2026-12-06 自檢；`post-upgrade-checklist.md` §4 已融入對應檢查點）：

| 平台 | 工具數 | 狀態 |
|---|---|---|
| feishu | 24（16 toolsets） | ✅ 本次修正後 |
| cli | 20 | ✅ |
| telegram | 17 | ✅ |
| homeassistant | 1 | ⚠️ 未使用、不補設定（日後要用，照 feishu 方式補 `platform_toolsets.homeassistant`） |
| api-server | 24 | ✅ |
| cron | 41 | ✅ |

> 註：各平台工具數在 2026-12-05 稽核與 2026-12-06 自檢兩次量測間有些微差異（量測口徑不同）；日常檢查點只要求「**feishu > 0**」，以 `post-upgrade-checklist.md` §4 的解析指令為準。

`hermes doctor` 其他處置（2026-12-05）：3 筆過時 `custom_providers` 條目已刪、orphan alias `nim-researcher` 已移除、`homeassistant` / `qqbot` 外掛已停用（⚠️ 2026-12-06 自檢發現 qqbot 顯示 enabled，與停用記錄不符，見 `hermes-upgrade-verify.md` §6.3 附註②）。

---

## 8. 重灌 / 接手檢查點

```bash
# 1. 版本與核心
hermes --version                                    # v0.23.6 · stable
git -C ~/.hermes/hermes-agent status --porcelain    # 應為空（僅已知 .bak）
git -C ~/.hermes/hermes-agent diff                  # R3：無「同一行重複」

# 2. 平台工具集（最大陷阱）
cd ~/.hermes/hermes-agent && .venv/bin/python -c "
from hermes_cli.config import load_config
from tools.toolsets import _get_platform_tools
cfg = load_config() or {}
print('feishu ->', len(_get_platform_tools(cfg, 'feishu')), 'tools')"
# 應 > 0（2026-12-06 實測 24）；= 0 → 照 §1.3 補 platform_toolsets.feishu

# 3. 壓縮與輸出預算
grep -c "threshold_tokens" ~/.hermes/config.yaml ~/.hermes/profiles/*/config.yaml
# 應全 = 0（已移除）；provider 應為 main、agent.max_tokens 應為 32768（7 份本地設定）

# 4. fallback 頂層
hermes fallback list && hermes fallback check --live

# 5. cron 釘選（R6）
grep -n '"model"' ~/.hermes/profiles/*/cron/jobs.json   # 應無殘留

# 6. janitor 乾跑
python3 ~/.hermes/janitors/kanban_abandoned.py          # 正常結束（"nothing to do" 也算正常）
```

完整檢查清單見 `post-upgrade-checklist.md`（§1 外部 janitor、§4 v0.23.6+ 新架構檢查點）。

---

*來源：hermes-agent 維護交接文件（2026-12-05，`/home/eye/workspace-dsh/ai-service/hermes-agent-maintenance-handoff.md`）＋ 2026-12-06 secretary 自檢實測（見 `hermes-upgrade-verify.md` §6）＋ hermes-agent 原始碼（`tools/toolsets.py`、`hermes_cli/kanban_workflow.py`、`agent/context_compressor.py`）。*