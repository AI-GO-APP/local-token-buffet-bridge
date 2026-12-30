# 產品決策紀錄

**D-70 採用 2026-12-30：Claude 的文字回答是空的時，自動重問一次，仍是空的就回 502 `empty_response`。** Opus 5.5 偶爾只完成思考、沒有寫出答案就正常結束，Bridge 過去以 200 回傳空字串，呼叫端可能把空白當成答案。2026-12-27 至 12-30 的紀錄中，一個呼叫端固定大小的小請求 978 筆有 61 筆是空的，其他 Opus 文字請求約 3,575 筆有 9 筆；合成請求 90 筆重現 2 筆。其他模型沒有出現過。修正後以真實模型經 HTTP 端點重測 120 筆（Opus 5.5 93 筆），全部有文字；其中 1 筆 Opus 自然發生空回答，重問後正常。取捨：
（1）**只重問一次，共用原請求的期限。** 這時 CLI 已正常結束且用量已知，不是狀態不明的重送；逾時、斷線與其他錯誤仍不自動重送。
（2）**兩次用量都計入。** 回應的 `usage`、成本與紀錄是兩次合計，`calls_started` 為 2。
（3）**不換模型。** 已經有用量，依 D-52 不再換到 `models` 或預設備援。
（4）**只適用 Claude 的文字請求。** 只有空白字元也算空的。JSON 與工具請求本來就會因格式不符回 502；Codex 沒有出現過，維持原行為。代價是刻意要求模型「不要輸出任何內容」的請求也會得到 502。


**D-69 採用 2026-12-29：沒有列出頂層欄位的請求，只有實測過的模型使用原生結構化輸出。** D-68 發布前只測了 Opus 5.5 與 Sonnet 5.5。發布後以真實模型驗證時發現，schema 只有 `{"type":"object"}` 時，Haiku 5.5 的 20 筆有 3 筆回空的 `{}`，Haiku 4.5 的 20 筆有 15 筆把答案多包一層 `answer`、`data` 等自創欄位。這些輸出都是合法 object，Bridge 驗不出來，會以 200 回給呼叫端，比 502 更糟。取捨：
（1）**以允許清單判斷模型。** `OPEN_OBJECT_MODELS` 只列 Opus 5.5 與 Sonnet 5.5；新模型要先實測欄位正確才加入，未列的走提示做法。Haiku 兩個版本以提示做法加上 D-68 的取出，各 20 筆都正確。
（2）**同時適用沒有 `properties` 的 `json_schema`。** 列出欄位的 schema 不受影響：欄位全為選填時，四個模型各 20 筆都回傳了要求的欄位。


**D-68 採用 2026-12-29：Claude 的 `json_object` 也用原生結構化輸出，並只取出唯一的完整 object。** D-67 讓 `json_object` 維持提示做法，但 Opus 5.5 常在 JSON 前後夾帶文字。五種合成情境（純文字語氣的系統提示、逐字引用、中文欄位、多輪對話、24 個欄位）比較：提示做法 40 筆有 34 筆直接合格、3 筆夾帶文字、2 筆沒有可用 JSON、1 筆被判為內容拒絕；原生做法 40 筆全部合格，欄位名與要求一致。Sonnet 5.5 兩種做法各 15 筆都合格。取捨：
（1）**schema 固定為 `{"type":"object"}`。** 呼叫端沒有指定欄位，Bridge 只要求回傳一個 object，不推測欄位。中位時間 Opus 由 5.8 秒變 7.0 秒、Sonnet 由 4.2 秒變 4.8 秒。
（2）**取出不等於修補。** 任何來源的 `json_object` 回答都可去除 object 前後的文字；語法有錯、有兩個 object 或 object 在陣列裡時仍回 502。語法修補仍需呼叫端送 `response-healing`。`json_schema` 與工具提案不套用。
（3）**不採用加強提示。** 在內容結尾再提醒一次只輸出 JSON，實測直接合格降為 27 筆。


**D-67 採用 2026-12-29：Claude 的工具提案與 JSON schema 請求改用 CLI 原生結構化輸出，schema 走 stdin。** 過去只在提示裡要求 JSON。2026-12-28 一個呼叫端的 3,817 筆 Opus 5.5 請求中有 52 筆 `invalid_structured_output`，其中 50 筆來自 353 筆帶 schema 或工具的請求（約 14%）。紀錄不含內容，所以原因由合成請求重現：系統提示要求純文字時，模型直接回文字而不是約定的 JSON；工具參數是「JSON 字串裡再放 JSON」，內容有引號與反斜線時容易跳脫錯誤。四種容易出錯的合成情境，舊做法 56 筆有 14 筆輸出不合格、1 筆逾時；新做法 56 筆有 1 筆不合格（工具參數）。取捨：
（1）**schema 由 `initialize` 控制訊息經 stdin 傳入。** D-64 未採用 `--json-schema`，因為呼叫端內容不得進程序參數；這個做法沒有該問題，也不寫檔。原本的欄位清理與完整驗證照舊執行。Decisions 維持自己的固定 schema 與參數。
（2）**只用在已知可行的 schema。** API 拒收中文或過長的欄位名與頂層 `anyOf`／`oneOf`／`allOf`，CLI 遇到無法編譯的 `pattern` 會失去輸出工具。`native_schema.py` 以允許清單判斷，其餘走原本的提示做法；若 API 仍在推論前拒收 schema，改用提示做法一次。
（3）**頂層超過 20 個欄位不用。** 每個頂層欄位是一個獨立參數，實測 40 個以上約需兩倍時間；20 個以內多 0～2 秒。每次請求約多 700 個輸入 token。
CLI 最多 3 個 turn，讓模型有機會修正一次；仍不合格就回 502，並保留已用的用量。`json_object` 沒有 schema，當時維持原做法，後由 D-68 取代。

**D-66 採用 2026-12-29：擁有者可替每個來源設一個預設備援。** D-65 只在呼叫端列出 `models` 時換模型，但多數下游沒有列，內容被拒時仍沒有答案。裝置設定 `default_fallbacks` 讓擁有者替 Claude 與 Codex 模型各選一個已登記模型，出廠為空，其他安裝不受影響。取捨：
（1）**呼叫端的選擇優先。** 有送 `models` 就完全照它的清單；`provider.allow_fallbacks:false` 停用預設備援；備援也要符合 Key 的來源權限與 `provider` 偏好，不符合就回原錯誤。被偏好排除或名稱未登記的主模型照舊回錯誤，不由備援頂替。
（2）**觸發條件同 D-52 與 D-65。** 內容拒絕或推論前失敗才換，只換一次，共用原期限；逾時與執行狀態不明不換，避免重複耗用。登入失效、CLI 缺失與隔離錯誤影響整個來源，因此不改用同來源的預設備援；額度用完可能按模型計算，仍試一次。
（3）**不隱藏換模型。** 回應的 `model`、`provider` 與費用都是實際模型，紀錄的 `requested_model` 保留原要求。連線測試與模型 probe 停用預設備援，避免故障模型看起來正常。
Decisions 與轉錄不套用。Codex 目前沒有可辨識的內容拒絕訊號，所以 Codex 備援只因推論前失敗觸發。

