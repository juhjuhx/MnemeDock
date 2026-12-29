# Paseo 0.23.0 本機接線驗收

本切片只接專用離線測試環境。正式路由未啟用。Paseo 負責工作區與代理，Hub 保留核准權、操作、回執與最終判定。未建立另一份工作帳本。

## 重現

```sh
python3 -B -m unittest -b test_operator_paseo
python3 -B tools/verify_paseo.py
```

第二個指令限定已安裝 Paseo Desktop 0.23.0 的 macOS，需有系統 Python 3 及 sandbox-exec。工具會建立暫存 HOME、Unix socket 和空白本機工作區。若環境不符，直接失敗，不安裝、不登入、不改連原 daemon。

工具只允許內建的 qa/qa-1 合成 ACP 程序。關閉 relay、MCP、外部 MCP 與語音，限制檔案存取，禁止對外連線。Paseo 以 Unix socket 服務 CLI，另需臨時 loopback 監聽供代理使用。工具在離開時停止自己啟動的 daemon 並刪除暫存目錄。平台限制或缺少 CLI 時不要移除隔離措施湊通過。

## 已驗證的介面

- 主機從已凍結的測試工單取得 job、operation 與 workspace，建立 `Task(job, operation, workspace)`。Paseo 的 home、server_id、cwd 只取自可信任的測試環境。
- `bridge.dispatch(task, claim)` 先核對 daemon、工作區與已有操作。只有確認查無此操作，才請 Hub 執行 `claim(task)`。Hub 必須在同一筆交易核對路由、工單及未消耗的批准，持久化嘗試並提交後才回傳 True。不可用前端確認值取代。CLI 呼叫不得持有資料庫寫鎖。
- 只送固定合成提示，不傳真實工單內容。工作區由驗收工具預先建立，派工不建立工作區，也不接受任意命令、URL、路由或可變提示。
- 重連、逾時及結果不明時只呼叫 `bridge.readback(task, agent_id)`。若已知代理 ID，必須一併傳入。失去初始回應時依操作標籤反查。沒有唯一匹配或欄位不符時回 UNKNOWN。不得自動再派。
- OBSERVED 表示已讀回代理狀態。idle 不足以判定完成。只有精確讀回固定合成輸入與輸出時，才有 evidence=true。這項證據不可計入真模型或真工程任務驗收。

## 主機交易

驗收工具使用臨時 Hub 帳本，透過既有 gate、decide、consume 走完合成批准。先測未批准與錯誤主機，再核對同一工單、同一個操作、同一個 session，回執只寫入同一工單一次。全部使用合成資料，測試核准不代表真實使用者工單已獲准。正式 HTTP 沒有直接啟動入口。
