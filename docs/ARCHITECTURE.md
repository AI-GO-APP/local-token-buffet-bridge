# 現行 BYO 架構

`public_endpoint.py` 為管理台提供明確觸發的公開路由檢查：無 Authorization 的 health GET 及新路徑的 GET／空 object POST，最多每路徑五秒，拒絕 redirect，不傳裝置憑證或 Key。401 只代表認證閘門可達；404 為待更新，其他結果未知。檢查不進 inference queue。`management.py` 分別維護路由證據與明確 Chat／Decisions 測試的 metadata；`handoff.py` 帶入狀態，不再把本機版本當成已部署證據。

Mac `macos_management.py` 使用共用管理 server 與 Windows onboarding coordinator 的平台方法；`macos_onboarding.py` 提供 Keychain／Terminal／source profile 適配，`macos_power.py` 僅管理 AC sleep。`macos_console.py` 是獨立 Cocoa／WKWebView viewer，憑證經 stdin，關窗不停止服務。來源更新由 `tools/mac_service.py` 排空、安裝與失敗回復；不使用 Windows 更新 feed。契約見 [Mac 設定](MACOS-SETUP.md)。

適用 `desktop_bridge/`＋`cloudflare/`＋Windows 安裝器。舊平台 Hosted App 架構（`hosted/`）已依 D-61 移除，只留在 Git 歷史與 [歷史文件](01-architecture.md)，不作新版契約。

```mermaid
flowchart LR
  caller[第三方服務 + Key] -->|HTTPS POST / GET| worker[安裝者自有 Worker / Durable Object]
  relay[本機 Relay] -->|出站 HTTPS 長輪詢 + DEVICE_KEY| worker
  relay -->|loopback + caller KEY| api[Inference API]
  api --> runtime[工作佇列 / 成本核算]
  runtime -->|獨立子程序 / RAM pipe| cli[Claude Code / Codex CLI]
  runtime -->|metadata| db[(本機 SQLite)]
  runtime -->|公開牌價| prices[OpenRouter models catalog]
  ui[共用前端 / WebView2 / 瀏覽器] -->|loopback + console session| management[Management API]
  management --> db
```

## 元件與信任邊界

| 元件 | 責任／來源 |
|---|---|
| 外部 Worker | `cloudflare/src/`：固定 HTTPS、Key digest 初檢、裝置在線、轉送／等候；不執行模型。部署專案由 `byo.py` 產生，不共用發布者 Worker。 |
| 本機 Relay | `desktop_bridge/relay.py`：出站 poll、同步有效 Key digests、RAM 轉送、結果回送與退避重連。不開入站公網 port。 |
| Inference API | `service.py`：loopback HTTP、Bearer Key、RPM／佇列、jobs／receipt、狀態與取消。 |
| 參數／工具 | `contract.py`、`tool_contract.py`：嚴格驗證；工具提案轉結構化輸出，再校驗原 schema；不執行呼叫端工具。`native_schema.py`：判斷 schema 能否用 Claude 原生結構化輸出，經 stdin 傳入（D-67）；`json_object` 使用固定的 object schema，只限實測過的模型（D-68、D-69）。 |
| 轉錄 | `transcription.py`（契約、元件檢查、子程序）、`transcription_worker.py`（在元件自己的 Python 執行：解碼、Whisper、語者分離）。元件在 profile 的 `transcription/`，由 `tools/setup_transcription.py` 安裝；`component.json` 最後寫入，路徑不得離開該目錄。 |
| Provider | `providers.py`、`process.py`：Claude 一次性無 session 持久化；Codex app-server ephemeral thread，隔離 cwd／工具；只停止 Bridge 自有程序群組。 |
| 成本 | `pricing.py`：讀公開牌價、15 分鐘快取、Decimal 換算；沒有送 prompt 到 OpenRouter，不需要 OpenRouter Key。 |
| 資料 | `store.py`：SQLite／WAL、增量欄位補齊、Key hash、設定、allowlist metadata；詳見 [SCHEMA](SCHEMA.md)。 |
| 管理 | `management.py`：另一個 loopback 隨機 port，獨立 console session，Host／Origin 檢查，CSP、自有靜態檔。外部 Worker 不轉送 `/manage/*`。 |
| 前端 | `web/index.html`、`app.js`、`integration.js`、`style.css`：六個管理頁，無打包框架或遠端字型；`platform.js` 提供瀏覽器 clipboard／CSV 適配。 |
| Windows 薄殼 | `windows_console.py`＋`packaging/windows/platform.js`：WebView2、原生複製／儲存、備援瀏覽器。`console_extension.js` 僅於 Windows build 加入安裝／更新 UI。 |
| Windows 安裝／更新 | `windows_cli.py`、`windows_management.py`、`windows_updates.py`、`packaging/windows/`：PyInstaller＋Velopack，獨立版本／渠道／簽章及 profile 綁定。 |
| 發布 | `windows-installer.yml` 跑隔離 Setup→A→B；`windows-installer-publish.yml` 建置及公告；`publish_windows_installer.py` 核對公開不可變資產並簽 policy。不部署任何使用者 Worker。 |

