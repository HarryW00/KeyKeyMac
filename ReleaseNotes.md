## KeyKey for macOS v1.1.3

本版本以繁體中文與英文雙語發佈版本說明。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes.

### 簽署狀態與信任模型 / Signing Status & Trust Model

> **本版本為未簽署／未公證（ad-hoc 簽署）。** 本次發佈的 `.pkg` 與 `.dmg` 沒有 Apple Developer ID 簽署，亦未經 Apple 公證；Apple 並未驗證此版本，macOS Gatekeeper 會顯示警告，屬預期行為。信任錨點是官方原始碼儲存庫加上您獨立核對的 SHA-256。
>
> **This release is UNSIGNED and NOT NOTARIZED (ad-hoc signed).** These published `.pkg` and `.dmg` artifacts carry no Apple Developer ID signature and have not been notarized by Apple; Apple has not validated this build, and a macOS Gatekeeper warning is expected. The trust anchor is the official source repository plus a SHA-256 you verify independently.

- **安裝前請先獨立核對 / Verify independently before installing：**
  ```bash
  cd ~/Downloads
  curl -fsSLO "https://github.com/HarryW00/KeyKeyMac/releases/download/v1.1.3/SHA256SUMS.txt"
  shasum -a 256 -c SHA256SUMS.txt
  ```
  摘要相符才可安裝；**摘要不符即不要安裝**，請重新由官方儲存庫下載並重新核對。**只在核對 `SHA256SUMS.txt` 之後**，才可按右鍵「打開」或在「系統設定 → 隱私權與安全性」點按「強制打開」；請勿全域停用 Gatekeeper。完整的信任模型、更新程式驗證界線與 Gatekeeper 指引見 [`README.md`](README.md)（English: [`README.en.md`](README.en.md)）。
- **繁體中文摘要 / English summary：** A matching SHA-256 digest means the download is verified. **Do not install on mismatch** — delete the file, re-download from the official repository, and verify again. Only after verifying `SHA256SUMS.txt` should you right-click → Open or use System Settings → Privacy & Security → Open Anyway; do not disable Gatekeeper globally. See [`README.en.md`](README.en.md) for the full trust model, updater verification limits, and Gatekeeper guidance.
- **發佈提示由實際建置模式產生 / Generated status notice：** 公開發佈的版本說明以本檔案（人工整理的 `ReleaseNotes.md`）為唯一來源，發佈工作流程會依 `dist/SIGNING_MODE` 記錄的實際建置模式在最前面加上雙語簽署狀態提示（未簽署為 `UNSIGNED`；未來簽署版本為 `SIGNED`／已使用 Apple Developer ID 簽署並公證），並可附加自動產生的版本比較頁尾；因此未來簽署版本不會沿用過時的未簽署警告。

### 繁體中文

- **修正 `混合輸入（倉頡＋粵語＋英譯）` 精確字碼後之倉頡字首延伸候選（解決 KeyKeyMac #6，同步上游 KeyKeyWin v1.1.3）：**
  - 於 `EngineRust` 共用核心抽出單一 `collect_blended_cangjie_prefix_hits` 收集器，在 `混合輸入`（`BlendedMixed`，徽章 `混`）中新增 Layer 3.5：當已輸入的 3 至 4 碼已有精確倉頡字（例如 `rrr` → `#1 品`、`rsh` → `#1 叨`）時，亦會於粵語（`粵`）與英譯（`英譯`）候選之後、結尾英文原文（`EN`）之前，補上最多 12 個 `BIG5-HKSCS` 雙碼倉頡字首延伸候選字並附 `(+字根) · 倉` 提示（例如 `rrr` 完整列出 `品` 及 `喿 (+木)`、`噪 (+木)`、`𠻝 (+竹)`、`嘽 (+十)`、`碞 (+口)`、`㗊 (+口)`、`㗁 (+尸)`、`喦 (+山)`、`嵒 (+山)` 與結尾 `rrr`）。
  - 同時以 `cj_prefix_tail_start` 將 Layer 3.5 排除於 Step 5 `#2+` 二元詞加權重排之外，確保 `#1` 精確倉頡字（空白鍵直接送出 `品`）、`#2` 粵語／英譯候選（例如 `tlw` → `#1 苖`、`#2 銅鑼灣`，即使前文為 `香` 亦不會被字首候選 `黄` 擠下）、Layer 1b（無精確倉頡碼時維持上限 6 筆）、`BIG5-HKSCS` 預設字集（`but` → `但係`）與 `Enter` 送出英文原文皆完整不變。
  - 獨立的經典 `倉頡三代` 與 `倉頡五代（香港）` 維持原汁原味 Yahoo! KeyKey 精確取碼手感（需要字首查詢時可繼續使用 `*` 萬用字元，例如 `rrr*`）。
