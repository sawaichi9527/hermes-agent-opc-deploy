# Post-Upgrade Checklist（`hermes update` 後必查）

> 每次 `hermes update` 會重寫 hermes-agent 核心原始碼與部分 config seeded 值。
> 本機對 OPC 部署做的自訂改動會被蓋掉或重置。更新後照此清單逐一檢查/重打，
> 否則「活著但卡死」worker 的 safety net、per-profile stale timeout 等會悄悄消失。
> 架構層可复用；host-specific 重打腳本見 hermes-workspace `docs/kanban-abandoned-reap-patch.md`。
> **注意：核心現在有兩個本地 patch（見 §0b：Firecrawl + silent guard）**；其餘自動歸檔等擴充已移出核心，改外部 janitor（§1）。
> 並新增 v0.23.6+ 架構檢查點（§4：平台工具集／壓縮／cron 釘選／fallback／R3）。

## 0. 更新前先做
- [ ] `git stash` / commit 本機未推送的自訂（config、patch 副本）。
- [ ] 備份 `~/.hermes/`（至少 config.yaml、各 profile config.yaml、kanban.db）。
- [ ] 記下本次 version tag，更新後 `hermes --version` 確認落點。

## 0b. 每次 update 必重打的本地 patch（⭐ 優先）

> `hermes update` 會覆寫 git tracked source；本機目前有兩個 patch，**每次升級後都要檢查、必要時重打**。
> 若 update 曾失敗／重試，patch 也可能留在 `git stash`（2026-12-27 實際發生過）。

- [ ] 跑一鍵檢查／重套：`bash /home/eye/workspace-hermes/repo-projects/github/hermes-agent-opc-deploy/patches/apply-local-patches.sh`
  - 必要輸出：
    - `firecrawl-v2-provider: already applied` 或 `applied`
    - `silent-guard-internal-wake-20261227: already applied` 或 `applied`
  - `CONFLICT` 不要 force，先 review upstream。
- [ ] 查 `git stash list`；若有 update autostash 的本地 patch，手動 `git stash apply`。
- [ ] 兩個 patch 各自 smoke：
  - Firecrawl：`hermes -p writer -z 'Call the web_extract tool on https://example.com and reply with the page title only.'` → 應回 `Example Domain`。
  - Silent guard：`~/workspace-hermes/tools/run-hermes-tests.sh tests/gateway/test_gateway_silence_tokens.py tests/gateway/test_response_filters.py tests/gateway/test_completion_silence_verdict.py` → 全 PASS（36 passed baseline）。
- [ ] Patch 或更新後重啟 gateway，且確認無 active kanban worker；Lark 重新連線。

## 1. Dispatcher / kanban runtime（⭐ 最關鍵）
> ⚠️ **舊檢查「abandoned-reap 核心補丁仍在？」已過時（v0.23.6 起核心零本地修改）。**
> 自動歸檔改为外部 janitor（R2）：`~/.hermes/janitors/kanban_abandoned.py` + systemd user timer。
> 讀 DB 唯讀（`file:...?mode=ro`）、動作走公開 CLI（`hermes kanban comment` / `hermes kanban archive`）、
> 放在 git checkout 之外 → `hermes update` 永遠不會碰它。
> 還原的舊核心補丁保存在 `~/.hermes/patches/local-modifications-20261205/`
> （`context_compressor.patch`、`kanban_db_dispatch.patch`，可 `git apply` 回歸，僅需要時用）。
- [ ] **外部 janitor 存在且可執行**（755）：
  ```bash
  ls -l ~/.hermes/janitors/kanban_abandoned.py ~/.hermes/janitors/README.md
  ```
- [ ] **systemd timer 存在且有下次執行時間**（每 6 小時、`Persistent=true`）：
  ```bash
  systemctl --user list-timers kanban-abandoned.timer
  ```
- [ ] **janitor 乾跑**（預設乾跑，`--apply` 才動作）：
  ```bash
  python3 ~/.hermes/janitors/kanban_abandoned.py
  # 應正常結束；"nothing to do" 也算正常
  journalctl --user -u kanban-abandoned.service -n 30   # 看它的紀錄
  ```
- [ ] 判死條件沒被改動（全部成立才歸檔，詳 `~/.hermes/janitors/README.md`）：
     `status IN ('blocked','unknown')` + `current_run_id IS NULL` + `claim_lock`/`worker_pid` 為空
     + `last_heartbeat_at` 非空且超過 `--hours`（預設 24）+ 近 `--hours` 無 `task_events`/`task_comments`。
     保護對象：「從來沒人接」的卡（無 heartbeat）與「等人核准」的卡（近期有 events/comments）。
