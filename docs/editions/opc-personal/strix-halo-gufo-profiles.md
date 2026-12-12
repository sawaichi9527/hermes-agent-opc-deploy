# Strix Halo / Gufo profile 設定（2026-12-13）

**硬體**：AMD Strix Halo，128 GB 統一記憶體；GTT 上限 112 GiB。
**服務**：Gufo v0.41.0；LiteLLM 在 `<LAN-IP>:1235` 對外；`gufo-35b` 在 loopback `:1934`，`gufo-27b` 在 `:1935`。
**hermes**：`model.default=gufo-35b`、`base_url=http://<LAN-IP>:1235/v1`、`context_length=524288`。

## 1. Gufo profile

| Profile | Context | Sessions | Max output | 狀態 |
|---|---:|---:|---:|---|
| `gufo-35b` | **524,288** | **6** | **131,072** | 常駐 |
| `gufo-27b` | 262,144 | 1 | 65,536 | **按需**，不隨 `service up` 啟動 |

- 6 sessions = S1–S4 給 hermes（secretary 1、coordinator 1、leaf 2），S5–S6 保留給原生壓縮／例外。
- `MAX_TOKENS` 131,072 對齊 ctx 的 1/4 與 Qwen4 agentic 最終回應建議。

## 2. 記憶體實測

| 情境 | 峰值 GTT | 最低 MemAvailable |
|---|---:|---:|
| 35b 6×500K 同時 | 77.1 GiB | 32.4 GiB |
| 35b 滿載 + 27b 閒置 | **105.6 GiB** | **4.1 GiB** |
| 停掉 27b 後 | 76.2 GiB | 39.2 GiB |

- 6×512K 全滿 + 27b 常駐**不會立刻 OOM**，但只剩 ~4 GiB，任何額外負載都可能觸發 OOM/swap。
- 政策：**27b 平常停用**；需要時 `halopoint use gufo-27b`，用完 `halopoint stop gufo-27b`。不可與 35b 滿載並存。
- Gufo 請求結束後不會立刻歸還 KV/cache；要釋放就重啟 35b。

## 3. Prefill 實測

| 輸入 | 速度 |
|---:|---:|
| 90K | ~2,900–3,100 tok/s |
| 197K | ~2,700–2,800 tok/s |
| 500K | ~2,300 tok/s |
| 1M | ~1,765 tok/s（9.4 分） |

- 512K 的 prefill 約 3.5 分；壓縮門檻 393K 約 2.8 分。
- prefix cache 讓相同前綴的重複請求近乎免費；量測要用隨機前綴。

## 4. 服務生命週期

| 指令 | 行為 |
|---|---|
| `halopoint service up` | 只起 `gufo-35b` + LiteLLM（27b 按需） |
| `halopoint use gufo-27b` | 按需啟動 27b |
| `halopoint stop gufo-27b` | 用完即停 |
| `halopoint service down` | 停 LiteLLM + 所有 Gufo（含 27b） |

- LiteLLM/Postgres 是 `restart: "no"`；重開機後要手動 `halopoint service up`。
- 相關 runtime repo commits：`f0db4d7`（service up 只起 35b）、`2d40265`（6×512K／131072）。

## 5. LiteLLM

- 對外 `:1235`，model aliases：`gufo-35b`、`gufo-27b`、`aeon`、`bbu`。
- `gufo-35b` `max_input_tokens=524288`、`max_output_tokens=131072`。
- fallback：`gufo-35b → aeon → bbu`。
- health check 每 30s 打一次 chat completion；量測/壓測時要考慮這個背景負載。
