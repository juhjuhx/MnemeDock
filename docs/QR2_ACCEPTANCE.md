# QR 2 驗收與交接

> 此頁保留 QR 2 原始版驗收契約。現行 R09-FINAL 候選與實際證據請看 [PR #19](https://github.com/juhjuhx/MnemeDock/pull/19)、[R09-FINAL](R09-FINAL.md)、[BUILD_REPORT.md](../BUILD_REPORT.md) 和 [DEVICE_TEST_REPORT.md](../DEVICE_TEST_REPORT.md)。QR 2 歷史條件不代表目前實體裝置或真實 Agent 已驗。

固定回退點 [QR 1](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.1.0-qr.1) 為 9ebd0e2aab3dd6faa5978babb7701329b03c051d。#9 以 #8 分支為基底。先取完整 Git 歷史，核對預發行標籤和 manifest 的 source，再於乾淨 checkout 操作。裝置僅連自己的主機。

## 能力與責任

|入口|責任及資料|驗收|
|---|---|---|
|Android Phone、Capture|分享純文字、貼上、UTF-8 附件、送草稿和待批准、離線保留加密待確認內容|test_phone、check_phone|
|Mac Existing、local_host|驗證本機既有 Hub，注入 desk.html。外部處理只在 Mac 既有模式開放|check_existing|
|inbox、workspace.plan|原帳本 projects 與 revisions，MnemeDock.QR2/ 前綴保留給收件匣，版本比對，無新排程|test_inbox|
|research|唯讀查詢、完整性核對及來源，無網頁執行|test_research、real_work|
|19435 隔離 Hub|同一套收件匣手動編輯，不連生產 DB。Windows、Linux、iOS Simulator 只連此模式|test_app、各平台 CI|
|原有工單|仍由 dispatch 持有批准與回執，收件匣任務不自動轉工單|完整單元測試|

## 重建

在 Git 根目錄執行，Python 3.12 以上。先依 [建置條件](APP.md) 安裝該平台 SDK。瀏覽器需在專案虛擬環境安裝 playwright，再跑 python -m playwright install chromium，或指定已裝的 CHROMIUM。先確認隔離埠無人使用。

    git merge-base --is-ancestor 9ebd0e2aab3dd6faa5978babb7701329b03c051d HEAD
    git status --short --branch
    python3 tools/acceptance.py unit
    python3 tools/acceptance.py integration --output ../qr2-browser
    python3 tools/acceptance.py macos
    python3 tools/acceptance.py e2e

平台參數可換 android、windows、linux、ios。all 依本機工具鏈執行，未執行項目另列。建包後從 dist 讀 manifest。五平台安裝驗收由 [Native client](../.github/workflows/client.yml) 分別執行。PR 及 ci/qr2/ 前綴分支 push 可觸發。main 未登記 client.yml，因此手動 dispatch 尚不可用。每次從 run 核對 head_sha、results.json、manifest 及 SHA256SUMS。只有 package 成功不代表安裝通過。

## 實際檢查

M1 需完整 R7/R8 歷史、可操作的桌面和 Python 3.14。Android 相機旅程另需 Android SDK emulator、API 33 default ARM64 image、adb、opencv-python，ANDROID_SDK_ROOT 指向 SDK，TEST_APK 指向同 SHA APK，5580 與 19436 必須空閒。首次使用或升級先確認測試簽章是否相容，切勿刪除尚未送達的草稿。詳見 [工作流](WORKFLOW_E2E.md)。

回退時先讀回並保存重要結果，停止隔離實例，移除測試客戶端，重新核對 QR 1 包並安裝。Mac 撤銷後重掃，QR 1 無法操作新收件匣。不要用舊資料庫覆蓋現有帳本。已有記錄留在原 studio 版本中。
