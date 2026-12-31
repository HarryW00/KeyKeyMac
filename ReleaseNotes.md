## KeyKey for macOS v1.1.4

本版本以繁體中文與英文雙語發佈版本說明。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes.

### 繁體中文

- **新增可選「按空白鍵翻頁聯想詞」（解決 KeyKeyMac #7，同步上游 KeyKeyWin v1.1.4）：**
  - 於「一般」及「倉頡／速成」偏好設定頁的「啟用聯想詞」下方新增可選核取方塊「**按空白鍵翻頁聯想詞（多頁時翻至下一頁）**」（對應 `com.keykeywin.KeyKey.plist` 之 `AssociatedPhraseSpacePages`，預設關閉 `false`；停用主聯想詞開關時會自動灰顯但保留原有設定）。
  - 啟用後，當聯想詞視窗開啟且多於一頁（`page_count > 1`）時，直接按 `Space` 會循環翻至下一頁（尾頁自動回到第 1 頁）；若只有單頁或選項未啟用，按 `Space` 則維持原有行為：關閉聯想詞視窗並正常送出空白。
- **新增可選「候選字詞旁顯示粵拼與聲調」（對應 KeyKeyLinux #1，同步上游 KeyKeyWin v1.1.4）：**
  - 於「智慧粵語」偏好設定頁新增可選核取方塊「**候選字詞旁顯示粵拼與聲調（如 hoeng1 gong2）**」（對應 `com.keykeywin.KeyKey.SmartCantonese.plist` 之 `ShowCantonesePronunciation`，預設關閉 `false`）。
  - 啟用後，無論使用哪一套智慧粵語拼音方案（新耶魯、耶魯、劉錫祥、教院或粵拼），直式與橫式候選字窗均會在候選字詞旁完整顯示香港語言學學會粵拼及聲調標註（例如 `香港` 顯示 `hoeng1 gong2`、`阿爸阿媽` 顯示 `aa3 baa4 aa3 maa1`，並正確區分多音字如 `行` 的 `haang4` 與 `hong4`），同時完整保留英譯（`英譯`）與混合輸入（`+字根·倉`）標註格式。
- **共用核心與建置效率同步（KeyKeyWin v1.1.4）：**
  - 同步 `EngineRust` 共用核心（含 `Cargo.toml` `[profile.test] opt-level = 2` 加速單元測試、`klm.rs`/`cooker.rs` 與 `Tools/BuildDatabase.py` 單一版本來源）。詞庫內容零變動，無須重新編譯 `KeyKeyLexicon.klm`，亦零 C FFI 或 `.plist` 破壞性變更。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新…」**（或 **「偏好設定 → 關於 → 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.1.4.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **Opt-In Spacebar Paging for Associated Phrases (Resolves KeyKeyMac #7, Synced from Upstream KeyKeyWin v1.1.4):**
  - Added the opt-in checkbox **Space cycles associated phrase pages (multi-page)** beneath Enable Associated Phrases in Preferences (synchronized across both the General and Cangjie/Quick tabs; backed by `AssociatedPhraseSpacePages` in `com.keykeywin.KeyKey.plist`, default `false`, non-destructively disabled when master Associated Phrases is off).
  - When enabled and an Associated Phrases popup has multiple pages (`page_count > 1`), pressing bare `Space` cycles through pages and wraps back to page 1. When disabled or when only a single page is present, `Space` keeps classic behavior by dismissing the popup and passing the space through cleanly.
- **Opt-In Cantonese Jyutping + Tone Annotations in Smart Cantonese (Resolves KeyKeyLinux #1, Synced from Upstream KeyKeyWin v1.1.4):**
  - Added the opt-in checkbox **Show Cantonese Jyutping + tone next to candidates (e.g. hoeng1 gong2)** in Preferences under Smart Cantonese (backed by `ShowCantonesePronunciation` in `com.keykeywin.KeyKey.SmartCantonese.plist`, default `false`).
  - When enabled, both vertical and horizontal candidate windows render space-separated LSHK Jyutping with tone digits beside Smart Cantonese candidates regardless of the active romanization scheme (for example `香港` shows `hoeng1 gong2`, `阿爸阿媽` shows `aa3 baa4 aa3 maa1`, and homographs like `行` distinguish `haang4` from `hong4`), while keeping English translation and Mixed mode `+<radical>·倉` annotations intact.
- **Shared Core & Build Parity (KeyKeyWin v1.1.4):**
  - Synced shared `EngineRust` and `Tools/BuildDatabase.py` from `KeyKeyWin` `v1.1.4` (including `[profile.test] opt-level = 2` for faster Rust tests and single-source version derivation from `EngineRust/Cargo.toml`). Zero lexicon corpus delta, zero `KeyKeyLexicon.klm` recook required, and zero C FFI or schema breaking changes.
- **Upgrade Path:** Upgrade via **Floating Bar gear → Check for Updates…** (or **Preferences → About → Check for Updates**) or run `KeyKeyMac-1.1.4.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.1.4.pkg` (~24 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.1.4-Universal.dmg` (~24 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

### 特別鳴謝 / Community Credits

- 感謝 **@SklyC** 建議加入按空白鍵翻頁聯想詞選項（[KeyKeyMac #7](https://github.com/keithligh/KeyKeyMac/issues/7)）。
- 感謝 **@elias-thorn** 建議在智慧粵語候選字旁顯示粵拼與聲調標註（[KeyKeyLinux #1](https://github.com/keithligh/KeyKeyLinux/issues/1)）。
- Thanks to **@SklyC** for suggesting opt-in Spacebar paging for Associated Phrases ([KeyKeyMac #7](https://github.com/keithligh/KeyKeyMac/issues/7)).
- Thanks to **@elias-thorn** for suggesting Cantonese Jyutping + tone annotations beside Smart Cantonese candidates ([KeyKeyLinux #1](https://github.com/keithligh/KeyKeyLinux/issues/1)).

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister editions: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) (Windows 11) · [KeyKeyLinux](https://github.com/keithligh/KeyKeyLinux) (Ubuntu Linux) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.1.3...v1.1.4
