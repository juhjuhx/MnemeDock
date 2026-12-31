# MnemeDock 0.5.1-r09.2 · Internal QA 預發行

[R09 工作台操作、主機授權與回退](R09.md) · [日用與故障復原](QR4.md)

**目前套件**　從 [v0.5.1-r09.2 內測預發行](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2) 取得，先核對資產清單、manifest 與 SHA256SUMS。它不是正式簽章或商店版，也不會替換既有 Hub。

[Android 同網掃碼直連](手機掃碼.md) 使用既有 Hub 的受限 TLS 入口，無需 SSH。實體裝置狀態另見 [設備測試報告](../DEVICE_TEST_REPORT.md)。

## 以下保留前版及進階資料

QR 4 內測 · [驗收與回退](QR4.md) · [收件匣操作](WORKFLOW_E2E.md) · [權限](SECURITY.md) · [限制](KNOWN_ISSUES.md) · [研究](RESEARCH.md)

這個版本從 ad5a7ba6 的工作台接續。原生視窗共用 app/connect.html，連線後由同一份 Hub index.html 提供工作畫面。Apple 共用 WebKit 控制器，其他系統只包裝系統 WebView。無原生 JS bridge、遠端停止、第二個資料庫或背景派工。M1 與 Android 已能在現有 SDK 打包，故無須加入 Tauri 或 Node。正式 Web 部署和舊捷徑沒有切換。

## P0 既有 Hub 入口

Mac 可另選 [既有 Hub 模式](LOCAL-TRIAL.md)。下列 19435 流程只適用隔離模式。macOS 可在有完整歷史的 checkout 執行 `python3 app/check_existing.py`。它抽取固定 R7/R8 handler，僅在臨時副本替換埠號，使用合成資料驗證 WKWebView 拒絕錯碼、登入、讀取、草稿及拒絕未知頁面。

## 附件與下載

Mac 使用原生單檔面板，限制 TXT、MD、SRT、CSV、JSON 64,000 bytes，PNG、JPG、JPEG 2,000,000 bytes。選檔後仍需確認送出，失聯、重載或關窗取消。

Android 在已配對工作台按「附件」後，用系統檔案選擇器選一份文件。取消不送出，選完仍需按傳送。Mac 在工作台下載回答、企劃、表格、差異或圖片時選擇儲存位置，iOS 用分享面板選「儲存到檔案」。請只在可信儲存位置保存資料。外部網頁導覽仍關閉。

只有等待主機處理的單會顯示批准階段。若舊批准已取消或過期，主機後來另行執行，請以工單當前狀態及回執為準。

## 開啟與復原

1. 從 [v0.5.1-r09.2 發行頁](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2) 取得符合平台的內測套件，依發行頁的 `SHA256SUMS` 與每包 manifest 核對。不要把套件內測結果解讀成正式簽章或實體裝置驗收。
2. Mac 開啟 Native Client 後，選既有 Hub 或啟動隔離 Hub。既有 Hub 模式沿用原服務和資料，沒有建立第二份 SQLite；隔離模式使用自己的測試目錄與埠，只放合成資料。日常 Android 配對依 [手機掃碼指南](手機掃碼.md)。
3. 回退時先關閉 QA App，保留 Hub 和原資料，重新安裝先前核對過的客戶端版本。只有在另有批准的維護窗口及經驗證備份時才升級 Hub；不要讓兩版 Hub 同寫同一資料庫。

## 從乾淨 Git checkout 建置

使用 Python 3.11+，從根目錄執行，平台原生工具在 PATH。產物在 dist。release 最佳化、內測身分，verify 另編譯 QA 測試程式，不發布測試程式。工具版本依 manifest 核對，簽章與時間戳會令重建雜湊不同。

