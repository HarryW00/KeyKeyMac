# Architecture Diff: KeyKeyMac Distribution Hardening & QA Foundation (Batch)

- **Date**: 2026-12-31
- **Batch**: keykeymac-hardening
- **Baseline atlas**: `resources/project-architecture/` was not present (`apltk architecture status` showed 0 features/submodules/edges, validation valid). No baseline drift >20% could be measured; this batch overlay establishes the first proposed architecture for the hardening scope.
- **Spec overlay**: `docs/plans/2026-12-31/keykeymac-hardening/architecture_diff/atlas/` (created with `apltk architecture --spec docs/plans/2026-12-31/keykeymac-hardening`).
- **Source SPECs**: `updater-hardening`, `release-trust`, `qa-foundation`, `privacy-and-upstream` under `docs/plans/2026-12-31/keykeymac-hardening/`.

---

## 1. Baseline vs Target Summary

| C4 Level | Baseline | Target (proposed overlay) |
|---|---|---|
| System Context | KeyKeyMac native macOS IME + Preferences + local bundled lexicon; updater manually checks upstream GitHub Release; build script supports partial env signing; CI runs build/test/package; sync script imports KeyKeyWin engine | Same system boundary with explicitly modeled hardening features: fork/upstream trust boundary, GitHub Releases metadata/digest verification, signed/unsigned release pipeline, two-layer C ABI QA, sanitizer CI, privacy/license audit, and upstream sync guard |
| Container (Features) | None formally modeled in atlas | 4 features: `updater-hardening`, `release-trust`, `qa-foundation`, `privacy-and-upstream` |
| Component (Submodules) | None formally modeled | 14 submodules across the 4 features (see §2) |
| Code (selective) | Existing files referenced by CodeGraph survey | Changed/new files and interaction anchors listed in `DESIGN.md` §3 and §9 |

---

## 2. Container Level — Features & Dependencies (Changed / Added)

```mermaid
flowchart TB
  UH[updater-hardening] --> RT[release-trust]
  UH --> PU[privacy-and-upstream]
  RT --> QA[qa-foundation]
  RT --> PU
```

| Feature | Change | Depends On | Primary Owned Modules |
|---|---|---|---|
| `privacy-and-upstream` | Added (guardrail feature) | — | `privacy-license-audit`, `upstream-sync-guard`, `offline-firewall`, `license-artifacts` |
| `qa-foundation` | Added | — | `c-abi-tests`, `sanitizer-ci`, `text-boundary-audit`, `existing-qa-gate` |
| `release-trust` | Added | `qa-foundation`, `privacy-and-upstream` | `release-build-pipeline`, `release-ci-workflow`, `release-docs` |
| `updater-hardening` | Added | `release-trust`, `privacy-and-upstream` | `update-verifier`, `update-channel-config`, `update-ui` |

**Evidence trace**: Requirement → module mapping is recorded in `DESIGN.md` §3.3; each feature maps 1:1 to one accepted `SPEC.md` group.

---

## 3. Component Level — Submodule Additions & Responsibility Diff

