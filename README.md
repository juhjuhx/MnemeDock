<div align="center">

# MnemeDock
**個人 AI 工作台 · 對話、模型、工具、工單與記憶**

[下載內測版](https://github.com/juhjuhx/MnemeDock/releases) · [R09 使用與驗收](docs/R09.md) · [工程狀態](https://github.com/juhjuhx/MnemeDock/issues/4) · [English](#english)

</div>

[五宿主候選與隔離驗收](docs/R09-FINAL.md) · [DHC v1 互通契約](docs/DHC-BRIDGE-V1.json) · 最新內測預發行為 [v0.5.1-r09.2](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2)。

DHC bridge 目前未連通。版本化 fixture 展示 capabilities、草稿、批准後派工、狀態、回執及取消，兩端保留獨立資料和授權。

![MnemeDock architecture: devices reach one private Hub; only the host routes model calls and approves work.](docs/assets/device-hub.svg)

MnemeDock 以單一私人 Hub 管理跨裝置的對話、模型選擇、工作批准、回執與記憶。你可在電腦上討論，手機接續，在同一張工單上交付成果；由主機管理模型及執行權限，不必把私人帳本或金鑰搬到每台裝置。

## 立即試用

最新可下載版本是 **[v0.5.1-r09.2（Internal QA 預發行）](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2)**。套件 manifest 與 SHA256SUMS 綁定建置來源。這不是商店版或正式簽章版，也不會自動升級現有 Hub。

| 平台 | 發行套件 | 使用限制 |
|---|---|---|
| macOS | Apple Silicon App ZIP | 同版 CI 安裝、啟動及隔離 Hub 驗證；ad hoc，未公證 |
| Android | ARM64 APK | 同版 Android Emulator 安裝、重開及配對流程驗證；實體機待驗 |
| Windows | x64 Setup EXE | CI 安裝、啟動、重開及移除；實體機待驗、未正式簽章 |
| Linux | x86_64 DEB | CI 安裝、WebKit 畫面 smoke 及移除；實體機待驗 |
| iOS | ARM64 Simulator ZIP | Simulator 專用，已安裝與啟動；不能安裝到實體 iPhone |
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

模式是「既有宿主提供操作／執行，MnemeDock 保持一份權威工單與批准；Magpie 提供模型路由」，不另開一套代理資料庫。R09.2 的隔離驗收如下，未列為通過的實體或真實工作流程仍待驗：

| 宿主 | R09.2 已驗範圍 | 尚未驗證 |
|---|---|---|
| Paseo | 0.23.2 daemon RPC 的能力、草稿與回讀；CI 安裝/移除 | 原生面板完整操作及真實專案派工 |
| Mira / Mirasim | 0.0.940 CLI/MCP 握手、工具發現與移除 | Mira Bot 真模型呼叫；runmira/mira 是另一個待核來源 |
| Orca | 官方 plugin manifest/schema 解析；隔離 stdio 工具 replay | 桌面 App 真實載入與使用者旅程 |
| Alma | SDK/PluginManager 隔離啟用、呼叫與卸載 | 正式桌面 UI、真網路服務及商業散布授權 |
| Magpie | 隔離 Library MCP 能力、草稿與回讀；另有一次短模型路由探測 | MCP 觸發真模型完整工作流程及額度/費用確認 |

v0.5.1-r09.2 的五平台 Native Client、通用檢查與五宿主隔離 replay 均以同一候選 SHA 通過 hosted CI。這證明指定 runner 上的建置及其安裝／啟動 smoke，不代表五種實體裝置、私有宿主 UI、真 Agent 工作或 72 小時穩定性已通過。實體 Android、Windows、Linux、iPhone、A770 與真實外部派工仍分別待驗。[同版建置回執](BUILD_REPORT.md) · [設備範圍](DEVICE_TEST_REPORT.md) · [完整工單](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8217374729)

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

R09.1 的歷史回執仍保留於 [PR #16](https://github.com/juhjuhx/MnemeDock/pull/16)。目前候選的 SHA、套件雜湊與 CI 連結以 [v0.5.1-r09.2 發行頁](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2) 和 [PR #19](https://github.com/juhjuhx/MnemeDock/pull/19) 為準。模型探測只證明一次合成短請求可經既有 Magpie 路由回覆，不代表完整 AI 工作流或費用已核定。

[LICENSE](LICENSE)：LicenseRef-MITNC-1.0，並非標準 MIT。第三方插件、SDK 和資產依各自授權，不保證商用。

[简体中文](docs/start/zh-Hans.md) · [日本語](docs/start/ja.md)

## English

**MnemeDock is a private, cross-device AI workbench.** A single trusted Hub owns conversations, approvals, memories and receipts; Magpie routes model calls. Devices access the same ledger without distributing credentials or replicating the database.

- Download the [R09.2 internal QA preview](https://github.com/juhjuhx/MnemeDock/releases/tag/v0.5.1-r09.2) for macOS, Android, Windows, Linux or iOS Simulator. Verify each package against its manifest and SHA256SUMS. Production signing and physical-device acceptance are not implied.
- Start the Mac workbench, open Settings → Pair phone, install the matching Android APK and scan the QR code on a trusted private network. The host stays online. Phone submissions remain drafts until host approval.
- Use the session list, model selector, connection settings, memory review and job/receipt views. A matching Hub is needed for new R09 features. Isolated QA uses port 19435; the existing private Hub uses loopback 8435.
- See the commands above to build from source (Python 3.11+, platform SDK prerequisites in [APP.md](docs/APP.md)). Never start another Hub over an existing service.
- R09.2 includes isolated candidate packages and protocol/loader replay checks for Paseo, Mirasim, Orca, Alma and Magpie. The checks do not mean every private host UI or real Agent task has been exercised. Provider calls remain host-side and require the owner to confirm account terms and usage. [Acceptance work order](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8217374729).
- Keep credentials host-side; don't expose service ports or upload private ledger data. [Security](docs/SECURITY.md) · [release evidence](https://github.com/juhjuhx/MnemeDock/issues/4#issuecomment-8213975766) · [License](LICENSE).

## 擴充與系統邊界

「連線 → 擴充介面」可探測本機 MCP HTTP 工具清單。設定不授予執行權；詳細限制與未來 DHC bridge 規格見 [接口邊界](docs/INTEROP-BOUNDARIES.md)。
