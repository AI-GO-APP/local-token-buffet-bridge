# 產品文件入口的逐版交付紀錄（2026-10）

> 這些段落原本放在 [產品文件入口](../README.md) 的開頭與「歷史資料」一節，是 2026-10 Mac 0.9.4～0.9.16 逐版的交付與驗收狀態，2027-01-01 原文移到這裡。現行版本以根目錄 `VERSION`、`CHANGELOG.md` 與 [ACCEPTANCE](../ACCEPTANCE.md) 為準。

## 原入口開頭（新到舊）

0.9.16已合併／公開發布／原機更新：owner指定4＋4常駐、API／provider合計32／32，零推論簡易驗收通過，見 [本輪QA](../qa/2026-10-24-macos-32-operator-release.md)。不把此限定交付當#60已修復／完整效能放行。

0.9.15已合併／公開發布並更新原機測試；4 serial＋3×16通過，但64僅47/64（總99/116），已回復0.9.12、保留4＋4／64／64。完整失敗、已知／unknown用量、prerelease及後續#60見 [本輪QA](../qa/2026-10-24-macos-auth-preflight.md)。

0.9.13正式後測抓到結果交付失敗，當時原機回復0.9.12；D-47／0.9.14修正與當前交付狀態見 [結果交付QA](../qa/2026-10-24-macos-result-delivery.md)。

Mac0.9.13連線重用／batch8實作與交付狀態見 [本輪QA](../qa/2026-10-24-macos-relay-batch-release.md)；Decisions StructuredOutput與4＋4／64／64保持原樣。

後續優化研究見 [連線重用／批次輪詢與Claude schema去重](../qa/2026-10-24-macos-optimization-probes.md)：真公開health連線重用有收益；批次目前只驗合成RTT原型；Claude去重未證明總用量改善，未套用正式服務。

Mac 0.9.12 的4＋4常駐、公開4／16／64同步與直連16後續測試見 [最新負載收據](../qa/2026-10-24-macos-0912-staged-api.md)：112/112正確；64批次尾端延遲與Claude用量波動仍待改善，未當完整效能放行。

Mac 公開 Decisions／模型探索上線及本機／Worker／真實推論證據分層，見 [公開 API 收據](../qa/2026-10-23-macos-public-api.md)。管理台可明確檢查公開路由，仍須另行執行會使用訂閱用量的推論測試。

## 原「歷史資料」一節的逐版段落

Mac 0.9.4-mac.1 整合與基本流程驗收另見 [Mac 併發交付](../qa/2026-10-23-macos-concurrency.md)；Claude 真實 64 併發須以該收據的實際結果為準。

Mac #36 階段 0–2 的排隊、期限、固定 Decisions 驗證與量化門檻見 [效能計畫](../PERFORMANCE-PLAN.md)，候選／正式狀態分層見 [本輪 QA](../qa/2026-10-24-macos-queue-decisions.md)；warm CLI 另列 #39。

#39 已開始單次使用 warm CLI 試作，仍預設關閉；常駐零關閉／不得超過執行併發及後台開放條件見 [原型計畫](../WARM-CLI-PLAN.md)，已驗與未驗見 [Mac 原型收據](../qa/2026-10-24-macos-warm-cli-pilot.md)。

Mac 0.9.9 已發布並將 Codex 常駐接入正式 Chat／Decisions，提供容量卡與真 warm/cold receipt；owner 選擇 2/64，小量公開對照與發布狀態見 [本輪收據](../qa/2026-10-24-macos-runtime-warm-pool.md)。預設仍零，Claude 仍按需啟動。

issue 46 的 Mac Codex 固定輸入調查與 0.9.10-mac.1 goals／技能精簡，見 [上下文驗收](../qa/2026-10-24-macos-codex-context.md)。受控 mock、實際計量與發布狀態分開記錄。

Mac 0.9.10 已發布並更新原 profile，goals／技能精簡的真實 token 對照與剩餘成本見 [收據](../qa/2026-10-24-macos-codex-context.md)；延遲小樣本未改善，2/64 設定保留。

Codex namespace／exec 與 Claude CLI、原生 StructuredOutput 多回合的進一步拆解見 [CLI 上下文續測](../qa/2026-10-24-macos-cli-context-followup.md)。該收據記錄當時的測試候選；後續兩項已於 0.9.11 部署，最新狀態見下方本輪收據。

Mac 0.9.11 的 namespace／Claude formatter 精簡、發布狀態與持續降低 token 研究見 [本輪收據](../qa/2026-10-24-macos-cli-token-release.md)；前版與候選的數據分開記錄。

前版 Mac [0.9.11-mac.1](../qa/2026-10-24-macos-cli-token-release.md)：namespace／formatter 已上線、原 profile 2/64/64；PR49所記候選後續已採用。schema去重／thinking-off則維持研究狀態，不能將簡單合成題結果當實務品質或SLA。

一般 LLM 接近原生 API token 用量的 [結構性計畫](../LLM-CONTEXT-PLAN.md)與[研究 QA](../qa/2026-10-24-macos-llm-structural-context.md)：Codex 純 Chat 候選已有真訂閱 500 caller-token 估算題的 3,127→506 input 證據，該研究後已於D-44整合／發布；沒有真 OpenRouter 對照。Decisions StructuredOutput 保持現況，Claude 固定提醒仍待根本解法。

歷史 Mac 0.9.12 純 Chat profile 已公開發布並完成當時原機更新，版本相容／共用容量／用量與發布、原機部署狀態見 [本輪收據](../qa/2026-10-24-macos-chat-minimal-release.md)。已驗 CLI 的 gpt-6.1-sol 文字 Chat 精簡；Decisions、外部 schema／tools／images 保留 standard，未驗 CLI 明示原因。
