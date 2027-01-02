<div align="center">
  <img src="docs/assets/keykey-logo.png" alt="KeyKey for macOS 標誌" width="108" height="108" />
  <h1>KeyKey for macOS</h1>
  <p>
    <strong>經典 KeyKey 打字靈魂，為 macOS 原生重鑄。</strong><br />
    以<strong>粵語輸入為核心</strong>，同時內建<strong>完整 12 種繁體中文輸入法套件</strong>：連續整句<strong>智慧粵語</strong>、免切換<strong>混合輸入（倉頡＋粵語＋英譯）</strong>、<strong>鬆馳耶魯</strong>、<strong>新耶魯</strong>、<strong>速成與倉頡（三代與香港五代）</strong>、<strong>五筆畫</strong>、<strong>正統漢語拼音（香港繁體）</strong>、<strong>好打與傳統注音</strong>，以及一鍵匯入 <strong><code>.cin</code> 自訂碼表</strong>，全由零外部依賴、100% 離線的<strong>純 Rust 引擎</strong>驅動。
  </p>

  <table>
    <tr>
      <td align="center">
        🖥️🐧 <strong>跨平台 KeyKey 家族三端同步！</strong> 需要 Windows 或 Linux 版本？立即前往 <strong><a href="https://github.com/keithligh/KeyKeyWin">KeyKey for Windows 11 (<code>KeyKeyWin</code>) →</a></strong> &nbsp;|&nbsp; <strong><a href="https://github.com/keithligh/KeyKeyLinux">KeyKey for Ubuntu (<code>KeyKeyLinux</code>) →</a></strong><br />
        <sub>macOS、Windows 11 與 Ubuntu Linux 共用同一套純 Rust 核心、12 種輸入法、<code>.plist</code> 設定與個人詞庫 &nbsp;·&nbsp; 預設配搭 <a href="https://github.com/keithligh/NewYale"><strong>新耶魯 (NewYale)</strong></a> 粵語方案</sub>
      </td>
    </tr>
  </table>

  <p>
    <sub>KeyKeyMac 由 <strong>Keith Li</strong> 創作，歡迎於 <a href="https://www.linkedin.com/in/keithlihk/">LinkedIn</a> 或 <a href="https://keithli.com">keithli.com</a> 追蹤我</sub>
  </p>

  <p>
    <strong>繁體中文</strong> &nbsp;|&nbsp; <a href="README.en.md"><strong>English</strong></a>
  </p>

  <p>
    <a href="https://github.com/HarryW00/KeyKeyMac/releases/latest"><img src="docs/assets/badge-release.svg" alt="最新版本 v1.1.4" height="24" /></a>
    <a href="https://github.com/keithligh/KeyKeyMac"><img src="docs/assets/badge-star-zh.svg" alt="GitHub: 按 Star 支持專案" height="24" /></a>
    <a href="#下載及安裝"><img src="docs/assets/badge-platform.svg" alt="macOS 13+: Apple Silicon 與 Intel" height="24" /></a>
    <a href="#內建輸入法與常用快捷鍵"><img src="docs/assets/badge-hk.svg" alt="內建輸入法：粵、鬆、耶、速、倉、混、筆、拼、注、.cin" height="24" /></a>
    <a href="#核心系統架構"><img src="docs/assets/badge-rust.svg" alt="純 Rust 核心：零外部套件" height="24" /></a>
    <a href="#私隱保障與開源詞庫授權"><img src="docs/assets/badge-privacy.svg" alt="離線輸入法引擎、零追蹤" height="24" /></a>
    <a href="LICENSE.txt"><img src="docs/assets/badge-license.svg" alt="MIT 開源授權" height="24" /></a>
    <a href="README.en.md"><img src="docs/assets/badge-lang-en.svg" alt="README: English" height="24" /></a>
  </p>

  <p>
    <a href="#熱門功能一覽現已內建"><strong>熱門功能一覽</strong></a> &nbsp;·&nbsp;
    <a href="#下載及安裝"><strong>下載及安裝</strong></a> &nbsp;·&nbsp;
    <a href="#支援香港教育標準的正統漢語拼音輸入法"><strong>漢語拼音（香港教育標準）</strong></a> &nbsp;·&nbsp;
    <a href="#windowsubuntu-版本與新耶魯生態"><strong>跨平台與新耶魯</strong></a> &nbsp;·&nbsp;
    <a href="#初心與理念">初心與理念</a> &nbsp;·&nbsp;
    <a href="#介面與工具預覽">介面預覽</a> &nbsp;·&nbsp;
    <a href="#內建輸入法與常用快捷鍵">輸入法與快捷鍵</a> &nbsp;·&nbsp;
    <a href="#為何選擇-keykeymac">為何選擇 KeyKeyMac</a> &nbsp;·&nbsp;
    <a href="#核心系統架構">系統架構</a> &nbsp;·&nbsp;
    <a href="#私隱保障與開源詞庫授權">開源授權</a> &nbsp;·&nbsp;
    <a href="#發佈信任與簽署狀態release-trust--verification">信任與簽署</a> &nbsp;·&nbsp;
    <a href="#從原始碼編譯與測試">從原始碼編譯</a> &nbsp;·&nbsp;
    <a href="#支持與推廣">支持專案</a> &nbsp;·&nbsp;
    <a href="#作者">作者</a>
  </p>

  <br />
  <img src="docs/assets/hero-showcase.png" alt="KeyKeyMac 原生 AppKit 介面預覽：浮動狀態列、macOS 淺色與經典紫黑 10 鍵候選窗、18 分類符號表及反查提示" width="100%" />
</div>

<br />

## 熱門功能一覽（現已內建）

KeyKeyMac 以粵語輸入為核心，同時是一套完整的 **12 模式繁體中文輸入法套件**。許多用家經常詢問的進階功能，早已全面內建於 macOS、Windows 11 與 Ubuntu Linux 共用的純 Rust 核心之中，安裝即用：

