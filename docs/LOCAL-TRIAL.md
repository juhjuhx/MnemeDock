# 本機試用與安裝

本頁更新 [文件 PR #7](https://github.com/juhjuhx/MnemeDock/pull/7) 的試用步驟。依來源 SHA 辨認 0.1.0 內測包。沒有商店版。

## Mac 選擇模式

| 目的 | 操作 | 資料及停止方式 |
|---|---|---|
| 連回已批准的 R7 或 R8 | 在 P0 Mac 按「連線既有 Hub」。比對版本與 PID，輸入核准的 PID，按「使用既有 Hub」。在網頁輸入主機目前的 Login，再按「載入對話」。 | 直接使用原主機的資料和權限。按「斷線／配對」只離開本頁。 |
| 測試新版功能 | 在配對首頁按「啟動隔離 Hub」，輸入本次識別碼，再用隔離 Login。 | 19435，資料在 ~/Library/Application Support/MnemeDock-InternalQA。僅用合成資料。由啟動它的同版 App 停止。 |
| 沿用瀏覽器 | 打開 [本機工作台](http://127.0.0.1:8435/) | 原主機與資料保留。 |

在可信終端執行以下命令。確認只有自己的指定程序監聽 loopback。PID 會改變，勿照抄他人的識別碼。

```sh
lsof -nP -iTCP:8435 -sTCP:LISTEN
```

本機選已核准的 Python 主機。另一台 Mac 先確認本機 8435 空閒，僅可在已有授權及核對指紋後，由終端指定私網 SSH 別名。不要把密碼或私鑰放進 App。

```sh
ssh -N -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ExitOnForwardFailure=yes -L 127.0.0.1:8435:127.0.0.1:8435 ALIAS
```

比對該 ssh 程序的 PID。斷線後在該終端按 Ctrl+C 關自己的轉送。勿在已有 8435 主機的 Mac 上啟用這條轉送。禁止公網入口。R7/R8 固定 Host 和 Origin，不能任意改埠。App 不接收任意 URL，不處理 SSH 登入。

P0 核對首頁內容與 1a9c9e48 或 104757ca 的指紋，顯示的是已知頁面契約。這些主機沒有 App 1 的實例識別 API。PID 與公開雜湊無法單獨證明遠端身分，信任來自受控本機或外部已驗證的 SSH 連線。每次 API 前重查首頁，拒絕轉址、登入失敗及不符版本。中斷後請重新配對，先讀回狀態，勿直接重送。登入前不讀私人資料。既有 Hub 保留自己的 topic 歷史、最近 30 單及批准規則，沒有取得 QA 新版的對話 ID 或重送保護。未授權模型或執行器時不要按傳送、批准或派工。

## 如何選擇安裝包

- P0 在乾淨的本分支執行 `python3 app/build.py macos`。從 dist 選與 `git rev-parse HEAD` 相同來源的 app.zip，核對同名 JSON 的 source、size、sha256。用 `ditto -xk 安裝檔.zip 新空目錄` 解開，執行 `codesign --verify --deep --strict 新空目錄/MnemeDock.app`。複製到 ~/Applications 下的新檔名，以 `open` 開啟。未公證，阻擋時不繞過系統保護。
- [284046e4 歷史 Mac QA 包](https://github.com/juhjuhx/MnemeDock/actions/runs/52101790898/artifacts/17973337823) 僅供重現。外層解壓後內層 SHA256 應為 d9752163c0f1a0aed0f72b058beb4693273d623853d1c8cbc7048d1dda8c6ff1。沒有既有主機模式和原生選檔。7e6c4263 已補選檔，仍僅支援隔離 Hub。
- [本分支 Actions](https://github.com/juhjuhx/MnemeDock/actions/workflows/client.yml?query=branch%3Acodex%2Fp0-host) 需核對 commit 和 manifest，過期後依 [平台表](APP.md) 重建。同一時間只啟用一個 QA Host。回退時離開既有主機或先停止隔離主機，換回原包，保留資料目錄。
- Android、Windows、Linux 和 iOS Simulator 原生包仍限 QA。Android 對既有 104757ca 可採已授權私網隧道及瀏覽器。僅在可信 Termux 使用相容舊契約的 [固定版 Connect.command](https://raw.githubusercontent.com/juhjuhx/MnemeDock/104757caa266d0d66f6473255d2b14a2b5ee9858/Connect.command)，先以 sha256sum 核對 f1723a18039b9e38b2c66ebc0ac6915d70a14dee16c734e957b012d77aa73fd2，再執行 bash Connect.command --install，首次核對 SSH 指紋。同來源 Termux:Widget 可選 MnemeDock。新分支 Connect 需要 /mneme-version，不能混用。
- 只在受控私網轉送 Hub，勿轉送 Magpie。不得分享登入碼、私庫、資料庫或設定。個資匯出不含全部派工，備份應使用 SQLite backup API。
