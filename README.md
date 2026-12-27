# MnemeDock｜同一張工單，從桌面走到手機

[English](#english) · [简体中文](docs/start/zh-Hans.md) · [日本語](docs/start/ja.md) · [五平台 App 建置計畫](docs/PTC-APP-01.md) · [實機工單 #4](https://github.com/juhjuhx/MnemeDock/issues/4)

![MnemeDock architecture: devices reach one private Hub; only the host routes model calls and approves work.](docs/assets/device-hub.svg)

**MnemeDock 是個人的跨裝置工作台，不是雲端同步服務。** 在電腦上討論、在手機上接回對話、建立工單，由主機確認才派給執行器。兩端看同一張工單和回執，不把資料庫或模型憑證搬到手機。主機必須開機且能從私網連到；沒有自動切換模型或追加付費。

### 選對起點

| 用途 | 現在怎麼做 |
|---|---|
| 試目前 main 的 Web 原型 | 用下方指令，開瀏覽器；它不是五平台 App。 |
| 已配置的 M1 主機 | 用既有桌面「MnemeDock 雙端入口 → 開啟現行版」；「隔離驗收」是候選版，不會自動取代正式服務。這些是已配置機器的入口，剛 clone 的 repo 沒有這個桌面資料夾。 |
| Windows／Linux／另一台 Mac | 作為客戶端，經授權私網連同一 Hub；不要在每台機器再啟一份資料庫。 |
| Android 手機 | 已準備 Termux／Widget 配對流程，見 [R8 說明](https://github.com/juhjuhx/MnemeDock/blob/104757caa266d0d66f6473255d2b14a2b5ee9858/docs/R8.md)；需核對版本及 SSH 主機指紋。手機真實閉環未驗。 |
| 想下載原生 App | Windows、Linux、Android、iOS、macOS **是下一輪產物，不是已發布的下載**。驗收與簽章界線見[計畫](docs/PTC-APP-01.md)。 |

### 從零啟動 main

需要 Python 3.11+。在沒有既有服務占用 8435 的 macOS／Linux 測試環境：

```sh
git clone https://github.com/juhjuhx/MnemeDock.git
cd MnemeDock
python3 -m unittest -b
python3 hub.py
```

在同一台主機開 http://127.0.0.1:8435/ ，用終端顯示的臨時碼登入。使用既有主機時不要重啟它。另一台電腦可用已授權的 SSH 連線，例如：

```sh
ssh -N -L 127.0.0.1:8435:127.0.0.1:8435 user@private-host
```

在客戶端瀏覽器開同一個 loopback URL。沒有隧道，手機的 localhost 就只是手機。不要公開 8435、3425 或資料庫；請勿在 Issue 提供登入碼、模型金鑰、私網位址或私人對話。主機私有 DOCK_HOME 內的 orders.sqlite 預設明文儲存，請妥善限制存取。資料匯出不是完整工單備份；切版前做一致性備份並隔離還原。

### 版本與證據

- main Web 原型基準 `14980478`；[R8 工程 PR #1](https://github.com/juhjuhx/MnemeDock/pull/1) 基準 `104757ca`，與已部署主機對應。不要把 PR 當 main。
- 主機回報本機候選 `ad5a7ba6`：離線回歸 147 PASS、HTTP／Chromium、隔離啟停及回退通過。不是正式切換、五平台 CI 或手機真機通過。
- Android／私網 SSH、真模型及真施工工單仍待驗；沒有用 mock 代替這項結果。可查看[主機設定、模型與工單操作](docs/Web-baseline.md)。
- [授權全文](LICENSE)：LicenseRef-MITNC-1.0，並非無附加條款的 MIT。分發前應核對條文及第三方授權。

## English

**One private host, one conversation and one work order across devices.** The Python Hub owns history, approvals and receipts. Magpie handles model routing on the host. An authorized executor runs a confirmed job; refreshing a page must not run it again. The existing web UI remains usable without any native app.

**Run today:** clone this repository and run the Python commands above on a trusted host. Open the loopback URL shown above and use the temporary login code. Connecting from another device requires an authorized private route to the same Hub. Keep credentials host-side. Do not expose local services or upload your ledger. See the [web reference](docs/Web-baseline.md) and [current evidence](https://github.com/juhjuhx/MnemeDock/issues/4).

**Build next:** a shared installable client for Windows, Linux, Android, iOS and macOS, with a host-management mode on the M1 first. Native packages, store approval, signed iPhone device installs and physical multi-device acceptance are **not yet verified**. See [the build matrix, work order and acceptance gates](docs/PTC-APP-01.md). [License](LICENSE).
