# Mac 設定、常駐與來源更新

Mac source `0.9.4-mac.1` 使用 Cocoa／WKWebView、登入 Keychain 與使用者 LaunchAgent，保留既有四步設定、安全與單機 runtime 規格，新增公開 Worker 路由及明確 Chat／Decisions 驗證狀態。最新發布、正式安裝與公開 API 實測見 [上線收據](qa/2026-10-23-macos-public-api.md)，先前 UI／設定基礎見 [Mac 同步 QA](qa/2026-10-23-macos-parity.md)。Mac 發布現行 BYO source ZIP，下載與更新見 [Mac Release](MACOS-RELEASE.md)；不提供公證 .app／DMG，Windows 發布渠道不適用 Mac。

## 安裝與管理視窗

從 [Mac Release](MACOS-RELEASE.md) 下載 ZIP、核對 SHA256、解壓，或使用 repo；依 [source 安裝](CROSS-PLATFORM-INSTALL.md) 執行 `python3 tools/install.py`。安裝器在專用 runtime 安裝鎖定版 pywebview 及 Cocoa 依賴，隨附產品文件。`Bridge.command` 開啟原生管理視窗，原生環境不可用時回退預設瀏覽器。關閉視窗不停止背景 Bridge；再次使用捷徑可開回原視窗。完整停止使用管理台「結束 Bridge」或 `mac_service.py stop`。

六頁設計、深淺色、窄版、模型映射、Key 生命週期、metadata 篩選及 CSV 與 Windows 共用。Mac 適配提供系統剪貼簿及 Save／Cancel；瀏覽器保留 Clipboard／下載備援。原生操作只接受綁定的 loopback 管理頁。console session 經子程序 stdin 傳遞，不寫控制檔或 argv。

## 四步首次設定

1. 檢查插電自動睡眠，明確同意後套用。已是 `sleep 0` 只讀回；需要變更時本人點選系統管理員授權。保留電池、顯示器、螢幕保護、鎖定、闔蓋及實體按鍵行為。
2. 檢查 Codex／Claude 訂閱，已就緒則沿用。只有本人按登入才開新的 Terminal 執行官方登入，不操作既有 CLI 視窗。CLI 安裝及瀏覽器 OAuth 由本人處理，步驟見 [自備 AI 方案接上 Bridge](SUBSCRIPTION-SETUP.md)；Bridge 尚有工作時拒絕發起來源登入。
3. 授權 Cloudflare 並部署 Worker（D-60，同一步）：準備 Node.js 24.22.1+（或 22.23.4+）／Wrangler 4.152.0，完成自己的 Cloudflare OAuth，明確選定自有帳戶，再一鍵部署，或複製此安裝位置專用的 AI IDE prompt。部署登入、LLM 訂閱、Keychain 裝置 secret 與 Key 分離。設定頁「Cloudflare Worker」提供同樣的授權與部署。沿用同一帳戶、裝置與 Worker 的 plan／verify／publish 流程。開啟管理台不代表部署授權，不能直接部署 repo 範本。
4. 建立或貼回已保存的 Key，選模型並明確按一次真 HTTPS 測試。GET models 成功後只發一次合成 POST，需取得 PONG 與有限、非負數值的 `usage.cost`。保存 Key 並複製第三方串接訊息後才完成。驗證綁定同一 Key、endpoint、model／provider／native，變更後須重測。

新 Key 預設包含兩來源所有已登錄模型；舊限制 scope 不擴權。完整 Key 只在本次畫面 RAM／剪貼簿，關閉清空，不自動撤銷／重發。既有安裝首次升級出現精靈，**既有 API 繼續供應**，不自動建立 Key、配對或改電源。可明確暫存後進主畫面調整模型／CLI；未完成時下次續接。

完成狀態跟隨同一 profile 的 device ID，正常來源更新／重啟不重跑。`mac_service.py onboarding-open` 可重開；`onboarding-status` 只讀 metadata。完成不是永久健康證明。

## 電源與還原

Mac 適配僅執行固定的 `pmset -c sleep <整數>`，以 `pmset -g custom` 逐項讀回。首次寫入前將原 AC sleep 存到 owner-only data 的 `macos-power.json`。取消授權／讀回失敗不宣稱通過，中斷後保留原值供重試／還原。只有本人點選授權按鈕才顯示系統管理員對話框，不保存密碼。

還原只回復原 AC sleep。owner 已自行改成其他 sleep 值時拒絕覆寫。全機電源資源請勿由多 profile 同時管理。開發測試使用 fake adapter，不偷偷改工作站電源；組織政策由裝置管理員處理。

鎖定與系統睡眠不同：使用者仍登入、Keychain 可用、網路正常且主機未睡眠時，背景 Bridge 可推論。闔蓋、手動睡眠、登出、關機或斷電仍會中斷。LaunchAgent 不代表開機未登入即可供應。

## 來源更新及回復

先在本機來源 checkout 同步、審查及測試，再使用安裝內工具：

```sh
# BRIDGE_PY、BRIDGE_APP 依原 source-install.json 欄位填入。
"$BRIDGE_PY" "$BRIDGE_APP/tools/mac_service.py" update --source /path/to/reviewed/source
```

管理台「排空並從本機來源更新」只用安裝器記錄的 `source_checkout`，不接受網頁傳入任意來源，不自行抓取／合併遠端。依序 pause／wait-idle、停止本 profile、保留 manifest／舊 app、安裝、啟動及確認 HTTP 版本；失敗嘗試還原原 manifest 並啟動舊版。手動實例持有 lock 時拒絕更新，不強殺程序。

