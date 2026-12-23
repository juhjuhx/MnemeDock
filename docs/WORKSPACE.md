# MnemeDock · A770 工作台

這個版本適合單人使用。A770 是常開的電腦，顯卡不必負責推論。M1 和 Android 打開的都是 A770 上的同一個網頁。先在 A770 用 Chrome 聊一輪，成功後再設定遠端。

跨機換路徑、搬家及雲端選項見 [部署計畫](DEPLOYMENT.md)。現行驗收依 [主線狀態](MAINLINE.md)。

## 1. 在 A770 打開

安裝 Python 3.11 或更新版。解壓 [PR 測試版](https://github.com/juhjuhx/MnemeDock/archive/refs/heads/ptc/task/mobile-hub/r3.zip)，在目錄裡執行以下指令。無需安裝 Node、Docker 或前端套件。

|用途|Linux / Mac|Windows PowerShell|
|---|---|---|
|啟動瀏覽器|./mneme|.\mneme.cmd|
|設定主機或用戶端|./mneme --setup|.\mneme.cmd --setup|
|查一次狀態|./mneme --status|.\mneme.cmd --status|
|每三秒更新|./mneme --watch|.\mneme.cmd --watch|
|核對並執行工單|./mneme --work|.\mneme.cmd --work|
|舊版改用免費搜尋|./mneme --enable-search|.\mneme.cmd --enable-search|

沒有執行權限用 sh mneme。也可雙擊 Start.command 或 Start.cmd。設定保存在使用者目錄 .mneme-dock/profile.json，私人對話、企劃及工單在 orders.sqlite。先停舊服務再切版，遷移前備份整個私人目錄。工作台監控只顯示本機埠是否有人監聽、CLI 是否在 PATH 與帳本計數，不會碰模型額度。要看 A770 的狀態請在 A770 執行。

A770 第一次選 1。開 Magpie，確認一個真實模型 ID，例如已有的 group/chat。API base 預設 http://127.0.0.1:3425/v1，請依安裝版核對。模型只填一次即可。選沿用時，審查與施工預設也用這個 ID。執行器為 OpenCode，provider 為 magpie。若要用不同模型或 Codex 選 n。審查仍需先指定 repo 並啟用。若要從手機切模型，在候選欄填逗號分隔的 ID。輸入一次後不用每次分工。更換模型只影響當次聊天，不動 PR 審查和施工模型。閘道可依群組自行切換上游，確認群組內所有供應者都有權接收資料。

打開 http://127.0.0.1:8435/ ，把終端 Login 後的碼填入，按 Enter 或載入對話。這是單人工作台的暫時密碼，重啟後更新。瀏覽器不保存金鑰。手機登入時也用這個碼。鎖定會清空畫面，不能撤銷其他裝置。不要讓這個服務直接面向公網。

## 2. M1 與手機如何連回 A770

SSH 是用你的電腦帳號登入另一台電腦的加密連線。這裡只用它轉送一個埠。手機打開自己的 127.0.0.1:8435，SSH 把這條連線轉給 A770 的 127.0.0.1:8435。模型密鑰、GitHub CLI 和資料庫留在 A770。

1. 先用同一個可信 Wi-Fi。A770 上用 whoami 查帳號，CachyOS 用 ip -br addr，Windows 用 ipconfig 查區網 IPv4。外出時兩機使用已配置的私人 VPN，改用私網主機名或位址。勿在路由器轉發 22、3425 或 8435。
2. 需要的是 A770 的 SSH **伺服器**。CachyOS 用 systemctl status sshd，缺套件依 [ArchWiki](https://wiki.archlinux.org/title/OpenSSH) 安裝 openssh。確認防火牆僅允許自己的私網來源後，可用 sudo systemctl start sshd 暫時啟動，sudo systemctl stop sshd 停止。Windows 用系統管理員 PowerShell 的 Get-Service sshd。若不存在，依 [Microsoft 安裝說明](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse) 加入 OpenSSH Server，檢查防火牆範圍後 Start-Service sshd，停用用 Stop-Service sshd。啟用 SSH 也可能允許終端登入，不要分享帳密。
3. M1 或 Termux 用 ssh 使用者@主機位址 測試。第一次核對 A770 的 SSH host key 指紋。登入用 A770 帳號密碼或 SSH 金鑰，和 Login 碼分開。登入成功輸入 exit。若連線被拒，先查 sshd；逾時查網路與防火牆；Permission denied 查帳號或金鑰。
4. M1 解壓同一版，執行 ./mneme --setup 選 2，填 SSH 位置，以後 ./mneme 即可。若 M1 曾跑獨立主機，請先停止並保存資料，兩份資料庫不自動合併。
5. 臨時用任何 SSH 客戶端也行。以下 user@host 改成自己的 SSH 位置，保持終端開啟，然後在瀏覽器開 http://127.0.0.1:8435/ 。

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8435:127.0.0.1:8435 user@host
```

### Termux 一次設定

已安裝 Termux 和 Termux:Widget 的 Android 只需做一次。腳本固定到已知提交，以 SHA256 核對。若已有同名自訂檔先備份。設定 Android 預設瀏覽器為 Chrome。

```sh
pkg install openssh curl
mkdir -p ~/.shortcuts
curl -fL https://raw.githubusercontent.com/juhjuhx/MnemeDock/973cc7dc5ced06422ccb1e32311a8d580367bb09/MnemeDock.sh -o "$TMPDIR/mneme.sh" &&
echo "de56b72d8847e765af6994066f5a971e6f21df4b405457e6b27f5c7ce23890d7  $TMPDIR/mneme.sh" | sha256sum -c - &&
install -m 700 "$TMPDIR/mneme.sh" ~/.shortcuts/MnemeDock &&
ln -sf "$HOME/.shortcuts/MnemeDock" "$PREFIX/bin/mneme" &&
mneme
```

首次填 A770 的 user@host。之後輸入 mneme 或點 Widget 的 MnemeDock。這會建立或重用 SSH 隧道，再請 Android 打開預設瀏覽器。用 mneme --stop 中止隧道。換主機先停止，再 mneme --setup。Widget 清單不更新時按重新整理。若系統凍結 Termux、切換網路後斷線，重新執行。Chrome 可加入主畫面，但純網站捷徑無法啟動 Termux。沒有 APK、離線推論或背景常駐保證。

## 3. 實際工作

- 日常聊天可用最近對話、模型選單、串流、程式碼、勾選清單。鍵盤 Enter 傳送，Shift+Enter 換行。對話頁最多讀 100 輪。每次發問取同 API 及模型的最近內容，保留至多十輪共 36,000 字，較早內容取片段，非完整語意摘要。供應商不接受串流時在主機環境設定 DOCK_STREAM=0 再啟動。失聯不會自動改用其他模型。
- 查資料會預覽查詢詞，確認才送出。新安裝預設中文 Wikipedia、GitHub 倉庫、Hacker News 三路去重。可在同一 Python 環境額外安裝 [ddgs](https://pypi.org/project/ddgs/) 加入 Bing 和 DuckDuckGo，網路、引擎條款或限流可能限制結果。亦可改用支援 JSON 的本機 [SearXNG](https://docs.searxng.org/dev/search_api.html) 127.0.0.1:8080，或自備 Brave 金鑰。各來源失敗分開列。點附到輸入框後再傳送。不要用秘密作搜尋詞。
- 影片企劃以對話名稱作為專案名。開企劃本，填主題、片長與器材，按儲存，再帶入對話。模型的回答可加入企劃，修改後再存、下載 Markdown。不同裝置同時修改時後寫者會被要求先備份。沒有自動剪輯原片。
- 記憶頁只顯示結果，點帶入聊天才附上片段。填 SymHost recall.db 及 Mnemosyne FileDB 路徑可用詞法查詢。選配向量需在主機先準備 [Ollama](https://docs.ollama.com/api/embed) 的 nomic-embed-text，預設回環 11434。SymHost 讀最近 64 則訊息各前 800 字，按內容雜湊快取本機向量。Mnemosyne 讀取現有 [Qdrant](https://qdrant.tech/documentation/concepts/search/) 6333 指定集合的 text_vec，需相同模型與 768 維。對應原 indexer 的 text/file_id/chunk_index。未配置不自動建立全庫，沒有沿用 Palimpsest 的 384 維 pgvector 或 image_vec。兩個來源分組排序，不混用相似度。
- PR 與工單仍依 [主機接單說明](START-HERE.md)。只有被允許的 repo 可審查。工單需在隔離工作區人工確認。執行前會加入任務相關的本地指引，不假定自動取得或可呼叫其他平台的私人連接器。

## 4. 檢索與取捨

[SymHost](https://github.com/juhjuhx/SymHost/tree/56b63127db36fdff39b0e09b4ce0f96ec088c28d/palimpsest) 的 recall 與完整平台是不同元件。[Mnemosyne](https://github.com/juhjuhx/Mnemosyne-Hermes_second_brain_agent/blob/ddd79552fde8a1dbc25621dedb0ee8198e772ca6/src/scripts/indexer.py) 的向量 payload 僅保留檔案片段。這裡以唯讀 adapter 整合。沒有打包兩個上游、私有索引或未確認的 Duck 專案。

[DSH Free Search](https://github.com/DDDMUC/dsh-free-search) 是 DSH 的 provider，未確認有可直接供外部呼叫的穩定 REST 介面。採獨立多來源介面，未啟動 DSH 或複製插件。[Open WebUI](https://github.com/open-webui/open-webui) 與 [LibreChat](https://github.com/danny-avila/LibreChat) 可提供另一套前端，為避免雙份對話與工單身分維持單一 HTML、原生 JS、Python HTTP 和 SQLite。

[OpenCode Skills](https://opencode.ai/docs/skills/) 預設可探索專案 .opencode/skills。這裡新增工程交接、研究、回審、設計、影片五份自製規則。在其他 repo 的 Work 會直接加入對應提示。用 OPENCODE_CONFIG_CONTENT 請求 [compaction.auto](https://opencode.ai/docs/config/)；只作用於新啟動的 OpenCode 子程序，版本或共用背景服務可能忽略。核對實際 OpenCode 設定和 session，不宣稱變更全域配置。MCP 與使用者的 agents skills 仍由 OpenCode 自己管理。