**D-65 採用 2026-12-29：安全分類器拒絕內容時明確回報，不採用 CLI 自選的模型。**（換模型的來源由 D-66 擴充為呼叫端清單或擁有者的預設備援。） Claude 的安全分類器拒絕請求時，Claude CLI 預設會自己改用另一個模型回答（`model_refusal_fallback`）。Bridge 核對到模型不符，過去整筆回 502 `model_mismatch`，呼叫端以為是暫時故障而重送。2026-12-22 至 12-29 共 80 筆 `model_mismatch` 全是 Opus 5.5，且常是同樣大小的請求連續失敗 5～6 次。這些舊紀錄沒有拒絕類別，因此歸因來自 CLI 行為與紀錄特徵，沒有逐筆證實。三個取捨：
（1）**回 403 `content_refusal`，附 `refusal_category`。** 從 CLI 的拒絕事件或 `stop_reason: refusal` 判斷，先於登入、限流等文字分類。類別只收固定清單，未提供記 `unspecified`，沒見過的值記 `other`；不回傳或保存供應商的說明文字。沒有拒絕訊號的模型不符仍是 502 `model_mismatch`。
（2）**CLI 自選模型的答案不採用。** 呼叫端沒有同意換模型，費用也無法正確估算。呼叫端有列 `models` 時，由 Bridge 依序改用下一個；這是 D-52「推論前失敗才切換」的明確例外，因為拒絕是已知的終局，不是執行狀態未知。`reasoning_extraction` 與 `general_harms` 不換模型，官方對前者的建議是修改提示。Decisions 不換模型。
（3）**用量不假裝完整。** 被拒的那次呼叫可能已用掉額度，但沒有可靠的歸屬，所以不計入 cost，`billing_complete` 記 0，備援成功也一樣。沒有關閉 CLI 的自動換模型，因此被拒時 CLI 仍可能多做一次推論；關閉後的輸出形狀尚未實測。

**D-64 採用 2026-12-27：結構化輸出先移除 schema 不允許的欄位再驗證。** 一般 Chat 的 schema 只寫在提示裡交給 Claude CLI，沒有原生強制，模型偶爾多回一個約定外的欄位（多半是空值），原本整筆 502。2026-12-27 一個呼叫端約一成請求因 `invalid_structured_output` 失敗；以合成憑證重現的 7 筆中 6 筆只是多一個欄位，1 筆是 JSON 語法錯誤。現在輸出解析後，移除 `additionalProperties:false` 的物件裡沒宣告的欄位（含巢狀物件、陣列與單一可用的 `anyOf`／`oneOf` 分支），再做原本的完整驗證。這些欄位依呼叫端自己的 schema 本來就不可能通過；不補值、不改值，缺欄位、型別或 enum 錯誤仍回 502。適用所有 `json_schema` 請求，不需 `response-healing`；工具提案只清外層，`arguments` 原樣以函式 schema 驗證；Decisions 不變。schema 沒禁止額外欄位、用 `patternProperties`、或有兩個以上可用分支時不動。未採用把呼叫端 schema 放進 CLI `--json-schema`：呼叫端內容不得進程序參數。只改裝置端，Worker 不必重新部署。

**D-63 採用 2026-12-27：新增錄音轉錄與語者分離，用這台電腦的顯示卡執行，格式照 OpenRouter。** 當時判斷 Claude Code／Codex 訂閱都不收聲音（Codex 部分已於 2026-12-28 更正，見本條末段），會議錄音過去只能另外付費轉錄。新增 `POST /api/v1/audio/transcriptions`（與 `/v1/…`），請求與回應欄位照 OpenRouter 的 STT，任何系統換 base URL、Key、model 就能用；長錄音把同一份 body 送 `/bridge/v1/jobs`。三個取捨：
（1）**引擎是選配元件，不進安裝包。** 模型與執行環境約 4 GB，且只有有 NVIDIA 顯示卡的電腦才實用，因此由 `tools/setup_transcription.py` 裝進 profile 的 `transcription/`，套件與模型全部鎖 SHA-256；沒裝時端點回 503 `transcription_unavailable`，不改用其他付費服務。Bridge 負責 Key、限流、排隊與期限，每次轉錄啟動一個用完即丟的子程序，錄音走 stdin、結果走 stdout，不寫檔。
（2）**文字用 Whisper large-v3 逐段解碼，語者用 NVIDIA Nemotron 3 Diarization。** 以三場真實中文會議（2 人、3 人、5 人，共約 195 分鐘）對照既有付費轉錄的語者標記：Nemotron 每段一致 96.4–99.8%；pyannote segmentation＋CAM++ 在人少時 96–97%，人多時較差。Whisper 批次解碼快一倍但會漏字，所以不用。語者邏輯以 NumPy 移植自 sherpa-onnx，因為其 PyPI 版尚未包含這個模型。
（3）**顯示卡一次只跑一段錄音。** 其餘在佇列等待，最多 8 筆，等待時不佔推論名額，Chat／Decisions 照常進行。一段錄音的期限是 1 小時，不受 `timeout_s` 限制；同步端點受 90 秒往返限制，所以只收 10 分鐘以內的錄音。
`usage.cost` 固定為 0：本機運算沒有對應牌價，也不消耗訂閱。不出現在 `/api/v1/models`，避免呼叫端誤選為文字模型；是否可用看 `/bridge/v1/model-capabilities` 的 `transcription`。公開網址要用同步端點需要 Worker 0.9.8-relay；jobs 路徑舊 Worker 即可使用。重訪時機：官方套件收錄 Nemotron、或 CLI 訂閱開始接受聲音輸入。

2026-12-28 更正：Codex 0.177.0 起可用的 GPT-6.3 Astra 已宣告接受聲音輸入，上述前提對 Codex 不再成立；ChatGPT 訂閱登入能否實際使用尚未實測，Bridge 也尚未支援。逐字稿與語者分離仍維持本機執行：OpenAI 也建議完整逐字稿改用轉錄功能，而音檔理解每段限 20 分鐘。以聲音提問的做法、授權限制與測試見 [聲音輸入規劃](AUDIO-INPUT-PLAN.md)。

**D-62 採用 2026-12-26：公開網址送出的 jobs 不受轉送往返期限限制。** Worker 對每個請求都設最長 90 秒的往返期限，裝置端轉送時一律以 `X-Bridge-Deadline` 帶給本機服務，`POST /bridge/v1/jobs` 也套用，因此經公開 HTTPS 送出的 job 約 90 秒就以 408 中止，`timeout_s`（預設 600 秒）只對 loopback 有效；2026-12-24 四次約 88 秒的 Opus 失敗與此相符。現在裝置端轉送 jobs 的送出請求時不帶這個期限，執行上限只看 `timeout_s`。送出與查詢本身仍是短請求，照舊受 90 秒往返限制；同步 API 不變。只改裝置端，Worker 不必重新部署。

**D-61 採用 2026-12-08：移除平台 Hosted App 產品線。** 現行產品是使用者自有 Cloudflare Worker 轉接的本機 Bridge，與平台 Hosted App 無關。舊產品線的 `hosted/`（部署成 Hosted App 的 FastAPI Bridge）、`worker/`（向 Hosted Bridge enroll 的本機 worker）、`clients/` 與 `examples/`（呼叫 Hosted Bridge 的 priority／session／enrollment／串流 API，現行 Bridge 不提供），以及只為它存在的 spikes（S2–S5）、tools（Hosted 部署、端到端、mock、sync_clients）與 CI 工作一併移除，原始碼留在 Git 歷史。Core Release 不再附 worker／clients 檔案，只放 CHANGELOG 段落；`version.py` 只同步 `desktop_bridge/__init__.py`。安裝包本來就不含這些程式，也不需要 httpx、fastapi 等套件。`desktop/` 仍由 macOS 舊桌面封裝使用，不在此次範圍。