## 一次請求的生命週期

1. 呼叫端帶 Key 與指定 model 發送 JSON。Worker 將有效來源請求交給已配對裝置；本機再次驗證 Key、scope、參數及接單狀態。
2. 配額／佇列通過後，SQLite 寫 queued metadata；工作內容留 RAM。執行時重查撤銷狀態，先取得實際模型的有效牌價。
3. 以 Bridge 自有 CLI 子程序推論，讀 RAM pipe 中的回覆與 usage。保存可取得的 token／cost metadata，再驗結構化輸出／工具提案。
4. 成功回標準 completion；失敗回明確分類。同步完成結果可釋放；jobs／識別請求 RAM 結果約 10 分鐘，重啟不重播原文。receipt 可從 metadata 回 billing。
5. 撤銷 Key 設取消旗標並停止該 Key 的自有工作；其他使用者 CLI 視窗／程序不受控制。服務重啟把 queued／running 標為 interrupted。

## 憑證與身分分離

Cloudflare CLI 授權、Worker DEVICE_KEY、Key、本機 console session、供應商 CLI 訂閱是五層憑證。URL 與 Key 屬於裝置 profile，不屬於 CLI account。DEVICE_KEY 存自有 Cloudflare secret 與本機 DPAPI；Key 完整值只一次顯示，SQLite 只有 digest／prefix。沒有中央 Supabase 或發布者憑證庫。

## 儲存與故障邊界

持久化內容只有設定、Key metadata、請求 metadata、公開牌價與更新收據／備份。Worker 的請求與結果在 RAM；未用 Durable Object storage 保存原文。Bridge 不寫原始內容或 stderr／traceback；不表示 OS dump、第三方 CLI 上游或供應商雲端皆沒有資料。

斷線或關機可讓在途請求失敗；未知結果須查 receipt，不能盲目重試。只有 metadata，無法重啟還原回答或回放原請求。Key hash 不能逆推出遺失 Key。

## 更新與回復

固定 GitHub policy → 固定公鑰驗簽／反降版 → HTTPS feed／package hash → 排空本 profile → 備份 → 正常關閉自有 viewer 並等 OS exit → Velopack `HttpSource` apply → 相同 data-dir 重啟。更新不部署 Worker、不切換供應商帳號。0.7.0／0.7.1 客戶端有已知來源判斷缺陷，需一次新版 Setup 或受控簽章修復，見 [Windows 指南](WINDOWS-INSTALL-UPDATE.md)。

Mac 的啟動器、Keychain、並行與 release 為獨立平台責任。共用前端的可攜性不代表 Mac 已跑過本次新 UI；本次不修改 Mac launcher、Cloud 設定或 release。

## Windows 安裝協調層（0.8.0 候選）

`packaging/windows/onboarding.js` 只追加到 Windows 管理台，沿用共用設計 tokens／BridgePlatform，不改 Mac 前端。`windows_onboarding.Onboarding` 由 WindowsManagementServer 持有，loopback 管理權限保護；非同步工作不持有管理 mutation lock，狀態僅回 allowlist。不建立第二個 LLM agent，不將本地 CLI 用來編排 Cloudflare。

Velopack after-install hook 只寫安裝 UUID；一般 update 不觸發此 hook。coordinator 比對此 UUID 與 profile 的完成紀錄，首次顯示精靈、完成者跳過。部署仍走既有 BYO 帳戶鎖定及 pending secret 機制；Key 仍在 SQLite 只存 hash；HTTPS proof 與完整 Key 在 RAM，持久化只留測試 metadata。完成判斷在後端檢查，不信任前端自行送 success。

`windows_power.PowerPolicy` 與 `NativePower` 分離規則／Win32。同意並備份後只調整 AC 自動睡眠、休眠及 unattended sleep 三項 timeout，讀回並可還原；保留鎖定、螢幕、實體按鍵與 DC，不常駐改寫 HKCU。`windows_power_admin` 是電源 ACL 不足且明確點選後的 UAC 窄 helper，不操作 CLI 登入。限制見 [ONBOARDING](ONBOARDING.md)。[CI-CD](CI-CD.md)／[RELEASE](RELEASE.md) 為維護操作正本。

