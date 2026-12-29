## KeyKey for macOS v1.1.2

本版本以繁體中文與英文雙語發佈版本說明。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes.

### 繁體中文

- **同步上游 KeyKeyWin v1.1.2 共用純 Rust 核心（`EngineRust`）：**
  - 於共用 `.plist` 設定與 `EngineRust::AppearanceSettings` 新增可選布林鍵 `ToggleFullWidthWithShiftSpace`（預設為 `false`），並於 `ffi.rs::encode_appearance` 結尾附加 1 位元組布林欄位，保持與 Windows 11 姊妹版 `KeyKeyWin` 及 Ubuntu Linux 姊妹版 `KeyKeyLinux`（KeyKey for Ubuntu）的設定檔與詞庫 100% 互通。
- **macOS FFI 協定解碼與原生快捷鍵完整保留：**
  - 更新 `MacOS/Shared/KeyKeyWireDecoder.swift`（`KeyKeyAppearanceSettings.decode`），順序解碼 `toggleFullWidthWithShiftSpace` 結尾位元組，並維持前後向相容（容忍較舊較短封包與未來新增結尾位元組，不以嚴格 EOF 長度檢查報錯）。
  - 完整保留 macOS 原生 `Cmd+Shift+Space` 放行行為與原生 `Caps Lock` 系統輸入來源切換行為，不影響既有 macOS 打字手感。
- **測試與跨平台版本對齊：**
  - 通過全部 Rust 核心單元測試（含 `test_v112_toggle_full_width_with_shift_space_default_and_reload`）及 `KeyKeyMacTests`（新增 `S13t` 驗證 `ToggleFullWidthWithShiftSpace` 預設值、即時重載、FFI 結尾位元組容錯，以及 `Cmd+Shift+Space` 與 `Caps Lock` 原生行為），並將全套 macOS 安裝套件對齊至 `v1.1.2`。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新…」**（或 **「偏好設定 → 關於 → 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.1.2.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **Upstream Shared Pure-Rust Core Sync (`KeyKeyWin v1.1.2`, commit `6dfd8ce`):**
  - Added the optional `ToggleFullWidthWithShiftSpace` boolean `.plist` key (default `false`) to `EngineRust::AppearanceSettings` and its 1-byte trailing boolean field in `ffi.rs::encode_appearance`, keeping `.plist` preferences and `SmartMandarinUserData.db` SQLite WAL user phrases 100% compatible across macOS (`KeyKeyMac`), Windows 11 (`KeyKeyWin`), and Ubuntu Linux (`KeyKeyLinux` / KeyKey for Ubuntu).
- **macOS FFI Wire Decoder Parity & Native macOS Shortcut Preservation:**
  - Updated `KeyKeyAppearanceSettings.decode` in `MacOS/Shared/KeyKeyWireDecoder.swift` to decode the trailing `toggleFullWidthWithShiftSpace` boolean byte sequentially while preserving full backward compatibility with shorter buffers and forward tolerance for any future trailing bytes (`offset < data.count`).
  - Preserved native macOS `Cmd+Shift+Space` passthrough and native macOS Caps Lock behavior untouched.
- **Verification & Cross-Platform Version Alignment:**
  - Verified all Rust unit tests (including `test_v112_toggle_full_width_with_shift_space_default_and_reload`) and `KeyKeyMacTests` (new `S13t` covering `ToggleFullWidthWithShiftSpace` default/reload, FFI trailing-byte tolerance, and native `Cmd+Shift+Space` / Caps Lock preservation), and aligned all macOS bundle/package metadata to `v1.1.2`.
- **Upgrade Path:** Upgrade via **Floating Bar gear → Check for Updates…** (or **Preferences → About → Check for Updates**) or run `KeyKeyMac-1.1.2.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.1.2.pkg` (~24 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.1.2-Universal.dmg` (~24 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister editions: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) (Windows 11) · [KeyKeyLinux](https://github.com/keithligh/KeyKeyLinux) (Ubuntu Linux) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.1.1...v1.1.2
