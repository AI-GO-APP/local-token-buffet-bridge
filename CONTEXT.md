# 現行產品術語

規格與維護入口：[docs/README](docs/README.md)。歷史 Hosted 詞義另存 [LEGACY-CONTEXT](docs/LEGACY-CONTEXT.md)，不可混用。

| 詞 | 現行意義 |
|---|---|
| Bridge | 安裝者電腦上的 desktop_bridge 本機服務；不是平台 Hosted App |
| Worker | 安裝者自己部署的 Cloudflare HTTPS 轉接服務；不是原歷史 Python worker |
| Relay | 本機出站長輪詢客戶端，RAM 轉送 Worker 工作 |
| Provider | claude／codex 本機 CLI 來源；不是 OpenRouter 自動路由 |
| model | 呼叫端指定、由本機目錄映射 native id 的模型 |
| auto | 保存的 default_model 別名，沒有 MoE 或付費 fallback |
| profile | 裝置的資料目錄：device_id、URL、Key hash、metadata與受保護配對資料 |
| Key | 擁有者發給呼叫端、用來呼叫 AI 服務的 Bearer 憑證（`Authorization: Bearer <Key>`）；完整值只顯示一次、本機只存 hash。不是 Token，也沒有管理權 |
| Token | Bridge 取得 Codex／Claude 模型額度用的訂閱憑證（Claude `setup-token` 產生的 `sk-ant-oat…`、Codex 登入或 ChatGPT 個人存取 Token）；屬於裝置，所有 Key 共用 |
| Device Secret | Worker 與本機 Relay 的配對 secret，Worker 變數名為 `DEVICE_KEY`；不是 Key |
| Console session | 本機當次啟動的 management owner 憑證，外部 Key 無管理權 |
| session | CLI個人對話不被Bridge接續；外部session_id僅驗證後丟棄 |
| job | Bridge非同步工作，內容／結果在RAM，SQLite只存metadata |
| receipt | Key＋client request UUID 的執行／計費metadata，不是原文備份 |
| usage.cost | OpenRouter牌價USD等值，不是實際扣款或訂閱餘額 |
| core version | 共用VERSION；可能帶其他平台候選標記，不是Windows安裝器版本 |
| Windows version | packaging/windows/release-target.json；管理台優先顯示，獨立發布 |

## Key 與 Token 用詞

- 文件、註解、介面與程式字串一律寫英文 **Key**、**Token**（首字大寫），不寫「金鑰」「API 金鑰」「長效 token」或全大寫 KEY。
- 小寫 tokens 只指用量（`prompt_tokens`、input／output tokens），沿用 OpenRouter 名稱。
- 供應商自己的 API key 寫成「OpenRouter API key」「Anthropic API key」「Global API key」等，前面帶供應商名。
- 本機管理台的登入憑證叫 Console session，不叫 token。
- 不改名的既有識別碼：`api_keys` 表、`key_id`、`CLAUDE_CODE_OAUTH_TOKEN`、`CODEX_ACCESS_TOKEN`、`DEVICE_KEY`、`/manage/claude-token` 等路徑與已保存的檔名。`/manage/keys/create|rotate` 回 `key`，同值的 `token` 為舊欄位名。
- `python tools/lint_glossary.py` 檢查這些規則；歷史 QA 收據、CHANGELOG 與 tests 不檢查。
