## KeyKey for macOS v1.2.1

本版本以繁體中文與英文雙語發佈版本說明（完整同步上游 KeyKeyWin v1.1.5 + v1.2.0 2027 新年版本 + v1.2.1）。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes (synced 1:1 with upstream KeyKeyWin v1.1.5 + v1.2.0 2027 New Year Release + v1.2.1).

### 繁體中文

- **2027 新年詞庫全面升級（重新編譯 `KeyKeyLexicon.klm`，同步 KeyKeyWin v1.2.0）：**
  - **香港粵語口語整句二元詞組（Sentence Bigrams）：** 整合 `HKCanCor`（`CC-BY-4.0`）與 `CTCPC`（`CC0-1.0`）等 36 份經 SHA-256 驗證之開源寬鬆授權語料（共 13 個語料來源），新增 20,296 組片語邊界口語轉移（總計 31,924 組粵語二元詞組），顯著提升「我覺得」、「佢話」、「一個」、「唔知」等日常口語整句組字準確率，同時校準 `@CI:` 簡拼排序。
  - **英譯中／粵詞庫擴充 9.1 倍（18,281 個英文詞）：** 結合 Unicode CLDR 49.1（`Unicode-3.0`）與 Open Multilingual Wordnet（WordNet 3.0 / CWN / COW，經 OpenCC 正規化為香港繁體字形），將內建 `@E:` 英譯詞庫擴展至 18,281 個英文詞（例如輸入 `gas` 直出「煤氣」），於混合輸入與全域英譯功能全面即時生效。
  - **核心二進位瘦身：** 採用 `[profile.release] opt-level = "s"` 最佳化通用二進位（Universal `arm64` + `x86_64`）體積，維持零拷貝 `mmap` 讀取速度。
- **粵語優先預設：空白鍵翻頁與智慧粵語三大拼音輔助功能開箱即用：**
  - **獨立空白鍵行為（預設翻頁）：** 「智慧粵語」、「混合輸入」及「漢語拼音」各自擁有獨立的 `UseSpaceAsFirstCandidateSelectionKey` 設定，新安裝或未曾設定時預設為「往下翻頁（多頁候選詞翻頁）」，單頁候選詞及經典倉頡三代／五代仍維持按空白鍵直接送出；升級用戶原有明確儲存的值完整保留。
  - **智慧粵語三大輔助功能預設啟用：** 全新安裝或尚未設定舊值的用戶，在「智慧粵語」分頁下的 **「額外寬鬆懶音容錯」**（`FuzzyLazySounds`）、**「首字母簡拼」**（`EnablePhonologicalAbbreviations`，如 `mgs -> 唔該晒`、`tst -> 尖沙咀`、`dlc -> 凍檸茶`）及 **「首字母混拼」**（`EnableMixedPhonologicalAbbreviations`，如 `dunglc -> 凍檸茶`、`gwongdw -> 廣東話`）現改為預設啟用（`true`）；升級用戶若曾明確取消勾選任何一項，原有 `.plist` 選擇絕不被覆蓋。
- **粵語與混合輸入排序優化：**
  - 內建輸入法清單、系統選單列及 `Ctrl+\` 循環順序統一調整為：**`#1 智慧粵語` -> `#2 混合輸入（倉頡＋粵語＋英譯）` -> `#3 新耶魯（單字碼表）` -> `#4 鬆馳耶魯`**（其後為速成三代、倉頡三代、速成五代、倉頡五代、五筆畫、漢語拼音、好打注音、傳統注音）。
  - 「新耶魯（單字碼表）」於初次安裝預設隱藏，避免與「智慧粵語」混淆；若升級用戶原先的主要輸入法正是「新耶魯」，系統會自動保留其可見狀態，亦可隨時於偏好設定勾選開啟。
