# MnemeDock

自用的手機工作台，Python 3.11+，執行服務只用標準庫。無 Docker、無自動索引、無新排程。單人本機原型，請勿公開服務或共用帳號。

## 啟動與驗收

在 macOS 或 Linux 解壓後切到本目錄。執行：

```sh
python3 -m unittest -b
python3 hub.py
```

開 http://127.0.0.1:8435/ ，輸入主機顯示的暫時登入碼。未設定任何來源也能測試草稿及工單。手機用 SSH 客戶端建立本機埠轉送，相當於下列指令。把 user@host 換成自己私網內的主機。瀏覽器請使用相同的 127.0.0.1 與連接埠。

```sh
ssh -N -L 127.0.0.1:8435:127.0.0.1:8435 user@host
```

只在可信任的單人主機執行。登入碼每次重開重置，SSH 中斷後請重連。聊天保留最近十輪在分頁記憶體，重新載入會清空。工單保存在 ~/.mneme-dock/orders.sqlite，含明文目標，請勿填入機密。DOCK_HOME 可指定私人目錄。停止用 Ctrl+C，移除 SSH 轉送，原資料庫維持原狀。

## 按需啟用

設定環境變數後再啟動。請用私有的 shell 或密鑰管理器，勿提交金鑰或資料庫。

|變數|用途|
|---|---|
|RECALL_DB|已建立的 SymHost recall.db，例如 $HOME/.local/share/chat-recall/recall.db|
|MNEME_DB|現有 Mnemosyne FileDB 的實際 SQLite 路徑|
|MAGPIE_MODEL|本機閘道確實提供的模型 ID，啟用聊天即可能產生費用|
|MAGPIE_KEY|本機閘道要求的金鑰，僅在主機使用|
|DOCK_REPO|授權唯讀的單一 owner/repo，需要主機已登入 gh，建議使用只讀權杖|

聊天只送到 http://127.0.0.1:3425/v1/chat/completions ，此位址是整合假設，請事先確認服務、模型、計費與外送政策。停用的能力不會自動切換其他供應商。記憶搜尋採 SQL 子字串，最多各 12 筆，檔案片段受來源截斷限制，大庫可能慢。兩個索引全庫對登入者可見，只掛接適合在手機顯示的資料。PR 透過 gh 讀取 SHA、patch 和 checks，回傳前重讀版本。STALE 需重新查詢。缺失、截斷和未讀取區域必須由審查者另查。無自動送模型、無自動批准。

## Orca 與 OpenCode

開啟 [Orca Mobile](https://orca.dev/docs/mobile) 配對同一主機。先用無機密的測試庫，在 Orca 內建立獨立 dock/ 開頭的分支工作區，確認已啟用 OpenCode，檢查 [CLI 文件](https://orca.dev/docs/cli/reference)。手機草稿須填完整 40 位小寫 SHA、owner/repo 和具體目標。相同內容回傳同一 ID。確認沙箱、工具權限、費用和工作目錄後，在該工作區的終端執行：

```sh
python3 /path/to/MnemeDock/hub.py --launch JOB_ID
```

核對終端輸出，輸入相同 ID 才會嘗試啟動。這是人工批准的單次 CLI 交接，沒有強制執行路徑或費用上限。禁止以自動批准或有生產憑證的帳號測試。啟動前寫入 UNKNOWN_EXTERNAL_STATE，失聯時查 orca agent list --json 與工作區，勿以改寫目標重送。LAUNCH_REPORTED 只表示收到可識別的啟動回覆。請在 Orca 核對真正工作階段、diff 和測試，用獨立審查者核對最新 SHA。不同工單不共用工作區。無自動 merge 或部署。

## 相容範圍與待驗收

- [SymHost messages](https://github.com/juhjuhx/SymHost/blob/56b63127db36fdff39b0e09b4ce0f96ec088c28d/palimpsest/chat-recall/recall.py) 與 [Mnemosyne files/chunks](https://github.com/juhjuhx/Mnemosyne-Hermes_second_brain_agent/blob/ddd79552fde8a1dbc25621dedb0ee8198e772ca6/src/scripts/indexer.py) 以資料表欄位整合。未收錄上游源碼、索引及個人紀錄。
- 這是獨立草稿帳本，未匯入既有 PTC ledger。正式切換前需核對原庫 schema、工單 ID、lease 和回執，再用副本驗證遷移。不可同時讓兩套帳本派同一項工作。
- 本機單元測試採合成資料及替身。可選 smoke.py 需要 Playwright、Chromium 與空閒的 3425、8435 埠，請在隔離環境跑，避免與正式服務衝突。
- 尚待驗收真機、真模型、實際 PR 和 Orca 回執。無自動語意檢索、跨機排程、網路搜尋、生圖、完整 PTC 授權或獨立回審。

## 授權

[MIT + NO CLAUDE License (MITNC-1.0)](LICENSE) · LicenseRef-MITNC-1.0 · [條文來源](https://github.com/the-shop/mitnc)。原始碼公開，適用第 2 節的排除條款。
