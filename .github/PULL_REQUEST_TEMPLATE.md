> **提交前請注意：** 本倉庫（`KeyKeyMac`）的 `EngineRust/`、`DataTables/` 與 `Tools/BuildDatabase.py` 均由上游 [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) 經 `Tools/sync-from-keykeywin.sh` 單向覆寫同步，請勿直接在此倉庫修改上述共用核心路徑。若你的改動涉及共用引擎、詞庫、字碼表或跨平台功能，請前往 [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin/issues/new/choose) 開設設計討論 Issue 或提交 PR。

## 變更摘要
<!-- 簡要說明這個 PR 解決了什麼 macOS 問題或改進了什麼體驗 -->

- 相關 Issue：Fixes <!-- #123 或 keithligh/KeyKeyWin#44 -->

## 影響範圍
- [ ] macOS 原生介面、`InputMethodKit`、選單列或偏好設定（`MacOS/`）
- [ ] macOS 封裝或建置腳本（`Packaging/macOS/`、`Tools/build-macos.sh`）
- [ ] 文件或測試

## 檢查清單
- [ ] 已閱讀 [`CONTRIBUTING.md`](https://github.com/keithligh/KeyKeyWin/blob/main/CONTRIBUTING.md)（[English](https://github.com/keithligh/KeyKeyWin/blob/main/CONTRIBUTING.en.md)），重大改動已先在 Issue 對齊設計
- [ ] 未修改 `EngineRust/`、`DataTables/` 或 `Tools/BuildDatabase.py` 等上游單向同步路徑（且未修改 `DataTables/Relaxhk.cin`）
- [ ] 未手動更改發佈版本號或編輯 `ReleaseNotes.md`（由維護者發佈時統一更新）
- [ ] 未在 `KeyKey.app` 引入網路呼叫，亦未加入不相容授權的依賴或資料集
- [ ] 已於本機執行測試並確認通過：
  - `cargo test --manifest-path EngineRust/Cargo.toml --lib`
  - `./Tools/build-macos.sh`

## 測試紀錄
```text
<!-- 貼上測試通過摘要 -->
```

## 貢獻者致謝與參考來源（選填）
<!-- 若本 PR 參考了其他貢獻者的 Issue、建議或原型，請在此註明，以便維護者於 Commit（Reported-by / Suggested-by / Ref）與 ReleaseNotes.md 公開致謝（本專案暫不使用 Co-authored-by） -->
- 參考來源：<!-- 例如：Suggested-by: @username (Ref: keithligh/KeyKeyMac#10) -->