- **偏好設定全新 8 分頁人性化介面重整：**
  - 將舊版分散的 9 個分頁（「倉頡／速成」與「通用」重複設定）整合為直覺的 **8 個分頁**（**一般 ｜ 智慧粵語 ｜ 混合與碼表 ｜ 拼音／注音 ｜ 個人詞庫 ｜ 符號常用 ｜ 外觀與提示 ｜ 關於**）：
    - **「一般」分頁：** 將 **「介面語言」** 提升至頂部（免捲動即可切換），將互斥的 Shift／Caps Lock 核取方塊統一為單一 **「中／英切換鍵」** 下拉選單（啟用 Caps Lock 時自動停用啟動模式但保留原設定），成為聯想詞與英譯中／粵設定的唯一專區，並於 `Ctrl+Opt` 快捷鍵衝突時顯示清晰警告。
    - **「智慧粵語」分頁：** 標題更新為 **「智慧粵語設定」**，提供獨立空白鍵行為、數字標調與選字鍵重疊提示、常用快捷鍵小貼士，以及快速跳轉「一般」分頁連結。
    - **「混合與碼表」分頁：** 以單一主從清單統合 `#2 混合輸入`、粵語單字碼表、倉頡／速成三代與五代、五筆畫（含 `UIOJKL` 與 `G6` 小鍵盤）及自訂 `.cin`，依目前所選輸入法只顯示相關選項並無損保留各自 `.plist` 鍵值，以清晰二選一單選鈕取代互斥組字核取方塊。
    - **「拼音／注音」分頁：** 頂部新增 **漢語拼音 ｜ 好打注音 ｜ 傳統注音** 切換列，每頁只顯示該引擎專屬選項，並為漢語拼音新增空白鍵翻頁設定及為傳統注音提供獨立選字鍵設定。
    - **「個人詞庫」與「符號常用」分頁：** 加入即時儲存引導橫幅與整理工具列；「符號常用」為內建唯讀分類與缺少系統詞庫情況提供清晰引導橫幅。
    - **「外觀與提示」分頁：** 改為左右並排佈局讓 **即時候選字預覽** 常駐右側零捲動、簡化色彩選擇列為「預設下拉選單＋調色盤色塊」，並將半透明狀態列開關與浮動狀態列顯示狀態連動。
    - **全域底部工具列安全網：** 新增可逆 **「還原預設值...」**（保留介面語言、個人詞庫、常用文字、自訂詞表與 `.cin` 檔）、隨頁可開合的 **「試打區」**、按「套用」時的 **`✓ 已套用`** 即時回饋，以及尚有未儲存變更時的視窗關閉確認提示。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新...」**（或 **「偏好設定 -> 關於 -> 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.2.1.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **2027 New Year Lexicon Upgrade (Recooked `KeyKeyLexicon.klm`, Synced from KeyKeyWin v1.2.0):**
  - **Spoken Hong Kong Cantonese Sentence Bigrams:** Verified 36 SHA-256-pinned permissive open-source datasets across 13 sources (adding `HKCanCor` `CC-BY-4.0`, `CTCPC` `CC0-1.0`, `CLDR 49.1`, and `OMW WordNet`), cooking 20,296 phrase-bounded spoken Cantonese transitions (31,924 Cantonese bigrams total) that measurably improve everyday sentences such as `我覺得`, `佢話`, `一個`, and `唔知`, alongside calibrated `@CI:` abbreviation rankings.
  - **9.1x Expanded English-to-Hong Kong Lexicon (18,281 English Words):** Combines Unicode CLDR 49.1 (`Unicode-3.0`) and Open Multilingual Wordnet (WordNet 3.0 / CWN / COW normalized to Hong Kong Traditional glyphs via OpenCC) to expand the built-in `@E:` lookup index to 18,281 English words (for example `gas -> 煤氣`) across Mixed mode and global English translation.
  - **Smaller Universal Binary Footprint:** Enables `[profile.release] opt-level = "s"` for the Universal (`arm64` + `x86_64`) Rust engine staticlib while keeping zero-copy `mmap` lexicon lookups fast.