**D-60 採用 2026-12-08：Cloudflare 授權與 Worker 部署在同一處完成。** 精靈原本把「登入 Cloudflare」與「部署 Worker」拆成兩步，設定頁則只有手動網址與 Device Secret，沒有授權或部署。現在精靈合併為一步「授權 Cloudflare 並部署 Worker」（① 官方登入 ② 明確選自有帳戶 ③ 部署並綁定），全程四步；設定頁「Cloudflare Worker」卡使用同一元件與同一組後端動作（login／refresh／deploy），完成安裝後也能重新授權或重新部署，沿用原 URL、device 與 Key。手動網址、Device Secret 與 Named Tunnel 保留在進階摺疊。

**D-59 採用 2026-12-08：可用模型清單來自裝置帳號本身，啟動、每 24 小時與手動刷新時更新，牌價一起更新。** 同一帳號升級方案就可能多出模型，所以清單不能只靠登錄。Codex 用 app-server `model/list`（含 `includeHidden`）列出帳號可用的全部模型；ChatGPT 帳號會拒絕清單外的模型，因此這份清單是權威：已登錄但不在清單（含 hidden）的 Codex 模型標為 unavailable `not_in_account_catalog`，不出現在 `/api/v1/models`，成功推論證據也不能把它加回來。這取代 Codex 部分原本「選單目錄缺席不等於拒絕」的規則。Claude Code 以 stream-json `initialize` 控制請求取得 /model 選單（`models[].resolvedModel`），不送任何訊息、不推論；Claude 也接受選單外的明確 ID，所以它的清單只新增模型、不排除登錄模型。兩邊都在裝置帳號的隔離 profile（D-56）讀取，從不使用擁有者自己的 CLI 登入。清單成功時快取 24 小時，失敗 300 秒後重試；啟動時、每 24 小時、`/bridge/v1/models/refresh` 與裝置帳號登入狀態變動時重新讀取，每次也一起刷新 OpenRouter 牌價。省略或 auto 的 model、交接範例預設改用帳號可用的模型（保存的 default_model 可用就用它）；明確指定的模型不暗中替換。

**D-58 採用 2026-12-07：Windows 的 profile 綁定在安裝目錄外另存一份。** `windows-profile.json` 原本只放在安裝根目錄。對既有安裝再執行一次 Setup 時，Setup 會重建安裝根目錄並刪掉這個檔案（0.9.11→0.9.12 實際發生）。之後捷徑就開到空的預設資料夾，看起來像資料不見，雖然原資料夾其實還在。現在 `adopt` 會同時寫安裝根目錄與 `%LOCALAPPDATA%\AIGO LLM Bridge\bindings\<pack_id>.json`。啟動時任一份存在就用它，並補回缺的那一份；pack_id 不符照舊拒絕。解除安裝不刪這份副本，因為資料夾本來就保留；同一 pack_id 重新安裝會接回原資料夾。

**D-57 採用 2026-12-07：Windows 的 Claude Token 由 Bridge 自動保存，不靠擁有者複製貼上。** 原本精靈用新主控台直接執行 `claude setup-token`，指令一結束視窗就關閉，擁有者看不到印出的 token，也無從貼回。現在 Bridge 開的是自己的小程式（`aigo-bridge.exe claude-setup-token`），在同一個主控台裡執行官方指令。指令結束後讀回這個主控台的畫面，找出 `sk-ant-oat` 開頭的 token（依視窗寬度接回換行的部分，長度照 `secret.LENGTHS`），經本機管理 API 以 DPAPI 保存並立即重新檢查；保存後清掉畫面。擷取或保存失敗時，視窗保留 token，等擁有者複製後按 Enter 關閉。不讀檔、不攔截網路，也不改擁有者自己的 Claude Code 登入：setup-token 只會印出一組新 token。管理台 Claude「設定」新增「開啟授權」（`POST /manage/claude-login`），同一時間只開一個。Windows 精靈不再有 token 輸入框，就緒狀態直接採用保存後重新檢查的結果；擷取失敗時改到主畫面 Claude「設定」貼上。等待按鍵前會先清掉授權過程中殘留的按鍵，避免結果一閃就關閉。macOS 仍在 Terminal 執行官方指令，輸出保留在畫面上，由擁有者貼上；Mac 自動擷取另議。

**D-56 採用 2026-12-07：LLM 帳號屬於裝置，不屬於 Key，也不是擁有者自己的 CLI 登入。** D-54 讓每把 Key 在自己的目錄另外登入 Codex，理由沒有寫下；實際原因是 Codex 的登入是 `CODEX_HOME/auth.json`，refresh token 每次刷新就換新、舊的立即失效，複製同一份檔給多把 Key 會互相把對方登出。結果是每把 Key 都要擁有者登入一次，擁有者在同一台電腦登出原 Codex、換新帳號時也無法一次切換，與「Bridge 是綁定裝置的中轉、不論哪個 LLM 的哪個帳號都不影響哪把 Key」不符。改為：Claude 維持一組裝置 setup-token（`claude-oauth-token`）；Codex 改為一個裝置帳號，放在保留目錄 `profiles/c0de0000…/codex`（不是 Key、撤銷與清除孤兒目錄都跳過）。有兩種設定方式：（A，主要）擁有者在管理台按「開啟登入」，在該目錄執行官方 `codex login`；每把 Key 的 `CODEX_HOME/auth.json` 與 `auth.lock` 建立為指向帳號目錄的符號連結，Codex 本身的跨行程鎖與「刷新前先重讀檔案」讓多把 Key 共用同一組會輪替的 refresh token；系統不允許符號連結時（Windows 未開開發人員模式且非系統管理員）改為複製：帳號 token 將到期或超過 7 天未刷新時，先在帳號目錄用官方 app-server `account/read {refreshToken:true}` 刷新再複製；Key 的副本被 Codex 刷新過且帳號檔未變時才回收為帳號檔。（B，實測中）貼上 ChatGPT 個人存取 token（`at-` 開頭），DPAPI／Keychain 保存為 `codex-access-token`，只以 `CODEX_ACCESS_TOKEN` 交給子程序；設定後優先於登入，並移除 Key 目錄的登入檔。兩種都不讀、不改擁有者自己的 `~/.codex`。換帳號（重新登入、登出、換 token）不改 Key、URL、device ID 或 Worker，下一個子程序即用新帳號；執行中的子程序沿用啟動時的帳號（Codex 只在同一 account id 時重讀）。0.9.21 每把 Key 已有的 Codex 登入，第一把被使用的會搬成裝置帳號（已有裝置帳號時不覆蓋）。Key 的記憶、session、設定與工作目錄仍逐把隔離（D-54 其餘不變）。代價：符號連結模式下所有 Key 共用同一組 ChatGPT 額度與 rate limit（與 Claude 相同）；B 須擁有者實測確認以訂閱計費。