| Feature | Submodule | Kind | Responsibility (new/refactored) | Primary Code Paths |
|---|---|---|---|---|
| `updater-hardening` | `update-verifier` | service | Strict manifest/URL/metadata validation, API digest cross-check, download SHA-256, fail-closed 0600 staging, typed failures | `MacOS/Preferences/UpdateChecker.swift`, `UpdateModels.swift`, `UpdateStrings.swift`, `PlistStore.swift` |
| `updater-hardening` | `update-channel-config` | service | Validate repository channel config + canonical version, generate Preferences-only Swift constants | `Tools/release-channel.conf`, `Tools/generate-release-config.py`, `build/generated/KeyKeyBuildConfig.swift` |
| `updater-hardening` | `update-ui` | ui | Single-flight task/state coordination, verified digest/name display, explicit Open Installer action, cancel/cleanup | `MacOS/Preferences/PreferencesStore.swift`, `UpdateCoordinator.swift`, `PreferencesTabsExtra.swift` |
| `release-trust` | `release-build-pipeline` | service | Unsigned/fail-closed signed build, both pkg/dmg verification, version consistency, curated notes rendering, checksums, privacy/license audit hook | `Tools/build-macos.sh`, `Tools/release/*`, `Tools/check-version-consistency.py` |
| `release-trust` | `release-ci-workflow` | service | PR/tag QA jobs, fork-owned cert/secret import + fork publish wiring, generic upstream-ready helpers, verification gates before upload | `.github/workflows/ci-release.yml`, `ci-release-fork.yml`, `ci-sanitizers.yml` |
| `release-trust` | `release-docs` | service | Unsigned/Gatekeeper/trust-model/signed-enablement docs, bilingual verification/source-build instructions, curated notes source | `README.md`, `README.en.md`, `ReleaseNotes.md`, `Packaging/macOS/Resources/*` |
| `qa-foundation` | `c-abi-tests` | service | Rust integration tests + C harness against header/static library; FFI live-buffer registry safety; header/export parity | `EngineRust/tests/ffi_abi_smoke.rs`, `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh`, `EngineRust/src/ffi.rs`, `include/keykey_engine_ffi.h` |
| `qa-foundation` | `sanitizer-ci` | service | Pinned nightly ASan blocking job for Rust + C ABI; optional scheduled TSan/Swift-Clang sanitizers | `Tools/ci-toolchains.env`, `Tools/run-sanitizer-tests.sh`, CI workflows |
| `qa-foundation` | `text-boundary-audit` | service | Targeted byte-index slice audit/fixes + failing-first Unicode regression tests across Rust/Swift boundaries | `EngineRust/src/{plist,pinyin,cantonese,engine,macos_ffi,win_ffi,cin,klm}.rs`, Swift boundary tests |
| `qa-foundation` | `existing-qa-gate` | service | Keep Rust/Golden/package/checksum/offline/path checks blocking and locally reproducible; new test file wiring | `Tools/build-macos.sh`, `MacOS/Tests/KeyKeyMacTests.swift`, `KeyKeyUpdaterTests.swift`, `Tools/BuildDatabase.py` |
| `privacy-and-upstream` | `privacy-license-audit` | service | Allowlist source/URL/API/framework audit + license/notices artifact audit with nonzero offender reporting | `Tools/audit-privacy-license.py`, build/CI hooks |
| `privacy-and-upstream` | `upstream-sync-guard` | service | Idempotent post-sync guards + verifier for string-boundary fixes/tests; upstream/fork split checks | `Tools/sync-guards.py`, `Tools/verify-sync-guards.py`, `Tools/sync-from-keykeywin.sh` |
| `privacy-and-upstream` | `offline-firewall` | service | Preserve IME zero-network symbol check + verify compile-unit list excludes updater/network sources | `Tools/build-macos.sh` (`nm -u` check), `Tools/audit-privacy-license.py` |
| `privacy-and-upstream` | `license-artifacts` | service | Verify MIT license/notices in repository, app bundles, `.pkg`, `.dmg`; preserve installer license/notices surfaces | `LICENSE.txt`, `THIRD_PARTY_NOTICES.md`, `Packaging/macOS/*`, `Tools/audit-privacy-license.py` |

---

## 4. Component Interactions (Selected Cross-Module Edges)

| Interaction | From → To | Type | Evidence / Design Anchor |
|---|---|---|---|
| `INT-001`/`INT-002` | `update-ui` → `update-verifier` | async Swift call | `DESIGN.md` §3.1; existing `PreferencesStore` update methods (`PreferencesStore.swift:1247-1280`) and `KeyKeyUpdateChecker` (`UpdateChecker.swift:54-204`) |
| `INT-003` | `update-ui` → macOS `NSWorkspace` | explicit UI action | replaces current auto-open in `PreferencesStore.swift:1276-1277`; `PreferencesTabsExtra.swift:676-696` |
| `INT-004` | `update-channel-config` → `update-verifier` | compile-time generated constants | replaces hardcoded `Localization.swift:9-11`; `Tools/build-macos.sh:74-100` compiles PREFS separately |
| `INT-005`/`INT-006` | `release-ci-workflow`/CLI → `release-build-pipeline` → verifier/audit | shell invocation | `Tools/build-macos.sh:182-191,255-341`, `.github/workflows/ci-release.yml:15-92` |
| `INT-007` | `release-ci-workflow` → `release-docs` | Python subprocess | new release notes renderer; `ReleaseNotes.md`; `gh release --notes-file` |
| `INT-008`/`INT-009` | `c-abi-tests`/`sanitizer-ci` → `EngineRust` staticlib | compile + process execution | `ffi.rs` exports (e.g., `kk_runtime_create:205`, `kk_session_handle_key:650`), header `include/keykey_engine_ffi.h` |
| `INT-010` | `upstream-sync-guard` → `text-boundary-audit` | Python/shell post-extraction | `Tools/sync-from-keykeywin.sh:158-395`, `EngineRust/src/*.rs` |
| `INT-011` | `release-build-pipeline`/`release-ci-workflow` → `privacy-license-audit` | Python subprocess | build outputs, source tree, `LICENSE.txt`/`THIRD_PARTY_NOTICES.md` |

---

## 5. Code Level (Selective)

