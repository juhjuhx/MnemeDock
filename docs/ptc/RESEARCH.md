# 選型調查與交接差異 · 2026-12-22

依據原 PTC Personal Assistant Hub r1 的 T00–T11、OpenCode 的架構遷移與開源調查兩份筆記，按目前 repo 重寫。未上傳原始個人環境、帳號、檔案路徑與聊天。產品決策以「外出能隨手聊，必要時審 PR、受控派工並看回執」為準。未測得 RSS、吞吐、訂閱額度或私有環境相容性。

|選項與一手來源|適合的工作|取捨與決策|
|---|---|---|
|[OpenCode CLI](https://opencode.ai/docs/cli/) · [權限](https://opencode.ai/docs/permissions/) · [Server](https://opencode.ai/docs/server/)|主機直接用 run 交付單一 prompt，後續若需要 session 事件再做版本化 adapter|首選。MnemeDock 不額外依賴另一個桌面協調器。新版可能使用共用背景服務，子程序結束不保證所有工具停止。不能把 CLI 的環境變數過濾視為沙箱。|
|[Orca](https://github.com/stablyai/orca) · [Mobile](https://orca.dev/docs/mobile) · [CLI](https://orca.dev/docs/cli/reference)|已有桌面工作區與手機配對時看 agent 和 diff|保留既有 --launch / --report，不強迫每台機器安裝。用與 direct 相同的工單互斥。|
|[Paseo](https://paseo.sh/) · [發行紀錄](https://github.com/getpaseo/paseo/releases)|需要另一個手機 agent 操作介面時在測試機評估|候選替代 Orca，先驗 OpenCode 支援版本、配對撤銷、斷線續接與權限提示，沒有證據可宣稱更省記憶體。|
|[OpenHands SDK](https://docs.openhands.dev/sdk) · [舊 GUI 說明](https://docs.openhands.dev/openhands/usage/run-openhands/local-setup)|Python/REST 自訂工具與代理，日後做獨立執行後端|SDK 可做本機 agent，舊 GUI 文件已標示過時。現階段導入要重做 session、回執和工具權限映射。保留 adapter 位置，不採用舊 GUI 作主入口。|
|[LibreChat](https://github.com/danny-avila/LibreChat) · [Compose](https://github.com/danny-avila/LibreChat/blob/main/docker-compose.yml)|參考對話管理、模型切換與工具呈現|官方 Compose 涉及 MongoDB、Meilisearch 等服務。單人版先沿用內建頁面和 SQLite，需要多人管理才重評。|
|[Magpie OpenCode](https://usemagpie.ai/docs/opencode-models) · [群組](https://usemagpie.ai/docs/routing-groups) · [遠端](https://usemagpie.ai/docs/remote)|統一 provider、群組與備援|沿用主機安裝。群組本身可能轉送，敏感 PR 應用只含已批准提供者的專組。未知路由禁止送私料。|
|[GitHub PR files](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests-files) · [checks](https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-git-reference) · [官方 MCP](https://github.com/github/github-mcp-server)|取得有版本依據的檔案與 CI|優先 gh 唯讀。以後需要 MCP 再做工具白名單。差異文字、PR 描述、網址與工具回傳都視為資料。|
|[OpenCode GitHub](https://opencode.ai/docs/github/) · [已回報的卡住案例](https://github.com/anomalyco/opencode/issues/36868)|有獨立 runner 和正式權限邊界才用 Actions 接單|提及指令需要相符工作流。託管 runner 的 localhost 無法直接用家中 Magpie。該 issue 是特定 auto 情境，不能推論所有版本必現。禁用一律同意，失聯勿重送。|

## 接線與現場驗證

1. 先打開既有 Magpie，確認其 Agents 清單已連接 OpenCode。於 OpenCode 的模型清單驗證實際 provider ID。保留原本 provider，不在本專案存入個人設定。只讀取必要的模型名稱，勿回傳金鑰。
2. 本機聊天和審查以 http://127.0.0.1:3425/v1/chat/completions 測試，請用安裝版確認路徑。閘道 ID 範例 group/chat；OpenCode 同一路由使用 magpie/group/chat。實際群組名稱由使用者設定。不假定所有 provider 支援 tool calling。用無敏感 fixture 各測繁中、工具拒絕、逾時、usage、401/429。群組可自行備援，需先檢查成員、費用與外送範圍。
3. 建議手機只轉送 8435。既有私網可提供 SSH 連線，不直接分享 3425、OpenCode server 或 SQLite。若改 [Tailscale Serve](https://tailscale.com/kb/1312/serve)，必須重做可信 Host/Origin 與使用者驗證。不能只關閉檢查。
4. [SymHost](https://github.com/juhjuhx/SymHost/blob/56b63127db36fdff39b0e09b4ce0f96ec088c28d/palimpsest/chat-recall/recall.py) 與 [Mnemosyne](https://github.com/juhjuhx/Mnemosyne-Hermes_second_brain_agent/blob/ddd79552fde8a1dbc25621dedb0ee8198e772ca6/src/scripts/indexer.py) 僅依欄位讀取，缺欄位時停用該來源。不要複製原庫到 GitHub。
5. 受控實測前記錄上游 tag、commit、授權、CLI --help 與作業系統。網頁為動態文件，版本不符以現場自檢為準，停止不相容功能。保留現有 MITNC-1.0 條文，第三方程式未打包。

## 與原交接的差異

T03 遠端 Magpie 改選配。T04 用內建介面交付 LibreChat 類體驗。T08 以 OpenCode 直連為預設方案，保留 Orca。T06 搜尋/圖片為獨立開關，未配置時不能假造結果。Devin、模型採購、多帳號切換、公開部署不在本輪。手機與主機兩種接單方式共用同一隊列。
