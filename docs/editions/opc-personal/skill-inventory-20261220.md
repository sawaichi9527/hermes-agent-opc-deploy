# Skill / Plugin Inventory（OPC-PERSONAL, 2026-12-20）

> 2026-12-20 現況快照；版本以本機實際安裝為準。2026-08-16 的初始 profile 分配表仍見
> [`skill-allocation.md`](skill-allocation.md)，該檔的版本數字已是歷史。
>
> 最終檢查：`hermes skills check` = 0 updates / 12 checked；`hermes plugins check-updates`
> = 0 pending（default + 8 profiles）。

## 主要 skill / CLI

| 元件 | 版本 | 分配 / 狀態 |
|---|---:|---|
| `drawio-skill` | **3.5.1** | hub（skills.sh）；writer / builder symlink |
| `ppt-master` | **v7.3.0 + 22 commits**（`origin/main` `76eee170`） | writer symlink；本地 templates/projects 保留 |
| `archify` | **3.4.0** | writer / builder / aeon-builder symlink |
| `humanizer` | **5.0.0** | writer；English only；Hermes port frontmatter 保留 |
| `humanizer-zh-tw` | 上游 `51d4c48f` | writer；繁中，與英文 humanizer 分工 |
| `lark-cli` | 1.0.101 | npm 最新 |
| `comfyui` | 官方 skill 內容已更新 | writer / builder symlink |

官方 hub skills 本輪更新 9 個：`ascii-art`、`comfyui`、`pretext`、`sketch`、
`evaluating-llms-harness`、`serving-llms-vllm`、`openhue`、`rss-feeds`、`reddit-reading`。
官方 skill 的更新掃描有部分 CAUTION/DANGEROUS verdict（如 comfyui、reddit-reading），
因來源是 builtin/official 而允許；沒有更新被 blocked。

## Plugin

| Plugin | 版本 | 狀態 |
|---|---|---|
| `hermes-mobile-app-connector` | **2.0.4** | default + 8 profiles 都是 2.0.4；**disabled** |
| 其餘已安裝 plugin | catalog 最新 | 全部 up to date |

`hermes-mobile-app-connector` 2.0.4 的新 pin 增加 `hooks: on_tool_start`（observer-only，
mobile Live Activity），已由 TTY 同意；plugin 仍維持 disabled。

## 退役 official optional skills（已移除）

以下四個舊 optional skill 的官方來源已退役或遷移，因此 `hermes skills check` 曾顯示
`unavailable`。本機已於 2026-12-20 移除（使用者確認未使用）；沒有 profile 副本或 symlink，
hub lock 記錄也已移除。

| Skill | 官方變化 | 官方替代 |
|---|---|---|
| `touchdesigner-mcp` | commit `f364c19775` 退役 | 官方 plugin `touchdesigner`（manifest `td`，MCP server + skill）；遷移時移除舊 `twozero_td` / `touchdesigner` `mcp_servers` 設定 |
| `yuanbao` | commit `0acc079a01` 移出 core | Hermes Labs plugin `yuanbao`；官方標註 community、不保證支援、可能不再維護 |
| `weights-and-biases` | commit `9347107cdb` 移除 | vendor `wandb/skills` trusted tap（本機搜尋顯示 `wandb-primary`） |
| `huggingface-hub` | 同 commit 移除 | vendor `huggingface/skills` trusted tap（`hf-cli`、`trl-training`、`huggingface-llm-trainer`）；HF MCP 亦在 MCP catalog |

`unavailable` 的意義是「官方 optional 來源不存在」，不是本地安裝損壞；已安裝的舊副本仍可載入，
但不會再收到官方更新。四個替代方案沒有自動安裝。

官方依據：

- <https://github.com/NousResearch/hermes-agent/commit/f364c19775617acb6c16140b790cda9fb05e1906>
- <https://github.com/NousResearch/hermes-agent/commit/9347107cdbc0d8008f0e4e995237f5068a0414be>
- <https://github.com/NousResearch/hermes-agent/pull/146333>
- <https://github.com/NousResearch/hermes-agent/pull/150210>
- <https://hermes-agent.nousresearch.com/docs/user-guide/messaging/yuanbao>
- <https://hermes-agent.nousresearch.com/marketplace/touchdesigner>
- <https://github.com/wandb/skills> · <https://github.com/huggingface/skills>
- Related open issue: <https://github.com/NousResearch/hermes-agent/issues/167523>

## 清理

- default config 的 `platform_toolsets.yuanbao` 與 `known_plugin_toolsets.yuanbao` 已移除；
  8 個 profile 原本就沒有。`_config_version` 維持 59，`hermes config check` PASS。
- 最終 `hermes skills check` = **12 checked / 0 updates**（11 個官方 hub skill + drawio-skill）。
- 四個退役 skill 移除後，`hermes skills check` 不再有 `unavailable` 列。

## 注意

- `humanizer` 5.0.0 改為直接輸出**單一完成稿**，不再輸出舊版兩份 draft；解析舊版雙稿的
  workflow 需要調整。
- `ppt-master` 目前 HEAD detached 於 `origin/main`；原本的本機 `main` 仍 diverged。repo 的
  `update_repo.py` 需要乾淨 tracked tree 與可 pull branch。
- 既有 Hermes session 可能仍持有舊 skill 清單；新 session 才會完全生效。
