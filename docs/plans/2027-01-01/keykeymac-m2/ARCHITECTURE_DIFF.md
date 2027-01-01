# Architecture Diff: KeyKeyMac Milestone 2 — Offline Trust, Data Privacy, and Delivery Hardening (Batch)

- **Date**: 2027-01-01
- **Batch**: keykeymac-m2
- **Baseline atlas**: `resources/project-architecture/` was not present (`apltk architecture status` showed 0 features/0 submodules/0 edges; validation OK). No baseline entries existed to measure >20% drift. This batch overlay establishes the proposed M2 architecture for the seven constituent specs.
- **Spec overlay**: `docs/plans/2027-01-01/keykeymac-m2/architecture_diff/atlas/` (created with `apltk architecture --spec docs/plans/2027-01-01/keykeymac-m2`).
- **Source SPECs**: `updater-signed-manifest`, `data-permissions`, `ci-supply-chain`, `ffi-contract`, `test-infrastructure`, `platform-and-installer-hardening`, `release-readiness` under `docs/plans/2027-01-01/keykeymac-m2/`.
- **Design reference**: `docs/plans/2027-01-01/keykeymac-m2/DESIGN.md` §2 (modules/boundaries), §3 (interactions), §9 (file references).

---

## 1. Baseline vs Target Summary

| C4 Level | Baseline | Target (proposed overlay) |
|---|---|---|
| System Context | KeyKeyMac native macOS IME + Preferences + bundled local lexicon; manual updater checks GitHub Releases with checksum-only defense-in-depth; local user data created with default permissions; build/CI uses mutable action tags and floating Rust stable; C ABI header notes only; tests unbounded/shared-temp; TIS/installer guards partial; release docs have no procedure | Same system boundary with M2 features modeled: app-pinned Ed25519 update authenticity + honest unsigned refusal + offline signing tooling/release gate; owner-only user data + safe migration; pinned least-privilege CI + public-repo provenance attestation with honest fallback; documented/enforced FFI threading/ownership contract + deterministic property/fuzz harness; bounded/hermetic test runner + truthful inventory/surface coverage; macOS capability guards + validate-before-modify installer placement/quarantine honesty; complete release procedure/public record with remaining blockers |
| Container (Features) | None formally modeled | 7 features: `updater-signed-manifest`, `data-permissions`, `ci-supply-chain`, `ffi-contract`, `test-infrastructure`, `platform-and-installer-hardening`, `release-readiness` |
| Component (Submodules) | None formally modeled | 32 submodules across the 7 features (see §3) |
| Code (selective) | Existing files referenced by direct code survey (CodeGraph index not initialized in clean worktree; prior milestone also used direct inspection) | Changed/new files and interaction anchors listed in `DESIGN.md` §2.1, §3.1, §9 and in §5 below |

---

## 2. Container Level — Features & Dependencies

```mermaid
flowchart TB
  TI[test-infrastructure]
  CI[ci-supply-chain]
  FFI[ffi-contract]
  DATA[data-permissions]
  UPD[updater-signed-manifest]
  PLAT[platform-and-installer-hardening]
  REL[release-readiness]

  CI --> TI
  FFI --> TI
  DATA --> TI
  UPD --> CI
  PLAT --> UPD
  PLAT --> TI
  REL --> UPD
  REL --> DATA
  REL --> CI
  REL --> FFI
  REL --> TI
  REL --> PLAT
```

