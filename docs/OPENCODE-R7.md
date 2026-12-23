# MnemeDock R7 · OpenCode 接續工作包

工作編號 mobile-hub/r7-accept。由使用者在 Git clone 的工作台執行 `./mneme --handoff` 或 `.\mneme.cmd --handoff`。需已完成主機設定並確認 OpenCode 能列出所填的 provider/model。可先執行 `opencode models magpie`。這會使用施工模型的額度，預設最多等候 1800 秒，沒有硬性費用上限。請在沒有生產憑證的隔離帳戶中執行。取消前記下 worktree 路徑和 ID，若尚為 DRAFT 可在 --work 輸入該 ID 和路徑。Git worktree 無法隔離帳戶權限。

## 單一接手順序

1. 在自己的 Git checkout 核對 [#3](https://github.com/juhjuhx/MnemeDock/issues/3) 指定 SHA、PR #1 與工作樹。執行器已建立 dock/accept- 分支時直接做下一步，不要遞迴執行 --handoff。使用者若直接在本機 OpenCode 操作，須先在該 SHA 建立乾淨隔離 worktree。不要啟用雲端計畫。
2. 讀 [主線狀態](MAINLINE.md)。先跑 test_dispatch_acceptance 與 test_portable，已有離線驗收請保留。優先補 A 視覺附件與故障恢復，再做 B 索引測量，C 補實際缺口。所有測試禁止使用真實帳號和 API。施工模型自身用量獨立於測試。
3. 回執在工作區根目錄。時間不足時保留已有修改，列出最後完成的測試和可直接續跑的指令，禁止自行重啟。由操作者把脫敏結果交回 #3 審查，不可代發。

## 給執行代理的指令

你的任務是在已核對的本機分支完成試用版驗收與修正。從本機讀取 [操作說明](DAILY.md)、[多裝置設定](WORKSPACE.md)、hub.py、dispatch.py、lab.py、workspace.py、index.html、smoke.py、test_lab.py。以啟動時的 HEAD 為基準，記下 git rev-parse HEAD、git status --porcelain 和分支。只允許乾淨的 dock/accept- 開頭分支。若啟動條件不同，停止並回報。不使用 R3 lease、舊 pickup 或控制帳本。不碰 main、CI 設定、授權、私人資料或其他專案。不要提交、推送、合併、發版、部署、啟動其他代理或存取真實 API。全部修改留在這個 worktree。只用假資料和 loopback。服務未停前不得覆蓋資料庫，不終止他人程序。

|順序|任務與可改檔案|驗收|
|---|---|---|
|A|smoke.py、test_lab.py、lab.py、index.html。補研究、圖像、斷線的瀏覽器測試，必要時修正顯示與錯誤。|本機模型與搜尋替身。錯誤編號有警告、搜尋無結果不編造、重送同 ID 無第二次呼叫、生成圖片能打開與下載。補上 EXIF 移除及尺寸檢查，保留送出前確認。|
|B|workspace.py、hub.py、index.html、test_lab.py。改善大型記憶庫索引及企劃。|建立十萬筆合成來源，量測時間與峰值記憶體，索引失敗時保留最近可用資料，切換來源不能洩漏舊文。驗證第二台衝突、舊稿另存、分鏡匯出試算表安全。|
|C|dispatch.py、hub.py、handoff.py、dock_mcp.py、test_lab.py。沿用 test_dispatch_acceptance.py 的假 CLI，補驗重啟後批准失效、子程序中止與 MCP 邊界。|批准前撤回、兩個分頁同時批准、過期、三次錯碼、分支漂移、CLI 超時都不得造成重複施工。驗證分享差異需明示開啟、未追蹤檔只傳名稱、MCP 未授權不查網。|
|D|docs/DAILY.md 和 R7-RECEIPT.md。回歸、回報。|python3 -m unittest -b、python3 smoke.py --http-only、已安裝 Playwright 且埠空閒才跑 python3 smoke.py、git diff --check。記下明確通過數、失敗與未驗原因。|

每個階段後更新 R7-RECEIPT.md，記錄 task_id、基準、模型由何處得知、變更檔、測試指令、結果、剩餘風險、回退與下一項。費用不明填 null。遇到外部依賴就記錄 BLOCKED 並繼續其他獨立工作。交回 REVIEW_PENDING，需獨立複審。真實 A770、M1、Termux 背景恢復、Magpie 群組工具呼叫與費用只由擁有者另驗。保持 MERGE_HOLD、NATIVE_RELEASE_HOLD、COMMERCIAL_NO_GO。