Windows 0.8.1 的安全邊界、依賴與 Schema／CLI 傳輸限制見 [SECURITY](SECURITY.md)；更新不重新授權 CLI、不重建 endpoint 或 Key，也不自動部署 Worker。

## Mac 全機單實例

Mac source 0.9.1-mac.1 在共用啟動入口的 profile 鎖之後、Store／Runtime／API／relay 之前，以 `macos_instance.MachineInstance` 獨占綁定 `127.0.0.1:8919`。固定鎖地址不隨 data-dir、安裝位置、API port 或 OS 使用者改變；只 bind、不 listen、不傳送資料、不提供管理能力，不使用 reuse socket options。OS 在正常／異常程序退出時釋放；fd 不傳給子程序。相同 profile 的重開仍只喚回原視窗。不同 profile 或其他程式占用鎖地址時拒絕啟動，不嘗試辨識／停止占用者。

前景拒絕回 exit 2 並寫固定 stderr 訊息；`--background` 因忙碌拒絕回 exit 0，避免 LaunchAgent 的失敗重啟迴圈，須在原服務正常結束後明確重新啟動。其他鎖錯誤回 exit 2，不能退回無鎖執行。全機鎖不包含 profile 路徑／Key／token。舊版不持有此鎖，升級前須正常停止舊版，不能宣稱可限制任意歷史 binary。

## Windows 全機單實例

Windows 0.9.2 在同一共用入口、Store／Runtime／HTTP／relay 前取得 `windows_instance.MachineInstance`。使用固定 `127.0.0.1:8919` 的 Winsock `SO_EXCLUSIVEADDRUSE` reservation，只 bind、不 listen、不傳送資料；不同 Windows 使用者及 Terminal Services session 共用核心網路位址。一般權限即可使用，不使用全域 event 的 ACL、不新增常駐系統服務或要求 UAC。正常／異常退出由 OS 釋放，不依賴 PID 檔或掃描其他程序。

同 profile 的原有 session event 仍負責喚回視窗；viewer 不占用另一把 runtime 鎖。不同使用者不分享 console session 或 DPAPI。忙碌拒絕為 exit 3，包含 background／headless；`ensure_service` 遇到此碼立刻回報，不能每 200ms 重啟被拒程序。native CLI start、GUI／console、source launcher、捷徑與登入自啟最後都走共用入口。其他鎖故障 exit 2，不能退回無鎖模式。

更新先排空、備份、正常停止 service／viewer、等待退出，再啟動新版；全機鎖保留到所有元件停止。關窗 X 只關 viewer，API 與全機所有權仍在；明確結束才停止供應。停止不刪除 Worker URL；在線狀態可能滯後，不能當作實際推論成功證據。

