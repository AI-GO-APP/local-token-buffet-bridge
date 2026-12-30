# Changelog

## [Unreleased]

- Windows 0.9.28：以 core 0.9.41 重新打包 Windows internal 安裝器，帶入空回答修正（D-70）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.27：以 core 0.9.40 重新打包 Windows internal 安裝器，帶入 Haiku `json_object` 修正（D-69）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.26：以 core 0.9.39 重新打包 Windows internal 安裝器，帶入 `json_object` 修正（D-68）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.25：以 core 0.9.38 重新打包 Windows internal 安裝器，帶入 Claude 原生結構化輸出（D-67）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.24：以 core 0.9.37 重新打包 Windows internal 安裝器，帶入內容拒絕的明確回報與備援（D-65、D-66）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.23：以 core 0.9.36 重新打包 Windows internal 安裝器，帶入結構化輸出多餘欄位修正（D-64）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.22：以 core 0.9.35 重新打包 Windows internal 安裝器，帶入更新中止修正。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.21：以 core 0.9.34 重新打包 Windows internal 安裝器，帶入轉錄速度修正。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.20：以 core 0.9.33 重新打包 Windows internal 安裝器，帶入錄音轉錄與語者分離端點（D-63）。安裝器更新不部署 Worker，沿用原 URL／device／Key；轉錄元件另外安裝。
- Windows 0.9.19：以 core 0.9.32 重新打包 Windows internal 安裝器，帶入 jobs 期限修正（D-62）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.18：以 core 0.9.31 重新打包 Windows internal 安裝器；安裝內容的功能不變（D-61 只移除 repo 內舊產品線）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.17：以 core 0.9.30 重新打包 Windows internal 安裝器，帶入測試模型只列可用模型。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.16：以 core 0.9.29 重新打包 Windows internal 安裝器，帶入 Cloudflare 授權與 Worker 部署合一（D-60）。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.15：以 core 0.9.28 重新打包 Windows internal 安裝器，帶入 Key／Token 用詞統一。安裝器更新不部署 Worker，沿用原 URL／device／Key。
- Windows 0.9.14：以 core 0.9.27 重新打包 Windows internal 安裝器，帶入帳號模型清單與牌價定期更新（D-59）。安裝器更新不部署 Worker，沿用原 URL／device／KEY。
- Windows 0.9.13：以 core 0.9.26 重新打包 Windows internal 安裝器，帶入 D-58 profile 綁定保留與 D-57 修正。安裝器更新不部署 Worker，沿用原 URL／device／KEY。
- Windows 0.9.12：以 core 0.9.25 重新打包 Windows internal 安裝器，帶入 Claude 長效 token 自動保存（D-57）。安裝器更新不部署 Worker，沿用原 URL／device／KEY。
- Windows 0.9.11：以 core 0.9.24 重新打包 Windows internal 安裝器，帶入管理台模型帳號卡片與精靈文案修正。安裝器更新不部署 Worker，沿用原 URL／device／KEY。
- Windows 0.9.10：以 core 0.9.23 重新打包 Windows internal 安裝器，帶入裝置層級的 LLM 帳號（D-56）。安裝器更新不部署 Worker，沿用原 URL／device／KEY；0.9.21 已在某把 KEY 登入的 Codex 自動沿用為裝置帳號。
- Windows 0.9.9：以 core 0.9.22 重新打包 Windows internal 安裝器，帶入 OpenRouter 牌價與用量回傳對齊（D-55）。安裝器更新不部署 Worker，沿用原 URL／device／KEY。
- Windows 0.9.8：以 core 0.9.21 重新打包 Windows internal 安裝器，帶入每把 KEY 的 CLI 隔離目錄（R-32／D-54）。安裝器更新不部署 Worker，沿用原 URL／device／KEY；升級後既有 KEY 須各自登入一次 Codex、Claude 須貼上長效 token。
- Windows 0.9.7：以 core 0.9.20 重新打包 Windows internal 安裝器，帶入 OpenRouter 參數相容（D-51～D-53）。安裝器更新不部署 Worker；新 GET 路徑與回應 header 經公開 HTTPS 需擁有者把原 Worker 更新到 0.9.7-relay。
- Windows 0.9.5：以 core 0.9.18 重新打包 Windows internal 安裝器，帶入 D-50 圖片／請求上限照上游（請求 32 MiB、Claude 每張 10 MB、Codex 不另設、取消工具模式 8 張）。
- Worker 0.9.6-relay 由擁有者對原 Worker 另行部署；安裝器更新本身不部署 Worker，沿用原 URL／device／KEY。
- Windows 0.9.4：以 core 0.9.17 重新打包 Windows internal 安裝器，帶入 0.9.3 之後共用 core 的修改（含工具模式接受 user 訊息圖片）。
- 只發布 Windows；不部署 Worker、不觸發 Mac release，更新沿用原 URL／device／KEY。

## [0.9.41] - 2026-12-30

- Claude 的文字回答是空的時，Bridge 會自動重問一次；仍是空的就回 502 `empty_response`，不再以 200 回傳空字串（D-70）。兩次用量都計入，也共用原本的期限。
- 呼叫端不用修改。若刻意要求模型不輸出任何內容，請改為要求輸出明確文字，例如「無」。

## [0.9.40] - 2026-12-29

- 修正 0.9.39 的問題：Haiku 4.5／5.5 的 `json_object` 可能回傳空的 `{}`，或把答案多包一層自創欄位，狀態仍是 200（D-69）。使用 0.9.39 的安裝請更新。
- 沒有列出頂層欄位的請求（`json_object` 與沒有 `properties` 的 `json_schema`），只有 Opus 5.5 與 Sonnet 5.5 使用原生結構化輸出；其他 Claude 模型改以提示要求，`json_object` 仍會取出唯一的完整 object。

## [0.9.39] - 2026-12-29

- Claude 的 `json_object` 請求也改用原生結構化輸出（D-68），減少模型在 JSON 前後夾帶文字或完全不輸出 JSON 造成的 502 `invalid_structured_output`。
- 所有來源的 `json_object` 回答若在唯一一個完整 JSON object 前後夾帶文字，Bridge 只回傳該 object；不修補語法、不在多個 object 中挑選。呼叫端不用修改。

## [0.9.38] - 2026-12-29

- 工具提案與大部分 `json_schema` 請求改用 Claude CLI 的原生結構化輸出，大幅減少 502 `invalid_structured_output`（D-67）。過去只在提示裡要求 JSON，模型有時改回純文字，或把含引號、反斜線的內容跳脫錯誤。
- 呼叫端不用修改。這類請求每次約多 700 個輸入 token；`json_object`，以及原生格式不支援或頂層超過 20 個欄位的 schema，維持原做法。

## [0.9.37] - 2026-12-29

