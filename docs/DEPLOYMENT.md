# 部署路線圖與換機演練

2026-12-23 決策。現階段只跑本機版。C1、C2、C3 是可分別採用的未來選項，沒有建立雲端資源。維持一份可寫資料庫。程式、模型推論、資料儲存與施工可分開選址。

## L0 現行方案 · 兩條 SSH 路徑

A770 跑 MnemeDock 和 Magpie。M1 平常當瀏覽器客戶端，必要時可當 SSH 跳板。手機經私人網路連入，瀏覽器只開 http://127.0.0.1:8435/ 。服務核對 Host、Origin 和 Login，請保留同一埠和位址。防火牆只允許自己的私網裝置 SSH，禁止直接公開 8435、3425、11434、6333。使用獨立低權限帳戶，核對兩台主機的 SSH 指紋。原始碼與密鑰不放跳板。

1. 按 [多裝置手冊](WORKSPACE.md) 啟動 A770，讓 M1 連回它。手機直連 A770 時只需這台主機在線。
2. 選配第二條路徑。M1 需開啟限本人帳戶的 SSH 登入並能連 A770。M1 不必跑另一個 Web 服務。下列範例加在手機 ~/.ssh/config，替換私網主機名和使用者。勿覆寫既有設定。不用轉送 SSH agent。

```sshconfig
Host dock-direct
    HostName a770.internal
    User desk
Host dock-mac
    HostName m1.internal
    User mobile
Host dock-via-mac
    HostName a770.internal
    User desk
    ProxyJump dock-mac
```

3. 以 `ssh -G dock-via-mac` 檢查最終主機和跳板。用 `ssh desk@dock-via-mac` 初次核對後 exit。Termux 用 `mneme --setup` 填 desk@dock-direct。換路徑先 `mneme --stop`，再 `mneme --setup` 填 desk@dock-via-mac。兩條路徑不能同時搶手機的 8435。測試時用同一對話名驗證讀回，SSH 斷線只重連，不重發上一筆模型請求。
4. A770 關機會使兩條路徑都失效。短期離線可將個人內容搬到 M1，需讓 M1 有獨立 API 連線。搬家期間停止舊端寫入，舊工單留在原主機，不自動轉移。跨機排程與自動故障接手尚未實作。

## 可立即演練的內容搬移

使用本版或後續相容版本，僅接受自己建立的可信資料庫。先停寫、核對未完成程序，保留原私人目錄的離線加密備份。搬移指令從執行端的 DOCK_HOME（預設 ~/.mneme-dock）讀取。輸出必須是全新目錄，上層需存在。使用同一版本於兩端執行。以下 A770 和 M1 都在專案目錄。

```sh
# A770 Linux，使用尚未存在的輸出目錄
./mneme --export-personal "$HOME/mneme-out-01"
# M1，先建立全新接收目錄，再透過私人 SSH 取回
mkdir -m 700 "$HOME/mneme-in-01" &&
scp desk@dock-direct:mneme-out-01/orders.sqlite "$HOME/mneme-in-01/" &&
./mneme --import-personal "$HOME/mneme-in-01" "$HOME/mneme-test-01"
DOCK_HOME="$HOME/mneme-test-01" ./mneme --setup
```

M1 上的 dock-direct 需另設 SSH 別名，或改成實際私網位址。測試還原時選主機 1，勿開啟另一條占用 8435 的隧道。以後使用此資料目錄仍需帶 DOCK_HOME。Windows 主機用 PowerShell 執行 `.\mneme.cmd --export-personal "$HOME\mneme-out-01"`。傳檔後比對 SHA256，Linux 用 sha256sum、Mac 用 shasum -a 256、Windows 用 Get-FileHash。確認兩端匯出和匯入筆數、抽查最近對話、附件及兩版企劃，確認工單為空。

只搬已有結果的對話、請求綁定、圖片、企劃和舊稿。原文可能含私人內容。輸出為明文，必須保存在加密儲存區，不提交 Git 或上傳公開服務。未搬移登入設定、工單、授權、差異、執行回執、外部記憶來源、索引和模型。換機後須重設路由，重新掛接可信來源並重建向量。舊對話可見，但切換 API 或模型會限制送給新模型的歷史。此功能不能替代完整備份。回退時先停新端，保留新寫入的另一份匯出，再回到原主機，沒有自動合併。

