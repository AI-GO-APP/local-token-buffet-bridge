# 資料字典與持久化邊界

管理台 `public_endpoint` 不增加 SQLite 欄位：`origin`、`local_version`、`worker_version`、`online`、`checked_at`、`stale`、`state`、`routes`、`tests` 僅在 RAM。路由有 `http_status`／state；推論驗證有 model、protocol、success、checked_at、http_status、cost_usd。route evidence 五分鐘失效；改網址或程序重啟清除，推論證據顯示原驗證時間而不代表持續可用。沒有原始答案、Key 或部署憑證。

Windows 0.9.2 的全機 runtime 鎖是 RAM／OS socket reservation，不新增資料表、設定、PID 檔、裝置憑證或共享 console session。拒啟動在 Store 前完成，不將既有 running request 改成 interrupted；正常接手仍沿用同一 SQLite／DPAPI／URL／Key。[全機所有權](ARCHITECTURE.md)、[驗收](qa/2026-10-23-windows-machine-runtime.md)。

非可分發 LocalProbe 的 release metadata 可含 `probe_machine_port`，僅 `local_probe=true` 時讀取供隔離驗收；正式包不提供換鎖通道，也不把它存為使用者設定。

實作來源：[store.py](../desktop_bridge/store.py)。本檔描述 logical schema，不包含任何安裝者資料或憑證。本次 UI 更新沒有 DB migration。

## SQLite

Mac source 另有 `macos-onboarding.json`：schema、installation_id、completed_at／completed_version、power_consent、key_id、verification（success、http_status、elapsed_ms、cost_usd、code、model、key_id、checked_at）。`macos-power.json` 存 schema、enabled、pending、original_sleep。兩者位於原 owner-only data-dir，沒有 Key 或原始內容。`source-install.json` 新增 source_checkout，僅供明確來源更新；管理 session 只經 viewer stdin 傳遞。詳細生命週期見 [Mac 設定](MACOS-SETUP.md)。

profile 下 `bridge.sqlite`，WAL 模式、`secure_delete=ON`；並行存取用 RLock。版本目錄與 profile 分離。下列 nullable 依 SQLite 定義，不代表應用會為每筆提供值。沒有宣告 SQL 外鍵；`requests.key_id` 是 Key 的邏輯關聯，拒絕請求可沒有 Key。

### settings

| 欄位 | 型別／限制 | 意義 |
|---|---|---|
| name | TEXT PRIMARY KEY | 已知設定名稱 |
| value | TEXT NOT NULL | JSON 編碼值，不存 secret |

缺少設定回 `DEFAULTS`，不會一次寫入全部預設值。`device_id` 首次建立寫入隨機 UUID hex；不由硬體或訂閱帳號推算。

