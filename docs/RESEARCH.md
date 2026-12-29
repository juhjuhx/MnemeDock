# 元件取捨

2026-12-28 以 GitHub repositories API 查授權標記與最近推送日。列出的 Python 大小是 PyPI JSON 第一個發行檔的 bytes，不含相依套件，未量測完整安裝量與尖峰記憶體。推送日不保證維護品質。未安裝候選套件。

|上游與決策|授權及近況|相容與成本|判斷|
|---|---|---|---|
|[DDGS](https://github.com/deedy5/ddgs) SKIP|MIT 10-23|[9.16.1](https://pypi.org/project/ddgs/9.16.1/) Python ≥3.10，47695|一般查詢免金鑰及 Docker，需連網，多引擎限流及介面變動，查詢散布風險|
|[SearXNG](https://github.com/searxng/searxng) SKIP|AGPL-3.0 12-26|Python 服務，容器選配，依賴與常駐開銷未量測|需上游網路，部分引擎需金鑰，JSON 依實例配置，暫不維護另一服務|
|[GitHub CLI](https://github.com/cli/cli) REUSE|MIT 12-25|本機約 38 MiB，獨立二進位，按需子程序|線上 API 使用現有登入，不需 Docker。限制公開路徑和 GET，注意限額及 API 欄位變更|
|[MCP Python](https://github.com/modelcontextprotocol/python-sdk) SKIP|MIT 12-23|[2.4.1](https://pypi.org/project/mcp/2.4.1/) Python ≥3.11，515883|本地傳輸可離線，無強制金鑰或 Docker，需管控伺服器權限及版本協商|
|[Agents SDK](https://github.com/openai/openai-agents-python) SKIP|MIT 12-28|[0.30.0](https://pypi.org/project/openai-agents/0.30.0/) Python ≥3.10，1425227|無強制容器，遠端模型需金鑰與網路，0.x 更新與自動工具呼叫增加風險。KEEP 既有批准流程|
|[Trafilatura](https://github.com/adbar/trafilatura) SKIP|Apache-2.0 12-22|[2.4.0](https://pypi.org/project/trafilatura/2.4.0/) Python ≥3.10，183984|已有 HTML 可離線，免金鑰和 Docker，解析相依與大型文件需限額。ADAPT 固定來源的純文字 API|

## 執行器候選更新（2026-12-29）

僅核對上游公開來源與這台 Mac 的命令搜尋路徑。以下四組工具均未找到可核對的本機 CLI，未登入、未產生用量、未開啟額外服務。原始碼授權與模型費用分開判斷。

|候選與身分|CLI 與授權|決策|
|---|---|---|
|[Paseo 0.23.0](https://github.com/getpaseo/paseo/tree/3675cfa7eaf906e24e0b03ee1589ec9d91e6f671) |[授權](https://github.com/getpaseo/paseo/blob/3675cfa7eaf906e24e0b03ee1589ec9d91e6f671/LICENSE)以 Apache 2.0 為主，第三方另計。官方 CLI 可啟動無桌面 daemon，配對時提供可選的加密中繼，底層 Agent 使用自己的登入與訂閱。|PLANNED。僅參考配對和工作階段切換，不另建 daemon 或中繼。|
|[Orca](https://github.com/stablyai/orca/tree/2c5ff7665992353c5f72f4a5e4d1d1042c608579) |[MIT](https://github.com/stablyai/orca/blob/2c5ff7665992353c5f72f4a5e4d1d1042c608579/LICENSE)。查得 release v1.4.326，但該 HEAD 的 package.json 為 1.4.214，兩者分開。官方 [CLI](https://orca.dev/docs/cli/reference) 可用 orca serve 啟動 runtime，遠端連線需另外配對。模型登入和費用取決於受管 Agent。|BLOCKED。既有選配路徑維持，無本機版本或可核對的登入。Linux 同名螢幕閱讀器不能當作此 CLI。|
|[openmir-io/mira](https://github.com/openmir-io/mira/tree/c0c5b5e8f2342fb80eb23bb65383ea8f24e97f59) 與 [runmira/mira](https://github.com/runmira/mira/tree/703056b7469631beebde3018ff0dba9593bc0e95) |GitHub repository ID 1310598178 與 1358620172。前者 Go，未取得 release，MIT（enterprise 另計），提供單次 prompt，依賴 provider 設定。後者 Rust v0.6.2，Apache 2.0，支援單次 JSON，需對應模型登入。見[原碼和權限對照](R8.md)。|BLOCKED。無同源證據，分開對待。模型用量與工具授權均未確認。|
|[Devin CLI](https://docs.devin.ai/work-with-devin/devin-cli) |依官方[命令文件](https://docs.devin.ai/cli/reference/commands)支援非互動列印，仍需工作區信任與帳戶驗證。[方案用量](https://docs.devin.ai/admin/billing)依帳戶計。沒有核實可再分發的授權或已安裝版本。|BLOCKED。不安裝、不購買、不借用雲端帳號。|

本輪選用既有 OpenCode。獨立的公開工程工單經核准只改 continuity.py，走主機既有 Magpie 免費標記路由。人工覆核另外補強舊 ID 防護與真正的舊對話相容性。回合結束須驗收差異，不能把退出碼視為交付完成。
