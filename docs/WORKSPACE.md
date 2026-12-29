# MnemeDock · 工作區

主機為 M1，A770 優先作客戶端。安裝與配對請使用 [現行日常指南](DAILY.md)，不要套用過去版本的固定下載指令。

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