| 平台 | 指令 | 工具及產物 | 實際範圍 |
|---|---|---|---|
| M1 | `python3 app/build.py macos` | [Apple CLT](https://developer.apple.com/xcode/resources/)，Swift 6.1.2，macOS 13+ arm64 app.zip | 本機 QA 啟停、建草稿與回讀。ad hoc，無 Developer ID、無公證。若系統阻擋請從原始碼本機建置 |
| Android | `python3 app/build.py android` | [SDK](https://developer.android.com/tools) ANDROID_HOME，JDK 17，platform 35、build-tools 35.0.0，API 28+，更新 WebView | universal APK 含 arm64 支援，測試鍵每次重建，先解除安裝舊 QA 再側載。模擬器結果依 SHA 見 #4，實機未驗 |
| Windows x64 | `py -3 app/build.py windows` | [VS 2022](https://visualstudio.microsoft.com/downloads/) MSVC、.NET 8 SDK/Desktop Runtime、[WebView2](https://developer.microsoft.com/microsoft-edge/webview2/)、NSIS 3.11，setup.exe | CI 測安裝、兩次開關及移除。首次成功 c1b376f8 使用 SDK 11.0.101、目標 net8.0-windows，WindowsBase 相依版本警告待複核。從已安裝的應用程式移除 |
| Ubuntu 24.04 amd64 | `python3 app/build.py linux` | build-essential、pkg-config、libwebkit2gtk-4.1-dev、dpkg-dev，[WebKitGTK](https://webkitgtk.org/)，deb | CI 測 Xvfb 行程存活，未驗連線。apt install ./檔名.deb，apt remove mnemedock-qa。其他發行版未驗 |
| iOS simulator arm64 | `python3 app/build.py ios` | [Xcode 16+](https://developer.apple.com/xcode/) 與 iOS 16+ SDK，app/MnemeDock.xcodeproj，app.zip | 模擬器結果依 SHA 見 #4。啟動模擬器後 `xcrun simctl install booted MnemeDock.app`，再 `xcrun simctl launch booted io.github.juhjuhx.mnemedock.internalqa`。無裝置簽章或網路授權 |

### 測試與 CI

先跑 `python3 -m unittest -b`、`python3 smoke.py --http-only`，有 Playwright Chromium 再跑 `python3 smoke.py`。M1 在 19435 空閒時執行 `python3 app/build.py verify`，使用隨機空目錄與實際 WKWebView，驗證後安全停止。非實體手機驗收。

PR 與手動 dispatch 都使用 `.github/workflows/client.yml` 的完整 SHA 輸入。以 `gh workflow run client.yml -R juhjuhx/MnemeDock --ref BRANCH -f sha=FULL_SHA` 啟動後，逐一核對 run、job、檢出的 SHA、`results.json` 與 package manifest。CI artifact 保存 14 天，長期內測下載改用 GitHub Pre-release。建置成功只有在該平台 install、launch、smoke、remove 階段也 PASS 時才算該 runner 的通過，不代表實體設備。

程式、既有 dock.svg 衍生圖示及各包附 [LicenseRef-MITNC-1.0](../LICENSE)。Android WebView、Apple WebKit、系統 GTK/WebKitGTK（動態連結）和 Python 由平台提供。Windows 依賴 Microsoft.Web.WebView2 SDK 1.0.2903.40 與 Evergreen Runtime，須保留 SDK 隨附條款，發行前再核對散布許可。NSIS 僅作安裝器。內測不授權商店散布。

### 主機在線，聊天仍回覆 HTTP 404

在支援新版聊天目錄的工作台，從「模型與連線」選「檢查聊天模型」，或按失敗訊息旁的同名按鈕。主機只比對已核准的聊天選項，不提供聊天原文、模型金鑰或未核准的模型名稱。目錄可讀不保證有用量。遠端或無法核對的目錄顯示無法驗證，仍可載入歷史。

若模型未列出，請選擇主機已允許且費用與資料使用範圍均已確認的路由。沒有其他可用選項時，由主機持有人核對聊天設定。切換前保存未提交內容，確認無執行或待批准工單。先備份主機設定，只修改聊天欄位，保留審查和派工路由。請勿貼出登入碼、金鑰或完整設定。

重新載入只取回紀錄。只有點選「確認重試」並確認新的模型與可能費用，才會以新操作編號再次傳送該段文字。舊嘗試仍會顯示 UNKNOWN。重新傳送不會重派工單。這組功能需要相符的 Hub 和網頁，舊 R7／R8 由原生 App 核對版本，不可手動覆蓋單一檔案。