| 設定 name | JSON 型別／預設 | 更新與意義 |
|---|---|---|
| port | integer 8920 | 管理 UI 允許 1024–65535；重啟生效。隔離測試可由程式選動態 port。 |
| accepting | boolean true | 暫停／恢復接單；更新最低版本亦可限制新工作。 |
| retention_days | integer 30 | 1–365，只刪過期已結束 metadata。 |
| timeout_s | integer 180 | 10–1800；實際請求 deadline 可更短。 |
| inference_workers | integer 64 | 執行上限 1–64，且不得大於 inference_pending；兩來源共用，既有明確值保留。 |
| inference_pending | integer 64 | 受理中的驗證＋排隊＋執行總數，workers–64。舊 profile 缺此欄位且有明確 workers 時沿用該值，直到明確選擇排隊；paused＋idle 原子修改，重啟保留。 |
| inference_resident | integer 0 | Mac Codex initialize-only 常駐總數；0–inference_workers，預設關閉。與 workers/pending 原子修改，owner 明確選擇後重啟保留；Windows 只接受 0。 |
| public_url | string 空值 | HTTPS origin，不含 API path、query、fragment、帳密。 |
| default_model | string `openai/gpt-6-astra` | 省略／auto 使用此值；保留有效既有預設，失效優先找 Codex 再找第一筆。 |
| models | array DEFAULT_MODELS | 1–100 個唯一 id；每筆 `{id,provider,native}`，provider 為 claude／codex。 |
| claude_path | string 空值 | 空值自動偵測；不是登入憑證。 |
| codex_path | string 空值 | 同上。 |
| tunnel_kind | string none | 歷史相容設定；BYO 新安裝使用 Worker relay。 |
| tunnel_name | string 空值 | 選用既有 Named Tunnel；不代表自動部署。 |
| relay_enabled | boolean false | 需先有公開 URL 與配對 secret 才能啟用。 |
| device_id | string 首次 UUID hex | 安裝身分，登入切換不變。 |
| cloudflare_account_id | string 空值 | 首次 plan 綁定的自有 Cloudflare 帳戶。 |
| cloudflare_worker_name | string 空值 | 裝置 Worker 名稱，重複部署沿用。 |
| parameter_policy | string `strict` | D-51：`strict` 對無等價 CLI 控制的欄位回 400；`openrouter` 丟棄並以 `X-Bridge-Ignored-Parameters` 回報。只能以 `/manage/settings` body `{"parameter_policy":...}` 單獨修改，下一筆請求生效。 |
| default_fallbacks | object `{"claude":"","codex":""}` | D-66：各來源模型的預設備援（已登錄的外部 model id），空字串為不使用。只能以 `/manage/settings` body `{"default_fallbacks":...}` 單獨修改，下一筆請求生效；登錄清單移除該模型時自動清空。 |

startup 不在 settings 表，是 Windows HKCU Run／平台啟動設定；隔離 UI 測試不得誤改正式啟動設定。

### api_keys

| 欄位 | 型別／限制 | 意義 |
|---|---|---|
| id | TEXT PRIMARY KEY | 隨機 UUID hex |
| label | TEXT NOT NULL | 服務名稱，應用驗 1–60 字 |
| prefix | TEXT NOT NULL | 完整 Key 的前 15 字元，供識別；不是可用 Key |
| digest | TEXT NOT NULL UNIQUE | 完整 Key 的 SHA256 hex；管理 API 不回傳 |
| created_ts | REAL NOT NULL | Unix 秒 |
| revoked_ts | REAL nullable | 非 null 表示撤銷 |
| providers | TEXT NOT NULL | JSON array；新 Key 預設 claude／codex；無獨立模型白名單 |
| rpm | INTEGER NOT NULL | 每分鐘請求上限 1–600，新建預設 600，既有值保留 |
| profile_id | TEXT nullable | 這把 Key 的 CLI 隔離目錄 id（32 位 hex，R-32／D-54）；新建為隨機 UUID hex，升級時既有 Key 補為自己的 id |

沒有 expires 欄位，Key 長效直到撤銷／輪替。完整隨機 Key 不寫 DB；建立／輪替一次回傳。輪替以同一交易建立新 Key 並撤銷舊 Key，保留 label／providers／rpm／profile_id（同一隔離目錄與 Codex 登入延續）。

profile_id 對應 `<data-dir>/profiles/<profile_id>/{home,claude,codex,work}`（目錄權限 0700）。D-56：保留目錄 `profiles/c0de0000000000000000000000000000` 是裝置 Codex 帳號（`codex/auth.json`、`auth.lock`），`profiles/00000000000000000000000000000000` 是登入狀態檢查用目錄；兩者都不是 Key，撤銷與清除孤兒目錄都跳過。Key 的 `codex/auth.json`／`auth.lock` 是指向帳號目錄的符號連結，不允許符號連結時為副本；使用 token 時不存在。裝置 secret 另有 `codex-access-token`（DPAPI／Keychain，ChatGPT 個人存取 token），與 `claude-oauth-token` 同樣只以環境變數交給子程序。撤銷後若沒有其他有效 Key 使用同一 profile_id 即刪除該目錄；啟動時清除沒有有效 Key 對應的目錄。`profiles/00000000000000000000000000000000` 是 Claude Token 檢查用的探測目錄，不屬於任何 Key、不被清除。目錄內只有 CLI 自己寫入的設定與登入，Bridge 不複製使用者主帳號的 `auth.json`／憑證進去。

