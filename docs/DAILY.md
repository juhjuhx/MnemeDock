# MnemeDock · M1 與手機日用入口

## 現行版與隔離版

目前正式 Hub 是 104757c，仍使用原桌面入口和資料。新版未部署。現行版在線請使用「開啟現行版.command」，它只在 8435 首頁內容吻合時開頁，不能啟動或停止服務。原桌面 MnemeDock.command 保留作舊版冷啟動。舊版沒有新版管理介面，若本人要停舊版，先核對沒有工作或待批准，在當初啟動 Hub 的終端按 Ctrl+C。不要關 Magpie。

「隔離驗收.command」使用 127.0.0.1:18435 與 ~/.mneme-dock-preview，合成資料、唯讀、無模型。主機視窗保持開啟，瀏覽器輸入該視窗 Login，點「載入對話」，從最近對話選擇短 ID，再從工單查看結果。再次點入口只開頁，登入碼仍在第一次的視窗。用「停止隔離版.command」或在隔離視窗按 Ctrl+C。這份資料不會同步到正式主機。

## 正式切換需本人批准

1. 在已核准維護時段確認沒有執行中、未知或待批准的工作，保留原桌面入口和舊版目錄。既有備份只代表當時狀態。停止舊版後對最新 orders.sqlite 再用 SQLite backup API 備份到本人私有目錄，另以空目錄還原並 quick_check、比對 turns/jobs/gates/timeline。設定、密鑰與工程包分離。切勿覆蓋使用中的庫，個人資料匯出不含完整派工。
2. 在固定新目錄解開候選，確認 REVISION、SHA256SUMS、Python 3.11+，並確認原 8435 已空出。確認 DOCK_HOME 指向本人預期的資料目錄。若舊版沒有 records 而預期有資料，先對帳，不搬空庫。用既有 provision.py --reuse --shortcuts 指定一個新建空資料夾，檢查新產生的 MnemeDock.command；保留舊入口備份，核准後才移換桌面捷徑。避免不同版本共寫同一目錄。啟動會撤回未完成的單次批准。
3. 新版用 ./mneme 或新桌面入口。啟動後再次雙擊只開同一頁，資料目錄、版本不符或陌生服務占埠時拒絕。./mneme --status 查啟動器、Hub、Magpie 清單，不能據此認定模型已回覆。./mneme --stop 只讓相同版本及資料目錄的 Hub 自行停止，不關 Magpie。主機 Login 每次重啟更新，不保存於手機捷徑。
4. 回退先停新版並保存最新資料快照，以隔離副本驗證舊程式相容性，再使用原版目錄和原入口。切換後有新紀錄不得直接覆回舊快照。若需舊資料，先把快照還原到另一個空目錄另行核對。

## 手機第一次配對

只在新 Hub 已正式啟動、私網 SSH 已核准、M1 主機指紋能從可信來源核對後操作。不要把 8435、3425 或 SSH 對公網開放。手機只轉送 8435。手機不裝代理，不複製模型金鑰。

用可信方式將同一包「雙端配對.zip」放在 Android 下載目錄。核對外包 SHA-256 後用 Termux 及同來源的 Termux:Widget。在 Termux 第一次授予下載資料夾讀取權，安裝所需工具並在新的目錄解壓。

```bash
termux-setup-storage
pkg install openssh curl unzip coreutils
d=$(mktemp -d) && cd "$d" &&
unzip "$HOME/storage/downloads/雙端配對.zip" &&
sha256sum -c SHA256SUMS &&
bash Connect.command --install
```

首次輸入核准的 SSH 帳號@私網主機，逐字比對指紋，不相符立即中止。SSH 驗證與網頁 Login 是兩項不同的驗證。成功後在 Android 桌面新增 Termux:Widget，選 MnemeDock。日後點它或輸入 mneme，重用自己的隧道，斷線時重點。若隧道卡住先 mneme --stop 再 mneme，換目的地先關舊網頁及隧道，再 mneme --setup。停止只關自己的 SSH control socket。若版本不符，停止並取同一版配對包，不要從舊分支下載。

## 另一台電腦

同一包解壓後保留 REVISION 在旁邊。Mac/Linux 執行 shasum -a 256 -c SHA256SUMS 或 sha256sum -c SHA256SUMS，然後 bash Connect.command。停止用 bash Connect.command --stop。Windows 用 PowerShell Get-FileHash 核對 ZIP，解壓後雙擊 Connect.cmd，使用內建 OpenSSH Client，保留 SSH 視窗，結束時只關該視窗。電腦和手機分別用同一 M1 的 Login 選相同對話短 ID 和工單號，核對相同回執，不重按申請或另開。

## 真工單限制

先確認明確獲准的模型、用量、唯一 executor、唯讀權限與合成 repo。既有 --arm 是主機核對與批准流程，並不提供完整唯讀沙盒。無法確保唯讀、禁止模型切換或獨立觀測上游呼叫時，不執行真工單。禁止用合成回執代替真機驗收。

## 從一個問題到分鏡表

