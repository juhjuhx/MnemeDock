# R09 r3｜跨額度窗口的緊急續工
本包是 R09 r1/r2 的增量接續契約，不是已施工或已安裝產品。Owner 指定台北時間 2026-12-30 00:12、05:15 兩次原同一 Astra 6.3 high 對話實際續派。00:12 做 R2 + 本包優先施工與落盤要求；05:15 依第一窗的真結果恢復。第一窗 reset 00:11 已確認；第二窗 05:15 是預定檢查/派工時間，不代表重置已確認。未到實際 reset 不派；尚在執行不可中斷或重派；若較晚 reset 於實際 reset 後續接。
1. 讀原 #4、r1/r2、原 thread 最新實際狀態、main / #14 / #15、CI、release、worktree / worker receipts；以現場 SHA 為準。 
2. 讀 ROADMAP、QUEUE、ADAPTERS、UI、CHECKPOINT、ACCEPTANCE。每次只領 dependency 已滿足且無 writer 的節點，先持久化 intent，回收上一輪 patch。R3 的 planned 非實際 PASS。
3. Astra 是協調／裁決／驗收／整合者，實際派 DSH/OpenCode/OMO（已驗才用）/Hermes/Pi（已驗才用）等下游，2–3+ 真循環，各自 scope 與單一 writer lease。不是純計畫或本機全套 CI 空轉。
4. 每個 atomic 里程碑立即留下 checkpoint、可重建 source SHA、worker task/session/run ID、patch/tests 待獨立驗收與下一個 PTC 工單。在第一窗每輪落盤，不等快耗完才總結；第二窗讀回已完成工作。
5. 保護 canonical Hub 8435/Magpie 3425 帳本／配對／原 UI。未驗 adapter 標 BLOCKED/NOT_AVAILABLE，列下一個實際 test。不冒充真接單、未授權費用/資料外送、或自動安裝/啟用插件。真接單 readback 報告，不以預約等同執行。