### requests

| 欄位 | 型別 | 意義／nullable |
|---|---|---|
| id | TEXT PRIMARY KEY | Bridge request UUID hex |
| key_id | TEXT | 邏輯關聯 api_keys.id；拒絕授權可為 null |
| model | TEXT | 已解析的登錄／CLI 發現之外部 model id；前置拒絕可 null |
| provider | TEXT | claude／codex／local（轉錄）；前置拒絕可 null |
| created_ts | REAL | 建立 Unix 秒 |
| started_ts | REAL | 開始執行，尚未執行可 null |
| finished_ts | REAL | 結束，未結束可 null |
| status | TEXT | queued、running、completed、failed、rejected、cancelled、interrupted |
| http_status | INTEGER | 最終 HTTP code，尚未結束可 null |
| error_code | TEXT | 固定分類，不存原始 exception／stderr |
| duration_ms | INTEGER | 執行耗時；不含受理及排隊，總耗時另看 total_ms；前置拒絕等可 null |
| input_bytes | INTEGER | 收到的 body bytes 數，不是 body |
| output_bytes | INTEGER | 模型回覆文字 UTF-8 bytes 數，不是回覆 |
| prompt_tokens | INTEGER | CLI 回報輸入；未知為 null |
| completion_tokens | INTEGER | CLI 回報輸出；未知為 null |
| cost_usd | REAL | OpenRouter 牌價估值；未知 null，不能把未知當零 |
| pricing_model | TEXT | 實際 CLI 模型對應的牌價 id |
| pricing_fetched_ts | REAL | 使用的牌價目錄取得時間 |
| cached_tokens | INTEGER | 可取得的輸入快取讀取 tokens |
| cache_write_tokens | INTEGER | 可取得的輸入快取寫入 tokens |
| reasoning_tokens | INTEGER | 輸出中的 reasoning 子集，不重複計費 |
| protocol | TEXT | chat／decisions／transcription；舊列可 null |
| question_count | INTEGER | Decisions 題數；chat 為 0；舊列可 null |
| calls_started | INTEGER | 已開始 CLI 呼叫數；不是題數成功證明，舊列可 null |
| calls_completed | INTEGER | 已核對模型與用量的 CLI 呼叫數；舊列可 null |
| billing_complete | INTEGER | 1 表示目前已開始呼叫的計量已核對，0 表示尚有未知用量；receipt 還需終態才 complete；舊列 null 不假定完整 |
| validation_ms | INTEGER | 受理參數／schema 驗證總耗時；舊列或未觀測時 null |
| schema_wait_ms | INTEGER | 外部 schema 等名額的累積耗時；舊列或未觀測時 null |
| schema_execution_ms | INTEGER | 外部 schema 子程序啟動與驗證累積耗時；舊列或未觀測時 null |
| queue_wait_ms | INTEGER | 驗證完成後等待推論 worker 的耗時；舊列或未觀測時 null |
| provider_setup_ms | INTEGER | CLI 訂閱狀態檢查累積耗時；舊列或未觀測時 null |
| cli_spawn_ms | INTEGER | 推論 Child 建立累積耗時；不是 ready；舊列或未觀測時 null |
| cli_ready_ms | INTEGER | Codex initialize 握手累積耗時；Claude 無等價觀測；舊列或未觀測時 null |
| inference_ms | INTEGER | Claude communicate／Codex turn 至完成的累積耗時；舊列或未觀測時 null |
| output_validation_ms | INTEGER | 輸出結構／工具及 Decisions 語意驗證累積耗時；舊列或未觀測時 null |
| warm_hits | INTEGER | 本請求取得已完成初始化的單次使用 CLI 次數；多題 Decisions 加總，舊列 null。 |
| cold_starts | INTEGER | 本請求取得冷啟動推論名額次數，含 Claude；不是供應商內部 RPC 數，舊列 null。 |
| inference_profile | TEXT | 固定 allowlist：standard／codex-chat-minimal-v1；所選執行模式，舊列或自訂 runner 未觀測為 null，不存 caller／CLI config。 |
| profile_reason | TEXT | 固定路由原因：verified、request_standard、model_unverified、platform_unverified、cli_unverified、catalog_unavailable、provider_standard、pool_standard；舊列 null。 |
| total_ms | INTEGER | 從受理保留名額到終態的 monotonic 耗時；舊列或未觀測時 null |
| finish_reason | TEXT | D-55：成功終態的 finish_reason（stop／length／content_filter／tool_calls；Decisions 為 stop）；失敗或舊列 null |
| cache_discount | REAL | D-55：快取價目相對一般輸入價目省下的 USD（快取寫入較貴時為負）；無快取 token 或舊列 null |
| refusal_category | TEXT | D-65：安全分類器拒絕的固定分類；沒有拒絕或舊列 null |
| refused_model | TEXT | D-65：最後一個拒絕內容的外部 model id；備援成功時 model 是實際回答的模型；沒有拒絕或舊列 null |
| requested_model | TEXT | D-52／D-66：換到備援時原本要求的外部 model id；沒有換模型或舊列 null |
| client_request_id | TEXT | 選用 UUID request 識別碼，用於去重／receipt；不納入一般 CSV |
| request_digest | TEXT | 帶 Key id 的 canonical JSON SHA256，僅檢查識別碼內容衝突；不存原文、不納入 CSV |

