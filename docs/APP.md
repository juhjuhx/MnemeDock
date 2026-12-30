# MnemeDock 0.5.0 · 內測

[R09 工作台操作、主機授權與回退](R09.md)
**QR 4 日用入口**　開啟 MnemeDock，等待工作台自動載入。舊版手動登入及隔離操作不適用日常流程。參見 [日用與故障復原](QR4.md)。

[Android 同網掃碼直連](手機掃碼.md) 使用獨立的受限 TLS 入口，無需 SSH。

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

1. 從 [Builder 回執](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8114309001) 核對來源與可下載項目。Actions artifact 外層先解壓，再對內層檔案執行 `shasum -a 256 檔案` 或 `Get-FileHash 檔案`，與對應 JSON 的 sha256 比較。每台只安裝符合平台的檔案。
2. Mac 解開 app.zip，雙擊 MnemeDock，按「啟動隔離 Hub」。需本機 Python 3.11+。保留主機視窗，主機狀態顯示版本和這次 32 碼識別碼。登入碼另行保管。已啟動時不重開。若關掉視窗遺失登入碼，重開原版、先確認沒有工作，再安全停止並啟動。資料留在使用者 Library/Application Support/MnemeDock-InternalQA。只用合成內容，這個 Host 刻意禁用模型、外連與 executor。
3. 同機直接配對。其他端只用已授權、已核對主機指紋的私人 SSH 別名，保持 `ssh -N -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:19435:127.0.0.1:19435 ALIAS` 在前景。Android 由已配對 Termux 執行，可把同一行存成 Widget 捷徑。舊 Connect 的 8435 不適用。iOS 只用已驗前景 loopback 隧道，無此條件停在配對頁。指紋錯、埠衝突、404 或無版本時停止，絕不輸入登入碼。識別碼公開，用於防止意外連錯，身分信任依賴本機與外部已驗證隧道。
4. 輸入本次識別碼，核對 Hub 版本後另填 Login、載入對話。草稿頁填範例 repo、完整 40 位 SHA 與目的，儲存後看證據欄，另一端選相同名稱旁的短 ID，再核對完整對話 ID、單號、狀態和回執指紋（SHA256，輸入為單號、換行及原回執字串）。UNKNOWN 先查原單，不補送。模型重試、另開同內容與查看原單是不同操作。
5. 斷線回配對頁，外部隧道由原終端 Ctrl+C 關閉。重啟 Hub 需新識別碼及 Login。只有 Mac 主機按「停止隔離 Hub」會要求相同版本、資料目錄及實例自行停止。回退先停機，保留資料，重裝前一個核對過的內測包；舊版 Web 仍用原入口。資料庫回復只在空目錄用 SQLite backup 還原並比對 conversations、turns、jobs、job_links、gates、timeline，勿直接拷貝使用中的 WAL。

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

PR 先跑 HTTP 與配對測試，再驗五平台安裝與啟動。預設分支登記 client.yml 後，獲授權才用 `gh workflow run client.yml -R juhjuhx/MnemeDock --ref BRANCH -f sha=FULL_SHA` 建完整矩陣。每次核對 run、job 和 SHA，下載 `gh run download RUN_ID -R juhjuhx/MnemeDock`。保存 14 天。沒有跨平台共用快取、上架、Release、付款或自架 runner。

程式、既有 dock.svg 衍生圖示及各包附 [LicenseRef-MITNC-1.0](../LICENSE)。Android WebView、Apple WebKit、系統 GTK/WebKitGTK（動態連結）和 Python 由平台提供。Windows 依賴 Microsoft.Web.WebView2 SDK 1.0.2903.40 與 Evergreen Runtime，須保留 SDK 隨附條款，發行前再核對散布許可。NSIS 僅作安裝器。內測不授權商店散布。

### 主機在線，聊天仍回覆 HTTP 404

在支援新版聊天目錄的工作台，從「模型與連線」選「檢查聊天模型」，或按失敗訊息旁的同名按鈕。主機只比對已核准的聊天選項，不提供聊天原文、模型金鑰或未核准的模型名稱。目錄可讀不保證有用量。遠端或無法核對的目錄顯示無法驗證，仍可載入歷史。

若模型未列出，請選擇主機已允許且費用與資料使用範圍均已確認的路由。沒有其他可用選項時，由主機持有人核對聊天設定。切換前保存未提交內容，確認無執行或待批准工單。先備份主機設定，只修改聊天欄位，保留審查和派工路由。請勿貼出登入碼、金鑰或完整設定。

重新載入只取回紀錄。只有點選「確認重試」並確認新的模型與可能費用，才會以新操作編號再次傳送該段文字。舊嘗試仍會顯示 UNKNOWN。重新傳送不會重派工單。這組功能需要相符的 Hub 和網頁，舊 R7／R8 由原生 App 核對版本，不可手動覆蓋單一檔案。
