---
name: mnemedock
description: 透過已授權的本機 MnemeDock 查單、提出草稿及讀取回執。
---

先呼叫 dock_capabilities。查詢用 dock_list_jobs，按 cursor 分頁。以完整 id 呼叫 dock_inspect_job 或 dock_get_receipt。
只有使用者明示才新增草稿。先保存隨機 32 位小寫十六進位 operation，連同 goal 呼叫 dock_submit_draft。
逾時或狀態不明只按 operation 查單。不可自動補送、批准、執行命令或要求登入碼。
