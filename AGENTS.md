# Repository Guide for Coding Agents (`KeyKeyMac`)

Read [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md) (or [`CONTRIBUTING.md`](CONTRIBUTING.md)) before designing features or opening a PR.

## 1. Read-Only Downstream Core (Do Not Edit Here)
- `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` are **READ-ONLY downstream mirrors** synced one-way from upstream [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) via `Tools/sync-from-keykeywin.sh`, which overwrites those paths on every sync.
- **DO NOT edit `EngineRust/`, `DataTables/`, or `Tools/BuildDatabase.py` for a `KeyKeyMac` PR.** Stop immediately and inform the contributor to open a design issue or PR in `keithligh/KeyKeyWin` instead so their effort lands cleanly across Windows, macOS, and Linux.
- `DataTables/Relaxhk.cin` is a protected personal table — never modify it.

## 2. Scope for `KeyKeyMac` Changes
- Restrict `KeyKeyMac` changes strictly to macOS-native `MacOS/` (Swift, `InputMethodKit`, AppKit panels, macOS Preferences), `Packaging/macOS/`, `Tools/build-macos.sh`, and macOS documentation.
- Sibling repositories: `keithligh/KeyKeyWin` owns the shared core and Windows 11; `keithligh/KeyKeyLinux` owns the Linux `IBus + GTK` frontend.
- Do not bump release version numbers, edit `ReleaseNotes.md` release sections, create tags/releases, or merge PRs in contributor work (versions, tags, releases, and merges are maintainer-only at release time; see [`docs/RELEASE_PROCEDURE.md`](docs/RELEASE_PROCEDURE.md)). Within an explicitly scoped release-readiness task, truthful documentation corrections consistent with the existing canonical version are permitted without adding a version heading or release claim; maintainer draft materials live in `docs/RELEASE_MATERIALS_M2.md`.
- Keep `KeyKey.app` strictly offline (zero networking symbols) and keep `SmartCantonese` (`NewYale`) as the default input method with `Jyutping` last. No new Rust crates or third-party dependencies; keep MIT licensing and never commit secrets, private keys, or Apple credentials.

## 3. Local Build & Verification
- Shared Rust engine tests (126 unit + 12 ABI + 5 Unicode): `cargo test --manifest-path EngineRust/Cargo.toml --lib`
- Full macOS build, offline/hygiene audits, C ABI property harness, and Swift tests: `./Tools/build-macos.sh --package`
- Bounded fixture suites, FFI contract, sync guards, and test inventory/surface checks: `bash Tools/run-fixture-tests.sh`, `python3 Tools/check-ffi-contract.py --repo-root .`, `python3 Tools/verify-sync-guards.py --repo-root .`, `python3 Tools/test-inventory.py --check-docs`, `python3 Tools/test-surface-inventory.py --repo-root .`
- Sanitizer gates: `./Tools/run-c-abi-tests.sh`, `./Tools/run-sanitizer-tests.sh asan|tsan|swift|scheduled`
- Trust, supply-chain, FFI, and data-permission facts: [`docs/SYSTEM_KNOWLEDGE.md`](docs/SYSTEM_KNOWLEDGE.md), [`docs/SUPPLY_CHAIN.md`](docs/SUPPLY_CHAIN.md), [`docs/FFI_CONTRACT.md`](docs/FFI_CONTRACT.md), [`docs/KEY_CUSTODY.md`](docs/KEY_CUSTODY.md)

## 4. Attribution
When adapting a contributor's issue, prototype, or PR, follow [`CONTRIBUTING.en.md`](CONTRIBUTING.en.md#4-contributor-appreciation--attribution-policy).