只有非可分發 local_probe 建包可指定隔離 reservation，供同機測試 A→B；正式包沒有環境變數或 CLI 換鎖通道。CI 在可拋棄 runner 建立標準使用者與 SYSTEM 測試 broker，實際跨 TS session 驗證；broker 不隨產品安裝，不接觸 owner 工作站。規格來源：[Microsoft Winsock](https://learn.microsoft.com/en-us/windows/win32/winsock/so-exclusiveaddruse)、[CreateProcessAsUser](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw)。狀態見 [Windows 收據](qa/2026-10-23-windows-machine-runtime.md)。

Mac 發布由 `packaging/macos/build.py` 以 tracked 公開來源 allowlist 建現行 BYO ZIP（不使用 legacy desktop builder），`macos-source-release.yml` 重跑 native／source／ZIP 真安裝後，以 main commit／hash 發布。source-release.json 讓無 .git 的下載包仍保留來源 SHA；詳細見 [Mac Release](MACOS-RELEASE.md)。

## 模型與 Decisions（0.9）

`model_catalog.ModelCatalog` 是裝置層級的 RAM cache（D-59）：模型清單由裝置帳號的隔離 profile 讀取，以 CLI 登入／設定 stat hash 識別世代，成功快取 24 小時、失敗 300 秒，推論證據 60 秒且分 Key 保存，重複 refresh 至少間隔 5 秒。`start()` 在背景執行緒於啟動時與每 24 小時呼叫 `refresh()`，同時呼叫 `pricing.Catalog.refresh()`；管理端偵測到帳號狀態變動也會呼叫。Codex 的獨立 app-server 只做 model/list（含 hidden）、不建立 thread／turn，清單是權威；Claude 以 stream-json `initialize` 控制請求讀 /model 選單，不送訊息，清單只新增模型。`account_models()`／`default_model()` 提供交接範例與省略 model 時的可用預設。查詢不寫 inference log，不傳原始憑證。

`decision_contract` 只接受明確 model 與有限 state／questions，生成不含 caller 自訂引用的 bounded schema；`Runtime` 用既有 queue／RPM／deadline 依題順序執行，每題 payload 只含本題與 state，透過既有 stdin 與無工具 provider。`decisions` 對自身固定結構執行有 bytes／depth 預算的型別驗證後計算答案／confidence；不是 Jev 原模型校準結果。逐次 quote.usage 後聚合，先保存已知計量再驗語意或執行後續題目；receipt 揭露未完整計量，不保存題目或答案。外部新增路徑只在 Worker 範本 allowlist，不隨 Windows 更新部署。

啟動入口以 ExitStack 保管已建立的 Store／Runtime／API／relay／management；中途初始化失敗與正常停止都先清理服務，再釋放 profile／全機鎖，避免已開 HTTP／推論仍活著卻允許第二套接手。


推論 Runtime 新 profile 預設 64 workers／64 受理名額，兩 provider 共用；驗證、FIFO 排隊及執行共用同一上限，昂貴 schema 前先保留名額。可設較少 workers 配合 pending=64；舊 profile 未設定 pending 時保留原明確 workers 容量。獨立 monitor 移除已取消／逾時／撤 Key 的 queued 工作，釋放內容引用與容量，不依賴前方 CLI 結束。Relay 使用 64 推論及 8 控制 worker，Worker 在讀 body 前原子保留對應名額（64／8）；models、preflight、receipt 不被滿載推論阻塞。外部 Schema 驗證維持 4 個隔離程序與原平台預算，名額等待至多 30 秒且不得超過剩餘 request deadline；Decisions 自有 noul／probabilities 不開驗證程序。POSIX 啟動時把檔案描述符軟上限提高到 4096，避免 macOS LaunchAgent 的 256 預設限制 64 筆推論。詳見 [併發規格](CONCURRENCY.md)。

0.9.7-mac.1 的 Request Budget 以 contextvars 綁定當前 request 的 monotonic deadline／cancel／timings，跨 schema、provider 與輸出驗證傳遞，離開 scope 即清除。Runtime 用可移除 deque＋Condition＋lazy worker threads，monitor 每 50 ms 檢查 queued 期限／撤 Key／本機斷線；只喚醒需要的 worker，避免滿載喚醒風暴。每筆仍有獨立 CLI，不建立常駐池。容量改動僅 paused＋idle，設定與 live limits 原子更新。[具體門檻](PERFORMANCE-PLAN.md)。

Runtime 擁有 StatusReads 與 LaunchPacer：前者僅合併時間重疊的唯讀登入查詢，完成即移除；後者僅以 20 ms 間距緩和 Claude 自有 Decisions 冷 CLI 啟動，兩者等待均計入既有預算。啟動前重新核對 auth generation。DecisionSpec 的內部 generated_schema 標記只由程式生成固定結構；Claude 使用原生 structured_output，再獨立執行 typed validator；Codex 沿用 stdin outputSchema。外部 schema 不設該標記。[D-36–38](DECISIONS.md)。

## #39 單次使用 CLI

0.9.9 Runtime 擁有 `warm_pool.py`／`warm_runtime.py`，預設 target=0。Mac 可明確設定 Codex initialize／initialized 常駐，caller 模型／內容只在租用後的 ephemeral thread／turn 進入；一程序只供一題，完成即銷毀。兩 provider 的 active＋idle＋starting＋closing 共用 inference_workers；Claude 取得 cold 名額，滿載先移除 idle Codex。waiting lease 優先於補池。pause 清 idle 並停止補池，stop 清理全部；auth generation／TTL／健康檢查不符則淘汰，清理失敗隔離並 fail closed。Budget 累計每請求 warm_hits／cold_starts，終態寫 metadata 並由 receipt.execution 揭露。管理 API／UI／Mac CLI 依 paused＋idle 原子設定三值；數量不代表完整效能門檻通過。詳見 [warm CLI 計畫](WARM-CLI-PLAN.md)。

## Codex 推論專用上下文（0.9.10-mac.1）

`codex_command` 僅對 Bridge 子程序停用 goals，不改個人 config／登入。冷啟動與 warm lease 都在 claim 前，以同一 app-server 對空 cwd 執行一次唯讀 `skills/list(forceReload=true)`，用有界、經驗證的完整 path 清單產生 `thread/start.config["skills.config"]` 停用項。每個 thread 都重新查詢，不沿用常駐建立時的技能快取；不另開 metadata CLI、不使用 `skills/config/write`，不傳入 caller 內容。清單異常在 thread／turn 前失敗，查詢納入 provider_setup_ms 及原 request deadline／cancel。warm 補池仍只做 initialize／initialized。每程序一題、ephemeral／空 cwd／用量核對及清理契約不變。此設定只精簡已驗證的 goals／技能注入，尚有 Codex 內建工具、權限與環境上下文；不宣稱完整零工具 token。[D-41](DECISIONS.md)、[驗收](qa/2026-10-24-macos-codex-context.md)。

0.9.11-mac.1 依 D-42，`codex_command` 的 code_mode 改用 disabled table 並排除 functions／clock 內層 namespace，cold 與 initialize-only warm 共用同一 command；不改 skills/list 或 thread 隔離流程。Claude generated_schema 改固定 system prompt，直接呼叫原生 StructuredOutput；其餘 Chat 保留原無工具提示，外部 schema 仍走 stdin。max-turns=2、單次 CLI、typed parsing、模型／完整 usage 核對維持。`benchmark_api_latency.py` 以臨時 Key＋UUID 查同一本機 request row 取得 cache／reasoning，不從省略這些欄位的公開 compact receipt 推定零。[驗收](qa/2026-10-24-macos-cli-token-release.md)。

## 純 Chat profile（0.9.12-mac.1）

`inference_profile.py` 以平台、request 形狀、模型及 native binary／catalog SHA256 選 profile；hash 以 stat identity 失效、序列化且最多快取 16 筆，避免每請求重讀大型 CLI。公開 catalog 的來源、衍生欄位與授權隨 desktop_bridge/data 交付；不複製個人 models cache 或憑證、不抓動態網路 JSON。文字 gpt-6.1-sol 才用 direct／零工具 metadata 與 caller-only baseInstructions；其他 standard。模型發現仍用原有唯讀 native 目錄。

CodexSession.profile 與 Entry.profile 對應 startup model manager；不靠 thread/start 更換 catalog。同一 SingleUsePool 分配總 resident target，租用只取相符資源；滿額先關閉不符 idle，active／starting／closing 都仍占原共用名額。純 Chat ready 加一次無 caller 的 config/read，領取前再唯讀核對一次；不以模型推論補池。確認 effective catalog、context、工具／MCP 禁用與 ask override 來源，異常 fail closed。技能仍在 claim 前 fresh skills/list，一題一程序，原文只在 RAM／管線。收據兩個 profile 欄位均為固定 allowlist。[D-44](DECISIONS.md)、[QA](qa/2026-10-24-macos-chat-minimal-release.md)。

R-26／D-46：`relay_transport.py` 管理同 origin 的直連 keep-alive（certifi、拒絕 redirect、失敗不重送）。poll／result／loopback 分別限制1／8／72連線；系統代理走原urllib，無重用承諾。`relay.py` 每poll要求 min(8,72−inflight) 筆，收到完整受限 envelope 並驗證整批後才提交，inflight包含executor等待直到result完成／失敗；session停止關閉自有socket與取消待送工作。Worker依FIFO在序列化成功後標記已派送，新session不重播已派送工作。模型／容量／常駐／計量路徑保持原契約。[實機證據與限制](qa/2026-10-24-macos-relay-batch-release.md)。

D-47補充：HTTP exchange本身仍單次送出；有效idle TTL改為10秒，先檢查可讀／EOF並在任何新payload送出前丟棄。僅Relay.forward的已計算result階段可在暫時失敗後，以同一work ID／body／cost headers、新連線補送一次；local.exchange與CLI完全不再呼叫。Worker原子移除pending後resolve caller，重複result回accepted:false，不另排工作。缺失ACK保持未確認，不把timeout當免費。[證據](qa/2026-10-24-macos-result-delivery.md)。

D-48在StatusReads之外的冷Claude推論預檢，僅對尚未spawn推論Child的負值／讀取中GenerationChanged做一次fresh metadata revalidation；不是TTL快取或模型重送。新世代重新走原重疊查詢與認證，任何pacer後變動仍fail closed，Codex warm不沿用新狀態續用舊session。CLI輸入／system／flags／schema與D-47結果交付路徑不變。