- 模型的安全分類器拒絕內容時，改回 403 `content_refusal` 並附 `refusal_category`，不再顯示成 502 `model_mismatch`（D-65）。原樣重送通常會再次被拒，呼叫端應停止重試。
- 請求有列 `models` 時，被拒的內容會改由下一個指定模型回答，回應的 `model` 是實際模型。`reasoning_extraction` 與 `general_harms` 不換模型，需要調整內容。
- 「模型管理」可替 Claude 與 ChatGPT（Codex）各設一個預設備援（D-66），出廠為不使用。呼叫端沒有列 `models` 時，模型拒絕內容、額度用完或無法使用會改由備援回答一次；送 `provider.allow_fallbacks:false` 可停用。
- 請求紀錄新增 `refusal_category`、`refused_model` 與 `requested_model`，不含內容。

## [0.9.36] - 2026-12-27

- `json_schema` 輸出多了 schema 不允許的欄位時，先移除那些欄位再驗證，不再整筆回 502（D-64）。缺欄位、型別或代碼錯誤仍回 502；呼叫端不用修改。
- macOS：CLI 程序剛好在收尾時自行結束，不再把原本的錯誤蓋成 500 `server`。

## [0.9.35] - 2026-12-27

- 修正 Windows 更新中途停住：先前開過的視窗程式已結束、但系統仍保留其編號時，更新會在服務關閉後中止，Bridge 不會自動重開。舊版遇到時，執行 `aigo-bridge.exe update recover`，再執行 `aigo-bridge.exe start` 即可恢復。

## [0.9.34] - 2026-12-27

- 修正安裝版的錄音轉錄只有一半速度：Windows 對背景程式的子程序降速，10 分鐘錄音要 96 秒，修正後 43 秒。
- 中文逐字稿的標點改用全形。
- 轉錄程序改為真的使用較低優先權，電腦忙碌時讓出處理器；先前的設定沒有生效。

## [0.9.33] - 2026-12-27

- 新增 `POST /api/v1/audio/transcriptions`（與 `/v1/…`）：會議錄音轉文字並分出語者，格式照 OpenRouter；長錄音走 `/bridge/v1/jobs`（D-63）。用本機顯示卡執行，不消耗訂閱。引擎為選配元件，以 `tools/setup_transcription.py` 安裝，未安裝時回 503。
- `/bridge/v1/model-capabilities` 與 `/health` 新增 `transcription` 狀態；公開路由檢查多一條轉錄路徑。
- Worker 0.9.8-relay 開放轉錄同步路徑，由擁有者對原 Worker 另行部署；舊 Worker 仍可用 jobs 轉錄。

## [0.9.32] - 2026-12-26

- 修正：經公開 HTTPS 送出的 `/bridge/v1/jobs` 不再被 Worker 的 90 秒往返期限中止，執行上限依 `timeout_s`（D-62）。只改裝置端，Worker 不必重新部署。
- 開發相依 `semver` 7.8.5 → 7.8.6（GHSA-rfgr-cjwv-66j6，範圍解析 ReDoS）。

## [0.9.31] - 2026-12-08

- 移除平台 Hosted App 產品線（D-61）：`hosted/`、`worker/`、`clients/`、`examples/`、相關 spikes（S2–S5）、tools（Hosted 部署、端到端、mock、sync_clients）與 CI 工作。原始碼留在 Git 歷史。Core Release 不再附 worker／clients 檔案；`version.py` 只同步 `desktop_bridge/__init__.py`。安裝包本來就不含這些程式，也不需要 httpx、fastapi。

## [0.9.30] - 2026-12-08

- 設定精靈「Key 與交付」與主控台的測試模型選單、AI IDE 範例模型只列裝置帳號可用的已登錄模型（D-59）；帳號清單尚未讀到時列全部已登錄模型。`GET /manage/state` 新增 `usable_models`，只取快取、不啟動 CLI。

## [0.9.29] - 2026-12-08

- Cloudflare 授權與 Worker 部署在同一處完成（D-60）：安裝精靈的「登入 Cloudflare」與「部署 Worker」合併為一步「授權 Cloudflare 並部署 Worker」，精靈改為四步。設定頁「連線與設定」新增「Cloudflare Worker」卡，可在同一處授權、選帳戶、部署或重新部署，沿用原 URL 和 Key；手動網址、Device Secret 與 Named Tunnel 收在進階摺疊。
- 介面裡指 Codex／Claude 訂閱憑證的 token 一律寫 Token。

## [0.9.28] - 2026-12-08

- Key／Token 用詞統一：發給呼叫端呼叫 AI 服務的叫 Key，Bridge 取得 Codex／Claude 額度的訂閱憑證叫 Token，介面、程式字串、註解與文件一律寫英文（不再用「金鑰」「API 金鑰」「長效 token」「KEY」）。管理台登入憑證改稱 Console session，Worker 配對 secret 改稱 Device Secret。
- `/manage/keys/create|rotate` 與精靈 `create-key` 回 `key` 欄位；同值的 `token` 欄位保留給舊版呼叫端。
- 新增 `tools/lint_glossary.py` 與 CI 步驟，用詞規則見 CONTEXT.md。

## [0.9.27] - 2026-12-08

- 可用模型清單改由裝置帳號本身提供（D-59）：Codex 用 app-server `model/list`（含 hidden），Claude 用 stream-json `initialize` 讀 /model 選單，都不推論。Bridge 啟動時、每 24 小時、`/bridge/v1/models/refresh` 與帳號登入狀態變動時重新讀取，同時刷新 OpenRouter 牌價。帳號升級後多出的模型（例如 Claude 5.x）會自動出現並附牌價。
- 已登錄但 Codex 帳號清單沒有的模型（例如 ChatGPT 帳號不支援的 gpt-6-astra）不再出現在 `/api/v1/models`，capabilities 標為 unavailable `not_in_account_catalog`。省略或 auto 的 model 與交接範例改用帳號可用的模型；明確指定的模型不替換。
- 模型清單成功快取 24 小時、失敗 300 秒後重試（原為 30 秒）。

## [0.9.26] - 2026-12-07

- Windows profile 綁定在安裝目錄外另存一份（D-58）：再執行一次 Setup 會刪掉安裝根目錄的 `windows-profile.json`，捷徑因此開到空的預設資料夾。現在由 `%LOCALAPPDATA%\AIGO LLM Bridge\bindings\<pack_id>.json` 補回原資料夾。
- Claude 長效 token 自動保存（D-57）修正：保存後設定精靈立即顯示已就緒（原本要按重新檢查才會更新）。Windows 精靈移除 token 輸入框。等待按鍵前先清掉授權過程殘留的按鍵，結果不再一閃就關閉。

## [0.9.25] - 2026-12-07

- Windows 的 Claude 長效 token 自動保存（D-57）：精靈與管理台的「開啟授權」改在 Bridge 主控台小程式（`aigo-bridge.exe claude-setup-token`）裡執行官方 `claude setup-token`，結束後自動擷取印出的 token 並以 DPAPI 保存，不需複製貼上。擷取不到時視窗保留 token，不再一結束就關閉（原本擁有者看不到 token）。
- 管理 API 新增 `POST /manage/claude-login`（body `{}`，同一時間只開一個）；管理台 Claude「設定」新增「開啟授權」按鈕。macOS 仍在 Terminal 執行，由擁有者貼上。
- 文件：AI agent 若在 Claude／Codex 桌面 App 的沙箱內，Windows Setup 與首次啟動必須在沙箱外執行（沙箱會把 AppData 重導到 App 的 `Packages\…\LocalCache`）；新增 0.9.11 收據。