| Feature | Change | Depends On | Primary Owned Modules | Spec |
|---|---|---|---|---|
| `test-infrastructure` | Added (foundation: bounded runner, hermetic isolation, inventory, surface map, suite wiring) | — | `bounded-test-runner`, `hermetic-test-isolation`, `test-inventory-check`, `surface-coverage-inventory`, `suite-wiring` | `test-infrastructure/SPEC.md` |
| `ci-supply-chain` | Added (pins, least privilege/secret isolation, provenance attestation, static checks/docs) | `test-infrastructure` | `workflow-pin-policy`, `workflow-permissions-isolation`, `build-provenance-attestation`, `supply-chain-check-docs` | `ci-supply-chain/SPEC.md` |
| `ffi-contract` | Added (contract docs, Swift locks, deterministic property harness, static audits) | `test-infrastructure` | `ffi-contract-doc`, `swift-ffi-locking`, `ffi-property-harness`, `ffi-static-audit` | `ffi-contract/SPEC.md` |
| `data-permissions` | Added (owner-only creation/migration/SQLite sidecars/report/docs) | `test-infrastructure` | `user-data-permissions`, `sqlite-sidecar-tightening`, `permissions-migration-report`, `permissions-docs` | `data-permissions/SPEC.md` |
| `updater-signed-manifest` | Added (Ed25519 authenticity verifier, build-time key config, offline tooling, release gate, trust docs) | `ci-supply-chain` | `update-auth-verifier`, `update-build-config`, `update-auth-tooling`, `update-release-gate`, `update-trust-docs` | `updater-signed-manifest/SPEC.md` |
| `platform-and-installer-hardening` | Added (capability guards, TIS safe accessors, bundle placement validator, installer preflight/quarantine, signing-mode honesty, installer docs) | `updater-signed-manifest`, `test-infrastructure` | `platform-capability-guards`, `tis-safe-accessors`, `bundle-placement-validator`, `installer-preflight-quarantine`, `signing-mode-honesty`, `installer-docs` | `platform-and-installer-hardening/SPEC.md` |
| `release-readiness` | Added (coordinating docs/procedure/checks/draft-PR evidence across all features) | all 6 other features | `release-procedure-doc`, `public-record-docs`, `release-doc-checks`, `draft-pr-evidence` | `release-readiness/SPEC.md` |

**Evidence trace**: Requirement → module mapping is recorded in `DESIGN.md` §3.3 and CHECKLIST CL-01..CL-29; each feature maps 1:1 to one accepted `SPEC.md` group. Cross-module edges are intentionally at feature level because the `apltk architecture` CLI relation/evidence support in this version models feature-level dependencies reliably; component-level caller/callee interactions are documented in `DESIGN.md` §3.1 (`INT-001..INT-017`) and §4 (`EXT-*`).

---

## 3. Component Level — Submodule Additions & Responsibility Diff

