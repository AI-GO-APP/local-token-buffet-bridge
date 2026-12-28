# LLM Bridge 與 OpenRouter 的支援度差異與補足計畫

日期：2026-12-07。狀態：階段 1 已實作於 core 0.9.20（D-51～D-53、R-33，實作狀態見[階段 1](#階段-1參數相容層)），階段 0、2–4 尚未開始。現行契約以 [API](API.md) 為準。

本文件列出「OpenRouter 有、Bridge 端口目前沒有」的功能，並以「除了串流，其餘都要跟 OpenRouter 一樣廣；只有 Claude Code／Codex CLI 本身做不到的才例外」為目標，提出補足計畫。

## 結論

- OpenRouter chat completions 有 44 個頂層請求欄位。Bridge 現在接受 13 個，其中 8 個有實際作用，其餘 31 個非 null 就回 400。
- 計畫完成後，24 個欄位有實際作用或有明確對應行為。`stream:true` 依 owner 決定維持 400。剩下 19 個是 CLI 沒有控制點的例外（抽樣、logprobs、seed 等），改成與 OpenRouter 相同的「忽略並回報」，不再整個請求失敗。
- 除串流外，影響遷移最大的兩個缺口是：**Claude 模型不收多輪歷史**、**SDK 預設參數（`temperature`、`max_tokens`）直接 400**。兩者都在階段 1 處理。
- OpenRouter 的 shell、bash、apply_patch、web fetch 都不在呼叫者的電腦上執行。Bridge 照相同的執行位置來做：apply_patch 與 bash 預設模式只產生提案、由呼叫端執行；web fetch 在 Cloudflare Worker 抓取；只有需要代管沙箱的 shell 列為例外。見 §3。
- 實作會修訂 D-03（非等價欄位一律 400）與 R-05，以及 REQUIREMENTS 中「不宣稱 Responses API、模型路由」的邊界。串流的邊界不變。

## 比對基準與限制

- **Bridge**：`main` 的 `5ddda4d`（core 0.9.19，Worker 0.9.6-relay）。以 `desktop_bridge/contract.py`、`tool_contract.py`、`providers.py`、`service.py`、`cloudflare/src/worker.js` 為準。
- **OpenRouter**：2026-12-07 讀取的官方文件（見文末來源）。chat completions schema 頁有 229k 字元，只逐字讀到前段；`provider`、`plugins` 的子欄位與 usage 細項來自該頁的摘要，沒有逐欄核對。server tools 與 containers 各頁則逐頁讀過。排工作前請重讀對應頁面。
- **CLI 能力**分三個證據等級，表中分別標示：
  - **已實測**：repo 內已有通過的測試或 QA 收據。
  - **介面存在**：本次在這台電腦的 Claude Code 2.1.328 `--help`／執行檔字串、Codex 0.174.0-alpha.17 執行檔字串中找到對應旗標或設定鍵，但沒有跑真實推論。
  - **待 spike**：推測可行，沒有任何證據。
- 本次沒有呼叫任何模型，也沒有動到任何登入、設定或 Worker。
- OpenRouter 的功能持續增加，這是當日快照。

### 判定代號

| 代號 | 意思 |
|---|---|
| 原生 | CLI 有等價控制點，Bridge 只要轉接 |
| Bridge | CLI 不需要支援，Bridge 自己在閘道層實作（路由、格式轉換、後處理） |
| 模擬 | 做得出相同外形，但語意不等價，必須在文件與回應中標示 |
| 例外 | CLI 沒有控制點，Bridge 也無法補，屬於目標允許的例外 |
| 不做 | owner 決定不做，或做得到但違反安全與原文不落地原則 |

## 已決定事項

2026-12-07 owner 決定：

| 編號 | 決定 | 影響 |
|---|---|---|
| 1 | **不支援串流**。`stream:true` 維持 400 | 不改 Relay 協定。Worker 90 秒同步上限、經 Worker 斷線的取消傳播缺口維持現狀；長回覆仍用 `/bridge/v1/jobs` |
| 2 | **其餘都要支援**，CLI 做不到的才例外 | 本文 §1–§5 除「例外」與「不做」以外全部列入計畫 |
| 3 | 訂閱條款由 owner 自行處理 | 本文不再列為風險 |
| 4 | **例外欄位照 OpenRouter 忽略並回報**：預設忽略、請求照常執行，回應 header `X-Bridge-Ignored-Parameters` 列出欄位名；帶 `provider.require_parameters:true` 才回 400。裝置設定 `parameter_policy` 可切回 `strict`（現行行為），既有安裝升級後預設 `strict`，由 owner 明確切換 | 細節見 2.4 |

依決定 2 推定、實作前請 owner 再確認的細節：

| 項目 | 推定做法 |
|---|---|
| 網路搜尋 | 照 OpenRouter 依請求啟用（`plugins`、`:online`、`openrouter:web_search`）。另提供 Key 層級的停用開關，因為它會額外消耗訂閱額度 |
| shell 與 `bash` 的代管沙箱模式 | 列為例外，理由見 §3 |

## 1. API 面

| OpenRouter 有 | Bridge 現況 | 判定 | 補法 |
|---|---|---|---|
| Chat Completions（`/api/v1/chat/completions`） | 有，僅非串流 | — | 見 §2–§4 |
| Responses API（`/api/v1/responses`） | 無 | Bridge | 非串流的格式轉接，共用同一個 `Inference` 核心。Codex app-server 本身就是 Responses 風格的事件，轉換成本低 |
| Anthropic Messages（`/api/v1/messages`） | 無 | Bridge | 同上，Claude 的 stream-json 事件本來就是 Messages 形狀 |
| Decisions（`/api/alpha/decisions`） | 有（0.9.0） | — | 已對齊外形，機率不是 Jev 校準值 |
| Extractions（`/api/alpha/extractions`） | 無 | Bridge | 與 Decisions 相同做法：結構化輸出加型別驗證 |
| Embeddings、Rerank | 無 | 例外 | 兩個 CLI 都沒有向量或重排端點 |
| 圖片生成（`/api/v1/images/generations`、`modalities:["image"]`） | 無，Codex 的 `image_generation` 功能被明確關閉 | 原生（僅 Codex，待 spike） | 開啟 Codex hosted image generation，把產物轉成 base64 回傳；Claude 無此能力。若產物只能落地成檔案，與 D-04 衝突，改列例外 |
| 影片生成、TTS、STT | 無 | 例外 | CLI 無對應 |
| Batch API（半價、24 小時） | 無；`/bridge/v1/jobs` 是單筆非同步，結果只在 RAM 留 10 分鐘 | 不做 | 訂閱沒有批次折扣；24 小時結果保存違反 D-04 原文不落地 |
| Files API、Containers | 無 | 不做 | 同樣違反 D-04；檔案以 request 內嵌方式處理（§3） |
| Generation 查詢（`GET /api/v1/generation?id=`） | 只有 `/bridge/v1/receipts/{uuid}`，要呼叫端自帶 UUID | Bridge | 用既有 SQLite metadata 回 token、cost、model、耗時；不含原文 |
| 目前 Key 資訊（`GET /api/v1/key`）、Credits | 無 | Bridge／例外 | Key 的 label、RPM、終身與日／週／月累計牌價成本可回（D-55）；訂閱餘額查不到，credits 屬例外 |
| Models（`GET /api/v1/models`） | 有，但每個模型只回 id、name、owned_by 和一份寫死的 `supported_parameters` | Bridge | 補 `pricing`（已有牌價目錄）、`context_length`、`architecture.input_modalities`，`supported_parameters` 依模型來源如實列出 |
| Server tools 目錄（`GET /api/v1/tools`） | 無 | Bridge | 列出 Bridge 實際支援的 server tools |
| 模型 endpoints、providers 清單 | 無 | Bridge | 每個模型固定一個 endpoint，可回靜態結果 |
| Presets、Workspaces、Guardrails、Observability／Broadcast、BYOK、OAuth、Organization、SCIM | 無 | 例外 | 這些是 OpenRouter 帳號平台功能，不是模型能力；Bridge 的 Key 管理在本機管理台 |

## 2. chat completions 請求參數

### 2.1 現在就有作用的（8 個）

`messages`、`model`、`response_format`（text／json_object／object 根 json_schema）、`reasoning`（只收 `effort`）、`reasoning_effort`、`tools`、`tool_choice`、`parallel_tool_calls`。

另有 4 個驗證後丟棄：`user`、`metadata`、`session_id`、`provider`（只收 `data_collection`）。`stream` 只接受 `false`。

### 2.2 要補上的（計畫後共 24 個有作用）

| 欄位 | 現況 | 判定 | Claude Code | Codex | 補法 |
|---|---|---|---|---|---|
| `stream` | `true` 回 400 | 不做 | — | — | 依已決定事項 1 維持現狀 |
| `stream_options` | 400 | Bridge | — | — | 搭配 `stream:false` 時接受並忽略（OpenRouter 的 `include_usage` 本身已無作用） |
| `max_tokens`、`max_completion_tokens` | 400 | 原生（Claude）／例外（Codex） | 子程序環境變數 `CLAUDE_CODE_MAX_OUTPUT_TOKENS`（介面存在，待 spike 確認截斷時回報 `max_tokens` 停止原因、且不自動續寫） | 0.174 執行檔找不到輸出上限設定鍵 | Claude 映射並回 `finish_reason:"length"`；Codex 依 2.4 忽略並回報 |
| `models`、`route` | 400 | Bridge | — | — | 依序嘗試已登錄模型。只在前一個模型「確定沒有開始推論」時才換下一個（限流、未登入、模型不可用），已產生用量就不重試。回應的 `model` 填實際模型 |
| `reasoning.enabled`、`reasoning.exclude` | 400 | Bridge | — | — | `exclude` 由 Bridge 過濾回應；`enabled` 對應預設 effort |
| `reasoning.effort` 的 `minimal`、`none` | 400 | 原生（待 spike） | 無 `minimal`；`none` 可能對應 `MAX_THINKING_TOKENS=0` | Codex effort 有 `minimal` | 各來源如實列在 `supported_parameters`，不支援的值依 2.4 處理 |
| `reasoning.max_tokens` | 400 | 原生（Claude，待 spike）／模擬（Codex） | `MAX_THINKING_TOKENS`（介面存在；新模型的自適應思考可能忽略） | 無預算控制，依 OpenRouter 自己的規則換算成 effort | 回應標示實際採用的是預算還是換算後的 effort |
| `reasoning.summary` | 400 | 原生（Codex） | 無對應 | 設定鍵 `model_reasoning_summary`（介面存在） | Codex 映射；Claude 依 2.4 |
| `verbosity` | 未知欄位 400 | 原生（Codex）／部分（Claude） | 與 `--effort` 共用同一個旗標，OpenRouter 也是映射到 Anthropic 的 effort | 設定鍵 `model_verbosity`（介面存在） | Codex 直接映射；Claude 在沒給 reasoning effort 時才採用 |
| `provider`（完整 ProviderPreferences） | 只收 `data_collection` | Bridge | — | — | `only`／`ignore`／`order` 對 `anthropic`、`openai` 兩個來源求值；`max_price` 對牌價目錄求值；`require_parameters` 見 2.4；`allow_fallbacks:false` 時只允許 `order` 內的來源（OpenRouter 的 allow_fallbacks 指供應商備援，與 `models` 無關）；`sort`、延遲與吞吐偏好接受但無作用（每個模型只有一個 endpoint）。`zdr:true`、`tee:true`、`enforce_distillable_text:true`、不含 `unknown` 的 `quantizations` 無法保證，比照 OpenRouter 回「沒有符合的 endpoint」 |
| `plugins`：`web`，以及 `:online` 後綴、`openrouter:web_search` server tool | 400，兩個 CLI 的網路搜尋都被明確關閉 | 原生（待 spike） | 內建 `WebSearch` 工具（介面存在），搜尋在供應商端執行 | 設定鍵 `web_search`（現在設為 `disabled`） | 依請求開啟，只開供應商代管的搜尋，不開本機工具。引用轉成 `annotations` 的 `url_citation`。Key 層級可停用 |
| `plugins`：`file-parser` | 400，PDF 一律拒絕 | 原生（Claude，待 spike）／Bridge（Codex） | stream-json 輸入的 `document` 區塊 | app-server 輸入沒有 PDF 型別 | Claude 原生送 PDF；Codex 由 Bridge 在 RAM 內抽文字（等同 OpenRouter 的 `pdf-text` 引擎），不寫暫存檔 |
| `plugins`：`response-healing` | 400 | Bridge | — | — | JSON 輸出驗證失敗時先做語法修復再驗一次。現在是直接回 502 |
| `plugins`：`context-compression`（原 `transforms: middle-out`） | 400 | Bridge | — | — | 超過 context 時由 Bridge 截中段。需要各模型的 context 長度，0.9.20 尚未實作，先依 2.4 回報 |
| `cache_control`（頂層與 content part） | 400；帶 `cache_control` 的 text part 也會被拒 | Bridge | CLI 自動快取 | 自動快取 | 接受並忽略。快取本來就自動發生，`usage.prompt_tokens_details.cached_tokens` 已如實回報。使用 Anthropic 風格提示快取的呼叫端現在整個請求被拒 |
| `trace` | 400 | Bridge | — | — | 驗型別後丟棄，與 `metadata` 相同處理，不入 log |
| `service_tier` | 400 | 原生（Codex，待 spike） | 快速模式不走訂閱額度，不映射 | 設定鍵 `service_tier`（介面存在） | 只映射 Codex；Claude 依 2.4 |
| `modalities`、`image_config` | 400 | 原生（僅 Codex，待 spike） | 無 | hosted image generation | 與 §1 圖片生成同一項工作 |
| `response_format` 的非 object 根 schema、本地 `$ref` | 400 | 模擬 | 以 object 包一層再拆開 | 同左 | `python`、`grammar` 兩種型別屬例外 |

### 2.3 CLI 沒有控制點的例外（19 個）

| 欄位 | 為什麼是例外 |
|---|---|
| `temperature`、`top_p`、`top_k`、`top_a`、`min_p` | P0 實測 30 次原生旗標全被 parser 拒絕；兩個 CLI 至今沒有抽樣旗標或設定鍵 |
| `frequency_penalty`、`presence_penalty`、`repetition_penalty` | 同上 |
| `seed` | 沒有可驗證的決定性控制 |
| `logit_bias`、`logprobs`、`top_logprobs` | CLI 輸出不含 log probabilities |
| `stop` | CLI 無停止序列。由 Bridge 截斷回覆不會停止上游生成，用量仍照全文計，不能宣稱等價 |
| `prediction` | 無 predicted output 控制 |
| `prompt_cache_key`、`prompt_cache_options` | CLI 自行管理快取鍵與 TTL |
| `debug` | 回顯上游 body 會讓 CLI 內部提示外流，也與原文不落地衝突 |
| `deferred_tools`、`stop_server_tools_when` | OpenRouter 自有的 server tool 迴圈協定，Bridge 不執行工具迴圈 |

### 2.4 例外欄位的回應方式

OpenRouter 的實際行為是：模型或供應商不支援的參數**預設被丟掉，請求照常執行**；只有呼叫端帶 `provider.require_parameters:true` 時才要求全部參數都被支援。Bridge 現在依 D-03 一律回 400，結果是 OpenAI SDK、LangChain 等預設帶 `temperature` 或 `max_tokens` 的 app，接 OpenRouter 可以跑，接 Bridge 直接失敗。

依已決定事項 4，採用與 OpenRouter 一致的行為，並保留可觀察性：

1. 2.3 的例外欄位、以及 2.2 中某個來源不支援的欄位，預設接受並忽略。回應加 header `X-Bridge-Ignored-Parameters: temperature,seed`，preflight 回應的 `ignored_parameters` 同步列出。只列欄位名、不記值，也不寫入 SQLite。
2. `provider.require_parameters:true` 時維持現在的 400 `unsupported_parameter`。
3. 裝置設定加 `parameter_policy`：`openrouter`（上述行為）或 `strict`（現行行為）。既有安裝升級後維持 `strict`，由 owner 明確切換，避免行為無聲改變。
4. `GET /models` 的 `supported_parameters` 依來源如實列出，讓會先查能力的呼叫端自行避開。
5. 型別錯誤、未知欄位、`stream:true` 仍回 400，不放寬。

## 3. 訊息、輸入、輸出模態與工具

| 項目 | OpenRouter | Bridge 現況 | 判定 | 補法 |
|---|---|---|---|---|
| Claude 模型的多輪歷史 | 支援 | 一般模式只收單一 user turn，多輪回 400。但工具模式已經把整段歷史序列化成一則訊息送給 Claude，並通過 131 工具驗收 | 模擬 | 把工具模式的序列化做法用到一般模式。P0 實測過原生 assistant 歷史注入失敗，`--resume` 又需要落地 session，所以只能序列化。回應外形不變，文件標示非原生 role 邊界 |
| message `name` | 支援 | 400 | Bridge | 接受；序列化路徑帶入，其餘忽略 |
| assistant 預填（最後一則是 assistant） | 部分模型支援 | 400 | 例外 | 兩個 CLI 都以 user turn 觸發推論 |
| 圖片：遠端 https URL | 支援 | 只收 base64 data URL | Bridge | 由 Worker 在 Cloudflare 邊緣下載並轉成 data URL，受既有 32 MiB 與記憶體預算限制。本機仍不對外抓取，避免從 owner 的區網發請求 |
| 圖片：assistant／tool 訊息內 | 支援 | 只有 user 訊息可帶圖 | 模擬 | 沿用工具模式的「[image N]」標記做法 |
| 圖片 `detail` | 支援 | Claude 只收 `auto` | 例外（Claude） | Claude 無對應；依 2.4 忽略 |
| PDF（`file` part） | 支援 | 拒絕 | 見 2.2 `file-parser` | |
| 音訊輸入（chat 的 `input_audio`） | 支援 | 拒絕 | 原生（僅 Codex 的 GPT-6.3 Astra，待 spike） | Claude CLI 無對應輸入型別。做法、授權限制與測試見 [聲音輸入規劃](AUDIO-INPUT-PLAN.md) |
| 影片輸入（`video_url`） | 支援 | 拒絕 | 例外 | CLI 無對應輸入型別 |
| 語音轉文字（`/audio/transcriptions`）、語者分離 | 支援 | 支援（D-63） | Bridge | 本機選配元件；不收 `url`、multipart，單一模型 |
| 輸出：圖片 | 支援 | 無 | 原生（僅 Codex，待 spike） | 見 §1 |
| 輸出：音訊 | 支援 | 無 | 例外 | |
| 原生 function calling | 支援 | 以結構化輸出產生「工具提案」（D-07） | 原生（Codex，已實測 `dynamicTools` 7×9 回呼）／模擬（Claude） | 現行 adapter 已可用，外形相容。改走 Codex 原生工具可得到真正的 tool call 事件，列為階段 3 的評估項，不是缺口 |

### Server tools

OpenRouter 的 server tools 沒有一個在呼叫者的電腦上執行：shell 在 OpenRouter 代管的隔離容器（預設不能連外網），bash 預設把呼叫交回呼叫端，apply_patch 只檢查 diff、由呼叫端套用，web fetch 由 OpenRouter、供應商或第三方抓取。Bridge 照相同的執行位置來做，不打開 CLI 的本機工具；現行 `tool_execution_blocked` 防線保留。

| 工具 | OpenRouter 的執行位置與端點 | 判定 | Bridge 補法 |
|---|---|---|---|
| `openrouter:web_search` | 供應商或搜尋服務；chat、Responses、Messages | 原生（待 spike） | 見 2.2 `plugins:web` |
| `openrouter:datetime` | OpenRouter | Bridge | Bridge 直接回目前時間 |
| `openrouter:apply_patch` | 呼叫端套用，OpenRouter 只驗 diff；僅 Responses | Bridge | 與工具提案 adapter 同類：模型產生 patch 提案，Bridge 驗格式後回傳，不碰任何檔案。隨 `/v1/responses` 一起做 |
| `openrouter:bash`（預設 `engine:"auto"`） | 交回呼叫端執行；僅 Messages | Bridge | 同上，只產生指令提案。隨 `/v1/messages` 一起做 |
| `openrouter:web_fetch` | OpenRouter、供應商或第三方抓取，可設 `allowed_domains`／`blocked_domains` | Bridge | 在 Cloudflare Worker 抓取並抽出內容，等同 OpenRouter 自己的 `openrouter` engine。不用 Claude Code 的 WebFetch，因為它會從供應端電腦連線，等於讓持 Key 的人能探測 owner 的區網 |
| `openrouter:shell`、`openrouter:bash` 的 `engine:"openrouter"` | OpenRouter 代管容器，按秒計費 | 例外 | 需要真正隔離的沙箱，在 Windows 上得靠 Docker、WSL 或 Windows Sandbox，等於在供應端電腦上維運一套容器服務。在供應端主機直接執行則違反安全邊界 |
| Containers、subagent、image generation 以外的其他 server tools | OpenRouter | 逐項評估 | 依本表同一原則：呼叫端執行的做提案、雲端執行的放 Worker、需要沙箱的列例外 |

## 4. 回應

| 項目 | OpenRouter | Bridge 現況 | 補法 |
|---|---|---|---|
| SSE 串流 | 有 | 無 | 依已決定事項 1 不做 |
| 單次請求時間 | 沒有 90 秒這種同步上限 | Worker 同步等待上限 90 秒 | 不做串流則維持；長回覆用 `/bridge/v1/jobs` |
| `message.reasoning` | 有 | 不回傳，只在 usage 記 reasoning tokens | Claude 的 thinking 區塊、Codex 的 reasoning summary 事件（介面存在）可填入；`reasoning_details` 的加密內容無法跨請求回放，不提供 |
| `finish_reason` | `stop`／`length`／`tool_calls`／`content_filter`／`error`，另有 `native_finish_reason` | 實際只會出現 `stop` 與 `tool_calls` | 接上 `max_tokens` 後補 `length`；加 `native_finish_reason` |
| `provider`、`X-Generation-Id` | 有 | 無 | 回 `Anthropic`／`OpenAI`；header 回既有的 `gen-` id |
| `usage.cost_details`、`is_byok` | 有 | 只有 `cost` | 可補，值為牌價換算，`is_byok:false` |
| `annotations`（網路搜尋引用） | 有 | 無 | 隨 web 外掛一起做 |
| `logprobs` | 有 | 無 | 例外 |

## 5. 帳號與使用條件

| 項目 | OpenRouter | Bridge | 能不能補 |
|---|---|---|---|
| 瀏覽器直接呼叫（CORS） | 可 | 無 CORS，Key 只能放服務端 | 技術上可加，但Key 進前端是 Bridge 明確不做的事；維持現狀 |
| 可用性 | 多供應商備援 | 取決於 owner 的電腦在線與訂閱登入 | 結構性差異，`models` 備援只能在同一台電腦的兩個來源間切換 |
| 容量 | 依帳號額度 | 每裝置 64 併發、每 Key RPM、訂閱額度 | 結構性差異 |
| 計費 | 實際扣款 | `usage.cost` 是牌價等值，不是實際扣款 | 結構性差異，已如實標示 |
| 模型範圍 | 數百個模型、`:free`／`:nitro`／`:floor`／`:exacto` 等變體 | 只有訂閱可用的 Claude 與 Codex 模型 | `:online`、`:thinking` 可映射到 web 外掛與 reasoning；其餘變體只有一個 endpoint，去掉後綴並依 2.4 回報 |
| Auto Router | 依提示挑模型 | `auto`／`openrouter/auto` 是預設模型的別名 | 維持現狀；R-06 明確不做自動挑選 |
| 資料保存 | 可選記錄 | 原文不落地 | Bridge 較嚴，不需要補 |

## 已經對齊的部分

非串流 chat completions 的回應外形、JSON schema 結構化輸出與輸出驗證、工具提案與工具歷史（最多 256 個定義）、Codex 多輪歷史、base64 圖片輸入（上限照上游）、reasoning effort、`usage` 含快取與 reasoning 細項及牌價成本、Decisions、OpenRouter 風格的錯誤外形。

## 補足計畫

每個階段都依 repo 既有規矩：同一個 PR 更新 [API](API.md)、[REQUIREMENTS](REQUIREMENTS.md)、[DECISIONS](DECISIONS.md)、[ACCEPTANCE](ACCEPTANCE.md)，跑 `pytest desktop_bridge/tests`、`node --test cloudflare/test/relay.test.js`、`tools/check_product_docs.py`、兩個 lint。新增路徑要同步更新 Worker 的路徑白名單，Worker 仍須各安裝者另行授權部署。不做串流，所以所有階段都不改 Relay 協定。

### 階段 0：spike（與階段 1 並行）

階段 1 不依賴 spike 結果，可以同時開工。spike 需要真實訂閱推論，會消耗用量，要 owner 同意後才跑。結果決定 2.2 中「待 spike」各列是做原生映射，還是改列例外。

| spike | 要回答的問題 |
|---|---|
| Claude `CLAUDE_CODE_MAX_OUTPUT_TOKENS` | 截斷時 result 事件的停止原因是什麼、用量是否完整、CLI 會不會自動續寫 |
| Claude `MAX_THINKING_TOKENS` 與 thinking 輸出 | 現行模型是否遵守預算、stream-json 是否給出可回傳的思考文字 |
| Claude `document` 區塊 | stream-json 輸入是否接受 base64 PDF，用量如何計 |
| Claude `WebSearch`、Codex `web_search` | 只開搜尋時 CLI 是否仍維持零本機工具、引用資料的形狀、`--max-turns` 需要放寬多少、用量是否完整 |
| Codex `model_verbosity`、`model_reasoning_summary`、effort `minimal`、`service_tier` | thread 層級覆寫是否生效、reasoning summary 事件形狀 |
| Codex hosted image generation | 產物是事件內 base64 還是落地檔案；若只能落地檔案則與 D-04 衝突，改列例外 |

### 階段 1：參數相容層

不依賴 spike，可以先做。1a 只動本機程式，不必重新部署 Worker；1b 新增 GET 路徑，要更新 Worker 白名單。

1a（`contract.py`、`tool_contract.py`、`providers.py`、`service.py`、`model_catalog.py`、`store.py`）：

1. `parameter_policy` 設定與 2.4 的忽略／回報行為、`provider.require_parameters`。
2. 接受並忽略：content part 與頂層 `cache_control`、message `name`、`trace`、`stream_options`（搭配 `stream:false`）。
3. Claude 一般模式多輪歷史（序列化）。
4. `models`／`route` 備援與完整 `provider` 偏好求值。
5. 模型後綴解析（`:thinking`、`:online`，其餘去除並回報）。
6. `reasoning.enabled`、`reasoning.exclude`。
7. `response-healing`、`context-compression`。
8. 回應補 `provider`、`native_finish_reason`、`X-Generation-Id`、`usage.cost_details`、`is_byok`。
9. `GET /models` 補 `pricing`、`context_length`、`architecture`，`supported_parameters` 依來源如實列出。

1b：`GET /api/v1/generation`、`GET /api/v1/key`、`GET /api/v1/tools`、模型 endpoints。

驗收：以未修改的 OpenAI SDK 預設參數與一個 LangChain 預設設定各打一輪，`openrouter` 政策下成功且 header 列出被忽略的欄位；`strict` 政策下 2.3 的例外欄位仍回 400。

**實作狀態（core 0.9.20、Worker 0.9.7-relay）**：1a 的 1–6、8、9 與 1b 全部完成，回歸測試在 `desktop_bridge/tests/test_openrouter_compat.py` 與 `cloudflare/test/relay.test.js`。與計畫不同之處：

- `context-compression` 只依政策回報，沒有實作截斷（缺各模型 context 長度）。
- 回應沒有補 `usage.cost_details`，只補 `is_byok:false`。
- `strict` 政策下並非完全沿用舊行為：`provider` 的 order 等偏好、`plugins` 的 response-healing、`cache_control`、`name`、`trace`、`stream_options`、Claude 多輪歷史這些已有等價結果的項目，不論政策都接受；只有 2.3 的例外與尚待 spike 的欄位仍回 400。
- `GET /models` 的 `context_length` 一律 null。

**價格回傳對齊（core 0.9.22，D-55）**：0.9.20 的 GET 端點與 OpenRouter 有五處價格差異（科學記號價格字串、列表少了分段價、列表只讀快取不刷新、Key 用量只算保留期且無日／週／月分項、generation 缺必填欄位），另有計費分段門檻用「大於或等於」並重新排序。已全部改照 OpenRouter：列表回公開目錄原樣價目並會刷新、計費照 OpenRouter 條件與順序（含時段條件）、Key 用量終身累計並有日／週／月分項、四個端點補齊 OpenAPI 必填欄位。回歸測試在 `desktop_bridge/tests/test_pricing_parity.py`。仍不同之處：generation 明細依 `retention_days` 刪除後 404；Bridge 沒有的資料（上游成本、BYOK、預算、媒體與搜尋計數、uptime）回 null 或 0。
- 新 GET 路徑與 `X-Generation-Id`、`X-Bridge-Ignored-Parameters` 經公開 HTTPS 轉送，需要擁有者把自己的 Worker 更新到 0.9.7-relay；本機 API 不受影響。

### 階段 2：spike 確認後的原生映射

依階段 0 結果逐項實作，未通過的改列例外並更新 2.3：

1. `max_tokens`／`max_completion_tokens`（Claude）與 `finish_reason:"length"`。
2. `reasoning.max_tokens`、`reasoning.summary`、effort `minimal`／`none`、`verbosity`，回應加 `message.reasoning`。
3. Codex `service_tier`。

### 階段 3：多模態與網路

1. PDF：`file` content part 與 `file-parser`。
2. 遠端圖片 URL（Worker 邊緣下載）。
3. 網路搜尋：`plugins:[{id:"web"}]`、`:online`、`openrouter:web_search`，`annotations` 引用，Key 層級停用開關。
4. `openrouter:web_fetch`（Worker 抓取）、`openrouter:datetime`。
5. 非 object 根 schema 與本地 `$ref`。
6. Codex 原生工具呼叫的評估：與現行提案 adapter 比較正確率與用量，再決定是否切換。

### 階段 4：其他 API 面

1. 非串流的 `/api/v1/messages`、`/api/v1/responses` 格式轉接。這兩個是 IDE 內建 agent 引擎最常要求的協定，[第三方串接說明](THIRD-PARTY-INTEGRATION.md)目前把它們列為不相容。要注意：要求串流的 agent 引擎接了仍不能用。
2. 隨這兩個端點加上 `openrouter:apply_patch`（Responses）與 `openrouter:bash` 預設模式（Messages）的提案。
3. `/api/alpha/extractions`。
4. Codex 圖片生成與 `modalities`、`image_config`（視 spike 結果）。

## 風險與附帶發現

- **CLI 版本漂移**：這台電腦的 Codex 是 0.174.0-alpha.17，repo 的純 Chat profile 釘在 0.163.0-alpha.11。本文的「介面存在」是對 0.174 查的，實作前要對實際支援的版本重查。app-server 仍標示 experimental。
- **Claude 的固定輸入成本**：序列化多輪歷史會讓每一輪都重送完整歷史，且無法利用呼叫端指定的快取斷點；用量會比原生 API 高。
- **不做串流的限制**：要求串流的 OpenAI SDK 呼叫、IDE agent 引擎仍無法使用；超過約 90 秒的同步回覆仍會 408。
- **文件漂移**：[API](API.md) 的「傳輸與授權」一節仍寫請求上限 3,000,000 bytes，同一份文件後段與 D-50 已改為 32 MiB。
- **工作目錄**：分析進行中，這個 checkout 的 `main` 從 `8822bfd`（0.6.3 時期的未提交工作，已另存到 `wip/per-key-profile-0.6.3-base`）被快轉到 `5ddda4d`。本文件以快轉後的程式為準。

## 來源

- [OpenRouter docs index](https://openrouter.ai/docs/llms.txt)
- [OpenRouter API reference index](https://openrouter.ai/docs/_llms/api-reference.txt)
- [OpenRouter guides index](https://openrouter.ai/docs/_llms/docs.txt)
- [OpenRouter parameters](https://openrouter.ai/docs/api/reference/parameters)
- [OpenRouter streaming](https://openrouter.ai/docs/api_reference/streaming.md)
- [OpenRouter chat completion schema](https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion.md)
- [OpenRouter server tools](https://openrouter.ai/docs/guides/features/server-tools.md)：[shell](https://openrouter.ai/docs/guides/features/server-tools/shell.md)、[bash](https://openrouter.ai/docs/guides/features/server-tools/bash.md)、[apply patch](https://openrouter.ai/docs/guides/features/server-tools/apply-patch.md)、[web fetch](https://openrouter.ai/docs/guides/features/server-tools/web-fetch.md)、[containers](https://openrouter.ai/docs/guides/features/containers.md)
- repo 內：[API](API.md)、[DECISIONS](DECISIONS.md)（D-03、D-04、D-07、D-50）、[REQUIREMENTS](REQUIREMENTS.md)（R-05、R-06、R-09）
- P0 的 43 欄位盤點與 30 次抽樣旗標測試：`docs/P0-live-validation-2026-10-22.md`，不在 `main`，只存在於分支 `wip/per-key-profile-0.6.3-base`（commit `24652e4`）
