# R7 本機部署與擴充

從部署工單取得完整 SHA。以新的固定目錄部署，保留先前版本和 OpenCode 的 accept 工作區，禁止在原工作區再套差異。此版本已包含 R7 修正。先核對 git rev-parse HEAD，再用隔離資料執行 python3 -m unittest -b 與 python3 smoke.py --http-only。HTTP 替身使用動態模型埠及固定 8435，若被占用應查明服務，不可終止他人程序。Windows 改用 py -3 -X utf8。

## 交由本機 OpenCode 執行

A770 安裝 Python 3.11+、Git、目前使用的 Magpie、OpenCode CLI。允許其他裝置連入時才需要 OpenSSH Server。先查現有安裝及服務狀態。GitHub PR 功能另需 gh 和已授權的帳號，向量功能才需 Ollama 或既有 Qdrant。不要重裝現有服務或改全域模型。CLI 能用的帳戶和 Web 聊天 API 各自確認。不要以 CLI 登入成功推定 API 可用。

主機已有 ~/.mneme-dock/profile.json 時用 --reuse。第一次用本機 3425 的相容閘道，先以 opencode models magpie 找出已有的路由，去掉第一段 magpie/。以下 group/chat 只是範例。選同一組路由省去手動分工。只有既有設定確實指向私用主機且服務無需額外密鑰，才直接採用。若需密鑰或 URL 不同，改用 ./mneme --setup 設定後 --reuse。密鑰由使用者在本機輸入。不要把金鑰交給代理或貼到聊天。

```sh
# Linux，以下兩條 provision 指令擇一
mkdir -p "$HOME/.local/bin"
python3 provision.py --reuse --shortcuts "$HOME/.local/bin"
python3 provision.py --host-model group/chat --shortcuts "$HOME/.local/bin"
# 主機啟動，若該資料夾已在 PATH，可直接輸入 mneme
"$HOME/.local/bin/mneme"
```

Windows 在固定 checkout 用 PowerShell 執行 `py -3 -X utf8 provision.py --host-model group/chat --shortcuts ([Environment]::GetFolderPath('Desktop'))`。已有設定改成 --reuse。桌面雙擊 MnemeDock.cmd。

M1 客戶端安裝 Python 3.11+ 和 OpenSSH client，在同版目錄用 `python3 provision.py --client desk@a770`，改為實際私網 SSH 帳號和主機。雙擊桌面 MnemeDock.command 後，終端要保持開啟。若不想安裝 Python，僅用[SSH 隧道](WORKSPACE.md)與瀏覽器即可。手機按 WORKSPACE.md 設定 Termux 和 Widget，SSH 僅在私人網路使用。跨網時先接通私人 VPN。只開 http://127.0.0.1:8435/ ，輸入主機 Login，勿記錄或公開。

安裝工具只建立使用者設定及啟動捷徑，不啟動服務或安裝套件。預設不改已存在的不同內容。若捷徑衝突，檢查設定是否已建立，先用另一個空目錄產生新捷徑，確認後切換。捷徑會指向原始 checkout，不能搬動。服務前景執行，關閉會中斷。切換前先停寫、備份整個私人目錄，回退時停止本輪程序，保留新資料，再回原捷徑與相符的資料副本。

## 未來如何換元件

|需求|接入點|核對|
|---|---|---|
|換同一群組內的模型|在 Magpie 調整已核准的上游，群組 ID 不變|同群組歷史可能送往新上游，確認資料權限後開新對話|
|換 API|停服務，備份 profile.json，在啟動目錄用 ./mneme --setup 或 Setup.cmd 重設 API base、模型及是否詢問金鑰|需相容 /chat/completions，HTTPS 或本機 127.0.0.1，遇串流不相容可設 DOCK_STREAM=0；記得保留記憶路徑|
|換審查模型|Setup 選不沿用，指定 DOCK_REPO 與審查模型，允許後仍需按次確認|gh 可讀且模型有權接收該程式碼，先核對版本和差異|
|施工換 OpenCode 或 Codex|Setup 選不沿用，重建新工單。OpenCode 的 provider、模型在 CLI 另設|--handoff 是開發接手限定，不作日常入口。Orca 僅為可選 CLI|
|新 Agent 或特殊 API|新增明確 adapter，修改 launch.py 選項、hub.command 和 hub.launch，特殊 API 可由相容閘道轉接|先以假 CLI 驗證模型 ID、參數白名單、工單綁定、權限、超時、取消、重送和回執；禁止瀏覽器傳任意 shell|
|新增工具|OpenCode 的專案 skills 或 MCP，見 [官方文件](https://opencode.ai/docs/mcp-servers/)|只載入必要權限。內建指引設 DOCK_MCP=yes，允許代理公開搜尋再加 DOCK_MCP_SEARCH=yes。此路徑與聊天搜尋分開|

驗收需記錄各端 PASS、BLOCKED 或 NOT_EXECUTED。檢查模型、SSH、服務及權限時不要輸出金鑰、私人位址、登入碼、舊對話或用戶檔案。付費、生產寫入、雲端、公開埠、自動啟動和遞迴派工均未開放。