**D-55 採用 2026-12-07：價格與用量相關的回傳照 OpenRouter 原樣，不自行改寫。** 0.9.20 新增的 GET 端點雖然回了價格，但與 OpenRouter 有五處不同：價格字串被正規化成 `1E-7` 這類科學記號；模型列表拿掉了分段價 `overrides`；列表只讀快取，剛安裝時是 null、過期也不刷新；`/api/v1/key` 的 `usage` 只算保留期（預設 30 天）內的收據，清除紀錄就歸零，也沒有日／週／月分項；`/api/v1/generation` 缺 OpenRouter 必填欄位。另外計費本身與 OpenRouter 規則不同：分段價門檻用「大於或等於」並依門檻排序，OpenRouter 是「大於」且保留原順序、後者覆蓋，還有 `utc_days`／`utc_start`／`utc_end` 時段條件。owner 決定一律照 OpenRouter：模型列表與 endpoints 的 `pricing` 回 OpenRouter 公開目錄原樣（含 Bridge 不計費的 web_search 等價目，endpoints 加 `discount:0`），過期即刷新、失敗保留上次值並 60 秒後再試；計費依 OpenRouter 條件與順序套用分段，無法辨識的條件使模型視為無牌價（503 `pricing_unavailable`，不推論、不猜價）；`usage` 改為終身累計，刪收據前把金額按 Key＋UTC 日彙總進 `usage_archive`，另回 `usage_daily`／`usage_weekly`／`usage_monthly`；`/api/v1/key`、`/api/v1/generation`、`/api/v1/models`、endpoints 補齊 OpenRouter OpenAPI 的必填欄位，Bridge 沒有的資料回 null 或 0，不編造。例外：generation 明細仍依使用者設定的 `retention_days` 刪除（隱私設定優先，刪後 404）；用量依 key_id 計，輪替後新 Key 從 0 起算，與 OpenRouter 新 Key 一致；`context_length` 等非價格欄位仍為 null，CLI 的實際上限另案處理。代價：列模型在快取過期時多一次對 OpenRouter 的公開目錄請求（最多 12 秒）。

**D-54 採用 2026-12-07：每把 Key 的 CLI 用自己的隔離目錄，不共用擁有者的 CLI 環境。** 原本所有 Key 的推論都在擁有者自己的 Claude Code／Codex 環境執行：同一 HOME、同一登入、同一份使用者記憶（`~/.codex/AGENTS.md`、`~/.claude/CLAUDE.md`）、MCP／plugin 與 session 紀錄。呼叫端因此可能拿到擁有者個人指示影響的回答，不同 Key 的呼叫也共用同一份 CLI 狀態。改為每把 Key 一個 `profiles/<profile_id>/{home,claude,codex,work}` 目錄（SCHEMA `api_keys.profile_id`），子程序環境變數全部指向該目錄、移除 XDG_*，每請求新建空白工作目錄。登入分兩種：Claude 訂閱的互動登入綁在設定目錄、無法逐把複製，改用擁有者一次 `claude setup-token` 產生的 Token，以 DPAPI／Keychain 保存（`claude-oauth-token`）、只經 `CLAUDE_CODE_OAUTH_TOKEN` 交給子程序，所有 Key 共用；Codex 的 `auth.json` 存在 `CODEX_HOME`，因此每把 Key 在自己的目錄另外登入 ChatGPT 訂閱，不複製擁有者的 `auth.json`。Key 的目錄找不到即 503 `profile_isolation`，目錄內出現 AGENTS.md／AGENTS.override.md 即 503 `session_isolation`，兩者都在啟動 CLI 前拒絕，不退回共用環境。常駐預熱的 Codex 在得知呼叫 Key 前就啟動，無法屬於某把 Key，因此停用（Runtime 強制 resident=0、設定 resident>0 被拒、`warm_supported_providers=[]`），所有請求冷啟動；這會增加每請求的 CLI 啟動時間，接受此成本換取隔離。模型清單與能力證據改為每把 Key 分開記錄。輪替保留 profile_id（同一目錄與登入延續），撤銷且無其他有效 Key 使用時刪除目錄，啟動時清除孤兒目錄。代價：升級後既有 Key 須各自登入一次 Codex，未登入的 Key 呼叫 Codex 回 not ready；Claude 須先貼上 Token 才可用。Bridge 不自動登入、不改使用者自己的 CLI 登入或視窗（AGENTS.md 原則不變）。

**D-51 採用 2026-12-07：無等價 CLI 控制的參數改照 OpenRouter「忽略並回報」，裝置設定可切回 strict。** OpenRouter 對模型不支援的參數預設丟棄、請求照常執行，只有 `provider.require_parameters:true` 才拒絕；Bridge 原本依 D-03 一律 400，使預設帶 `temperature`／`max_tokens` 的 SDK 換 URL 即失敗。新增設定 `parameter_policy`：`openrouter` 丟棄 `contract.IGNORABLE` 中的欄位並以 `X-Bridge-Ignored-Parameters` 回報欄位名（不記值、不入 SQLite），`strict` 維持 400。預設 `strict`，既有安裝升級後行為不變，由 owner 以 `/manage/settings` 明確切換。修訂 D-03：可安全提供等價結果的欄位（`cache_control`、`trace`、`stream_options`、訊息 `name`、`route`、完整 `provider`、`models`、`plugins` 的 response-healing）不論政策都接受。`stream:true`、未知欄位、型別錯誤仍 400。代價：openrouter 政策下呼叫端若不讀 header，可能誤以為抽樣參數生效；owner 切換前應告知呼叫端。完整差異與計畫見 [OPENROUTER-GAP](OPENROUTER-GAP.md)。

**D-52 採用 2026-12-07：`models` 備援、provider 偏好與 Claude 多輪歷史在 Bridge 閘道層實作。** `models` 依序嘗試已登錄模型，只在前一個模型尚無用量且錯誤屬「推論前失敗」（未登入、限流、模型不可用、無牌價、CLI 不可用等）時換下一個；已產生用量或執行狀態未知就不重試，避免重複消耗訂閱。provider 偏好以 Claude＝`anthropic`、Codex＝`openai` 求值：`only`／`ignore`／`allow_fallbacks:false`＋`order`、`max_price`（每百萬 token USD，對公開牌價）會排除模型；`zdr`、`tee`、`enforce_distillable_text` 為 true 或 `quantizations` 不含 `unknown` 時，因訂閱無法證明而排除；`sort`、延遲、吞吐偏好接受但無作用。全部排除回 404 `no_endpoints_found`。Decisions 每題單一模型無備援，provider 仍只收 `data_collection`。Claude CLI 沒有原生 assistant 歷史注入（P0 實測失敗），多輪改為與工具模式相同的序列化單一 user turn，圖片以「[image N]」標記；這不是原生 role 邊界，每輪重送完整歷史，用量高於原生 API。

**D-53 採用 2026-12-07：不提供串流；server tools 依 OpenRouter 的執行位置對應。** owner 決定 `stream:true` 維持 400，因此不改 Relay 協定，Worker 約 90 秒同步上限與長工作用 jobs 的做法不變。OpenRouter 的 shell 在其代管容器、bash 預設與 apply_patch 交回呼叫端、web fetch 由 OpenRouter／供應商／第三方抓取，都不在呼叫者電腦執行；Bridge 後續只做提案型（apply_patch、bash 預設）與 Worker 端抓取，需要代管沙箱的 shell 列為例外，任何情況都不開放 CLI 在供應端電腦執行指令或從供應端連外。本版 `GET /api/v1/tools` 回空清單。