- [ ] dispatcher 重啟：`systemctl --user restart hermes-gateway.service`。
- [ ] 重啟後確認 board 正常分派（建一支 short sleep researcher task 看 running=1）。

## 2. kanban config section（config.yaml `kanban:`）
更新若重置 config，逐項核對仍在：
- [ ] `dispatch_interval_seconds: 60`
- [ ] `max_in_progress_per_profile: 1`（限流保護單執行緒後端）
- [ ] `dispatch_in_gateway: true`
- [ ] `dispatch_stale_timeout_seconds: 14400`

## 3. Per-profile local_stream_stale_timeout（本地小模型專用）
> 每個 named profile 只讀**自己的** `~/.hermes/profiles/<name>/config.yaml`（不合併全域）。
> 改全域無效，必須逐檔。
- [ ] 凡打到本地 ornith 後端（`192.168.23.217:1234`）的 profile，`agent.local_stream_stale_timeout`
     應 = **900**（⚠️ **11-20 由 300 改回 900**；11-18 曾設 300，已被實測反轉——單槽後端排隊 TTFT 實測 400.8 s > 300 会误杀健康请求）。涉及：secretary、coordinator、researcher、writer、runes-holder、builder。
- [ ] `load_config_readonly()` 依 mtime 快取、每次串流重讀 → **無需重啟**，下次請求即生效。

## 4. v0.23.6+ 新架構檢查點（⭐ 每次升級必跑）
> v0.23.6 新增 `tools/toolsets.py` 解析層、壓縮架構變革、核心轉為零本地修改。
> 這些是升級後最容易靜默失效的點，細節見 `hermes-upgrade-v0236.md`。
- [ ] **平台工具集解析（feishu > 0，最大陷阱）**：
  ```bash
  cd ~/.hermes/hermes-agent && .venv/bin/python -c "
  from hermes_cli.config import load_config
  from tools.toolsets import _get_platform_tools
  cfg = load_config() or {}
  for p in ('feishu', 'cli', 'telegram'):
      print(p, '->', len(_get_platform_tools(cfg, p)), 'tools')
  "
  # feishu 應 > 0（2026-12-06 實測 24 tools / 16 toolsets）。
  # = 0 表示 platform_toolsets.feishu 被重置（複合 hermes-feishu 解析为空、靜默 0 工具、
  # 模型「只說不做」不報錯）→ 照 hermes-upgrade-v0236.md §1.3 重補 16 個 toolset
  # （備份 *.bak-20261205-feishu-tools）。homeassistant 同缺口、未使用不補。
  ```
- [ ] **壓縮設定**（global + 6 本地 profile；aeon-builder / opencode-researcher 各自跟隨其主模型）：
  ```bash
  grep -n "threshold_tokens" ~/.hermes/config.yaml ~/.hermes/profiles/*/config.yaml   # 應為空（已移除）
  grep -n -A3 "compression:" ~/.hermes/config.yaml | grep -E "provider|threshold"
  ```
  - [ ] `auxiliary.compression.provider: main`（跟隨該 profile 自己的主模型；doctor 判無法解析是已知誤報 #132536，別改 `auto`——會踩 #143315）
  - [ ] 無 `threshold_tokens`（設了會變成「比例與此值取低者」、壓縮提早觸發）
  - [ ] `threshold: 0.75`（<512K 視窗的 raise-only 地板；官方文件「0.50」舊敘述以程式碼為準）
  - [ ] timeout 300
- [ ] **`agent.max_tokens: 32768`**（Qwen4 本地 7 份設定；aeon-builder / opencode-researcher 刻意不加）：
  ```bash
  grep -n "max_tokens" ~/.hermes/config.yaml ~/.hermes/profiles/*/config.yaml
  # 未設 → LM Studio 套預設 ~512–1024 → reasoning 吃光額度、content 空字串但 API 回 200
  ```
- [ ] **cron 釘選掃描（R6）**：換過主模型後必查——cron `--model` 釘選不會跟著換：
  ```bash
  grep -n '"model"' ~/.hermes/profiles/*/cron/jobs.json    # 應為空（無釘選）
  # 有殘留 → HERMES_HOME=~/.hermes/profiles/<name> hermes cron edit <job_id> --unpin
  ```