1. 聊天頁把對話命名為「耳機評測」。模式選研究，輸入「查這款耳機的規格與測量方式，列出不同來源互相矛盾之處」並填入型號。確認後主機會外送這句公開問題及可能的一個模型補查詞給所選搜尋服務，模型最多呼叫兩次。上限 300 字，不傳歷史給研究流程。若只想查指定字詞，按查資料。舊版搜尋關閉可用 --enable-search 啟動。展開來源看查詢詞、摘錄及網址。只比對摘要與編號範圍，須自行查全文和引文真實性。
2. 回到聊天，用附件加入逐字稿或參考照。文字限 TXT、SRT、MD、CSV、JSON 64 KB，問題加文字最多 16000 字。PNG、JPEG 限 2 MB，先清除定位資料，需支援 image_url 的模型。只重送文字上下文，過去圖片要再附。請確認模型有權讀取。未接 PDF、聲音或影片解碼。
3. 要求「規劃 90 秒評測，表格欄位用時碼、口白、A-roll、B-roll、收音。每列頭尾加 |，分隔列每欄至少三個減號」。按加入企劃、預覽分鏡、下載 CSV 或儲存企劃。舊稿可依版本取回，再儲存為新版。Markdown 匯出保留原稿。這是文字企劃，不會修改 Resolve 時間線。
4. 生圖獨立開關。在啟動服務的環境設定 DOCK_ALLOW_IMAGES=yes、DOCK_IMAGE_BASE（含 /v1）、DOCK_IMAGE_MODEL，必要時從私人密鑰管理工具注入 DOCK_IMAGE_KEY。只支援 /images/generations 回傳 PNG b64_json，最大 8 MB，沒有自動下載外部 URL。登入載入對話後可選生圖，另計用量。圖片可點開、下載。UNKNOWN 或網路逾時先重載查紀錄，再查供應方用量，不要直接重送。
5. 在記憶頁挑選命中片段，帶入聊天才會傳送。要擴到 SymHost 和 Mnemosyne 全庫，在 Setup 填資料庫路徑，準備本機 [Ollama](https://docs.ollama.com/api/embed) nomic-embed-text，執行 `./mneme --index-memory` 並輸入 INDEX。每 800 字一段，向量 768 維。兩個來源會交給本機 11434。僅保存雜湊與向量。來源有變更重跑同指令，未變的內容重用。查詢按現有原文比對，線性掃描取前六段，資料量大會慢。清空來源不等於銷毀舊向量。另可維持現成 Qdrant text_vec。這裡沒有移植完整上游服務或模型權重。

## R7 驗收注意事項

- 聊天圖片仍須確認才送出。主機檢查 JPEG、PNG 標頭及尺寸（每邊最多 8192，總計最多 2400 萬像素），移除 EXIF 等附加資料後才保存與傳送。請先自行校正方向並遮蔽畫面上的敏感資訊。部分特殊格式可能被拒絕，色彩或方向也可能改變。
- 研究顯示 `NO_EVIDENCE` 時沒有可用來源。斷線時先查紀錄；同頁保留原輸入與模式重送可沿用請求 ID。重載、換裝置或修改輸入可能產生新 ID，不能保證免除第二次計費。
- 全庫索引先暫存，成功才發布。請預留暫存和寫入空間；失敗時先檢查來源再重建。切換來源只比對目前可讀原文。企劃衝突時先下載草稿；舊稿讀入後按儲存才產生新版。CSV 對公式開頭的欄位加單引號，匯入時仍建議選文字格式。
- 主機 Web 服務重新啟動會取消待確認及尚未消耗的批准。請回主機重新核對。POSIX 直接施工逾時會終止同群組程序，無法涵蓋已脫離群組的程序或遠端呼叫。Windows 只保證直接程序的逾時處理。若主機異常中斷，先核對程序及工作區，不得自動重送。

## 讓手機接手工單

主機需事先完成 [Magpie 與 OpenCode 設定](START-HERE.md)。聊天 API 和 CLI provider 各自配置。主機設定相同模型可省掉日常切換。用 PR 頁取得允許的 repo 差異後另按模型審查。把回答轉成工單、核對完整 SHA、送到主機待辦。模型只能看到取得的內容，留意 patch 截斷。

在 M1 準備目標 repo 的乾淨 dock/ 分支，origin 符合工單，HEAD 等於基準。另開終端回 MnemeDock 目錄，執行 `./mneme --arm`。選待辦、填獨立工作區絕對路徑，核對並輸入工單 ID。主機顯示五分鐘單次碼。手機在工單按重新整理、進度與批准，核對目標與模型再輸入單次碼。三次錯誤、撤回或到期需重來。這需要人在主機操作或另有受信任的主機終端，無人值守尚未開放。直接主機批准仍可用 --work。

預設只回傳耗時、退出碼與追蹤變更統計。加 --share-patch 會保存追蹤差異和新檔名，任何持登入碼的裝置都能查看，可能包含秘密。超過 128000 位元組或檔名合計超過 8000 位元組則略過。進度需手動刷新。TURN_ENDED 僅代表程序正常退出，UNKNOWN_EXTERNAL_STATE 需查原工作區和 CLI，不能自行重試。CLI 的權限和花費仍由使用者環境控制。請使用隔離帳戶。

OpenCode 啟動時要求 auto compaction。設定 DOCK_MCP=yes 再執行 --work 或 --arm 可注入 [本機 MCP](https://opencode.ai/docs/mcp-servers/)，提供五種自製指引。再明確設 DOCK_MCP_SEARCH=yes 才會允許代理直接送出公開搜尋詞，不需逐次 Web 確認，私人任務請保持停用。沒有移植 ChatGPT 帳號權限。各選項 Windows 改用 .\mneme.cmd。

## 部署

已整合 #3 工程回執。請使用 [部署手冊](INSTALL-R7.md)，不要再執行舊 --handoff。
