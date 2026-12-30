# Repository Guide for Coding Agents (`KeyKeyMac`)

Read [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md) (or [`CONTRIBUTING.md`](CONTRIBUTING.md)) before designing features or opening a PR.

## 1. Read-Only Downstream Core (Do Not Edit Here)
- `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` are **READ-ONLY downstream mirrors** synced one-way from upstream [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) via `Tools/sync-from-keykeywin.sh`, which overwrites those paths on every sync.
- **DO NOT edit `EngineRust/`, `DataTables/`, or `Tools/BuildDatabase.py` for a `KeyKeyMac` PR.** Stop immediately and inform the contributor to open a design issue or PR in `keithligh/KeyKeyWin` instead so their effort lands cleanly across Windows, macOS, and Linux.
- `DataTables/Relaxhk.cin` is a protected personal table — never modify it.

## 2. Scope for `KeyKeyMac` Changes
- Restrict `KeyKeyMac` changes strictly to macOS-native `MacOS/` (Swift, `InputMethodKit`, AppKit panels, macOS Preferences), `Packaging/macOS/`, `Tools/build-macos.sh`, and macOS documentation.
- Sibling repositories: `keithligh/KeyKeyWin` owns the shared core and Windows 11; `keithligh/KeyKeyLinux` owns the Linux `IBus + GTK` frontend.
- Do not bump release version numbers or edit `ReleaseNotes.md` in contributor PRs (versions are updated by the maintainer at release time).
- Keep `KeyKey.app` strictly offline (zero networking symbols) and keep `SmartCantonese` (`NewYale`) as the default input method with `Jyutping` last.

## 3. Local Build & Verification
- Shared Rust engine tests: `cargo test --manifest-path EngineRust/Cargo.toml --lib`
- Full macOS build, offline/hygiene audits, and Swift tests: `./Tools/build-macos.sh`

## 4. Attribution
When adapting a contributor's issue, prototype, or PR, follow [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md#4-contributor-appreciation--attribution-policy).