- [ ] **升級 draining artifact（2026-12-19 實測）**：手動 `hermes update` 期間 gateway draining（`update_paused`）
     會讓排程 job 的 last run 失敗（`GatewayUnavailableError: Gateway draining: update_paused`）——**非 regression**，
     下次排程或手動 fresh run 自愈。驗證：`hermes cron runs <id>` ＋ `hermes cron doctor`。
- [ ] **cron deliver 值格式（2026-12-19 實測，2026-12-20 補 default job）**：合法格式 `<platform>`（home channel，如 `feishu`）或 `<platform>:<chat_id>`；`platform:oc_...` 不合法。
     修法 `hermes cron edit <job_id> --deliver feishu --failure-deliver feishu`（`failure_deliver` 也要改）；驗證＝有輸出的 fresh run 顯示 `delivery=delivered`
     （doctor 舊 `last_delivery_error` 只會在實際送達的 fresh run 清除；silent run 不會清，屬 known gotcha）。
     default `a323c2a3be84` 已於 2026-12-20 改為 `feishu`（該 profile home channel 即原目標 chat）；待下次有輸出時驗證。
- [ ] **`fallback_providers` 是頂層 key**（放 `model:` 底下完全無效）：
  ```bash
  hermes fallback list && hermes fallback check --live
  # 本機 fallback 鏈 = aeon @ 192.168.23.215:1234/v1；.215 停機 = 無備援（已知風險）
  ```
- [ ] **R3 重複行檢查**（本地修改會被 update 的 stash/restore 疊成重複行，不報錯）：
  ```bash
  git -C ~/.hermes/hermes-agent status --porcelain    # 應為空（僅已知 .bak 未追蹤檔）
  git -C ~/.hermes/hermes-agent diff                  # 特別檢查「同一行出現兩次」
  ```

- [ ] **Skills / plugins（2026-12-20 新增）**：
  ```bash
  hermes skills check
  hermes plugins check-updates
  ```
  `unavailable` = 官方 optional 來源已退役（不是本地安裝故障）；先讀官方 commit/PR，確認是否有 plugin 或 vendor trusted tap 替代，再決定移除或遷移。plugin 新 capability（如 hook）可能需 TTY 同意；同意後確認 plugin 是否仍 disabled。

## 5. config_defaults.py seeded defaults（若曾實作）
- [ ] 若曾往 `config_defaults.py` 灌 `max_runtime_seconds` 全域預設 → `hermes update` 會蓋掉，
     需重灌或改走 per-task `--max-runtime`。
- [ ] 核對 `config_defaults.py` 未被更新無意重置其他預設值。

## 6. 驗證收尾
- [ ] YAML 可解析（全域 + 各 profile）——**用 hermes venv python**（系統 `python3` 是 staged 3.14，無 `yaml` 模組）：
  ```bash
  /home/eye/.hermes/hermes-agent/venv/bin/python -c "import yaml;yaml.safe_load(open('$HOME/.hermes/config.yaml'))"
  ```
- [ ] **LiteLLM key 位置（冒煙腳本 401 陷阱）**：主模型 key 存於各 profile `.env` 的
     `HERMES_CUSTOM_192_168_23_217_1235_API_KEY`；主 `~/.hermes/.env` 無 `OPENAI_API_KEY`。
     讀錯檔（只讀主 `.env`）會 401。
- [ ] 逐 profile 驗證 `model.default` / `base_url` 未被誤改。
- [ ] `hermes gateway restart` 後看 `~/.hermes/logs/gateway.log` 尾段：Feishu 連線、dispatcher 鎖、cron profile 數。
- [ ] 跑一次真實 `secretary → coordinator → researcher/writer` 全鏈，確認分派/heartbeat 正常。
- [ ] 故意派一支會空轉的 coordinator task，確認它在 `--max-runtime` 預算內被 kill（backstop 還活）。
- [ ] board 上舊 abandoned 卡確認沒被重派。
- [ ] 換過主模型後抽測：對 `.217` 發一個小 chat completion，確認 `model` 欄位正確；
     載入狀態用 `/api/v0/models` 的 `state` 欄（`/v1/models` 看不出）。

## 7. 還原（更新出問題）
- [ ] config：從更新前備份蓋回各 `config.yaml`。
- [ ] core：v0.23.6 起原則上無本地修改需重打；真的需要舊補丁時 →
     `git apply ~/.hermes/patches/local-modifications-20261205/<name>.patch` + gateway restart。
