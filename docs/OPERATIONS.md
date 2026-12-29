# MnemeDock R3 — 操作規則與遠端接入（可選）

## 概述

MnemeDock 是輕量、私人、自托管的跨裝置 AI 工作台，整合 Magpie（模型閘道）、OpenCode（施工）、SymHost、Mnemosyne、GitHub PR 審查、PTC 派工、手機批准、執行回執與長週期任務恢復。

本文件定義主機操作規則與遠端接入的可選路徑。

## 核心約束

1. 單一 Writer，不得平行寫入、不得遞迴自我派遞。
2. 不得強制推送、合併、正式發布、自我批准。
3. 不得購買訂閱、不得綁定特定模型供應商、不得修改全域模型設定。
4. 只允許 `queue.json` 列允許的檔案變更；新路徑需下一版審查。
5. 測試不得觸發付費網路或真實 Agent 執行；runner 使用模擬（doubles）。
6. 未授權的 GitHub 寫入、付費操作、正式部署 → 保留為本地 patch 或人工接單包（MANUAL_PICKUP）。

## 遠端接入（T03，選配）

遠端 Magpie（M1 遠端）為選擇性，可缺。若未設定，本機 Magpie（HG04）不受影響。

- 遠端 Magpie 不得與本機閘道形成循環。
- 僅單向上游：本機可查詢遠端，遠端不得主動推送指令。
- 若無私人網路（Tailscale/Funnel/SSH 隧道），標記 `OWNER_DEVICE_PENDING`，先以桌面端驗證。

### 檢查清單

- [ ] 本機 Magpie `127.0.0.1:3425` 正常（v0.1.6922，PID 48122）
- [ ] `Authorization: Bearer magpie` + 免費模型可通話（T02 PASS）
- [ ] M1 遠端 Magpie 未設定（本輪缺，標記 `OWNER_DEVICE_PENDING`）
- [ ] 無循環路由檢查通過

## 狀態機（PLAN.md）

`DRAFT → VALIDATED → AUTHORIZED → LEASED → INTENT → RUNNING → VERIFYING → REVIEW_PENDING`

僅獨立回審可 ACCEPT；`UNKNOWN_EXTERNAL_STATE` 表示失聯或可能寫入/缺 ID，絕不自動重送。

## WorkOrder 固定欄位

repo、base、branch、revision、scope、worker、route、budget、expires、input_digest。

## 允許操作（無通用命令端點）

- `preview`：唯讀工單預覽
- `approve`：唯讀摘要核對（需一次性挑戰碼）
- `events`：事件序列回看（after_seq，2s→30s 退避輪詢）
- `cancel`：查詢狀態，不強制撤銷
- `artifact`：產物唯讀元資料（≤4 MiB，拒絕符號連結/逸出/猜測路徑）

## 支援路徑（queue.json 允許）

T00 `[]`；T01 `policy.py/hub.py/test_policy.py`；T02 `hub.py/index.html/test_routes.py/smoke.py`；T03 `docs/OPERATIONS.md`；T04 `index.html/hub.py/smoke.py/test_hub.py`；T05 `review.py/hub.py/index.html/test_review.py`；T06 `capabilities.py/test_capabilities.py/hub.py/index.html`；T07 `ledger.py/hub.py/test_ledger.py/policy.py`；T08 `worker.py/hub.py/test_worker.py/test_routes.py`；T09 `hub.py/index.html/ledger.py/worker.py/smoke.py/test_mobile.py`；T10 `README.md/docs/OPERATIONS.md/docs/AS_BUILT.md/test_recovery.py`；T11 `[]`。

建議順序：T00→T01→T07→T02→T04→T05→T08→T09→T03→T06→T10→T11。

## 免責

本文件僅描述主機操作規則，不構成對任何外部服務的承諾。遠端接入缺失時，系統繼續以本機 Magpie 運作，不降級功能。