**D-50 採用 2026-11-18：請求與圖片上限照上游，不自訂更小的值。** 原「每張解碼≤2 MB、請求≤3 MB」及工具模式 8 張查無上游依據：3 MB 自 0.5.0（c72fe8f）起與 Worker `MAX_BODY` 同時出現、未記理由（前身 legacy desktop 為 1 MiB），2 MB／8 張亦無決策紀錄，屬 Bridge 自訂。上游實際上限：Claude Code 2.1.295 請求 32 MiB（程式常數 33554432、官方錯誤說明同）；Claude API 每張 base64 後 10 MB、8000×8000 px、每請求 100／600 張、請求 128 MB；Codex app-server 資料 URL 圖片由 Codex 自行縮圖（high 最長邊 2048），解碼防呆 79 MiB／1 GiB，stdio 不限行長；OpenAI Responses 每請求 512 MB；Cloudflare Workers Free／Pro request body 100 MB、isolate／Durable Object 記憶體 128 MB、response 不限。採各路徑最小請求上限 32 MiB 為單一 body 上限；Claude 每張 10 MB（base64），Codex 不另設；不設張數上限，由供應商判定並回分類錯誤。Relay 的真實硬限制是 Durable Object 128 MB 記憶體（所有待送 body 共用）：Worker 改為逐塊 JSON 跳脫、只保留一份位元組，以 48 MiB 總量預算取代每筆 3 MB，超額回 429；body 讀取期限 15→60 秒、agent poll 期限 30→60 秒以容納大檔傳輸。多筆批次仍≤6.1 MB；單筆大工作只送給 poll 宣告 `max_work_bytes` 的 agent，舊 agent 收不下的由 Worker 回 413、不派送、不重送。Codex app-server 可能回送含圖片的 user item，CodexSession 單行上限隨請求上限調整。Worker 0.9.6-relay 需擁有者另行原地部署；未部署前舊 Worker 仍以 3 MB 拒絕，本機放寬只對本機直連生效。Decisions state 3 MB 與其他非圖片上限未在本決策調整。

**D-45 研究取捨 2026-10-24：優先驗證連線重用／有界批次，Claude schema文字去重暫不採用。** 實際公開health重用HTTPS中位0.9082→0.322秒，僅是17筆無模型的網路證據；batch8原型在固定RTT／真Worker狀態機減少64→8次poll，尚未接入Python Relay或部署。維持舊協定、6.1MB envelope、FIFO／已分派不重送、64＋8容量，正式移植須分離poll／result連線並保留代理與TLS契約，另驗真公開與程序資源。Claude10對候選input少4.19%，但total多0.64%、耗時未改善，不能只看input上線；正式Decisions的StructuredOutput／thinking／formatter保持原樣。num_turns2不直接等於兩次模型推論，依完整stream／result計量；未重現不抹除先前異常。見 [研究收據](qa/2026-10-24-macos-optimization-probes.md)，#39／#46門檻不變。

**D-30 採用 2026-10-23：Windows 全機 runtime 所有權。** 固定 Winsock exclusive reservation 在 DB／HTTP／relay 前取得，跨 profile／安裝路徑／API port／OS 使用者／TS session；同 profile event 只負責喚回視窗。忙碌 exit 3，controller 不重試；一般權限、無 UAC、無新增系統服務或管理憑證分享。LocalProbe 可測試隔離，正式不可切換鎖通道。跨使用者／session 僅在可拋棄 runner 以真 token／程序驗證，不動 owner 帳號；證據與限制見 [QA](qa/2026-10-23-windows-machine-runtime.md)。

**D-29 採用 2026-10-23：獨立產品識別。** 產品使用 Local Token Buffet Bridge，repo 改名為 `local-token-buffet-bridge`，UI／文件／專案描述移除歷史平台品牌與部署依賴說明。保留舊安裝的技術 namespace、profile、更新簽章與 immutable 資產，避免外觀改名改變裝置身分、URL 或 Key；細節見 [BRANDING](BRANDING.md)。

此處是現行 BYO／Windows 決策正本。日期標示整理／確認日期，不捏造當初逐項決定的時間；先前取捨自使用者已採用方向與現行程式重建。新取捨須追加 D 編號，不靜默刪除歷史。

| ID／狀態 | 決定與理由 | 代價／何時重訪 |
|---|---|---|
| D-01 採用 | **BYO Cloudflare only**。每位安裝者自己的帳戶與專屬Worker；發布方不代管入口、帳單或憑證。 | 首次部署比共享服務繁瑣，需隨附agent prompt與CLI引導；若產品改成代管，先重訂責任及多租戶隔離。 |
| D-02 採用 | endpoint／Key 屬於裝置profile，與Claude／Codex account分開。兩來源同一Worker，用scope區分。 | 換OS使用者不能自動解DPAPI；需授權恢復／重新配對，不因CLI換帳號而重建URL。 |
| D-03 採用 | 主要介面為標準非串流POST／GET，OpenRouter相容子集；非等價欄位回明確400。 | 部分SDK預設參數需移除；只有能提供等價語意及真實I/O驗收才擴充。 |
| D-04 採用 | 不存原始request／response，只存allowlist metadata；回答與工作RAM化。 | 重啟不能還原回答／重播工作；metadata備份不代表對話備份；不能靠加debug原文排錯。 |
| D-05 採用 | usage.cost 用實際CLI模型的OpenRouter公開牌價等值；不需要OpenRouter Key。 | 不是實際API扣款，缺有效價格在推論前拒絕；若需離線估值要另設明確過期政策，不能默默當0。 |
| D-06 採用 | **新 Key 預設Claude／Codex全開**，允許來源中的所有已登錄模型；既有scope保留，輪替不擴權。 | 模型登錄／訂閱仍限制使用；未來每模型限制要另訂契約與遷移，不能回溯縮限新預設。 |
| D-07 採用 | 工具用結構化輸出adapter產生提案，執行由呼叫端處理。 | 不等同供應商原生完整tool calling；需驗原schema、歷史與用量，不開放本機工具。 |
| D-08 採用 | Windows用PyInstaller＋Velopack，版本／profile分離，CLI引導BYO。 | 無公發憑證時可能有OS警示；不得把Ed25519更新簽章描述成Authenticode。 |
| D-09 採用 | 系統Evergreen WebView2薄殼＋預設瀏覽器備援；共用前端與平台適配分開，不綁入整套Chrome。 | 依賴OS WebView2，需原生複製／儲存及缺少runtime備援；Mac殼由Mac維護者選擇並獨立驗證。 |
| D-10 採用 | GitHub immutable release＋固定公鑰policy、自建版本／最低版本比對，不使用中央Supabase。 | GitHub不可用時通知／更新可能延遲；反降版序號與本機已驗狀態保留，不以網路錯誤解除已知強制更新。 |
| D-11 採用 | Windows／Mac build、渠道及驗收獨立；Windows工作不發布Mac或部署安裝者Worker。 | 共用程式變更仍需測試兩方受影響範圍；Windows通過不算Mac驗收。 |
| D-12 採用 | Velopack明確HttpSource；排空後等自有viewer的OS程序真正退出再apply。 | 0.7.0／0.7.1需一次Setup／受控修復；不得只以視窗close事件判定更新安全。 |
| D-13 採用 2026-10-23 | **全面採合約請款系統視覺語言**：深藍側欄／表頭、靛藍主色、系統深淺色、token化卡片／表單，保留Bridge產品／功能。 | 維持獨立本機管理介面；提高小字對比及字級以符合本機管理用途。CSS變更需全頁及平台卡驗收。 |
| D-14 採用 2026-10-23 | **repo文件為可交接的產品體系**：需求、架構、schema、API、設計、決策、驗收互相連結；歷史產品明確標示；隨Windows包附上。 | 同PR同步更新受影響文件，CI只檢查覆蓋及連結，語意／實機證據仍須維護者判斷。 |