| Feature | Submodule | Kind | Responsibility (new/refactored) | Primary Code Paths |
|---|---|---|---|---|
| `updater-signed-manifest` | `update-auth-verifier` | service | Ed25519 statement policy/parser/verifier; strict canonical binding checks; typed authenticity failures; verified provenance status/text; fail closed before staging | `MacOS/Preferences/UpdateAuthenticity.swift` (new), `UpdateChecker.swift`, `UpdateModels.swift`, `UpdateStrings.swift`, `UpdateCoordinator.swift`, `PreferencesStore.swift`, `PreferencesTabsExtra.swift` |
| `updater-signed-manifest` | `update-build-config` | service | Optional pinned Ed25519 public key(s) validation/fingerprint derivation; unsigned vs project-signed mode; Preferences-only generated Swift | `Tools/release-channel.conf`, `Tools/generate-release-config.py`, `build/generated/KeyKeyBuildConfig.swift` (generated) |
| `updater-signed-manifest` | `update-auth-tooling` | service | Offline CryptoKit keygen/fingerprint/sign/verify CLI with path/key-custody guards and zero network | `Tools/release/keykey-update-auth.swift` (new), custody/rotation docs |
| `updater-signed-manifest` | `update-release-gate` | service | Publish blocks when configured key lacks valid statement; renderer records actual Apple + update-auth modes; verification wrapper | `Tools/release/verify-release-assets.sh` (new or equivalent), `Tools/release/render-release-notes.py`, `.github/workflows/ci-release.yml`, `ci-release-fork.yml`, `Tools/build-macos.sh` mode/marker output |
| `updater-signed-manifest` | `update-trust-docs` | service | Truthful signed/unsigned authenticity policy, manual verification, pending Apple credentials across user docs/installer/notes | `README.md`, `README.en.md`, `ReleaseNotes.md`, `Packaging/macOS/Resources/*/lproj/{Welcome,Conclusion}.html`, `docs/SYSTEM_KNOWLEDGE.md` |
| `data-permissions` | `user-data-permissions` | service | 0700/0600 creation/atomic writes/tightening, fd-safe non-following bounded idempotent migration + report | `MacOS/Shared/UserDataPermissions.swift` (new), `MacOS/Shared/PlistStore.swift`, `MacOS/Shared/CinHelper.swift` |
| `data-permissions` | `sqlite-sidecar-tightening` | service | DB parent dir 0700 + post-engine tightening of DB/WAL/SHM/journal/epoch sidecars under wrapper lock | `MacOS/Shared/KeyKeyEngineWrapper.swift`, `MacOS/Shared/UserDataPermissions.swift` |
| `data-permissions` | `permissions-migration-report` | service | Startup migration invocation, structured non-fatal diagnostics/log + Preferences warning | `MacOS/Shared/UserDataPermissions.swift`, `MacOS/IME/main.swift`, `MacOS/IME/AppDelegate.swift`, `MacOS/Preferences/PreferencesStore.swift` |
| `data-permissions` | `permissions-docs` | service | Honest owner-only/migration/residual limitation/installer-uninstaller docs and tests | `README.md`, `README.en.md`, `ReleaseNotes.md`, `docs/SYSTEM_KNOWLEDGE.md`, `Packaging/macOS/scripts/postinstall`, `Uninstall KeyKeyMac.command` |
| `ci-supply-chain` | `workflow-pin-policy` | service | Single action pin table (`Tools/ci-actions.conf`) + explicit stable/nightly toolchains/targets/labels validated against workflows | `Tools/ci-actions.conf` (new), `Tools/ci-toolchains.env`, `.github/workflows/*.yml`, `Tools/tests/test_ci_workflows.py` |
| `ci-supply-chain` | `workflow-permissions-isolation` | service | Top-level read, per-job minimal permissions, secret step scoping, `persist-credentials: false`, keychain `always()` cleanup, build/attest/publish job split | `.github/workflows/ci-release.yml`, `ci-release-fork.yml`, `ci-sanitizers.yml` |
| `ci-supply-chain` | `build-provenance-attestation` | service | Public-repo attestations for final artifacts, fail closed, private/unsupported honest notice, publish dependency, verify docs | `Tools/ci-actions.conf`, workflow attest jobs, capability preflight script, `docs/RELEASE_PROCEDURE.md`/`SUPPLY_CHAIN.md` |
| `ci-supply-chain` | `supply-chain-check-docs` | service | Static pin/permission/secret/interpolation/cleanup/provenance checks + policy docs preserving fork/upstream split | `Tools/tests/test_ci_workflows.py`, `Tools/audit-privacy-license.py` allowlist if needed, `docs/SUPPLY_CHAIN.md` (new), README/CONTRIBUTING links |
| `ffi-contract` | `ffi-contract-doc` | service | Per-family/symbol threading/ownership/lifetime/panic/size contract in header + dedicated doc | `include/keykey_engine_ffi.h` (doc comments), `docs/FFI_CONTRACT.md` (new), `docs/SYSTEM_KNOWLEDGE.md` link |
| `ffi-contract` | `swift-ffi-locking` | service | Lock all runtime/session/plist/phrase FFI accesses; nil/invalidation guards; lock audit target | `MacOS/Shared/KeyKeyEngineWrapper.swift`, `MacOS/Shared/KeyKeyWireDecoder.swift` |
| `ffi-contract` | `ffi-property-harness` | service | Deterministic seeded C property/mutation/concurrency harness over all 61 symbols + Swift wire/parser boundary fuzz tests; normal/ASan/TSan wired | `Tools/tests/kk_abi_property.c` (new), `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `MacOS/Tests/KeyKeyBoundaryFuzzTests.swift` (new), `Tools/build-macos.sh` |
| `ffi-contract` | `ffi-static-audit` | service | Header/export parity, `catch_unwind`, per-symbol contract/test coverage, Swift lock audit, offline firewall checks | `Tools/check-ffi-contract.py` (new), `Tools/verify-sync-guards.py`, `Tools/audit-privacy-license.py`, fixture runner/CI |
| `test-infrastructure` | `bounded-test-runner` | service | Portable Python process-group timeout wrapper with label/phase/exit-124 diagnostics + configurable defaults applied to every tier | `Tools/run-with-timeout.py` (new), `Tools/test-timeouts.env` (new), `Tools/build-macos.sh`, `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `Tools/run-fixture-tests.sh`, CI/docs |
| `test-infrastructure` | `hermetic-test-isolation` | service | Unique per-run temp root/env sanitization, injectable/per-run updater staging base, failure-safe cleanup, parallel-safe suites | runner env, `MacOS/Tests/KeyKeyTestIsolation.swift` (new), `MacOS/Tests/KeyKeyMacTests.swift`, `KeyKeyUpdaterTests.swift`, `MacOS/Preferences/UpdateChecker.swift` staging base |
| `test-infrastructure` | `test-inventory-check` | service | Source-derived test inventory (Rust unit/integration, C, Swift suites/IDs, Python/shell AST) checking documented counts and stale claims | `Tools/test-inventory.py` (new), `README.md`, `README.en.md`, `CONTRIBUTING*.md`, `ReleaseNotes.md` corrections |
| `test-infrastructure` | `surface-coverage-inventory` | service | Surface map requiring automated cover or explicit manual-only rationale+command; `ScreenshotGen.swift` manual-only + typecheck smoke; always-true assertion cleanup | `Tools/test-surface-inventory.py` (new), `Tools/test-surface-map.json` (new), `Tools/ScreenshotGen.swift`, test sources |
| `test-infrastructure` | `suite-wiring` | service | Single fixture runner invoked by docs/CI/build covering every suite + `verify-sync-guards.py` + inventories/contract checks | `Tools/run-fixture-tests.sh` (new), workflows, docs, `Tools/tests/test_test_harness.py` (new)/`test_ci_workflows.py` |
| `platform-and-installer-hardening` | `platform-capability-guards` | service | Injectable capability probes/fallbacks for HIToolbox private symbols, pasteboards/caches, lsregister, badges, `NSWorkspace`, beep, panel statusBar, installer tools | `MacOS/Shared/KeyKeyPlatformGuards.swift` (new), `MacOS/IME/AppDelegate.swift`, `KeyKeyInputController.swift`, `FloatingBarPanel.swift` |
| `platform-and-installer-hardening` | `tis-safe-accessors` | service | CFType-checked TIS accessors, pure tolerant prefs parser, typed TIS status/backend protocol, pasteboard mutation guard | `MacOS/Shared/KeyKeyPlatformGuards.swift`, `MacOS/IME/AppDelegate.swift`, `Package.swift`, tests |
| `platform-and-installer-hardening` | `bundle-placement-validator` | service | Validate staged bundle/archive/target before mutation; signing-class validation via Security framework; atomic swap/rollback preserved; `--expect-signing` | `MacOS/Shared/KeyKeyBundleValidation.swift` (new), `MacOS/Shared/PlistStore.swift` (`KeyKeyBundleDeployer`), `MacOS/IME/main.swift`, `Tools/build-macos.sh`, `Packaging/macOS/scripts/postinstall`, tests |
| `platform-and-installer-hardening` | `installer-preflight-quarantine` | service | Archive entry whitelist/no-symlink pre-extraction validation, extracted bundle/Info.plist/executable/signature-class validation, scoped quarantine clearing only on validated app-internal staging, cleanup | `Packaging/macOS/scripts/postinstall`, `preinstall`, `Tools/build-macos.sh` expected-signing marker, tests/stub tools |
| `platform-and-installer-hardening` | `signing-mode-honesty` | service | Surface actual Apple signing + project update-auth modes consistently; fail-closed signed checks; no unsigned signed claims; no global Gatekeeper bypass | `Tools/build-macos.sh`, `Tools/release/verify-signed-artifacts.sh`, `Tools/release/render-release-notes.py`, installer HTML, READMEs/ReleaseNotes, tests |
| `platform-and-installer-hardening` | `installer-docs` | service | Document platform fallback matrix/future-OS risk/manual checklist and installer placement/quarantine/signing guarantees | `docs/SYSTEM_KNOWLEDGE.md`, README/install notes, installer HTML |
| `release-readiness` | `release-procedure-doc` | service | Complete maintainer release procedure with commands/modes/verification/rollback/clobber/stop-resume/maintainer-only boundaries | `docs/RELEASE_PROCEDURE.md` (new), links from READMEs/CONTRIBUTING/SYSTEM_KNOWLEDGE |
| `release-readiness` | `public-record-docs` | service | Truthful M2 docs/release materials + explicit remaining external prerequisites/exclusions without premature claims | `README.md`, `README.en.md`, `ReleaseNotes.md`, `CONTRIBUTING*.md`, `docs/SYSTEM_KNOWLEDGE.md`, `docs/RELEASE_MATERIALS_M2.md` (new) |
| `release-readiness` | `release-doc-checks` | service | Automated procedure/link/command/blocker/bilingual parity/stale-claim/version-boundary/renderer/pin/wiring checks run offline in PR CI | `Tools/tests/test_release_docs.py`, `test_config_version.py`, `test_render_notes.py`, `test_ci_workflows.py`, `test_test_harness.py`, `Tools/run-fixture-tests.sh`, CI |
| `release-readiness` | `draft-pr-evidence` | service | Draft PR description/evidence record/checklist; one draft PR only, no merge/tag/release/version bump | Draft PR body file/checklist in `docs/RELEASE_PROCEDURE.md` or `docs/PR_M2_DRAFT.md`; final `gh pr create --draft` step (not design phase) |

