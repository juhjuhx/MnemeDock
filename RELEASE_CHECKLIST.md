# QR 2 · [PR #9](https://github.com/juhjuhx/MnemeDock/pull/9/checks)

僅授權測試預發行。核對 manifest.source、五平台安裝及啟動、SHA256SUMS、掃描私密內容、附安裝及回退指南。保留 QR 1。禁止 Stable、合併及替換 Hub。 以候選 SHA 對照 Actions 與預發行說明。

## 以下是歷史紀錄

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
