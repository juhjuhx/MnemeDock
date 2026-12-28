# MnemeDock｜同一張工單，從桌面走到手機

QR 2 內測 · [驗收與回退](docs/QR2_ACCEPTANCE.md) · [收件匣操作](docs/WORKFLOW_E2E.md) · [權限](docs/SECURITY.md) · [限制](docs/KNOWN_ISSUES.md) · [研究](docs/RESEARCH.md)

[English](#english) · [简体中文](docs/start/zh-Hans.md) · [日本語](docs/start/ja.md) · [五平台 App 建置計畫](docs/PTC-APP-01.md) · [實機工單 #4](https://github.com/juhjuhx/MnemeDock/issues/4)

![MnemeDock architecture: devices reach one private Hub; only the host routes model calls and approves work.](docs/assets/device-hub.svg)

**MnemeDock 是個人的跨裝置工作台，不是雲端同步服務。** 在電腦上討論、在手機上接回對話、建立工單，由主機確認才派給執行器。兩端看同一張工單和回執，不把資料庫或模型憑證搬到手機。主機必須開機且能從私網連到；沒有自動切換模型或追加付費。

### Android 掃一次，之後開啟就能讀回

[下載預發行測試包](https://github.com/juhjuhx/MnemeDock/releases) · [第一次設定和撤銷](docs/手機掃碼.md)

先設定私人通道。Mac 登入既有 Hub 後按「配對手機」，Android 在 App 內掃一次。下次點 Widget 可重新開啟隧道和 App。不需要輸入 PID。QR 2 手機能保存草稿及送交主機批准，不會自動派工或呼叫模型。

### Mac 連回原主機

[下載、建置與實機試用](docs/LOCAL-TRIAL.md) · [建置核驗](BUILD_REPORT.md) · [裝置紀錄](DEVICE_TEST_REPORT.md) · [發行限制](RELEASE_CHECKLIST.md)

Mac P0.2 的「連線既有 Hub」只支援[指定的同機部署](docs/LOCAL-TRIAL.md)。請核對完整程序、工作目錄和版本，確認符合後才在本機輸入 Login。外部 SSH 轉送一律拒絕。原主機的資料、外送和批准權限仍然有效。沒有遷移或啟停原服務。19435 的「啟動隔離 Hub」只供合成試用。舊版 284046e4、7e6c4263 以及其他平台原生殼沒有這個 Mac 入口。

### 選對起點

| 用途 | 現在怎麼做 |
|---|---|
| 試目前 main 的 Web 原型 | 用下方指令，開瀏覽器；它不是五平台 App。 |
| 已配置的 M1 主機 | 用既有桌面「MnemeDock 雙端入口 → 開啟現行版」；「隔離驗收」是候選版，不會自動取代正式服務。這些是已配置機器的入口，剛 clone 的 repo 沒有這個桌面資料夾。 |
| Windows／Linux／另一台 Mac | 作為客戶端，經授權私網連同一 Hub；不要在每台機器再啟一份資料庫。 |
| Android 手機 | 已準備 Termux／Widget 配對流程，見 [R8 說明](https://github.com/juhjuhx/MnemeDock/blob/104757caa266d0d66f6473255d2b14a2b5ee9858/docs/R8.md)；需核對版本及 SSH 主機指紋。手機真實閉環未驗。 |
| App 內測 | [建置及配對](docs/APP.md) · [Actions 測試包](https://github.com/juhjuhx/MnemeDock/actions/workflows/client.yml) · [每個 SHA 的核驗紀錄](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8114309001) |

### 本分支的隔離模式

從乾淨 checkout 執行 `python3 app/build.py macos`，解開 dist 內的 zip。Mac 按「啟動隔離 Hub」，在配對頁輸入主機顯示的識別碼。隔離模式使用 19435，和下方 Web 原型的 8435 分開。Android 以 `python3 app/build.py android` 建內測 APK。其他平台指令與未驗限制見[平台表](docs/APP.md)。

[日常 Web 入口](docs/DAILY.md) · [R8 主機與派工](docs/R8.md) · [工作區](docs/WORKSPACE.md)。查看原單只讀回。同內容另開會建立新草稿，仍需主機重新批准。Web 入口保留 `./mneme --status` 和 `./mneme --stop`。App 用自己的停止按鈕。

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
ssh -N -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ExitOnForwardFailure=yes -L 127.0.0.1:8435:127.0.0.1:8435 user@private-host
```

在客戶端瀏覽器開同一個 loopback URL。沒有隧道，手機的 localhost 就只是手機。不要公開 8435、3425 或資料庫；請勿在 Issue 提供登入碼、模型金鑰、私網位址或私人對話。主機私有 DOCK_HOME 內的 orders.sqlite 預設明文儲存，請妥善限制存取。資料匯出不是完整工單備份；切版前做一致性備份並隔離還原。

### 版本與證據

- main Web 原型基準 `14980478`；[R8 工程 PR #1](https://github.com/juhjuhx/MnemeDock/pull/1) 基準 `104757ca`，與已部署主機對應。不要把 PR 當 main。
- 主機回報本機候選 `ad5a7ba6`：離線回歸 147 PASS、HTTP／Chromium、隔離啟停及回退通過。不是正式切換、五平台 CI 或手機真機通過。
- Android／私網 SSH、真模型及真施工工單仍待驗；沒有用 mock 代替這項結果。可查看[主機設定、模型與工單操作](docs/Web-baseline.md)。
- [授權全文](LICENSE)：LicenseRef-MITNC-1.0，並非無附加條款的 MIT。分發前應核對條文及第三方授權。

## English

**Mac P0.** Choose 連線既有 Hub to connect to an approved R7 or R8 host on loopback 8435. P0.2 is local only. Confirm the full process identity and approved checkout before login. External SSH listeners are rejected. Disconnect leaves the host running. QA mode on 19435 stays separate. Other native platforms remain QA-only.

**One private host, one conversation and one work order across devices.** The Python Hub owns history, approvals and receipts. Magpie handles model routing on the host. An authorized executor runs a confirmed job; refreshing a page must not run it again. The existing web UI remains usable without any native app.

**Run today:** clone this repository and run the Python commands above on a trusted host. Open the loopback URL shown above and use the temporary login code. Connecting from another device requires an authorized private route to the same Hub. Keep credentials host-side. Do not expose local services or upload your ledger. See the [web reference](docs/Web-baseline.md) and [current evidence](https://github.com/juhjuhx/MnemeDock/issues/4).

**QA builds.** From a clean checkout run `python3 app/build.py macos` or `python3 app/build.py android`. Extract the Mac app, start its isolated Hub and pair on loopback 19435. Other devices require a verified private tunnel. The QA host disables models and execution. [Platform prerequisites and limits](docs/APP.md) · [Per-build evidence](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8114309001) · [License](LICENSE).
