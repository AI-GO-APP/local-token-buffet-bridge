# 現行 API 與 OpenRouter 相容契約

本機管理 API：POST `/manage/check-public` body `{}` 明確執行無 Key、無推論的公開 route check；原 Host／Origin／管理 session 邊界不變，不能由 Key 操作。GET `/manage/state` 的 `public_endpoint` 與 `/manage/handoff` 包含 route evidence／時間及未驗說明。POST `/manage/test-connection` 新增選用 `protocol`（chat 預設、decisions），沿用 endpoint、provider、model、Key 核對及單測試鎖；Decisions 使用固定 noul 合成內容，成功需答案型別／範圍、實際 model 與數值成本。Chat 亦核對實際模型及成本。404 指向同一 Worker 更新，不自動重試或部署。

Mac source 與 Windows 共用下列外部 API。Mac 管理台另提供 `/manage/macos-onboarding/{action}`（與 Windows 的 action 契約相同，平台授權除外）、`/manage/macos-console/browser` 及 `/manage/macos-update/apply`，均受原 loopback／Host／session 驗證保護。更新只使用安裝時記錄的來源路徑，不接受瀏覽器指定任意目錄。見 [Mac 設定](MACOS-SETUP.md)。

適用 `desktop_bridge/contract.py`、`tool_contract.py`、`service.py` 與 BYO relay。這是相容子集，不是 OpenRouter 全功能代理。JSON object Key 排列不構成協定契約；不保證 OpenRouter 供應商產生的 id／指紋／回答值相同。

## 傳輸與授權

Base URL `https://<自己的-worker>.<自己的-subdomain>.workers.dev/api/v1`。帶 `Authorization: Bearer <Key>`、JSON POST 用 `Content-Type: application/json` 與 Content-Length。請求最多 32 MiB（D-50），不收 chunked body。`HTTP-Referer`／`X-Title` 可保留，無授權作用。不提供公網 CORS；Key 放服務端 secret，不放公開網頁。

| 方法／路徑 | 成功與責任 |
|---|---|
| GET `/api/v1/models`、`/v1/models` | 200 `{object:"list",data:[...]}`，依 Key provider scope／CLI 狀態篩選登錄及發現模型。R-33 起每筆另有 `provider_name`、`architecture`、`pricing`、`context_length:null`、`supported_parameters`，D-55 起再補 `default_parameters`、`supported_voices`、`links.details`、`endpoints`。`pricing` 是對應 OpenRouter 模型的公開價目原樣（原始字串、`overrides` 分段與時段條件、web_search 等 Bridge 不計費的價目一併列出），快取逾 900 秒或從未載入時先刷新；刷新失敗回上次取得的值，從未取得為 null，60 秒內不重試。不是訂閱權限證明。 |
| GET `/api/v1/models/{author}/{slug}/endpoints` | R-33：OpenRouter 形狀的單一 endpoint（每個模型只有一個執行來源），D-55 起含 OpenRouter 全部必填欄位；`pricing` 同模型列表再加 `discount:0`，`tag` 為 anthropic／openai，uptime／latency／throughput 無資料為 null；找不到 404。 |
| GET `/api/v1/generation?id=gen-…` | R-33：同 Key 的已知 metadata；D-55 起回 OpenRouter 全部必填欄位：`total_cost`／`usage`（牌價估值）、`cache_discount`（快取價目省下的 USD，快取寫入較貴時為負，無快取 token 為 null）、`finish_reason`／`native_finish_reason`、token 明細、`latency`（總耗時 ms）、`generation_time`（CLI 推論 ms）；Bridge 沒有的資料（upstream、app、BYOK、媒體／搜尋計數等）為 null 或 0。不含內容。收據依 `retention_days` 刪除後 404；其他 Key 或不存在 404，id 格式錯誤 400。 |
| GET `/api/v1/key` | R-33／D-55：OpenRouter 全部必填欄位。`usage` 為本 Key 終身累計牌價成本，`usage_daily`／`usage_weekly`（週一起）／`usage_monthly` 依 UTC 計；刪除或清除收據不減少。輪替後的新 Key 從 0 起算（與 OpenRouter 新 Key 相同）。`limit`／`limit_remaining`／`limit_reset`／`effective_budget` 為 null、`budgets` 空、BYOK 用量 0（訂閱餘額不可查）；`rate_limit` 回本 Key RPM。 |
| GET `/api/v1/tools` | R-33：Bridge 提供的 server tools，目前空清單（D-53）。 |
| GET `/bridge/v1/model-capabilities` | scope 下的模型、native id、availability／checked_at／expires_at 與 Decisions 驗證證據；另有 `transcription`（model、available、diarization、max_speakers、max_seconds、max_sync_seconds）。不推論。 |
| POST `/bridge/v1/models/refresh` | 空 object 重新讀取裝置帳號的 Codex／Claude 模型清單並一起刷新 OpenRouter 牌價（D-59），不推論；短時間重複刷新合併，參見下方快取規則。 |
| POST `/bridge/v1/models/probe` | 僅接受 model 與 protocol（chat／decisions）；固定合成輸入的真實推論，消耗用量／限流，沒有自訂 prompt。 |
| POST `/api/alpha/decisions` | Jev 相容 state／questions body；200 answers 與 input_tokens／output_tokens／cost，逐題隔離、依原順序呼叫。不是 Jev 模型或校準機率。 |
| POST `/api/v1/chat/completions`、`/v1/chat/completions` | 200 標準非串流 completion，或明確 error；不以 202 取代 completion。 |
| POST `/api/v1/audio/transcriptions`、`/v1/audio/transcriptions` | D-63：錄音轉文字＋語者分離，OpenRouter STT 格式；同步，錄音 10 分鐘以內。需要選配元件，見下方「錄音轉錄」。 |
| POST `/bridge/v1/jobs` | 同推論 body（Chat、Decisions 或轉錄，依 body 形狀判斷）；202 `{id,status,created}`。Bridge 擴充，適合排隊／長工作。 |
| GET `/bridge/v1/jobs/{id}` | 同 Key 查詢；有 RAM result 回標準 completion；結果過期描述為 expired／410，HTTP 本身仍可為 200。 |
| POST `/bridge/v1/preflight` | 驗 Key／模型／參數／目前接單與容量，回 ready、model、subscription_verified:false、expires_in_s；不是實際訂閱或價格推論成功證明。 |
| GET `/bridge/v1/receipts/{uuid}` | 同 Key 依 client request UUID 查執行與 billing metadata；原文過期後仍可取得已知計量。 |
| GET `/health` | 不需 Key，公開健康／版本／接單；Worker 另有近期裝置在線判斷，不公開帳號或機器識別。 |

