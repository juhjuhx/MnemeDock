# R09 r3 兩個窗口的交付路線（時間盒，非完工承諾）
## 基準（2026-12-29 21:08 實查）
- main 73946d2d820f22fb4bd73e5a8d0f62c489424e3e；#14 d780ae2f70d7573313f1bbfc7fe84189deb83aac、#15 bbb4e376e44984abc3f6a1abbd9c228007534434 draft/open；QR4 release 較早。正式原聊天路由 Agnes 3.0 Flash 實得二筆成功回覆；保留四次歷史 404。review/build 舊 group/chat 待驗、顯示和修配置，不默默改。
- main index.html 96：topic input、234 models、505 resume、628 sendTurn；hub.py 408–491 ask，454 same requested+gateway 過濾造成換模型失去上下文；664–683 Host/Origin/key 與 readonly；765–768 models/routes 舊 choice；ledger.py 47–82 migration；dispatch.py 145–201 direct request/subprocess；continuity.py 10–62 ID migration/directory/storage/page；dock_mcp.py guide/opt-in public search，未開私人記憶；test_mira_contract.py 27/56 protocol fixture 不是 runtime。
- M1 21:06 真探測 Paseo 0.23.0、DSH/OpenCode/OMO/Hermes binary 存在；Devin/Mira/Orca/Pi 未在 PATH。Paseo run/provider/send --help 實際確認 flags；未 launch daemon、call model 或 install。R08 SDK seed 合成 typecheck/test 非部署。
## 窗口 A 00:12
A0 0–15 min：確認原 thread 可用、git status/lease/未提交變更、#14/15、備份 fixture、freeze sanitized profile。C0 優先，不能因新 UI 破壞已修正式 App。
A1 15–90 min：真派至少兩個互斥 PTC worker（C1a UI only writer、C1b core API only writer）。Astra review 接線、focused tests、可審 PR。先真 conversation switch/model list/role diagnostics，而非設定卡靜態樣板。
A2 90–180 min：C2a Paseo narrow bridge+原生 plugin SDK、C2b executor registry+real probe；互不碰同個 dispatch.py。先已安裝 Paseo 以及 OC/DSH，OMO 驗版本／entitlement 再派；Devin/Mira/Orca 缺 binary，UI 仍明確顯示及可探測/配置。可與 C3a local memory backend 專屬 writer 並行，不擅重建 schema。
A3 180–240 min：先交可重建 PR 與 A0–A2 checkpoint，再實派 C3b UI/C3c retrieval；用 GitHub hosted CI（不空等 CI，做獨立工作；不本機重跑全平台）。每子單小切片、真證據 PASS；任何時點可接續。
A4 持續至額度截止／完成：每次 worker/PR/失敗立即落盤，保全未提交工作、寫下一張 ticket；依實際 quota調整時間，不假想已完成 C4。
## 窗口 B 05:15
B0 0–10 min：驗第一窗實際 turn ID/status/error/reset、checkpoint source SHA、PR/CI/worktree、執行中 workers。重算 done/in-flight/unknown/ready，第一窗活躍不打斷。失聯只查原 operation；沒有 checkpoint 從實際 Git/CI 回復，不能重跑 R1。
B1 10–75 min：修上輪真紅燈 P0，再領未完成 C1/C2；已 same SHA merge及驗收就略過，exit0 先審 patch。優先 Paseo 真 QA workspace/receipt、manual model/source、設定可檢測/保存/重試；Mira/Orca/Devin 缺 binary 先隔離相容層/明確 capability。
B2 75–180 min：C3a/b/c 真 canonical memory CRUD/profile review/scoped retrieval/技能 proposal diff+approve+rollback；Hermes 文檔與合成案例、核心與 UI 分離 writer；已通過部分不重寫。驗跨模型與同案 token/權限縛定。
B3 180–240 min：C4 desktop/mobile 真操作、native QR Android/Mac；真機不可用 DEVICE_PENDING；同 SHA CI、PR merge/release 依既有權限與 gate，保留原 App 回復。缺權限/runtime 繼續不相依工作、記精確 blocker。
B4 持續至可施工完成／實際限額：終局 checkpoint；R09 完成 = 真可操控 UI、同 trust context切換、至少一真 adapter、scoped memory 真復原、各 runtime 真availability、Mac Android/72h 證據。缺任何 gate 誠實未驗；不自動再開第三窗或繞限額。
## 優先順序
P0 已修聊天可靠＋直接操作；P1 Paseo/Magpie真接通＋模型/連線/工單；P2 Memory/skill bounded loop；P3 真設備/72h、Devin/Mira/Orca 探測後整合，不因未安裝單一 runtime 阻塞獨立工程。單一 Hub/SQLite；不建立重複 daemon、帳本或整套前端框架。