此為明確操作的來源更新，沒有 Mac 簽章 feed 或強制最低版本；公開交付格式為 source ZIP。Windows Ed25519／Velopack 政策不適用 Mac。依賴不相容的大版本仍須依 [回復說明](CROSS-PLATFORM-INSTALL.md#macos-launchagent-管理與回復) 恢復對應 runtime；程式回復不代表資料庫回復。

## 儲存邊界

`macos-onboarding.json` 只存 installation ID、完成時間／版本、power_consent、Key ID 與 allowlist 驗證收據。`macos-power.json` 只存原 AC sleep、pending／enabled 狀態。均不含 Key、CLI stdout 或原始內容。裝置 secret 仍在原使用者登入 Keychain，SQLite 只存 Key hash 與 metadata。更新保留 endpoint、device ID、有效 Key、模型、推論容量與紀錄。

## 0.8.1 共用安全修補

Mac 使用相同的拒絕 Relay redirect、回應讀取上限、provider 環境 allowlist、Claude stdin 及有限 schema 子程序；詳見 [SECURITY](SECURITY.md)。Windows Job Object 的 256 MiB 限制及 Windows Python／OpenSSL 基線屬 Windows 原生封裝，不能視為 Mac 已有相同 OS 記憶體限制。Mac schema 保留輸入／時間／並行預算。既有 Worker 的 queue 修補需另行授權部署；本次 Mac source 更新不自動部署，也不改 endpoint／Key。

## 單一 Bridge 與乾淨停止（0.9.1-mac.1）

一台 Mac 只允許一個 Bridge runtime，涵蓋不同資料目錄、API port、安裝位置與 macOS 使用者。再次開啟同 profile 只喚回原視窗；另一 profile 會在開啟資料庫及 relay 前拒絕。固定本機 TCP 8919 僅供 OS 互斥 bind、不監聽或交換資料；被其他程式占用時也拒絕，不強殺占用者。不要嘗試以改鎖地址多開。現存舊版不遵守新鎖，更新前先正常停止舊服務。

- **按視窗 X／關瀏覽器分頁**：只關管理視窗，背景 Bridge 繼續供應；不是停止。
- **管理台「結束 Bridge」**：確認後停止服務並取消未完成工作，等待程序退出；API port 及全機鎖釋放。
- **先做完工作再停止**：從原安裝 manifest 的 `python`／`app` 執行下列命令。`stop` 先 pause／wait-idle，再 bootout 此 profile 的 LaunchAgent 並確認 profile 鎖釋放；排空失敗時不強殺。手動啟動的程序需在其管理台正常結束。

```sh
"$BRIDGE_PY" "$BRIDGE_APP/tools/mac_service.py" stop --install-root "/path/to/original/install-root"
```

`BRIDGE_PY`／`BRIDGE_APP` 分別取自原 `source-install.json` 的 `python`／`app`，不能拿別的安裝目錄代入。`stop` 保留登入自動啟動設定，若要停用下次登入自啟，使用同命令的 `disable`。只 pause 不等於程序退出，也不釋放全機鎖。

停止後固定 Worker URL 仍存在；它可能短暫保留在線狀態或等待至逾時，但無法再由已停止的本機完成推論。判斷停止應確認本機程序已退出、原 API port 無法連線，不單看 Worker health。不同 profile 的背景啟動若因鎖被占而退出，不會自動重試；請先正常停止原服務，再明確啟動選定 profile。全機互斥不改變單一 runtime 內的推論容量設定。

## 0.9.7-mac.1 候選受理容量

更新後可用 `mac_service.py workers --count 32 --pending 64` 明確選擇 32 執行／64 總受理。先驗值再沿用 pause/drain/stop，原子改兩值、保留原 accepting 狀態。缺 pending 的舊 profile 保留原明確 workers 容量；新預設仍 64/64，未達實測門檻不自動調低。health 另回 execution／queued／running；[計畫與回復](PERFORMANCE-PLAN.md)。

### 常駐與併發（0.9.9）

管理台「連線與設定 → 常駐與併發」可設定常駐、執行併發及受理總數。先按「暫停接單」並等待工作結束，再套用並恢復接單。必須 `0 ≤ 常駐 ≤ 執行併發 ≤ 受理總數 ≤ 64`；常駐 0 關閉，預設 0。Mac 目前僅 Codex 支援初始化常駐，Claude 保持按需啟動。畫面顯示有效配置與待命／啟動／使用中／清理數量。這是明確選擇的 operator 試驗，完整效能門檻見 [計畫](WARM-CLI-PLAN.md)。

也可從 source-install.json 解析目前 python／app 後執行 `tools/mac_service.py workers --count 64 --pending 64 --resident 2`；參數先驗證，接著排空／更新設定／重啟，保留先前接單狀態。關閉改 `--resident 0`，不改裝置、Worker、Key 或訂閱登入。

## 純 Chat 路由與常駐分配（0.9.12）

Mac 已驗 CLI binary 的 gpt-6.1-sol 普通文字 Chat 會自動使用精簡模式；保留所有 caller 內容。Decisions StructuredOutput 與外部 schema／tools／images 走原模式。CLI 更新或其他模型會明確走 standard，詳細原因可查 receipt.execution，不需要更換 Key／endpoint。相容表與驗收見 [收據](qa/2026-10-24-macos-chat-minimal-release.md)。

常駐數量仍是全機總數，2 在已驗配置分為純 Chat／standard 各1；0 停用常駐，仍可冷啟動精簡。兩模式與 Claude 共用同一個 worker 上限，沒有每模式各開一倍。原三值修改仍需 pause/drain；不重跑首次設定或 Cloudflare 部署。
