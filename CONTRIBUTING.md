# 貢獻指南（KeyKeyMac）

> **[English version → `CONTRIBUTING.en.md`](CONTRIBUTING.en.md)**

感謝你有興趣參與 **KeyKeyMac** 與整個 **KeyKey** 開源輸入法家族！為了避免三個平台出現分叉、讓每一份投入都能順利落地，並確保每一份心血都獲得應有的尊重與致謝，請在提交 Issue 或 Pull Request 前先花兩分鐘閱讀本指南。

---

## 1. 三平台架構與唯一上游真相來源（SSOT）

KeyKey 橫跨三個倉庫，共用引擎、詞庫與字碼表的唯一上游真相來源是 **`keithligh/KeyKeyWin`**：

| 倉庫 | 角色 | 負責範圍 | 適合提交的 Issue 或 PR |
| :--- | :--- | :--- | :--- |
| **[`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin)**（上游主倉庫） | 共用核心與 Windows 11 | `EngineRust/`、`DataTables/`、`Tools/BuildDatabase.py`、`docs/CROSS_PLATFORM_SYNC.md`、`WindowsModern/`、`Packaging/Windows/` | 所有共用輸入法引擎邏輯（智慧粵語、混合輸入、倉頡、速成、五筆畫、注音、漢語拼音、聯想詞、英譯、SQLite 個人詞庫、KLM 詞庫）、字碼表變更、跨平台功能建議，以及 Windows 11 原生介面與安裝程式 |
| **[`keithligh/KeyKeyMac`](https://github.com/keithligh/KeyKeyMac)**（本倉庫，macOS 下游） | macOS 原生前端 | `MacOS/`（Swift `InputMethodKit`、AppKit 浮動列與候選窗、macOS 偏好設定）、`Packaging/macOS/` | 僅限 macOS 原生介面、`InputMethodKit` 整合、系統選單列、macOS 偏好設定與 `.pkg`、`.dmg` 安裝程式（共用核心由 `KeyKeyWin` 標籤經 `Tools/sync-from-keykeywin.sh` 單向同步） |
| **[`keithligh/KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux)**（Linux 下游） | Linux 原生前端 | `Linux/`（`IBus + GTK`、Linux 介面與 `.deb` 套件） | 僅限 Linux 原生介面、`IBus + GTK`、Wayland、X11 與 `.deb` 打包（共用核心由 `KeyKeyWin` 標籤單向同步） |

> **為什麼共用引擎改動必須先提交到 `KeyKeyWin`？**
> 本倉庫的 `EngineRust/`、`DataTables/` 與 `Tools/BuildDatabase.py` 屬於唯讀下游鏡像，每次執行 `Tools/sync-from-keykeywin.sh` 同步上游 `KeyKeyWin` 發佈標籤時都會被單向覆寫。直接在此倉庫修改共用引擎無法安全合入，亦會導致三個平台行為分叉。

---

## 2. 重大功能先討論設計

- **macOS 小型錯誤修正、測試補充、文件改善：** 歡迎直接在本倉庫提交 Pull Request。
- **重大功能請先開 Issue 討論：** 若涉及共用引擎、新輸入法模式、新 `.plist` 或 FFI 介面、候選字排序或預設按鍵改動，請先到 [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin/issues/new/choose) 開一個簡短的設計討論 Issue；若涉及大型 macOS 原生介面改版，請先在本倉庫開 Issue 對齊設計與預設體驗再動工，避免方向落差而需要大幅重寫。
- **受保護檔案：** `DataTables/Relaxhk.cin` 為作者個人長期維護字表，請勿在 PR 中修改。
- **版本號與發佈筆記：** 貢獻者 PR 不需要修改版本號（`Info.plist`、`Localization.swift`、`Packaging/macOS/`、`EngineRust/Cargo.toml` 等）或編輯 `ReleaseNotes.md`，發佈時由維護者統一更新；亦不得建立標籤、發佈、合併 PR 或作已發佈／已合併宣稱。維護者專用流程見 [`docs/RELEASE_PROCEDURE.md`](docs/RELEASE_PROCEDURE.md)。在維護者明確指派的發佈就緒範圍內，可作與現有版本一致、忠實的公開文件修正（例如修正過時計數或信任描述），但不得新增版本標題、升級版本或作發佈／標籤／合併宣稱。

---

## 3. 使用 AI Coding Agent 的開發者

歡迎使用 AI 輔助開發（Claude Code、Codex、Cursor、Copilot、Windsurf、Antigravity 等），動工前請留意：

1. 請讓你的 Agent 先閱讀根目錄的 [`AGENTS.md`](AGENTS.md) 與本文件。
2. 所有提交的程式碼與測試都應經由你本人理解並實測通過。
3. 若任務涉及 `EngineRust/`、`DataTables/` 或 `Tools/BuildDatabase.py`，請立即停止於 `KeyKeyMac` 修改，改為前往 [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) 開設設計 Issue 或 PR，讓你的成果能一次落地於三個平台。

---

## 4. 貢獻者致謝與署名承諾

