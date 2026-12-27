# PTC-APP-01 · MnemeDock 一個 Hub、五平台 App
Work order r1 · 2026-12-27 · [唯一狀態入口 #4](https://github.com/juhjuhx/MnemeDock/issues/4)。這是工程契約，不是已通過的驗收。主機連線資料只留本機。

## 啟動指令 / Start
在已授權的 M1 Codex Astra 工程會話執行：「領取 #4 的 PTC-APP-01 r1。從隔離工作樹核對現有候選；依 T0→T5 製作一套可本機編譯、由 Actions 出測試包的五平台 App。真工單與簽名不可用時只阻擋相應閘門。推正常功能分支及 PR，把檔案、run、裝置證據與唯一下一步回寫 #4；不替換正式 Hub、不自動發布。」單一 writer；未領單不代表執行中。

## T0 準備可恢復基準
- 從 GitHub 讀 main、PR #1、#4、當前 writer 與已開工分支。此計畫的 main 基準 14980478、R8 PR/source 104757ca，不把三者和本機候選混同。查本機 ad5a7ba638b65270d7c80d4294bcad4042717897 是否存在、父鏈及 tree；若有後繼，逐項對帳。不要從舊 main 重做 R8。
- 以隔離 worktree 接手。保留現行 Hub、桌面捷徑、外部工作文件與 Magpie；只以合成資料重跑候選回歸。已回報 147 PASS 不是本次新測。備份採 SQLite 一致性方式；空表只能證明結構還原，再用一段對話和兩張獨立工單驗實際還原。不要提交整個本機 checkout、資料庫、導出的私人內容、絕對個人路徑、host key 或 token。
- 此 repo **公開**。本機尚未發表的變更逐檔去敏，核對授權；只推審過的可公開 code/docs/tests。發現敏感内容，隔離保留，提交乾淨變更而非改寫歷史。保留 docs PR 的 README/圖/計畫，與 R8 README 衝突時手工整合技術要點，不能硬覆蓋。源頭無法取回就標 BASELINE_BLOCKED，不冒充已接手。

## T1 可安裝的最小成品，不是 5 個後端
- **Host**：先支援 M1 既有 Python Hub；對話、request/operation ID、草稿、批准、回執、資料庫及模型金鑰由它唯一持有。不要把 Hub 改寫成 Rust、不要為每台手機附 Python/Magpie。保留既有獨立瀏覽器入口及 CLI。
- **Client**：共用一套 native app 殼（首選 Tauri 2 + 最小 Rust + 既有 HTML/CSS/JS）；不引入 React 只為包裝。用一個小型本機連線/狀態頁，實際工作畫面由已認證的同一 Hub 提供，或用共用靜態碼及既有 API。避免前端全域 CORS 或關閉 TLS。**遠端頁面不配置 Tauri 原生命令權限**；任何外連或自訂 URI 先驗 origin/端點，禁止任意 shell。若平台載入限制無法過關，以可驗證的標準私網 HTTPS 實作；開瀏覽器可作顯式備援，不能冒充已完成 App。
- **原生範圍**：前景連線、開啟、斷線、重新連線、顯示 Host 版本與連線狀態；Mac 主機模式另提供啟動/狀態/安全停止。跨程序操作只允許受管 Hub、核對識別/埠，不終止別人程序，不覆寫桌面實例。資料夾及指令由安裝位置解析。把故障拆為連線失敗、身分不符、模型不可用、工單結果不明，而非自動重送。
- **資料契約**：遠端回讀 conversation ID、order ID、receipt ID/狀態；既有 wire schema 與 request-id 去重不改語義。需版本欄位時在現有 health/status 加兼容欄位。手機僅保存必要配對設定；如需持久 session，使用平台保護儲存，不存模型 key。不支援假離線派工、兩套帳本或任意外部 deep link 導航。
- **連線**：同網不等於授權。維持兩個 server loopback；只轉送 Hub，不轉送 Magpie。首次配對驗主機身份，失配先停。桌面私網 SSH 沿用已驗證客戶端；Android 第一階段可沿用已配對 Termux:Widget，明確標示外部先決；iOS 不假設能跑 Termux、背景 SSH 或忽略 ATS。iOS 使用既有已授權的私人 HTTPS/系統 VPN 入口，或已驗證的本機前景隧道；沒有授權網路則只交付 build + 配對頁，標 CONNECTIVITY_BLOCKED。不得新增對外服務、公開轉接、放寬憑證驗證或改防火牆。
- 先在 M1 完成「開 App → 辨認服務版本 → 開對話 → 建草稿 → 回到原單」垂直切片，再擴到其餘 OS。首選 Tauri 不是必要增層：若已有能產原生包的殼，保留它並以一次 macOS+Android 打包證據說明。不能以 PWA 書籤替代五個原生建置。

## T2 本機建置與產物矩陣（全是 target）
提交版本鎖、套件 ID、原創 app icon、release-mode/debug 區別、第一方 build 入口及官方先決條件。輸入清潔 clone + 工具鏈版本；每個腳本需能說明缺哪個工具。命令以提交後實跑值更新 README，沒有的指令不可當成可用。

| 平台 / runner | 必須交付 | 最低驗收；超出部分另標 |
|---|---|---|
| macOS arm64、macOS + Xcode tools | 可雙擊的 .app.zip 或 DMG；M1 host 管理模式 | 解包、啟停隔離 Hub、再開同一單；未簽/未公證分開列，不繞系統防護。 |
| Windows x64、MSVC + WebView2 | NSIS setup.exe 或 MSI，附移除入口 | 乾淨測試配置安裝/重開/解除安裝不破壞 Hub；若提供 portable，清楚列 WebView2 依賴。 |
| Linux x86_64、WebKitGTK 等相依 | AppImage，若不合目標 distro 則 .deb 並註明相容版本 | 安裝或執行、啟動及連線；不能以編譯通過代表 CachyOS/其他 distro 已驗。 |
| Android arm64、JDK + SDK/NDK | 獨立 internalQA applicationId、已用測試鍵簽署可安裝 APK；AAB 非側載包 | 模擬器 smoke、X200 Pro 或 MIAD01 實機獨立記錄；不動用正式金鑰、不覆寫正式版。 |
| iOS、macOS + Xcode/iOS SDK | 可在 simulator 開啟的 .app.zip，另交可從本機 Xcode 開啟的專案 | Simulator 不是 iPhone。實機必須有授權開發團隊、裝置及 provisioning；無簽名資源就交實際可建產物並列 SIGNING_BLOCKED。不同發行方式資格不同，不把 unsigned IPA 宣稱可安裝或上架。 |

命名：MnemeDock-<version>-<shortSHA>-<platform>-<arch>-<variant>.<ext>；manifest 含完整 source SHA、工具版本、target/arch、build variant、簽章狀態、大小、SHA256、套件 ID、安裝/清除/回退說明。不同裝置不共用帳號密鑰。Mac 以 arm64 優先，不冒稱 Intel 通過。

## T3 GitHub Actions 和交付邊界
- 先讀現行 workflows；保留 Python 原有回歸。新增一條 client matrix，按 code path 觸發 PR；另支援 workflow_dispatch 對確切 ref 建包。五條平台線獨立顯示成功/失敗，fail-fast: false，不因 iOS 需簽名而擋其他平台的無簽驗證。使用可用且符合架構之 hosted runner，macOS arm64 必須記錄 uname -m 與 simulator target。無可用 runner 走真 M1 本地，不以 Windows 假裝編 iOS。
- 工具依賴及第三方 Actions 固定審查版本／commit，最小 contents:read；不要使用 pull_request_target 執行外部 PR 程式，不在不可信分支傳憑證。cache 依 OS、架構、lockfile 隔離，取消相同 PR 過時跑次；不設常駐輪詢、不更改付費或帳戶政策。**不在含私密服務的主機上安裝不受信 PR 可用的 self-hosted runner。**
- CI 僅 synthetic mock server；不存私人主機識別、真人資料或 production token。每次 PR 第一階段先 smoke，再依既有額度在授權的 workflow_dispatch 跑 full matrix。每平台上傳測試產物和 manifest，不把 artifact 當永久 Release。回讀每個 run/job ID、原始碼 SHA、SHA256、平台、測試退出碼；查不到 run 或帳務受阻就標 CI_NOT_EXECUTED，附本機可重跑命令。不要修改帳單，沒有散布授權不 publish Release、商店、TestFlight 或啟動付費分發。

## T4 驗真的派工；T5 交接
- 使用獨立 DOCK_HOME、未占用的埠、合成 repo、固定 caller/executor。測 session 過期、host key 或憑證錯誤、埠占用、Hub/網路重啟、歧義結果、暗色/小尺寸/鍵盤/中文組字。新版 client 對不相容 Host 明示版本需求，不能丟資料。用一致性還原回讀兩個同名但不同 ID 的對話、兩張工單和既有回執。
- 真實驗收：Mac、另一台桌面或實體 Android 進同一測試 Hub；Mac 建一段對話，手機接續；建立一張「讀合成檔列出三個待辦」工單。僅在獲授權真模型及 executor 後由主機批准一次。批准前 executor=0；批准後=1；刷新、換裝置、重連新增=0；第二端同單號同回執；模型計數獨立。額度或裝置缺失只阻擋該項，其他 build 照走，不假裝真人或裝置。
- 更新中英 README、快速指南及平台表，以一行操作對應一個可取得的產物，列出真機/模擬器/本機/CI 各自的結果。翻譯不新增功能宣稱。打包前核對 LICENSE、第三方依賴授權；禁止公開備份、私人的模型與工程設定。獨立 reviewer 檢查實際 diff、CI 與產物；自我複核另列。
- 在 #4 同一則 builder 回執記錄 writer、分支/HEAD、PR、每個產物與 run、下載 hash、NOT_TESTED、首個阻塞與一個 Owner 動作。正常 push，保留既有工作；未另授權不 merge、不移 tag、不發行、不改運行主機。結束釋放 writer；接手者從該 SHA 開始。

### 技術來源
[Tauri 2 prerequisites](https://v2.tauri.app/start/prerequisites/) · [distribution](https://v2.tauri.app/distribute/) · [capability boundaries](https://v2.tauri.app/security/capabilities/) · [Apple distribution](https://developer.apple.com/documentation/xcode/distributing-your-app-for-beta-testing-and-releases)。架構選型不代表已驗證；以 lockfile、平台工具及真實測試為準。
