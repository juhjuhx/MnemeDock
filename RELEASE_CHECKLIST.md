# 發行檢查

**MERGE_HOLD · NATIVE_RELEASE_HOLD · COMMERCIAL_NO_GO**

- [ ] 獨立回審 P0 diff、同 SHA 產物與連線信任邊界。
- [ ] 核對私網端點及實機驗收，確認同一主機的讀回與權限。
- [ ] 驗 Android、Windows、Linux 的附件、下載與生命週期，iOS 模擬器另記。
- [ ] 複核套件授權、LicenseRef-MITNC-1.0 及第三方散布條件。
- [ ] 另行取得平台正式簽署與公證授權。
- [ ] Owner Release Gate 明確批准。

未過閘門不得合併、替換服務、宣稱可商用或發行。回退只換 QA App，保留原主機與資料。若需重建，依 BUILD_REPORT.md 與交接 manifest 核對版本。