選用 `X-AIEA-Request-Id` UUID：本機以 Key＋UUID 去重。相同 body 在 RAM 有 task 時回同一工作；內容不同 409 request_conflict；已受理但 RAM 不在時 409 request_already_processed，不重跑。不是通用 OpenRouter idempotency 規格。`X-Bridge-Deadline` 是 Unix 毫秒 deadline 的 Bridge 擴充，會縮短可用執行時間。

Decisions／模型查詢完整欄位與範例見 [專用指南](JEV-COMPATIBILITY.md)。Decisions 必填實際 model／state／questions，支援 noul、choice、score，最多 100 題；不接受 auto，不暗中換模型或重試。逐次按 CLI 回報實際模型核對後計價，再加總每次已計算成本，保留 cache／reasoning 細項；模型缺失／不符時回 502 並標記未知計量，不以請求模型捏造金額。失敗後同 Key receipt 的 billing_status.complete／calls_started／calls_completed 區分已知成本與未完整計量，未知不是零。jobs／preflight 亦接受 Decisions body，去重包含 protocol 與問題／criteria 順序；trace／state／questions 不落地。

D-59：模型清單來自裝置帳號本身，成功時快取 24 小時、失敗 300 秒後重試；Bridge 啟動時、每 24 小時、refresh 與帳號登入狀態變動時重新讀取，並一起刷新 OpenRouter 牌價。Codex 用 app-server model/list（含 hidden），清單外的已登錄模型標為 unavailable `not_in_account_catalog` 並從模型列表移除；Claude 用 stream-json initialize 取得 /model 選單，只新增模型（Claude 也接受選單外的明確 ID）。成功／失敗推論證據 60 秒；登入檔／CLI 設定變動使證據失效，執行中偵測變動即停止後續題目。GET／refresh 不建立推論 thread／turn，也不送任何訊息。相同登入下 refresh 最短 5 秒合併，避免持 Key 者反覆啟動 CLI 探查；登入世代改變不等待此間隔。這些變更只更新 repo Worker 範本，既有 Cloud 端點需另外授權部署；不得以本機通過宣稱新 HTTPS 路徑已驗證。

## 錄音轉錄與語者分離（D-63）

用裝置自己的顯示卡執行，不消耗 Claude／Codex 訂閱；任何有效 Key 都能用，不看來源 scope。

```json
{"model": "local/whisper-large-v3-diarized", "language": "zh", "response_format": "verbose_json",
 "input_audio": {"data": "<base64，不加 data: 前綴>", "format": "mp3"}}
```