| D-15 採用 2026-10-23 | 純Markdown及指定QA圖片的文件收據不要求核心／Mac升版；避免每次補交付證據就產生無程式變更的新安裝包。 | CI排除範圍僅限文件／QA圖；runtime或偽裝為asset的程式仍須版本閘門。既有發布產物不可被文件更新替換。 |

## 如何變更決策

D-29（2026-10-23）：公開 API 的交付證據分為本機支援、無 Key 的路由可達性、明確推論驗證三層。401 僅證明路由已到認證閘門，不代表訂閱、成本或推論成功；health.online 只代表裝置連線。管理台 route evidence 五分鐘後標記過期，推論 metadata 附時間並僅在 RAM；CLI handoff 沒有外網證據時必須明示未驗。更新原 Worker 需使用者部署授權，不能因本機更新或路由檢查而自動部署。既有 Key／固定網址與裝置身分保留。

| ID／狀態 | 決定與理由 | 代價／何時重訪 |
|---|---|---|
| D-16 採用 2026-10-23 | Windows 每次全新安裝走可續接五步 onboarding，日常／正常更新保留完成狀態；安裝 UUID 與 device_id 分開。 | 重裝不抹 URL／Key；0.7.x 無紀錄者需做一次；不可憑已有 endpoint 偽造電源同意。 |
| D-17 採用 2026-10-23 | 官方 CLI 授權＋自有 Cloudflare 明確選帳戶，一鍵 deploy 與 AI IDE prompt 兩路；不使用推論 CLI 當部署 agent。 | OAuth／新依賴仍由本人安裝核准；不自動改既有登入或遷移綁定帳戶。 |
| D-18 已被 D-21 取代 | 插電取消可控休眠／個人自動鎖定，先同意備份、保留 DC、讀回、可還原；權限不足可明確 UAC 窄 helper。 | 不覆寫企業安全政策、不禁止手動鎖定／強制關機；人體感測／廠商機制需本人檢查，不能宣稱取消全部硬體／組織鎖定。 |
| D-19 採用 2026-10-23 | 最終安裝以真 GET＋HTTPS POST／PONG／數值 cost／有效 Key 交付放行；proof 只在 RAM。 | 重啟後未完成者需貼回保存的 Key 重測，不默默用額度重試；fake／runner 不代表本人 OAuth／BYO 成功。 |
| D-20 採用 2026-10-23 | CI/CD／Release 拆為 repo 正本與隨包指南，參照 AI EA 的分層證據，但沿用 Bridge GitHub 靜態 signed policy。 | 不引入 Supabase／中央代管；Windows、Mac、安裝者 Worker 各自維護，發布收據明列未驗範圍。 |

| D-21 候選實作 2026-10-23 | 依使用者最新要求，縮小為 AC 三項自動睡眠／休眠設定，完全保留鎖定、螢幕、實體按鍵與 DC；移除鎖定檢查完成門檻、HKCU 寫入及常駐鎖定 guard。 | 正式發布前驗證真 Win+L 前／中／後 Codex I/O；一般權限優先，僅電源 ACL 不足時選用 UAC，不以鎖定政策要求提權。驗收狀態見鎖定 QA。 |

記錄觸發問題、選項、採用理由、資料／API／使用者影響及驗收。被取代項保留編號並指向新項。不要把「尚未實測」寫成「已決定不支援」，也不要從技術註解推論使用者批准了Cloud／帳號變更。

| ID／狀態 | 決定與理由 | 代價／何時重訪 |
|---|---|---|
| D-22 採用 2026-10-23 | Windows 0.8.1 安全修補：CA／runtime、Relay 拒絕 redirect、CLI 動態內容只走 stdin、Schema 子程序預算、Worker body 名額預留、依賴 hash／CVE 閘門。 | core 0.6.7 只標識共用修補，不發布 Mac；Worker 只交付範本，既有 Cloud 須擁有者另授權部署。沿用 URL／Key／profile 與牌價換算。詳見 SECURITY。 |

| D-23 Mac source 候選 2026-10-23 | Mac 採獨立 Cocoa／WKWebView viewer，共用六頁前端與 BYO 驗證 coordinator；session 只走 stdin，關窗不停止 LaunchAgent。 | Mac UI／剪貼簿／CSV／生命週期獨立驗收，不把 Windows 結果當 Mac 證據。 |
| D-24 Mac source 候選 2026-10-23 | Mac 僅同意後改 AC idle sleep，先備份、讀回、可還原；來源更新使用已記錄 checkout 排空安裝、失敗回復。 | 保留鎖定、電池及個人登入；不借用 Windows 簽章 feed，不宣稱已有 Mac 公發更新渠道。 |
| D-25 採用 2026-10-23 | Windows 原生 0.8.2 在 entry 安裝獨占 loopback server adapter，阻止其他本機程序用 SO_REUSEADDR 重綁 API／管理埠。 | 不替換標準函式庫全域 class、不更動 source／Mac entry；占用時拒絕啟動而非接管。更新需真 Setup→A→B 與雙埠負面測試，不能靠常數存在判定修補。 |
| D-26 採用 2026-10-23 | 0.9.0 整合 Jev Decisions 及模型發現，保留原 body／順序與 Windows 安全限制；每題實際模型／usage 核對後計價並聚合，不以未知量當免費。Windows 本機、更新及重啟驗收通過。 | 一般 LLM 的機率與 confidence 公式不代表 Jev 校準或原業務門檻準確；模型目錄不是 entitlement。公開新路徑目前 404，需 owner 另授權更新同一 Worker，本次不部署 Cloud，不發布 Mac package。 |


| ID／狀態 | 決定與理由 | 代價／何時重訪 |
|---|---|---|
| D-27 採用 2026-10-23 | **一台電腦只執行一個 Bridge runtime**，Claude／Codex 共用。Mac 0.9.1-mac.1 使用固定 loopback TCP bind 的 OS 原子所有權，跨 profile／API port／使用者，在 DB／relay 前拒絕第二套；同 profile 保留喚回管理台。 | 鎖地址被任何本機程式占用即拒絕；不自動切 profile、不終止原服務；舊版須先正常停止。只關管理視窗仍背景供應，停止須明確結束或排空 stop。Windows 實作及跨 session 原生驗收交由 issue #20，不用 Mac 證據代替。 |

| ID／狀態 | 決定與理由 | 代價／何時重訪 |
|---|---|---|
| D-28 採用 2026-10-23 | Mac 正式交付現行 BYO source ZIP 與專屬 macos-source-v… Release，Python 3.12+／WKWebView；以 tracked 公開檔 allowlist 建包，附 checksum／commit manifest／self-test，CI 從 ZIP 真安裝後發布。 | 不把 legacy desktop 包、Windows Velopack、未公證 .app／DMG 或更新 feed 混稱現有能力；Mac 日後升級沿用 profile、明確排空、下載新來源。發布後匿名回讀並驗 owner 更新及真 HTTPS。 |


**D-31 採用 2026-10-23：64 併發為標準。** 每裝置 Claude／Codex、Chat／Decisions 共用 64 同時推論；新 Key 預設 600 RPM，保留既有頻率／裝置身分。串接採普通同步 API 並行 POST，無需工單或輪詢。控制請求另保留 8 名額，Schema 子程序保持 4 個並內部短暫等待。大於 64、Claude 真實負載及長上下文另列待驗。本次使用者明確授權更新既有裝置 Worker，並不將 Windows 發布變成對所有安裝者自動部署。

