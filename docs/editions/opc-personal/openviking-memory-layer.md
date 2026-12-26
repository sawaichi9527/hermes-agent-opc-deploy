# OpenViking 記憶層（2026-11-26 取代 Plur）

**適用 hermes-agent v1.1.1 + OpenViking v0.6.0（Hermes plugin/bridge 3.0.7）**。三層記憶堆疊（native + OpenViking + Runes）的中層：跨角色共享、索引式檢索、中期 lifecycle。

> **歷史**：本層原由 Plur 服務（`plur-hermes` pip plugin + engrams），2026-11-26 移除 Plur、改以 OpenViking 接上相同職能。Plur 歷史內容見 `plur-memory-layer.md`（RETIRED）。

> **2026-12-20 更新**：plugin 3.0.2 的 Node bridge 與 `mcp_servers.openviking` 已補齊，`automatic context` 恢復；`OPENVIKING_RECALL_SCOPE=shared`；idle extraction 已開啟。VLM 改為主模型 `gufo-35b`（多模態），qwen3vl-2b（1935）與模型檔已退役。`vlm.max_concurrent=2`、`max_tokens=131072`。default profile 維持 built-in。詳 `openviking-runtime-remediation-20261220.md`。

> **2026-12-27 更新**：OpenViking **v0.6.0**；Hermes plugin/bridge **3.0.7**；MCP **18 tools**。OV 移除 `/api/v1/search/recall`、`/api/v1/stats/memories`、`/api/v1/rules/compile`、`/api/v1/content/ensure_directory_index`；`/gateway` 改 `/context`；plugin 3.0.7 已改用 `/api/v1/search/search` + `mode="context"`。既有資料保留；備份 `~/.backups/openviking-v0.6.0-20261227/`。Hermes plugin catalog 仍 pin 3.0.2，暫勿跑 `hermes plugins update openviking`。詳 `openviking-v0.6.0-upgrade-20261227.md`。

## 為什麼換（根因）
Plur 早已「半退役」：`plur_hermes` 留在舊 python 3.11 venv、`plugins.enabled` 是懸空指向、實際沒在運作。移除後 OV 接入不受影響（8/8 profile `memory.provider=openviking`、available ✓）。釋放約 74 MB（plur 6.3M + pg 卷 67.5M）。

## 元件
| 元件 | 版本 / 型態 | 角色 |
|---|---|---|
| OpenViking | v0.6.0（Hermes plugin/bridge 3.0.7），非 root（uid 1000），內嵌 VectorDB | 索引式跨角色共享記憶本體；`http://127.0.0.1:1933`；MCP 18 tools |
| llama-embed (bge-m3 Q8, 1024-dim) | Vulkan，port 1934 | 嵌入（本地 iGPU gfx1151 加速）|
| `~/bin/ov-task-note` | helper（repo `src/ov-task-note`）| user 層級寫任務經驗卡（`viking://user/hermes/resources/tasks/...`）|

## 跨角色共享機制
- **user 層級 resources 可被 8 profile 顯式讀取**：`viking://user/hermes/resources/tasks/<project>/<id>.md`。peer 層級對其他 profile 是 `PERMISSION_DENIED`（只能靠 `recall_scope: shared` 自動注入 context，不能主動讀）。
- **寫入**：`ov-task-note --file note.md --task M123 --profile <peer> --project freelancer`（底層 `content/write` + `set_tags`，path 精確；不用 `add_resource`，會多套一層目錄）。
- **檢索**：`viking_search`（向量）／`viking_read`（指定 URI）。索引 async，剛寫完等幾秒。

## 在分派中的應用
- **自動上下文 + deliberate recall**：plugin 3.0.7 的 automatic context 已恢復；coordinator 對高價值/跨領域任務仍可在 handoff packet 前跑 `viking_search` 召回相關任務經驗卡（deliberate recall 補充）。
- **保留 Plur 的紀律**：新 shared learns 一律 `project:freelancer` scope；操作知識放 user 層級 resources（8 profile 可讀），散落 peer。
- **成本取捨**：嵌入走本地 llama.cpp Vulkan（bge-m3 batch 約 2.76× iGPU 加速），prefill 仍是地端現實約束。

## 與 Runes / kanban 的邊界
- OV 是「可搜尋、可跨 profile 讀」的經驗/知識層（含任務經驗卡）；runes-holder 管 canonical wiki（寫入需 human approval）。
- 未批准提案不當 trusted memory；raw conversation / secrets 不寫進 OV resource（D19）。
- 刪 OV resource 不清引用它的記憶（OC 官方明講），要手動清。

詳 `runes-governance-architecture.md`（L1）與 `kanban-dispatch.md` §10。
