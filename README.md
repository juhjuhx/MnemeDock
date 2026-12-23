# MnemeDock

**[R8 手機一行安裝、桌面雙擊與主機面板](docs/R8.md)**

已有主機的裝置直接開瀏覽器。遠端 Windows 用 Connect.cmd，macOS 用 Connect.command。手機安裝一次後輸入 mneme。開啟「主機」查看工具與專案，或在聊天輸入「專案別名 進度」或「審查 專案別名 PR #7」。Orca 與模型審查都是選配。

**[R7 本機部署、跨裝置與更換 API / Agent](docs/INSTALL-R7.md)**

單人跨裝置 AI 工作台。用瀏覽器討論方案、查資料、整理影片企劃、審查 GitHub PR，核對工單後再交給本機 OpenCode。Python 3.11+、SQLite、原生 HTML/CSS/JS。日用服務只需標準庫。模型由自選 API 提供。

## 目前的驗收主線

[PR #1](https://github.com/juhjuhx/MnemeDock/pull/1) 是 R3 到 R8 的累積候選，沿用分支 `ptc/task/mobile-hub/r3`。分支名保留相容性。[工單 #3](https://github.com/juhjuhx/MnemeDock/issues/3) 保留開發基準。已整合 OpenCode 差異，實機部署另行驗收，尚未合併或發布。

|需要做什麼|入口|
|---|---|
|部署|請依上方 R7 部署手冊使用已驗收的提交，不重跑舊版 --handoff。|
|了解現行架構|[主線狀態、介面與驗收標準](docs/MAINLINE.md)|
|首次設定|[A770、M1、Termux 和 Widget](docs/WORKSPACE.md) · [下載候選 ZIP](https://github.com/juhjuhx/MnemeDock/archive/refs/heads/ptc/task/mobile-hub/r3.zip)|
|聊天與創作|[研究、附件、記憶、企劃和批准工單](docs/DAILY.md)|
|換機與雲端規劃|[雙 SSH、資料搬移與部署計畫](docs/DEPLOYMENT.md)|

A770 執行 `./mneme` 或 `.\mneme.cmd` 選 1，M1 選 2。已設定的手機用 `mneme`。主機第二個終端加 `--watch` 監控。慣用雙擊可用 Start.command 或 Start.cmd。更換版本先停止服務並備份私人資料。只供單人使用，請勿公開連接埠。

## 開發者啟動與驗收

在 macOS 或 Linux 終端執行。已有工作副本可直接進入目錄。

```sh
git clone -b ptc/task/mobile-hub/r3 https://github.com/juhjuhx/MnemeDock.git
cd MnemeDock
python3 -m unittest -b
python3 launch.py
```

開 http://127.0.0.1:8435/ ，輸入主機顯示的暫時登入碼。未設定任何來源也能測試草稿及工單。手機用 SSH 客戶端建立本機埠轉送，相當於下列指令。把 user@host 換成自己私網內的主機。瀏覽器請使用相同的 127.0.0.1 與連接埠。

```sh
ssh -N -L 127.0.0.1:8435:127.0.0.1:8435 user@host
```

只在可信任的單人主機執行。登入碼每次重開重置，SSH 中斷後請重連。聊天與工單持續以明文保存在 ~/.mneme-dock/orders.sqlite，沒有自動到期，請勿填入機密。鎖定只清空頁面，重啟主機程式才會撤銷登入碼。手機和電腦連同一服務，輸入同一對話名稱後按「載入對話」。畫面最多讀一百輪，發問會帶入最近十筆已回傳紀錄中的有效問答。相同請求 ID 不重複送出，重整分頁會失去待送 ID，遇到 UNKNOWN 請先查閘道紀錄。DOCK_HOME 可指定私人目錄。停止用 Ctrl+C，移除 SSH 轉送，原資料庫維持原狀。

## 按需啟用

設定環境變數後再啟動。請用私有的 shell 或密鑰管理器，勿提交金鑰或資料庫。

|變數|用途|
|---|---|
|RECALL_DB|已建立的 SymHost recall.db，例如 $HOME/.local/share/chat-recall/recall.db|
|MNEME_DB|現有 Mnemosyne FileDB 的實際 SQLite 路徑|
|MAGPIE_MODEL|本機閘道確實提供的模型 ID，啟用聊天即可能產生費用|
|MAGPIE_KEY|本機閘道要求的金鑰，僅在主機使用|
|DOCK_REPO|授權唯讀的單一 owner/repo，需要主機已登入 gh，建議使用只讀權杖|

裸啟動預設送到 http://127.0.0.1:3425/v1/chat/completions ，此位址是整合假設，請事先確認服務、模型、計費與外送政策。停用的能力不會自動切換其他供應商。基礎記憶搜尋採 SQL 子字串，最多各 12 筆，檔案片段受來源截斷限制，大庫可能慢。兩個索引全庫對登入者可見，只掛接適合在手機顯示的資料。PR 透過 gh 讀取 SHA、patch 和 checks，回傳前重讀版本。STALE 需重新查詢。缺失、截斷和未讀取區域必須由審查者另查。無自動送模型、無自動批准。

## 選用模型審查

只有在確定該 repo 可以交給所選供應商時，才在啟動前設定 `DOCK_ALLOW_REVIEW=yes`。在 PR 頁載入證據並確認送出。可替換端點時，請先確認授權的 API。主機再次讀取並比對畫面快照，送出後再次核對。只讀前 100 個檔案與 100 筆 checks，每檔 patch 最多 3,000 字元，整份證據 JSON 超過 64,000 字元會停止。結果只作參考。模型只看取得的片段，不會執行專案測試或留言。

## Orca 與 OpenCode

開啟 [Orca Mobile](https://orca.dev/docs/mobile) 配對同一主機。先用無機密的測試庫，在 Orca 內建立獨立 dock/ 開頭的分支工作區，確認已啟用 OpenCode，檢查 [CLI 文件](https://orca.dev/docs/cli/reference)。手機草稿須填完整 40 位小寫 SHA、owner/repo 和具體目標。相同內容回傳同一 ID。確認沙箱、工具權限、費用和工作目錄後，在該工作區的終端執行：

```sh
python3 /path/to/MnemeDock/hub.py --launch JOB_ID
```

核對終端輸出，輸入相同 ID 才會嘗試啟動。這是人工批准的單次 CLI 交接，沒有強制執行路徑或費用上限。禁止以自動批准或有生產憑證的帳號測試。啟動前寫入 UNKNOWN_EXTERNAL_STATE，失聯時查 orca agent list --json 與工作區，勿以改寫目標重送。LAUNCH_REPORTED 只表示收到可識別的啟動回覆。請在 Orca 核對真正工作階段、diff 和測試，用獨立審查者核對最新 SHA。不同工單不共用工作區。無自動 merge 或部署。

由操作者在 Orca 比對工作區和任務，取得 session UUID，再從使用同一 DOCK_HOME 的主機執行下列指令。首次綁定後只接受相同 UUID。每次執行只更新一次狀態，手機切換到工單按重新整理。WORKING 表示仍在工作，TURN_ENDED 只表示該回合結束，UNKNOWN_EXTERNAL_STATE 需要人工核查。

```sh
python3 /path/to/MnemeDock/hub.py --report JOB_ID SESSION_UUID
```

## 相容範圍與待驗收

- [SymHost messages](https://github.com/juhjuhx/SymHost/blob/56b63127db36fdff39b0e09b4ce0f96ec088c28d/palimpsest/chat-recall/recall.py) 與 [Mnemosyne files/chunks](https://github.com/juhjuhx/Mnemosyne-Hermes_second_brain_agent/blob/ddd79552fde8a1dbc25621dedb0ee8198e772ca6/src/scripts/indexer.py) 以資料表欄位整合。未收錄上游源碼、索引及個人紀錄。
- 這是獨立草稿帳本，未匯入既有 PTC ledger。正式切換前需核對原庫 schema、工單 ID、lease 和回執，再用副本驗證遷移。不可同時讓兩套帳本派同一項工作。
- 本機單元測試採合成資料及替身。在隔離環境保留 3425、8435 兩個空閒埠，執行 `python3 smoke.py --http-only` 測登入、重送、續聊和工單。另裝 Playwright 與 Chromium 後可執行 `python3 smoke.py` 測手機版面。
- 尚待驗收真機、真模型、實際 PR 和 Orca 回執。全庫索引需手動建立，生圖需另設 API，沒有跨機自動接手。

## 授權

[MIT + NO CLAUDE License (MITNC-1.0)](LICENSE) · LicenseRef-MITNC-1.0 · [條文來源](https://github.com/the-shop/mitnc)。原始碼公開，適用第 2 節的排除條款。

## 歷史規格與進階 CLI

[PR #1](https://github.com/juhjuhx/MnemeDock/pull/1) · [R3 歷史指令，已停用](docs/ptc/START.md) · [計畫與接口](docs/ptc/PLAN.md) · [調查與比較](docs/ptc/RESEARCH.md) · [T00–T11](docs/ptc/queue.json)

聊天使用 MAGPIE_MODEL。模型審查現在另需 MAGPIE_REVIEW_MODEL 和 DOCK_ALLOW_REVIEW=yes，未設時不再沿用聊天模型。直連施工使用 MAGPIE_BUILD_MODEL。這三個設定都填閘道模型 ID，例如已存在的 group/chat、group/review、group/build。群組成員須另在 Magpie 核對，頁面只顯示設定。直連模式需已配置 OpenCode 的 magpie provider，使用主機隔離帳號，在獨立 dock/ 分支執行以下指令，與 --launch 二選一。

```sh
python3 /path/to/MnemeDock/hub.py --direct JOB_ID
```

執行前人工確認 ID。直連最多等待 1800 秒。逾時或非零要先檢查工作區和背景 session，禁止重送。直連不適用 --report。程式沒有提供 OS 沙箱或硬性費用上限。不要在持有私人資料或生產憑證的帳號上跑不可信任工單。
