# MnemeDock 本機試用與安裝指引

本文件對應 Native Client PR #6 候選 SHA `284046e4d6102b8cae5667aa1807c3cd42bef6f3`。本輪是內測 QA，不是正式發行。先分清兩個產品入口：

- **R8 Hub**：Python 服務，預設 8435，保存實際對話與工單。
- **Native Client 0.1.0 QA**：原生視窗包裝隔離 Hub，使用 19435 與獨立 QA 資料目錄。此版停用真實模型、外部搜尋及 Agent executor。

兩者不可混用。若目標是現在就使用已在 M1 啟動的 R7 Hub，直接開既有瀏覽器網址，不需要安裝 Native QA App。

## A. M1 立即試用現有 Hub

依目前部署回執，M1 的 Hub 在 `127.0.0.1:8435`，Magpie 在 `127.0.0.1:3425`。先在 M1 瀏覽器開：

- [MnemeDock Hub](http://127.0.0.1:8435/)

Login 碼只從當前 Hub 啟動終端取得。不要把 Login 貼到聊天、Issue 或截圖。不要執行廣泛的 `pkill -f hub.py`；停止服務只能用該部署目錄的啟動/停止入口，並先確認沒有待處理工作。

R7 本機回執記錄的部署位置為 `~/Desktop/MnemeDock-R7/deploy/mneme-host/`，基準 SHA `1a9c9e483c5f25191253af6a788a062e11919ba2`。129 項測試、HTTP smoke、Chromium mobile smoke、CSV download 與 diff check 在該回執中列為 PASS。這些是使用者提供的本機回執，尚未由本文件的作者重新執行。

## B. 安裝 Native macOS QA App

下載 PR #6 同 SHA 的 macOS artifact：

[GitHub Actions macOS App ZIP](https://github.com/juhjuhx/MnemeDock/actions/runs/52101790898/artifacts/17973337823)

1. 登入 GitHub，下載 artifact ZIP 並解壓外層。
2. 找到內層 `app.zip`，再次解壓，取得 `MnemeDock.app`。
3. 依 Builder 回執中的 SHA-256 JSON 核對內層檔案。不要只核對外層 Actions ZIP。
4. 將 `MnemeDock.app` 放到暫存測試位置，雙擊開啟。
5. 按「啟動隔離 Hub」。保持原生視窗開啟，使用畫面顯示的本次實例識別碼和 Login。
6. 完成配對頁、對話載入、草稿/工單建立與回讀、停止 Hub 測試。

此 App 使用隔離 QA Hub。它不會連到你現有的 8435 服務，也不會沿用 Magpie 3425。QA Hub 沒有真模型與 executor，請使用合成資料。不要將它當成正式日用客戶端。

若 macOS 阻擋開啟，先不要停用 Gatekeeper 或執行不明指令。這個包沒有 Developer ID 簽章與公證；可改從核對過的同一 SHA 原始碼在本機建置，或等待正式簽章版本。

## C. Android 手機現在應安裝什麼

### 日常連接 R8 Hub

目前推薦的手機日用方式是：

1. 安裝 Termux 與 Termux:Widget，兩者使用同一可信發行來源。
2. 開啟 Termux，依 [R8 手機連線手冊](R8.md) 執行一行安裝指令。
3. 核對腳本 SHA-256，輸入已核准的 SSH 帳號與私網主機指紋。
4. 輸入 `mneme` 或點 Termux:Widget 的 MnemeDock。
5. 手機瀏覽器開啟本機轉送的 `http://127.0.0.1:8435/`，輸入 Hub Login。

這是 SSH 隧道客戶端，**不會在手機安裝 MnemeDock Android APK**，也不會在手機跑模型。若沒有真實 Android 裝置或 SSH 權限，標記 NOT_EXECUTED，不要把模擬器成功寫成實機通過。

### Android Native QA APK

[GitHub Actions Android APK](https://github.com/juhjuhx/MnemeDock/actions/runs/52101853173/artifacts/17972513104)

這是 PR #6 內測簽章 APK，僅供隔離 QA。下載 artifact ZIP、解壓取得 APK，核對對應 JSON 的 SHA-256，再側載。安裝可能需要先移除舊的 `io.github.juhjuhx.mnemedock.internalqa` QA 版。不要安裝到承載重要資料的日用環境；目前未完成實體手機驗收。

## D. 其他平台 QA 產物

以下均為 PR #6 同 SHA 的內測產物，並非正式 Release：

| 平台 | Actions 產物 | 狀態 |
|---|---|---|
| Windows | [EXE](https://github.com/juhjuhx/MnemeDock/actions/runs/52101853173/artifacts/17973076918) | CI 安裝、啟動、移除測試；使用者本機尚未驗 |
| Linux | [DEB](https://github.com/juhjuhx/MnemeDock/actions/runs/52101853173/artifacts/17972948563) | CI 啟動與移除測試；使用者發行版尚未驗 |
| iOS | [Simulator ZIP](https://github.com/juhjuhx/MnemeDock/actions/runs/52101853173/artifacts/17973267114) | 僅 iOS Simulator，不能當一般 iPhone 安裝包 |

Artifacts 有保存期限，下載後請保留 SHA-256、來源 SHA 與回執。

## E. 版本和資料保護

- R7 本機 Hub、R8 Hub 候選、Native QA App 各有不同基準。不要覆蓋舊工作目錄或混用啟動捷徑。
- QA App 的資料目錄是 `~/Library/Application Support/MnemeDock-InternalQA`。正式 Hub 使用自己的 `DOCK_HOME` / `~/.mneme-dock`。不要互相複製正在使用中的 SQLite/WAL。
- 先停止寫入，再用 SQLite backup 或已驗證的匯出/匯入程序備份。
- 不要公開 8435、3425、SSH 或向量服務。遠端只走核對過主機指紋的私人 SSH。
- 未確認模型用量時不要用真模型測試；不要把任何免費額度描述為無限。

## F. 尚未完成的驗收

- M1 Native QA App 與真實 R7/R8 Hub 整合：未實作/未驗證；目前 QA App 使用隔離 Hub。
- macOS 原生附件選取：PR #6 獨立回審發現缺口，需修復後再驗。
- Android 實體裝置選檔、取消、背景恢復：NOT_EXECUTED。
- 真模型、Magpie 真實呼叫、OpenCode/Codex 真 Agent、跨裝置私人隧道：NOT_EXECUTED 或依 R7/R8 本機回執個別記錄。
- Developer ID、公證、Android 正式簽章、iOS 裝置簽章、Windows/Linux 正式散布：未完成。
- GitHub Releases：目前沒有正式 Release。

正式簽章、合併、商店上架與公開發行仍保持 HOLD，直到功能回審、真機驗收、授權審查及 Owner release gate 全部完成。