| 欄位 | 規則 |
|---|---|
| model | 必填，只有 `local/whisper-large-v3-diarized`；其他值 404。 |
| input_audio | 必填 `{data, format}`。FFmpeg 能解的格式都收，影片取第一條聲音軌；`pcm` 為無標頭 16-bit LE、16 kHz、單聲道。不收 `url` 與 multipart。 |
| language | 選填 ISO-639-1；省略時自動判斷。中文輸出一律轉為台灣繁體、全形標點。 |
| response_format | `json`（預設，只有 text）或 `verbose_json`。 |
| diarize | 選填 boolean，需搭配 verbose_json。**verbose_json 預設就有語者**，`false` 可關閉。 |
| timestamp_granularities | `segment`、`word`；含 `word` 時另回 `words`。 |
| prompt、keyterms | 選填，提示專有名詞；合併後取前 2,000 字。 |
| temperature | 選填 0–1。 |
| provider、user、session_id、trace | 接受但無作用。其他欄位 400。 |

回應：`text`、`usage: {seconds, cost: 0}`；verbose_json 另有 `task`、`language`、`duration`、`segments[]`（`id`、`start`、`end`、`text`、`speaker`）。`speaker` 是依首次發言順序從 0 起的整數，**只在同一次請求內有意義**，最多 8 人；無法判斷時省略。header 有 `X-Generation-Id`。

- **長度**：同步 10 分鐘；`/bridge/v1/jobs` 3 小時。兩者都受 32 MiB body 上限，建議先轉成單聲道 24 kbps mp3（1 小時約 11 MB）。
- **時間**：RTX 3060 Ti 實測約為錄音長度的 1/10。一次只跑一段，其餘排隊，最多 8 筆，超過 429 `queue_full`。jobs 結果在記憶體保留 10 分鐘。
- **錯誤**：503 `transcription_unavailable`（未安裝元件、顯示卡不可用）；400 無法解碼或沒有聲音；413 太長；502 `transcription_failed`。失敗不改用其他服務。

安裝元件（在裝 Bridge 的電腦執行一次，約 4 GB；需要 Python 3.12 或 3.13）：

```powershell
python tools/setup_transcription.py --data-dir "<Bridge 資料目錄>"
```

`--check` 驗證、`--remove` 移除。Bridge 不必重啟，也不受 Bridge 更新影響。沒有 NVIDIA 顯示卡時會改用 CPU，比錄音長度慢，只適合短音檔。

## 頂層參數矩陣

