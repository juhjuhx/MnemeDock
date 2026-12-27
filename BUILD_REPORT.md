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