## [0.9.24] - 2026-12-07

- 管理台「連線與設定」新增「模型帳號」卡片：直接設定 Claude 長效 token 與 Codex 裝置帳號（D-56），狀態與總覽的模型來源同步；不需經過設定精靈。
- 設定精靈第 2 步：Codex 與 Claude Code 列為同等來源（移除 Claude 的「選用」與「預設使用 Codex」），Codex 改為登入裝置帳號，不再提示在自己的終端機執行 `codex login`（那會改動擁有者本機 CLI 的登入）。
- 移除側欄裝飾用的「本機工作空間」區塊與「工作空間」導覽標題／麵包屑；工作空間（一個空間含多把 KEY）尚未實作，與每把 KEY 的隔離目錄（D-54）無關。

## [0.9.23] - 2026-12-07

- 裝置層級的 LLM 帳號（D-56）：Codex 改為一個裝置帳號，所有 KEY 共用，取代 0.9.21 的每把 KEY 各自登入；Claude 維持一組裝置 setup-token。兩者都不是擁有者自己的 CLI 登入，換帳號不改 KEY、URL、device 或 Worker，下一個請求即用新帳號。
- Codex 裝置帳號兩種設定：管理台「開啟登入」在保留目錄 `profiles/c0de0000…` 執行官方 `codex login`，各 KEY 的 `auth.json`／`auth.lock` 以符號連結共用（不允許符號連結時改複製，到期前先由帳號目錄刷新）；或貼上 ChatGPT 個人存取 token（`at-`，DPAPI／Keychain 保存為 `codex-access-token`，以 `CODEX_ACCESS_TOKEN` 交給子程序，優先於登入）。
- 管理 API：新增 `/manage/codex-login`、`/manage/codex-token`、`/manage/codex-logout`，移除 `/manage/keys/codex-login`；`state.auth.codex` 改回 `mode`、`token_set`、`login_set`，移除 `keys`。管理台 KEY 列表移除「Codex 登入」欄，改在 Codex 卡片「設定」。設定精靈的 Codex 登入不再需要先建立 KEY。
- 升級：0.9.21 每把 KEY 已有的 Codex 登入，第一把被使用的會搬為裝置帳號（已有裝置帳號時不覆蓋），不需重新登入。

## [0.9.22] - 2026-12-07

- OpenRouter 牌價與用量回傳對齊（D-55）：`/api/v1/models` 與模型 endpoints 的 `pricing` 改回 OpenRouter 公開目錄原樣（原始價格字串、分段價 `overrides`、條件欄位與其他公開價目），快取過期或從未載入時會先刷新，失敗保留上次取得的值並 60 秒後再試。
- 計費的分段價改照 OpenRouter 規則：`min_prompt_tokens` 為「大於」門檻才套用（原為大於或等於），多筆符合時保留原順序、後者覆蓋，並支援 `utc_days`／`utc_start`／`utc_end` 時段條件；無法辨識的條件使該模型視為無牌價、不推論。
- `GET /api/v1/key` 的 `usage` 改為終身累計，新增 `usage_daily`／`usage_weekly`／`usage_monthly` 與 OpenRouter 其他必填欄位；收據依保留期刪除或清除紀錄時，花費先彙總到新表 `usage_archive`（每把 KEY 每 UTC 日一列）。
- `GET /api/v1/generation` 補齊 OpenRouter 必填欄位，含 `finish_reason`、`cache_discount`；`requests` 新增 `finish_reason`、`cache_discount` 欄位。模型列表與 endpoints 補齊 OpenRouter 必填欄位。

## [0.9.21] - 2026-12-07

- 依 R-32／D-54 每把 client KEY 的 Claude／Codex CLI 改在自己的隔離目錄（`profiles/<profile_id>`）執行，不再讀擁有者自己 CLI 的設定、記憶、AGENTS.md／CLAUDE.md、MCP、session 或登入；每請求新建空白工作目錄。`api_keys` 新增 `profile_id`，輪替保留、撤銷刪除、啟動清孤兒。
- Claude 改用擁有者以 `claude setup-token` 產生、在管理介面或設定精靈貼上的共用長效 token（DPAPI／Keychain）；Codex 每把 KEY 在自己的目錄登入。新增 `/manage/claude-token`、`/manage/keys/codex-login`，錯誤新增 503 `profile_isolation`／`session_isolation`。
- 常駐預熱 Codex 停用（resident 固定 0），所有請求冷啟動；模型清單與能力證據改為每把 KEY 分開。
- 升級注意：既有 KEY 須在管理介面各自登入一次 Codex，Claude 須先貼上長效 token，否則回 not ready。

## [0.9.20] - 2026-12-07

- OpenRouter 參數相容（D-51～D-53、R-33）：新增裝置設定 `parameter_policy`（預設 strict）；openrouter 政策下 temperature、max_tokens 等無等價 CLI 控制的欄位改為忽略，欄位名列在 `X-Bridge-Ignored-Parameters`，`provider.require_parameters:true` 時仍 400。
- 接受 `models`／`route` 備援（只在無用量的推論前失敗時切換）、完整 provider 偏好（全部排除回 404 `no_endpoints_found`）、`cache_control`、`trace`、`stream_options`、訊息 `name`、`plugins`（response-healing 生效）、模型後綴 `:thinking` 等、`reasoning.enabled`／`exclude`。
- Claude 模型支援多輪歷史（序列化成單一 user turn，非原生 role 邊界）。
- 回應補 `provider`、`native_finish_reason`、`usage.is_byok`、`X-Generation-Id`；新增 GET `/api/v1/generation`、`/api/v1/key`、`/api/v1/tools`、`/api/v1/models/{author}/{slug}/endpoints`，`/api/v1/models` 補牌價、架構與 supported_parameters。
- Worker 0.9.7-relay：轉送上述 GET 路徑（generation 只轉送驗證過的 id query）與兩個新 header；需擁有者另行部署。仍不提供串流。

## [0.9.19] - 2026-12-02

- Relay 開發依賴：`ws` 以 overrides 升到 8.23.0（GHSA-37g9-w4hg-h9qr，wrangler／miniflare 釘 8.21.0）；只影響本機 wrangler 工具，Worker 執行碼不變。

- Windows 0.9.6：Codex CLI 路徑失效時自動改用目前安裝的 Codex 桌面 App（MSIX）內附 `codex.exe`。WindowsApps 路徑帶版本號，Codex App 自動更新後原設定路徑消失，原本整台 Codex 回 503 `cli_missing`（呼叫端全部退回備援）；現在設定路徑不存在或留空且 PATH 找不到時，從目前使用者登錄讀 `OpenAI.Codex_*` 套件安裝位置、取最新版本。不需管理員權限、不列舉 WindowsApps、不改使用者設定；Mac 不受影響。