所有非主鍵欄位在 SQL 層可 null，應用於各階段補入。索引 `requests_time(created_ts)`；`request_dedupe(key_id,client_request_id)` 是 client_request_id 非 null 時的 UNIQUE partial index。沒有原文／訊息／附件／完整 Key 欄位。

`LOG_COLUMNS` 是一般寫入／更新／管理讀取／CSV 的 allowlist：上表除 client_request_id、request_digest 的欄位。只有專用 request_identity 路徑可寫入兩個內部去重欄位。管理匯出用 UTF-8 BOM，對 `= + - @` 開頭字串前置單引號避免 CSV formula injection。最多 10,000 列，UI 最多 500 列；clear 保留 queued／running。

### usage_archive

D-55：`GET /api/v1/key` 的終身用量來源之一。收據依 `retention_days` 刪除或管理介面清除時，先在同一交易把被刪列的 `cost_usd` 依 `key_id`＋`created_ts` 的 UTC 日加總寫入，再刪收據；查詢用量時與現存 requests 相加。只有金額，沒有 token、模型、內容或請求 id；撤銷與輪替都不刪。

| 欄位 | 型別 | 說明 |
|---|---|---|
| key_id | TEXT | 主鍵之一；收據的 key_id |
| day | TEXT | 主鍵之一；UTC 日 `YYYY-MM-DD` |
| cost_usd | REAL | 該日已刪收據的牌價成本合計 |

## 非 SQLite 狀態

| 位置 | 內容／生命週期 |
|---|---|
| RAM tasks | 原始請求、結果、取消旗標及 rate window；結果最多約 10 分鐘，重啟不可恢復 |
| openrouter-pricing.json | 公開模型牌價、來源與 fetched_at；`models` 為計費用價目，`listings` 為模型列表原樣價目（D-55，舊檔沒有時下次列模型即刷新）；TTL 900 秒；沒有推論內容 |
| 配對 DPAPI 檔 | DEVICE_KEY，綁定目前 Windows 使用者；不是 Key；不入 repo 或安裝包 |
| windows-control.dpapi | 本次啟動的管理 owner 憑證；不在報告中輸出 token／fragment URL |
| windows-profile.json | 安裝根綁定既有 data-dir，避免更新改用另一 profile；D-58 在 `%LOCALAPPDATA%\AIGO LLM Bridge\bindings\<pack_id>.json` 另存一份，Setup 重建安裝根目錄後由它補回 |
| windows-console.json | 自有 viewer pid、模式與版本；只用於該 profile 的生命週期 |
| updates/ | 已驗 policy、序號／狀態、pending 收據與 metadata／DPAPI 備份；不備份原始推論內容 |
| Cloudflare | 安裝者 Worker 設定／DEVICE_KEY secret；Key digests 與請求結果 RAM 同步，沒有中央 Supabase |
| 供應商 CLI | 其原有登入區，Bridge 不複製 auth.json、不 logout/login、不改全域 config |

