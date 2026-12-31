# 五宿主候選 0.5.1-r09.2 · Internal QA

## 本候選驗收摘要

PR #19 為本候選來源。五平台 Native Client、通用檢查與五宿主隔離 replay 均須以 PR 目前 head SHA 的 CI 結果及各包 manifest 為準。CI 過關只證明指定 runner 上被記錄的隔離建置、安裝、啟動和協定測試，不證明所有宿主桌面 UI、私有專案、真實 Agent、實體手機或長時間網路恢復已通過。沒有明確回執的能力維持 NOT_EXECUTED。

本版沿用既有單一 Hub、Magpie 路由與工單帳本。未將外部宿主設成隱性 fallback，未修改正式 Hub/Magpie 設定，也未替換現有服務。

這是獨立測試分支。正式 R09.1 不含這些插件，請勿直接向它配對。僅在專用 POSIX 使用者、隔離 DOCK_HOME（0700）和同一主機的 Hub 使用。所有本機插件與該使用者共享信任邊界，請勿安裝不可信插件。

Hub 與插件需取自同一次建置。新版會驗證同一連線的一次性挑戰，舊包不相容。請保留現有授權檔，更新插件程式後再測試。

1. 在獨立目錄下載 Actions 的 plugins 工件，核對 SOURCE 和 SHA256SUMS，將每個 ZIP 解壓到各自的新目錄。執行 `python3 -I install.py` 解析絕對位置。移動目錄後請重新解壓。這一步不修改宿主設定。
2. 在隔離 Hub 登記專案，建立專用對話。主機管理員開啟「連線 → 宿主插件 → 設定」，選擇專案與對話。按「核對版本」並允許以本機 gh 查詢 GitHub HEAD。60 秒內確認主機、版本和範圍後按「初始化／綁定」。換對話或過期請重新核對。無須貼入權杖。授權檔僅留在該 Hub，已存在時不覆寫。
3. 核對主機和工作區，按「測試 → 套用」，重新開啟確認狀態。需要暫停時按「停用」，可回復。僅限已設定的 Magpie 本機目錄埠。此處的測試不等於已載入宿主。其他插件使用 stdio。預設 Hub 只連 127.0.0.1 的 8435，已在用時絕勿替換，請改跑下列自動隔離測試。
4. 將套件的 .mcp.json 項目單獨加入宿主，不要覆寫其他項目。呼叫 dock_capabilities，再用 dock_list_jobs 查詢本授權範圍。草稿需另行由主機批准。遇到不明結果，只以原 operation 查單。
5. 先在「宿主插件」撤銷，再從宿主移除 mnemedock 設定和插件，刪除該解壓目錄。撤銷不刪工單。恢復舊程式時停用測試實例，保留原資料目錄及 R09.1 版本。

|代號|入口|驗收邊界|
|---|---|---|
|mirasim|[Mirasim](https://mira.pro/docs/skills-tools) Settings → Plugins → Add → A custom MCP server，填入 .mcp.json 中的 command 和 args，選 workspace|0.0.940 實際新增、握手、發現五工具和移除。未驗 [Bot](https://mira.pro/docs/bots) 呼叫。不同於 runmira/mira，舊授權不沿用|
|paseo|0.23.2 plugin SDK 的 MnemeDock 畫面|SDK 型別檢查、真實隔離 daemon 安裝、running、移除及停止。官方 client 透過 daemon RPC 查能力、建立草稿、讀回及列表。尚未實點原生面板。原 ACP 0.23.0 限制不變|
|orca|1.4.276 起的 declarative MCP，設定中啟用 From plugins|官方 v2 schema、parsePluginManifest、pluginMcpServerTool 實測解析後由測試程式透過 stdio 發現五工具、建草稿和讀回，未驗桌面載入|
|alma|manifest.json 與命令說明，另匯入 MCP|Alma 95894901 的 PluginManager 實測啟用、呼叫及卸載，Electron UI 和網路為替身|
|magpie|Library MCP 手動加入該命令|0.1.8056 真 CLI 在隔離 HOME 完成新增、檢查與移除，另在隔離 macOS Library 經 tools/call 查能力、建草稿和讀回，未呼叫模型，沒有註冊成 agent|

每包 pin.json 記錄目標版本。插件需 Python 3.11 以上，宿主授權另計。手機只可提交待批准草稿，Mac「設定 → 已配對裝置」可查看唯一手機、重新連線或撤銷。

本候選完整離線回歸及五宿主 isolated replay 的最新實際結果以 [PR #19 checks](https://github.com/juhjuhx/MnemeDock/pull/19/checks) 和 [BUILD_REPORT.md](../BUILD_REPORT.md) 為準。瀏覽器測試使用合成帳本與計數替身。桌面宿主的 UI/真模型任務、私人專案、撤銷後的實際生產連線、真實 Agent 修改檔案，以及 A770 均不可由隔離測試代替，尚未驗證的項目仍列為未驗。


## 隔離重現

在乾淨測試帳戶以 Python 3.12 以上執行。先以 `python3 tools/plugin_pack.py out` 建包，核對傳入的版本與 SHA256SUMS。Paseo、Orca、Alma 的重現步驟在 [測試工作流](../.github/workflows/plugins.yml) 和 [驗收腳本](../tools/hosts/check.sh)，僅在拋棄式 runner 執行。

- Apple Silicon 可從[官方 CDN](https://cdn-assets.mirasim.ai/mirasim/releases/v0.0.940/mirasim-darwin-arm64.tar.xz) 取得 CLI 封存檔。執行 `python3 tools/hosts/mirasim.py mirasim-darwin-arm64.tar.xz out/mirasim.zip`。腳本先核對版本雜湊，再以臨時目錄和僅限本機的測試埠執行。
- macOS 將 magpie.zip 解至空目錄 mp，執行 `python3 tools/hosts/fixture.py magpie /Applications/magpie.app/Contents/MacOS/magpie mp`。只使用合成帳本和臨時 Library。成功時僅有一張 DRAFT，沒有執行回執。

## 主機執行限制

插件沒有批准權。草稿凍結主機、工作區、revision、模型、provider、角色與 operation。僅允許主機人工確認的 direct OpenCode，且需另設 DOCK_BRIDGE_FREE_MODEL 完全符合已核准的 :free 建置路由。免費標籤不是帳務保證，請先核實實際帳戶方案。未設定即禁止執行。撤銷與工單保留在同一帳本序列化。撤銷只阻止後續連線及尚未保留的工作，不取消已啟動的程序。插件的 direct 工作者使用臨時工作目錄與 HOME，停用外部工具，只能接收已批准的任務文字。此入口不提供原始碼讀寫。狀態 TURN_ENDED 表示執行者退出，不代表成果已獲驗收。

## English

This is an Internal QA pre-release candidate. Exact source and package hashes are recorded in the release manifests. Use an isolated POSIX account and a disposable Hub. Extract one verified archive per folder and run python3 -I install.py. Bind one registered repository and conversation in Connections as host admin after verifying GitHub HEAD within 60 seconds. Test and apply the grant in Connections. Revoke before removing the MCP entry and directory. Never copy a grant into a plugin package. A successful SDK or headless loader test does not certify a desktop client or authorize a release.
