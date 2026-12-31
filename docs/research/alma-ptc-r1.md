# Alma 取材 / R09 後續 PTC（R1，文件提案）

> 本票只提供實作規格；不啟動或修改任何執行器，不建立新 daemon，不替換已運轉的 R09。以 #16 候選 `2883d70b322110d06287e0a2040c19509b606d1e` 為對照，基線 main `c50b3c60fdbb940efbc1c04c1c7d245b07439a3c`。執行前先由唯一主管重新核查 #16 是否已合併、環境與最新 HEAD、現存 Issue #4 工序；已解決項目只做回歸，不重做。這是獨立 docs-only PR，不是可用功能交付。

## 一、定位

保留 MnemeDock 為使用者的對話、私有記憶、工單、批准與回執入口。Hub/SQLite 是唯一狀態權威；Magpie 只做模型路由；Paseo / Mira / Orca 只做有界執行器。Alma 不是替換品，而是研究樣本：herdr 工作區/終端識別、送出去重、手機連線權限、模型來源可觀測性。禁止把另一個完整聊天資料庫、執行 daemon、遠端中繼、任意終端 RPC 或全量 ACP 網路代理直接嵌入。Devin CLI 由已選定且證實支援的 ACP runtime 提供；不要把聊天模型與執行器混作同一選單或自動轉交上下文。

## 二、直接讀碼證據（固定 SHA）

