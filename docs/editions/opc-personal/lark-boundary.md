# Lark 邊界與 Dora 隔離（2026-12-13）

**原則**：secretary 是 OPC 與 Lark 雲端之間**唯一的斷點**；Lark 憑證、工具、內容轉換只存在 secretary。coordinator 及以下 profile 不碰 Lark。

## 1. 為什麼需要這個邊界

- 所有 profile 預設都能用 terminal；命令層 `approvals.deny`（例如 `lark-cli*`）只是**防呆**，不是安全邊界。
- `lark-cli` 憑證在 `~/.lark-cli` 與 keychain；同一個 Unix user 的所有 worker 都讀得到。真正隔離要靠**憑證隔離**（獨立 user/container/secret broker）與 **egress allowlist**。
- 因此：不要把 Lark token 給 worker；不要讓 worker 需要 Lark 才能完成任務。

## 2. 通道路由

| 通道 | 允許的資料 | 規則 |
|---|---|---|
| **主人 DM** | 完整細節 | 唯一允許；secretary 對主人不設限 |
| **Lark 雲端（Drive/Base/Doc/Calendar）** | 最終交付物、去識別化資料 | 先過掃描閘門；預設只進「僅主人可見」私人資料夾 |
| **Dora / 其他 Lark agent** | 去識別化、最小欄位 CSV/JSON | 每次額外確認；不得帶 OPC 上下文 |
| **coordinator 及以下** | 本地檔 | 不得碰 Lark |

## 3. 工具邊界（部署設定）

- secretary：`platform_toolsets.feishu` 保留 `feishu_doc`/`feishu_drive`，並可加 `kanban`；保留 lark-* skills。
- 其他 profile：移除 `feishu_doc`/`feishu_drive`；移除 lark-* skills（writer 目前有 7 個）。
- 非 secretary 的 `approvals.deny` 可加 `lark-cli*`、`*/lark-cli*`（defense-in-depth）。

## 4. 機敏掃描閘門

工具：`scripts/lark-sensitivity-scan.py`

- L3：`sk-`、`Bearer`、`api_key`/`secret`/`password`、32+ hex → **一律阻擋**。
- L2：private IP、`/home/<user>`、email、電話、統編 → 預設去敏；主人明確選「原樣」才放行，且只能私人資料夾。
- L1：board id、session id、profile 名 → 提示一次。

流程：掃描 → `clarify` 問主人（①去敏 ②原樣私人 ③撤回）→ 執行 → 寫 consent log。Dora 額外確認「只給去敏 CSV」。

## 5. Dora / Aily 調查（2026-12-13）

Trae 官方沒有名為「Dora」的產品頁；最接近的兩個候選：

| 候選 | 性質 | 與 secretary/Lark bot 的差異 |
|---|---|---|
| **TraeWork 办公助理** | TraeWork 建立**獨立 Feishu 智能體應用**（預設名稱 TraeWork，可改名） | 自己的 app_id/secret；任務面板/產物/子智能體；可 OAuth 操作飛書文檔/多維表格/日曆；有「完全訪問」模式；需電腦喚醒 |
| **Feishu Aily 智能夥伴** | 飛書原生個人 AI 夥伴（使用者可命名 Dora） | 純雲端、免設定、長期記憶、技能；不是 Trae 產品 |

## 6. 隔離原則

| 層 | 控制 |
|---|---|
| 身分 | Dora 用獨立 Feishu app；不與 secretary 共用 credentials |
| 聊天 | 不把 Dora 拉進 OPC 群；OPC 通知只進 secretary chat |
| 檔案 | OPC 的 Drive/Base 只授權 secretary app；Dora 不成為協作者 |
| 執行 | 不在 OPC 主機開「完全訪問」；要本機執行用獨立 user/VM |
| 連接器 | 不給 Dora 指向 OPC 的 MCP/CLI/localhost connector |
| 資料 | OPC board/config/session/草稿不進 Dora；只給最終可公開、去敏的 CSV |
| 審計 | 記錄 secretary 的 Lark API 呼叫；檢查 Dora scope/協作名單；輪替憑證 |

## 7. 尚未實作（建議）

1. **憑證隔離**：worker 用獨立 Unix user/container，讀不到 `~/.lark-cli`/keychain；或 credential broker。
2. **Egress allowlist**：worker 預設 deny，只允許 LiteLLM/內部端點；deny `*.feishu.cn`/`*.larksuite.com`/`*.larkoffice.com`。先 audit 再 enforce。
3. **Feishu app 最小權限**：secretary 專用 app、最小 scope、IP allowlist、token 輪替；Dora 獨立 app。

> 命令 deny 與 toolset 移除是 defense-in-depth；真正的邊界是「worker 沒有 Lark 憑證、也連不到 Lark」。
