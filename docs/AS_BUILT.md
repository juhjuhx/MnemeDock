# MnemeDock R3 — 為建狀態與測試摘要（AS_BUILT）

## 版本與基線

- 程式庫：MnemeDock
- 分支：`ptc/task/mobile-hub/r3`
- 起始 SHA：`364813e9233dfaf74d5334a72ce0842e97b14713`
- 最新 SHA（本地未推送）：`3a76178`（T06 完）
- 起始 tree：由原始庫 `364813e` 綁定
- 主庫 `main`：`149804787eb14826fb5aa0423f9a676f1a01dfe4`（未變動）

## 已完成工作包（T00–T09）

| 任務 | 內容 | 提交 SHA | 測試 |
|------|------|----------|------|
| T00 | 基線讀取（repo、分支、HEAD、tree、現有測試） | 364813e | test_hub.py 16 通過 |
| T01 | 資料與權限（policy.py，封鎖舊 chat 相容入口） | 4a3e15f | test_policy.py 13 通過 |
| T07 | 持久派工（ledger.py，BEGIN IMMEDIATE 一次性領取） | f9410eb | test_ledger.py 12 通過 |
| T02 | 對話與成本（chat 401/429，cost/null） | 4ea7c6e | test_hub.py 通過 |
| T04 | 手機工作台（index.html 單頁測試） | 763e4c7 | test_hub.py 通過 |
| T05 | PR 審查（review/assess，STALE/NO_PATCH/DISABLED） | ab5bb2a | test_review.py 6 通過 |
| T08 | 單 worker（direct adapter，固定 argv） | f7a5d59 | test_worker.py 5 通過 |
| T09 | 手機派工回看（preview/approve/events/cancel/artifact） | 4833e8c | test_mobile.py 10 通過 |
| T03 | 遠端接入（docs/OPERATIONS.md） | 55e9520 | 無（文件） |
| T06 | 獨立工具（capabilities.py 搜尋/圖片生成開關） | 3a76178 | test_capabilities.py 5 通過 |

累積測試：76 通過，0 失敗（`python3 -m unittest -b`）。

## 檔案變更清單

| 檔案 | 變更 | 對應任務 |
|------|------|----------|
| `policy.py` | 新增政策引擎，Grant dataclass，URL 封鎖，預算/TTL 檢查 | T01 |
| `test_policy.py` | 新增 13 測試 | T01 |
| `hub.py` | import policy、grant_id 參數、401/429 處理、capabilities op、preview/approve/events/cancel/artifact | T01/T02/T04/T05/T06/T09 |
| `test_hub.py` | 新增 MobileUI 類（T04） | T04 |
| `ledger.py` | 新增 grants/events/attempts/artifacts 表，BEGIN IMMEDIATE 序列化 | T07 |
| `test_ledger.py` | 新增 12 測試（含 16 併發一次成功） | T07 |
| `test_routes.py` | 新增路由測試 | T02 |
| `test_review.py` | 新增 6 PR 審查測試 | T05 |
| `worker.py` | 新增單 worker direct adapter | T08 |
| `test_worker.py` | 新增 5 測試 | T08 |
| `test_mobile.py` | 新增 10 測試 | T09 |
| `docs/OPERATIONS.md` | 新增操作規則與可選遠端接入 | T03 |
| `capabilities.py` | 新增搜尋/圖片生成獨立開關 | T06 |
| `test_capabilities.py` | 新增 5 測試 | T06 |

## 測試環境

- macOS，Python 3.14.5
- 標準庫測試（unittest），無 pytest
- port 3425：Magpie 閘道（PID 634，v0.1.6922，可用）
- port 8435：MnemeDock 主機（未啟動，測試時可用）
- `opencode`：`/Users/huang/.opencode/bin/opencode` v2.6.6
- `gh`：`/opt/homebrew/bin/gh`，已登入 juhjuhx（read-only）
- Docker：未安裝 compose，不可用

## 未完成項目（T10–T11 尚待驗收）

| 項目 | 說明 |
|------|------|
| T10 操作與回復 | docs/AS_BUILT.md + test_recovery.py 尚需完成 |
| T11 總驗收 | 需在同一 HEAD + digest 上重跑全部測試，產出最終回執 |
| `docs/AS_BUILT.md` | 本文件，供 T10/T11 使用 |
| `test_recovery.py` | 長週期恢復測試，尚未建立 |
| `docs/ptc/START.md` | 現有，未修改 |
| `docs/ptc/PLAN.md` | 現有，未修改 |
| `docs/ptc/RESEARCH.md` | 現有，未修改 |
| `docs/ptc/queue.json` | 現有，未修改 |

## 暫不啟動（保留為選配）

- Devin / 特定模型訂閱：未綁定
- Orca Remote Server：選配，未安裝
- LibreChat：未部署（無 Docker compose）
- 圖片生成：CAPABILITY_DISABLED（未授權後端）
- 遠端 Magpie（M1）：未設定（OWNER_DEVICE_PENDING）

## 回退方案

所有變更皆為本地獨立提交，未推送至遠端。如需回退：

```sh
git checkout ptc/task/mobile-hub/r3
git reset --hard 364813e9233dfaf74d5334a72ce0842e97b14713
```

## 主機登入與啟動

```sh
python3 hub.py
```

開 http://127.0.0.1:8435/，輸入顯示的登入碼。手機透過 SSH 本機埠轉送連接。
