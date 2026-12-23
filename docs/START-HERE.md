# [請先閱讀新版工作台手冊](WORKSPACE.md)

# MnemeDock 雙機使用手冊

[下載測試版 ZIP](https://github.com/juhjuhx/MnemeDock/archive/refs/heads/ptc/task/mobile-hub/r3.zip) 後解壓。每台需要 [Python 3.11+](https://www.python.org/downloads/)，Windows 安裝時啟用 py 或 Python PATH。服務不需要 pip 或 Docker。若 OS 阻擋未簽署腳本，檢查來源後在解壓目錄用 python3 launch.py 或 py -3 -X utf8 launch.py，無須關閉系統保護。

|用途|macOS|Windows|Linux|
|---|---|---|---|
|啟動或連線|Start.command|Start.cmd|sh Start.command|
|重設角色、模型及 API|Setup.command|Setup.cmd|sh Setup.command|
|接單，僅主機|Work.command|Work.cmd|sh Work.command|

## 1. 選一台常開主機

選 Magpie、Git 和 OpenCode 已裝好的電腦。主機不可休眠。首次 Start 選 1。沒有設定模型也可以瀏覽或建草稿。下列為示例，不會自動建立群組。

|提示|建議填法|
|---|---|
|API base|預設 http://127.0.0.1:3425/v1，服務會附加 /chat/completions。核對當前閘道路徑。也支援信任的 HTTPS OpenAI Chat Completions 相容端點。|
|聊天模型|從閘道抄錄實際 ID，例如 group/chat。|
|GitHub|juhjuhx/MnemeDock。在主機用自己的 [GitHub CLI](https://cli.github.com/) 確認 gh auth status，建議唯讀權限。|
|審查|例如 group/review。確定整組供應者皆可接收程式碼才選 y。每次傳送前仍需確認。|
|施工|例如 group/build。核對 [Magpie 的 OpenCode 設定](https://usemagpie.ai/docs/opencode-models) 和 OpenCode 的 /models。清單若顯示 magpie/group/build，這裡只填 group/build，provider 填 magpie。|
|執行工具|預設 [OpenCode](https://opencode.ai/docs/cli/)。可選 [Codex CLI](https://developers.openai.com/codex/noninteractive/)，此時施工模型填該 CLI 支援的 ID，沿用其帳號，不經上述聊天 API。更換後重建草稿。|
|搜尋|按 Enter 啟用免費多來源，選 0 停用，選 1 只查中文維基百科，選 2 用 [Brave Search](https://api-dashboard.search.brave.com/documentation/services/web-search) 查網路，可能計費。|
|API 金鑰|有需要才選 y，每次啟動隱藏輸入。不可填在 API URL。Brave 金鑰獨立輸入。|

保留終端，開 http://127.0.0.1:8435/ ，輸入終端 Login 後的暫時碼。每次主機重啟更新。不要在公開留言貼出登入碼。Setup 前先關閉原 Start。非機密設定在 ~/.mneme-dock/profile.json，對話與工單明文保存在同目錄 orders.sqlite。暫時碼屬單人共享工作區，沒有多人帳戶。模型帳號在 Magpie 管理。更換聊天 endpoint 不會改寫 CLI 的 provider。更換 provider 必須在 OpenCode 預先配置，不能以路由名稱推斷模型有工具能力。

## 2. 第二台及手機

主機需先有可登入的 SSH 帳號，外出使用既有私人 VPN 或同一私網。不要把 8435、3425 或 SSH 開到公網。第二台 Start 選 2，填 user@host，例如 me@home-mac。核對 SSH 指紋後登入。若密碼輸入超過三秒，回到瀏覽器重整。每台都用主機相同登入碼，鍵入同一對話名按載入對話。第二台不需要另外跑模型。

手機在 SSH 客戶端設定 Local Forward，手機監聽 127.0.0.1:8435，目標為 SSH 主機所見的 127.0.0.1:8435。連線後用手機瀏覽器開 http://127.0.0.1:8435/ ，選「加入主畫面」。這是網頁捷徑，非 APK 或離線應用。手機切背景若 SSH 被暫停，要重新連線才可用。Android 可用 [Termux](https://github.com/termux/termux-app) 與 [Termux:Widget](https://github.com/termux/termux-widget)，在具備 openssh 的 Termux 執行以下任一方式。

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8435:127.0.0.1:8435 user@host
```

或將包內 MnemeDock.sh 複製至 Termux 的 ~/.shortcuts/MnemeDock.sh，執行 chmod 700 ~/.shortcuts/MnemeDock.sh，透過 Widget 啟動。首次輸入 SSH 位置，以後保存在 ~/.mneme-ssh-target。手動前景轉送按 Ctrl+C，Widget 版用 mneme --stop 斷線。手機無需保存模型金鑰。

## 3. 第一輪驗收

1. 聊天送「只回答 OK」，查看實際回報的模型，再換裝置載入。同名對話留在主機。舊紀錄與其他模型仍可查看，只有相同 API 和模型的新版本紀錄會自動帶入。路由群組內成員改變時請另開新話題。
2. 輸入「國立中山大學」，按查資料。預覽後只送查詢詞。選來源附到輸入框，補上問題再傳送。按整理待辦會加入格式要求，模型符合格式時直接勾選。本頁勾選狀態不持久化。
3. PR 分頁填 juhjuhx/MnemeDock、1。先取證，確認內容和供應者，才按模型審查。超過證據上限會拒絕，不等於審查通過。
4. 從問題、回答或 PR 轉草稿。用自己的小型測試 repo、40 位 SHA、明確目標儲存。工單按重新整理，再選送到主機待辦。此時可撤回，沒有啟動模型。
5. 主機使用獨立受限帳號與乾淨 checkout，核對 origin、HEAD，建立 dock/ 開頭的本機分支，例如 git switch -c dock/first。開 Work，選序號，填工作區絕對路徑。檢查終端顯示的模型、任務、分支和預算後，輸入完整 Job ID。可從手機另一條 SSH 終端在主機執行 python3 launch.py --work 完成同樣的人工確認。勿讓不可信代理接觸個人金鑰、私有資料或完整主機權限。
6. 回工單按重新整理。TURN_ENDED 只代表程序正常退出。tracked_diff 不包含未追蹤新檔，另查 git status、git diff、測試與 PR。失聯或 UNKNOWN_EXTERNAL_STATE 先查 CLI session 和工作目錄，不重送、不自動 merge。停止 Start 不保證 agent 已停止。

## 維護

更新前停寫，備份整個私人資料目錄。舊程式目錄保留，解壓新版本另開 Start，請勿同時執行兩套。改回上版前核對帳本與在途任務。一般失敗按順序檢查 Python、SSH、主機是否睡眠、8435 是否占用、登入碼、模型 ID、endpoint 和帳號額度。切勿停掉現有 3425 來跑 smoke.py。測試只在隔離環境執行。