## 遷移、備份與刪除

啟動先 CREATE IF NOT EXISTS，再按 PRAGMA table_info 逐欄補上 cost／pricing、去重、cache／reasoning 與 protocol／呼叫計量欄位。不回填或改寫原有列；舊版本／另一已授權安裝格式已存在的欄位照原值保留。這是目前的 additive migration，尚無獨立 schema_version 表。未來不相容修改必須另訂遷移與最低可讀版本，不可假設任意舊版能讀。

啟動將 queued／running 設為 interrupted／503／process_restarted；原文不在磁碟，不能重播。更新使用 SQLite backup 並記 schema digest；recover 只允許原版本、相同 pack id／schema，不覆蓋新資料。手動備份不可只在運作時複製 sqlite 而漏 WAL；應停止此 profile 或使用 SQLite backup API。

刪紀錄不刪裝置身分或 Key，花費先彙總進 usage_archive。撤銷不清理歷史計量。遺失完整 Key 需輪替；換 Windows 使用者／重灌即使保留 SQLite，仍須授權恢復 DPAPI／配對。見 [裝置生命週期](DEVICE-IDENTITY.md)。

## Windows onboarding 檔案（0.8.0 候選）

不新增 SQLite 表／settings 欄位；以下皆不保存原始 request／response 或完整 Key：

| 檔案／位置 | 欄位與用途 |
|---|---|
| 安裝根 `windows-installation.json` | `schema=1`、`installation_id`；after-install 寫新 UUID，正常更新保留。不可與 device_id 混用。來源／舊包採 pack_id＋device_id 的穩定 fallback，新增安裝不刪原裝置資料。 |
| profile `windows-onboarding.json` | `schema=1`、`installation_id`、`completed_at`、`completed_version`、`power_consent`、`key_id`；新安裝 ID 清除流程完成狀態，不碰 SQLite。`verification` 僅 success、http_status、elapsed_ms（可缺）、cost_usd（可缺）、code、model、key_id、checked_at。 |
| profile `windows-power.json` | `schema=2`、`enabled`、`original_scheme`、`bridge_scheme`、`settings`（sleep／hibernate／unattended_sleep 支援項原 ac/dc）、`unsupported`。不保存或修改鎖定 HKCU。舊未發布 schema=1 已啟用設定需原候選先還原。 |
| profile `windows-power-elevation.json` | 短期 UAC 請求：schema、nonce、operation（apply/restore）、created_at；五分鐘失效、完成／取消清除。nonce 非 Key，helper 不執行任意命令、不更改任何 HKCU。 |

onboarding／power 使用 atomic replace，與 SQLite／DPAPI 同放原 profile 並納入更新備份。安裝 UUID 位於不被 current 版本替換的根目錄；更新不重產。完整 Key、協作 handoff 含 Key 版本、HTTPS回覆、一次完成 proof、Cloudflare 原始輸出及 OAuth token 不寫入上述檔案。帳戶 ID／Worker／URL 仍沿用 settings，CLI憑證仍由各 CLI 管理。

版本更新保留完成旗標，不會默默執行未同意的電源變更；既有無紀錄的安裝升級後需跑一次精靈。日後若有不相容 onboarding schema，要先定遷移與相對應驗收，不用「刪 profile 重來」處理。

## Mac runtime 互斥資源

0.8.1-mac.2 的全機單實例使用程序持有的 `127.0.0.1:8919` TCP bind；沒有 listener 或新持久化欄位／credential，DB schema 不變。profile 的 `instance.lock`／`activate.request` 繼續用於同 profile 管理視窗喚回。被拒絕的第二套不開啟 SQLite，不將另一套的 queued／running 誤標為 interrupted；僅可能建立 profile 鎖所需目錄／檔案。

