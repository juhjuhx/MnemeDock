# R09-FINAL · v0.5.1-r09.2 內測預發行檢查

## 當前閘門

- [x] Owner 已授權推送候選、依最新同 SHA 驗收結果整合 main，並建立內測預發行。
- [x] 保留 v0.5.0-r09.1 和 QR 1 等舊預發行作回退參考。
- [ ] 只在 PR #19 最新 head SHA 的全部 required checks 通過後整合。
- [ ] Release 資產須與候選 manifest、SHA256SUMS、source bundle 對上，且掃描沒有 token、私鑰、私人資料庫或原始敏感 log。
- [ ] 發行頁與文件要明示 Android/Windows/Linux 實體設備、iPhone、A770、正式簽章、公證及長時間穩定性仍未驗。
- [ ] Stable release、商店發布及商業散布保持 HOLD。

候選目前以 Internal QA pre-release 交付。它不會替換正式 Hub，也不授予外部宿主或執行器額外權限。真模型的短探測不等於全工作流、免費用量保證或付費授權。


## 歷史發行門檻紀錄（不代表本候選狀態）

# 發行檢查

**MERGE_HOLD · NATIVE_RELEASE_HOLD · COMMERCIAL_NO_GO**

- [ ] 先核對 PR #1、#6 與 main 的祖先關係，#8 以 codex/ptc-app-01 為基底，另比對 #7 文件。不得直接將 #8 當成獨立 main 差異。
- [ ] 既有 Hub 的伺服器版本握手、實際 SSH 目的地與協商指紋核准尚待完成。P0.2 只限受控本機，禁用遠端。
- [ ] 舊版 hosted macOS 取消不列為通過，每次提交分別核對本機與 CI。
- [ ] 獨立回審 P0 diff、同 SHA 產物與連線信任邊界。
- [ ] 核對私網端點及實機驗收，確認同一主機的讀回與權限。
- [ ] 驗 Android、Windows、Linux 的附件、下載與生命週期，iOS 模擬器另記。
- [ ] 複核套件授權、LicenseRef-MITNC-1.0 及第三方散布條件。
- [ ] 另行取得平台正式簽署與公證授權。
- [ ] Owner Release Gate 明確批准。

未過閘門不得合併、替換服務、宣稱可商用或發行。回退只換 QA App，保留原主機與資料。若需重建，依 BUILD_REPORT.md 與交接 manifest 核對版本。

## QR 技術預覽

Owner 已指定透過 GitHub Release 提供預發行測試包。僅上傳已核對的 macOS 內測 ZIP、Android 測試 APK、版本摘要、隧道捷徑與雜湊。禁止上傳本機目錄、實機 QR、配對狀態、私鑰、資料庫與日誌。不變更 main，不作正式簽署、公證或上架。原有正式發行條件不變。