- [ ] kanban.db：若異常，從備份還原後重啟。
- [ ] janitor：timer 被停 → `systemctl --user enable --now kanban-abandoned.timer`。

---
維護註記：本清單隨 OPC 部署自訂項增減而更新。每次新增一處會更新被蓋掉的自訂，就補進相對 section。
v0.23.6（2026-12-06）：§1 過時的「abandoned-reap 核心補丁」檢查改外部 janitor；新增 §4（平台工具集解析／壓縮設定／max_tokens／cron 釘選／fallback 頂層／R3）；§6 補 YAML/gateway.log/抽測項；§7 補丁還原改走 `~/.hermes/patches/`。
v1.0.7（2026-12-19）：§4 補升級 draining artifact（`update_paused` 使 cron last run 失敗，非 regression，自愈）與 cron deliver 值格式檢查（合法格式 `<platform>` 或 `<platform>:<chat_id>`，doctor 舊 `last_delivery_error` 只會在有輸出的 fresh run 清除）；§6 YAML 檢查改用 hermes venv python（系統 `python3` 無 `yaml`）、補 LiteLLM key 位置（profile `.env` 變數，主 `.env` 無 `OPENAI_API_KEY`）。
v1.0.7 後續（2026-12-20）：§4 cron deliver 補 `failure_deliver` 同步修正與 default watchdog `a323c2a3be84` 修復記錄（`platform:oc_...` → `feishu`）。
v1.0.7 後續（2026-12-20）：§4 增 skill/plugin 檢查（`hermes skills check` / `plugins check-updates`；`unavailable` = 官方 optional 退役，非安裝故障）。
v1.0.7 後續（2026-12-20）：OpenViking plugin 3.0.2 補 Node bridge + `mcp_servers.openviking`；`hermes memory status` 不足以證明 automatic context，需用 `mcp test`/工具/日誌；不要盲跑 `hermes memory setup`（會移除 per-profile env）；`ov.conf` 是 JSON；VLM 改 `gufo-35b`、qwen3vl-2b 退役；`max_concurrent=2`、`max_tokens=131072`。
v1.1.1（2026-12-27）：Hermes v1.0.7→v1.1.1 成功（receipt success；config v59→v61；8 profiles）。第一次 01:16 嘗試 failed（等待 in-flight managed run）；retry 01:34→02:03；`.217` 停機影響舊 run。`pre_update_backup` skipped（updates.pre_update_backup=off）；release-history tag fetch 30s timeout；Node 下載慢。更新後 gateway drain 180s 才重啟，屬 restart 行為。
v1.1.1 後續（2026-12-27）：第一批 update 把本地 `plugins/web/firecrawl/provider.py` patch 放入 stash（`aec57604…`）；retry 成功後**沒有自動還原**。要手動 `git stash apply` 並重啟 gateway；`web_extract` one-shot smoke 應回 Example Domain。stash 可保留至確認穩定。
v1.1.1 後續（2026-12-27）：OV v0.6.0 + plugin/bridge 3.0.7；MCP 28→18 tools；舊 `/search/recall` 等 API 已移除。Hermes catalog 仍 pin 3.0.2，暫勿 `hermes plugins update openviking`；plugin 3.0.7 手動取自 OV v0.6.0。
v1.1.1 後續（2026-12-27）：Docker image refresh — SearXNG `2026.12.26-34c191342`、llama.cpp `b13719`、Firecrawl API build `2026-12-22`；RabbitMQ 同版 rebuild 未套；FoundationDB 維持 7.3.81。
2026-12-27 old-image cleanup：所有未使用的舊 image tag（pre/rollback 與舊版）已刪除；目前僅保留 10 個 active images。舊 rollback 需重新 pull；`~/backups/docker-images-20261227/images-before-cleanup.txt` 留存清單。
2026-12-27 晚間：91d M/M2 owner 校正為主 secretary；M wake 是 internal notification。Gateway silent guard patch（internal notification 套用寬鬆 `[SILENT]`）已加入 `patches/`；hermes update 後用 `patches/apply-local-patches.sh` 檢查/重套並重啟 gateway。
2026-12-27 晚間（監控）：`Digest Push` c0873d88e5f1、`Auto retention` d45d114d1753、`cron-health-watchdog` 81910c46118d 的 `failure_deliver` 已設為 `feishu`，失敗不再只靜默；`91d` 由 watchdog 覆蓋。