---

## 4. Component Interactions (Selected Cross-Module Edges)

| Interaction | From → To | Type | Evidence / Design Anchor |
|---|---|---|---|
| `INT-001`/`INT-002`/`INT-003` | `update-ui` → `update-auth-verifier` ← `update-build-config` (`KeyKeyBuildConfig`) | async Swift + compile-time generated config | `DESIGN.md` §3.1; existing `UpdateChecker.downloadAndVerifyInstaller` (`UpdateChecker.swift:466-642`), `KeyKeyIntegrityHook` placeholder (`UpdateModels.swift:470-484`), `Tools/generate-release-config.py`, `Tools/build-macos.sh:30-40,113-176` |
| `INT-004` | Maintainer/offline `keykey-update-auth.swift` ↔ `update-release-gate`/publish jobs | CLI/file artifact | `DESIGN.md` §3.1; `Tools/release/render-release-notes.py`, `.github/workflows/ci-release*.yml` publish steps, `docs/RELEASE_PROCEDURE.md` |
| `INT-005`/`INT-006`/`INT-007` | `user-data-permissions`/`sqlite-sidecar-tightening`/`permissions-migration-report` ↔ `PlistStore`/`CinHelper`/`KeyKeyEngineWrapper`/startup UI | synchronous Swift | `DESIGN.md` §3.1; `PlistStore.swift:159-176,301-426,661-678,873-947`, `CinHelper.swift:451-487`, `KeyKeyEngineWrapper.swift:55-230`, `PreferencesStore.swift`, `IME/main.swift` |
| `INT-008`/`INT-009` | `workflow-pin-policy`/`workflow-permissions-isolation`/`build-provenance-attestation` ↔ workflows ↔ `test_ci_workflows.py` | workflow YAML + Python static checks + GH jobs | `DESIGN.md` §3.1; `.github/workflows/*.yml`, `Tools/ci-toolchains.env`, `Tools/ci-actions.conf` (new), `Tools/tests/test_ci_workflows.py` |
| `INT-010`/`INT-011` | `swift-ffi-locking`/`ffi-property-harness`/`ffi-static-audit` ↔ `KeyKeyEngineWrapper`/`KeyKeyWireDecoder`/C harness/engine staticlib | synchronous C FFI + process tests | `DESIGN.md` §3.1; `include/keykey_engine_ffi.h`, `EngineRust/src/ffi.rs`, `KeyKeyEngineWrapper.swift:19-160,163-...`, `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh` |
| `INT-012` | `bounded-test-runner`/`hermetic-test-isolation`/`test-inventory-check`/`surface-coverage-inventory`/`suite-wiring` ↔ `build-macos.sh`/CI/docs/tests | shell/Python subprocess | `DESIGN.md` §3.1; `Tools/build-macos.sh` (direct `cargo`/`swiftc`/test binary invocations), CI `for t in test_*` loops, `MacOS/Tests/KeyKeyUpdaterTests.swift:130-139`, `Tools/ScreenshotGen.swift` |
| `INT-013` | `platform-capability-guards`/`tis-safe-accessors` ↔ `KeyKeyTISInputSources`/`AppDelegate`/`KeyKeyInputController`/IME CLI | synchronous Swift with injected backends | `DESIGN.md` §3.1; `AppDelegate.swift:11-346,569-570,727-742`, `KeyKeyInputController.swift:439,583-584`, `FloatingBarPanel.swift`, `main.swift` |
| `INT-014`/`INT-015` | `bundle-placement-validator`/`installer-preflight-quarantine`/`signing-mode-honesty` ↔ `KeyKeyBundleDeployer`/`--deploy-bundle`/`build-macos.sh --install-user`/`postinstall` | synchronous Swift/shell/Perl/system tools | `DESIGN.md` §3.1; `PlistStore.swift:948-1065`, `IME/main.swift:76-91`, `Tools/build-macos.sh:273-299,394-409`, `Packaging/macOS/scripts/postinstall:72-343`, `Tools/release/verify-signed-artifacts.sh` |
| `INT-016`/`INT-017` | `release-doc-checks`/`update-release-gate` → `docs/RELEASE_PROCEDURE.md`, READMEs/ReleaseNotes, workflows, version files, `render-release-notes.py` | Python checks + subprocess | `DESIGN.md` §3.1; `Tools/tests/test_release_docs.py`, `test_config_version.py`, `test_render_notes.py`, `test_ci_workflows.py`, `Tools/check-version-consistency.py`, `Tools/release/render-release-notes.py` |

