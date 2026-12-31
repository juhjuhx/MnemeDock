# R09-FINAL · v0.5.1-r09.2 建置回報

候選來源為 [PR #19](https://github.com/juhjuhx/MnemeDock/pull/19)。精確來源 SHA、tree、平台套件名稱與 SHA-256 以同一預發行中的 `BUILD_MANIFEST.json`、各平台 manifest 和 `SHA256SUMS` 為準。Actions artifact 會到期，長期下載入口只用 GitHub Pre-release。

## 本輪直接驗證

- 本機 `python3 -m unittest -b`：本候選執行 280 tests PASS，28.266 秒。文件變更後的同一候選也已重跑。
- 本機 `python3 app/build.py verify`：隔離 Hub 的啟停、附件取消/檔案類型/移除、狀態、下載、連線設定及同一工單回讀 PASS。
- 本機 Playwright 整合旅程：1440px 桌面與 390px 窄觸控版 PASS，使用合成 fixture；四張畫面位於本機交接證據，不含私人資料。
- Native Client CI 對五個目標各有 build、package、install、launch、smoke、remove 結果；另有通用 checks 和五宿主 isolated replay。每項必須查看 PR #19 目前 head SHA 的實際 run。
- 在乾淨暫存目錄驗證 source bundle 與五個平台 artifact manifest、SHA-256、stage 結果；macOS app codesign 結構驗證 PASS。ad hoc 簽章不等於 Developer ID、公證或商店簽署。

## 產物與限制

從 [v0.5.1-r09.2 發行頁](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2) 下載。只安裝符合平台的 Internal QA 套件。iOS 是 Simulator app；Android 是 Emulator CI，不代表實體裝置。Windows/Linux 是 hosted runner 安裝及 smoke，不代表實體桌面。正式 Hub 不會由此套件自動升級或替換。


## 以下是歷史紀錄

# P0 建置紀錄

| 核對對象 | 證據 |
|---|---|
| M1 macOS 15.8.1 arm64 | Python 3.14.5、Git 2.39.5、gh 2.106.1 |
| 安裝重現 | [PR #6 舊產物](https://github.com/juhjuhx/MnemeDock/actions/runs/52101790898/artifacts/17973337823) · 284046e4d6102b8cae5667aa1807c3cd42bef6f3 |
| 外層 ZIP | 523b127d7e1f1e757b38060e3e7f779db1cdbdbcf61684c5fbc21b0675e0f001 |
| 內層 ZIP | d9752163c0f1a0aed0f72b058beb4693273d623853d1c8cbc7048d1dda8c6ff1 · 216422 bytes |
| Bundle | io.github.juhjuhx.mnemedock.internalqa · 0.1.0 · 僅 ad hoc |
| 本次父版 | 7e6c42638805f1a9e2554bc002150a01382ff559，含 Mac 選檔委派 |
| 文件參照 | PR #7 c6665937148d657e062c107f121e53a50452be9a |
| P0 | 以此檔所在提交與建置 JSON 的 source 核對。封包外的 SHA256SUMS 綁定本次實際產物。 |

從乾淨分支根目錄執行以下指令。verify 要求隔離埠空閒，check_existing 需要完整 Git 歷史。HTTP 和瀏覽器測試請用獨立資料目錄、替身服務及已安裝的 Chromium。

```sh
git rev-parse HEAD HEAD^{tree}
git status --short --branch
python3 -m unittest -b
python3 smoke.py --http-only
python3 smoke.py
python3 app/check_existing.py
python3 app/build.py verify
python3 app/build.py macos
git diff --check
```

同版 Swift 與 WebKit 測試已在 M1 通過。實際命令、退出碼、雜湊及資料隔離範圍見該次交接包。ZIP 時間、建置工具與 QA 簽章會影響重建位元組。

## QR 預發行驗收

Mac 使用 Python.org 3.14 與 macOS Swift 工具鏈。Android 使用 JDK 17、API 35、build-tools 35.0.0。建置程式從 Maven Central 取得 ZXing Core 3.5.3 並校驗 SHA-256，也可將 ZXING_JAR 指向本機同版 jar。金鑰為一次性內測簽章。勿上傳本機測試目錄或手機授權資料。

```sh
python3 -m unittest -b test_phone test_local_host
python3 app/build.py android
```

Mac 跨端整合測試另需 OpenCV、Android Emulator 與 API 33 default arm64-v8a 映像。將 ANDROID_SDK_ROOT 指向包含該映像的 SDK，讓 adb 可從 PATH 呼叫，確認 19436 和模擬器 5580 空閒。使用新建的暫存 AVD，內部以 adb reverse 替代私網。測試用 QR 僅在一次性合成目錄內產生。執行前請確定 TEST_APK 是自己剛建好的測試 APK。

```sh
TEST_PHONE=1 TEST_APK="$PWD/你的測試包.apk" python3 app/check_existing.py
```

這項檢查會執行原生掃碼、Keystore 重開、既有工單及合成回執讀取、撤銷與解除安裝。正常模式的附件測試仍須另跑。Android 讀取頁與掃描畫面阻擋螢幕截取，測試從合成 UI 比對欄位。