Alma：[`95894901c6fb24366683bb98f5c90a8e99a6aba4`](https://github.com/yetone/alma/tree/95894901c6fb24366683bb98f5c90a8e99a6aba4)。頂層 [MIT](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/LICENSE)（Copyright 2025–2026 yetone）；各 vendored assets / third_party / packages 必須分別審核。此提案只引用語義與證據，沒有複製程式。後續如引入任何原始碼，先記錄 upstream 路徑+SHA、適用 LICENSE/NOTICE、相容性及來源，勿拷貝資產/圖示、密鑰、內部資料；保留必要授權聲明。

|源碼證據|觀察|MnemeDock 做法|
|---|---|---|
|[send-dedupe.ts L19–56](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/electron/send-dedupe.ts#L19-L56)、[Go contract L28–70](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/server-go/contract/ct_send_dedupe_test.go#L28-L70)|每個 thread + optimisticId 只接受一次，重送原 row ack；測試 streaming 中與完成後共四次，使用者 row=1、steer=0、generation=1。記憶 TTL 30 分鐘、DB row 分層。|沿用 Hub durable `turns.id` + `bindings`；不要複製 30min TTL 當工單批准的有效期。已接受但沒回覆永遠 UNKNOWN，先讀回。|
|[idempotent-requests.ts L1–67](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/electron/idempotent-requests.ts#L1-L67)|HTTP idempotency key 與 replay header。|同 ID、同 payload digest 返回既有結果；不同 payload 直接 CONFLICT，無第二次推論/付費/執行。|
|[herdr coreids.go L3–68](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/server-go/internal/herdr/coreids.go#L3-L68)、[rpc.go L17–46](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/server-go/internal/herdr/rpc.go#L17-L46)|多機器 core/terminal identity；手機 RPC 有 allowlist，但允許 agent.start / pane send / workspace writes。|借 host/runtime/workspace/session 複合身份；不要照搬手機 RPC；僅批准過的窄操作，手機不可任意 shell/key injection。|
|[permission_mode.go L14–78](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/server-go/internal/herdr/permission_mode.go#L14-L78)|每 pane 原生 ask/bypass 模式與 observed state。|顯示已配置與實測權限，不將 runtime bypass 映射成 Hub owner approval。|
|[phoneproof.go L10–47](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/server-go/internal/mobilerelay/phoneproof.go#L10-L47)|隧道覆寫外部同名 proof，process secret / constant-time compare；team host tunnel 不授同權。|QR4 維持目前配對、主機身份、scope；remote header 永不能提升身份。|
|[relaye2e/crypto.go L1–36](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/server-go/internal/relaye2e/crypto.go#L1-L36)、[relay-server README L1–9,31–54](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/relay-server/README.md)|ECDH+code/transcript key confirmation+AEAD；另 repo alma-relay，官方公共 relay 帶帳號 token 閘與通知服務；三組整合測試。|只當後續可選跨網研究，不啟用外部 relay、UPnP、任何公開入口；不承諾已具 E2E。先把現有私人網路 QR4 真機驗收。|
|[magpie-provider.ts L20–29](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/electron/magpie-provider.ts#L20-L29)、[provider-icon.ts L9–25](https://github.com/yetone/alma/blob/95894901c6fb24366683bb98f5c90a8e99a6aba4/electron/provider-icon.ts#L9-L25)|Magpie loopback:3425 被正規化到唯一 provider id；識別 icon 不等於已連線。|不採 Alma 的 provider DB；MnemeDock 顯示來源、catalog 時間、requested/actual、證據，固定 allowlist host，不由手機任意輸入 URL/credential。|

MnemeDock 候選的實讀：
- [hub.py L518–621](https://github.com/juhjuhx/MnemeDock/blob/2883d70b322110d06287e0a2040c19509b606d1e/hub.py#L518-L621)：ask 在 BEGIN IMMEDIATE 中先讀 `turns`+binding、freeze model/revision/context、持久化 before I/O；stream、ask 皆進同一函式（L891–910,959–963）。應保留，只補角色/route/context 漂移與同 ID readback。
- [hub.py L794–843](https://github.com/juhjuhx/MnemeDock/blob/2883d70b322110d06287e0a2040c19509b606d1e/hub.py#L794-L843)：固定 POST /api，Host/Origin/Bearer 驗證，host 與 read-only 限制；不要新開 /api/herdr/rpc。
- [continuity.py L10–41,70–87](https://github.com/juhjuhx/MnemeDock/blob/2883d70b322110d06287e0a2040c19509b606d1e/continuity.py)：job_links operation UNIQUE、host identity、retries、prefs/revision、cursor paging。不得新增第二套 turn ledger。
- [operator_sources.py L116–159,193–231,263–323](https://github.com/juhjuhx/MnemeDock/blob/2883d70b322110d06287e0a2040c19509b606d1e/operator_sources.py)：固定 loopback gateway、無 redirect / proxy，catalog 探測，probe 持久化 UNKNOWN 先於網路、原 ID 查回；有 role、source、last_reply、requested/actual。探測無憑證；若真 gateway 需授權應回報授權需求，不能因此偷偷複製 key。
- [operator_paseo.py L22–60,155–219,229–268](https://github.com/juhjuhx/MnemeDock/blob/2883d70b322110d06287e0a2040c19509b606d1e/operator_paseo.py)：Paseo 0.23.0，qa/qa-1、固定 prompt、隔離 socket、relay/tailscale 關閉，唯一 label lookup、claim 消耗後才 dispatch，readback 經核對 workspace/runtime/provider，idle 不等於工單驗收。現在只證明 offline synthetic diagnostic，沒有 real ACP/Devin 模型，不得改稱已完成。
- [main dispatch.py](https://github.com/juhjuhx/MnemeDock/blob/c50b3c60fdbb940efbc1c04c1c7d245b07439a3c/dispatch.py) 已有 digest/gate/decide/consume/inspect；main 沒有 operator_paseo.py（新功能在 #16 候選）。本票依賴 R09 既有工作，禁止把候選檔硬搬回舊 main。

## 三、分工 / 交付（主管先拿同 SHA 回執，再執行）

|PTC|角色 / 單寫範圍|明確 TODO|通過門檻|
|---|---|---|---|
|A0|Astra 主管 / docs only|刷新 #16, #4, main, release, CI；選定唯一執行 host；列現有 runtime version、可執行檔/daemon read-only status，不開 daemon；固定測試 repo 與 synthetic fixture；更新 scope/owner gates|有 source SHA、版本、可達性；UNKNOWN/NOT_EXECUTED 不得轉綠；無重覆派工|
|A1|OpenCode / hub.py, continuity.py, test_chat_route.py, test_continuity.py|把 UI 的 optimistic pending bubble 綁定既有 32 hex `id`；在 `ask`/ `stream` 共用原有 durable ledger 下測試跨 app、連網/斷線、並發、重啟；保留 explicit retry_of one replacement；凍結 requested model, gateway, conversation, mode, attachment digest, approved context|同 ID 四送只一列、一模型請求；ID 同 payload 回已存結果/UNKNOWN；改 payload/model/ctx 拒絕，不再發擬真派工；新 ID 需明確操作|
|A2|OpenCode 或 PI（不同 worktree） / operator_paseo.py、operator_probe.py、dispatch.py、相關 tests|維持 existing qa diagnostic；設計統一 adapter boundary，下述契約先做 read-only discovery，再做單一真人授權測試。Mira/Orca 僅按已驗 CLI 版本映射，不虛構 flags；Devin ACP 診斷/mcp config 是選配；不要加新 provider backend|真實 runtime lookup、固定 label 或 durable mapping、exact once；沒有可查 operation ID 就標 unsupported，不得 PTY 模擬成成功|
|A3|Antigravity 或 DeepSeek UI / index.html、desk.html、app client UI scripts|現有 /api 不變；桌面左欄 thread list 260px、中央 max-width 920px、右側 details drawer 360px；手機 360/390/412：single-column + drawers，最小 hit target 44×44px、gap 8/12/16、padding 16、line-height 1.5、use env(safe-area-inset-bottom)、keyboard scroll/compose sticky；visible provider chip：catalog、requested/actual、permission/receipt，不在 status chip 暴露 secrets；顯示 pending/resuming labels 而非重送按鈕；ARIA & reduced-motion|桌面 1024/1440 和 Android 360/390/412 screenshots，keyboard focus/rotation/resume；一次點擊 session switch/show source/review; 不出現重疊、水平溢出|
|A4|Hermes / 文件、測試矩陣；獨立審查 agent 不改碼|QR4 安全回歸：同一私網重連、換網失敗保護、睡眠/重啟、撤銷、偽造 Host/Origin/proof 全拒絕；只保留 hash-bound receipt，不收集 token/私有對話；真 Android 與同 model 已批准 probe|手機真機、實際 Magpie 來源與 requested/actual、真 runtime receipt 各獨立證據，GitHub CI 同 SHA；缺設備或批准即 DEVICE_PENDING/OWNER_PENDING|

A2 與 A3 不同 worktree 並行；A1 先定 contract，A2 若需要同 dispatch.py 由唯一主管序列化整合。A4 independent review 不與 writer 同人。主管只合併後再派，使用 GitHub Actions 跑常規 CI，不重複完整本地編譯。沒有真機或 owner approval 先停在已提交的測試／規格，不跳過 gates。

## 四、接口和權限，不新增第二套 API

沿用 POST `/api` 的 op union：
- read-only `identity, conversations, history, turn, jobs, inspect, sources(action=list), executors(action=list), events`，依現有 host/scope 規則（不要為了 UI 開放 private memory）。
- `create, edit_thread` 用已授權會話 scope、revision compare-and-swap；`ask, stream` 只使用 stable turn id，重連只讀 turn/歷史；不允許 client 發 endpoint、argv 或任意 repo path。
- `sources(action=refresh)` 固定 gateway; `role/disable/probe` 按 operator_sources 的 admin+confirmed；probe 每個 operation 一次，保存 requested, actual, checked, HTTP, cost=null、status（UNKNOWN / FAILED / MISMATCH / OK）。
- `decide` 核對 job_id+ticket+code、digest、repo/base SHA、host/adapter identity、workspace、provider/model、role/scope/budget/skills/operation，不一致須新批准。readback 不 consume、不 launch。不得將任意 herdr RPC 暴露給手機。
- adapter contract（提案，不是已存在 endpoint）：`discover() -> {adapter, version, configured, observed, capabilities, status}`; `lookup(bound_operation) -> {status, external_session, phase, receipt_digest}`; `submit(bound_envelope, consumed_claim) -> {status, external_session?}`。Hub 先持久化批准與 UNKNOWN、消耗 claim；runtime preflight 只讀；send 一次，再 lookup。每個模型/執行器選擇只作用於下一個 operation，無隱性 failover。外部 session identity 綁 host + daemon/server + workspace + adapter + runtime session + op，而非顯示名稱。
- Paseo：沿既有 label `mneme_operation` / `dock_job`；唯一匹配、核對 server/provider/model/workspace/cwd。真 provider 的 CLI flags/ACP 注入能力先實讀本機 help 與對應版本官方文件，且禁止用已有私人 session 做測試。Mira/Orca：無 durable label 時用 Hub 已存外部 session 並核對 host/branch/repo；無法確認唯一 mapping 時 UNKNOWN，禁止重送。Alma/herdr 不列入預設 executor，先只研究 read-only capability / operator view；未來另 ADR 才能決定是否加 adapter。
- Devin CLI：在已驗 ACP provider 的隔離 worktree 以最小測試 repo 發一次無秘密 prompt；驗返回模型、session、receipt、上下文恢復。不要假定支援所有 model/MCP/session 設定。Magpie model selector 與 Devin runtime 選擇保持兩列。

## 五、真實驗收矩陣

|Case|所需證據/預期|
|---|---|
|S01|100ms/15s/90s delayed ack，stream 中 resend 2 次+完畢後一次；同 turn row、實際 provider request 計數=1。|
|S02|I/O 前／I/O 後 ACK 遺失、Hub 重啟及手機 force stop；UNKNOWN 僅 lookup；approval gate consumption=1，runtime submit=1 或 0，絕不補送。|
|S03|同 ID 改 prompt、model、context digest、host、workspace、permissions：拒絕，runtime request=0；雙 label 與假 receipt 均不當完成證據。|
|S04|Magpie 真實 GET /v1/models 回 timestamp/允許名稱；一次已批准 synthetic `Reply only OK.` probe，實際模型和 requested 可比較；401/429/timeout 顯示而非 fallback；不記 API keys。|
|S05|真實 Android 掃碼、啟用目前 scope、接回原 Hub 歷史；背景、force stop、旋轉、重連、網路切換、撤銷，原工單同 ID 可讀回且新增派工=0。公開 Wi-Fi 不開放；跨網不可達照實。|
|S06|Paseo/Mira/Orca/Devin 按各自 capability 分別驗證 real create/list/lookup 僅在已批准測試 repo，記外部 session ID、git diff/commit、exit/evidence/hash；provider entitlements 不明=OWNER_PENDING。合成 fake runner 為 diagnostic 不等於 real model。|
|S07|靜態 UI mock + 真手機操作分開列，操作模型/會話/sidebar/source picker，不輸入 raw API key；保留既有 QR4 驗收證據與單一 Hub/SQLite。|

回執模板：base/head、worktree、writer/independent reviewer、adapter/version、approved scope + operation ID（無 token）、expected/actual identity、same-ID DB/dispatch counts、test command/run URL、SHA256 of artifacts、CI status、NOT_EXECUTED / blockers。主管將實際收據連回 #4，不自動合併、不發佈；所有 build artifact 經 GitHub 實際驗核後才清本地殘留。

## 六、決策
優先取材 A1/A2/A3；不要 fork Alma 整體。Alma 自帶 native app + Node/Go 服務 + herdr + relay 的完整架構，會重疊 MnemeDock 已有元件。若後續真的需要跨網 relay，只另開 ADR：資料所有權、E2E 金鑰輪替/撤銷、無 plaintext 中繼證據、雙端認證與 abuse rate limit、fail-closed、真 Android/跨網運行、維護與授權成本。未通過前不進主線。

本輪僅靜態源碼查閱與文件交付；沒有執行 Alma、沒有安裝任何工具、沒有實機或 live provider 測試。
