# Chat 聲音輸入規劃（GPT-6.3 Astra，經 Codex）

狀態：規劃，2026-12-28。尚未實作，也沒有用真訂閱測過。採用時另立 D-65。

## 目標

呼叫端在現有的 `/api/v1/chat/completions` 附上一段錄音並提問，例如「客戶什麼時候要求退款、語氣如何」，Bridge 交給 GPT-6.3 Astra 直接聽，回傳文字。

不做：

- **逐字稿與語者分離**：維持 D-63 的本機轉錄。OpenAI 的音檔理解文件也建議完整逐字稿改用轉錄功能。
- 語音輸出、即時對話、影片、遠端音檔網址、上傳檔案 ID、自動切割長錄音。
- Decisions 與工具模式附音檔。第一版明確回 400，有需求再加。

## 已查證的事實

| 事實 | 來源 |
|---|---|
| Responses API 只有 GPT-6.3 Astra 支援音檔理解 | OpenAI 文件 |
| Codex 0.177.0 起可用此模型（`minimal_client_version`）；0.180.0 內建清單只有它的 `input_modalities` 含 `audio` | Codex 原始碼 |
| app-server `turn/start` 收 `{"type":"audio","url":"data:audio/…;base64,…"}`，不必寫檔 | Codex 0.180.0 schema；官方 app-server 文件尚未記載 |
| Codex 收 wav、mp3、m4a、webm、ogg；不收 raw PCM、flac、aac、aiff | Codex 原始碼 |
| 每段最長 20 分鐘；單次請求解碼後合計 64 MiB。Codex 註明上游以 24 kHz 單聲道 PCM16 解碼，換算合計約 23 分鐘（推算值） | OpenAI 文件、Codex 原始碼 |
| 每分鐘約佔 600 context tokens，API 以 1,200 input tokens 計費 | OpenAI 文件 |
| OpenRouter 也提供 `openai/gpt-6.3-astra` 音檔輸入，沒有單獨的 `audio` 價格 | OpenRouter 公開模型清單 |

### 最大的風險：音檔會被無聲略過

Codex 遇到下列情況**不一定回錯誤，而是把音檔換成一句說明文字再送給模型**，模型可能在沒聽到錄音的情況下照樣作答：

1. data URL 無效、格式不支援或檔案太大。
2. 所選模型不支援聲音。

另外，合計過大時 Codex 有移除舊音檔後重試的路徑。因此 Bridge 必須在啟動 CLI 前自行擋下，不能依賴 Codex 報錯。

## 開工前要先決定：授權

OpenAI 的 app-server 文件說明，這種登入方式從未允許用於商業或代管服務，並建議改用 Sign in with ChatGPT。這影響 Bridge 整條 Codex 路徑，不只聲音。

| 用途 | 建議接法 |
|---|---|
| owner 自己在本機使用、驗證 | 本規劃（Codex 訂閱） |
| 客戶系統（厚誠、保爾范德等） | 直接用 OpenAI API 或 OpenRouter 的付費 Key，不經 Bridge |

本規劃的請求格式與 OpenRouter 的 Chat Completions 相同，呼叫端換 base URL、Key 就能在兩者之間切換。在 Bridge 內加「OpenAI API Key」來源屬於新的產品決策，不在本規劃內。

## API 契約

```json
{"model": "openai/gpt-6.3-astra",
 "messages": [{"role": "user", "content": [
   {"type": "text", "text": "客戶在第幾分幾秒要求退款？引用原話。"},
   {"type": "input_audio", "input_audio": {"data": "<base64，不加 data: 前綴>", "format": "mp3"}}]}]}
```

- 只收 user 訊息；可與文字、圖片混用，保留順序。
- `format`：`wav`、`mp3`、`m4a`、`webm`、`ogg`。
- 仍受單一請求 32 MiB 限制，扣掉 base64 後原始音檔約 24 MB：128 kbps mp3 的 20 分鐘約 19 MB，可以；16 kHz 單聲道 wav 約 12 分鐘。
- 公開網址的同步請求仍有 90 秒往返限制。較長的錄音或較高的 effort 用 `/bridge/v1/jobs`。
- 轉送端的暫存合計 48 MiB，兩個接近上限的請求同時送出時，後者會收到 429。Worker 不必修改或重新部署。
- jobs 以最上層的 `input_audio` 辨識轉錄；Chat 的音檔在 `messages` 內，兩者不衝突，仍加測試固定。

| 情況 | 回應 |
|---|---|
| base64 無效、空內容、檔頭與 `format` 不符、多餘欄位 | 400 `invalid_request` |
| 不支援的格式、非 user 訊息、Decisions、工具模式 | 400 `unsupported_parameter` |
| 所選模型不收聲音，或無法確認它收 | 404 `no_endpoints_found` |
| 超過 32 MiB、20 分鐘或合計上限 | 413 `request_too_large` |

## 修改內容

1. **模型能力**：`codex_catalog` 目前只留模型名稱，改為一併保留 `inputModalities`。欄位缺漏時視為文字＋圖片。`model_catalog.models()` 依此列出每個模型真正的 `input_modalities`，不再全部寫死。
2. **驗證**（`contract.py`）：`_content_parts` 新增 `input_audio`，嚴格檢查 base64、檔頭與大小。wav 用標準函式庫計算長度，超過 20 分鐘直接拒絕；其他格式不為此增加解碼套件，長度交給上游判斷。
3. **路由**（`service.py`）：有音檔時，主模型與 `models` 備援清單都只留確認能收聲音的模型；一個都沒有就回 404，**不啟動 CLI、不改用不能聽的模型**。Claude 一律排除。
4. **送出**（`providers.py`）：`call_codex` 把音檔轉成 `{"type":"audio","url":…}`；多輪歷史用 `thread/inject_items` 的 `input_audio`＋`audio_url`。音檔只走 stdin 與記憶體，不用 `localAudio`、不寫檔。
5. **錯誤**：`classify` 將上游的 `audio_too_large`、過長、過短與格式錯誤對應到上表，不落入籠統的 502。實際字串以階段 0 的結果為準。
6. **防止無聲略過**：
   - Codex 版本低於 0.177.0 視為不支援聲音。
   - 確認工作中出現歷史壓縮事件時會中止；現有的 item 允許清單應已涵蓋，補測試固定。
   - 長度已知時，若回報的 input tokens 低於「秒數 × 10」，回 502，不把答案交出去。門檻依階段 0 實測調整。