## [0.9.18] - 2026-11-18

- 依 D-50 圖片／請求上限照上游：請求 body 3 MB→32 MiB（Claude Code 請求上限）；Claude 每張 2 MB（解碼）→10 MB（base64，同 Claude API）；Codex 不另設每張上限；取消工具模式 8 張上限。
- Worker 0.9.6-relay：body 逐塊 JSON 跳脫、48 MiB 待送總量預算（Durable Object 128 MB），超 6.1 MB 的單筆只送給宣告 `max_work_bytes` 的 agent，舊 agent 回 413 不派送；需擁有者另行部署，未部署前經 Worker 的請求仍受 3 MB 限制。

## [0.9.17] - 2026-11-18

- 工具模式（tools）接受 user 訊息的 image_url：序列化歷史以「[image N]」標記，圖片附在序列化內容後，走既有圖片驗證與 Codex 圖片輸入；一次最多 8 張，其他角色仍僅文字。之前同時帶 tools 與圖片一律回 400「工具模式暫僅接受文字」。

## [0.9.16-mac.1] - 2026-10-24

- 依owner明確要求交付Mac限定32 operator設定：LLM／Decisions共用workers32與pending32，保留Codex minimal4＋standard4；Claude cold、常駐初始化不推論。原設定工具已支援，無新增推論／Relay協定變更。
- 延續已合併0.9.15 runtime；本輪只以零推論設定／公開metadata及preflight／安裝啟停驗收，不跑併發或paid推論矩陣。這不是32穩定度／64效能放行，#39／#46／#60與0.9.13–15失敗完整保留。
- 由公開source ZIP更新原profile，保留URL／Key／登入及個人設定；異常保留metadata並回復已驗的原程式／設定。其他安裝者的預設／既有設定與Windows發布不變。

## [0.9.15-mac.1] - 2026-10-24

- 冷Claude在推論CLI啟動前，對單次只讀預檢負值或共享讀取中世代改變最多重新驗證一次；必須取得新且穩定的Ready，否則仍拒絕，不跳過登入、不改帳號、不重送模型。
- 保留啟動等待後世代再檢查及Codex warm世代拒絕；新增RAM `claude_metadata_rechecks`的not_ready／generation_changed計數。推論內容、CLI命令、Decisions StructuredOutput／thinking及共用容量不變。
- 保留0.9.13結果交付及0.9.14預檢驗收失敗紀錄；原機於等待修正時回復0.9.12，未盲重送失敗請求。完整來源／發布／原機驗收見本輪QA。

## [0.9.14-mac.1] - 2026-10-24

- 修正0.9.13公開驗收發現的已完成結果未交付：送出前丟棄可讀／已關閉或超過10秒的idle連線；只對同一已計算result／work ID，暫時傳輸失敗最多補送一次且強制新連線，絕不重送本機推論。
- Worker現有pending-ID刪除使結果交付至多一次；已回accepted:false不再補送，遺失ACK後重複交付亦不冒稱確認成功。401／403等拒絕、格式／大小錯誤、停止或期限已過不補送。
- 新增RAM結果補送計數及固定錯誤分類／phase／HTTP status等診斷，不保存URL、憑證、原始例外或內容。Decisions StructuredOutput與provider邏輯不變；0.9.13已標註驗收失敗，附件保留。

## [0.9.13-mac.1] - 2026-10-24

- Relay 直連 HTTPS 使用有界 keep-alive，長輪詢與結果回傳分離；保留 certifi、既有系統代理與拒絕 redirect，不對已送出的 HTTP／推論自動重試。
- Worker 0.9.5-relay 支援可選 1–8 筆 FIFO 批次、6.1 MB 編碼上限與舊單筆協定；本機已派送與等待總數有界為 64＋8，停止關閉自有連線並隔離舊 session。Worker 需擁有者另授權原地部署。
- health／管理狀態新增數值 Relay transport metadata；不變更 prompt、Decisions StructuredOutput、常駐／容量、裝置或 Key。Mac 實機及公開對照見本輪 QA，Windows 原生訂閱與完整 warm 放行仍獨立。

## [0.9.12-mac.1] - 2026-10-24

- Mac 已驗 Codex 0.163.0-alpha.11／gpt-6.1-sol 的普通文字 Chat 使用純推論 profile，完整保留 caller 指令與歷史，移除無關 agent 工具／環境及 Bridge 固定提示；CLI／catalog 指紋不符先走 standard，收據明示原因。
- 兩 profile 租用相符的單次使用 CLI，共用原常駐總額與執行容量；2 常駐分為各1，0可關閉。Decisions StructuredOutput／Claude／外部 schema／工具提案／圖片保留 standard，不重送或改 owner 設定。
- 新增 nullable profile metadata 與公開 catalog provenance／license；native config 衝突在推論前拒絕。修正 Mac console probe 的關閉事件時序，等待 Key 真正清除再驗收。

## [0.9.11-mac.1] - 2026-10-24

- Codex Bridge 子程序排除 functions／clock 內層工具說明；使用 code_mode table，維持 disabled、單題 ephemeral 與工具事件拒絕，不修改個人 CLI。
- Claude 自有 Decisions 明確只允許 StructuredOutput 格式化，直接輸出結構答案，減少先產文字再格式化的重複上下文；保留 typed validator、訂閱登入、max-turns=2 與空本機工具／MCP。Chat 與外部 schema 契約保留。
- 測速工具由相同臨時 Key／UUID 的本機 metadata 讀取 cache／reasoning，未知維持 null；不增加推論或擴張公開 receipt。

## [0.9.10-mac.1] - 2026-10-24

- 精簡 Bridge 專用 Codex goals／技能上下文；每題用同一 app-server 唯讀列出當前技能，再於 ephemeral thread 停用，不改個人 CLI 設定或訂閱。清單異常／取消／逾時在推論前停止。
- 保留常駐 0／2、64 共用容量與逐題隔離／計量；公開小量測速報告補記 request UUID、cache 與 reasoning，區分 mock 估算與真實用量。剩餘 Codex 工具／環境上下文仍有固定成本。

## [0.9.9-mac.1] - 2026-10-24

- Mac 正式 Chat／Decisions 接入 Codex 單次使用初始化常駐池，預設零；owner 明確選擇 2 常駐／64 併發的小量 API 對照。Claude 保持 cold，不宣稱完整效能門檻通過。
- 管理台／本機 API／Mac CLI 原子設定 resident／workers／pending，待命／補池／兩來源執行／清理共用容量，常駐不得超過執行併發；receipt 新增真實 warm／cold 計數。

## [0.9.8-mac.1] - 2026-10-24