| 欄位 | 必填／型別／規則 |
|---|---|
| messages | 必填 array，1–100；一般模式 role／content／name，工具模式可帶 tool history。詳見下節。 |
| model | 選填 string，不可 null；須已登錄或由 CLI 發現且 Key 允許來源，推論前仍需有效牌價。省略、auto、openrouter/auto 使用保存的 default_model；帳號清單不含它時改用帳號可用的第一個模型（Codex 優先，D-59），不依內容自動選模型。後綴：`:thinking` 未指定 effort 時設 medium；`:free`／`:nitro`／`:floor`／`:exacto`／`:extended`／`:beta` 依 parameter_policy 丟棄回報或 400；`:online` 400。 |
| models、route | 選填，最多 16 個模型 id；`route` 只接受 `fallback`。`model` 為主、`models` 依序備援；省略 model 時 models[0] 為主。只在前一模型尚無用量且屬推論前失敗（未登入、限流、模型不可用、無牌價、CLI 不可用）時切換；例外是安全分類器拒絕內容（403 `content_refusal`）也會切換，但 `reasoning_extraction`、`general_harms` 不切換（D-65）。回應 model 為實際模型（D-52）。沒送 `models` 時，擁有者若設了預設備援（D-66），同樣條件下會改由它回答一次；送 `provider.allow_fallbacks:false` 停用。Decisions 不套用。 |
| stream | 選填 boolean，省略／false；true 回 400 unsupported_parameter（D-53）。 |
| stream_options、cache_control、trace | 選填 object 或 null；驗證型別後丟棄。CLI 自動快取，`usage.prompt_tokens_details.cached_tokens` 如實回報；cache_control 也可放在 content part。 |
| response_format | 選填 object：text、json_object、object 根 json_schema；校驗定義與實際輸出，格式失敗 502。schema 以 `additionalProperties:false` 禁止的多餘欄位會先移除再驗證（D-64），其他不符仍為 502。Claude 對多數 schema 使用原生結構化輸出，頂層超過 20 個欄位、欄位名不是英數與 `_.-`，或使用頂層組合、`pattern` 等寫法時改以提示要求（D-67），驗證規則相同。`json_object` 與沒有 `properties` 的 schema 只在 Opus 5.5、Sonnet 5.5 使用原生輸出，其他 Claude 模型以提示要求（D-69）；任何來源的 `json_object` 回答若在唯一一個完整 object 前後夾帶文字，只回傳該 object（D-68）。工具提案模式不可另指定非 null response_format。 |
| reasoning、reasoning_effort | effort low／medium／high／xhigh／max；兩者衝突 400。reasoning 另收 enabled（true 且無 effort 時設 medium；false 依政策回報）、exclude、max_tokens（不可與 effort 並用）、summary、context、mode；後四者與 effort minimal／none 尚無等價 CLI 控制，依 parameter_policy 處理。 |
| user、session_id | 選填 string，最多 256 字；驗證後丟棄，不作身分或持久對話。 |
| metadata | 選填 object，最多16組，Key≤64字、string value≤512字；驗證後丟棄，不入 log。 |
| provider | 選填 null／object，完整 OpenRouter ProviderPreferences（D-52）：only／ignore／order／allow_fallbacks／max_price／zdr／tee／enforce_distillable_text／quantizations 會排除模型，全部排除 404 `no_endpoints_found`；require_parameters 見下方政策；sort、preferred_max_latency、preferred_min_throughput、options、data_collection 接受但無作用。未知子欄位 400。Decisions 只收 data_collection。 |
| plugins | 選填 array：response-healing 在 JSON 輸出語法錯誤時修復一次再驗 schema；file-parser 無檔案時無作用；context-compression、moderation、alignment、armor 依政策回報；web 與路由類 plugin 400；未知 id 400；`enabled:false` 略過。 |
| tools | 選填 1–256 個 function 定義，開啟工具提案 adapter；不執行本機 shell／MCP。openrouter 政策下空陣列視同未給。 |
| tool_choice | 搭配 tools：auto、none、required，或指定 function name；沒有 tools 時依政策回報或 400。 |
| parallel_tool_calls | 搭配 tools 為 boolean；指提案可多筆，不表示 Bridge 執行工具。沒有 tools 時依政策處理。 |
| temperature、top_p、top_k、min_p、top_a、frequency_penalty、presence_penalty、repetition_penalty、seed | 無等價 CLI 控制（D-51 例外）。 |
| max_tokens、max_completion_tokens、verbosity、service_tier、modalities、image_config | 尚無已驗證的 CLI 映射（待 spike，見 OPENROUTER-GAP），目前同例外處理。 |
| stop、logit_bias、logprobs、top_logprobs、prediction、prompt_cache_key、prompt_cache_options、debug、deferred_tools、stop_server_tools_when | 無等價 CLI 控制（D-51 例外）。 |
| 其他未知欄位 | 400 unsupported_parameter，parameter 為 unknown_field；不回顯未知原值。 |

**default_fallbacks（D-66）**：管理端以 `/manage/settings` body `{"default_fallbacks":{"claude":"<模型 id 或空字串>","codex":"<模型 id 或空字串>"}}` 單獨修改，兩個欄位都必填，非空值須是已登錄模型；下一筆請求生效。

**parameter_policy（D-51）**：上表「例外」與「尚無映射」欄位的非 null 值，`strict`（預設）回 400 unsupported_parameter；`openrouter` 丟棄並在回應 header `X-Bridge-Ignored-Parameters` 以逗號列出欄位名（上限 200 字，超過以 `,...` 結尾），preflight body 的 `ignored_parameters` 同步列出。帶 `provider.require_parameters:true` 的請求一律照 strict 處理。null 一律視為未設定。正本為 `contract.SUPPORTED`／`contract.IGNORABLE`。

## 訊息與工具

一般訊息允許 system／developer 文字指令、user／assistant 歷史；最後一則非 system 須 user。Codex 以 ephemeral history 注入多輪；Claude 多輪改為序列化成單一 user turn（JSON `conversation`，圖片以「[image N]」標記並依序附上，D-52），這不是原生 role 邊界。message.name（≤64 字）接受，Claude 序列化時帶入，其餘路徑丟棄；未知訊息欄位拒絕。工具模式另接受 name 與 cache_control，並把純文字 parts 合併為字串。

content 為 string 或非空 parts；支援 text 及 PNG／JPEG／WebP／GIF base64 data image_url。依 D-50 上限照上游：整個請求≤32 MiB（Claude Code 請求上限，各路徑最小者）；Claude 模型每張 base64 後≤10 MB（Claude API）；Codex 模型由 Codex 自行縮圖，不另設每張上限；張數不設 Bridge 上限，由供應商判定（Claude API 每請求 100／600 張、超過 20 張時每邊建議≤3000 px）。超限回 413 request_too_large。不下載遠端 URL、不讀呼叫者本機檔、不寫圖片暫存檔；音訊／影片／PDF 拒絕。system／developer／assistant 歷史僅文字。image detail 可 auto／low／high；Claude 僅 auto。