| Code Path | Change | Requirement Trace |
|---|---|---|
| `MacOS/Preferences/UpdateChecker.swift` | Refactor into pure models/parser/validator + transport flow; per-task redirect counter; typed failure mapping | Updater Req 1–5 |
| `MacOS/Preferences/UpdateModels.swift` (new) | `KeyKeyUpdateChannel`, release/asset models, strict manifest parser, URL/owner/tag policy, failure enum | Updater Req 1, 2, 4, 5 |
| `MacOS/Preferences/UpdateCoordinator.swift` / `UpdateStrings.swift` (new) | Single-flight/cleanup/open-gate coordinator + trilingual copy mapping | Updater Req 3, 4 |
| `MacOS/Preferences/PreferencesTabsExtra.swift` | Verified SHA/asset display + explicit Open Installer button; localized failure next-step UI | Updater Req 3, 4 |
| `MacOS/Shared/PlistStore.swift` | Optional `newFileMode` on `writeDataAtomic`; updater stages 0600 files | Updater Req 3 |
| `Tools/release-channel.conf`, `Tools/generate-release-config.py` (new) | Validated channel config → generated Swift config for Preferences/tests only | Updater Req 5, Privacy Req 1/4 |
| `Tools/build-macos.sh` | Derive version; validate channel/version; all-or-nothing signing; verify pkg/dmg; invoke notes/ABI/audit helpers; emit unsigned notice | Release Req 1–5, QA Req 2/4, Privacy Req 1/3/5 |
| `Tools/release/verify-signed-artifacts.sh` (new) | Verify signatures, notarization tickets, stapling, Gatekeeper for both `.pkg` and `.dmg`; unsigned skip path | Release Req 1, 2, 5 |
| `Tools/release/render-release-notes.py` (new) | Prepend generated signed/unsigned status notice to curated `ReleaseNotes.md`, optional compare footer | Release Req 3, 5 |
| `.github/workflows/ci-release.yml`, `ci-release-fork.yml`, `ci-sanitizers.yml` | Blocking PR ASan/C-ABI/audit jobs; fork secret import/publish wiring; curated notes publish; scheduled sanitizers | Release Req 2, 3, QA Req 2, 4, Privacy Req 4/5 |
| `EngineRust/tests/ffi_abi_smoke.rs`, `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh` (new) | Rust + C two-layer ABI smoke tests; header/export drift and malformed input coverage | QA Req 1, 4 |
| `EngineRust/src/ffi.rs` | Live-buffer registry for invalid/double-free structural safety; preserve catch_unwind | QA Req 1, 3 |
| `EngineRust/src/{plist,pinyin,cantonese,engine,macos_ffi}.rs` + tests | Boundary-safe slicing fixes and Unicode regression tests | QA Req 3, Privacy Req 4 |
| `Tools/run-sanitizer-tests.sh`, `Tools/ci-toolchains.env` (new) | Pinned nightly ASan (+ scheduled TSan/Swift-Clang) commands shared local/CI | QA Req 2 |
| `Tools/audit-privacy-license.py` (new) | Source compile-list/API/URL audit + bundle/pkg/dmg license/notices audit + upstream split mode | Privacy Req 1–5 |
| `Tools/sync-guards.py`, `Tools/verify-sync-guards.py` (new), `Tools/sync-from-keykeywin.sh` | Idempotent guards + post-sync verifier; preserve existing guards/FFI parity | Privacy Req 4, QA Req 3 |
| `README.md`, `README.en.md`, `ReleaseNotes.md`, `Packaging/macOS/Resources/*` | Unsigned notice, independent SHA-256/Gatekeeper/source-build/trust/signed-enablement docs; keep bilingual parity | Release Req 3–5, Privacy Req 2 |

---

## 6. Architecture Validation

- **Overlay location**: `docs/plans/2026-12-31/keykeymac-hardening/architecture_diff/atlas/` with feature YAML files for `privacy-and-upstream`, `qa-foundation`, `release-trust`, `updater-hardening` and dependency edges.
- **Commands executed**:
  - `apltk architecture status --json` → baseline empty, valid.
  - `apltk architecture --spec docs/plans/2026-12-31/keykeymac-hardening --no-render add feature ... module ...` → 4 features + 14 modules created.
  - `apltk architecture --spec docs/plans/2026-12-31/keykeymac-hardening validate` → `atlas: OK` (schema + referential integrity pass).
  - `apltk architecture diff --no-open` → generated before/after viewer under `docs/plans/2026-12-31/keykeymac-hardening/architecture_diff/` (19 pages: 1 modified, 18 added).
- **Note**: `apltk architecture` relation endpoints in this CLI version resolved only feature-level targets; component-level caller/callee interactions are therefore documented in this file (§4) and `DESIGN.md` §3.1 rather than forced into unsupported module edges.
