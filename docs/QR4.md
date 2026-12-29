# QR 4 區網直連

[首次設定](手機掃碼.md) · [信任邊界](SECURITY.md) · [Mac 主機與回退](QR3.md)

沿用 QR 3 的 Mac 啟動流程。新的 Android 掃碼入口走受限的手機 API，不經瀏覽器、SSH 或雲端中繼。MD3 綁定完整憑證指紋，定位資料限私人 IPv4。位址改變時 Mac 重新綁定，Android 只在讀取失敗時短暫尋找同一服務，核對指紋後才更新加密儲存的位址。配對和寫入不自動重試。舊版 MD1／MD2 只用舊 loopback 通道，改用直連需重新掃碼。

## 乾淨目錄驗收

1. Python 3.12+ 執行 `python3 tools/acceptance.py unit`，用 JDK 17+ 執行 `python3 tools/check_endpoint.py`。瀏覽器測試使用 `python3 tools/acceptance.py integration` 和 Playwright Chromium。依 [平台表](APP.md) 從乾淨提交建置。
2. GitHub Android 模擬器用虛擬網路的 10.0.2.2 連回 runner，安裝同 SHA APK、影像相機掃碼、強停、重開，核對合成標記。無 adb reverse。這項不涵蓋 Mac 實體介面。
3. M1 用完整歷史工作樹、Python 3.14、opencv-python、Android SDK emulator 和 API 33 default ARM64 映像。設定 ANDROID_SDK_ROOT，platform-tools 加入 PATH。確認 5580 及 19436 空閒，使用允許測試的私人區網。執行 `TEST_PHONE=1 QR2_LIVE=0 TEST_APK=/path/to/client.apk python3 app/check_existing.py`。測試以隔離 R8、合成回執及隨用即棄模擬器直連 Mac。ADB 只用於控制測試裝置。無真實派工。
4. 實體手機請獨立核對掃碼、重開、草稿只存一次、Mac 讀回、撤銷後重新整理失敗。換 IP 自動探索與不同路由器的行為另記。內測簽章不能當正式發布。回退時先備份未送出的內容，撤銷手機授權再換回 QR 3 的兩端安裝包及舊連線方式，保留原主機帳本。

## 失聯時先讀回

失聯時先讀回原工單核對狀態。不自動再派工。

## 舊收件匣與對話

舊版網頁可能會把 `MnemeDock.QR2/Inbox`、內部項目或文件分段列在對話中。請勿編輯或刪除這些記錄。新版只經收件匣入口讀寫內部專案，既有一般對話與自行命名的同名企劃仍可使用。若曾覆寫內部記錄，請保留現場，先在隔離副本核對完整備份與歷史版本。升級不會重寫舊資料，也不會自動修復已損毀的內容。
