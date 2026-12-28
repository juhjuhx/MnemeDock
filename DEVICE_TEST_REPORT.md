# QR 2 · [PR #9](https://github.com/juhjuhx/MnemeDock/pull/9/checks)

M1 以 R7、R8 合成服務完成原生登入、收件匣雙擊、附件取消與重選、下載和草稿。Android 模擬器已送件並讀回真模型結果。撤銷舊斷言及掃描逾時見已知限制。實體 Android、Windows、Linux、iOS、實際 SSH、睡眠、換網、長時運行、升降版與真 Agent 均 NOT_EXECUTED。 以候選 SHA 對照 Actions 與預發行說明。

## 以下是歷史紀錄

# 裝置與運行範圍

- M1 284046e4 · PACKAGE_VERIFIED、DEVICE_VERIFIED。核對兩層 ZIP、manifest、Git 來源、Bundle ID 與 ad hoc 簽章。原生 open 啟動、視窗、19435 啟停、配對、登入、讀空對話、建立一張合成草稿、清單回讀 DRAFT。未批准或執行。
- P0 Mac · SOURCE_IMPLEMENTED、TEST_VERIFIED。既有主機採可核對的 R7／R8 頁面，拒絕未知頁面。合成 Mac 測試使用舊版 HTTP handler 和隨機 loopback 埠，核對登入與相同主機草稿。正式資料、真模型與 Agent 不在測試內。
- Mac 選檔 · 父版已在一般目錄操作 NSOpenPanel，暫存目錄曾出現無法按 Open。本次 verify 使用真面板取消與合成 URL，含 48 個工單狀態和下載內容比對。
- Android · 實體裝置安裝、授權、選檔、取消再選、背景恢復及解除安裝 NOT_EXECUTED。
- Windows、Linux · 實體第二端安裝、連線、附件、下載與移除 NOT_EXECUTED。Windows runner 的安裝／啟動及 Linux 的 Xvfb 存活檢查不代表使用者裝置通過。
- iOS · 只接受模擬器結果，真機簽署 NOT_EXECUTED。其他平台的執行證據依同版 CI job 分列。
- 跨機 SSH、私人資料讀回、真派工 NOT_EXECUTED。原有部署未更動，未擴大模型權限。
