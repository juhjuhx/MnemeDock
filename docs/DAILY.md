# MnemeDock 日常使用 · R5 至 R7 試用版

保留 Python 3.11、SQLite、瀏覽器原生 HTML、JS 和 CSS。用 A770 當主機，M1 和手機透過 SSH 共用同一份紀錄。舊版請停服務、備份 ~/.mneme-dock，再切換程式目錄。首次使用照 [主機、M1、Termux Widget 安裝](WORKSPACE.md)。啟動用 `./mneme` 或 `.\mneme.cmd`。網址 http://127.0.0.1:8435/ 。終端 Login 碼只給自己的裝置。資料包含附件、文字、向量及選配差異，保存在主機明文 SQLite。請用磁碟加密並限制帳戶。僅單人，沒有雲端帳號或離線同步。

## 從一個問題到分鏡表

1. 聊天頁把對話命名為「耳機評測」。模式選研究，輸入「查這款耳機的規格與測量方式，列出不同來源互相矛盾之處」並填入型號。確認後主機會外送這句公開問題及可能的一個模型補查詞給所選搜尋服務，模型最多呼叫兩次。上限 300 字，不傳歷史給研究流程。若只想查指定字詞，按查資料。舊版搜尋關閉可用 --enable-search 啟動。展開來源看查詢詞、摘錄及網址。只比對摘要與編號範圍，須自行查全文和引文真實性。
2. 回到聊天，用附件加入逐字稿或參考照。文字限 TXT、SRT、MD、CSV、JSON 64 KB，問題加文字最多 16000 字。PNG、JPEG 限 2 MB，先清除定位資料，需支援 image_url 的模型。只重送文字上下文，過去圖片要再附。請確認模型有權讀取。未接 PDF、聲音或影片解碼。
3. 要求「規劃 90 秒評測，表格欄位用時碼、口白、A-roll、B-roll、收音。每列頭尾加 |，分隔列每欄至少三個減號」。按加入企劃、預覽分鏡、下載 CSV 或儲存企劃。舊稿可依版本取回，再儲存為新版。Markdown 匯出保留原稿。這是文字企劃，不會修改 Resolve 時間線。
4. 生圖獨立開關。在啟動服務的環境設定 DOCK_ALLOW_IMAGES=yes、DOCK_IMAGE_BASE（含 /v1）、DOCK_IMAGE_MODEL，必要時從私人密鑰管理工具注入 DOCK_IMAGE_KEY。只支援 /images/generations 回傳 PNG b64_json，最大 8 MB，沒有自動下載外部 URL。登入載入對話後可選生圖，另計用量。圖片可點開、下載。UNKNOWN 或網路逾時先重載查紀錄，再查供應方用量，不要直接重送。
5. 在記憶頁挑選命中片段，帶入聊天才會傳送。要擴到 SymHost 和 Mnemosyne 全庫，在 Setup 填資料庫路徑，準備本機 [Ollama](https://docs.ollama.com/api/embed) nomic-embed-text，執行 `./mneme --index-memory` 並輸入 INDEX。每 800 字一段，向量 768 維。兩個來源會交給本機 11434。僅保存雜湊與向量。來源有變更重跑同指令，未變的內容重用。查詢按現有原文比對，線性掃描取前六段，資料量大會慢。清空來源不等於銷毀舊向量。另可維持現成 Qdrant text_vec。這裡沒有移植完整上游服務或模型權重。

## 讓手機接手工單

主機需事先完成 [Magpie 與 OpenCode 設定](START-HERE.md)。聊天 API 和 CLI provider 各自配置。主機設定相同模型可省掉日常切換。用 PR 頁取得允許的 repo 差異後另按模型審查。把回答轉成工單、核對完整 SHA、送到主機待辦。模型只能看到取得的內容，留意 patch 截斷。

在 A770 準備目標 repo 的乾淨 dock/ 分支，origin 符合工單，HEAD 等於基準。另開終端回 MnemeDock 目錄，執行 `./mneme --arm`。選待辦、填獨立工作區絕對路徑，核對並輸入工單 ID。主機顯示五分鐘單次碼。手機在工單按重新整理、進度與批准，核對目標與模型再輸入單次碼。三次錯誤、撤回或到期需重來。這需要人在主機操作或另有受信任的主機終端，無人值守尚未開放。直接主機批准仍可用 --work。

預設只回傳耗時、退出碼與追蹤變更統計。加 --share-patch 會保存追蹤差異和新檔名，任何持登入碼的裝置都能查看，可能包含秘密。超過 128000 位元組或檔名合計超過 8000 位元組則略過。進度需手動刷新。TURN_ENDED 僅代表程序正常退出，UNKNOWN_EXTERNAL_STATE 需查原工作區和 CLI，不能自行重試。CLI 的權限和花費仍由使用者環境控制。請使用隔離帳戶。

OpenCode 啟動時要求 auto compaction。設定 DOCK_MCP=yes 再執行 --work 或 --arm 可注入 [本機 MCP](https://opencode.ai/docs/mcp-servers/)，提供五種自製指引。再明確設 DOCK_MCP_SEARCH=yes 才會允許代理直接送出公開搜尋詞，不需逐次 Web 確認，私人任務請保持停用。沒有移植 ChatGPT 帳號權限。各選項 Windows 改用 .\mneme.cmd。

## 讓 OpenCode 接續開發

[工作包和驗收標準](OPENCODE-R7.md)。使用 Git clone 的 PR 分支、乾淨工作樹及已配置主機。執行 --handoff，檢查新目錄與模型後輸入完整工單 ID。只給本機修改權。ZIP 版無法建立 Git worktree。不要執行舊 pickup.py。
