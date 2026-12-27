## KeyKey for macOS v1.0.39

本版本以繁體中文與英文雙語發佈版本說明。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes.

### 繁體中文

- **修正 macOS 系統選單列切換子輸入法無效問題（#5）：**
  - 完整修正 macOS `InputMethodKit` 系統輸入法選單（`TextInputMenuAgent` 經由 `IMKInputController.doCommand(by:command:)` 傳入 `kIMKCommandMenuItemName` / `kIMKCommandClientName` 指令字典，而非直接傳入 `NSMenuItem`）的動作派發，涵蓋全部 10 個選單項目（切換子輸入法、中／英模式、半／全形、簡體中文、符號表、標點符號鍵盤、反查編碼、浮動狀態列、偏好設定與檢查更新）。
  - 為所有子輸入法與反查編碼選單項目加入固定整數 `NSMenuItem.tag` 對應表，確保即使在 macOS 26 / 27（Golden Gate）跨進程 XPC 選單序列化剝除 `representedObject` 時，仍能 100% 準確切換子輸入法與反查目標。
  - 系統選單列「反查編碼」子選單對齊 `KeyKeyPreferences` 的標準反查清單（香港粵語、倉頡三代／五代、五筆畫、注音、漢語拼音、粵拼排於最後，以及自訂 `.cin` 碼表），並於切換時即時同步所有控制器與浮動語言列徽章。
- **經典倉頡體驗與即時前綴候選（#4）：**
  - 獨立的 `倉頡三代` 與 `倉頡五代（香港）` 完整保留經典 Yahoo! KeyKey「輸入字根後按空白鍵送出、打字過程不彈窗」的手感；需要打字即時顯示倉頡三代／五代前綴候選字、動態剩餘字根提示（`+<字根>·倉`）、詞頻／二元詞排序與直接送出英文的用戶，請切換使用內建的 **`混合輸入（倉頡＋粵語＋英譯）`**（徽章 `混`）。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新…」**（或 **「偏好設定 → 關於 → 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.0.39.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **Fix macOS System Menu Bar Sub-Input Method Switching (#5):**
  - Fixed all 10 `IMKInputController` `@objc` menu actions so clicks from the top-right macOS System Input Menu Bar (`doCommand(by:command:)` passing `[kIMKCommandMenuItemName: NSMenuItem, kIMKCommandClientName: client]`) work identically to the Floating Status Bar popup menu.
  - Added deterministic integer `NSMenuItem.tag` routing alongside `representedObject` on every sub-input method and Reverse Lookup menu item so XPC menu serialization on macOS 26 / 27 (Golden Gate) switches reliably even when `representedObject` is stripped across XPC.
  - Unified the menu bar Reverse Lookup submenu with `KeyKeyPreferences`'s canonical `ReverseLookup-*` targets (HK Cantonese, Cangjie 3/5, 5-Stroke, Bopomofo, Hanyu Pinyin, LSHK Jyutping last, plus custom `.cin` tables) and synchronized active controllers, config stamps, and Floating Status Bar badges immediately.
- **Classic Cangjie Fidelity & Live Prefix Candidates (#4):**
  - Standalone `Cangjie 3` and `Cangjie 5 (HK)` preserve the classic Yahoo! KeyKey Space-to-commit workflow with no popup while typing radicals; users wanting live CJ3 + CJ5 prefix candidates while typing (`3..4` keys + dynamic `+<radical>·倉` hints), frequency/bigram ranking, and direct English commit can switch to the built-in **`Mixed (Cangjie + Cantonese + EN)`** (`混合輸入（倉頡＋粵語＋英譯）`, badge `混`) mode.
- **Upgrade Path:** Upgrade via **Floating Bar gear → Check for Updates…** (or **Preferences → About → Check for Updates**) or run `KeyKeyMac-1.0.39.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.0.39.pkg` (~24 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.0.39-Universal.dmg` (~24 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister Windows 11 edition: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.0.38...v1.0.39
