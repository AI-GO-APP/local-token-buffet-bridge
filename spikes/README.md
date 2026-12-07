# spikes · P1 實測

P2 之後的設計有四個假設要先用實測確認。每個 spike 一個子目錄,量完把**數字與量法**寫回
[docs/01-architecture.md §5](../docs/01-architecture.md#5-實測依據);腳本留著供之後重跑,原始輸出不進 repo(`out/` 已忽略)。

| # | 要確認的事 | 做法 | 通過條件 | 不通過時的退路 |
|---|---|---|---|---|
| S1 | 本機 `claude -p` 的啟動時間、首 token 延遲、總時間 | `cli-latency/`:同一題各跑 N 次,量「行程啟動 → 第一個串流事件 → 第一段文字 → 結束」 | 首 token 中位數在互動可接受範圍(目標 < 8 秒) | 前端改顯示排隊狀態;worker 預熱 |
| S1b | 每次呼叫指定模型 / effort / thinking 的影響 | `cli-thinking/`:3 模型 × 4 設定 × 2 題 | 找出合理預設與可調參數 | — |

S2–S5 量的是舊平台 Hosted App 產品線(`hosted-echo/`、`hosted-timeout/`、`cold-poll/`、`custom-app-client/`),
已依 D-61 與該產品線一起移除;腳本與量測結果只留在 Git 歷史。`relay-batch/` 是現行 Cloudflare Relay 的研究。

## 狀態

| # | 狀態 | 結論(細節見 docs/01 §5) |
|---|---|---|
| S1 | ✅ | haiku 首段文字 1.6 秒、sonnet 2.1 秒(thinking 關閉時) |
| S1b | ✅ | thinking 不該預設關閉:haiku 關掉快一倍但格式遵守變差;模型、effort、thinking 交給每次請求指定;別名解析因帳號而異 |