**D-32 採用 2026-10-23：Mac 64 容量沿用原地更新。** 新安裝使用共用標準；舊 profile 不隱式覆寫明確容量，由既有排空／停止／workers 指令設為 64。Mac Key handoff 預設 600 RPM，原 Key 頻率保留。本輪先跑少量公開 Chat／Decisions 與成本，另依新增授權本機 Claude 64 測試；不將 64 設定值視為負載實測。

**D-33 採用 2026-10-23：Mac 自行提高描述符上限。** LaunchAgent 繼承 256 軟上限，不足以容納 64 個 CLI 子程序與 socket。Bridge 啟動時只提高本程序 RLIMIT_NOFILE 軟上限至 4096（不超過硬上限），不改 launchctl、sysctl 或 LaunchAgent 以外設定。

**D-34 採用 2026-10-24：有界受理與可取消 FIFO。** #36 階段 0–1 補充 D-31：64 是驗證＋排隊＋執行的總受理數，執行預設仍為 64、可明確調低；舊明確 workers 缺 pending 者保留原受理容量。先保留名額再驗 schema，queued 取消／逾時／撤 Key 可移除及釋放，不等前方 CLI。同步受理時固定最長 90 秒，可被設定／外部 deadline 縮短；jobs 使用設定期限且含排隊。容量修改要求 paused＋idle，兩值原子更新；只存數值分段 metadata。不保證公開斷線即時取消，不自動重送未知結果。[門檻與代價](PERFORMANCE-PLAN.md)。

**D-35 採用 2026-10-24：Decisions 固定結構型別驗證。** #36 階段 2 只優化自有 noul/probabilities，不以「無 pattern」推斷外部 schema 安全；維持 bytes/depth／型別／有限值／範圍／機率語意。外部 schema 保留四個一次性隔離程序、3 秒及原平台預算，等待計入 request deadline。Mac 不宣稱有 Windows Job Object 等價 RSS hard limit。warm CLI 池移至 #39，須獨立驗證隔離與含補池的持續收益。

**D-36 採用 2026-10-24：合併重疊的唯讀登入狀態查詢。** 真訂閱 64 混合實測顯示 CLI auth status 的重複程序增加準備成本與 Chat p95。每個 Runtime 僅合併同 provider／auth generation、時間重疊的查詢；完成立即移除，不設 TTL、不保留憑證、不池化推論 CLI。等待者維持自己的取消／期限；查詢者取消時其他等待者可自行重新讀 metadata，絕不重送推論。generation 改變拒絕沿用結果。推論前 auth status 改用自有可取消程序群組，結束／回錯前清理；非推論的既有管理查詢契約保留。

**D-37 採用 2026-10-24：Claude 自有 Decisions 使用原生結構輸出。** 真訂閱發現僅提示 JSON 仍可能產生格式錯誤。只有 `DecisionSpec.inference` 可標記 generated_schema，Claude 使用已安裝 CLI 支援的 `--json-schema`，且要求 result 的 structured_output；原生結構終結步驟採 CLI --max-turns=2，同一題仍只啟動一次 CLI、沒有 Bridge 重送，tools 保持空集合；typed validator 仍獨立檢查數值與語意。argv 只含 repo 產生的固定 noul／probabilities 結構及陣列長度，不含 state／instructions／criteria 名稱／任意外部 schema；原始內容仍走 stdin／RAM。Chat 外部 schema 與 tools 不設此內部標記。Codex 原已有 stdin outputSchema，不改其協定。此能力不等於機率校準保證，不加重試。

**D-38 採用 2026-10-24：限制冷 CLI 啟動瞬間負載。** 同一 Runtime 僅對 Claude 自有 Decisions 使用最短 20 ms 的啟動間距，保持 64/64 受理／執行上限與既有 profile；不限制已啟動 CLI 的推論重疊數、不保留 warm CLI。64 筆 Decisions 同時到達的純間距最長約 1.26 秒，計入 provider_setup_ms 與既有期限。等待可取消／逾時，取消不留下未來預約名額；取得啟動機會後再核對 auth generation。一般 Chat 與 Codex 沿用原啟動方式；目的是降低移除 Decisions schema 子程序後，Claude 結構輸出集中冷啟動的 RSS／CPU 峰值，必須重驗原吞吐與 p95 門檻，不以名目容量當作實測通過。

**D-39 試驗 2026-10-24：單次使用 initialize-only warm CLI。** 先做獨立、預設關閉的 Codex 原型，一程序只供一題；不跨 Key／model／system 重用，不推論補池。Claude 須有經驗證的 ready 邊界才納入。常駐總數預設零並且不得大於 inference_workers，active＋warm＋refill＋closing 共用同一預算；後台控制項待固定效能／隔離／資源門檻通過才開放。root 上限不冒充 RSS／CPU 保證，未達門檻維持關閉，跨平台結果分開。詳見 [契約](WARM-CLI-PLAN.md)與 [Mac 試驗收據](qa/2026-10-24-macos-warm-cli-pilot.md)。


**D-40 Mac operator 試驗 2026-10-24：正式 API 可明確啟用 2/64。** owner 在 0.9.8 發布後要求實際常駐開關對照，故將 Codex initialize-only pool 接入 Runtime；新安裝維持零，不以小樣本取代 D-39 完整放行。兩 provider 推論 root 共用容量，Claude 無已驗 ready 邊界，維持 cold；不足名額時先清 idle，補池不超額。三設定由 paused／idle 專用 API 原子套用，管理台與 Mac CLI 同步，receipt 記真正 warm／cold 次數。分開記錄實作、owner 原機試驗與未通過的跨平台／尖峰門檻，後續外部測速可使用同一入口／原 Key。


**D-41 採用 2026-10-24：只在 Bridge 推論程序精簡 goals／技能。** issue 46 的短 Chat 約 4.2k 輸入主要包含 Codex harness；Mac 受控 loopback 已驗證 goals=false 與依 `skills/list` path 停用可移除對應宣告。每題使用同一 app-server 在 claim 前重新唯讀查詢，再以 thread/start typed dotted config 覆寫技能，避免第二程序、常駐舊清單與寫入個人設定；未知清單 fail closed，等待沿用原期限與取消。保留訂閱登入、每程序一題、ephemeral、無本機工具執行與完整計量。剩餘內建工具／權限／環境仍有固定成本；不更改管理員 requirements、不呼叫私有 provider endpoint、不跨 caller 重用 thread、不以未驗證旗標宣稱全部移除。後續若需純推論工具集合，另驗官方支援或上游變更；Decisions 合題另訂契約。Mac 實機與發布狀態見 [收據](qa/2026-10-24-macos-codex-context.md)，Windows 尚無此輪原生訂閱驗收。

**D-42 採用 2026-10-24：精簡內層工具宣告與原生格式化重複回合。** 依 issue 46／PR 49 的受控及真實單題測試，Codex 使用 `features.code_mode.enabled=false` 與 `excluded_tool_namespaces=["functions","clock"]`，取代 boolean code_mode，避免 TOML scalar/table 衝突；只覆寫 Bridge 子程序，不改管理員 requirements、登入或個人設定。外層 exec／wait／ask 工具宣告仍存在，執行禁止與事件拒絕仍獨立。Claude 只對 generated_schema 的自有 Decisions 在固定 system prompt 允許 StructuredOutput formatter 並要求直接呼叫；不是檔案／命令／caller tool 授權，仍 tools 空、strict MCP 空、restricted、單次 CLI、max-turns=2、typed validation 與完整 CLI usage。模型仍可能多步，不能保證每題一次模型回覆；不重送、不截短 caller 內容、不省略計量。僅驗 Codex 0.163.0-alpha.11／Claude 2.1.306；上游旗標仍開發中，新版本需重驗。Mac 發布與真 API 數據見 [0.9.11 驗收](qa/2026-10-24-macos-cli-token-release.md)，Windows 原生訂閱結果不由 Mac 推定。

