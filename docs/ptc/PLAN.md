# MnemeDock 輕量工作台工程計畫 · R3

[PR #1](https://github.com/juhjuhx/MnemeDock/pull/1) ｜ [實作指令](START.md) ｜ [技術調查](RESEARCH.md) ｜ [工單](queue.json)

## 產品驗收情境

在手機問一個雜務問題，隔天從電腦接著聊。使用者指定 repo 與 PR，看到基準、實際覆蓋和缺漏後，自選把差異交給另一模型。從問題或 PR 建草稿，編輯範圍，預覽會傳出的實際內容。只批准一個指定工作區內的本機 patch。手機斷網不殺任務，回來可以看狀態、diff、測試與未驗證事項。交給另一個審查者核對當前 head。沒有使用者授權不寫 GitHub、不合併。

## 部署邊界

```mermaid
flowchart TD
    P[手機/桌面] -->|SSH 本機轉送 8435| H[MnemeDock]
    H --> D[(私人 SQLite)]
    H -->|僅讀| M[SymHost / Mnemosyne]
    H -->|唯讀 gh| G[GitHub PR]
    H -->|聊天或獲准的差異| R[Magpie 3425]
    H -->|草稿| D
    A[主機批准或未來單次授權] --> W[單一執行器]
    D -->|核對後領取| W
    W --> O[OpenCode]
    W -.選配.-> C[Orca]
    C --> O
    O --> R
    O --> B[隔離工作區]
    B -->|回執與待審 patch| D
```

實線包含目標設計。此 PR 已有問題轉草稿、PR head 轉草稿、三種模型設定、主機手動執行與 SQLite 狀態。自動領單、手機批准、diff 回傳和獨立驗收待實作。Orca 與直連二選一。主機 A 持有帳本，B 只在後續選配遠端閘道或 runner，不同步活的 SQLite 檔，不開兩個排程器。

|層|現況與演進|
|---|---|
|介面|繁中原生 HTML/CSS/JS。保留免建置。手機底部輸入、對話清單、工作抽屜、鍵盤焦點、長 diff 換行。避免把憑證、私人回覆寫入瀏覽器持久快取。|
|服務|Python 3.11+ 標準庫。保留固定 Host、Origin、暫時碼與 loopback。開發期只走 SSH。需要多人部署時重新設計身分和權限，不能直接公開目前的 HTTPServer。|
|資料|現有 orders.sqlite 的 jobs、turns 不破壞，新增 migrations、grants、events、attempts、artifacts。BEGIN IMMEDIATE 內核銷授權、占用工作區、寫 intent，提交後才呼叫外部。外部等待不占交易。|
|記憶|兩個來源唯讀，分開顯示來源及片段。預設零自動注入，使用者逐段勾選，能取消、預覽、刪除本輪附件。第一版沿用子字串，量測後才決定 FTS5。|
|模型|主機上 Magpie 單一閘道。Chat Completions 給聊天與審查。OpenCode 使用已配置的 magpie provider。模型 ID 由主機決定，瀏覽器不得傳 base URL、密鑰、shell、路徑或任意 provider。|
|執行|隔離帳號、專案限定工作區與受控工具。git worktree 方便分支管理，無法阻止讀 HOME 或其他工作樹。未證明隔離前，只准人工監看且用合成 repo。|
|驗證|GitHub 僅讀。用真實 runner 或本機測試程序產生回執，模型文字不當作退出碼。獨立 reviewer 驗新 head。|

## 接口與狀態

沿用 POST /api 的 op，R3 已有 topics、history、ask、memory、review、assess、draft、jobs、routes。routes 只回設定，舊 chat 是無歷史相容端點，必須一起套用資料政策。規劃新增以下操作，不得建立通用命令執行端點。

|操作|輸入與回傳規格|
|---|---|
|preview|job_id、revision → repo、base、允許路徑、worker、model、成本上限、到期時間、完整 prompt 預覽及 digest。預覽與核准使用同一份正規化 UTF-8 JSON。|
|approve|job_id、digest、一次性 challenge、獨立操作憑證。只能縮小主機核發的 grant。驗證 session、到期、撤銷、資料等級與 nonce，重播只回原狀態。|
|events|job_id、after_seq → 只回本工單已遮蔽事件、next_seq。前景輪詢 2 秒，退避至 30 秒，背景停止。|
|cancel|job_id、revision → 標記不再派送，停止未開始的工作。已啟動須有終止證據，否則維持 UNKNOWN。|
|artifact|job_id、artifact_id → 只讀本工單允許的 patch 或測試摘要，限制大小並拒絕 symlink、越界與猜路徑。|

WorkOrder 固定 repo、base、branch、revision、scope、worker、route、budget、expires、input_digest。相同鍵異文拒絕，模型或目標改變重批。DRAFT → VALIDATED → AUTHORIZED → LEASED → INTENT → RUNNING → VERIFYING → REVIEW_PENDING。只有獨立審查可 ACCEPT，審查者拒絕後開新 revision。失聯、外部程序非零且有可能寫檔、發送後沒拿到 ID 時一律 UNKNOWN_EXTERNAL_STATE，先核對 session、工作樹與帳本，不自動重送。R2 的 LAUNCH_REPORTED 和 TURN_ENDED 都不等於驗收。

回執包含 revision、lease、base、worker_run_id、起訖時間、目前 head、patch SHA256、觸及路徑、每個 argv/exit/duration、CI URL 或 null、usage 或 null、未測項與回復方式。未提交修改以 patch digest 綁定，含新增檔，不能只看 HEAD。私有證據留在工作區外，公開催交只放必要摘要。

## 上線與回退

1. 先在臨時 DOCK_HOME、合成測試庫驗證。記錄 Python、gh、OpenCode、Magpie 版本與本機權限。查不到填 UNKNOWN。沿用既有設定，不掃其他家目錄。
2. 停寫後用 SQLite backup API 備份，副本執行遷移和回復演練，核對舊工單 ID、對話筆數及 integrity_check。既有外部 PTC ledger 禁止雙寫。
3. 單機先測一則無敏感訊息、一個公開 PR、一個 docs patch，再測手機掉線、切後台和重新登入。每次記錄首字時間、總延遲、實際模型、token、失敗原因。七天內依成功工單成本選方案，未知費用不能算免費。
4. 停用批准，等待或核對在途作業，停止本程序及轉送。保留 patch、回執與原帳本，切回前版程式及相容副本，未對帳前不得恢復派工。不要回滾共用 Magpie 設定、刪工作樹或安裝系統服務。

資源驗收以同主機、相同合成資料、相同模型與相同工作量量測。記錄版本、冷啟動時間、閒置五分鐘 RSS/CPU、20 輪聊天與一次 patch 的峰值及 p50/p95。增量成本分開列出主程序、代理子程序、閘道和可選桌面工具。沒有現場測量前只比較依賴與程序數。
