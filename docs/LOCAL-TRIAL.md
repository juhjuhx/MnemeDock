# 本機試用與安裝 · v0.5.1-r09.2 Internal QA

**日用入口**　開啟 MnemeDock，等待工作台自動載入。最新內測套件與雜湊在 [v0.5.1-r09.2 發行頁](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2)，詳見 [日用與故障復原](QR4.md)。

[Android 同網掃碼直連](手機掃碼.md) 使用獨立的受限 TLS 入口，無需 SSH。

## 以下保留前版及進階資料

QR 4 內測 · [驗收與回退](QR4.md) · [收件匣操作](WORKFLOW_E2E.md) · [權限](SECURITY.md) · [限制](KNOWN_ISSUES.md) · [研究](RESEARCH.md)

本頁保留前版與隔離排查資料。v0.5.1-r09.2 是內測預發行，不是商店版。請以最新 release manifest 和 SHA256SUMS 確認實際資產，避免使用過期 Actions 直連。

## Mac 選擇模式

| 目的 | 操作 | 資料及停止方式 |
|---|---|---|
| 連回已批准的 R7 或 R8 | 在 QR 2 Mac 按「連線既有 Hub」。核對本機部署位置與版本，按「使用既有 Hub」。在網頁輸入主機目前的 Login，再按「載入對話」。 | 直接使用原主機的資料和權限。按「斷線／配對」只離開本頁。 |
| 測試新版功能 | 在配對首頁按「啟動隔離 Hub」，輸入本次識別碼，再用隔離 Login。 | 19435，資料在 ~/Library/Application Support/MnemeDock-InternalQA。僅用合成資料。由啟動它的同版 App 停止。 |
| 沿用瀏覽器 | 打開 [本機工作台](http://127.0.0.1:8435/) | 原主機與資料保留。 |

以下為進階排查用指令。日常配對不需要手動查詢或輸入 PID。

```sh
lsof -nP -iTCP:8435 -sTCP:LISTEN
```

### Mac P0.2 既有 Hub 限制

只支援同帳號、同機 127.0.0.1 的指定部署。請在可信終端核對以下資料與 App 核准視窗，任何一項不符就取消，不輸入 Login。

- Native Client 會在本機比對預期 Hub 入口及可觀察到的程序資訊。使用者不需手動輸入 PID 或把完整程序清單貼到文件。若程序、版本或畫面驗證不一致，取消登入並依發行包內的診斷提示排查。不要公開本機程序資料。
- 原始碼與首頁須匹配 1a9c9e48 或 104757ca 的同一版本。Mac 以系統程序資訊、啟動前的模組檔案指紋、首頁和未登入 API 拒絕行為做相容檢查。模組清單與順序見 app/local_host.py。每次請求由短命程序以管道收送，核對已建立的 TCP 兩端、持有程序及回應後的身分。沒有新服務或資料庫。登入後另檢查 models 回應格式。
- 信任前提是本機帳號、部署目錄、Python 環境與啟動流程受控。舊版缺少版本握手，無法驗證已載入記憶體的程式、啟動環境注入或已失陷的同帳號。若無法確認上述前提，請勿登入。原生既有 Hub 模式拒絕所有外部 SSH 監聽，未實作遠端目的地或協商金鑰的證明。19435 合成模式與外部瀏覽器不提供此本機檢查。
- 中斷後先斷線、重新核准及讀回，勿直接重送。舊版保留 topic 歷史、最近 30 單與原有批准規則。試用時只載入指定對話，選取合成文字檔後移除，下載合成企劃並在本機核對。不要按傳送、派工或批准，不提供截圖、登入碼或對話內容。

## 如何選擇安裝包

- P0 在乾淨的本分支執行 `python3 app/build.py macos`。從 dist 選與 `git rev-parse HEAD` 相同來源的 app.zip，核對同名 JSON 的 source、size、sha256。用 `ditto -xk 安裝檔.zip 新空目錄` 解開，執行 `codesign --verify --deep --strict 新空目錄/MnemeDock.app`。複製到 ~/Applications 下的新檔名，以 `open` 開啟。未公證，阻擋時不繞過系統保護。
- [284046e4 歷史 Mac QA 包](https://github.com/juhjuhx/MnemeDock/actions/runs/52101790898/artifacts/17973337823) 僅供重現。外層解壓後內層 SHA256 應為 d9752163c0f1a0aed0f72b058beb4693273d623853d1c8cbc7048d1dda8c6ff1。沒有既有主機模式和原生選檔。7e6c4263 已補選檔，仍僅支援隔離 Hub。
- [R09.2 Native Client Actions](https://github.com/juhjuhx/MnemeDock/actions/workflows/client.yml?query=branch%3Acodex%2Fr09-final) 只代表同一 SHA 的 runner 驗收。發行套件請用 release 資產的 manifest 和雜湊核對。同一時間只啟用一個隔離 QA Host。回退時離開既有主機或先停止隔離主機，換回原包，保留資料目錄。
- Android 日用請用[同網掃碼](手機掃碼.md)。Windows、Linux 和 iOS Simulator 原生包仍限 QA。
- 只在受控私網轉送 Hub，勿轉送 Magpie。不得分享登入碼、私庫、資料庫或設定。個資匯出不含全部派工，備份應使用 SQLite backup API。