- **Cantonese-First Defaults: Space Paging & All 3 Smart Cantonese Helpers Enabled Out of the Box:**
  - **Independent Space Key Behavior (Next Page Default):** `Smart Cantonese`, `Mixed`, and `Hanyu Pinyin` each expose an independent `UseSpaceAsFirstCandidateSelectionKey` setting defaulting to `false` (Next Candidate Page on multi-page lists) for new or unset profiles, while single-page lists and classic Cangjie 3/5 preserve single-page Space commit. Explicit user-saved `.plist` values are never overwritten on upgrade.
  - **All 3 Smart Cantonese Helpers Default ON:** **Extra Fuzzy Lazy-Sound Tolerance** (`FuzzyLazySounds`), **Initial abbreviations** (`EnablePhonologicalAbbreviations`, e.g. `mgs -> 唔該晒`, `tst -> 尖沙咀`, `dlc -> 凍檸茶`), and **Mixed abbreviations** (`EnableMixedPhonologicalAbbreviations`, e.g. `dunglc -> 凍檸茶`, `gwongdw -> 廣東話`) now default to `true` when absent, while preserving explicit user-saved `false` across upgrades.
- **Refined Canonical 12-Item Built-In Input Method Order:**
  - Built-in input methods across Preferences, the macOS menu bar Input Menu, Floating Bar, and `Ctrl+\` cycle now follow: **`#1 Smart Cantonese` -> `#2 Mixed (Cangjie + Cantonese + EN)` -> `#3 NewYale (Single-Char Table)` -> `#4 RelaxHK`** (followed by Quick 3, Cangjie 3, Quick 5 HK, Cangjie 5 HK, 5-Stroke, Hanyu Pinyin, Smart Phonetic, Traditional Phonetic). `NewYale (Single-Char Table)` is suppressed by default on fresh installs unless it is already the user's `PrimaryInputMethod` or explicitly enabled in Preferences.
- **Redesigned 8-Tab Don Norman Preferences UI:**
  - Consolidated the fragmented 9-tab layout into **8 intuitive tabs** (**General | Smart Cantonese | Mixed & Tables | Pinyin / Phonetic | Phrases | Snippets | Appearance | About**):
    - **General:** Promoted **Interface Language** above the fold, unified Shift / Caps Lock toggles into a single 3-option **Chinese/EN Toggle** dropdown (non-destructively disabling Initial Input Mode when Caps Lock is active), established General as the single home for Associated Phrases and English Translation settings, and added a collision warning when `Ctrl+Opt` shortcuts conflict.
    - **Smart Cantonese:** Renamed heading to **Smart Cantonese Settings** (`智慧粵語設定`), added independent Space Key behavior, dynamic numeric-tone overlap hint, concise shortcut tips, and a quick link to General.
    - **Mixed & Tables:** Unified `#2 Mixed`, Cantonese `.cin` tables, Cangjie/Quick Gen 3 & Gen 5, 5-Stroke (`UIOJKL` + `G6` Numpad), and custom `.cin` tables in one lossless master-detail view with a clear 2-way compose mode radio selector and strictly contextual controls.
    - **Pinyin / Phonetic:** Added a top 3-engine segmented switcher (**Hanyu Pinyin | Smart Phonetic | Traditional Phonetic**), added Hanyu Pinyin Space Key behavior, and exposed independent Traditional Phonetic selection keys.
    - **Phrases & Snippets:** Added immediate-save clarity and top toolbar polish on Phrases, plus read-only built-in and missing-lexicon guidance banners on Snippets.
    - **Appearance:** Switched to a side-by-side layout keeping the **Live Preview** sticky on the right, simplified color pickers to two widgets (Preset dropdown + Color Swatch), and gated transparent floating bar on floating bar visibility.
    - **Global Footer Safety Nets:** Added reversible **Restore Defaults...** (preserving interface language, user phrases, snippets, custom tables, and `.cin` files), a collapsible **Sandbox** drawer usable from any tab, a **`✓ Applied`** confirmation pulse, and an unsaved-changes window close guard.
- **Upgrade Path:** Upgrade via **Floating Bar gear -> Check for Updates...** (or **Preferences -> About -> Check for Updates**) or run `KeyKeyMac-1.2.1.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.2.1.pkg` (~27 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.2.1-Universal.dmg` (~27 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister editions: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) (Windows 11) · [KeyKeyLinux](https://github.com/keithligh/KeyKeyLinux) (Ubuntu Linux) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.1.4...v1.2.1
