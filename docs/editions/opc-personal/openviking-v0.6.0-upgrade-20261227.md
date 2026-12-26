# OpenViking v0.6.0 upgrade（2026-12-27）

**Scope:** 8 named profiles；OpenViking v0.5.9 → **v0.6.0**；Hermes plugin / Node bridge 3.0.2 → **3.0.7**；MCP tools 28 → **18**。
**Backup:** `~/.backups/openviking-v0.6.0-20261227/`（data 51M、plugins 4M、ov.conf、compose、rollback README）。

## 1. 變更

| 項目 | Before | After |
|---|---|---|
| OpenViking server | v0.5.9 (`ad9472cd…`) | **v0.6.0** (`471884ba…`, built 2026-12-24) |
| Hermes plugin | 3.0.2 | **3.0.7** |
| Node bridge | 3.0.2 | **3.0.7** |
| MCP tools | 28 | **18** |
| `ov.conf` | 不變 | 不變 |

Plugin 3.0.7 取自 OpenViking v0.6.0（`b8340cc3dbd13414f71f79cd7104233f03887222`）的 `examples/hermes-plugin`；Hermes plugin catalog 仍 pin 3.0.2（`69cfdc1d3f2d…`），因此不是透過 catalog 升級。各 profile `.hermes-catalog.json` 已改記新 sha；`.install-metadata.json` 仍記錄舊 catalog revision。

## 2. 必須一起升 plugin 的原因

OV v0.6.0 移除 `POST /api/v1/search/recall`；bridge 3.0.2 仍呼叫它。bridge 3.0.7 改用 `POST /api/v1/search/search` + `mode="context"`。其他 breaking changes：

- 移除 `/api/v1/stats/memories`、`/api/v1/rules/compile`、`/api/v1/content/ensure_directory_index`
- Gateway 前綴 `/gateway` → `/context`（舊 prefix 暫時保留）
- 新 `viking://buckets` namespace；session images 持久化
- pgvector connection pool 預設提高

## 3. 驗證

- OV health：`version=v0.6.0`，healthy；啟動 log 無 migration error
- 既有資料保留：root 7、shared resources 2、task cards 20、peers 7、sessions 1000+
- `search/search`（context）與 `search/find` → HTTP 200；可檢索既有 runtime card
- 8/8 named profiles：plugin/bridge 3.0.7、provider `available`、MCP 18 tools
- gateway restart 後 Lark 連線；`.217` 恢復後 model chat、`web_extract` one-shot 通過
- session commit 可接受；Example Domain 測試 session extraction 0，無 parse failure；`.217` 恢復後 substantive one-shot commit 產生 **2 memory writes**

## 4. Rollback

- old image tag `rollback-20261227` (v0.5.9) was removed in the 2026-12-27 old-image cleanup; re-pull the v0.5.9 image to roll back
- 資料、plugin、設定備份與完整指令在 `~/.backups/openviking-v0.6.0-20261227/README.md`

## 5. 注意

在 Hermes plugin catalog 更新到 3.0.7 前，不要執行 `hermes plugins update openviking` 或整批 plugin update；舊 catalog 會把 bridge 降回 3.0.2，與 OV 0.6.0 不相容。等 catalog 對齊後再改由 catalog 管理。
## 6. Pin 狀態確認（item 1）

- 8 個 profile 的 `.install-metadata.json` 均為 `pinned: true`、`revision: 69cfdc1d3f2d…`（舊 catalog pin）。
- Hermes 的 plugin auto-update 會跳過 pinned installs；`hermes plugins update openviking` 也會拒絕 pinned checkout。因此現階段 **不會被自動降回 3.0.2**；但 catalog 仍顯示 3.0.2。
- 等 Hermes catalog 正式更新到 3.0.7 後，再解除/重 pin 並改由 catalog 管理；在此之前不要 force unpin 或移除 pin。