- **測試與跨平台版本對齊：**
  - 通過全部 126 項 Rust 核心單元測試（含 `test_v113_blended_mixed_post_exact_cangjie_prefix_tail`，零編譯警告）及 `KeyKeyMacTests`（新增 `S13u` 真實 `KeyKeyLexicon.klm` 回歸測試驗證 `rrr`、`rsh`、`tlw` + 二元詞保護、`but` 與 `abc`），並與 `KeyKeyWin` `v1.1.3` 對齊版本號。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新…」**（或 **「偏好設定 → 關於 → 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.1.3.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **Live Post-Exact Cangjie Prefix Completions in Mixed Mode (Resolves KeyKeyMac #6, Synced from Upstream KeyKeyWin v1.1.3):**
  - Refactored dual-code Cangjie prefix collection in `EngineRust` into a single-owner `collect_blended_cangjie_prefix_hits` helper and added Layer 3.5 to `BlendedMixed` (`混合輸入（倉頡＋粵語＋英譯）`, badge `混`): when a 3-to-4-key radical sequence already has an exact Cangjie character (such as `rrr` -> `#1 品` or `rsh` -> `#1 叨`), `BlendedMixed` now appends up to 12 `BIG5-HKSCS` dual-code Cangjie prefix completions with dynamic `(+radical) · 倉` hints (for `rrr`: `品`, `喿 (+木)`, `噪 (+木)`, `𠻝 (+竹)`, `嘽 (+十)`, `碞 (+口)`, `㗊 (+口)`, `㗁 (+尸)`, `喦 (+山)`, `嵒 (+山)`, followed by trailing `rrr`) strictly after Cantonese (`粵`) and English (`英譯`) candidates and before trailing `EN`.
  - Recorded `cj_prefix_tail_start` to exclude Layer 3.5 from Step 5 `#2+` bigram reordering, preserving locked `#1` exact Cangjie (`Space` commits `品`), `#2` Cantonese and English ordering (`tlw` keeps `#1 苖` and `#2 銅鑼灣` ahead of `黄`/`蔞` even after `香`), Layer 1b's 6-item cap when `cj_exact_count == 0`, `BIG5-HKSCS` filtering (`but` -> `但係`), and `Enter` raw-English commit from Page 1.
  - Standalone classic `Cangjie 3` and `Cangjie 5 (HK)` remain 100% authentic Yahoo! KeyKey exact-code behavior (with explicit `*` wildcard lookup such as `rrr*`).
- **Verification & Cross-Platform Alignment:**
  - Verified all 126 Rust unit tests (including `test_v113_blended_mixed_post_exact_cangjie_prefix_tail` with 0 compiler warnings) and `KeyKeyMacTests` (new cooked-KLM `S13u` regression test covering `rrr`, `rsh`, `tlw` + bigram guard, `but`, and `abc`), and aligned all macOS bundle/package metadata to `v1.1.3`.
- **Upgrade Path:** Upgrade via **Floating Bar gear → Check for Updates…** (or **Preferences → About → Check for Updates**) or run `KeyKeyMac-1.1.3.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.1.3.pkg` (~24 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.1.3-Universal.dmg` (~24 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister editions: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) (Windows 11) · [KeyKeyLinux](https://github.com/keithligh/KeyKeyLinux) (Ubuntu Linux) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.1.2...v1.1.3