**D-43 研究候選 2026-10-24：一般 Chat 使用明確的純推論 profile。** 保留 Decisions 的 StructuredOutput 與現行所有行為；一般 LLM 以相同模型、完整 caller 內容接近真 API token 用量為目標。Codex 對應公開模型 metadata 的 code_mode_only 優先於 feature flag，已以 startup catalog＋context injection 覆寫達成小量真訂閱 500 caller-token 估算題 input 3,127→547→506（後段移除 Bridge 固定提示、完整保留 caller instructions）；這不是實際 OpenRouter 對照或已發布 runtime。整合須 version／catalog／managed gate、profile 相符且全 provider 共用容量／resident 總額、一程序一題、完整 billing、原生 auth 與不重送。未知組合在推論前明確選原路徑或拒絕，不宣稱已精簡；不能移除 caller 內容、抽取憑證或私接訂閱 transport。Claude minimal text 只省約 38–39 input，完整 bare 模式無法直接使用訂閱，根本解法需上游原生支援；自有 API-key adapter 為另行明示的帳務模式。門檻與限制見 [計畫](LLM-CONTEXT-PLAN.md)、[實測](qa/2026-10-24-macos-llm-structural-context.md)。

**D-44 Mac 採用 2026-10-24：將 D-43 純 Chat 候選接入相符的單次 CLI profile。** 先限已驗 Mac binary 0.163.0-alpha.11／gpt-6.1-sol 文字 Chat，保留 caller-only instructions；其餘組合與 Decisions 都用 standard，StructuredOutput 不動。發布公開衍生 catalog／license／provenance，僅固定欄位與 model_messages 變更；沒有 owner cache、登入資料或動態下載。CLI／catalog fingerprint 不符先選 standard，有效設定或 session profile 衝突 fail closed，推論後不切路重送。兩 profile 共用同一池與原 resident 總額／workers，2 為各1；一程序一題。收據明示所選模式／固定原因，不冒稱所有 CLI 或 OpenRouter 已等價。Mac source 交付與原機實際狀態見 [QA](qa/2026-10-24-macos-chat-minimal-release.md)。

**D-46 Mac 採用 2026-10-24：整合有界直連重用及 batch8 協定。** stdlib HTTPConnection／HTTPSConnection 使用 certifi、同 origin、60 秒 idle 淘汰；連線建立後使用nonblocking讀寫，每至多50ms檢查停止／總deadline，不依賴OS關閉socket喚醒blocking read；poll 1、result 8、loopback 72 分開，含 executor 等待的在途總數 ≤72。每次回最多8筆且編碼6.1MB，驗證整批後提交；UUID／期限 ledger 有界4096，避免有效期內重複 dispatch；session 重啟清理自有 sockets／取消待送工作，舊工作不得更新新狀態。送出後斷線、stale socket 或未知結果都不自動重試，可能由外部得到 timeout／unknown；維持 at-most-once 優先。設定系統代理時保留既有 urllib tunnel/auth／TLS／NoRedirect，停用 pooling；該 fallback 仍沿用urllib timeout，不宣稱同樣的取消／重用效能；直連尚在DNS／TLS建立時亦不是50ms讀寫取消保證。Mac 本機已確認無代理。Worker保持原actor／帳戶／URL，分開部署；舊agent／新Worker與新agent／舊Worker均可退回單筆。只存數字計數，不存原文／headers／憑證，不改Decisions／thinking／schema／模型或常駐數。較快派送可能增加真CLI重疊資源，公開同題A/B及資源證據必須分列，不把批次數或模擬結果當SLA／完整#39放行。見 [本輪QA](qa/2026-10-24-macos-relay-batch-release.md)。

**D-47 Mac採用2026-10-24：結果交付與推論重送分開。** 0.9.13正式後測51/52有效，一筆Codex Chat在本機4.837秒完成、完整usage與成本入帳，但results transport失敗而外部95.4794秒408；因此取消64升階、撤銷測試 Key、原機回復0.9.12，0.9.13 Release標示驗收失敗並保留immutable附件。未保留足夠分類來確認是stale idle或其他網路失敗，不能直接宣稱根因。以10秒idle TTL及送出前socket可讀／EOF檢查降低失效重用；另對已計算的同ID result暫時交付失敗最多補送一次，強制新連線，不再次呼叫loopback／CLI。Worker原已有pending-ID原子刪除／一次resolve，不需換actor或部署新Worker；舊0.9.4亦有同語意。明確拒絕／stop／deadline及非暫時錯誤不補送；ACK遺失後accepted:false保持未確認語意。此為D-46「不重送HTTP」的明確限定補充；不變的是任何未知推論不能自動重跑。數字與固定枚舉診斷只在RAM，內容及credential不落地。見 [修正與正式驗收](qa/2026-10-24-macos-result-delivery.md)。

**D-48 Mac採用2026-10-24：冷Claude推論前有界重新驗證metadata。** 0.9.14所有20筆結果皆交付、transport零錯誤，但16批次有2筆Claude provider_setup約229/230ms、cli_spawn／inference timings為null而503；其後128次唯讀檢查皆Ready，一筆另立合成請求亦成功且四類檔案stat未變。未證實是 Keychain、CLI負值還是世代變化，不能把未知根因寫成已證實登入失效／單一設定檔競態。原機回復0.9.12並保留兩筆unknown usage。只在冷Claude inference_status、尚未建立推論Child時，允許一次新的只讀判定：負值不沿用；StatusReads內世代改變則丟棄舊證據、用新世代再查。需在原budget／cancel內取得Ready，啟動等待後世代再變仍拒絕；Codex warm／已啟動CLI不重跑。D-36的重疊共用／無TTL／不沿用舊世代維持，沒有忽略登入或自動換帳號。這是重新驗證授權metadata，不是推論重試；需以每題完整usage／calls及並發公開測試再驗。[本輪QA](qa/2026-10-24-macos-auth-preflight.md)。

**D-49 Mac operator交付2026-10-24：owner明確指定8常駐／32執行／32受理及低用量驗收。** 在0.9.15的64公開後測未過、原機回復0.9.12後，owner要求保留LLM／Decisions各4個Codex初始化常駐，兩API／provider合計workers32／pending32，設定後只做簡易驗證、直接合併發布並更新，失敗留紀錄回復。原子容量工具已有此能力，本版僅版本化交付目前main的0.9.15 runtime及操作文件，不增加模型重試／poll ACK或其他未要求的新修補。以零推論health／models／preflight、同profile公開包更新與身份／設定保留核對作本輪限定門檻；不執行併發／真推論矩陣，也不拿metadata Ready當32真模型穩定度。D-46–48及#60已知交付風險仍在，原0.9.13–15失敗與#39完整效能門檻不因此作廢。32是此owner profile的明確設定，不自動覆寫其他安裝、Windows或全產品64最大值。Worker既有64為relay層最大暫存名額；本機受理／執行32由Runtime共用硬名額拒絕超額，不宣稱已將Worker本身的pending ceiling改成32。容量套用失敗回原容量；已確認原0.9.12的32設定後，程式更新失敗依現有update回復原程式並保留32，異常均留metadata。[限定驗收](qa/2026-10-24-macos-32-operator-release.md)。
