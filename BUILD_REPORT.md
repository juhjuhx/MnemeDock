# QR 2 · [PR #9](https://github.com/juhjuhx/MnemeDock/pull/9/checks)

乾淨 checkout 依 docs/QR2_ACCEPTANCE.md 重建。五平台各自保留 14 天的套件與 results.json。未通過的階段不得用先前建置補算。 以候選 SHA 對照 Actions 與預發行說明。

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