工具模式接受文字歷史、assistant.tool_calls 與對應 tool_call_id 的 tool result；未完成或不存在的 call id 拒絕。function 名稱唯一且 schema 根為 object，不接受 $ref／$dynamicRef。adapter 將結構化輸出轉成 OpenRouter 風格 tool_calls，再以原函式 schema 驗 arguments；失敗 502 invalid_tool_proposal。執行權與工具結果由呼叫端決定。此模式不是 CLI 原生完整 function calling。依 R-30／R-31，user 訊息可帶 image_url（規則同上：base64 data URL、上限照上游，不設 Bridge 張數上限）；序列化歷史中以「[image N]」標記位置，圖片依序附在序列化內容之後交給模型。system／developer／assistant／tool 訊息仍僅文字。

## 回應與計量

成功包含 id（gen- 前綴）、object:"chat.completion"、created、實際登錄 model、provider（Anthropic／OpenAI）、system_fingerprint:null、choices（含 native_finish_reason）與 usage（含 is_byok:false）。回應 header `X-Generation-Id` 等於 id，可用於 GET `/api/v1/generation`；經 Worker 轉送需 0.9.7-relay。一般 message 是 assistant＋content；工具提案可含 tool_calls，finish_reason="tool_calls"；一般正常化 stop／length／content_filter。

usage 含 prompt_tokens、completion_tokens、total_tokens、數值型 cost；可含 prompt_tokens_details 的 cached_tokens／cache_write_tokens 及 completion_tokens_details.reasoning_tokens。cost 是實際 CLI 模型對應 OpenRouter 公開牌價 USD 等值，非訂閱實際扣款／餘額。推理 tokens 屬輸出子集，不加算兩次。回應成本來源 header 與失敗處理見 [OPENROUTER-PRICING](OPENROUTER-PRICING.md)。

錯誤外形：`{"error":{"code":400,"message":"...","metadata":{"error_type":"unsupported_parameter","parameter":"temperature"}}}`。code 為數值 HTTP 狀態；message 不含原始 stderr／prompt／憑證。

| HTTP | 常見分類與呼叫端行為 |
|---|---|
| 400／413／415 | invalid_request、unsupported_parameter、model_not_found、request_too_large；修正輸入，勿原樣重試。 |
| 401／403 | authentication／forbidden；檢查 Key／scope，不要另建 Worker。 |
| 403 | content_refusal：模型的安全分類器拒絕內容，`metadata.refusal_category` 為 cyber／cryptanalysis／bio／frontier_llm／reasoning_extraction／general_harms／other／unspecified。勿原樣重試；調整內容或指定 `models` 備援（D-65）。 |
| 408 | timeout；執行狀態不確定時查 receipt，不能盲目重複計量。 |
| 409 | request_conflict／request_already_processed；依原 UUID 查回執。 |
| 429 | queue_full／rate_limit_exceeded；遵守 Retry-After，評估原工作是否已受理。 |
| 499 | cancelled；Key 撤銷或明確取消。 |
| 502 | invalid_provider_response／invalid_structured_output／invalid_tool_proposal／usage_unavailable 等；可能已有可計量用量，查 receipt。 |
| 502 | empty_response：Claude 對文字請求連續兩次沒有回傳任何文字，Bridge 已自動重問過一次，兩次用量都計入（D-70）。可稍後重試或改用其他模型；需要模型回答「沒有」時，請要求它輸出明確文字。 |
| 503 | device_paused、離線、pricing_unavailable 等；缺有效價格時在推論前拒絕。 |

Worker 同步等待上限約 90 秒，SDK 建議 timeout 95–100 秒、停用自動重試；長工作用 jobs。本文不把所有錯誤都視為可免費重試。

## 本機管理 API

`GET /manage/state`、`/manage/logs`、`/manage/export`、`/manage/handoff`；POST `/manage/keys/create|rotate|revoke`、`/manage/accepting`、`/manage/auth`、`/manage/settings`、`/manage/pair`、`/manage/logs/clear`、`/manage/test-connection`、`/manage/tunnel/start|stop`、`/manage/shutdown`。`keys/create` 與 `keys/rotate` 回 `{id,key}`，同值的 `token` 欄位為舊名、保留相容。只允許本機 console session；Windows 包另加 `/manage/windows-update/*`。這些不是外部 OpenRouter 契約，不能轉到 Worker 或用 Key 呼叫。

R-32／D-54 每把 Key 隔離目錄另加：

