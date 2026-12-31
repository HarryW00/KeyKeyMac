## Unreleased

### 繁體中文

- **修正切換 macOS 桌面（Spaces）時浮動狀態列與候選窗滯留於原本桌面之問題（解決 KeyKeyMac #12）：**
  - 統一全部 6 個輸入法浮動視窗（浮動狀態列、候選字窗、浮動組字欄、反查／提示氣泡、符號表、標點符號鍵盤）的 `KeyKeyPanelSpacePolicy`：移除會令面板固定於單一桌面的 `.stationary` 旗標並改用 `.transient`；浮動狀態列維持 `.canJoinAllSpaces` 跨桌面顯示，而候選字窗等暫態彈窗改用 `.moveToActiveSpace`（嚴格避免與 `.canJoinAllSpaces` 同時設定），並將符號表與標點鍵盤提升至 `.popUpMenu` 層級。
  - 於 `KeyKeyAppDelegate` 監聽 `NSWorkspace.activeSpaceDidChangeNotification` 與螢幕組態變更通知，在切換桌面後主動將可見面板重新掛載至目前使用中的桌面與顯示器，同時於 `deactivateServer` 清除舊桌面的游標位置快取，避免新桌面選字視窗偏移或消失。

### English

- **Fixed Floating Status Bar and Candidate Window Staying Stuck on the Original macOS Desktop/Space (Resolves KeyKeyMac #12):**
  - Centralized Space policy across all 6 IME floating `NSPanel` windows (`FloatingBarPanel`, `CandidatePanel`, `FloatingInputBufferPanel`, `ToolTipAndToastPanel`, `SymbolPanel`, and `PunctuationKeyboardPanel`) via `KeyKeyPanelSpacePolicy`: replaced desktop-pinned `.stationary` with `.transient`, kept `.canJoinAllSpaces` on the persistent Floating Status Bar while switching on-demand caret/auxiliary popups to `.moveToActiveSpace` (never setting both mutually exclusive flags), and upgraded Symbol/Punctuation panels to `.popUpMenu` with `isFloatingPanel = true` and `canHide = false`.
  - Added `NSWorkspace.activeSpaceDidChangeNotification` and screen-parameter observers in `KeyKeyAppDelegate` to re-attach visible panels to the active Space/display after Desktop transitions, and cleared stale `lastCaretRect` state in `KeyKeyInputController.deactivateServer(_:)`.

### 特別鳴謝 / Community Credits

- 感謝 **@jeungjeung** 回報 macOS 多桌面（Spaces）切換時浮動狀態列與選字視窗未跟隨的問題（[KeyKeyMac #12](https://github.com/keithligh/KeyKeyMac/issues/12)）。
- Thanks to **@jeungjeung** for reporting the macOS multi-Desktop/Spaces tracking issue ([KeyKeyMac #12](https://github.com/keithligh/KeyKeyMac/issues/12)).

---

## KeyKey for macOS v1.1.3

本版本以繁體中文與英文雙語發佈版本說明。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes.

### 繁體中文

- **修正 `混合輸入（倉頡＋粵語＋英譯）` 精確字碼後之倉頡字首延伸候選（解決 KeyKeyMac #6，同步上游 KeyKeyWin v1.1.3）：**
  - 於 `EngineRust` 共用核心抽出單一 `collect_blended_cangjie_prefix_hits` 收集器，在 `混合輸入`（`BlendedMixed`，徽章 `混`）中新增 Layer 3.5：當已輸入的 3 至 4 碼已有精確倉頡字（例如 `rrr` → `#1 品`、`rsh` → `#1 叨`）時，亦會於粵語（`粵`）與英譯（`英譯`）候選之後、結尾英文原文（`EN`）之前，補上最多 12 個 `BIG5-HKSCS` 雙碼倉頡字首延伸候選字並附 `(+字根) · 倉` 提示（例如 `rrr` 完整列出 `品` 及 `喿 (+木)`、`噪 (+木)`、`𠻝 (+竹)`、`嘽 (+十)`、`碞 (+口)`、`㗊 (+口)`、`㗁 (+尸)`、`喦 (+山)`、`嵒 (+山)` 與結尾 `rrr`）。
  - 同時以 `cj_prefix_tail_start` 將 Layer 3.5 排除於 Step 5 `#2+` 二元詞加權重排之外，確保 `#1` 精確倉頡字（空白鍵直接送出 `品`）、`#2` 粵語／英譯候選（例如 `tlw` → `#1 苖`、`#2 銅鑼灣`，即使前文為 `香` 亦不會被字首候選 `黄` 擠下）、Layer 1b（無精確倉頡碼時維持上限 6 筆）、`BIG5-HKSCS` 預設字集（`but` → `但係`）與 `Enter` 送出英文原文皆完整不變。
  - 獨立的經典 `倉頡三代` 與 `倉頡五代（香港）` 維持原汁原味 Yahoo! KeyKey 精確取碼手感（需要字首查詢時可繼續使用 `*` 萬用字元，例如 `rrr*`）。
- **測試與跨平台版本對齊：**
  - 通過全部 114 項 Rust 核心單元測試（含 `test_v113_blended_mixed_post_exact_cangjie_prefix_tail`，零編譯警告）及 `KeyKeyMacTests`（新增 `S13u` 真實 `KeyKeyLexicon.klm` 回歸測試驗證 `rrr`、`rsh`、`tlw` + 二元詞保護、`but` 與 `abc`），並與 `KeyKeyWin` `v1.1.3` 對齊版本號。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新…」**（或 **「偏好設定 → 關於 → 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.1.3.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **Live Post-Exact Cangjie Prefix Completions in Mixed Mode (Resolves KeyKeyMac #6, Synced from Upstream KeyKeyWin v1.1.3):**
  - Refactored dual-code Cangjie prefix collection in `EngineRust` into a single-owner `collect_blended_cangjie_prefix_hits` helper and added Layer 3.5 to `BlendedMixed` (`混合輸入（倉頡＋粵語＋英譯）`, badge `混`): when a 3-to-4-key radical sequence already has an exact Cangjie character (such as `rrr` -> `#1 品` or `rsh` -> `#1 叨`), `BlendedMixed` now appends up to 12 `BIG5-HKSCS` dual-code Cangjie prefix completions with dynamic `(+radical) · 倉` hints (for `rrr`: `品`, `喿 (+木)`, `噪 (+木)`, `𠻝 (+竹)`, `嘽 (+十)`, `碞 (+口)`, `㗊 (+口)`, `㗁 (+尸)`, `喦 (+山)`, `嵒 (+山)`, followed by trailing `rrr`) strictly after Cantonese (`粵`) and English (`英譯`) candidates and before trailing `EN`.
  - Recorded `cj_prefix_tail_start` to exclude Layer 3.5 from Step 5 `#2+` bigram reordering, preserving locked `#1` exact Cangjie (`Space` commits `品`), `#2` Cantonese and English ordering (`tlw` keeps `#1 苖` and `#2 銅鑼灣` ahead of `黄`/`蔞` even after `香`), Layer 1b's 6-item cap when `cj_exact_count == 0`, `BIG5-HKSCS` filtering (`but` -> `但係`), and `Enter` raw-English commit from Page 1.
  - Standalone classic `Cangjie 3` and `Cangjie 5 (HK)` remain 100% authentic Yahoo! KeyKey exact-code behavior (with explicit `*` wildcard lookup such as `rrr*`).
- **Verification & Cross-Platform Alignment:**
  - Verified all 114 Rust unit tests (including `test_v113_blended_mixed_post_exact_cangjie_prefix_tail` with 0 compiler warnings) and `KeyKeyMacTests` (new cooked-KLM `S13u` regression test covering `rrr`, `rsh`, `tlw` + bigram guard, `but`, and `abc`), and aligned all macOS bundle/package metadata to `v1.1.3`.
- **Upgrade Path:** Upgrade via **Floating Bar gear → Check for Updates…** (or **Preferences → About → Check for Updates**) or run `KeyKeyMac-1.1.3.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.1.3.pkg` (~24 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.1.3-Universal.dmg` (~24 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister editions: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) (Windows 11) · [KeyKeyLinux](https://github.com/keithligh/KeyKeyLinux) (Ubuntu Linux) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.1.2...v1.1.3
