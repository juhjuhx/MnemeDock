# 可替換的工作台接口

MnemeDock 的 Hub 是工單、授權與回執的唯一權威。UI 只經 Hub API 操作，
不直接讀 SQLite、不持有插件授權金鑰。五種既有宿主各自維持安裝與授權。

## 擴充介面

在「連線 → 擴充介面」由主機管理員新增本機 MCP HTTP 埠，按「探測工具清單」
才會連線。僅支援 127.0.0.1 的 /mcp Streamable HTTP，無憑證、無重新導向；
需要 OAuth、遠端或 stdio 的服務需另寫 adapter，不會自動降級。探測只做
initialize、initialized 和 tools/list，不執行 tools/call，也不代表宿主已可派工。
停用、移除只變更此 Hub 的設定，不卸載外部程式。設定與探測回執存於既有帳本，
使用 revision 防止舊畫面覆寫新設定。

## 長期邊界

- 各 adapter 封裝協定、版本、能力、連線錯誤及生命週期；UI 不匯入宿主 SDK。
- 對外派工仍經 Hub 的草稿、批准、執行與回執流程；只讀探測不授予執行權。
- 未來 Rust Core DHC bridge 是預設停用的獨立 adapter。雙方各自管理資料與權限，
  只交換版本化的工作描述、外部 ID、狀態與回執；不共用資料庫、金鑰或私人記憶。
- 跨系統 operation ID 固定，逾時查同一 ID，不盲目重送。取消與重連需回讀
  權威狀態；不支援的能力明確回報。此 bridge 尚未實作，不是本版發行門檻。