7. **純 Chat profile**：現有 `select()` 遇到非文字內容就改用 standard，音檔沿用，不必修改。
8. **計價**：以 CLI 回報的 tokens × OpenRouter 牌價。若 CLI 回報的是每分鐘 600 而非 1,200，成本會低估一半；階段 0 確認後才決定是否補乘，未確認前不得標示為準確。
9. **文件**：新增 D-65，更新 API、REQUIREMENTS、SECURITY、ACCEPTANCE、OPENROUTER-GAP 與第三方串接訊息。（D-63 的過時敘述已隨本規劃更正。）

## 實施順序

| 階段 | 內容 | 通過條件 |
|---|---|---|
| 0. 實測 | 用拋棄式腳本直接對 app-server 送合成錄音，不改 Bridge | 下列五題都有答案；第 1 題不通過就停止 |
| 1. 實作 | 上述修改與自動測試 | 全部測試與 CI 逐項通過 |
| 2. 發布 | core 與 Windows 新版、更新原裝置 | 真實驗收通過並補收據 |

階段 0 要回答：

1. ChatGPT 訂閱登入能否真的送音檔給 Astra？
2. 音檔被換成文字時，事件或用量看得出來嗎？
3. 每分鐘實際回報多少 input tokens？
4. 過長、過大、損壞時的錯誤字串是什麼？
5. 1、5、15、20 分鐘的錄音各要多久，哪個長度以下適合同步？

**前置條件**：有含 Codex 的 ChatGPT 付費方案，由 owner 本人登入；Codex 0.177.0 以上（規劃時在這台找不到 Codex CLI）；確認帳號的 `model/list` 列出 Astra 且含 `audio`。

## 測試計畫

### 自動測試（不使用訂閱）

| 範圍 | 案例 |
|---|---|
| 格式 | 五種格式都接受；flac、aac、pcm16 拒絕；檔頭與 `format` 不符、壞 base64、空內容、`data:` 前綴、`url`、多餘欄位都拒絕 |
| 大小與長度 | 剛好等於與超過上限；wav 20 分鐘與 20 分 1 秒；兩段 wav 合計超過上限 |
| 路由 | Claude、不收聲音的 Codex 模型、能力未知、舊版 CLI 都回 404，且**確認沒有啟動 CLI**；備援清單混合時只留 Astra |
| 傳輸 | 假 app-server 收到的音檔位元組與輸入完全相同；順序、多輪歷史、圖片混用正確；argv、暫存目錄、紀錄與錯誤訊息都沒有音檔 |
| 無聲略過 | 假 app-server 回報過低用量或出現歷史壓縮事件時回錯，不回答案 |
| 隔離 | 取消、逾時、CLI 中斷後程序與記憶體都清掉；另一個 Key 讀不到結果 |
| 相容 | 純文字、圖片、轉錄、Decisions 行為不變；jobs 正確分辨 Chat 音檔與轉錄；模型清單只有 Astra 列出 `audio` |

### 真實驗收（合成錄音，不用客戶錄音）

錄音由文字轉語音產生，內含**題目沒有提到的隨機代碼**，答對才證明模型真的聽到。

| 案例 | 通過條件 |
|---|---|
| 五種格式各 3 筆，問隨機代碼 | 15/15 正確 |
| 無錄音對照 3 筆，同一題 | 不得說出代碼 |
| 中文對話，問事件、時間與語氣 | 事件正確；時間誤差 10 秒內。文件只保證大約時間，未達標就寫成限制，不視為功能失敗 |
| 結構化輸出 10 筆 | 10/10 符合 schema |
| 15 分鐘錄音經公開網址走 jobs | 完成，且結尾代碼正確 |
| 同時 4 筆不同代碼 | 各自正確，沒有混到別人的內容 |
| 超過 20 分鐘、損壞檔、改用 Claude | 回應符合錯誤表 |
| 既有文字、圖片、轉錄各 1 筆 | 結果不變 |

收據記錄版本、筆數、延遲、tokens 與失敗，不含錄音、代碼原文或 Key。

### 停止或回復條件

- 階段 0 第 1 題失敗：不實作，並在本文件與 D-63 記下結果。
- 無法可靠辨識音檔被略過：不發布。
- 發布後出現「沒聽到卻作答」：停用聲音輸入並回復前一版。本功能不改資料庫，回復不需要轉換資料。

## 來源

- OpenAI：[音檔理解](https://developers.openai.com/api/docs/guides/audio-understanding)、[價格](https://developers.openai.com/api/docs/pricing)、[Codex app-server](https://learn.chatgpt.com/docs/app-server)
- Codex 0.180.0：[輸入型別](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/app-server-protocol/schema/typescript/v2/UserInput.ts)、[模型清單](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/models-manager/models.json)、[音檔檢查](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/utils/audio/src/lib.rs)、[不支援時的替換](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/context_manager/normalize.rs)
- OpenRouter：[音檔輸入](https://openrouter.ai/docs/guides/overview/multimodal/audio)、[模型清單](https://openrouter.ai/api/v1/models)
