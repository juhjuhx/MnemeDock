# MnemeDock

MnemeDock 是單人自托管 AI 工作台。主機保存對話、企劃與工單；瀏覽器或原生測試客戶端連到同一個 Hub。模型閘道、Agent CLI 與 GitHub 權限由主機端明確設定。專案目前仍處於私人試用與內測階段。

> **目前版本狀態**
> - R8 Web/Hub：PR #1 的候選基線 `104757caa266d0d66f6473255d2b14a2b5ee9858`。
> - Native Client 0.1.0：PR #6 候選 `284046e4d6102b8cae5667aa1807c3cd42bef6f3`，五平台 QA 建置，不等於正式簽章或正式發行。
> - M1 的 R7 本機部署回執屬較早基線 `1a9c9e483c5f25191253af6a788a062e11919ba2`。不要把 R7 部署目錄直接當成 R8/Native Client。
> - GitHub Releases 目前沒有正式 Release。合併、正式簽章、商店上架與公開發行仍受 release hold 約束。

## 產品架構

```text
手機 / 桌面瀏覽器 / Native QA Client
                 │
          私人 SSH 隧道
                 │
        MnemeDock Hub (主機)
          ├── Web 工作台
          ├── SQLite 對話與工單
          ├── Magpie 模型閘道（選配）
          ├── GitHub 唯讀查詢（選配）
          └── OpenCode / Codex CLI 派工（人工批准）
```

- Hub 預設只綁定 loopback。遠端設備應透過已核對主機指紋的私人 SSH 隧道連線。
- SQLite 與附件保存在主機的私人資料目錄，資料目前為明文；請使用磁碟加密與帳戶權限保護。
- Magpie、搜尋、圖片生成、模型審查、向量索引與 Agent 執行均為獨立選配能力。未設定或未授權時不應假設可用。
- 不提供雲端同步、多主機 SQLite 同步或自動故障轉移。

## 快速開始：R8 Hub

需求：Python 3.11+、Git。此流程用於主機端，不是 Native QA App 的安裝流程。

```sh
git clone --single-branch -b ptc/task/mobile-hub/r3 https://github.com/juhjuhx/MnemeDock.git
cd MnemeDock
git rev-parse HEAD
python3 -m unittest -b
python3 smoke.py --http-only
./mneme
```

啟動後在主機本機瀏覽器開啟 [http://127.0.0.1:8435/](http://127.0.0.1:8435/)，使用啟動終端顯示的暫時 Login。若主機已有 MnemeDock，先依部署手冊盤點程序、備份資料與確認版本；不要再啟動第二個 Hub 搶占 8435。

Windows 使用 `mneme.cmd`。完整安裝、更新、回退與跨裝置連線請看：

- [R8 私人連線與專案查詢](docs/R8.md)
- [R7/R8 主機安裝與擴充](docs/INSTALL-R7.md)
- [日常使用與功能限制](docs/DAILY.md)
- [部署、備份與回退策略](docs/DEPLOYMENT.md)

## 手機連線

### Android：Termux + Termux:Widget

目前 R8 手機日用路徑是 Termux SSH 客戶端，不是 APK。安裝 Termux 與 Termux:Widget 時請使用同一可信來源。依 [R8 手機連線手冊](docs/R8.md) 安裝 Connect 腳本、核對 SHA-256，並輸入已核准的 SSH 帳號與私網主機。完成後輸入 `mneme` 或點 Widget，瀏覽器連到手機本機轉送的 8435。

- 這不會安裝 MnemeDock Android APK。
- 不要把 8435、3425、SSH 或向量服務暴露到公網。
- 更換主機前先停止舊隧道並鎖定舊頁面，避免把內容送錯主機。

### iOS

目前沒有可供日常使用的正式 iOS App。PR #6 的 iOS 產物是 Simulator QA 包，沒有裝置簽章與正式網路授權。請勿把它當成可安裝到一般 iPhone 的 IPA。

## Native Client 0.1.0：內測限定

PR #6 提供 macOS、Android、Windows、Linux 與 iOS Simulator 的建置入口。詳見 [Native Client QA 與安裝指引](docs/LOCAL-TRIAL.md) 及 [Native App 技術說明](docs/APP.md)。

**重要：目前 Native Client 是隔離 QA 外殼。** Mac 版本啟動的是獨立測試 Hub，資料放在 `~/Library/Application Support/MnemeDock-InternalQA`，使用不同連接埠與測試識別碼；測試設定刻意停用真實模型、外部搜尋與 Agent executor。它不會接管你目前 R7/R8 的 8435 Hub，也不會自動沿用 Magpie 3425。不要把 QA 測試資料當成正式資料。

Android APK 是內測簽章包，安裝前需卸載舊 QA 版；不能視為 Play Store 發行版。Windows、Linux 產物名稱帶 QA，僅驗證安裝、啟動與移除流程。iOS 只供 Simulator。

## 功能與限制

| 能力 | 狀態與邊界 |
|---|---|
| 對話、工單、企劃 | Hub 本機功能；依部署基線和測試回執驗收 |
| 研究搜尋 | 需啟用搜尋能力；只傳送明確查詢，不代表自動完成來源全文查證 |
| 附件 | 格式、大小及影像清理限制依版本文件；送出前自行遮蔽敏感資訊 |
| GitHub 專案查詢 | 選配唯讀查詢；不等於本機未推送狀態 |
| Agent 派工 | 需主機端 CLI、乾淨隔離工作區及人工批准；未知狀態先查證，不自動重送 |
| Native App | PR #6 QA 候選；真機、真模型與正式簽章仍有缺口 |
| 多模型路由 | Magpie 可作模型閘道；模型 ID、供應商權益、費用與限流依實際設定 |
| 記憶整合 | 需設定既有資料庫路徑；不代表已完整遷移上游服務 |

## 安全與資料

- 單人試用設計，不提供多租戶隔離。
- 對話、工單及附件可能以明文存於本機 SQLite/資料目錄。使用加密磁碟、限制 OS 帳戶存取，定期離線備份。
- 不提交 `profile.json`、`portal.json`、SQLite、登入碼、SSH 私鑰、API Key、模型 Cookie 或私人工作區資料。
- 不公開反向代理或直接開放 8435、3425、11434、6333。
- 模型審查會把選定的 PR 內容送給指定模型供應商；只有在 repo 資料可外送且按次確認時啟用。
- CLI 權限和費用由本機帳戶及 Provider 設定控制。MnemeDock 不保證「無限額度」或免費 fallback。

## 測試與交付狀態

測試數字必須綁定 SHA、環境與實際命令。歷史回執不能代替新版本測試。PR #6 的 CI/產物、R7/R8 本機回執、真機與正式發布狀態請看：

- [PR #1：R8 Hub / 跨裝置工作台](https://github.com/juhjuhx/MnemeDock/pull/1)
- [PR #6：Native Client QA](https://github.com/juhjuhx/MnemeDock/pull/6)
- [Issue #4：部署與驗收工單](https://github.com/juhjuhx/MnemeDock/issues/4)
- [Native Client Builder 回執](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8114309001)
- [GitHub Actions](https://github.com/juhjuhx/MnemeDock/actions)
- [GitHub Releases](https://github.com/juhjuhx/MnemeDock/releases)

## 授權

目前 Repo 使用 [LicenseRef-MITNC-1.0](LICENSE)。公開原始碼不代表可忽略授權排除條款。Native Client 的平台 SDK、WebView Runtime、安裝器及第三方元件另有各自條款；正式散布前須完成授權與簽章檢查。
