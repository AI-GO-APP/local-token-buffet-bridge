# 產品需求

Mac source 同步的共通功能及平台差異以 [Mac 設定契約](MACOS-SETUP.md) 為準：六頁管理、四步設定、原生剪貼簿／CSV、Key／真 HTTPS 交付、AC sleep 同意／還原及來源更新。不得將 Windows 簽章／安裝包、OAuth 或電源 fake adapter 的結果冒稱 Mac 實機通過。

基準：Windows 安裝器 0.7.3 設計／文件更新。既有 0.7.2 安裝與公開更新結果見 [ACCEPTANCE](ACCEPTANCE.md)。本檔列契約，通過狀態由驗收文件另行記錄。

## 目標與角色

進階安裝者在自己的 Windows 電腦安裝 Bridge，以既有 Claude Code／Codex 訂閱提供固定 HTTPS 入口給持有其 Key 的服務。呼叫端原用 OpenRouter 時，以更換 base URL、Key、模型及移除不支援參數的成本接入。發布者提供軟體及更新，安裝者自行部署、管理自己的 Cloudflare。

| ID | 需求與可驗收條件 |
|---|---|
| R-01 | Windows 可由 Setup 安裝，不要求安裝 Python；隨附 CLI 引導及部署文件。首次部署最終交付固定 endpoint、可用Key 及第三方串接訊息。 |
| R-02 | 每個裝置設定檔綁定一個自有 Cloudflare 帳戶及 Worker，使用 workers.dev 或安裝者既有網域。重啟、更新、同設定檔重複部署不變 URL、device_id、Key。 |
| R-03 | CLI 訂閱與裝置身分分離；登入／登出／切換訂閱不自動輪替 Key 或重建 Worker。DPAPI 綁定 Windows 使用者，跨 OS 帳戶需經授權恢復／配對。 |
| R-04 | 管理台可建立、輪替、撤銷 Key。新 Key 預設允許 Claude／Codex 全部已登錄模型，無每模型白名單；仍受來源 scope、模型目錄與訂閱限制。既有 Key 不自動擴權，輪替保留 scope／RPM。 |
| R-05 | 標準同步 POST Chat Completions、GET models；長工作另有 jobs POST／GET。非串流為主要介面。非等價參數明確回 unsupported_parameter。 |
| R-06 | 每次呼叫可指定已登錄 model；省略或 auto 使用已保存預設，不用 MoE 自動挑選或付費 fallback。 |
| R-07 | usage 使用 CLI 回報 token，usage.cost 為該實際模型 OpenRouter 牌價 USD 等值。無有效牌價在推論前失敗；有用量但回應格式失敗仍保留可取得的計費 metadata。 |
| R-08 | 只持久化 allowlist metadata。管理台可篩選、CSV 匯出及清除已結束紀錄；不可保存 request／response 原文、附件、任意 metadata 或完整 Key。 |
| R-09 | 推論不接續使用者個人 CLI session；使用獨立子程序／ephemeral 工作，不操作使用者視窗、不更動全域設定或登入。 |
| R-10 | Windows 管理台以系統 WebView2 顯示；保留預設瀏覽器備援。關閉管理視窗不停止背景服務，停止服務需明確操作。 |
| R-11 | 共用前端與 Windows 適配層分離。全頁使用獨立定義的深藍側欄／表頭、靛藍操作色、卡片／表單與深淺色語言，保留 Bridge 獨立產品名稱與功能。 |
| R-12 | 由 GitHub 專屬 Windows internal 渠道公告更新與最低版本；客戶端驗固定公鑰簽章、序號、來源及 SHA256，排空自有工作再套用。更新後 profile、Key、URL、token／cost 不變。 |
| R-13 | 規格、資料、設計、決策、驗收及操作指引在 repo 與 Windows 包中可找到，不依賴任一 LLM 私有記憶。 |
| R-14 | Windows 新安裝／新 profile 首次必走可續接 onboarding；完成者日常啟動直接主畫面，正常更新保留完成紀錄；重裝建立新安裝識別但不刪 URL／Key／metadata。 |
| R-15 | 引導至少一來源的官方 CLI 訂閱授權、Cloudflare OAuth 及自有帳戶選擇；已登入者不重新登入。提供一鍵 Worker 部署及無憑證 AI IDE prompt，不呼叫推論 CLI 當部署 agent。 |
| R-16 | 安裝時明確同意只關閉 AC 自動睡眠／休眠／無人值守睡眠；備份原計畫、保留 DC、螢幕、鎖定及實體按鍵，讀回驗證／可還原；一般權限優先，電源權限不足才選用窄 UAC helper。不覆寫組織休眠政策。 |
| R-17 | onboarding 交付有效Key／endpoint／第三方訊息，明確點選真 GET＋HTTPS POST，確認預期回答與數值 usage.cost 才標完成；原始 I/O／Key 不落盤。 |
| R-18 | CI/CD、Release、pin、權限、政策續期／最低版本、故障恢復與 installed-verified 收據具 repo 正本，不依賴本地記憶或 AI EA Cloud／Supabase。 |
| R-19 | caller scope 的模型／能力查詢與 refresh 不推論，提供具時間及登入世代的證據；明確 probe 使用固定合成輸入並計量，不把 CLI 選單當成訂閱模型權限。 |
| R-20 | Jev 相容 Decisions 保留 state／questions／answers，支援 noul／choice／score，逐題隔離、原順序、受限 schema 驗證、不默默換模型或重試，逐次核對模型／token 計價並保留失敗時已知成本與未知計量旗標。新公開路徑需安裝者另授權部署原 Worker。 |
| R-21 | 一台電腦同時僅允許一個 Bridge runtime，跨設定檔、安裝目錄、API port、OS 使用者與登入 session；同使用者／session 的相同 profile 重開只喚回管理視窗。第二套在開啟資料庫／relay 前拒絕，不重建 URL／Key。Mac source 0.9.1-mac.1 維持原規格；Windows 0.9.2 的 [issue #20 收據](qa/2026-10-23-windows-machine-runtime.md) 須分別記錄實際跨使用者、TS session、原生更新及正式驗收。 |
| R-22 | Mac Release 交付現行 BYO source ZIP、SHA256、clean commit manifest 與 self-test；下載包可實際安裝／啟停，原裝置更新保留 URL／Key／模型／容量，README／Agent 指引能分流雙平台及首次／既有安裝。 |

R-34：持有 Key 的任何系統都能把會議錄音交給裝置轉成文字並分出語者，格式與 OpenRouter 語音轉文字相同，換 base URL、Key、model 即可。每段含起訖時間與語者編號；3 小時內的錄音可用 jobs 完成；轉錄進行時 Chat／Decisions 不受阻；錄音與逐字稿不落盤；未安裝元件時明確回 503，不默默改用付費服務。見 D-63。

## 非功能需求與邊界

R-23：管理台及串接訊息分別呈現本機支援、公開 Worker 路由相容性與真實推論證據。路由檢查不傳服務 Key、不推論、不部署；明確測試才呼叫 Chat／Decisions。舊 Worker 的新路徑 404 必須引導在原帳戶更新同一 Worker。證據包含端點、模型、協定、時間與成本 metadata，僅留 RAM；變更網址或程序重啟不可沿用先前證據。

- 每裝置標準最多受理 64 筆（驗證＋排隊＋執行合計），預設執行上限仍為 64，可明確設定 1–64 並採內部 FIFO；Claude／Codex、Chat／Decisions 共用總容量；一般同步 API 並行 POST。新 Key 預設 600 RPM，既有頻率保留；超過 64 列待驗證。Mac 0.9.5-mac.1 採同一規格並解除 LaunchAgent 描述符限制；Claude 真實 64 負載與各平台實機驗收分開記錄。詳見 [併發規格](CONCURRENCY.md)。
- 管理 plane 只監聽 loopback 動態 port，驗 Host／Origin 與獨立管理憑證；Key 無管理權。固定外部 endpoint 與短效本機管理 URL 是不同概念。
- HTTPS Worker 與雲端 RAM 轉送可能離線／中斷；關機時網址仍存在，但不能承諾仍可推論。同步雲端等候有時限，未知執行結果不可自動重試以免重複計量。
- 淺／深色跟隨 OS；不載入外部字型、圖示 CDN、追蹤程式。窄版仍能導覽、操作；寬表在表格容器內水平捲動。
- 沒有公發 Authenticode 憑證；Ed25519 更新簽章不等於 Windows 安裝程式公發簽章。
- 不宣稱 OpenRouter 100% 相容、訂閱餘額查詢、通用 Responses API、串流、任意抽樣控制或在本機執行呼叫端 tools。模型備援與 provider 偏好依 R-33／D-52 有限支援，不做 Auto Router 式依內容選模型。
- 不承諾 OS pagefile／crash dump 或供應商雲端零留存；保證範圍見 [架構](ARCHITECTURE.md) 的儲存邊界。

## 變更流程

新增需求附 R 編號與驗收案例。涉及資料、API、UI、身分或更新的變更同時更新相應文件；取捨加 D 編號。完成必須區分 source、CI、安裝包、已發布及正式已安裝，禁止以測試成功代替交付。

Windows 0.8.1 的安全邊界、依賴與 Schema／CLI 傳輸限制見 [SECURITY](SECURITY.md)；更新不重新授權 CLI、不重建 endpoint 或 Key，也不自動部署 Worker。

R-24：#36 階段 0–2 在昂貴驗證前保留有界受理名額；執行數可低於受理數。queued 取消／撤 Key／逾時 1 秒內釋放，CLI 零呼叫；同步總期限含驗證與排隊。僅自有 Decisions 固定結構採型別驗證，外部 schema 仍隔離，timings 不含原文。量化門檻及未達時保留正式預設的規則見 [計畫](PERFORMANCE-PLAN.md)。

## #39 常駐池條件功能

通過 [warm CLI 放行門檻](WARM-CLI-PLAN.md)後，後台須提供機器可調的常駐總數及執行併發上限，整數 `0 ≤ 常駐總數 ≤ 執行併發 ≤ 受理總數 ≤ 64`；常駐零關閉。兩 provider 共用配額，變更 pause/drain 後原子套用。這是尚未開放的條件功能，原型不新增正式 API／DB／UI。

Mac 0.9.9 明確選擇的 Codex 單次常駐試驗：預設 0，允許 0–inference_workers，兩 provider 推論 active／warm／refill／closing 共用 root 名額；每題不跨 caller 重用。管理台／本機 API／Mac CLI 須先 paused＋idle 原子修改 resident/workers/pending，receipt 揭露 warm_hits/cold_starts。完整效能與跨平台門檻繼續追蹤 issue 39，詳見 [計畫](WARM-CLI-PLAN.md)。

## Codex 上下文精簡

0.9.10-mac.1 依 D-41，Bridge 專用程序停用 goals／列出的技能，保留個人 CLI、原訂閱、裝置 profile 與每題隔離；清單異常須在 thread／turn 前停止。必須以 Mac 受控上游封包確認宣告移除，再以相同模型／短題／常駐設定、低量無重試真 API 核對完整 usage，不把 token 估算當計費或小樣本延遲當 SLA。[本輪驗收與剩餘上下文](qa/2026-10-24-macos-codex-context.md)。

0.9.11-mac.1 依 D-42，Codex 精簡 functions／clock 內層宣告；Claude 自有 Decisions 直接走 StructuredOutput formatter，保留 noul／choice／score、caller 指令優先序、JSON／歷史／影像／工具提案、取消／期限與完整成本契約。只可報實測用量下降，不能以單次研究宣稱普遍延遲改善、完全零工具上下文或已完成 issue 39。[候選／發布分層驗收](qa/2026-10-24-macos-cli-token-release.md)。

R-25：Mac 0.9.12 的一般 LLM 純 Chat profile 只對已驗 CLI binary／模型／公開 metadata 啟用；移除無關 agent 與 Bridge 固定提示，保留 caller 全文、原生訂閱登入、單次 ephemeral／工具拒絕、取消／完整計量。Decisions StructuredOutput 不變，外部 schema／tools／images 維持 standard。未知版本／模型／平台在推論前選 standard 並明示，effective config 衝突則拒絕；不重送。多 profile 常駐合計不得超過 resident，所有 provider／profile 共用 workers；升版保留原 URL／Key／設定。[驗收](qa/2026-10-24-macos-chat-minimal-release.md)。OpenRouter 同題對照須獨立證據，不以 tokenizer 估算代替。

R-26：Relay 重用已驗證 TLS 的同 origin 連線，poll 與 result 分開、有界且可停止；系統代理沿用 urllib、不跟隨 redirect，未知送出結果不重送。Worker 可選每次 1–8 筆、UTF-8 JSON envelope ≤6,100,000 bytes，保留單筆相容、FIFO／已派送不再派送；本機包含 executor 等待的轉送總數 ≤72，原 Runtime 64 共用受理契約不變。批次先全部驗證再轉送；停止／重啟以 session 隔離。不得改 prompt 來製造網路改善；原機 4＋4／64／64、用量／成本、原 Key／URL 與程序資源須獨立核對。[驗收](qa/2026-10-24-macos-relay-batch-release.md)。

R-27：模型已完成而結果網路交付失敗，不能為了取得外部200重跑推論。只可在RAM保留同一result／work ID，暫時I/O／timeout／truncated或HTTP408／5xx最多補送一次，使用新連線且受原deadline＋既有2秒回覆寬限限制。明確拒絕、停止／到期、schema／body錯誤不補送；Worker刪除pending ID後才回覆caller，重複result不得二次交付。遺失ACK後accepted:false只表示不再pending，不能冒稱已確認交付。已知失效idle連線應在送新request前淘汰，任何本機推論送出後未知仍不重送。[驗收](qa/2026-10-24-macos-result-delivery.md)。

R-28：冷Claude只讀預檢負值或StatusReads讀取中世代變動時，推論CLI尚未啟動前可重新取得一次metadata；必須檢查取消／原期限，丟棄舊判定，確認新讀取的Ready及穩定世代才啟動一次CLI。第二次仍不通過、啟動等待後世代改變、Codex warm世代不符或模型已開始均不得重送／跳過。不得自動登入／切換訂閱／修改憑證，只存固定數字原因。[驗收](qa/2026-10-24-macos-auth-preflight.md)。

R-29：依D-49，本輪Mac owner明確設定Codex文字LLM／Decisions各4常駐、inference_workers=inference_pending=32，API／provider共享，0≤8≤32≤32≤64。原設定工具須排空／停止／原子套用並保留接單狀態；常駐初始化不產生模型推論。僅要求零推論簡易驗證與同profile發布更新／失敗回復，不改其他安裝設定／Windows預設，不宣稱完整warm／32負載穩定度或#60修復。[限定驗收](qa/2026-10-24-macos-32-operator-release.md)。

R-30：工具模式（tools）的 user 訊息可帶 image_url，供需要「看畫面再決定下一步」的 agent（例：截圖檢查後再提案修改）使用。序列化歷史不得內嵌 base64，改以「[image N]」標記，圖片依序附在序列化內容之後，沿用一般 Chat 的圖片驗證（data URL；大小上限依 R-31）與 Codex 圖片輸入；張數不設 Bridge 上限（原 8 張依 D-50 取消）。system／developer／assistant／tool 訊息仍僅文字，其他 content part 類型照舊拒絕。不寫圖片暫存檔、不下載遠端 URL。

R-31：依 D-50，請求與圖片大小上限照 Bridge 所依賴的上游，不自訂更小的值：請求 body≤32 MiB（Claude Code 請求上限；Codex／OpenAI 512 MB、Claude API 128 MB、Cloudflare Workers Free／Pro 100 MB 皆較大）；Claude 每張 base64 後≤10 MB（Claude API）；Codex 不另設每張上限（Codex 自行縮圖，解碼防呆≥79 MiB）；不設 Bridge 張數上限。Relay 傳輸須能送達：Worker 以 48 MiB 待送總量預算保護 Durable Object 128 MB 記憶體，超額回 429；單筆超過 6.1 MB 的工作只送給宣告可讀的 agent，舊 agent 回 413、不派送。

R-32：依 D-54，每把 Key 的 Claude／Codex CLI 在自己的隔離目錄（`profiles/<profile_id>`）執行，不讀使用者自己 CLI 的設定、記憶、session、MCP、plugin、AGENTS.md／CLAUDE.md 或登入。子程序的 HOME／USERPROFILE／CLAUDE_CONFIG_DIR／CODEX_HOME 指向該 Key 的目錄並移除 XDG_*，每個請求在 `work` 下新建空白工作目錄、結束即刪。Claude 使用一組由擁有者以 `claude setup-token` 產生、在本機管理介面貼上的 Token（DPAPI／Keychain 保存、只以環境變數交給子程序）；Codex 依 D-56 使用一個裝置帳號（管理台登入 ChatGPT，或貼上 `at-` 個人存取 token），所有 Key 共用，不是擁有者自己的 `~/.codex` 登入；換帳號不改 Key、URL 或裝置。找不到 Key 的目錄回 503 `profile_isolation`；該 Key 的 `CODEX_HOME` 出現 AGENTS.md／AGENTS.override.md 回 503 `session_isolation`，皆不啟動 CLI。輪替保留目錄、撤銷刪除。常駐預熱 CLI 在得知呼叫 Key 之前啟動、無法屬於某把 Key，因此停用（resident 固定 0）。Bridge 不自動登入、不改使用者自己的 CLI 登入。

R-33：依 D-51～D-53，chat completions 與 OpenRouter 的參數相容範圍擴大如下，差異總表與後續階段見 [OPENROUTER-GAP](OPENROUTER-GAP.md)。(1) 裝置設定 `parameter_policy`（預設 strict）；openrouter 政策下無等價 CLI 控制的欄位丟棄並以 `X-Bridge-Ignored-Parameters` 回報，`provider.require_parameters:true` 時仍 400。(2) 接受 `cache_control`（頂層與 content part）、`trace`、`stream_options`、訊息 `name`、`route:"fallback"`、`plugins`（response-healing 生效，file-parser 無檔案時無作用，web 與路由類 400）。(3) `models` 備援只在無用量的推論前失敗，或安全分類器拒絕內容（D-65）時切換；呼叫端沒列時可用擁有者設定的各來源預設備援（D-66），呼叫端可停用。(4) 完整 provider 偏好求值，全部排除回 404。(5) Claude 多輪歷史序列化。(6) 模型後綴 `:thinking` 設 effort medium，`:free`／`:nitro`／`:floor`／`:exacto`／`:extended`／`:beta` 依政策丟棄回報，`:online` 400。(7) `reasoning.enabled`／`exclude` 生效，`max_tokens`／`summary`／`context`／`mode` 與 effort minimal／none 依政策處理。(8) 回應加 `provider`、`native_finish_reason`、`usage.is_byok`、`X-Generation-Id`。(9) 新增 GET `/api/v1/generation?id=`、`/api/v1/key`、`/api/v1/tools`、`/api/v1/models/{author}/{slug}/endpoints`，`/api/v1/models` 補牌價、架構與 supported_parameters。不提供串流（D-53）。驗收：strict 政策下 19 項例外欄位維持 400；openrouter 政策下 SDK 預設參數可完成推論並在 header 列出；備援、provider 排除、序列化、healing、metadata 讀取有回歸測試；新 GET 路徑與 header 經 Worker 0.9.7-relay 轉送需擁有者另行部署。