每一份社群回報、構想、原型與 PR 都是珍貴的貢獻。我們絕不私吞他人的構想，亦絕不讓貢獻者努力白費。現階段 KeyKey 仍為單人維護專案（暫未採用 Co-authored-by 機制），我們會以 Contributor（貢獻者）的方式真誠記錄並感謝大家的每一份協助：

1. **Pull Request 合入紀錄：** 符合跨平台架構與測試標準的 PR 會直接合入，完整保留貢獻者在 GitHub 上的 PR 與 Contributor 紀錄。
2. **Commit 與發佈筆記公開致謝：** 凡來自社群的錯誤回報、構想建議或原型啟發，皆會在 commit 訊息清楚註明來源連結（例如 `Reported-by: @handle`、`Suggested-by: @handle`、`Ref: keithligh/KeyKeyMac#10`），並在雙語發佈筆記（`ReleaseNotes.md`）的 **`特別鳴謝 / Community Credits`** 段落向相關貢獻者致謝。
3. **尊重每一份心血與構想：** 若某個 PR 因跨平台架構或預設體驗考量暫時未能原樣合入，我們會細心說明原因；若日後希望借鑑其中的構想於上游重新實作，一定先徵詢原作者意願，並在 Commit 與發佈筆記中公開致謝。

---

## 5. 本機編譯與測試

需求：macOS 13 以上、Xcode Command Line Tools 與 Rust（`aarch64-apple-darwin` 與 `x86_64-apple-darwin`）。

```bash
# 共用 Rust 引擎單元測試（129 項 Rust 單元測試，另有 12 ABI + 5 Unicode 邊界整合測試）
cargo test --manifest-path EngineRust/Cargo.toml --lib

# macOS 完整通用編譯、離線防火牆稽核、KeyKeyMacTests 與新 M2 Swift 測試套件（KeyKeyM2*Tests）、C ABI property harness 與打包
./Tools/build-macos.sh --package

# 選用：同時安裝至 ~/Library/Input Methods/KeyKey.app 供本機測試
./Tools/build-macos.sh --install-user

# C ABI 正常快速驗證（含 61 符號 property harness）與阻塞式 AddressSanitizer
./Tools/run-c-abi-tests.sh
./Tools/run-sanitizer-tests.sh asan

# 選用：TSan、Swift／Clang 與排程淨化器檢查（固定 nightly-2026-12-30 與 rust-src）
./Tools/run-sanitizer-tests.sh tsan
./Tools/run-sanitizer-tests.sh swift
./Tools/run-sanitizer-tests.sh scheduled

# 夾具測試（Python／shell，含逾時包裝）、同步守門、FFI 契約、測試清單與表面覆蓋檢查
bash Tools/run-fixture-tests.sh
python3 Tools/verify-sync-guards.py --repo-root .
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root .
```

- **測試計數與真實性：** 目前 `python3 Tools/test-inventory.py --check-docs` 的真實計數為 129 項 Rust 單元測試、12 ABI 與 5 Unicode 邊界整合測試，另加 61 符號 C property harness（`Tools/tests/kk_abi_property.c`）、M2 Swift 測試套件（`KeyKeyM2*Tests`）與 Python／shell 夾具套件；請勿在文件中寫入過時或未經驗證的計數。所有測試層級由 `Tools/run-with-timeout.py` 與 `Tools/test-timeouts.env` 施加時限，並以獨立暫存根隔離。
- **固定約束：** 保持 `KeyKey.app` 嚴格離線（零網路函式庫符號、零遙測；僅 `KeyKeyPreferences.app` 內使用者主動點按的更新程式可連網）；`EngineRust/` 零外部 Cargo crate、不新增第三方依賴（工具與測試僅用 Python 標準庫）；`EngineRust/`、`DataTables/` 與 `Tools/BuildDatabase.py` 為唯讀下游鏡像；`DataTables/Relaxhk.cin` 為受保護檔案；維持 `SmartCantonese`（`NewYale`）為預設輸入法且 `Jyutping` 排於最後；維持 MIT 授權，勿提交密鑰、憑證或 Apple 簽署憑證。
- **程序與安全文件：**
  - 維護者專用發佈程序（版本升級、標籤、發佈、金鑰與憑證前置條件）：[`docs/RELEASE_PROCEDURE.md`](docs/RELEASE_PROCEDURE.md)
  - 工作流程與供應鏈政策（動作固定、最小權限、建置出處證明）：[`docs/SUPPLY_CHAIN.md`](docs/SUPPLY_CHAIN.md)
  - 凍結 C ABI 執行緒／擁有權契約：[`docs/FFI_CONTRACT.md`](docs/FFI_CONTRACT.md)
  - 離線更新簽署金鑰保管與輪換：[`docs/KEY_CUSTODY.md`](docs/KEY_CUSTODY.md)
  - 平台回退矩陣、安裝程式擺放與本機資料權限事實：[`docs/SYSTEM_KNOWLEDGE.md`](docs/SYSTEM_KNOWLEDGE.md)
  - M2 維護者發佈材料草稿：[`docs/RELEASE_MATERIALS_M2.md`](docs/RELEASE_MATERIALS_M2.md)
- 安全漏洞請透過 [GitHub Security Advisories](https://github.com/keithligh/KeyKeyMac/security/advisories/new) 私下回報。
