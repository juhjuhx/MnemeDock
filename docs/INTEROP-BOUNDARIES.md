# 可替換的工作台接口

MnemeDock 的 Hub 是工單、授權與回執的唯一權威。UI 只經 Hub API 操作，
不直接讀 SQLite、不持有插件授權金鑰。五種既有宿主各自維持安裝與授權。

## 擴充介面

在「連線 → 擴充介面」由主機管理員新增本機 MCP HTTP 埠。介面回歸可用 python3 tools/check_integration_ports.py <截圖目錄>，CI 會保留該截圖。，按「探測工具清單」
才會連線。僅支援 127.0.0.1 的 /mcp Streamable HTTP，無憑證、無重新導向；
需要 OAuth、遠端或 stdio 的服務需另寫 adapter，不會自動降級。探測只做
initialize、initialized 和 tools/list，不執行 tools/call，也不代表宿主已可派工。
停用、移除只變更此 Hub 的設定，不卸載外部程式。設定與探測回執存於既有帳本，
使用 revision 防止舊畫面覆寫新設定。

## 長期邊界

- 各 adapter 封裝協定、版本、能力、連線錯誤及生命週期；UI 不匯入宿主 SDK。
- 對外派工仍經 Hub 的草稿、批准、執行與回執流程；只讀探測不授予執行權。
- 未來 Rust Core DHC bridge 是預設停用的獨立 adapter。雙方各自管理資料、帳號、權限與私人記憶，禁止共用資料庫。
- 固定的版本化契約見 [DHC Bridge v1](DHC-BRIDGE-V1.json)，fixture sequence 與回歸檢查位於 tests/fixtures/dhc-bridge-v1/ 和 test_dhc_contract.py。契約涵蓋 capabilities、draft、人工批准後 dispatch、status、receipt、cancel。operation ID 與 correlation ID 在重連時保持不變。
- timeout 回 UNKNOWN，使用原 ID 查狀態，不自動重送。cancel 回報競態中的實際狀態。fixture 只驗證契約形狀與 ID 不變性，不連 DHC、不執行真派工。此 bridge 尚未接通，不是本版發行門檻。
