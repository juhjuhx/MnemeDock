# 可替換的工作台接口

MnemeDock 的 Hub 是工單、授權與回執的唯一權威。UI 只經 Hub API 操作，
不直接讀 SQLite、不持有插件授權金鑰。五種既有宿主各自維持安裝與授權。

## 擴充介面

在「連線 → 擴充介面」由主機管理員新增本機 MCP HTTP 埠。介面回歸可用 python3 tools/check_integration_ports.py <截圖目錄>，CI 會保留該截圖。按「探測工具清單」
才會連線。僅支援 127.0.0.1 的 /mcp Streamable HTTP，無憑證、無重新導向；
需要 OAuth、遠端或 stdio 的服務需另寫 adapter，不會自動降級。探測只做
initialize、initialized 和 tools/list，不執行 tools/call，也不代表宿主已可派工。
停用、移除只變更此 Hub 的設定，不卸載外部程式。設定與探測回執存於既有帳本，
使用 revision 防止舊畫面覆寫新設定。

## 長期邊界

- 各 adapter 封裝協定、版本、能力、連線錯誤及生命週期；UI 不匯入宿主 SDK。
- 對外派工仍經 Hub 的草稿、批准、執行與回執流程；只讀探測不授予執行權。
- Rust Core DHC bridge 是預設停用的獨立 adapter。雙方各自管理資料、帳號、權限與私人記憶，禁止共用資料庫。本機候選的 Hub adapter 使用既有 `plugin_config` 和 `jobs`/`gates` 帳本，不建立第二個 MnemeDock SQLite，不把憑證存入帳本。客戶端目前會從指定目錄讀取 owner.token 並用於授權，因此只准指定拋棄式 fixture 目錄與合成 token。不要指向真實 DHC 目錄。待專用憑證、隔離工作樹與雙端授權就緒才開真連線。
- 固定的版本化契約見 [DHC Bridge v1](DHC-BRIDGE-V1.json)，fixture sequence 與回歸檢查位於 tests/fixtures/dhc-bridge-v1/ 和 test_dhc_contract.py。契約涵蓋 capabilities、draft、人工批准後 dispatch、status、receipt、cancel。operation ID 與 correlation ID 在重連時保持不變。
- 本機候選 `dhc_bridge.py` 只接受 127.0.0.1，需由目前已登入且具 Hub 管理員權限的使用者明確確認。Hub 會在既有 gate 中寫入與 MnemeDock 工單、DHC 工單、operation/correlation ID 和任務摘要雜湊相符的批准規格，再核銷批准並對 DHC 發出一次 dispatch。已綁定 DHC 的 MnemeDock 工單不能再由本機 CLI 執行器啟動。操作與關聯 ID 固定保存在同一份 ledger 的既有設定表，回執讀回後寫回原工單。現有 Hub 沒有 per-device 主機角色，兩個共用管理員登入的直接 HTTP 客戶端都能確認。QR 手機通道另有白名單，不提供此管理操作。不能宣稱只有實體 Mac 能批准。
- Rust DHC 固定來源 `fed5b59e51a870418c7683f56225a46bd4d93ecd` 有自己的 `/api/v1/health` 與其他 API，但沒有 MnemeDock Bridge v1 所需的 `/api/v1/integrations/mnemedock/v1/*` 處理器。健康回應只顯示 `HEALTH_ONLY`，不能啟用、建草稿或派工；本機 UI 不會把健康檢查當成 LIVE。未使用真 DHC、token、資料庫或 executor。
- timeout 回 UNKNOWN，保留原 ID，不自動重送 draft、dispatch 或 cancel。已取得 DHC 工單 ID 時可用同一組 ID 查 status；若 draft 在回應前逾時，現有契約沒有只按 operation ID 找回 DHC 工單的方式，該狀態保持 UNKNOWN，需先補齊服務端 lookup 能力。替身瀏覽器旅程可用 `python3 tools/check_dhc_bridge.py --output evidence` 重現，會建立隔離 Hub、合成 token、假 DHC 和截圖，不接真 DHC。
- 執行 `python3 -m unittest -b test_dhc_client test_dhc_bridge test_dhc_restart test_dhc_contract`。在 POSIX 上，重啟測試會用暫存目錄與隨機 loopback 埠啟動 Hub 子程序。它測試同時送出兩次確認、派工接受後遺失回應、舊登入失效及同單讀回。僅重啟 MnemeDock，DHC 是記憶體替身。測試中的 LIVE 欄位只反映替身回答能力探測，不代表真實整合。
- 更新狀態時，先在交易外等候網路，再以短寫入交易重讀工單和映射。舊回覆不得清除已派工、已取消標記或回執。DHC 的 DRAFT 不得撤回 MnemeDock 的 REQUESTED。