1. **完整 12 種繁體中文輸入法＋自訂 `.cin` 碼表：** 除了**智慧粵語**、**混合輸入**、**鬆馳耶魯**與**新耶魯**外，習慣**速成（三代及香港五代）**、**倉頡（三代及香港五代）**、**五筆畫**、**正統漢語拼音（香港繁體）**、**好打注音**、**傳統注音**以及**自訂 `.cin` 碼表**的用家均可直接原生使用，無須在粵語與傳統形碼或音碼之間取捨。
2. **入英出中／粵（打英文單字直出粵語或繁體候選）：** 前往 `KeyKeyPreferences` 的 **偏好設定 → 一般**（或 **倉頡／速成**），勾選 **「打英文單字直出粵語／繁體翻譯候選（如 `but → 但係`、`forget → 唔記得`、`lift → 𨋢`）」** 即可啟用，全面支援**速成、倉頡、智慧粵語、漢語拼音及五筆畫**（例如 `apple → 蘋果`、`forget → 唔記得`、`but → 但係`、`lift → 𨋢`，候選窗附 `· 英譯` 標記，按 `Enter` 直出英文原文）。內建超過 2,000 筆常用詞條，並支援**匯入自訂英譯詞表**（`CustomEnglishTranslation.txt`）。
3. **混合輸入（`BlendedMixed`，徽章 `混`）：** 免切換輸入法，同一組字框同時支援**三代＋香港五代雙碼倉頡**（含已有精確字碼後的 3 至 4 碼字首延伸候選與動態餘碼提示，如 `喿 (+木)`）、**日常粵語拼音**、**英譯中／粵候選**，以及無縫直打**網址、電郵與英數符號**（如 `www.gov.hk`、`gpt4`、`12:30`；按 `Enter` 直接送出原文）。
4. **聯想詞與可選空白鍵循環翻頁（`v1.1.4`）：** 於 **偏好設定 → 一般**（或 **倉頡／速成**）勾選 **「啟用聯想詞」**，內建 **「廣東話口語優先（預設）」** 與 **「傳統書面語」** 雙詞庫模式及**自訂聯想詞表匯入**（`CustomAssociatedPhrases.txt`），並提供選用項目 **「按空白鍵翻頁聯想詞（多頁時翻至下一頁）」**（`AssociatedPhraseSpacePages`：多頁時按 `Space` 循環翻頁並於尾頁回到第 1 頁；單頁時仍自動關閉聯想詞並正常送出空白）。
5. **候選字詞旁即時顯示粵拼與聲調（`v1.1.4`）：** 於 **偏好設定 → 粵語** 勾選 **「候選字詞旁顯示粵拼與聲調（如 `hoeng1 gong2`）」**（`ShowCantonesePronunciation`），全面適用於**全部 5 種智慧粵語拼音方案**（新耶魯、耶魯、劉錫祥、教院及香港粵拼，直式與橫式候選窗均完整顯示），並依語境**區分多音字讀音**（如 `行` 區分 `haang4` 與 `hong4`）及**複合詞口語變音標註**（如 `阿爸阿媽` 顯示 `aa3 baa4 aa3 maa1`）。
6. **零衝突快捷鍵與 macOS 多桌面（Spaces）原生支援：** 所有容易與開發工具衝突的快捷鍵（單擊 `Shift` 或 `Caps Lock` 切換中英、組字時按 `Shift` 送出已輸入英文字母、`` ` `` 一點通、`Ctrl + Option + S` 繁簡切換、`Ctrl + Option + G` 重複輸出）均為**選用且預設停用**，不干擾 IDE 雙擊 `Shift` 或終端機寫作；浮動狀態列與所有候選及輔助視窗亦原生支援 macOS 多桌面（Spaces）自動跟隨。

---

## 初心與理念

**KeyKeyMac 源於一份熱愛，是 [`KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) 與 [`KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux) 的原生 macOS（Apple Silicon 與 Intel 通用）姊妹版本。** 過去近二十年，無數用家鍾愛經典 KeyKey，不是因為它花巧，而是因為它恰如其分：反應迅捷、浮動列清爽自然、候選字排序貼心順手、自訂 `.cin` 碼表隨插即用。

同時，我們亦希望透過順手自然的粵語輸入法，**守護並傳承粵語「我手寫我口」的書寫藝術**。能夠隨心所欲地打出日常粵語（如 `唔該晒`、`喺邊度`、`屋企`、`傾偈`），是粵語使用者珍貴的語言文化與生活印記。KeyKeyMac 在齊備全套繁體中文輸入法（速成、倉頡、五筆畫、注音與自訂 `.cin`）的基礎上，堅持以粵語輸入為先，讓粵語用家在 Mac 上同樣可以毫無阻礙地寫出自己的聲音。

**由零開始的淨室（Clean-Room）重構，並非分支（Fork），為未來二十年而建。** KeyKeyMac 與 `KeyKeyWin` 及 `KeyKeyLinux` 共用零外部依賴的純 Rust 語言引擎（`EngineRust/`）與 `"KKLM2026"` 零拷貝共享記憶體詞庫，配搭 macOS 原生 `InputMethodKit`（`IMKServer` / `IMKInputController`）、AppKit 非搶焦點浮動視窗、9 分頁 SwiftUI/AppKit 偏好設定，以及 macOS 系統內建 `libsqlite3.dylib` WAL 個人詞庫。

<p align="center">
  <a href="https://github.com/keithligh/KeyKeyMac"><img src="docs/assets/star-banner-zh.svg" alt="請在 GitHub 右上角點按 Star 支持 KeyKeyMac" width="100%" /></a>
</p>

---

## 熟悉手感，粵語優先的全套繁體中文體驗

- **貼近香港日常口語的智慧粵語、鬆馳耶魯與新耶魯：** 支援連續多字詞整句輸入，內建**新耶魯（NewYale，跨習慣融合預設）**、**耶魯粵語（Yale）**、**劉錫祥（Sidney Lau）**、**教院拼音（EduHK）**及**香港粵拼（LSHK Jyutping，永遠排於最後）**，並原封隨附作者 Keith Li 個人持續修訂的**鬆馳耶魯（RelaxHK）** `.cin`（`11,671` 筆）與跨習慣單字碼表**新耶魯（NewYale）**（源自 [`keithligh/NewYale`](https://github.com/keithligh/NewYale)）。
- **齊備所有香港與經典 KeyKey 輸入法：** 隨時切換經典 **速成三代**、**倉頡三代**、**速成五代（香港）**、**倉頡五代（香港）**、**混合輸入（倉頡＋粵語＋英譯，徽章 `混`）**、**五筆畫**（同時支援 `hspnz`、`wsadz` 及 Apple/HK `jklui`，另附可選六碼／T5 `uiojkl` 與 G6 數字小鍵盤單手模式）、**正統漢語拼音（香港繁體）**、**好打注音**與**傳統注音**，並可於 **偏好設定 → 一般** 或 **倉頡／速成** 開啟全域 **英譯粵語／繁體候選**（如 `but → 但係`、`forget → 唔記得`、`lift → 𨋢`，亦支援匯入 `CustomEnglishTranslation.txt`），完整保留香港繁體標準字形（`裏`、`着`、`羣`、`啓`、`峯`、`污`、`衞`、`綫`、`邨`、`滙`、`恒`、`麪`、`菓`、`鈎`）及 HKSCS 第二平面字元（如 `𨋢`），零 PUA 豆腐亂碼。
- **一鍵匯入自訂 `.cin` 碼表：** 於 **偏好設定 → 通用** 匯入 UTF-8、UTF-16 或 Big5/CP950 `.cin` 表格（或直接以 `KeyKeyPreferences.app` 開啟 `.cin`），支援即時組字與動態詞頻排序。
- **原生通用 macOS（`arm64` + `x86_64`），100% 離線輸入法引擎：** 支援 *跟隨 macOS 系統主題*、*淺色*、*深色* 與 *經典 KeyKey 紫黑主題*，在 Safari、Chrome、備忘錄、VS Code、JetBrains IDE 與終端機同樣流暢，**打字全程零聯網、零遙測追蹤，並與 Windows 版 `KeyKeyWin` 及 Ubuntu Linux 版 `KeyKeyLinux` 完全相容 `.plist` 設定與個人詞庫**。

---

## 支援香港教育標準的正統「漢語拼音」輸入法

KeyKeyMac 繼續堅持以 **智慧粵語（新耶魯 `NewYale`）** 作為預設輸入法；同時，為方便香港學生、教師、學校及習慣以普通話拼音書寫香港繁體中文的用家，KeyKeyMac 亦隨附獨立的一級繁體中文 **漢語拼音（`HanyuPinyin`，狀態徽章 `拼`）** 輸入法。我們期望以謙卑務實的開源社群力量，為日常課堂練習、功課撰寫與文件輸入多提供一個安靜、準確且完全離線的原生 macOS 選擇。

- **嚴格依循《漢語拼音方案》正統拼寫：** 支援單字及 2 至 4 字標準詞語全拼輸入，組字區清晰顯示分節拼音，並支援分段漸進上屏。嚴格區分 `ü`（打 `v`：`nv → 女`、`lv → 綠`、`nve → 虐`、`lve → 略`）與 `u`（`nu`、`lu`），依標準省略 `j/q/x/y` 後的兩點（`ju/qu/xu/yu`），支援隔音符號 `'`（`xi'an → 西安`、`qi'e → 企鵝`），預設支援 `1–9` 直接選字及 `Tab` 即時切換聲調，並可於 **偏好設定 → 拼音／注音** 開啟 **「以數字鍵 1–5 輸入聲調」** 正音練習模式（涵蓋課本「一」「不」變調）。不設簡拼或模糊音捷徑，專心配合標準聲韻母、聲調與繁體字形辨識練習。
- **對齊香港教育課程普通話讀音與香港繁體字形：** 詞庫建基於經 SHA-256 校驗的寬鬆授權開源語料（Unicode 16.0.0 `Unihan.zip` 與 `OpenCC` `HKVariants`），以《通用規範漢字字典》（`kTGHZ2013`）與《普通話異讀詞審音表》為普通話標準讀音基準（如 `laji → 垃圾`、`xingqi → 星期`、`qi'e → 企鵝`、`weifeng → 微風`、`woniu → 蝸牛`、`baokuo → 包括`、`yeti → 液體`），並依香港《常用字字形表》（`kHKGlyph`）與《香港小學學習字詞表》優先呈現香港規範繁體字形（如 `衞生`、`麪包`、`裏面`、`温暖`、`路線`、按讀音區分 `着` 與 `著`，以及 `邨`、`埗`、`鰂`、`八達通`、`課室` 等香港生活詞彙）與香港書面引號「」／『』。
- **開箱即用，與既有 macOS 體驗無縫銜接：** macOS 選單列輸入法選單、浮動狀態列、`Ctrl + \` 切換、「偏好設定 → 拼音／注音」、「反查漢語拼音」（完整顯示一至四聲與輕聲標調）、一點通 `` `p<拼音> `` 反查及「偏好設定 → 詞庫」漢語拼音自訂詞彙管理均已完整整合；完全離線運作，零追蹤、零廣告，適合家庭與校園 Mac 電腦使用。

---

## 下載及安裝

> [!TIP]
> **同時使用 Windows 11 或 Ubuntu Linux？** KeyKey 家族三端均提供原生正式版：**[前往下載 KeyKey for Windows 11（`keithligh/KeyKeyWin`）→](https://github.com/keithligh/KeyKeyWin)** &nbsp;|&nbsp; **[前往下載 KeyKey for Ubuntu（`keithligh/KeyKeyLinux`）→](https://github.com/keithligh/KeyKeyLinux)**（設定 `.plist` 與 SQLite 個人詞庫於 macOS、Windows 與 Ubuntu Linux 之間完全互通）。

**macOS 13 Ventura 或更新版本（通用版本：Apple Silicon `arm64` 及 Intel `x86_64`）：**

| 安裝檔案 | 說明 |
| :--- | :--- |
| **[`KeyKeyMac-1.1.4.pkg`](https://github.com/HarryW00/KeyKeyMac/releases/download/v1.1.4/KeyKeyMac-1.1.4.pkg)** | **推薦：** macOS 原生安裝程式（安裝至 `~/Library/Input Methods/KeyKey.app` 並自動註冊至 macOS 輸入來源） |
| [`KeyKeyMac-1.1.4-Universal.dmg`](https://github.com/HarryW00/KeyKeyMac/releases/download/v1.1.4/KeyKeyMac-1.1.4-Universal.dmg) | 通用磁碟映像檔（內附 `KeyKeyMac-1.1.4.pkg`、`Uninstall KeyKeyMac.command` 解除安裝腳本與授權文件） |
| [所有版本（`v1.1.4`）](https://github.com/HarryW00/KeyKeyMac/releases/latest) | 版本更新紀錄與 [`SHA256SUMS.txt`](https://github.com/HarryW00/KeyKeyMac/releases/download/v1.1.4/SHA256SUMS.txt)（SHA-256 校驗值） |

> [!IMPORTANT]
> **目前公開發佈檔案為未簽署／未公證（ad-hoc 簽署）。** 本分支現時發佈的 `KeyKeyMac-1.1.4.pkg` 與 `KeyKeyMac-1.1.4-Universal.dmg` 沒有 Apple Developer ID 簽名，亦未經 Apple 公證，因此 macOS Gatekeeper 會顯示警告，屬預期行為。信任錨點是**官方儲存庫**加上**您獨立核對的 SHA-256**；請先完成以下校驗再安裝，詳見[發佈信任與簽署狀態](#發佈信任與簽署狀態release-trust--verification)與 [`ReleaseNotes.md`](ReleaseNotes.md)。

### 獨立核對 SHA-256（安裝前建議先做）

```bash
cd ~/Downloads
REPO="HarryW00/KeyKeyMac"
VERSION="1.1.4"
curl -fsSLO "https://github.com/${REPO}/releases/download/v${VERSION}/SHA256SUMS.txt"
shasum -a 256 -c SHA256SUMS.txt
# 手動核對替代做法：
shasum -a 256 ~/Downloads/KeyKeyMac-${VERSION}.pkg
```

- **相符代表通過：** `shasum -a 256 -c SHA256SUMS.txt` 會逐行核對清單內檔案的實際摘要，全部顯示 `OK` 即表示下載檔與發佈清單一致。
- **不符即不要安裝：** 若任何一行顯示 `FAILED`，請勿安裝該檔案；請刪除後重新由官方儲存庫的 Releases 頁面下載，並重新執行上述校驗。
- 本文件針對 fork 發佈通道 `HarryW00/KeyKeyMac`；上游儲存庫 `keithligh/KeyKeyMac` 的建置會指向 `keithligh/KeyKeyMac`，請以您實際下載來源儲存庫的 `SHA256SUMS.txt` 為準（建置通道設定見[發佈信任與簽署狀態](#發佈信任與簽署狀態release-trust--verification)）。
- 由原始碼自行編譯是無需信任預編譯檔案的替代路徑，詳見[從原始碼編譯與測試](#從原始碼編譯與測試)。

### 3 步完成 macOS 安裝

1. **下載並執行 `KeyKeyMac-1.1.4.pkg`**（或開啟 `KeyKeyMac-1.1.4-Universal.dmg` 後雙擊 `KeyKeyMac-1.1.4.pkg`）。
   > **macOS Gatekeeper 提示（未簽署／未公證之 ad-hoc 開源版本）：** 本版本沒有付費 Apple Developer ID 簽署與公證，若系統顯示「無法驗證開發者」或「Apple 無法檢查是否包含惡意軟體」，屬預期行為。**請先完成上方 SHA-256 校驗**，再選擇以下其中一種方式：
   > - **按右鍵（或按住 Control 點按）** `KeyKeyMac-1.1.4.pkg` → 選擇「**打開**」，或前往「**系統設定 → 隱私權與安全性**」點按「**強制打開**」；或
   > - **僅在核對 `SHA256SUMS.txt` 之後**，在終端機移除此下載檔的隔離屬性（不應作為預設做法）：
   >   ```bash
   >   xattr -dr com.apple.quarantine ~/Downloads/KeyKeyMac-1.1.4*
   >   ```
   > - 請**不要**全域停用 Gatekeeper 或系統安全評估；上述步驟只針對此單一已核對的安裝檔。
2. **依安裝精靈完成安裝：** 會將 `KeyKey.app` 安裝至 `~/Library/Input Methods/KeyKey.app`（並自動清理舊版 `/Library/Input Methods/KeyKey.app`）且自動註冊 **KeyKey** 輸入來源。
3. **切換至 KeyKey：** 按 **`⌃Space`**（`Control + Space`）或地球儀鍵（`🌐`）。若選單列未即時顯示 **KeyKey**，請前往「**系統設定 → 鍵盤 → 文字輸入 → 輸入來源 → 編輯… → `+` → 繁體中文 → KeyKey**」手動勾選，或登出再登入一次。

### 更新與乾淨解除安裝

- **應用程式內手動檢查更新：** 點按浮動語言列 `⚙`（或選單列輸入法選單）→ **檢查更新…**，或前往 **偏好設定 → 關於 → 立即檢查更新**。`KeyKeyPreferences.app` 僅於您主動點按時透過 HTTPS 查詢 GitHub Releases（啟動與背景零聯網）。在已設定 `update_public_keys` 的專案簽署建置（`project-signed`）中，更新程式會先驗證 `KeyKeyMac-UpdateAuth.json` 對固定公鑰的 Ed25519 真實性聲明，再核對 `SHA256SUMS.txt`、預期的 owner/repo/tag 下載路徑與安裝檔摘要，全部通過才建立 `0700` 暫存目錄與 `0600` 安裝檔；預設 `unsigned-unkeyed` 建置則在連網前直接拒絕，並以本地化訊息引導您手動核對 SHA-256 或由原始碼建置（絕不以校驗清單作為唯一信任）。核對通過後會先顯示已驗證的檔名與 SHA-256（專案簽署模式另顯示金鑰指紋），必須由您明確點按 **「開啟安裝程式」（Open Installer）** 才會開啟安裝檔（絕不自動開啟）。失敗時會以本地化訊息提示重試、前往發佈頁面手動核對或從原始碼編譯；升級完整保留 `~/Library/Application Support/KeyKey`（目錄 `0700`／檔案 `0600`）。
- **零殘留解除安裝：** 雙擊 `.dmg` 內的 **`Uninstall KeyKeyMac.command`**（或執行 `"./Packaging/macOS/Uninstall KeyKeyMac.command"`），即可自動停用並移除 `KeyKey.app` 與安裝收據，並預設安全保留 `~/Library/Application Support/KeyKey` 個人詞庫與自訂 `.cin` 表格（權限維持僅限擁有者 `0700`／`0600`；可於提示時選擇一併清除或加上 `--purge-user-data`）。

---

## Windows、Ubuntu 版本與新耶魯生態

| 姊妹開源專案 | 平台／定位 | 為何與 KeyKeyMac 完美配搭 |
| :--- | :--- | :--- |
| **[`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin)** | **Windows 11 原生姊妹版**（`x64` 與 `WOW64 x86` TSF + Direct2D） | 同時使用 Windows 電腦，或想推薦給身邊的 Windows 親友與同事？**[`KeyKeyWin`](https://github.com/keithligh/KeyKeyWin)** 是原生 Windows 11 旗艦姊妹版本，共用同一套零外部依賴純 Rust 核心、`"KKLM2026"` 零拷貝詞庫、12 種內建輸入法、`.plist` 偏好設定與 `SmartMandarinUserData.db` SQLite WAL 個人詞庫（`~/Library/Application Support/KeyKey` ↔ `%APPDATA%\KeyKey` 無縫搬移）。 |
| **[`keithligh/KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux)** | **Ubuntu Linux 原生姊妹版**（Ubuntu 24.04+ `amd64` 與 `arm64` `.deb`，IBus + GTK 3 + Cairo） | 同時使用 Ubuntu Linux 桌面或開發工作站（包括 Apple Silicon Ubuntu 虛擬機）？**[`KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux)**（KeyKey for Ubuntu）與 `KeyKeyMac` 維持 100% 相同的打字邏輯、外觀主題與個人詞庫結構（`~/Library/Application Support/KeyKey` ↔ `~/.local/share/KeyKey` 直接互通）。 |
| **[`keithligh/NewYale`](https://github.com/keithligh/NewYale)** | **新耶魯（`NewYale`）香港粵語方案及 `.cin` 碼表**（收錄 `27,050` 漢字及 HKSCS） | **[`NewYale`（新耶魯）](https://github.com/keithligh/NewYale)** 是**專為配搭 KeyKey 家族（`KeyKeyWin`、`KeyKeyMac` 與 `KeyKeyLinux`）而淨室研發**的多習慣香港粵語拼音方案，同時驅動連續整句**智慧粵語**（預設方案）及內建 **`NewYale.cin`** 單字碼表的離線動態詞頻學習。無須重新學過一套拼音，亦免打聲調數字 `1–6`，即可自然混用**耶魯拼音**、**香港身份證與街牌英文拼法**（`gwaan`／`kwan`／`guan` 皆可直出 `關`）、**劉錫祥**、**教院**、**廣東**及單步口語**懶音**。 |

---

## 介面與工具預覽

以下所有截圖均直接擷取自 KeyKeyMac 正式版原生 **AppKit / CoreText** 輸入法浮動介面與 **SwiftUI** `KeyKeyPreferences.app` 偏好設定程式（Retina 高解析度）。

### 原生螢幕輔助工具與 macOS 選單列狀態圖示

<p align="center">
  <img src="docs/assets/imk-tools-showcase.png" alt="KeyKeyMac 46 鍵螢幕標點符號鍵盤、深色模式符號表、橫式經典候選窗與 macOS 深淺色 Retina 選單列狀態圖示" width="100%" />
</p>

<p align="center">
  <sub><strong>上排：</strong>46 鍵 QWERTY 螢幕標點符號鍵盤（<code>Ctrl + Option + ,</code>）與深色模式 18 分類符號表（<code>Ctrl + Option + .</code>） · <strong>中排：</strong>橫式經典候選字列 · <strong>下排：</strong>清晰銳利的 macOS 深淺色 Retina 選單列範本圖示與輸入模式徽章（<code>粵 鬆 耶 速 倉 混 筆 拼 注 A 全 簡</code>）。</sub>
</p>

### 偏好設定與個人化調整（`KeyKeyPreferences.app`）

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/prefs-cantonese.png" alt="KeyKeyPreferences 智慧粵語設定分頁" width="100%" /><br />
      <sub><strong>智慧粵語（<code>粵語</code>）：</strong>切換新耶魯（預設）／耶魯／劉錫祥／教院／粵拼、香港懶音容錯、聲母簡拼與空白鍵功能設定。</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/prefs-cangjie.png" alt="KeyKeyPreferences 倉頡與速成五代及三代設定分頁" width="100%" /><br />
      <sub><strong>倉頡與速成（<code>5代 / 3代</code>）：</strong>獨立管理香港五代與經典三代設定、萬用字元（<code>*</code> / <code>?</code>）、標點寬度及非 Big5 香港增補字集輸出。</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/prefs-generic-cin.png" alt="KeyKeyPreferences 通用形碼與自訂 .cin 碼表管理分頁" width="100%" /><br />
      <sub><strong>通用與自訂 <code>.cin</code> 管理（<code>通用</code>）：</strong>統一管理鬆馳耶魯、新耶魯與內建香港形碼模組，支援一鍵匯入自訂 <code>.cin</code> 表格與動態字頻排序。</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/prefs-appearance.png" alt="KeyKeyPreferences 外觀主題與即時候選字預覽分頁" width="100%" /><br />
      <sub><strong>外觀與即時預覽（<code>外觀</code>）：</strong>自由切換 macOS 系統主題、淺／深色與經典 KeyKey 紫黑配色、直／橫式候選窗、自訂色彩與即時打字測試區。</sub>
    </td>
  </tr>
</table>

---

## 內建輸入法與常用快捷鍵

### 12 種內建輸入法 + 無限擴充自訂 `.cin` 碼表

| 輸入法 | 徽章 | 特色與核心能力 |
| :--- | :---: | :--- |
| **智慧粵語（`SmartCantonese`）** | `粵` | 連續多音節 Viterbi 引擎，支援**新耶魯（預設）**、**耶魯**、**劉錫祥**、**教院**及**香港粵拼（永遠排最後）**；預設新耶魯內建單步口語懶音容錯、每鍵即時 `1–9, 0` 選字、漸進選詞、可選候選字旁即時粵拼與聲調標註（`v1.1.4`，含多音字與口語變音）及 10 秒反查提示。 |
| **鬆馳耶魯（`RelaxHK`）** | `鬆` | 作者 Keith Li 基於耶魯個人修訂的 `.cin` 碼表（`DataTables/Relaxhk.cin`，`11,671` 筆，原封隨附），支援寬鬆懶音拼法與常用字置頂（MRU）。 |
| **新耶魯（`NewYale`）** | `耶` | 隨附跨習慣香港粵語單字 `.cin`（`DataTables/NewYale.cin`，源自 [`keithligh/NewYale`](https://github.com/keithligh/NewYale)，`179,651` 筆），保留高達 `4,096` 筆精確同音字候選。 |
| **速成三代** | `速` | 經典 KeyKey 三代速成（預設 `BIG5-HKSCS` 字集），經 NFC 去重與零 PUA 豆腐字處理，具獨立三代偏好設定，並可開啟全域英譯候選與聯想詞。 |
| **倉頡三代** | `倉` | 經典 KeyKey 三代倉頡（預設 `BIG5-HKSCS` 字集），保留經典首選排序與零 PUA 豆腐字處理，具獨立三代偏好設定。 |
| **速成五代（香港）** | `速` | 正宗香港五代速成，支援動態常用字置頂、經典 `z*` 標點優先、香港標準字形與 HKSCS。 |
| **倉頡五代（香港）** | `倉` | 香港倉頡五代，保留香港字形寫法（`裏`、`着`、`羣`、`啓`、`邨`、`滙`、`恒`、`麪`）與 `<首碼>*<尾碼>` 萬用字元。 |
| **混合輸入（倉頡＋粵語＋英譯）（`BlendedMixed`）** | `混` | 免切換同時輸入三代＋香港五代雙碼倉頡（可選優先世代，支援精確字碼後的 3 至 4 碼字首延伸與 `喿 (+木)` 動態餘碼提示）、粵語連續拼音（沿用智慧粵語方案）、英文直譯粵語／繁體（如 `apple → 蘋果`、`but → 但係`、`forget → 唔記得`、`lift → 𨋢`）及網址／電郵／英數直打（如 `www.gov.hk`、`gpt4`、`12:30`），候選窗標註來源標籤（`倉`、`粵`、`英譯`、`EN`），按 `Enter` 直出英文原文。 |
| **五筆畫** | `筆` | 同時支援標準 `hspnz`、香港粵語 `wsadz` 及 macOS／六碼 `jklui`（`o` 為 `*` 萬用字元），並可於 **偏好設定 → 通用 → 五筆畫** 啟用六碼／T5 **`uiojkl`**（`l` 為 `*`）與 **G6 數字小鍵盤單手模式**（`78945 = 一丨丿丶乛`、`6 = *`、`.` 刪筆／返回、`0` 鎖定 `1–9` 選字、`+ / -` 翻頁）。 |
| **漢語拼音（`HanyuPinyin`）** | `拼` | 支援香港教育標準的正統普通話繁體漢語拼音（全拼單字及 2–4 字標準詞語），嚴格 `ü → v`（`nv`/`lv`/`nve`/`lve`）與 `'` 隔音符號，以《通用規範漢字字典》與香港《常用字字形表》為讀音及字形基準，支援 `Tab` 切換聲調、可選 `1–5` 數字聲調練習模式、反查漢語拼音及詞庫自訂詞管理。 |
| **好打注音** | `注` | 採用 2026 McBopomofo + OpenFormosa 語料的連續整句注音 Viterbi 引擎，支援 5 種鍵盤排列與 `BopomofoCorrection` 簡拼糾錯。 |
| **傳統注音** | `注` | 經典逐字注音模式，支援 5 種鍵盤排列與可選 Big5 字集篩選。 |
| **自訂 `.cin` 碼表** | `泛` | 支援匯入 UTF-8、UTF-16 與 Big5/CP950 `.cin` 表格、HKSCS 第二平面字元（`𨋢`）及動態詞頻學習。 |

### macOS 日常快捷鍵

| 快捷鍵 | 功能說明 |
| :--- | :--- |
| `⌃Space` 或 `🌐`（地球儀鍵） | 切換 macOS 輸入來源至 **KeyKey** |
| `Shift` *（單擊，選用）* 或 `Caps Lock` *（選用）* | 切換中文／英文模式 *（預設停用，絕不干擾 PyCharm／IntelliJ 雙擊 `Shift` 等 IDE 快捷鍵；可於「偏好設定 → 一般」啟用）* |
| `Ctrl + \` | 循環切換已啟用的 KeyKey 輸入法模組 |
| `1–9, 0` | 每鍵即時 10 鍵選取候選字詞 |
| `Space` | 送出首選／反白候選字 *（預設）* 或翻頁 *（可於「偏好設定 → 粵語」自訂；另可於「偏好設定 → 一般」或「倉頡／速成」開啟聯想詞多頁空白鍵循環翻頁）* |
| `Ctrl + 2..6` 或 `Shift + ←/→` + `Enter` | 打字途中即時儲存個人粵語詞彙 |
| `Tab` | 粵語組字時手動斷詞分節 |
| `Ctrl + Option + .` | 開啟 18 分類 **符號與常用文字選擇器** |
| `Ctrl + Option + ,` | 開啟 46 鍵 **螢幕標點符號鍵盤** |
| `Ctrl + Option + S` *（選用）* | 選用快捷鍵：切換繁體／簡體中文（`OpenCC` 繁轉簡；預設停用，浮動列 `[繁]`／`[簡]` 隨時可按） |
| `Ctrl + Option + G` *（選用）* | 選用快捷鍵：重複輸出上一次送出文字 *（預設停用）* |
| `Ctrl + 9` | 開啟即時 **數學運算器（Evaluator）** |
| `` ` `` *（選用）* | 選用 **一點通（One-Key）** 選單 *（預設停用，不干擾寫程式或 Markdown）* |

---

## 為何選擇 KeyKeyMac

| 比較項目 | 2009 舊版 macOS KeyKey | KeyKeyMac（`v1.1.4`，2026） |
| :--- | :--- | :--- |
| **系統架構** | 舊式 32 位元 Intel / Objective-C++ | **原生通用執行檔（Apple Silicon `arm64` + Intel `x86_64`）** `InputMethodKit` + 零套件純 Rust 核心 |
| **詞庫記憶體** | 每鍵查詢 SQLite | **`KKLM2026`（`KeyKeyLexicon.klm`，約 `45.3 MiB`）** 零拷貝 POSIX `mmap(PROT_READ, MAP_SHARED)` 與 FNV-1a 校驗 |
| **個人詞庫同步** | 舊式跨程序 RPC | macOS 系統內建 **`libsqlite3.dylib`（WAL 模式）** 跨進程 `data_version` 即時同步 |
| **粵語與香港支援** | 簡單查表或偏重注音 | **連續智慧粵語 Viterbi**（新耶魯預設／耶魯／劉錫祥／教院／粵拼排最後）+ **鬆馳耶魯** + **新耶魯** + 香港 **速成／倉頡 `3代` 與 `5代`** + **混合輸入（倉頡＋粵語＋英譯）** + **五筆畫 G6** + 正統 **漢語拼音（香港繁體）** |
| **跨平台相容** | 舊格式互不相通 | 與 [`KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) 及 [`KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux) **100% 相容 `.plist` 與 SQLite WAL 個人詞庫**，macOS ↔ Windows ↔ Ubuntu Linux 無縫遷移 |
| **授權與語料** | 舊式二進位資料庫 | **MIT 開源授權**；**27 個經 SHA-256 校驗的寬鬆授權上游資料集（11 個來源）** + 內嵌 WHATWG HKSCS-2016（`CC0-1.0`）+ `Relaxhk.cin`（`MIT`）與 `NewYale.cin`（`MIT`／`CC-BY-4.0`） |

---

## 核心系統架構

<p align="center">
  <img src="docs/assets/architecture-overview.svg" alt="KeyKeyMac 系統架構圖：27 個寬鬆授權語料建置流程與原生 macOS InputMethodKit + Rust 執行架構" width="100%" />
</p>

1. **零外部套件純 Rust 核心（`EngineRust/`）：** 編譯為通用靜態函式庫（`libkeykey_engine.a`，零外部 Cargo crate），透過 `macos_ffi.rs` 直接銜接 macOS 內建 `libsqlite3.dylib`、POSIX `mmap` 與 `CoreFoundation`（`CFStringNormalize` NFC 與 CP950/Big5-HKSCS）。
2. **零拷貝 `KeyKeyLexicon.klm`（`"KKLM2026"` v2）：** 唯讀 POSIX `mmap` 映射與 FNV-1a 完整性校驗，實現低於 1 毫秒冷啟動。
3. **嚴格離線 `InputMethodKit` 防火牆：** `KeyKey.app/Contents/MacOS/KeyKey` 零網路函式庫符號（編譯期 `nm -u` 強制核驗）；手動更新檢查與強制 `SHA256SUMS.txt` 校驗僅於獨立的 `KeyKeyPreferences.app` 內按需執行。
4. **凍結 C ABI 與唯讀下游核心：** 61 個 `kk_*` 符號的執行緒／擁有權／panic 收容契約見 [`docs/FFI_CONTRACT.md`](docs/FFI_CONTRACT.md)；`EngineRust/`、`DataTables/` 與 `Tools/BuildDatabase.py` 為上游 `keithligh/KeyKeyWin` 的唯讀下游鏡像，本倉庫不直接修改，且零新增 Cargo crate。

---

## 私隱保障與開源詞庫授權

- **輸入法引擎 100% 完全離線：** `KeyKey.app` 不含任何網路程式碼，亦不開啟任何網路連線；您的打字內容與個人詞庫絕不離開本機。
- **僅於主動點按時檢查更新：** `KeyKeyPreferences.app` 啟動及背景零聯網，僅在您點按「立即檢查更新」時透過 HTTPS 連線至 GitHub Releases；專案簽署建置先核對 `KeyKeyMac-UpdateAuth.json` 與 `SHA256SUMS.txt`，預設 `unsigned-unkeyed` 建置則拒絕任何未驗證更新。
- **本機使用者資料僅限擁有者：** 應用程式管理的 `~/Library/Application Support/KeyKey` 目錄為 `0700`、檔案為 `0600`（含 SQLite 附屬檔），啟動時執行非破壞性有界限遷移並誠實回報殘餘限制。
- **27 個寬鬆授權語料防火牆（11 個上游來源，`Tools/BuildDatabase.py`）：** 僅採用 `MIT`、`CC0-1.0`、`CC-BY-4.0`、`Apache-2.0` 與 `Unicode-3.0` 資料集（嚴格排除 `GPL`/`LGPL`/`CC-BY-SA`/`ODbL`/`NC`/`BSD-3-Clause`）。完整授權與校驗紀錄見 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)、`.pkg` 授權頁面及 **偏好設定 → 關於 → 檢視授權與鳴謝…**。

---

## 發佈信任與簽署狀態（Release Trust & Verification）

- **目前公開發佈狀態：未簽署／未公證（ad-hoc 簽署）。** 本分支現時發佈的 `.pkg` 與 `.dmg` 沒有 Apple Developer ID 簽署，且未經 Apple 公證（Apple 並未驗證此版本）；macOS Gatekeeper 會顯示警告，屬預期行為。信任錨點是**官方原始碼儲存庫**加上**您獨立核對的 SHA-256**，請依[下載及安裝](#下載及安裝)的 `SHA256SUMS.txt` 校驗步驟自行確認後再安裝。
- **專案更新真實性（Ed25519 分離式簽章）：** 發佈可附帶由離線維護者金鑰簽署的 `KeyKeyMac-UpdateAuth.json` 真實性聲明（Apple CryptoKit `Curve25519.Signing`）；應用程式只信任建置時由 `Tools/release-channel.conf` 的 `update_public_keys` 固定於 `KeyKeyBuildConfig` 的公鑰（1–2 把金鑰支援分階段輪換）。聲明以規範化位元組綁定發佈通道（owner/repo）、tag、版本、安裝檔名稱、`SHA256SUMS.txt` 摘要、安裝檔摘要與金鑰指紋（`key_fingerprint`）。任何缺漏、重複、格式錯誤／非規範化、未知或錯誤金鑰、重放、超大輸入或綁定不符，都會在建立暫存目錄或下載前 fail closed；驗證通過的 UI 會顯示已固定的金鑰指紋。
- **誠實的未固定金鑰模式（`unsigned-unkeyed`）：** 預設設定不含任何 `update_public_keys`，因此預設建置模式為 `unsigned-unkeyed`：應用程式內更新程式會拒絕檢查、下載、暫存或開啟任何更新，**絕不退回以校驗清單作為唯一信任**，並以本地化訊息引導您由官方發佈頁面手動核對 `SHA256SUMS.txt` 的 SHA-256，或由原始碼自行建置。未簽署版本絕不會被標示為已由專案簽署；Apple 簽署模式（`dist/SIGNING_MODE` 的 `unsigned-unnotarized`／`signed-notarized`）與專案更新真實性模式（`unsigned-unkeyed`／`project-signed`）分開追蹤，兩者互不代替。
- **信任模型的界線（同一發佈通道）：** 在未固定金鑰模式下，`SHA256SUMS.txt`、預期的 owner/repo/tag 下載路徑與 GitHub API 提供的 `sha256` 資產摘要同樣來自 GitHub Releases 的**同一發佈通道**，只屬通道內的縱深防禦（defense-in-depth），因此本專案選擇在未固定專案金鑰時拒絕應用程式內更新，而不是假裝已完成獨立真實性驗證。Apple Developer ID／公證（notarization）身分驗證是另一項獨立前置條件。
- **離線金鑰工具與保管：** 金鑰生成／指紋／簽署／驗證工具為 `Tools/release/keykey-update-auth.swift`（`keygen`、`fingerprint`、`sign`、`verify`，僅用 Apple CryptoKit，無網路），發佈真實性守門為 `Tools/release/verify-release-assets.sh`；私鑰永不出現在儲存庫、`dist/`、`build/`、CI 或日誌中。保管、備份、指紋固定與分階段輪換規則見 [`docs/KEY_CUSTODY.md`](docs/KEY_CUSTODY.md)。
- **本機使用者資料權限（僅限擁有者，owner-only）：** 應用程式管理的使用者資料根目錄（預設 `~/Library/Application Support/KeyKey`）及其目錄為 `0700`、檔案為 `0600`；涵蓋偏好 `.plist`、罐頭訊息、自訂關聯／英譯文字、自訂 `.cin` 碼表、重載標記、詞庫 SQLite 資料庫與其 `-wal`／`-shm`／`-journal`／`.epoch` 附屬檔。新寫入自建立起即為 `0600`，原子替換只會收緊、絕不擴大權限並移除 setuid／setgid／sticky 特殊位元。啟動與偏好設定載入時會執行有界限（預設 20,000 個項目／2.0 秒，可用 `KEYKEY_PERMISSION_MIGRATION_MAX_ENTRIES`／`KEYKEY_PERMISSION_MIGRATION_MAX_SECONDS` 覆寫）、冪等且非破壞性的遷移（migration，`KeyKeyUserDataPermissions`）：絕不跟隨符號連結、跳過硬連結（hardlink）／非一般檔案／其他使用者擁有項目，不刪除、不截斷、不移動、不強制清除不可變旗標、不對根目錄以外路徑 chmod。殘餘（residual）限制會誠實回報而非過度宣稱：明確擴充 ACL 不會被剝除、硬連結會被略過、不可寫入（unwritable）／不可變更／root 擁有的舊項目維持不動，SQLite 附屬檔由共用 Rust 引擎建立，存在毫秒級 create→chmod 窗口（由 `0700` 父目錄與鎖內收緊緩解）。失敗只會產生非致命警告（精簡 `NSLog` 與非模態偏好設定提示），不阻擋啟動或打字。解除安裝程式預設安全保留 `~/Library/Application Support/KeyKey`，只在明確要求（`--purge-user-data`）時清除；安裝程式只修復 `~/Library`、`~/Library/Input Methods`、`~/Library/Caches` 的 `0700` 權限，絕不觸碰使用者資料根目錄。完整事實見 [`docs/SYSTEM_KNOWLEDGE.md`](docs/SYSTEM_KNOWLEDGE.md)。
- **引擎邊界與執行緒契約：** 凍結的 61 個 `kk_*` C ABI 符號契約（[`docs/FFI_CONTRACT.md`](docs/FFI_CONTRACT.md)）定義執行緒類別、擁有權／`kk_bytes_free` 規則、每個匯出函式的 panic 收容（`catch_unwind`）與安全回退；Swift 端以 `NSRecursiveLock` 落實鎖紀律（`KeyKeyRuntime`、`KeyKeyPlistHandle`、`KeyKeyPhraseBridge`），靜態稽核 `Tools/check-ffi-contract.py` 拒絕未加鎖呼叫點。確定性 C property／mutation／concurrency harness（`Tools/tests/kk_abi_property.c`，涵蓋全部 61 個符號的有效與畸形案例）在正常、ASan 與 TSan 下執行（`./Tools/run-c-abi-tests.sh`、`./Tools/run-sanitizer-tests.sh asan|tsan`），另有 Swift 邊界 fuzz／誤用／並行測試 `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift`。`EngineRust/` 維持唯讀下游鏡像，零新增 Rust crate。
- **可靠且有時限的測試與真實計數：** 所有測試層級都經 `Tools/run-with-timeout.py` 包裝，逾時（timeout）預設集中於 `Tools/test-timeouts.env`（行程群組終止、exit 124／`[TIMEOUT]`）；每次執行使用獨立暫存根目錄與環境（`KEYKEY_TEST_ROOT`、`KEYKEY_UPDATE_STAGING_ROOT`、`KEYKEY_KEEP_TEST_TMP=1`），以 hermetic 隔離方式互相獨立可並行。單一夾具入口為 `bash Tools/run-fixture-tests.sh`；測試計數由原始碼推導並以 `python3 Tools/test-inventory.py --check-docs` 核對文件（真實計數：129 Rust 單元 + 12 ABI + 5 Unicode，另加 61 符號 C property harness、M2 Swift 測試套件 `KeyKeyM2*Tests` 與 Python／shell 夾具套件）；表面覆蓋與手動專用理由由 `python3 Tools/test-surface-inventory.py --repo-root .` 與 `Tools/test-surface-map.json` 檢查（`Tools/ScreenshotGen.swift` 僅手動使用，附型別檢查冒煙測試）。
- **macOS 平台能力探測、安裝程式擺放與隔離屬性誠實性：** 系統整合一律經 `MacOS/Shared/KeyKeyPlatformGuards.swift` 的能力探測與具型別回退（HIToolbox 私有符號、TIS 屬性／偏好／狀態、輸入來源列表、pasteboard 快取、`IntlDataCache`、`lsregister`、選單徽章、`NSWorkspace`／`NSSound`、面板層級），缺少能力時安全降級並記錄診斷，不會強制轉型崩潰；完整回退矩陣（fallback matrix）見 [`docs/SYSTEM_KNOWLEDGE.md`](docs/SYSTEM_KNOWLEDGE.md)。安裝程式擺放（placement）一律「先驗證、後修改」（validate-before-modify）：`KeyKeyBundleValidator` 在 `KeyKeyBundleDeployer` 建立父目錄或改動目標前驗證套件（真實目錄、無符號連結、必要執行檔、`Info.plist` 身分／版本、巢狀偏好設定 App 與簽署等級）；`postinstall` 在解壓前先以白名單核對封存項目（拒絕絕對路徑、`..` 穿越、符號連結、硬連結、裝置／FIFO 等），再驗證解壓後的套件與 root 擁有的 `expected-signing-class.txt` 標記（`adhoc` 或 `developer-id`，fail closed）；採同磁碟區原子交換、回滾與清理，失敗時保留舊安裝。隔離屬性（quarantine）只在完成驗證後、針對應用程式內部的暫存路徑移除，絕不對使用者下載檔或全域路徑操作，且絕不建議全域停用 Gatekeeper。安裝程式不使用 `/usr/bin/sudo`、不執行暫存二進位檔、不終止 ExtensionKit／TextInput 代理程序；`dist/SIGNING_MODE` 維持誠實標示。
- **更新程式行為：** 僅在使用者主動點按時於 `KeyKeyPreferences.app` 內透過 HTTPS 查詢（啟動與背景零聯網）；專案簽署模式下先驗證 `KeyKeyMac-UpdateAuth.json` 聲明（固定金鑰指紋與所有綁定），再核對 `SHA256SUMS.txt`、預期的 owner/repo/tag 下載路徑、安裝檔摘要一致，才建立 `0700` 暫存目錄與 `0600` 安裝檔；未固定金鑰模式則在連網前直接拒絕。核對通過後先顯示已驗證的檔名、SHA-256（及專案簽署模式的金鑰指紋），必須由您明確點按 **「開啟安裝程式」（Open Installer）** 才會開啟安裝檔（**絕不自動開啟**）；任何失敗都會以本地化訊息說明並提供重試、開啟發佈頁面手動核對或從原始碼編譯的指引。
- **建置時決定的發佈通道：** 更新通道於建置時由 `Tools/release-channel.conf` 決定，沒有執行期切換選項。本分支（fork）建置指向 `HarryW00/KeyKeyMac`；上游儲存庫 `keithligh/KeyKeyMac` 的建置則指向 `keithligh/KeyKeyMac`（上游匯出時會重設此設定）。實際生效通道會顯示於應用程式「關於」、更新介面與發佈說明文件。
- **發佈說明流程：** 公開發佈的版本說明以人工整理的 [`ReleaseNotes.md`](ReleaseNotes.md) 為唯一來源，發佈工作流程會依實際建置模式（`dist/SIGNING_MODE`：`unsigned-unnotarized` 或 `signed-notarized`）在最前面加上產生的雙語簽署狀態提示，並可附加自動產生的版本比較頁尾；已簽署版本（當 Apple 憑證可用時）不會保留過時的未簽署警告。
- **Apple Developer ID 簽署／公證啟用路徑（憑證目前不可用）：** 本里程碑**沒有** Apple Developer Program 會員資格、Developer ID Application／Installer 憑證或公證憑證，因此**無法**產出真正已簽署並公證的公開產物；公開建置維持誠實的未簽署／ad-hoc 模式。當憑證可用時，本機建置需同時設定 `APPLE_DEV_ID_APP`、`APPLE_DEV_ID_INSTALLER`、`APPLE_NOTARY_PROFILE`（可選 `APPLE_NOTARY_KEYCHAIN`）；三者必須完整一致，部分設定或缺漏會在建置前直接失敗，任何簽署／公證／裝訂／驗證失敗都會中止，**絕不靜默降級**為 ad-hoc。簽署模式下 `.pkg` 與 `.dmg` **兩者**都必須通過 Developer ID 簽名、公證狀態為 `Accepted`、`stapler validate` 裝訂驗證與 Gatekeeper `spctl` 評估後才可上載。
- **Fork CI 憑證與發佈設定：** 憑證匯入與 fork 發佈通道接線由 fork 專屬的發佈工作流程負責，使用以下 GitHub Actions Secrets：`APPLE_DEV_ID_APP_CERT_P12_BASE64`、`APPLE_DEV_ID_APP_CERT_PASSWORD`、`APPLE_DEV_ID_INSTALLER_CERT_P12_BASE64`、`APPLE_DEV_ID_INSTALLER_CERT_PASSWORD`、`APPLE_NOTARY_APPLE_ID`、`APPLE_NOTARY_TEAM_ID`、`APPLE_NOTARY_PASSWORD`；fork 亦設定 Repo Variable `KEYKEY_EXTERNAL_RELEASE_WORKFLOW=true`，令通用未簽署工作流程略過重複的 tag 發佈，由 fork 工作流程主導發佈。上游 PR 只包含與儲存庫無關的輔助程式與驗證邏輯，沒有憑證時自動略過（no-op），不會帶入任何 fork 憑證名稱或通道設定。
- **供應鏈與建置出處政策：** 所有第三方 GitHub Actions 以完整 40-hex commit SHA 搭配版本註解固定於 `Tools/ci-actions.conf`；Rust 穩定版 `1.98.1`、淨化器 nightly `nightly-2026-12-30` 與目標平台固定於 `Tools/ci-toolchains.env`；每個工作流程宣告最小權限（least privilege）與 `persist-credentials: false`，fork 簽署憑證僅於 fork 專屬工作流程的專用暫時鑰匙圈步驟注入並以 `if: always()` 清理。公開儲存庫的建置出處證明由 `actions/attest-build-provenance` 產生且 fail closed（驗證指令 `gh attestation verify` 見文件）；私有或未支援儲存庫只發出誠實通知、不宣稱任何 provenance。fork 專屬與上游可合併檔案的邊界由 `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode` 強制執行；完整政策見 [`docs/SUPPLY_CHAIN.md`](docs/SUPPLY_CHAIN.md)。
- **維護者發佈程序與剩餘外部前置條件：** 完整維護者專用程序見 [`docs/RELEASE_PROCEDURE.md`](docs/RELEASE_PROCEDURE.md)，M2 發佈材料草稿見 [`docs/RELEASE_MATERIALS_M2.md`](docs/RELEASE_MATERIALS_M2.md)（僅為維護者草稿，不是發佈公告，無新版本標題），草稿 PR 範本見 [`docs/PR_M2_DRAFT.md`](docs/PR_M2_DRAFT.md)。**尚未完成的外部前置條件與排除項目：**（1）Apple Developer Program 會員資格、Developer ID 憑證與公證憑證目前不可用，真實已簽署／公證的公開產物仍受阻，未簽署路徑可執行且誠實；（2）離線專案更新簽署金鑰的保管與輪換預設尚未推行（預設 `unsigned-unkeyed`，應用程式內更新拒絕未驗證更新，請手動核對 SHA-256 或由原始碼建置）；（3）對 `keithligh/KeyKeyMac` 的上游（upstream）PR 與 `keithligh/KeyKeyWin` 共用核心工作已明確排除／延後；（4）版本升級、標籤建立與發佈均為維護者在審查與合併後才執行的步驟。M2 強化起初以 `feature/keykeymac-m2-hardening` 對 `main` 的一份 draft PR 交付（當時尚未合併、未升級版本 canonical `1.1.3`），其後已透過 PR #2 合併入 `main`，並隨本次上游 `v1.1.4` 同步保留；目前 canonical 版本為 `1.1.4`，**仍未建立標籤、未發佈任何新版本**。
- 完整授權與語料出處見 [`LICENSE.txt`](LICENSE.txt)（MIT）與 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)；發佈信任提示同時見於 [`ReleaseNotes.md`](ReleaseNotes.md) 與安裝程式畫面（Welcome／Conclusion）。

---

## 從原始碼編譯與測試

需求：macOS 13+、**Xcode Command Line Tools**（`xcode-select --install`）與 **Rust**（`aarch64-apple-darwin` + `x86_64-apple-darwin`）。預設建置不需要任何簽署憑證，會產出未簽署／未公證（ad-hoc）檔案。

```bash
# 0. 安裝 Apple Silicon 與 Intel Rust 目標
rustup target add aarch64-apple-darwin x86_64-apple-darwin

# 1. 完整通用編譯 + Rust 測試 (129 單元 + 12 ABI + 5 Unicode) + C ABI 冒煙測試 + C ABI property harness + 新 M2 Swift 測試套件（KeyKeyM2*Tests）+ 私隱／授權來源稽核 + KeyKeyMacTests + .pkg/.dmg 打包
#    預設未簽署模式：產出 ad-hoc 檔案，dist/SIGNING_MODE 記錄為 unsigned-unnotarized
./Tools/build-macos.sh --package

# 2. 選用：同時安裝並註冊至 ~/Library/Input Methods/KeyKey.app 供本機測試
./Tools/build-macos.sh --install-user --package

# 3. C ABI 正常快速驗證（使用 clang 連結 -lsqlite3 -framework CoreFoundation）
./Tools/run-c-abi-tests.sh

# 4. 阻塞式 AddressSanitizer 檢查（固定使用 nightly-2026-12-30 與 rust-src）
rustup toolchain install nightly-2026-12-30 --profile minimal --component rust-src --target aarch64-apple-darwin
./Tools/run-sanitizer-tests.sh asan

# 5. 選用：排程淨化器檢查（與 .github/workflows/ci-sanitizers.yml 相同：TSan 與 Swift/Clang 檢查）
./Tools/run-sanitizer-tests.sh scheduled

# 6. 選用：使用 Apple Developer ID 簽署與公證正式發佈包
APPLE_DEV_ID_APP="Developer ID Application: Your Name (TEAMID)" \
APPLE_DEV_ID_INSTALLER="Developer ID Installer: Your Name (TEAMID)" \
APPLE_NOTARY_PROFILE="keykey-notary-profile" \
  ./Tools/build-macos.sh --package
# 簽署模式要求 .pkg 與 .dmg 兩者都通過簽名、公證 Accepted、stapler validate 與 Gatekeeper spctl 評估，否則失敗中止。

# 7. 私隱／授權稽核：來源稽核（原始碼、文件與鎖定上游語料）
python3 Tools/audit-privacy-license.py --repo-root . --source-only

# 8. 私隱／授權稽核：打包後產物稽核（.pkg／.dmg／stage 套件）
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only

# 9. Python／shell 夾具測試、KeyKeyWin 同步守門驗證器、FFI 契約與測試清單／表面覆蓋檢查（與 CI 相同）
bash Tools/run-fixture-tests.sh
python3 Tools/verify-sync-guards.py --repo-root .
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root .
```

---

## 支持與推廣

<p align="center">
  <a href="https://github.com/keithligh/KeyKeyMac"><img src="docs/assets/badge-star-zh.svg" alt="GitHub: 按 Star 支持專案" height="24" /></a>&nbsp;
  <a href="https://github.com/keithligh/KeyKeyMac/releases"><img src="docs/assets/badge-watch-zh.svg" alt="版本通知: Watch 新版本" height="24" /></a>&nbsp;
  <a href="#初心與理念"><img src="docs/assets/badge-community-zh.svg" alt="文化傳承: 守護粵語 我手寫我口" height="24" /></a>
</p>

如果 KeyKeyMac 讓你重拾經典 KeyKey 爽快順手的打字節奏，或幫助你在 macOS 更自在地書寫香港粵語，歡迎在 GitHub 右上角點按 **Star** 支持這個開源專案，亦歡迎瀏覽 Windows 11 版本 [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin)、Ubuntu Linux 版本 [`keithligh/KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux)，以及專為 KeyKey 家族研發的多習慣香港粵語方案 [`keithligh/NewYale`](https://github.com/keithligh/NewYale)。

---

## 參與貢獻

歡迎回報 macOS 問題或參與開源改進！提交 Issue 或 Pull Request 前請先閱讀 [`CONTRIBUTING.md`](CONTRIBUTING.md)（AI Coding Agent 請一併閱讀 [`AGENTS.md`](AGENTS.md)）：

- **`keithligh/KeyKeyWin` 為共用核心的唯一上游真相來源（SSOT）：** 本倉庫的 `EngineRust/`、`DataTables/` 與 `Tools/BuildDatabase.py` 均由 [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) 單向同步；所有共用引擎、詞庫、字碼表與跨平台功能建議請直接提交至 `KeyKeyWin`。
- **`KeyKeyMac` 專注 macOS 原生前端：** 本倉庫僅受理 macOS 專屬介面（`MacOS/`、`InputMethodKit`、系統選單列、macOS 偏好設定與 `.pkg`、`.dmg` 安裝程式）的錯誤回報與 PR。

---

## 作者

KeyKeyMac 由 **Keith Li** 創作，歡迎於 [LinkedIn](https://www.linkedin.com/in/keithlihk/) 或 [keithli.com](https://keithli.com) 追蹤我。

KeyKeyMac 以 MIT 開源授權釋出，衷心期望它能陪伴用家與開發者走過未來二十年甚至更長的日子。誠摯歡迎各位研究、改編或 Fork 本專案；若您以此建立衍生作品，除了依 MIT 條款保留 [`LICENSE.txt`](LICENSE.txt) 外，如能一併保留上述原作者署名，將非常感激。

---

## 授權條款

本專案採用 **MIT 授權條款（MIT License）**（詳見 [`LICENSE.txt`](LICENSE.txt)）。所有 KeyKeyMac 原始碼均以 MIT 授權釋出，所有編譯詞庫均嚴格採用相容的寬鬆授權資料集（`MIT`、`CC0-1.0`、`CC-BY-4.0`、`Apache-2.0`、`Unicode-3.0`；零 `BSD-3-Clause`）；完整上游出處與 SHA-256 校驗紀錄請參閱 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

<sub>KeyKeyMac 為獨立開發的開源社群專案，與香港特別行政區政府教育局（EDB）及 Yahoo 均無任何隸屬、官方合作、認可或贊助關係。</sub>