| 路由 | 請求／回傳 |
|---|---|
| POST `/manage/claude-token` | body 只能是 `{"token":"..."}`（20–1024 字、不含空白）保存共用 Claude Token，或 `{"clear":true}` 刪除；完成後重新檢查登入。token 不回傳、不寫 log。 |
| POST `/manage/claude-login` | D-57：body 必須是 `{}`。開啟官方 `claude setup-token`，同一時間只開一個。Windows 在 Bridge 主控台小程式裡執行，結束後自動擷取印出的 Token，經 `/manage/claude-token` 加密保存；擷取不到時保留視窗讓擁有者貼上。macOS 在 Terminal 執行，由擁有者貼上。不改擁有者自己的 Claude Code 登入。 |
| POST `/manage/codex-login` | D-56：body 必須是 `{}`。在裝置 Codex 帳號目錄開啟官方 `codex login` 終端機，由擁有者完成；不讀、不複製擁有者自己的 Codex 登入。0.9.22 以前的 `/manage/keys/codex-login` 已移除（400）。 |
| POST `/manage/codex-token` | D-56：`{"token":"at-…"}`（去頭尾空白後 20–8192 字、`at-` 開頭、只含可見 ASCII）保存 ChatGPT 個人存取 Token，或 `{"clear":true}` 刪除；其他形狀 400。token 不回傳、不寫 log。 |
| POST `/manage/codex-logout` | D-56：body 必須是 `{}`。在帳號目錄執行官方 `codex logout`，並刪除帳號登入檔與發給 Key 的副本；不影響已保存的 Token。 |

`GET /manage/state` 新增 `usable_models`（D-59）：已登錄且裝置帳號可用的 model ID 陣列，只取自已讀到的帳號模型清單快取（不啟動 CLI 探索）；尚未讀到任何清單時為 null。設定精靈與主控台的測試模型選單、AI IDE 範例模型只列這些模型，null 或空集合時退回全部已登錄模型；模型登錄表本身不過濾。

`GET /manage/state` 的 `auth.claude` 多 `token_set`（boolean，只表示有無保存），`auth.codex` 依 D-56 多 `mode`（`token`／`login`／null）、`token_set`、`login_set`（boolean，只表示有無設定），`ready` 為裝置帳號從檢查用目錄看到的狀態（ChatGPT 登入或個人存取 token 才算）；0.9.21 的 `keys` 已移除。推論錯誤新增 503 `profile_isolation`（找不到 Key 的隔離目錄）與 503 `session_isolation`（Key 的 `CODEX_HOME` 出現 AGENTS.md／AGENTS.override.md），都在啟動 CLI 前回傳、不計 calls_started。`/manage/settings` 的 `inference_resident` 只接受 0（常駐預熱停用），`capacity.warm_supported_providers` 為 `[]`。設定精靈 `login` 的 codex 開啟裝置帳號的登入（D-56，不需先建立 Key），claude 改開 `claude setup-token`；新增 action `claude-token`（body 只能是 `{"token"}`）保存同一共用 token。

Windows 0.8.0 候選另加 `state.windows_onboarding` 及 POST `/manage/windows-onboarding/<action>`：

| action | 請求／回傳 |
|---|---|
| refresh | `{}`；背景重新查詢兩來源登入與 Cloudflare allowlist accounts。 |
| open／opened | `{}`；CLI 請求手動開啟精靈／前端確認已開啟，一次性 RAM 旗標；不清除完成紀錄或重跑日常設定。 |
| login | `provider=codex/claude/cloudflare`；只啟動官方授權，ready 者沿用；來源有 active request 時拒絕。 |
| cli-paths | codex_path／claude_path 字串，空白自動偵測；原生執行檔驗證後只保存 Bridge 設定。 |
| prompt | `{}`；回傳不含憑證的 AI IDE 協作 prompt，帶原安裝位置／data-dir。 |
| power／power-admin | `consent=true`；只調整 AC 自動睡眠三項，一般權限優先／電源 ACL 不足才選用 UAC；背景讀回，不需要鎖定檢查或解除鎖定政策。 |
| restore-power／restore-power-admin | 一般還原原電源計畫／UAC 還原，後者需 consent=true；不變更 DC、螢幕、按鍵或任何鎖定登錄值。 |
| deploy | 明確 account_id 與 consent=true；重新驗帳戶後部署原 profile／Worker。 |
| create-key | 可選 label；回 id、一次 `key`、integration（含 Key 的標準訊息）；預設來源全開，僅 hash 持久化。`token` 是同一把 Key 的舊欄位名，保留給舊版呼叫端。 |
| verify | Key、model；背景真 HTTPS GET models＋單次合成 POST；RAM Key 不落盤；要求 PONG／有限非負數值 cost。 |
| finish | key_saved=true、handoff_copied=true、model；後端檢查當次 RAM proof、同 key_id／URL／交付模型與 native/provider 對應、Key 未撤銷、來源登入、電源讀回與手動檢查確認，才存 completed_at。改交付模型／native 對應後必須重新 verify。 |

