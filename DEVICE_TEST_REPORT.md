# R09-FINAL · v0.5.1-r09.2 設備與運行報告

來源、平台套件雜湊和 runner 結果以 [PR #19](https://github.com/juhjuhx/MnemeDock/pull/19/checks) 最新 head 與發行 manifest 為準。以下區分 CI、隔離本機操作及實體設備。

| 範圍 | 狀態 | 實際證據 | 未能證明的事項 |
|---|---|---|---|
| Native Client 五平台 CI | PASS | 同 SHA 的 macOS、Android、Windows、Linux、iOS Simulator install/launch/smoke/remove jobs | 非實體設備的日常網路、睡眠與換網表現 |
| M1 隔離原生驗收 | PASS | `python3 app/build.py verify` 以合成資料驗隔離 Hub、附件、下載、連線與回讀 | 不代表正式 R8 已由本候選 App 接管 |
| 桌面/窄螢幕瀏覽器 | PASS | Playwright 1440px 桌面與 390px 窄觸控合成旅程；四張本機畫面證據 | 不代表 Android 實體瀏覽器 |
| Android Emulator | PASS | 同 SHA 安裝、開啟、重開和配對 UI smoke | Android 實體相機、權限背景恢復與真私網 NOT_EXECUTED |
| Windows/Linux hosted runners | PASS | 安裝、啟動/頁面 smoke 及移除 | 實體電腦、所有發行版和使用者帳戶 NOT_EXECUTED |
| iOS Simulator | PASS | Simulator 安裝、啟動、恢復與截圖 | 實體 iPhone、簽章及網路授權 NOT_EXECUTED |
| A770、跨機 SSH、72 小時、正式升降版 | NOT_EXECUTED | 本輪沒有使用這些設備或正式資料 | 不以模擬器或替身補算 |

## 模型路由探測

已在現有本機 Magpie 路由上做一次短合成請求，HTTP 200 且回報模型與請求指定值一致。呼叫數為 1。既有 R8 UI 顯示相同聊天路由。沒有在 R8 UI 送出新對話，沒有修改正式 Hub/Magpie 設定，也沒有證明完整 AI 工作流、帳戶免費條件或實際費用。沒有重送或工單 executor 呼叫。


## 以下是歷史紀錄

# 裝置與運行範圍

- M1 284046e4 · PACKAGE_VERIFIED、DEVICE_VERIFIED。核對兩層 ZIP、manifest、Git 來源、Bundle ID 與 ad hoc 簽章。原生 open 啟動、視窗、19435 啟停、配對、登入、讀空對話、建立一張合成草稿、清單回讀 DRAFT。未批准或執行。
- P0 Mac · SOURCE_IMPLEMENTED、TEST_VERIFIED。既有主機採可核對的 R7／R8 頁面，拒絕未知頁面。合成 Mac 測試使用舊版 HTTP handler 和隨機 loopback 埠，核對登入與相同主機草稿。正式資料、真模型與 Agent 不在測試內。
- Mac 選檔 · 父版已在一般目錄操作 NSOpenPanel，暫存目錄曾出現無法按 Open。本次 verify 使用真面板取消與合成 URL，含 48 個工單狀態和下載內容比對。
- Android · 實體裝置安裝、授權、選檔、取消再選、背景恢復及解除安裝 NOT_EXECUTED。
- Windows、Linux · 實體第二端安裝、連線、附件、下載與移除 NOT_EXECUTED。Windows runner 的安裝／啟動及 Linux 的 Xvfb 存活檢查不代表使用者裝置通過。
- iOS · 只接受模擬器結果，真機簽署 NOT_EXECUTED。其他平台的執行證據依同版 CI job 分列。
- 跨機 SSH、私人資料讀回、真派工 NOT_EXECUTED。原有部署未更動，未擴大模型權限。
