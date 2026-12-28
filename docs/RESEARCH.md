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