## Mac 發布來源收據

source ZIP 的 `source-release.json` 只含 schema=1、format=macos-byo-source、version、40位 Git commit。無 .git 的下載安裝使用此收據核對 VERSION 並填入 source-install.json.source_commit。外部 macos-source-manifest.json 另含 target、dirty、redistributable、package、size、sha256、requires_python、architecture、signed、entrypoint；公開來源 metadata，不包含使用者／Key／裝置憑證。

## 排隊與分段耗時（0.9.7-mac.1 候選）

新增十個 INTEGER allowlist 欄位，只在終態一起寫入，不回填歷史數字；timings 以 monotonic 秒量測後四捨五入為毫秒，多題累加。validation_ms 包含入站 schema；output_validation_ms 包含輸出 schema；schema 子耗時與它們重疊，不能相加當總時間。未觀測為 null，不把 CLI spawn 當 ready。驗證中的已保留工作也算 queued；model/provider/question_count 在解析後於開始執行或終態寫入，之前可 null／0。參數拒絕也只保留固定錯誤與耗時，不存原文。API schema／答案格式不增加 debug 欄位。

provider_setup_ms 包含重疊 auth status 查詢等待與 Claude 自有 Decisions 的 20 ms 啟動間距等待；cli_spawn_ms 只量測實際建立推論子程序。兩者不含登入憑證或查詢原文。內部 generated_schema 標記僅在 RAM，不是 API／DB 欄位。

calls_started 在進入每題 provider 準備前記錄一次推論 CLI 執行嘗試；準備失敗也可能 started=1、completed=0，不能當作 OS 子程序數。calls_completed 在 CLI 回報且實際模型／用量核對後增加，唯讀 auth status 不另外加計。Claude 原生固定結構模式可在同次 CLI 內使用最多 2 的 turn 上限，usage／cost 按 CLI 合計。這些計數不宣稱供應商內部 RPC 次數，Bridge 不重送推論；唯一例外是 Claude 的文字回答是空的時重問一次，兩次分別計入 calls_started／calls_completed，用量與成本合計（D-70）。

## #39 原型 RAM metadata

原型新增的 Entry generation（stat hash）、ready_at（monotonic）、state（starting／idle／active／closing／quarantined）及 session 均僅 RAM；resident／concurrency 也不寫 SQLite，現有設定與 DB 不變。benchmark 報告只含 arm、序號、正確性／model_match 布林、固定 error category、耗時、數字 usage、pool 計數與清理布林；無 Key、model 原始回應、thread ID、prompt、事件或 stderr。未觀測的 warm request spawn／ready 不回填為耗時零；預熱／idle／補池另含在 experiment wall time。未來後台設定須符合 [常駐契約](WARM-CLI-PLAN.md)，不能將規劃名稱當成已持久化欄位。

0.9.13／D-46只新增RAM Relay session狀態：≤72在途ID、≤4096有效期限內去重ID、1／8／72有界連線與固定數字計數；停止丟棄，無DB migration／新設定／歷史內容。`relay_transport`是health metadata，不是requests表欄位或billing receipt；不記錄任何原始request／response／憑證。

0.9.14／D-47不做DB migration。RAM新增result_delivery_retries、idle_discarded、固定enum／numeric last_failure；同一已計算result只保留至最多兩次交付或原deadline＋2秒，不持久化原始內容。所有既有裝置設定／Key rows與provider context保留。

0.9.15不做DB／登入檔案遷移；只新增RAM冷Claude metadata重新驗證的兩種固定數字計數。stat仍不讀取credential內容，沒有保存原生status stdout／stderr。推論及成本原契約維持；已失敗的歷史收據不回填零或覆寫。

D-49／R-29的owner Mac profile明確使用inference_resident=8、inference_workers=32、inference_pending=32；minimal／standard各4是既有pool分配，沒有新增schema／遷移或把私有profile打進包。其他profile與新安裝預設不因操作改寫。[限定驗收](qa/2026-10-24-macos-32-operator-release.md)。