---

## 5. Code Level (Selective)

| Code Path | Change | Requirement Trace |
|---|---|---|
| `MacOS/Preferences/UpdateAuthenticity.swift` (new) | Canonical Ed25519 statement parser/verifier/policy; typed failures; provenance type; trilingual-ready failure mapping | Updater Req 1–3 |
| `MacOS/Preferences/UpdateChecker.swift`, `UpdateModels.swift`, `UpdateStrings.swift`, `UpdateCoordinator.swift`, `PreferencesStore.swift`, `PreferencesTabsExtra.swift` | Policy gating, statement fetch before manifest/installer, new failure categories/localized strings, verified fingerprint display, remove `KeyKeyIntegrityHook` placeholder, staging base injection, verified status/UI updates | Updater Req 1–3 |
| `Tools/release-channel.conf`, `Tools/generate-release-config.py` | Optional `update_public_keys` validation/base64-32-byte/fingerprint/mode/asset constants; Preferences-only generated file | Updater Req 1–5, Privacy/offline |
| `Tools/release/keykey-update-auth.swift` (new) | Offline CryptoKit keygen/fingerprint/sign/verify CLI, path guards, 0600 key write, strict input validation | Updater Req 4 |
| `Tools/release/verify-release-assets.sh` (new or equivalent), `Tools/release/render-release-notes.py` | Publish-time statement/checksum verification gate; `--update-auth-mode`/fingerprint honest notices | Updater Req 5, Release Req 1–4 |
| `MacOS/Shared/UserDataPermissions.swift` (new), `MacOS/Shared/PlistStore.swift`, `CinHelper.swift`, `PreferencesStore.swift`, `IME/main.swift`, `AppDelegate.swift`, `KeyKeyEngineWrapper.swift` | 0700/0600 creation/replacement, migration walker/report/startup hooks, SQLite dir/sidecar tightening, diagnostics/warning | Data Req 1–4 |
| `Tools/ci-actions.conf` (new), `Tools/ci-toolchains.env`, `.github/workflows/ci-release.yml`, `ci-release-fork.yml`, `ci-sanitizers.yml` | Full-SHA action pins, explicit stable toolchain/targets, least-privilege job split build/attest/publish, secret scoping, cleanup, attestation job/capability notice, publish authenticity gate, provenance | CI Req 1–4 |
| `Tools/check-ffi-contract.py` (new), `Tools/tests/kk_abi_property.c` (new), `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `include/keykey_engine_ffi.h`, `docs/FFI_CONTRACT.md` (new), `MacOS/Shared/KeyKeyEngineWrapper.swift`, `KeyKeyWireDecoder.swift`, `MacOS/Tests/KeyKeyBoundaryFuzzTests.swift` (new) | Contract docs/header comments, lock discipline, deterministic per-symbol malformed/extreme/concurrency harness, Swift boundary fuzz, static audits, ASan/TSan wiring | FFI Req 1–4 |
| `Tools/run-with-timeout.py` (new), `Tools/test-timeouts.env` (new), `Tools/run-fixture-tests.sh` (new), `Tools/test-inventory.py` (new), `Tools/test-surface-inventory.py` (new), `Tools/test-surface-map.json` (new), `Tools/build-macos.sh`, `MacOS/Tests/KeyKeyTestIsolation.swift` (new), `KeyKeyMacTests.swift`, `KeyKeyUpdaterTests.swift`, `Tools/ScreenshotGen.swift`, `Tools/tests/test_*.py`, `test_release_pipeline.sh`, `docs/SYSTEM_KNOWLEDGE.md`, `README*.md`, `ReleaseNotes.md` | Timeout wrapper all tiers, hermetic run root/staging isolation, inventory/docs count correction, surface map/ScreenshotGen manual-only + smoke, always-true assertion fixes, suite wiring, `verify-sync-guards.py` | Test Req 1–4 |
| `MacOS/Shared/KeyKeyPlatformGuards.swift` (new), `MacOS/Shared/KeyKeyBundleValidation.swift` (new), `MacOS/IME/AppDelegate.swift`, `KeyKeyInputController.swift`, `main.swift`, `FloatingBarPanel.swift`, `MacOS/Shared/PlistStore.swift`, `Package.swift`, `Tools/build-macos.sh`, `Packaging/macOS/scripts/preinstall`, `postinstall`, `Uninstall KeyKeyMac.command`, `Tools/tests/test_release_pipeline.sh`, `docs/SYSTEM_KNOWLEDGE.md` | Injectable capability/TIS/workspace/beep/badge/tool probes with safe fallbacks; signature-class/placement validation before mutation; archive entry whitelist; scoped post-validation quarantine; expected-signing marker; honest labels; fallback matrix/placement docs and fixture tests | Platform Req 1–4 |
| `docs/RELEASE_PROCEDURE.md` (new), `docs/SUPPLY_CHAIN.md` (new), `docs/RELEASE_MATERIALS_M2.md` (new), `docs/SYSTEM_KNOWLEDGE.md`, `README.md`, `README.en.md`, `ReleaseNotes.md`, `CONTRIBUTING.md`, `CONTRIBUTING.en.md`, `Tools/tests/test_release_docs.py`, `test_config_version.py`, `test_render_notes.py`, `test_ci_workflows.py`, `test_test_harness.py` (new), `Tools/run-fixture-tests.sh`, `.github/workflows/*` | Complete procedure, truthfulness/blocker/stale-claim checks, bilingual parity, renderer honesty, version boundary, pin/wiring checks, offline PR CI | Release Req 1–4 |

---

## 6. Architecture Validation

- **Overlay location**: `docs/plans/2027-01-01/keykeymac-m2/architecture_diff/atlas/` with 7 feature YAML files (`updater-signed-manifest`, `data-permissions`, `ci-supply-chain`, `ffi-contract`, `test-infrastructure`, `platform-and-installer-hardening`, `release-readiness`) and 32 submodule entries + dependency edges.
- **Commands executed**:
  - `apltk architecture status --json` → baseline empty (0 features/submodules/edges), valid.
  - `apltk architecture --spec docs/plans/2027-01-01/keykeymac-m2 --no-render add feature ...` (ordered so dependency targets existed) + `add module <slug> --part-of <feature> --kind service` for all 32 submodules.
  - `apltk architecture --spec docs/plans/2027-01-01/keykeymac-m2 validate` → `atlas: OK`.
  - `apltk architecture --spec docs/plans/2027-01-01/keykeymac-m2 diff --no-open` → `Diff pages: 40 (modified=1, added=39, removed=0)`, generated `docs/plans/2027-01-01/keykeymac-m2/architecture_diff/` viewer (`index.html`, assets, feature/submodule pages).
- **Note**: CodeGraph index was not initialized in this clean worktree (`apltk codegraph status` → not initialized); code survey used direct file/symbol inspection (matching prior milestone convention) and findings are reflected in `DESIGN.md` §8 and `references/`. `apltk architecture` relation endpoint support is feature-level in this CLI version; component-level caller/callee interactions are documented in `DESIGN.md` §3.1 rather than forced into unsupported module edges.