- Mac source 整合預設關閉的實驗工具：Codex 單次使用有界 stdio transport、獨立 initialize-only warm pool 與 Mac opt-in 合成實驗工具；正式 Runtime 不建立池。
- 納入常駐零關閉、常駐不得大於併發上限的 RAM 規則與後台契約；完整真實隔離／吞吐／資源門檻通過後才開放管理 UI。詳見 docs/WARM-CLI-PLAN.md。
- 修正 Windows 原生剪貼簿使用 NULL owner 導致寫入失敗；改為本程序 message-only window，保留實際複製／讀回驗收。不發布 Windows 安裝包或改更新政策。
- 新增 opt-in 公開 HTTPS 小量 Chat／Decisions 延遲工具，核對模型、用量、receipt 與原 Key／設定保留，原始內容不落磁碟。

## [0.9.7-mac.1] - 2026-10-24

- Mac source 交付 #36 階段 0–2：固定受理期限、可移除 FIFO、排隊取消／撤 Key／逾時及時釋放，新增受理總數與執行數的獨立設定及 health metadata。
- Decisions 自有固定結構採型別驗證，保留機率／confidence 與成本語意；外部 schema 保持四個一次性隔離子程序並共用剩餘請求預算。
- 新增僅含數值的分段耗時與不啟動訂閱 CLI 的 HTTP 基準工具；warm CLI 池另見 #39。既有裝置、URL、KEY、明確容量與 Windows 發布政策保留；已公開發布並更新原安裝，完整證據見 docs/qa/2026-10-24-macos-queue-release.md。
- 合併重疊的唯讀 auth status、獨立可取消程序與 Claude 自有 Decisions 的 20 ms 冷啟動間距；Claude 自有 Decisions 採原生固定結構輸出並保留 Bridge 語意驗證，外部 schema 仍只走 stdin／隔離驗證。

## [0.9.6-mac.1] - 2026-10-24

- Mac source 安裝器的來源紀錄優先採用 Release ZIP 內的 `source-release.json`；只有來源目錄本身是 git repo 根目錄時才採用其 HEAD，修正 ZIP 解壓在其他 repo 內時誤記外層 commit。驗證失敗在建立版本目錄前即拒絕。

## [0.9.5-mac.1] - 2026-10-23

- Mac 64 併發：Bridge 啟動時將檔案描述符軟上限由 LaunchAgent 預設 256 提高至 4096，修正 64 筆同時推論只有約 40 筆可執行的問題；新增 256 上限下 64 個真實子程序的 HTTP 回歸。

## [0.9.4-mac.1] - 2026-10-23

- Deliver PR #32 shared 64-slot Chat/Decisions core in the Mac source installer; preserve existing profile capacity until explicitly changed with mac_service workers.
- Align Mac key handoff default with 600 RPM; retain existing key limits. Verify installed health capacity without subscription load testing.

## Windows installer 0.9.2

- Enforce machine-wide runtime ownership before opening Store, HTTP or Relay across profiles, source/native installs, API ports, Windows users and TS sessions.
- Keep same-profile activation, background service after window close, safe drain/update/restart and existing device keys/data. Reject another profile promptly instead of retrying a background process loop.
- Add real standard-user/cross-session disposable-runner acceptance and frozen/source contention. No owner OS account changes, Mac publication or Cloud deployment.

## Windows installer 0.9.1

- Rename the product to Local Token Buffet Bridge and the repository to local-token-buffet-bridge; update console and native window branding, guides and repository links.
- Retire obsolete platform deployment instructions while retaining installed profile paths, credentials, package identity and signed update continuity.
- Add a CI branding guard. No installer-owned Worker deployment or Mac release is performed by this change.

## Windows installer 0.9.0

- Integrate Jev Decisions, model discovery and per-call billing without losing the 0.8.1/0.8.2 Windows security controls; extend exclusive binds to Windows source/ZIP entry points.
- Publish and upgrade the existing Windows profile, verify real Haiku/Luna, CLI handoff, original-key HTTPS and restart preservation. New Worker routes are template-only and remain undeployed on the existing endpoint.
- Keep Mac packages and Cloud deployment under their separate owners. Final evidence: docs/qa/2026-10-23-windows-090-jev.md.

## Windows installer 0.8.2

- Make native API and management sockets exclusive on Windows; reject a competing local bind rather than sharing traffic.
- Verify isolated native update, signed public downloads and actual production upgrade/restart with original device URL, keys, metadata and pricing behavior retained.

## Windows installer 0.8.1

- Update the Windows runtime to Python 3.14.9, OpenSSL 3.5.9 and certifi 2026.10.19; enforce the security baseline before packaging.
- Refuse Relay redirects and bound cloud response reads; keep device URL, client keys and metadata unchanged.
- Send caller Claude instructions and schemas only over stdin, and validate schemas in bounded disposable processes with no payload logs.
- Reserve Worker queue slots before body I/O; ship the corrected BYO template without deploying any installer's Worker.
- Pin audited Wrangler/Node prerequisites, hash-lock Python artifacts, pin Windows/shared CI actions and add daily/pre-release dependency gates. No Mac release or Cloud deployment.

## Windows installer 0.8.0

- Add resumable first-install onboarding for subscription CLI authorization, BYO Cloudflare login, explicit account selection, one-click deployment and AI IDE collaboration.
- Limit the reversible AC policy to automatic sleep, hibernate and unattended sleep; preserve screen locking, display, physical buttons and DC settings. Use ordinary permissions first, with an explicit power-only UAC fallback.
- Require a real HTTPS models/chat check with numeric usage.cost and long-lived key handoff before completing setup; retain device data and completion across updates.
- Document CI/CD and Release operations, evidence gates, recovery and installer onboarding in the bundled product handbook.

## Windows installer 0.7.3

- Adopt the contract/billing console visual system across all six Bridge pages, light/dark themes and Windows settings.
- Add the product documentation index, requirements, architecture, full SQLite dictionary, API compatibility, design system, decisions and acceptance matrix; bundle them with Windows and check drift in CI.
- Preserve device URL, key scope, metadata and provider logins; no Cloud deployment or Mac release.

