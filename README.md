<div align="center">

# MnemeDock
**個人 AI 工作台 · 對話、模型、工具、工單與記憶**

[下載內測版](https://github.com/juhjuhx/MnemeDock/releases) · [R09 使用與驗收](docs/R09.md) · [工程狀態](https://github.com/juhjuhx/MnemeDock/issues/4) · [English](#english)

</div>

[五宿主候選與隔離驗收](docs/R09-FINAL.md) · [DHC v1 互通契約](docs/DHC-BRIDGE-V1.json) · 0.5.1 尚未發行。

DHC bridge 目前未連通。版本化 fixture 展示 capabilities、草稿、批准後派工、狀態、回執及取消，兩端保留獨立資料和授權。

![MnemeDock architecture: devices reach one private Hub; only the host routes model calls and approves work.](docs/assets/device-hub.svg)

MnemeDock 以單一私人 Hub 管理跨裝置的對話、模型選擇、工作批准、回執與記憶。你可在電腦上討論，手機接續，在同一張工單上交付成果；由主機管理模型及執行權限，不必把私人帳本或金鑰搬到每台裝置。

## 立即試用

目前已發行的版本是 **[v0.5.0-r09.1（Internal QA）](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.0-r09.1)**。請從同一發行頁下載平台套件並以 SHA256SUMS 驗證。現有正式 Hub 不會自動升級。

| 平台 | 發行套件 | 使用限制 |
|---|---|---|
| macOS | Apple Silicon App ZIP | 內測簽章；可連原本的 Hub |
| Android | ARM64 APK | 內測簽章；已驗模擬器，實體機待驗 |
| Windows | x64 Setup EXE | CI 建置通過，實機待驗 |
| Linux | x86_64 DEB | CI 建置通過，實機待驗 |
| iOS | ARM64 Simulator ZIP | 模擬器專用，不是 App Store 安裝包 |
| Web | 同一 Hub 提供介面 | 主機必須可透過可信私網到達 |

**首次連接：** Mac 開啟 MnemeDock → 設定 → 配對手機，Android 安裝同版 APK 並掃描 QR Code。兩端需在可互通的可信私人 IPv4 網路；日後直接開 App 即可，不用 Termux 或 SSH。主機保持開啟；手機可送審，實際批准仍在主機。[配對與撤銷](docs/手機掃碼.md)

## 操作路徑

| 工作 | 入口 |
|---|---|
| 開新對話／接續 | 工作台對話列表，切換同一主機的會話 |
| 模型選擇 | 自動或手動模型選擇；連線頁檢查主機設定、模型目錄及診斷 |
| 執行工單 | 建立草稿 → 主機批准 → 執行器 → 同一工單回執 |
| 記憶與技能 | 檢視、分辨來源、審核候選記憶；私人技能仍須受控批准 |
| 裝置 | 設定 → 配對手機、撤銷、啟動隔離 Hub |

新版操作台需要同版 Hub；更新前先備份、使用隔離候選驗證，不以新版 App 覆寫既有正式資料。[日常 Web](docs/DAILY.md) · [權限](docs/SECURITY.md) · [R09](docs/R09.md)

## 與其他 AI 工具合作

模式是「既有宿主提供操作／執行，MnemeDock 保持一份權威工單與批准；Magpie 提供模型路由」，不另開一套代理資料庫。以下分開標示已驗證及下一版目標，而非把計畫當可用功能：

| 宿主 | R09.1 現況 | R09-FINAL 目標 |
|---|---|---|
| Paseo | 0.23.0 真 CLI、離線 ACP 診斷通過 | 官方 daemon RPC 已驗草稿與回讀，面板待驗 |
| Mira | 待實際宿主驗證 | Mirasim 0.0.940 工作區 MCP 已握手，Bot 調用待驗 |
| Orca | 待驗證 | 官方 plugin manifest/入口及受控橋接 |
| Alma | 研究完成，未交付插件 | 官方 SDK、可用面板/命令、窄 MCP |
| Magpie | 已有主機模型路由與真目錄/聊天驗收 | 隔離 Library MCP 已驗建草稿與讀回 |

R09-FINAL 封版的必要條件是每個宿主可實際安裝、載入、呼叫、撤銷，前端提供可見且可操作的連接設定、驗證與回復；GitHub hosted 同版全數必要測試通過。最終發行時以新版本的真實證據更新這個表格。Devin CLI 真訂閱測試、實體 Android、72 小時穩定性目前不在這一輪封版範圍。[完整工單](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8217374729)

## 自行編譯與開發

先用全新 checkout；Python 3.11+。不要在已運行的正式主機直接執行另一個 Hub。

```sh
git clone https://github.com/juhjuhx/MnemeDock.git
cd MnemeDock
python3 -m unittest -b
python3 hub.py
```

本機瀏覽器開啟 http://127.0.0.1:8435/，使用終端顯示的臨時登入碼。已有主機時，請直接連原服務，避免重建帳本。

```sh
python3 app/build.py macos
python3 app/build.py android
```

平台 SDK、Windows/Linux/iOS 建置、驗收與發行步驟請看 [APP.md](docs/APP.md)、[五平台建置](docs/PTC-APP-01.md)、[Hosted Actions](https://github.com/juhjuhx/MnemeDock/actions/workflows/client.yml)。Mac 候選可在設定啟動隔離 Hub，使用 19435，不覆蓋正式 8435。

## 連線、安全及備份

- Hub 預設 127.0.0.1:8435；Magpie 的既定主機閘道通常為 3425（以實際設定為準）。**不要公開端口、金鑰、登入碼或帳本**，私網配對或經授權 SSH 通道接入。
- 遠端桌面可使用 `ssh -N -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ExitOnForwardFailure=yes -L 127.0.0.1:8435:127.0.0.1:8435 user@private-host`，核對主機身分後才登入。
- 同一工單的重連/回讀不應再次執行；模型或權限變更需明示確認。現有 SQLite 帳本預設明文，限制檔案權限並定期一致性備份，先隔離還原再換版。
- [驗收與回退](docs/QR4.md) · [安全](docs/SECURITY.md) · [已知限制](docs/KNOWN_ISSUES.md) · [工作區](docs/WORKSPACE.md)

## 發行證據與授權

R09.1 候選 `a8cec0c7ae5ce15e530a37dfacec40ae42011c53` 與合併的 main `6c57bfaa75a3e3b468e652030ab2d11e6308b451` 樹一致。候選 CI 12/12、264 單元測試，14 個發行資產重新下載核驗；合併後額外 macOS launcher 工作取消，不能當作 all-main green。Agnes 真生成一回、重連新增零回；Paseo 離線測試不是實際專案派工。詳見 [PR #16](https://github.com/juhjuhx/MnemeDock/pull/16)、[回執](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8213975766)、[發行限制](RELEASE_CHECKLIST.md)。

[LICENSE](LICENSE)：LicenseRef-MITNC-1.0，並非標準 MIT。第三方插件、SDK 和資產依各自授權，不保證商用。

[简体中文](docs/start/zh-Hans.md) · [日本語](docs/start/ja.md)

## English

**MnemeDock is a private, cross-device AI workbench.** A single trusted Hub owns conversations, approvals, memories and receipts; Magpie routes model calls. Devices access the same ledger without distributing credentials or replicating the database.

- Download the [R09.1 QA preview](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.0-r09.1) for macOS, Android, Windows, Linux or iOS Simulator. Verify SHA256SUMS; production signing and physical device acceptance are not implied.
- Start the Mac workbench, open Settings → Pair phone, install the matching Android APK and scan the QR code on a trusted private network. The host stays online. Phone submissions remain drafts until host approval.
- Use the session list, model selector, connection settings, memory review and job/receipt views. A matching Hub is needed for new R09 features. Isolated QA uses port 19435; the existing private Hub uses loopback 8435.
- See the commands above to build from source (Python 3.11+, platform SDK prerequisites in [APP.md](docs/APP.md)). Never start another Hub over an existing service.
- R09.1 verified Magpie routing and a real chat call, along with Paseo 0.23.0 offline ACP diagnostics. Native integration packages and real host loader tests for Paseo, Mirasim (Mira Bot), Orca, Alma and Magpie are **R09-FINAL work in progress**, not released functionality. [Acceptance work order](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8217374729).
- Keep credentials host-side; don't expose service ports or upload private ledger data. [Security](docs/SECURITY.md) · [release evidence](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8213975766) · [License](LICENSE).

## 擴充與系統邊界

「連線 → 擴充介面」可探測本機 MCP HTTP 工具清單。設定不授予執行權；詳細限制與未來 DHC bridge 規格見 [接口邊界](docs/INTEROP-BOUNDARIES.md)。
