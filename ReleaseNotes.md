## KeyKey for macOS v1.1.1

本版本以繁體中文與英文雙語發佈版本說明。
KeyKey for macOS publishes bilingual Traditional Chinese and English release notes.

### 繁體中文

- **根治即時組字選字框消失問題（同步上游 KeyKeyWin v1.1.1）：**
  - 在啟用「打字時自動組字」的通用 `.cin` 輸入法（例如 `鬆馳耶魯`、`新耶魯` 與 `%auto_compose` 自訂碼表）中，輸入連續中段前綴（例如 `cheu`/`cheun` → `cheung`、`jeu`/`jeun` → `jeung`）時自動補上最短鍵前綴候選字，不再於無精確對應的過渡按鍵中途消失，且不會污染 `generic_candidate_order` 詞頻記憶。
  - 在空閒或組字中誤按無效非前綴鍵（例如 `鬆馳耶魯` 空閒按 `i`/`q`/`r`/`v`/`z` 或組字 `ngo` 後誤按 `q`）時原地響鈴提示並保留目前組字緩衝區與候選視窗，不再陷入靜默死字或關閉選字框。
- **macOS 原生 `InputMethodKit` 選字框穩定性與多螢幕強化：**
  - 依循 `v1.1.1` `kk_session_activate` 延遲重載契約：當同進程內其他視窗正處於組字或顯示候選視窗狀態時，切換焦點會延遲背景設定重載，避免覆寫進行中的組字狀態；全部視窗空閒時即時熱重載。
  - 修正 macOS XPC 亂序交遞（新視窗 `activateServer` 先於舊視窗 `deactivateServer` / `commitComposition` 抵達）導致舊控制器誤關新視窗選字框的問題，並加入密碼輸入（`IsSecureEventInputEnabled`）自動隱藏與放行保護。
  - 強化雙螢幕／跨螢幕邊界選字框定位與無效游標座標過濾（排除 `(0, 0, 0, h)` 與非有限數值），並為候選視窗、浮動輸入框與反查提示設定 `isFloatingPanel` + `canHide = false` + `.stationary / .ignoresCycle`。
- **混合輸入二元詞語境、SQLite 詞庫與原子寫入強化：**
  - `混合輸入（倉頡＋粵語＋英譯）` 改以未經簡繁轉換的繁體前文計算二元詞加權，修正簡體輸出（`TC2SC`）下的二元詞排序，並於直接放行按鍵、清空或重新啟用時即時清除過期語境，同時在符號／重複送出後正確重設數字後標點狀態。
  - 強化 `SmartMandarinUserData.db` 髒寫入佇列合併、熱輸入期間逾 128 筆自動沖刷與 `?immutable=1` 唯讀校驗，並將 Rust（`EngineRust/src/atomic_io.rs`）與 macOS Swift（`KeyKeyPlistStore.writeDataAtomic`）所有設定檔、自訂 `.cin`（`.tmp` 暫存副檔名）、詞庫匯出與更新檔統一納入原子寫入單一事實來源。
- **升級方式：** 已安裝舊版本的用戶可透過浮動語言列齒輪圖示的 **「檢查更新…」**（或 **「偏好設定 → 關於 → 立即檢查更新」**）或直接執行下方 `KeyKeyMac-1.1.1.pkg` 升級（完整保留 `~/Library/Application Support/KeyKey` 內的個人詞庫、自訂 `.cin` 碼表與偏好設定）。若安裝後舊版進程仍駐留於已開啟之應用程式，請重新開啟該應用程式或登出再登入一次。

### English

- **Eliminate Live Candidate-Window Disappearance (Synced from Upstream KeyKeyWin v1.1.1):**
  - In `ComposeWhileTyping = true` generic `.cin` modules (`RelaxHK`, `NewYale`, and `%auto_compose` custom tables), intermediate zero-exact prefixes (`len >= 2`, e.g. `cheu`/`cheun` -> `cheung`, `jeu`/`jeun` -> `jeung`) now display shortest-key prefix completions instead of dropping the candidate window mid-syllable, without polluting `generic_candidate_order`.
  - Dead non-prefix keys (idle `i`/`q`/`r`/`v`/`z` in `Relaxhk.cin` or mid-word typos such as `ngo` + `q`) now beep in place while keeping the active reading buffer and open candidate window intact.
- **Native macOS `InputMethodKit` Stability & Multi-Display Hardening:**
  - Enforced the `v1.1.1` `kk_session_activate` reload-deferral contract across sibling `KeyKeySession` instances so background config reload defers whenever another window is composing or showing candidates, and resumes automatically once all sessions are idle.
  - Guarded shared candidate and floating-buffer teardown against out-of-order macOS XPC `deactivateServer` / `commitComposition` events from prior controllers, added `IsSecureEventInputEnabled` password-field protection, upgraded multi-display clamping for windows straddling two displays, filtered invalid `(0, 0, 0, h)` / non-finite caret rects, and set `isFloatingPanel` + `canHide = false` + `.stationary / .ignoresCycle` on transient overlays.
- **BlendedMixed Bigram Context, SQLite Hardening & SSOT Atomic Persistence:**
  - Separated unfiltered Traditional `adjacent_prev_raw_text` from `last_committed` so `BlendedMixed` bigram boosting works accurately under Simplified Chinese (`TC2SC`) output and invalidates cleanly on passthrough keys, clears, and reactivation, while resetting post-digit ASCII punctuation state on direct/repeat commits.
  - Hardened `SmartMandarinUserData.db` with coalesce-before-evict dirty queues, hot-session opportunistic flushing (`>= 128` entries), and `?immutable=1` checkpointed read verification, and unified all durable Rust (`EngineRust/src/atomic_io.rs`) and Swift (`KeyKeyPlistStore.writeDataAtomic`, `.tmp` staging suffix for `.cin` imports) writes under atomic temp-plus-rename persistence.
- **Upgrade Path:** Upgrade via **Floating Bar gear → Check for Updates…** (or **Preferences → About → Check for Updates**) or run `KeyKeyMac-1.1.1.pkg` directly while preserving `~/Library/Application Support/KeyKey` user phrases, custom `.cin` tables, and preferences. If an already-open app retains an earlier session, reopen that app or log out and back in once.

### 下載與校驗 / Downloads & Checksums

- **安裝及一鍵升級程式 / Recommended Installer & Upgrader:** `KeyKeyMac-1.1.1.pkg` (~24 MiB, Universal macOS 13+ Apple Silicon `arm64` & Intel `x86_64`)
- **通用磁碟映像檔 / Universal Disk Image:** `KeyKeyMac-1.1.1-Universal.dmg` (~24 MiB, bundles `.pkg`, `Uninstall KeyKeyMac.command`, `README`, and License Notices)
- **SHA-256 校驗碼 / Checksums:** `SHA256SUMS.txt`

KeyKeyMac created by Keith Li, follow me on [LinkedIn](https://www.linkedin.com/in/keithlihk/) or [keithli.com](https://keithli.com/). Sister Windows 11 edition: [KeyKeyWin](https://github.com/keithligh/KeyKeyWin) · Default Cantonese scheme: [NewYale (新耶魯)](https://github.com/keithligh/NewYale). MIT License.

**Full Changelog**: https://github.com/keithligh/KeyKeyMac/compare/v1.1.0...v1.1.1
