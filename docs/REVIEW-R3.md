# 獨立回審與修正紀錄

對象為 [364813e 至 dd83bbe](https://github.com/juhjuhx/MnemeDock/compare/364813e9233dfaf74d5334a72ce0842e97b14713...dd83bbe147421235a618f0b588d5b8e65e742939)。11 個提交、16 個路徑均符合派工清單。[T11](https://github.com/juhjuhx/MnemeDock/pull/1#issuecomment-7956884199) 的識別資料與控制帳本一致。[CI 1](https://github.com/juhjuhx/MnemeDock/actions/runs/51096671933) 和 [CI 2](https://github.com/juhjuhx/MnemeDock/actions/runs/51096652844) 完成。產品分支保留 test_pickup.py 的三項測試，故隔離環境重跑為 86 項，另跑 HTTP 模擬閘道。控制包只存規格。舊 pickup 綁定起始 head，請勿重跑。

|回審結果|本次修正與邊界|
|---|---|
|T02 未知單價被計成零|保留 null。切換模型或 API base 不自動重傳舊路由對話。相同群組內切換上游仍由供應者控制。|
|T06 搜尋回顯與圖片雜湊不構成成功|獨立查詢維基或 Brave，明示傳送來源。生圖停用。外部金鑰與真實結果仍要在現場驗收。|
|T07 同 grant 不同 attempt 可重領|只按 grant 拒絕第二次。16 路測試預算改為 120 秒。未綁定完整 scope 的 launch_worker 停用。|
|T04/T09 手機讀取不代表批准|新增待辦和撤回，假批准回應改成要求主機確認。受監看 Work 顯示指令與 ID，提交後鎖定。未開放無人值守。|
|T08 工作樹不是系統沙箱|工作機需獨立帳號和隔離環境。程式能顯示已追蹤檔案的差異統計，不能證明測試通過。完整 patch、新檔、權限強制、跨機鎖與獨立驗收仍待做。|

原 R3 任務維持 REPAIR_REQUIRED。新啟動介面供單人試用。保留 MERGE_HOLD、NATIVE_RELEASE_HOLD、COMMERCIAL_NO_GO。原 AS_BUILT、OPERATIONS 與 ptc 是提交時的紀錄，現行使用方式見 [START-HERE](START-HERE.md)。