非同步接受回 `{ok:true,status:running}`，忙碌回 `{ok:false,code:busy}`；結果從 state 讀 job/status/action/code。狀態錯誤只回 operation_failed／permission_required，不回 CLI 原始錯誤、token 或模型內容。重新啟動後未完成者需貼回已保存 Key 再明確 verify，不自動重播推論。詳細流程及環境限制見 [ONBOARDING](ONBOARDING.md)。

## 0.8.1 安全限制

Schema aggregate ≤256 KiB／8192 nodes／深度 24，不接受任何 $ref／$dynamicRef，包含 local ref；超限回 unsupported_parameter，不默默忽略。Schema 定義與輸出於自有子程序驗證，單次 3 秒、全機最多 4 個 validator；輸出超時 502，仍保留已發生用量與成本。Claude caller system／developer／schema 由 stdin 包裝，非原生 system role 或 CLI --json-schema；工具提案／structured output 仍須通過驗證。完整邊界見 [SECURITY](SECURITY.md)。


每裝置標準 64 筆同時推論，Claude／Codex、Chat／Decisions 共用。直接並行同步 POST；jobs 為可選進階擴充，標準整批呼叫不需要工單或輪詢。`GET /health` 回 `max_concurrent_requests` 與 `shared_provider_capacity:true`；本機反映實際設定，Worker 反映轉接容量。來源仍受 Key RPM、訂閱及同步期限限制。詳見 [併發規格](CONCURRENCY.md)。

## 0.9.7-mac.1 候選：受理與排隊

本機 /health 與 /manage/state 的 max_concurrent_requests 是驗證＋排隊＋執行總受理數，另回 max_execution_workers、queued_requests（含驗證）、running_requests、shared_provider_capacity。Worker health 的 64 只代表外層上限。

以本機 console session POST /manage/settings，body 僅含 `{"inference_workers":32,"inference_pending":64}` 可改容量；須 paused 且無未完成工作，1≤workers≤pending≤64。兩值與 live scheduler 一起更新。完整設定表單可帶原容量值，不能用混合更新改容量。

同步本機受理時取 min(90 秒、timeout_s、X-Bridge-Deadline)，包含驗證／排隊／輸出驗證；jobs 保留 timeout_s 並含排隊，經 Worker 公開網址送出時也一樣（D-62）。queued timeout 為 408／calls_started=0，已完成程序清理才回 execution_state:terminated。本機斷線取消工作；公開 Worker 斷線沒有完整取消傳播，只依原 deadline 終止，不保證零用量。成功 body／計價不變；分段耗時只由本機 logs／CSV 取得。[放行門檻](PERFORMANCE-PLAN.md)。

終態 metadata 寫入失敗回 503 `metadata_unavailable`，釋放記憶體／受理名額且不回成功、不重送。先前已寫入的 billing 保留；DB 收據可能仍顯示非終態，直到後續恢復或重啟標為 interrupted，不能假造完整計量或以同 UUID 再推論。

## Mac 常駐池觀測與本機設定

0.9.9-mac.1 新增 loopback `/health` 的 `warm_pool`：resident_target、idle、starting、active、closing、quarantined、total、limit、peak、warm_hits、cold_starts、refill_failures、paused、unavailable、waiting_leases；只含數值／狀態，`warm_supported_providers` 目前 Mac 為 codex。每個 API receipt 的 `execution` 含本請求 warm_hits／cold_starts（多題 Decisions 加總），成功與失敗都保留，與 billing_status 分開；舊列當作未觀測零值，不代表歷史冷啟動已量測。

本機管理認證的 `/manage/settings` 可專用提交 `{inference_resident:2,inference_workers:64,inference_pending:64}`；必須 paused＋idle，整數 `0 ≤ resident ≤ workers ≤ pending ≤ 64`，workers 至少 1。省略 resident 的舊雙欄位請求保留原常駐數量；若新 workers 太小即拒絕，不暗中裁切。UI 使用同一 API。這不是公開推論參數，不增加 Worker 路由；一般 Chat／Decisions body 不變。

`warm_pool.created` 是 Codex 資源成功完成初始化的累計數；cold_starts 是租用冷啟動名額次數（也含 Claude），兩者均不是供應商 RPC 數或整棵程序樹程序數。

## Codex 輸入上下文（0.9.10-mac.1）

