# 直接可操作的連線、模型與 executor 契約
## Authority
Hub/SQLite 為 job/approval/attempt/receipt/identity 唯一權威；Magpie 為 model source，Paseo agent/workspace runtime 可選，Orca/Mira 互斥後備。不是新 orchestrator 或影子資料庫。每一 approved envelope 固定 repo/base, host, role, provider/model, scope, skills, budget, operation ID, workspace，改路由只作用於下一個新操作；timeout/refresh/reconnect 查同 id、不准自動換 provider/重送。 
## UI/host 設定（proposed contract，依既有 /api 接線）
- connection.list read-only：bounded summaries，來源 model vs executor 分開；role chat/review/build 的 current/selected/reported，checkedAt，sanitized error, cost UNKNOWN。
- connection.probe：固定 host-local allowlist endpoint，不允許 arbitrary URL/port/path 或直接網路/SQL；不得把 listener 當 API catalog success。connection.catalog bounded progress page cap50/search，cache TTL60s，實際 provider diagnostic/no call。
- connection.routePreview：old/new role/provider/model/revision、entitlement/context scope 與 stale warning；connection.saveRoute 要顯式 Save/CAS，回讀新 revision；只允許 catalog 驗證的 ID，不把舊 group/chat 靜默 fallback。
- connection.testChat：固定非私人 synthetic string 只在 Owner 核可 1 call；connection.executorProbe / connection.testJob：合成 QA repo，批准一次，實際 worker task ID。connection.disconnect：明確 scope revoke，保留原歷史。Host/Origin/Authorization 與 host ID/read-only gate 均保留；不給手機 full Hub key，不輸出 credential/raw DB。
- Record：id, runtimeKind, fingerprint(version/source/home/host), status DETECTED|NOT_AVAILABLE|AUTH_REQUIRED|INCOMPATIBLE|UNTESTED|READY|DEGRADED, checkedAt, lastErrorCode/detail, capability flags catalog/launch/inspect/send/wait/cancel/attach/history/usage/scope/stream, proof actualRunId/operationId/exit/worktreeSha/receipt. UNKNOWN 不能替換成綠燈；有 binary ≠ READY ≠ 真 task complete。
## 真實版號與 adapter
Magpie: canonical 3425；既有 /v1/models 241 models、chat Agnes 成功 2；group/chat absent。model catalog/pagination/search、三角色獨立配置、requested vs reported、清楚費用 UNKNOWN、明確 testing. 
Paseo v0.23.0 fc41231441ead66050e0158499a823b1e9ffa8d0：M1 21:06 --version/help 真讀。先確認 daemon/home/host identity，不動現有 runtime。QA 用隔離 --home。實際 CLI（依本機 help 和 pinned docs）：
    paseo provider ls --json
    paseo provider diagnostic <id> --json
    paseo provider models <id> --json
    paseo run --workspace <id> --provider <approved> --no-wait -q --label dock_job=<id> --title dock-<id> "<bounded prompt>"
由 Paseo 建 worktree 才改用 run --new-workspace worktree --worktree-mode branch-off --new-branch dock/<id> --base <sha>，不能兩者都管理。 
    paseo ls -a -g --json --label dock_job=<id>
    paseo inspect <id> --json
    paseo wait <id> --timeout 30s --json
    paseo logs <id> --tail 20 --json
    paseo send <id> --behavior queue --no-wait --json "<follow-up>"
人的 send 未指定 behavior 預設 interrupt，故明示 queue；沒有核准不能 stop/interrupt；idle != PASS。save actual agent id / workspace id / provider session id / op digest。lost response → 查唯一 label 而非再建。只部署已 review 的 native plugin。R08 @getpaseo/plugin@0.23.0 typed SDK seed 合成驗證，非 native active；server scoped RPC, owner-only default, agent.open.before stdio, agent.turn.after event cursor/id dedupe, client reuse native chat/worktree/pairing/notification，僅加 MnemeDock memory, approval, receipt, skill controls。
Devin CLI：Paseo ACP catalog command ["devin","acp"]; NOT_IN_PATH；不猜 --process-model 或硬編 model 名。Owner install/auth 後真 devin version/auth status/models+ACP initialize，Paseo diagnostic 及 synthetic authorized task，不用 API proxy 偷訂閱；known #4851 HTTP MCP session injection caveat, use scoped STDIO tools/list+真正 harmless call，global HTTP caller scope inadequate。 
Orca stablyai/orca v1.4.326 MIT：NOT_IN_PATH。legacy orca agent list --json 是 readback；按 installed help 和 pinned reference 實作 agent launch/send/wait，區分 terminal 與 chat、stable operation ID/session mapping；UI Probe/Config/Enable/Disable + reason，未驗不得選 execute。
Mira：openmir-io/mira Go c0c5b5e8f2342fb80eb23bb65383ea8f24e97f59 named session/stdio MCP vs runmira/mira Rust 703056b7469631beebde3018ff0dba9593bc0e95 ACP/serve，release 與 main 不同；NOT_IN_PATH。辨識 owner 使用的 host/binary/version/source fingerprint，明確選 source，真 help/stdio or ACP probe exposed capability，不能兩者互換、不把 protocol fixture 當真。
DSH/OpenCode：PATH detected，DSH 0.3.0-rc.4 earlier；核真 version/model/entitlement、argv allowlist、隔離 QA repo；DSH direct plugin 0.3.3 是 0.3.x candidate，勿升級目前 active writer。OMO：code-yeongyu/oh-my-openagent da0b18de056463823b6dc6b7de5802b7324a4a06，local CLI 存在但 auth/version/run 未驗；先 verify，禁止無限 recursive delegates，同 ticket one writer。Hermes PATH，Pi NOT_IN_PATH；Hermes 做實際 scoped document/fixture 或 local memory任務，Pi 確認 available 才派。
## 可靠性
Intent and approved digest before external effect, durable operation ID and one claim; response lost UNKNOWN -> 只 readback 同 operation id/label。更換 route/branch/model/scope 要新 approval/op。Worker exit/receipt/diff/tests -> REVIEW，獨立核對才 verified。取消只能明確授權、不可殺其他 writer。不自動輸出私人 R08 ZIP、全文/credentials、不得 unsandboxed install/enable/fee/個人 token-plan unattended use 未授權。 