格式參考 [Keep a Changelog](https://keepachangelog.com/),版本號遵循 [SemVer](https://semver.org/)。
0.x 期間 API 可能變動,每次變動都會寫在這裡。

## [Unreleased]

## [0.9.4] - 2026-10-23

- Windows 0.9.3：每裝置標準 64 併發，Claude／Codex、Chat／Decisions 共用；Relay／Worker 控制名額獨立。
- Schema 驗證保持隔離資源預算並在服務內等待名額；同步 API 並行提示詞、新 KEY 600 RPM 與容量 health。
- 本次只發布 Windows；既有 Worker 依本次授權原地更新。Claude 真實 64 負載、>64 與 Mac 新版實機驗收待驗。

## [0.9.3-mac.1] - 2026-10-23

- 管理台區分本機版本、公開 Worker 版本／路由、真實 Chat／Decisions 驗證及時間；一般路由檢查不傳 Key、不推論、不部署。
- 舊 Worker 的新路徑 404 顯示更新需求；串接說明附實際證據及未驗狀態，避免把本機功能當成外網已啟用。
- Mac source 更新保留 profile、固定入口與 owner Key；公開 API 上線驗收與安裝包發布分別記錄。

## [0.9.2] - 2026-10-23

- Adopt independent Local Token Buffet Bridge branding in product UI, documentation, repository description and links; preserve existing device and update identities.
- Keep Windows installer 0.9.1 and Mac release channels independent. Historical platform runtime sources remain compatibility-only.

## [0.9.1-mac.1] - 2026-10-23

Mac source：全機僅允許一個 Bridge runtime；跨 profile、安裝位置、API port 與 macOS 使用者共用固定 loopback 互斥鎖。第二套在 DB／relay 前退出，同 profile 重開仍喚回原管理視窗；正常／異常退出由 OS 釋鎖。補充關窗仍背景供應、明確結束與排空停止的差異。新增現行 BYO source Release／checksum／來源 manifest／ZIP 真安裝閘門與雙平台 README／Agent 引導；Windows 全機限制交由 issue #20，不部署 Worker。

## [0.9.0] - 2026-10-23

- Add caller-scoped model discovery, timestamped capability evidence and explicit synthetic probes without treating picker lists as subscription entitlement.
- Add Jev-compatible Decisions for noul, choice and score; isolate each question, validate through bounded schema helpers and preserve actual-model usage and incomplete billing receipts.
- Include Decisions/discovery examples in Windows setup, BYO/AI IDE handoff and the shared console; preserve the device endpoint, long-lived keys, metadata and Windows 0.8.1/0.8.2 security controls.
- Ship Worker route/template updates without deploying existing Cloud endpoints or releasing Mac packages. New external routes require a separately authorized Worker update.

## [0.8.1-mac.1] - 2026-10-23

同步 Windows 0.7.3 六頁設計、0.8.0 首次設定及 0.8.1 共用安全修補，新增 Mac WKWebView、原生剪貼簿／CSV、AC 自動睡眠同意與還原、KEY／HTTPS 交付及安全來源更新。

### 升級影響
- Mac：需更新來源安裝並重啟，保留原 profile、URL、有效 KEY、模型與推論容量；不自動改電源或登入。
- Windows：只共用設定流程的可覆寫平台方法，不更新其已安裝服務或發布渠道。
- Cloudflare／呼叫端：協定不變，不因這次本機更新重建 Worker 或重發 KEY。
- 發布：Mac source 候選，不建立 tag／Release／DMG；驗收範圍見 docs/qa/2026-10-23-macos-parity.md。

## [0.6.7] - 2026-10-23

Shared security fixes for the Windows 0.8.1 release: redirect refusal, bounded schema validation, minimal provider environment, stdin-only caller data for Claude, and an atomic BYO queue template. This core source version does not publish or upgrade macOS or any Cloudflare deployment.

## [0.6.6-mac.2] - 2026-10-23

Mac source 實機修復候選，不建立 tag／Release、不發布安裝包。設定檔可明確選擇 1–4 個隔離推論子程序，預設維持 1；Mac CLI 先 pause／wait-idle 再重啟。此 Mac 改為 4，消除實測短請求排隊耗盡 Cloud 期限的瓶頸。原 KEY、模型 scope、endpoint、去重與 metadata-only LOG 保留，Windows 正式服務／Worker／裝置資料不變。

## [0.6.6-mac.1] - 2026-10-22

Mac source 驗收候選，未發布任何 macOS／Windows release 或安裝包。補 owner-only SQLite、穩定 LaunchAgent 更新與 rollback、一次性本機 key 交付、cache/reasoning 用量 metadata，以及首次配對後程式重新部署。本輪實機與 Cloud 驗收見 Mac QA；既有 Windows 服務與裝置設定保持原狀。

### 升級影響
- Mac：依 source 安裝流程明確更新；既有設定檔、endpoint 與有效 key 保留。
- Windows：不更新或重啟正在執行的服務，不改 Worker、裝置資料或 key。
- CI：以已核對的 Git 作者別名保留原始歷史並繼續檢查標準名稱；新增身分對應及發布保護回歸。
- 發布：`-mac.*` 候選版本合併不自動建立 tag／Release；本輪不發布任何新安裝包。


## [0.6.5] - 2026-10-22

- CI 將合法協作者尾欄 email 與既有作者 email 採相同身分規則，修正 GitHub 自動合併的誤判；作者名稱、產品檔案、一般訊息與非尾欄仍完整檢查。
- 新增六項規則邊界回歸，保留已發布版本與歷史，不改寫 tag。推論行為仍與 0.6.3 相同。
- 包含 0.6.4 的供應裝置交接指南，只發布 Windows 安裝包，不更新正在執行的安裝或發布 Mac。

## [0.6.4] - 2026-10-22

- 更新已驗證的 Cloud／原版 client 相容邊界、131 工具與成本／receipt 指南；原生 UI 仍待獨立驗收。
- 加入下一階段 Mac BYO 常駐供應裝置的安裝、測試、切換與回退交接；本次不發布 Mac。
- 依既有 CI 規則，隨附文件更新亦提升套件版本；推論行為與 0.6.3 相同，不自動更新或重啟現有安裝。

## [0.6.3] - 2026-10-22

- 支援最多 256 個工具定義，涵蓋 AI EA 的完整 131 工具集；精簡模型輸出 schema，回傳後仍逐工具驗證 JSON arguments。
- 結構化輸出或工具參數驗證失敗，仍保存供應商已回報的 token／成本中繼資料，供 Cloud 原帳本結算。
- Windows 原安裝更新／重啟與 URL／KEY 保留通過；95 項 Python 回歸通過。
- AI EA 原生安裝 UI 未驗收，不把來源或 API 測試代替；不發布 macOS。

## [0.6.2] - 2026-10-22

- Windows：preflight、request ID 去重、執行期限及文字工具提案／工具結果歷史；工具仍由呼叫端執行。
- 新增同 KEY 的唯讀 receipt，復原 RAM 結果與已知 token／cost，不保存原文或重複推論。
- BYO 升級不重寫相同 transport secret，避免啟用舊 Worker；裝置 URL 與 client KEY 保留。
- OpenRouter 非等價參數仍明確拒絕，串流與完整 IDE agent 相容性不列為已支援。
- Windows 真實更新、重啟與訂閱成本核對通過；AI EA 原生安裝 UI 仍獨立待驗，macOS 不發布。
- 舊 Hosted／worker／Python client 僅同步版本常數，無行為變更或部署。

## [0.5.0] - 2026-10-22

Windows 新版改採裝置擁有的 BYO Cloudflare 公開 HTTPS 入口，提供本機管理台、長效 API key 及可交給遠端 IDE 的串接訊息。macOS BYO 實機流程仍待驗證，本版只發布 Windows 原生安裝包。

### 升級影響
- Windows 0.3.x BYO 安裝：以同 InstallRoot 更新並沿用 data_dir，保留 UUID、URL、key hash 與 metadata；先暫停及排空工作，不重開電腦。
- 舊的 desktop 個人端點：與 BYO 設定檔不同，沒有自動搬移其明文 key 或改寫登入。依 BYO 指引建立自己的 Worker。
- macOS：不觸發發布、不改 macOS 安裝及封裝程式碼；本輪未做實機驗收。
- Hosted／舊 worker／客戶端：無行為變更，只同步根版本號；不需部署或修改平台表。
- 不需要 OpenRouter API key：成本來自公開模型牌價，usage.cost 為 USD 估值。

### Added
- Windows Web Console、長效 key 的建立／輪替／撤銷、僅 allowlist metadata 的 LOG 管理。
- 固定 Worker、裝置配對與帳戶綁定；CLI 訂閱登入切換不影響 URL/key。
- OpenRouter 部分相容 POST/GET、非等價參數明確 400，以及實際 token/cache 牌價換算。
- repo 隔離安裝器、doctor、自有 Cloudflare agent 指引、一次性 key 串接訊息。
- Windows CI 實際建置、原生 EXE 隔離 smoke、文件連結及隱私檢查，發布 manifest 含來源 commit 與 SHA256。

### Fixed
- 新設定檔與新建 UI key 預設 Codex；一般設定儲存保留既有明確的預設模型，不意外切到 Claude。
- Windows 中文 CLI 輸出統一 UTF-8；Python 呼叫端需使用有效 CA bundle，保留 TLS 驗證。


## [0.4.0] - 2026-10-22

新增 Mac／Windows 個人本機端點，沿用本人 Claude Code 與 Codex 訂閱登入，並各自安裝與發布。

### 升級影響
- Bridge：不需要重新部署；Hosted 路由與 worker 協定不變。
- 表與環境變數：不需要。
- worker：不需要更新；新個人端點為選用元件。
- 客戶端：不需要重新複製。個人端點只供本機本人使用。

### Added
- 個人端點、CLI 登記、隨機 Bridge 金鑰與非串流文字對話。
- Mac LaunchAgent 與 Windows 使用者排程安裝、更新、移除。
- 共用核心／獨立平台／獨立封裝分層，兩平台各有 CI 與可單獨發布的 CD。
- 安裝包 manifest 記錄來源 commit、平台、版本與 SHA256。


### Fixed
- 直接用瀏覽器開啟個人端點改顯示連線設定頁，提供金鑰取得與測試方式，避免誤認為服務故障；API 驗證仍保留。

## [0.3.0] - 2026-09-28

**破壞性:移除 0.2.0 加入的 Agent Skill 包裝與自動同步。** 這個 repo 是可部署的產品與範例,不是 skill;
自動強制同步對部署用的 clone 有風險。裝過 0.2.0 SessionStart hook 的人,請把設定裡指向
`tools/check_update.py` 的那一項拿掉,用 `npx skills add` 裝過的副本可以直接刪掉。
取而代之的是完整的使用說明:依角色的閱讀路線、取得與更新、機敏資訊、本機開發、工具總覽。

### 升級影響
- Bridge:不需要重新部署(程式行為沒有變,只有版本號)
- 表、環境變數:不需要
- worker、客戶端:不需要更新;從這一版起可從 Release 直接下載
- 裝過 0.2.0 skill 或 hook 的人:照上面拿掉

### Added
- `docs/11-security.md`:每把金鑰放哪裡、不能放哪裡、保存什麼資料、公開 repo 的防線、外洩怎麼辦
- `docs/12-local-development.md`:本機跑 Bridge(記憶體存放)與模擬 OpenRouter、接 worker、端到端檢查
- `tools/README.md`:每支工具做什麼、動不動正式資源、需要什麼憑證
- `tools/scan_secrets.py` 與 CI 的 `secrets`:擋金鑰、token、`*.env` 之類的檔案,連 commit 歷史一起查;輸出不顯示命中的內容
- Release 附上 `aigo_bridge_worker.py`、三個開機自動啟動範本與三種客戶端,
  `releases/latest/download/<檔名>` 永遠指向最新版
- README:這個 repo 裡有什麼、依角色從哪裡開始、取得與更新
- docs/04:下載 worker 的指令(macOS／Linux／Windows)、更新 worker
- CI 的 `docs`:所有 Markdown 的相對連結都要存在、每份文件都列在 README

### Changed
- CHANGELOG 每一版固定寫「升級影響」(CONTRIBUTING §4)
- docs/07 §6 升級:改為逐步的升級與退版流程
- `examples/hosted-app-caller`:補前置條件;本機試跑改用 env 檔,不把金鑰放在指令列
- docs/03:`bridge.env` 放 repo 外、設完存進密碼管理工具後可刪
- `tools/provision_tables.py` 的說明更正為五張表

### Removed
- `SKILL.md`、`tools/check_update.py`、`resources/hooks/`,以及 README 的「安裝 Skill」「保持更新」

## [0.2.0] - 2026-09-28

這個 repo 同時是一個 **Agent Skill**:`npx skills add AI-GO-APP/local-token-buffet-bridge` 安裝後,
AI agent 會依 `SKILL.md` 協助部署、接上與營運 Bridge,並與 歷史平台部署工具 同樣自動保持最新。
Bridge、worker、客戶端的行為沒有變。

### Added
- `SKILL.md`:Skill 主文件——自我更新(Phase -1)、使用邊界、意圖分流、呼叫端與部署的硬規則、版本對照
- `tools/check_update.py`:與 歷史平台部署工具 相同的更新檢查(3 小時節流、多安裝註冊、發現新版即強制同步);
  狀態檔 `~/.aigo/llm_bridge_update_check.json`,與 歷史平台部署工具 分開
- `resources/hooks/`:Claude Code 與 Codex 的 SessionStart hook 範本
- `tools/version.py`:`VERSION` 為單一來源,同步 Bridge、worker、Python 客戶端的版本常數;
  `--bump` 同時把 CHANGELOG 的 [Unreleased] 改成新版段落
- `CONTRIBUTING.md` 與 PR 範本:分支 → PR → CI → 合併的維護流程、bump 規則、CHANGELOG 寫法
- CI:`skill`(版本一致、SKILL.md 指到的路徑都存在)、`version-bump`(PR 改到發布內容就必須 bump)
- `release` workflow:`main` 上的 `VERSION` 變了就自動建立 tag `vX.Y.Z` 與 GitHub Release

### Changed
- README 改寫:兩種用法(裝成 Skill／直接當套件)、安裝 Skill、保持更新、版本、參與開發
- docs/07 §6 升級:先比對線上 `/healthz` 與 `VERSION`,可用 tag 固定部署版本

### Fixed
- 禁字清單改由 repository secret 提供:原本的 repository variable 會以明文印在公開的 CI 紀錄裡

## [0.1.0] - 2026-09-27

第一個可用版本:本機 Claude Code 與 OpenRouter 並用,由每位使用者自己選優先順序。

### Added
- **`model: "auto"`**:依使用者選的優先順序,在本機(使用者自己的 Claude Code)與雲端(OpenRouter 或 Anthropic)之間主備切換。
  使用者還沒選之前回 `409 priority_required`,**不套任何預設**;只有「換後端可能就會成功」的錯誤才切換,串流只在出字前切換;
  回應以 `x_bridge.priority` / `fallback` 與 `X-Bridge-Priority` / `X-Bridge-Fallback` 註明
- `GET/PUT /bridge/preferences`:依 app × 使用者存優先順序,並回報兩個選項當下是否可用;新表 `biz_bridge_prefs`
- 設定 `BRIDGE_AUTO_LOCAL`、`BRIDGE_AUTO_CLOUD`(auto 的預設候選)、`OPENROUTER_BASE_URL`
- **呼叫端正本 `clients/`**:瀏覽器 `bridge.ts`(優先順序、串流、工單)、Custom App Server Action 用的貼上區塊
  `bridge_block.py`、只用標準函式庫的 Python 客戶端 `aigo_bridge.py`(同步、串流、工單、優先順序、綁定、HMAC)
- `examples/minimal-custom-app`:第一次使用先選優先順序的關卡元件、四支薄殼 action;`examples/hosted-app-caller`(FastAPI)
- `tools/sync_clients.py`:把 `clients/` 同步進 `examples/`,CI 以 `--check` 擋飄移
- `tools/e2e_auto.py` 與 `tools/mock_openrouter.py`:auto 的本機端到端檢查(可控制雲端故障)
- worker 開機自動啟動範本:Windows 工作排程器、macOS launchd、Linux systemd(`worker/autostart/`)
- worker 環境變數 `AIGO_BRIDGE_CLAUDE`(開機常駐時指定 claude 路徑)
- 文件:03 部署、04 worker、05 呼叫端、06 前端串流、07 營運、08 最佳實踐、10 疑難排解;09 補上 auto、偏好、
  綁定與電腦端點、完整錯誤代碼表;01 補上 auto 的本機與平台端到端結果

### Changed
- README 改寫:定位為「本機 Claude Code 與 OpenRouter 並用」,加入快速上手與文件地圖
- 綁定後不算在線,要等 worker `run` 的第一次心跳
- worker 被撤銷時以結束碼 0 結束,開機常駐不會無限重啟
- 範例 action 改為「貼上區塊 + 幾行」的薄殼

### Earlier development (before 0.1.0)
#### Added
- repo 骨架:README、術語表(CONTEXT.md)、架構(docs/01)、使用邊界(docs/02)
- `tools/lint_terms.py`:檢查 repo 內容與 commit 訊息是否出現不該出現在通用套件的字詞;
  清單由 CI 變數或本機 `.banned-terms` 提供,輸出不回顯命中的詞
- CI:禁字檢查、Python 語法檢查、hosted-echo 單元測試
- P1 實測腳本:`spikes/cli-latency`(S1)、`spikes/hosted-echo`(S2–S4 共用的模擬服務)、
  `spikes/custom-app-client`(S2、S3 的 Custom App)、`spikes/cold-poll`(S4)
- `tools/deploy_hosted.py`、`tools/hosted_env.py`、`tools/aigo_api.py`:部署 Hosted App 與安全地更新環境變數
  (先讀現況再合併;共用池租戶不送 `resources`;錯誤訊息不回顯值)
- docs/01 §5:S1、S3 實測數字與由此得出的設計決定;S2 以標頭確認可行並記下 CSP 限制

- **Bridge v1(`hosted/`,P2 進行中)**:OpenAI 相容的 `/v1/chat/completions`、`/v1/responses`、`/v1/models`、
  `/v1/jobs/{id}`;三種後端 `anthropic/*`(官方 SDK,含拒答後備、參數相容處理)、`openrouter/*`(原樣轉送)、
  `local/self`(本人 worker);source 金鑰 / HMAC / 瀏覽器 session token 三種驗證;worker 綁定碼、長輪詢認領、
  租約、逐段回傳、撤銷;平台自建表或記憶體兩種存放;用量帳
- **Worker v1(`worker/aigo_bridge_worker.py`,只用標準函式庫)**:`enroll` / `run` / `status`;
  啟動前確認是本人互動登入的 Claude Code、拒絕長效 token 模式;只領本人工單;`claude -p` 無工具模式;
  串流逐段回傳且在 `message_stop` 即交付;
  帳號 email、同網域 email 與本機路徑的輸出遮罩(串流時只留可能還沒長完的尾巴不送);
  JSON schema 走 `--json-schema`;對話延續(`--session-id` / `--resume`)
- `tools/e2e_local.py`:以官方 openai 客戶端對 Bridge + 真 worker 做端到端檢查
- docs/09 API 參考:轉譯規則、路由(相容既有 OpenRouter 呼叫端的 model 寫法)、錯誤形狀、表設計

- `tools/provision_tables.py`:建立或補齊四張平台自建表(預設只列計畫)
- `examples/minimal-custom-app`:接上 Bridge 的最小 Custom App(連接我的電腦、瀏覽器直連串流、伺服器端同步呼叫),
  附可直接複製的前端客戶端 `src/lib/bridge.ts`
- docs/01 §5:部署在平台上的端到端結果、共用池配額的觀察

#### Changed
- **思考與 effort 不再寫死**:worker 預設不帶任何 thinking / effort 參數;呼叫端以 `reasoning_effort`、
  `reasoning`(OpenRouter)或 `thinking`(Anthropic)逐次指定,Bridge 依模型轉成實際參數,做不到的列在 `X-Bridge-Dropped`
- `local/self:` 後面接受完整模型 ID;回報實際回答的型號
- 同步等待預設改為 280 秒並新增 `X-Bridge-Wait`;anthropic / openrouter 同步呼叫逾時改為轉工單在背景完成(回 202)
- 所有串流在 280 秒主動收尾(`stream_timeout` 事件 + `[DONE]`)
- JSON 模式下拿掉模型多包的程式碼區塊外框
- 自建表預設前綴改為 `biz_bridge_`(平台慣例);查詢鍵在表上的實體名為 `lookup_key`
- owner / caller user 改以平台使用者 id(`ctx.user_id`)識別,不再以 email

#### Fixed
- 綁定時 Bridge 回 500:平台自建表的 number 欄讀回來是字串,存放層現在依 schema 轉型
- 沒有空白的英數輸出被遮罩扣到最後才送:保留量上限改為 64 字元(email 帳號部分的上限)
- worker 超過 240 秒的工作被截斷卻回報完成:上限改為預設 1800 秒(`AIGO_BRIDGE_JOB_TIMEOUT_S`),
  被中止或輸出不完整一律回報失敗
- 實際型號拿不到:`local/*` 串流的最後一個 chunk 與所有非串流回應的本體都帶 `x_bridge`
  (egress 的 `ctx.http.call` 拿不到回應標頭)
- 沒設雲端金鑰時 409 仍建議改用 `anthropic/*`
- `tools/deploy_hosted.py` 失敗時把原因印在最後一行