Chat／Decisions 的外部 body、模型、schema 與 receipt 計量不變。Bridge 專用 Codex 子程序停用 goals，並在每題 ephemeral thread 停用唯讀列出的技能，不改個人 CLI 設定；此查詢不是推論，納入 provider_setup_ms。技能清單結構無法確認時回 503 `codex_context_unavailable`，在 thread／turn 前停止；取消、逾時及 provider RPC 錯誤沿用既有分類。warm 仍只省初始化，不攤薄每題上下文。usage.prompt_tokens／input_tokens 包含 CLI 真實回報的全部輸入；剩餘工具／環境上下文尚未消除，cached_tokens 是其中子集，不可再加回總輸入。多題 Decisions 仍逐題、逐程序計量，不能當作單次推論或共享 thread。小樣本延遲與 mock token 估算的限制見 [驗收](qa/2026-10-24-macos-codex-context.md)。

## 純 Chat 執行模式（0.9.12-mac.1）

`receipt.execution` 另含已觀測的 `inference_profile`／`profile_reason`（固定值見 SCHEMA）；舊列省略兩欄，不冒充曾精簡。Mac 已驗 CLI binary／catalog／gpt-6.1-sol 的純文字 Chat 自動選 `codex-chat-minimal-v1`，不增加 caller 參數；其他模型／CLI／平台／外部 schema／tools／images 走 standard 並揭露原因。Decisions 一律 standard，StructuredOutput 與計量保持。`codex_profile_unavailable` 為 503：有效設定、profile 或版本在啟動／領取前無法確認，停止且不重送；不得把失敗當 near-parity 成功。[驗收](qa/2026-10-24-macos-chat-minimal-release.md)。

`warm_pool.idle_profiles` 按固定 profile 名稱提供 idle 數量；常駐合計仍為 resident_target。兩模式可用時交替分配（target=2 各 1、target=1 優先純 Chat），未驗 CLI 只保留 standard。沒有變更 caller 抽樣／輸出控制。兩個 profile 欄位是所選模式與原因，是否開始／完成及 billing 仍看原有獨立收據欄位；不是 OpenRouter 一比一用量保證。

R-26：本機 `/health` 與 `/manage/state` 新增 nullable `relay_transport`，只含數字／boolean：`inflight/forward_limit/batch_size/seen_entries/stopped`、固定計數（poll/batch/legacy responses、works_dispatched、peak_inflight、protocol_errors、duplicate_rejections、forward_errors、results_not_accepted）及 `poll/results/local` 的 requests_started/completed/failed、connections_created/reused_requests/proxy_requests、active/idle/limit/closed。計數自本機Relay session啟動累積；completed是HTTP完成，並非推論成功；protocol_errors亦含輪詢I/O失敗。沒有內容、URL、Key 或原始例外。尚未掛Relay的Runtime回null。Worker公開health另回 `relay_protocol:batch8-v1/max_batch_size:8/max_batch_bytes:6100000`，只表示路由協定；Worker 0.9.6-relay 起另回 `max_request_bytes:33554432/pending_bytes_budget:50331648`。內部 `/agent/poll` 可選 `batch_size:1..8`，回 `requests:[]`；不指定仍回 `request:null|object`。依 D-50，poll 可選 `max_work_bytes`：多筆仍合計≤6.1 MB，超過 6.1 MB 的單筆只在 agent 宣告可讀時單獨送出；舊 agent（未宣告）收不下的工作由 Worker 直接回呼叫端 413，不派送。一般API request／response schema不變；未知送出狀態不自動重試，owner若要更新Worker須另行原地部署。

0.9.14／R-27新增`relay_transport.result_delivery_retries`；三個connection snapshot新增`idle_discarded`與nullable `last_failure`。後者只有固定category、phase(slot/origin/proxy/connect/send/headers/body)、nullable HTTP status、固定error_class、reused boolean及idle_ms；不含URL／Key／原始例外／內容。requests_failed保留每次HTTP嘗試，結果補送可能使results requests_started大於works_dispatched；CLI calls_started／billing不因此增加。結果最多補送一次不代表自動重送推論；accepted:false仍只表示不pending，不能當確認交付。舊版metadata只有數值的敘述由此補充固定枚舉診斷。

0.9.15／R-28在本機health／manage state新增`claude_metadata_rechecks:{not_ready:int,generation_changed:int}`，只計已開始的邏輯metadata重新驗證，重疊查詢仍可共用同一CLI status程序，並非模型呼叫／token計數。上限每個冷Claude請求1次；原budget／cancel、第二次負值／世代不穩、pacer後變動與Codex warm拒絕保持。既有provider_authentication與usage未知契約不變；calls_started是provider介面進入，不可當成已送出模型的證明，未取得用量不填0。

Mac owner D-49 profile的health max_execution_workers與max_concurrent_requests均32，LLM／Decisions、Claude／Codex合計共享；常駐合計8。原公開Worker health的64仍是relay層ceiling，effective本機容量以原機health／已驗handoff為準。本輪preflight與models只是零推論驗證，不等於訂閱推論穩定度。[收據](qa/2026-10-24-macos-32-operator-release.md)。