## C1 只做異地備份

適用於擔心硬碟故障，無法解決關機使用。先用空白測試帳戶演練。將私目錄完整備份與上述可攜副本分開。停止寫入後備份，保留檔案權限、SQLite 相關日誌、專案和原始記憶資料各自版本。用 [restic](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html) 在主機加密後送私有物件儲存，金鑰另存離線。規劃每日一次，保留七個日版、四個週版，每月隔離還原。完整還原前封鎖網路與 CLI，查對所有執行狀態及過期授權，禁止自動重播。估算每月儲存 GB × 單價，加 API 請求、版本、取回與網路費。

## C2 推薦的常在線方案 · 雲端聊天，本地施工

條件是 A770、M1 都關機時仍需聊天，且願意讓指定資料保存在雲端。雲端主機只做 Web、SQLite 與路由，不部署 GPU。選用能獨立於家中 Magpie 運作的 API。私人 repo、影片原檔、向量原庫和施工憑證預設留在本機。聊天與圖片若要求雲端常駐，雲端 VM 擁有者及服務程序能接觸明文，磁碟加密不能消除此信任。對敏感資料維持 L0。

|階段|施工|驗收與停止條件|
|---|---|---|
|C2.0|在隔離 Linux VM 配低權限帳戶、私網 SSH、加密磁碟、更新與費用告警。服務仍只聽 127.0.0.1。|沒有對外的 Web、模型或資料庫埠。CLI 不得直接在雲端啟動。|
|C2.1|使用同版原始碼與新 DOCK_HOME，在 SSH 終端先跑前景版，用合成對話驗證。手機與兩台電腦改 SSH 到 VM。|兩台家用機關機仍可聊天。API 無額度時明確報錯。只用模擬資料完成重啟、復原與斷線。|
|C2.2|增加無瀏覽器啟動、受限登入碼交付、裝置撤銷和工作階段到期，再交服務管理器啟動。禁止把 Login、API key 寫入中央日誌。|驗證撤銷、重啟、併發及費用限制。失敗維持前景試驗。|
|C2.3|另建出站 worker 協定。A770 或 M1 主動領任務，工作區、用途、模型、額度、到期和唯一執行 ID 綁定。每個工作區只允許一位執行者。|本機不在線僅排隊。租約失聯保留未知狀態，先查對再重派。未經批准不傳原文與差異。現行 --arm 只支援同一主機帳本。|
|C2.4|停舊端寫入，用上面的個人內容搬移演練。核對資料及備份後再切 SSH 別名。|保留原端至少一個回退週期。切回前停雲端並匯出新增內容，禁止同時寫入。|

以 [AWS Lightsail Linux/Unix 一般用途](https://aws.amazon.com/lightsail/pricing/) 2026-12-23 所查公開標價做預算範例，1 GB / 40 GB 每月 US$7，2 GB / 60 GB 每月 US$12。建議從 2 GB 做合成測試，未做實際容量保證。另計區域、備份、稅、超額流量、模型、搜尋和生圖。每月記錄 API 實付、儲存增量、可用性與等待本機上線時數，先訂支出上限再核准試用。告警不等於硬性停費。

## C3 完全脫離本機

另建隔離的一次性施工環境、唯讀 GitHub App、獨立工件儲存及明確的運算上限。先用公開測試 repo 完成無憑證流程，再評估私人 repo。大型媒體以授權短效連結存取。單人服務仍可使用同機 SQLite。需要多副本寫入才規劃 PostgreSQL、物件儲存與向量索引遷移，禁止用雲端同步盤讓多台主機共同開啟可寫 SQLite。成本需加入 worker 時數、儲存與下載費。須另案授權。

參考 [OpenSSH](https://man.openbsd.org/ssh)、[SQLite 網路使用限制](https://sqlite.org/useovernet.html)、[一致備份](https://sqlite.org/backup.html)。本次沒有開通 VM、搬出私人資料、啟用備份排程或修改網路設定。
