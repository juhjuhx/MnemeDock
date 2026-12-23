# MnemeDock 主線狀態 · 2026-12-23

[PR #1](https://github.com/juhjuhx/MnemeDock/pull/1) 是唯一累積候選。當前接手版本以 [工單 #3](https://github.com/juhjuhx/MnemeDock/issues/3) 的完整 SHA 和 PR HEAD 一致為準。版本不同先停寫並重新核對。舊版 R3 交接已結束。docs/ptc、AS_BUILT、OPERATIONS、REVIEW-R3、Issue #2 和 pickup.py 只供追溯。不可拿舊 lease 執行新任務。

## 現行架構與責任

|入口|資料與執行界線|目前驗證方式|
|---|---|---|
|launch.py、mneme、mneme.cmd、MnemeDock.sh|單人主機，M1 和 Termux 透過 SSH 連同一服務，--watch 只看狀態|test_start、ssh -G、實體裝置待驗|
|index.html、hub.py|同源 Web UI、串流、歷史、登入碼、單一 GitHub repo 的 PR 證據及選配審查|smoke.py、test_review|
|capabilities.py、lab.py|公開搜尋詞、至多一次補查、摘要、附件與選配生圖|test_lab、test_capabilities，真實供應者待驗|
|workspace.py、portable.py|SQLite 對話和企劃、手動索引、Qdrant 選配、只搬個人內容|test_studio、test_portable，原始記憶庫不隨搬移|
|dispatch.py、handoff.py、dock_mcp.py|工單需主機批准，--arm 加手機單次確認，--handoff 用獨立 worktree|test_dispatch_acceptance、test_lab，假 CLI 不證明真實工具權限|
|ledger.py、policy.py、worker.py|保留歷史介面和恢復測試。未全面約束外部 CLI 的檔案權限、後代程序或支出|test_ledger、test_policy、test_recovery，禁止據此開啟無人值守|

## 驗收順序

1. 目前在本機候選階段。從目錄執行 `python3 -m unittest -b`，再於 3425、8435 空閒的隔離環境執行 `python3 smoke.py --http-only`。瀏覽器驗收需 Playwright 與 Chromium，執行 `python3 smoke.py`。GitHub Actions 以各提交自己的結果為準。macOS、Windows job 僅涵蓋啟動子集和 HTTP，完整離線測試與 Chromium 在 Linux。
2. [OpenCode 接手](OPENCODE-R7.md) 只允許單一寫手。完成後需 R7-RECEIPT.md、基準 SHA、worktree diff、新檔清單與測試記錄。未經核准禁止外送。未完成、環境阻塞、無法計費都需明列。程序退出不可代替審查。
3. 獨立回審比對差異、舊功能、未覆蓋區域、真實授權與費用限制。通過後才準備實機試用。用合成問題確認 A770 路由，M1 續聊，手機斷線重連、撤回工單、回看唯一回執。絕不拿生產憑證做施工測試。
4. 驗收確認後由擁有者另行決定合併、發布及費用。MERGE_HOLD、NATIVE_RELEASE_HOLD、COMMERCIAL_NO_GO 保留。雲端計畫另案啟動，不是本機版前置條件。

## 回退

停止新程序，保存新版本私人資料的離線備份，切回前一份可用程式及對應的資料備份。不要直接用舊程式覆蓋已更新的資料庫。未知狀態的任務先查工作區與 CLI 回執。沒有回執不能推定未啟動。搬移、雙 SSH 與雲端預算見 [部署計畫](DEPLOYMENT.md)。
