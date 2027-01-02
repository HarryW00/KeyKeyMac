# Contributing to KeyKeyMac

> **[繁體中文版 → `CONTRIBUTING.md`](CONTRIBUTING.md)**

Thank you for your interest in **KeyKeyMac** and the **KeyKey** open-source IME family! To keep all three platforms in sync, help every contribution land smoothly, and ensure every contributor receives clear recognition, please take two minutes to read this guide before opening an Issue or Pull Request.

---

## 1. 3-OS Repository Topology (Upstream SSOT)

KeyKey spans three repositories, with **`keithligh/KeyKeyWin`** serving as the **single upstream Source of Truth (SSOT)** for the shared IME engine and lexicon pipeline:

| Repository | Role | Owned Paths | Submit Issues or PRs Here For |
| :--- | :--- | :--- | :--- |
| **[`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin)** *(Upstream SSOT)* | Shared Core and Windows 11 | `EngineRust/`, `DataTables/`, `Tools/BuildDatabase.py`, `docs/CROSS_PLATFORM_SYNC.md`, `WindowsModern/`, `Packaging/Windows/` | All shared IME engine logic (Smart Cantonese, BlendedMixed, Cangjie, Quick, Stroke 5, Bopomofo, Hanyu Pinyin, Associated Phrases, English Translation, SQLite user DB, KLM lexicon), table changes, cross-platform feature proposals, and Windows 11 TSF, UI, and installer |
| **[`keithligh/KeyKeyMac`](https://github.com/keithligh/KeyKeyMac)** *(This Repo, Downstream macOS)* | macOS Native Frontend | `MacOS/` (Swift `InputMethodKit`, AppKit panels, macOS Preferences), `Packaging/macOS/` | macOS-native UI, `InputMethodKit` integration, menu bar, macOS Preferences, and `.pkg` or `.dmg` installer only *(shared core synced one-way from `KeyKeyWin` tags via `Tools/sync-from-keykeywin.sh`)* |
| **[`keithligh/KeyKeyLinux`](https://github.com/keithligh/KeyKeyLinux)** *(Downstream Linux)* | Linux Native Frontend | `Linux/` (`IBus + GTK`, Linux UI, and `.deb` packaging) | Linux-native UI, `IBus + GTK`, Wayland, X11, and `.deb` packaging only *(shared core synced one-way from `KeyKeyWin` tags)* |

> **Why must shared-core changes land in `KeyKeyWin` first?**
> `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` in `KeyKeyMac` are read-only downstream mirrors overwritten one-way from `KeyKeyWin` release tags whenever `Tools/sync-from-keykeywin.sh` runs. Direct edits to those paths in `KeyKeyMac` cannot be safely merged because the next upstream sync would overwrite them or cause cross-platform divergence.

---

## 2. Discuss First for Major Features

- **Small macOS bug fixes, tests, and docs:** Direct Pull Requests in this repository are welcome.
- **Major features:** For shared engine features, new input modes, new `.plist` or FFI keys, ranking changes, or default-key changes, please open a short design issue in [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin/issues/new/choose) first. For major macOS-native UI changes, open a short design issue in `KeyKeyMac` first so we can align UX and architecture before writing code.
- **Protected file:** `DataTables/Relaxhk.cin` is the author's personal table; please do not modify it in PRs.
- **Release versions:** Contributor PRs do not need to bump version numbers (`Info.plist`, `Localization.swift`, `Packaging/macOS/`, `EngineRust/Cargo.toml`, etc.) or edit `ReleaseNotes.md`; versions are updated by the maintainer at release time. Contributors must also not create tags, publish releases, merge PRs, or claim a release/merge occurred. The maintainer-only procedure is [`docs/RELEASE_PROCEDURE.md`](docs/RELEASE_PROCEDURE.md). Within an explicitly scoped release-readiness task assigned by the maintainer, truthful public-documentation corrections consistent with the existing version (for example fixing stale counts or trust wording) are permitted, but no version bump, new version heading, or release/tag/merge claim is allowed.

---

## 3. Note for AI Coding Agents

AI-assisted contributions (Claude Code, Codex, Cursor, Copilot, Windsurf, Antigravity, etc.) are welcome, provided:

1. Your agent reads root [`AGENTS.md`](AGENTS.md) and this guide before editing code.
2. You personally understand and test all submitted code and tests.
3. If a task touches `EngineRust/`, `DataTables/`, or `Tools/BuildDatabase.py`, stop immediately in `KeyKeyMac` and open the design issue or PR in [`keithligh/KeyKeyWin`](https://github.com/keithligh/KeyKeyWin) instead so the work lands across all three platforms.

---

## 4. Contributor Appreciation & Attribution Policy

Every community report, idea, prototype, and Pull Request is a valued contribution. We never take someone else's ideas without credit, and we never let a contributor's effort go to waste. While KeyKey is still solo-maintained for now (without `Co-authored-by:` trailers), we warmly recognize everyone's help as valued **Contributors**:

1. **Merged Pull Requests:** PRs that fit the cross-platform architecture and pass tests are merged directly, preserving full GitHub PR and Contributor history.
2. **Credits in Commits & Release Notes:** Changes inspired by community reports, suggestions, or prototypes explicitly credit `@handle` and link the originating cross-repo issue or PR in commits (`Reported-by:`, `Suggested-by:`, `Ref:`), and thank contributors under **`特別鳴謝 / Community Credits`** in `ReleaseNotes.md`.
3. **Respect for Unmerged Prototypes:** If a downstream or out-of-scope PR cannot be merged as-is due to cross-platform architecture or default UX fit, we explain why thoughtfully, and we always ask the original author before building on their idea upstream, with full public credit in commits and release notes.

---

## 5. Local Build & Test Quickstart

Prerequisites: macOS 13+, Xcode Command Line Tools, and Rust (`aarch64-apple-darwin` and `x86_64-apple-darwin`).

```bash
# Shared Rust engine unit tests (126 unit tests, plus 12 ABI + 5 Unicode boundary integration tests)
cargo test --manifest-path EngineRust/Cargo.toml --lib

# Full Universal macOS build, offline firewall audit, KeyKeyMacTests + new M2 Swift suites (KeyKeyM2*Tests), C ABI property harness, and packaging
./Tools/build-macos.sh --package

# Optional: also install to ~/Library/Input Methods/KeyKey.app for local testing
./Tools/build-macos.sh --install-user

# C ABI normal smoke/property harness and blocking AddressSanitizer gate
./Tools/run-c-abi-tests.sh
./Tools/run-sanitizer-tests.sh asan

# Optional: TSan, Swift/Clang, and scheduled sanitizer set (pinned nightly-2026-12-30 with rust-src)
./Tools/run-sanitizer-tests.sh tsan
./Tools/run-sanitizer-tests.sh swift
./Tools/run-sanitizer-tests.sh scheduled

# Fixture tests (Python/shell with timeout wrapper), sync guards, FFI contract, test inventory, and surface coverage checks
bash Tools/run-fixture-tests.sh
python3 Tools/verify-sync-guards.py --repo-root .
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root .
```

- **Test counts and truthfulness:** Current `python3 Tools/test-inventory.py --check-docs` counts are 126 Rust unit tests, 12 ABI and 5 Unicode boundary integration tests, plus the 61-symbol C property harness (`Tools/tests/kk_abi_property.c`), M2 Swift suites (`KeyKeyM2*Tests`), and Python/shell fixture suites; do not document stale or unverified counts. Every test tier is bounded by `Tools/run-with-timeout.py` with `Tools/test-timeouts.env` and isolated temp roots.
- **Fixed constraints:** Keep `KeyKey.app` strictly offline (zero networking symbols, zero telemetry; only the user-initiated updater inside `KeyKeyPreferences.app` may use the network); keep `EngineRust/` free of external Cargo crates and add no third-party dependencies (Python stdlib only for tools/tests); `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` are read-only downstream mirrors; `DataTables/Relaxhk.cin` is protected; keep `SmartCantonese` (`NewYale`) as the default input method with `Jyutping` last; keep the MIT license and never commit secrets, private keys, credentials, or Apple signing material.
- **Procedure and security documents:**
  - Maintainer-only release procedure (version bump, tags, publishing, key/credential prerequisites): [`docs/RELEASE_PROCEDURE.md`](docs/RELEASE_PROCEDURE.md)
  - Workflow and supply-chain policy (pinned actions, least-privilege permissions, build provenance): [`docs/SUPPLY_CHAIN.md`](docs/SUPPLY_CHAIN.md)
  - Frozen C ABI threading/ownership contract: [`docs/FFI_CONTRACT.md`](docs/FFI_CONTRACT.md)
  - Offline update-signing key custody and rotation: [`docs/KEY_CUSTODY.md`](docs/KEY_CUSTODY.md)
  - Platform fallback matrix, installer placement, and local data-permission facts: [`docs/SYSTEM_KNOWLEDGE.md`](docs/SYSTEM_KNOWLEDGE.md)
  - M2 maintainer release-materials draft: [`docs/RELEASE_MATERIALS_M2.md`](docs/RELEASE_MATERIALS_M2.md)
- Report security vulnerabilities privately via [GitHub Security Advisories](https://github.com/keithligh/KeyKeyMac/security/advisories/new).
