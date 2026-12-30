# 五宿主候選 0.5.1

這是獨立測試分支。正式 R09.1 不含這些插件，請勿直接向它配對。僅在專用 POSIX 使用者、隔離 DOCK_HOME（0700）和同一主機的 Hub 使用。所有本機插件與該使用者共享信任邊界，請勿安裝不可信插件。

1. 在獨立目錄下載 Actions 的 plugins 工件，核對 SOURCE 和 SHA256SUMS，將每個 ZIP 解壓到各自的新目錄。執行 `python3 -I install.py` 解析絕對位置。移動目錄後請重新解壓。這一步不修改宿主設定。
2. 在隔離 Hub 配置已登記專案，建立專用對話。主機管理員用同一資料目錄執行 `DOCK_OPERATOR_ADMIN=yes python3 dock_registry.py orca OWNER/REPO BASE_SHA CONVERSATION_ID`。參數依序是插件代號、已登記的專案、40 位版本、32 位對話 ID。不要把授權檔放入插件、Git 或備份包。
3. 管理模式啟動該測試 Hub，進入「連線 → 宿主插件 → 設定」，核對主機和工作區，按測試再套用。僅限已設定的 Magpie 本機目錄埠。此處的測試不等於已載入宿主。其他插件使用 stdio。預設 Hub 只連 127.0.0.1 的 8435，已在用時絕勿替換，請改跑下列自動隔離測試。
4. 將套件的 .mcp.json 項目單獨加入宿主，不要覆寫其他項目。呼叫 dock_capabilities，再用 dock_list_jobs 查詢本授權範圍。草稿需另行由主機批准。遇到不明結果，只以原 operation 查單。
5. 先在「宿主插件」撤銷，再從宿主移除 mnemedock 設定和插件，刪除該解壓目錄。撤銷不刪工單。恢復舊程式時停用測試實例，保留原資料目錄及 R09.1 版本。

|代號|入口|驗收邊界|
|---|---|---|
|mira|runmira/mira 0.6.2 的 mira mcp add mnemedock -- python3 -I 絕對路徑/dock_bridge.py，mira mcp get mnemedock，mira mcp remove mnemedock|實際發現五工具，未經模型呼叫。openmir-io/mira 是另一專案，未驗|
|paseo|0.23.2 plugin SDK 的 MnemeDock 畫面|型別檢查，未證明 daemon 載入。原 ACP 0.23.0 限制不變|
|orca|1.4.276 起的 declarative MCP，設定中啟用 From plugins|官方 v2 schema，未驗桌面載入|
|alma|manifest.json 與命令說明，另匯入 MCP|未驗真載入|
|magpie|Library MCP 手動加入該命令|未驗 Library 載入，沒有註冊成 agent|

每包 pin.json 記錄參考源碼，並非已安裝版本。Mira CLI 的 v0.6.2 對應 cbffb7bf7cd666f9bd9b54b6d7c0271613113e53。插件需 Python 3.11 以上，宿主授權另計。手機只可提交待批准草稿，Mac「設定 → 已配對裝置」可查看唯一手機、重新連線或撤銷。

重現測試用 `python3 -m unittest test_dock_schema test_dock_registry test_phone`，另安裝 Playwright Chromium 後執行 `python3 tools/check_plugins.py screenshots`。計數測試使用合成執行器。沒有五個宿主的實際載入與呼叫證據前維持封版暫停。
