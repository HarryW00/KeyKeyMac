# Design: KeyKeyMac Distribution Hardening & QA Foundation (Batch)

- **Date**: 2026-12-31
- **Feature**: KeyKeyMac Distribution Hardening & QA Foundation
- **Source SPEC**:
  - `docs/plans/2026-12-31/keykeymac-hardening/updater-hardening/SPEC.md`
  - `docs/plans/2026-12-31/keykeymac-hardening/release-trust/SPEC.md`
  - `docs/plans/2026-12-31/keykeymac-hardening/qa-foundation/SPEC.md`
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md`

> **Purpose:** Unified technical design for the four-spec `keykeymac-hardening` batch. It defines architecture, external dependencies, data flow, invariants, and trade-offs that the `plan` phase will turn into implementation tasks. All owner-accepted SPEC decisions are treated as fixed constraints.

---

## 1. Research Summary

### 1.1 Technical Feasibility

| Requirement | Feasibility | Risk |
|---|---|---|
| Updater Req 1 — strict `SHA256SUMS.txt` acceptance | Feasible in existing Swift preferences module (`MacOS/Preferences/UpdateChecker.swift`) using `Foundation` + `CryptoKit`; no new dependency | None; current parser is lenient (accepts `*` prefix/CR/duplicates) and must be replaced with a strict pure parser |
| Updater Req 2 — release metadata/asset provenance + GitHub API digest cross-check | Feasible; GitHub REST `GET /repos/{owner}/{repo}/releases/latest` returns `tag_name`, `html_url`, `assets[].name`, `browser_download_url`, and nullable `digest` (`sha256:...`) | Digest is nullable for older/unsupported assets; must cross-check when present and fail on malformed digest. Unauthenticated API limit is 60 req/hr, handled as a clear failure |
| Updater Req 3 — fail-closed download, verification, restrictive staging | Feasible; local `KeyKeyPlistStore.writeDataAtomic` already provides atomic `O_EXCL` + fsync + rename, but new-file mode is 0644 and must be parameterized to 0600 | Memory-bound 128 MiB cap; current `data(from:)` buffering is acceptable under cap; redirect hop counter bug across two requests must be fixed |
| Updater Req 4 — localized failure guidance and explicit Open Installer | Feasible; `KeyKeyLocalization.t` already supports zh-HK/zh-CN/en; UI is SwiftUI `AboutTabView` + `PreferencesStore` | No blocker; current `NSWorkspace.shared.open` in `downloadAndInstallVerifiedUpdate` must move behind an explicit UI action |
| Updater Req 5 — build-time update channel per repository | Feasible via generated Swift constants from validated `Tools/release-channel.conf`; compile generated file only into `KeyKeyPreferences` and tests | `KeyKeyLocalization` currently hardcodes `keithligh/KeyKeyMac` in shared code; must be moved out of `KeyKeyShared` to keep IME free of channel/updater references and upstream PRs fork-agnostic |
| Release-trust Req 1 — unsigned default + fail-closed signed/notarized build | Feasible; `Tools/build-macos.sh` already reads `APPLE_DEV_ID_APP`, `APPLE_DEV_ID_INSTALLER`, `APPLE_NOTARY_PROFILE`; local `xcrun notarytool`, `xcrun stapler`, `codesign`, `productsign`, `pkgutil`, `spctl` are present on macOS 27.4 | Real signed path cannot be end-to-end executed without owner credentials; must be verified with stub-tool tests locally/CI and with real credentials when supplied. Partial env configuration currently silently degrades and must fail fast |
| Release-trust Req 2 — CI secret-gated signed mode + verification gates | Feasible; GitHub-hosted `macos-15` (arm64) is listed by `actions/runner-images`; `security` CLI supports ephemeral keychains; notifications from Apple docs confirm `notarytool`/`stapler` flow | Secrets are not passed to fork pull requests; fork workflow owns secret import and publish-channel wiring. Runner `macos-latest` currently maps to macOS 26 arm64; pin explicit labels to avoid migration drift |
| Release-trust Req 3 — honest unsigned release materials + curated ReleaseNotes | Feasible; `gh release create/edit --notes-file` accepts curated markdown; optional compare footer can be composed from previous tag | Current workflow uses `--generate-notes` and ignores `ReleaseNotes.md`; must change release job and add docs consistency test |
| Release-trust Req 4 — independent SHA-256, Gatekeeper, source-build docs | Feasible in `README.md` / `README.en.md`; Gatekeeper steps from Apple Support are documented (System Settings → Privacy & Security → Open Anyway; right-click Open) | Both READMEs already have partial Gatekeeper notes but no explicit `shasum -a 256 -c` verification command; must keep bilingual parity |
| Release-trust Req 5 — explicit trust model + signed enablement docs | Feasible; variables already exist in build script; docs list required env/secrets and verification expectations | Fork/upstream workflow difference must be explained; same-channel checksum limitation must be stated honestly |
| QA Req 1 — two-layer C ABI smoke tests | Feasible; local spike compiled a C harness against `include/keykey_engine_ffi.h` + `EngineRust/target/debug/libkeykey_engine.a` with `clang -I include ... -lsqlite3 -framework CoreFoundation`, ran `kk_sqlite_runtime_version`/`kk_compose_bopomofo_keys`/session lifecycle successfully (sqlite 3.54.0, bpmf_len 8). Rust integration tests can call exported `extern "C"` functions directly | Staticlib link requires `-lsqlite3 -framework CoreFoundation`; must encode in `Tools/run-c-abi-tests.sh`. `ffi.rs` `kk_bytes_free` trusts caller struct; double-free/invalid-struct hardening needs a small live-buffer registry |
| QA Req 2 — blocking PR ASan + optional scheduled sanitizers | Feasible; Rust unstable book documents `-Zsanitizer=address` and `-Zsanitizer=thread` support on `aarch64-apple-darwin` and `x86_64-apple-darwin`, with `-Zbuild-std`/`rust-src`; Swift supports `-sanitize=address` | **Partial validation needed**: pinned nightly date + `rust-src` availability, and ASan linking of clang C harness with Rust staticlib (`-Zexternal-clangrt` fallback) must be validated in the first implementation batch. No blocking issue found; verify locally/CI and pin the tested nightly |
| QA Req 3 — target string-slice audit + failing-first Unicode tests | Feasible; existing code has both guarded sites (`macos_ffi.rs` `get(..8)`, `klm.rs` `is_char_boundary`) and unproven byte-index slices in `plist.rs`, `pinyin.rs`, `cantonese.rs`, `engine.rs`, plus Swift path/UI boundaries; tests can be added to Rust unit/integration and Swift Golden suites | Exact original defect site is unknown; owner-approved fallback audit scope is broad but bounded to user-controlled byte-index slices. Failing-first tests must be added before fixes |
| QA Req 4 — existing checks stay green/reproducible | Feasible; local `Tools/build-macos.sh` already runs Rust tests (114), Golden `KeyKeyMacTests`, offline firewall, path hygiene, packaging, checksums; CI adds BuildDatabase/--from-source-only and pkg audit | Existing README says "107" Rust tests, stale vs 114; docs must be corrected. New CI jobs must stay offline and secret-free for PRs |
| Privacy Req 1 — offline IME firewall + user-initiated networking | Feasible; `Tools/build-macos.sh` already runs `nm -u KeyKey.app/.../KeyKey` against `URLSession|CFNetwork`; updater lives only in `PREFS_SRCS` | New generated channel/config and test harness must not enter IME compilation; audit must verify compile-unit lists |
| Privacy Req 2 — local dictionary/user data/privacy statements | Feasible; all lexicons/databases are bundled local files; no cloud path exists | README currently says "107" Rust tests and some release/privacy claims need alignment; keep offline `--from-source-only` test |
| Privacy Req 3 — MIT license + notices intact in repo/artifacts | Feasible; `LICENSE.txt` and `THIRD_PARTY_NOTICES.md` are copied into both app bundles and DMG; LicenseGen creates installer license screen | Must add automated artifact presence checks for pkg/dmg, not only bundle copies |
| Privacy Req 4 — fork/upstream boundary + sync guards | Feasible; `Tools/sync-from-keykeywin.sh` already clones `macos_ffi.rs`, re-applies `lib.rs`/`klm.rs`/`engine.rs`/`user_db.rs` guards, and checks extern C/header parity; `EngineRust/tests/` is not deleted by sync | Existing sync script overwrites `EngineRust/src/*.rs`; new boundary fixes must be upstreamed to KeyKeyWin or protected by new idempotent guards/verifier. Fork-only files must be excluded from upstream PR |
| Privacy Req 5 — allowlist privacy/license audit | Feasible with Python 3 stdlib (already required by `Tools/BuildDatabase.py`); scan Swift/Rust sources, build script compile lists, and packaged artifacts | Allowlist tuning risk (comments/docs URLs, legitimate libc/sqlite symbols); script must strip comments and report exact offender; no full SBOM scanner |

**Overall assessment**: All requirements are feasible with the existing stack. **Partial validation needed** for two environment-dependent points (pinned nightly ASan toolchain + C-harness sanitizer link, and real signed/notarized execution with owner credentials); both have explicit plan-phase verification tasks. **No blocking issues found.**

### 1.2 Existing Reference Implementations

| Source | Reusable Design Patterns |
|---|---|
| GitHub REST API release assets docs (`https://docs.github.com/en/rest/releases/assets`) | Asset objects include `name`, `browser_download_url`, and nullable `digest` (`sha256:<hex>`); use as the second metadata signal while still requiring the release's `SHA256SUMS.txt` |
| GitHub Releases latest endpoint (`https://docs.github.com/en/rest/releases/releases`) | `GET /repos/{owner}/{repo}/releases/latest` returns `tag_name`, `html_url`, `assets`; unauthenticated rate limit 60 req/hr and secondary limits require explicit 403/429 handling |
| Apple — Notarizing macOS software before distribution / Customizing the notarization workflow | Developer ID Application + Hardened Runtime + secure timestamp; notarize flat `.pkg` and UDIF `.dmg` via `xcrun notarytool submit ... --wait`; attach tickets with `xcrun stapler staple`; validate with `xcrun stapler validate`; notary limits 75/day and typically 5–15 minutes |
| Apple Gatekeeper user guidance (`https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac`) | User-facing path is System Settings → Privacy & Security → Open Anyway; documentation should explain checksum verification first and never recommend disabling Gatekeeper globally |
| Rust Unstable Book — sanitizer (`https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html`) | `-Zsanitizer=address`/`thread`, supported `aarch64-apple-darwin`/`x86_64-apple-darwin`, `RUSTFLAGS` + `--target` + `-Zbuild-std`, `ASAN_OPTIONS=detect_leaks=1` on macOS, `-Zexternal-clangrt` when mixing with clang-instrumented C |
| Rust Nomicon — FFI and unwinding | Do not allow Rust unwinding across `extern "C"`; keep `catch_unwind` at every export and verify with malformed-input tests |
| GitHub CLI manual (`https://cli.github.com/manual/gh_release_create`) | `--notes-file` publishes curated notes; `gh release edit --notes-file` updates existing release notes; `--notes` can prepend text to auto-generated notes; `--clobber` replaces assets and must be gated by verification |
| GitHub Actions secrets docs | Secrets are not passed to fork pull requests; 48 KB secret size limit; base64-encoded certificate blobs are decoded inside the runner; avoid printing secret material |
| `actions/runner-images` README | Explicit macOS labels: `macos-15` (arm64), `macos-15-intel` (x64), `macos-26`/`macos-latest` (arm64 as of research); pin OS label to avoid `-latest` migration |
| `security(1)`, `codesign(1)`, `pkgutil(1)`, `spctl(8)`, `xcrun stapler`, `xcrun notarytool` local help/man pages | Ephemeral keychain workflow (`security create-keychain`, `import`, `set-key-partition-list`, `delete-keychain`); verify signatures with `codesign --verify --deep --strict`; package signature with `pkgutil --check-signature`; Gatekeeper assessment with `spctl --assess --type install` (pkg) and `--type open` (dmg) |

### 1.3 Tech Stack Compatibility

| Candidate | Repo Dependency Compatibility | License | Decision |
|---|---|---|---|
| Swift Foundation / AppKit / SwiftUI / CryptoKit (existing) | Already used; macOS 13+ deployment target; `CryptoKit` already linked in Preferences target | Apple SDK | ✅ Recommended — no new dependencies |
| Rust std only + pinned nightly sanitizer flags | Existing zero-crate `EngineRust`; ASan/TSan supported on both Darwin targets; requires nightly + `rust-src` (rustup) | MIT/Apache-2.0 | ✅ Recommended; pin nightly in `Tools/ci-toolchains.env` |
| Xcode CLT tools (`xcrun notarytool`, `stapler`, `codesign`, `productsign`, `pkgutil`, `spctl`) | Already required by macOS build; local tools present on macOS 27.4 | Apple SDK | ✅ Recommended |
| `clang` for C ABI harness | Already available with Xcode CLT; local link spike passed with `-lsqlite3 -framework CoreFoundation` | Apple SDK | ✅ Recommended |
| Python 3 stdlib (`Tools/audit-privacy-license.py`, `Tools/check-version-consistency.py`, `Tools/render-release-notes.py`, `Tools/sync-guards.py`) | `python3` already used in CI and `Tools/BuildDatabase.py`; no pip packages | PSF | ✅ Recommended |
| `gh` CLI GitHub-hosted tool | Already used in `.github/workflows/ci-release.yml`; supports `--notes-file`, `--notes`, `edit --notes-file`, `upload --clobber` | MIT | ✅ Recommended |
| `apple-actions/import-codesign-certs` or third-party signing actions | Could simplify cert import but adds a third-party action dependency to fork CI and does not belong in upstream PR | MIT (varies) | ❌ Rejected — use shell/`security` CLI in fork workflow to avoid supply-chain and portability risk |
| Project-held Ed25519/minisign library | Would break zero-crate Rust core if in engine; adds key custody/rotation | varies | ❌ Rejected for this milestone — documented hook only per SPEC decision; future phase can add detached signature verification |
| Sparkle updater framework | Rewrites updater architecture, adds signing requirements/network behavior, conflicts with offline/minimal scope | MIT | ❌ Rejected — out of scope, existing manual updater is intentionally small |
| Full SBOM/license scanner | Adds dependencies and CI complexity beyond the spec | varies | ❌ Rejected — lightweight allowlist audit is in scope |

---

## 2. Architecture Overview

### 2.1 Module List

| Module Key | Responsibility (one sentence) | Owned Artifacts (types, tables, queues) |
|---|---|---|
| `update-verifier` | Validate release metadata, strict checksum manifests, asset provenance, verify staged installer bytes, and return typed results. | `KeyKeyUpdateChannel`, `KeyKeyReleaseCandidate`, `KeyKeyReleaseAsset`, `KeyKeyChecksumManifest`, `KeyKeyUpdateFailure`, staged installer file |
| `update-channel-config` | Compile build-time release channel + version constants from a validated repository config; reject missing/malformed config. | `Tools/release-channel.conf`, generated `build/generated/KeyKeyBuildConfig.swift`, `Tools/generate-release-config.py` |
| `update-ui` | Present update states in trilingual Preferences UI, coordinate single-flight tasks, cleanup staging, and require explicit Open Installer action. | `PreferencesStore` updater state, `KeyKeyUpdateCoordinator`/`KeyKeyUpdateStrings`, About tab update controls |
| `release-build-pipeline` | Produce unsigned or fail-closed signed/notarized `.pkg`/`.dmg`/`SHA256SUMS.txt`, validate version consistency, verify artifacts, and render notes. | `Tools/build-macos.sh`, `Tools/release/verify-signed-artifacts.sh`, `Tools/release/render-release-notes.py`, `Tools/check-version-consistency.py`, `dist/*` |
| `release-ci-workflow` | Run PR/tag QA jobs, fork-owned secret import and publish-channel wiring, verification gates, and release publishing with curated notes. | `.github/workflows/ci-release.yml`, `.github/workflows/ci-sanitizers.yml`, `.github/workflows/ci-release-fork.yml` (fork-only secret/publish wiring if split) |
| `release-docs` | Document unsigned trust model, independent verification, Gatekeeper handling, signed enablement path, and keep READMEs/installer/release notes consistent. | `README.md`, `README.en.md`, `ReleaseNotes.md`, `Packaging/macOS/Resources/*/Welcome.html`/`Conclusion.html`, `Packaging/macOS/Distribution.xml` |
| `c-abi-tests` | Compile and run Rust integration tests plus a C harness against the header/static library for valid, malformed, invalid-UTF-8, free, and panic-containment cases. | `EngineRust/tests/ffi_abi_smoke.rs`, `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh`, `ffi.rs` live-buffer registry |
| `sanitizer-ci` | Run blocking PR AddressSanitizer coverage and optional scheduled TSan/Swift-Clang sanitizer coverage with deterministic toolchain pinning. | `Tools/ci-toolchains.env`, `Tools/run-sanitizer-tests.sh`, CI jobs |
| `text-boundary-audit` | Harden user-controlled byte-index string slices and protect them with failing-first Unicode regression tests. | `EngineRust/src/{ffi,macos_ffi,win_ffi,plist,pinyin,cantonese,engine,cin,klm,user_db}.rs` fixes/tests, Swift boundary tests |
| `existing-qa-gate` | Preserve existing Rust/Swift/Golden/package/checksum/offline checks and expose matching local commands. | `Tools/build-macos.sh`, `Tools/BuildDatabase.py`, `MacOS/Tests/KeyKeyMacTests.swift`, `MacOS/Tests/KeyKeyUpdaterTests.swift` |
| `privacy-license-audit` | Enforce allowlisted network/API/URL usage, IME compile-unit separation, and license/notices presence with nonzero failures. | `Tools/audit-privacy-license.py`, audit reports/logs |
| `upstream-sync-guard` | Preserve repository-agnostic engine fixes/tests across `Tools/sync-from-keykeywin.sh` runs and verify guards post-sync. | `Tools/sync-guards.py`, `Tools/verify-sync-guards.py`, updated `Tools/sync-from-keykeywin.sh` |
| `offline-firewall` | Keep the IME binary free of networking symbols/sources and validate updater networking stays in Preferences. | Existing `nm -u` firewall check in `Tools/build-macos.sh`, audit rules |
| `license-artifacts` | Keep MIT license and third-party notices present/accurate in repository, app bundles, pkg, and dmg. | `LICENSE.txt`, `THIRD_PARTY_NOTICES.md`, LicenseGen/installer resources, artifact audit |

### 2.2 Boundaries

- **Entry points**: Preferences UI buttons (`Check for Updates`, `Download & Verify Installer`, `Open Installer`), local build CLI (`./Tools/build-macos.sh --package`), GitHub Actions workflows (PR/main/tag/manual/schedule), `Tools/sync-from-keykeywin.sh`, and the C ABI header `include/keykey_engine_ffi.h`.
- **Trust boundary**: Two distinct boundaries: (1) **network boundary** — only `KeyKeyPreferences.app` may initiate HTTPS to GitHub after explicit user action; `KeyKey.app` (IME) must remain zero-network. (2) **release trust boundary** — unsigned release trust anchor is GitHub Release channel + strict `SHA256SUMS.txt` + expected owner/repository/tag path + GitHub API `sha256` digest equality when supplied, with same-channel limitation documented; signed mode adds Apple Developer ID/Hardened Runtime/notary/stapling/Gatekeeper verification. Fork-only CI secret/import/publish-channel wiring stays outside upstream PRs.
- **External → Internal flows**:
  - User → About tab button → `PreferencesStore`/`KeyKeyUpdateCoordinator` → `KeyKeyUpdateChecker` → GitHub API/assets → `KeyKeyChecksumManifest`/URL policy/SHA-256 → staged installer → explicit `Open Installer` → `NSWorkspace`.
  - Contributor/CI → `Tools/generate-release-config.py` + `Tools/check-version-consistency.py` → `Tools/build-macos.sh` → bundles/pkg/dmg/SHA256SUMS → `Tools/release/verify-signed-artifacts.sh` → `Tools/release/render-release-notes.py` → GitHub Release.
  - CI → `Tools/run-c-abi-tests.sh`/`Tools/run-sanitizer-tests.sh` → Rust engine + C harness + static library; failures block.
  - Sync → `Tools/sync-from-keykeywin.sh` → `Tools/sync-guards.py`/`Tools/verify-sync-guards.py` → preserved engine fixes/tests.
  - Audit → `Tools/audit-privacy-license.py` → source lists, IME/Shared Swift/Rust source, app bundles, pkg, dmg.

### 2.3 Target vs Baseline

| Dimension | Baseline (current) | Target (after change) |
|---|---|---|
| Updater trust and configuration | Hardcoded upstream GitHub URLs in `MacOS/Shared/Localization.swift`; host-only allowlist; same-origin checksum with lenient parser; auto-opens verified installer; English detail strings | Build-time validated channel per repo (`Tools/release-channel.conf` → generated Swift config compiled only into Preferences/tests); strict manifest parser; owner/repo/tag path validation; GitHub API digest cross-check; typed localized failures; explicit `Open Installer`; 0600 staged cleanup |
| Build, signing, release | `Tools/build-macos.sh` has partial env-var signing with silent ad-hoc fallback; CI passes no secrets, no post-sign verification; release uses `--generate-notes`; version hardcoded in 8+ places | All-or-nothing signed mode; both pkg & dmg signed/notarized/stapled/Gatekeeper-checked before upload; verification helper shared local/CI; fork workflow owns secret import; curated `ReleaseNotes.md` + generated signing-status notice + optional compare footer; canonical Cargo version with consistency gate |
| QA and engine boundaries | 114 Rust tests + 6,071-line Swift Golden suite + package checks; no C header integration test, no sanitizers; several unproven byte-index slices; `kk_bytes_free` trusts caller struct | Rust integration tests + C harness against header/static library; blocking PR ASan on pinned nightly covering both layers; optional scheduled TSan/Swift-Clang sanitizers; targeted slice audit with failing-first Unicode tests; live-buffer registry for safe FFI free/double-free handling |
| Privacy/license/upstream guardrails | `nm -u` IME firewall + path hygiene; manual license copies; sync script with inline ad-hoc guards and FFI header parity check; fork/upstream split undocumented | Lightweight allowlist privacy/license audit in build & CI (source + artifacts); license/notices presence verified in bundles/pkg/dmg; new idempotent sync guards + post-sync verifier; documented upstream-ready vs fork-only change matrix; offline IME remains zero-network |

---

## 3. Interaction Design

### 3.1 Interaction Anchors (`INT-###`)

| ID | Intent (when this coupling matters) | Caller → Callee | Coupling Type | Information / State Crossing | Failure Propagation Expectation |
|---|---|---|---|---|---|
| `INT-001` | Manual release check resolves metadata/candidate | `update-ui` → `update-verifier` (`checkLatestRelease`) | async Swift call | Channel `(owner, repo, appVersion)` in; `KeyKeyReleaseCandidate` or `KeyKeyUpdateFailure` out | HTTP/parse/provenance failures become typed `.failed`; cancellation becomes `.idle`; no download starts |
| `INT-002` | Download, verify, and stage selected installer | `update-ui` → `update-verifier` (`downloadAndVerifyInstaller`) | async Swift call | Candidate URLs/assetName + manifest expectations in; `verifiedReady(url, assetName, sha256)` or typed failure out | Any manifest/download/size/hash/write error removes staging artifacts and returns `.failed`; cancellation removes staging and returns `.idle` |
| `INT-003` | Explicit installer launch gate | `update-ui` → macOS `NSWorkspace` | sync UI action | Verified installer URL only after `.verifiedReady` | Only explicit button can call open; if launch fails, UI reports failure and retains no false success |
| `INT-004` | Compiled channel/version availability | `update-channel-config` → `update-verifier` | compile-time constants (generated Swift file) | `owner`, `repo`, `appVersion` constants | Build fails before Swift compile if config missing/malformed/mismatched; runtime never accepts channel input |
| `INT-005` | Build and packaging orchestration | `release-ci-workflow` / local CLI → `release-build-pipeline` (`build-macos.sh`) | shell invocation | Env signing vars, version, config; outputs `dist` artifacts and notices | Nonzero exit for partial signing config, verification failure, audit/version failure; no partial publish |
| `INT-006` | Artifact verification and audit gate | `release-build-pipeline` → `release/verify-signed-artifacts.sh`, `check-version-consistency.py`, `audit-privacy-license.py` | shell/Python subprocess | Paths to final pkg/dmg/bundles + build mode | Any missing/mismatched signature, staple, Gatekeeper assessment, version, license/notice, or forbidden source fails loudly |
| `INT-007` | Release notes composition | `release-ci-workflow` → `release-docs` (`render-release-notes.py` + `ReleaseNotes.md`) | Python subprocess | Build signing mode, version, curated file, optional previous tag | Missing/empty curated notes or missing generated status notice fails release job; auto-only notes not accepted |
| `INT-008` | C ABI smoke execution | `c-abi-tests` → `EngineRust` staticlib/header | compile + process execution | Header, static library, Rust integration tests, C harness | Compile/link failure or any assertion/crash exits nonzero; header/export drift caught by C compile/link |
| `INT-009` | Sanitizer gate | `sanitizer-ci` → `c-abi-tests` + Rust tests | shell subprocess (`cargo`, `clang`, Swift compiler) | Pinned nightly/rust-src, `RUSTFLAGS`, target, `ASAN_OPTIONS` | Blocking ASan job fails visibly on sanitizer finding or toolchain setup error; scheduled TSan/Swift-Clang failures are visible/triaged |
| `INT-010` | Post-sync preservation and verification | `upstream-sync-guard` → `text-boundary-audit` / `ffi.rs`/`engine.rs`/`plist.rs`/`pinyin.rs`/`cantonese.rs` | Python/shell invocation inside sync | Extracted upstream tree + local guard definitions | Idempotently reapplies guards/tests; verifier exits nonzero with action required if a required guard/fix/test is absent |
| `INT-011` | Privacy/license/artifact audit | `privacy-license-audit` ← `release-build-pipeline`/`release-ci-workflow` | Python/shell invocation | Repo root, build stage, dist paths, mode flags | Any forbidden API/URL/source-list entry or missing license/notices fails with exact file/symbol/artifact |

### 3.2 Ordering / Concurrency Constraints (Design Level)

- **Update single-flight**: `PreferencesStore`/`KeyKeyUpdateCoordinator` holds at most one update task; starting a new check/download cancels the previous task, waits for cancellation cleanup, removes old staged artifacts, then transitions state. `triggerManualUpdateCheck`/`downloadAndVerify` must ignore late results from cancelled tasks (task token/generation check) so cancelled work cannot overwrite newer status or open anything.
- **Verification-before-staging-before-open**: manifest fetch+parse and URL/owner/tag validation must complete before installer download begins; installer bytes must be size-checked and SHA-256 matched (and API digest matched when supplied) before atomic 0600 staging write succeeds; `verifiedReady` is emitted only after durable write; `NSWorkspace.open` is invoked only from explicit user action on `verifiedReady`; cancellation/failure deletes staging file/dir before returning to idle/failed.
- **Build ordering**: channel config/version generation+validation → Rust tests/build → Swift compile/PREFS compile (including generated config) → bundles inside-out sign/verify → pkg build → (signed mode: productsign, notarize, staple, validate, Gatekeeper) → DMG assembly from final stapled pkg → DMG sign/notarize/staple/validate/assess → `SHA256SUMS.txt` → privacy/license/artifact audit → release notes render → upload/publish. Signed mode must not degrade to unsigned on any step failure; unsigned mode skips only signing/notarization checks and still runs structure/checksum/audit/version checks.
- **CI concurrency/dependencies**: `publish-release` must need all PR/tag QA gate jobs (`build-and-test`, blocking ASan/C-ABI job, privacy/license audit, version check). Fork secret import/publish-channel wiring stays in fork-owned workflow job, only on trusted tags/main, with ephemeral keychain teardown in `always()`. Fork PRs/jobs must not receive signing secrets.
- **Sync ordering**: `sync-from-keykeywin.sh` extracts upstream into temp stage, replaces `EngineRust/src/*.rs` (and existing `macos_ffi.rs`/guard sequence), then runs new guard application + post-sync verification (`Tools/verify-sync-guards.py`) before version-bump/recook steps; verification failure exits nonzero and leaves clear status (working tree changes recoverable via git).
- **Audit ordering**: source audit runs in build after source generation and before/around compile; artifact audit runs after `.pkg`/`.dmg`/bundles exist and before upload; CI runs both; failures block.
- **Sanitizer isolation**: blocking PR ASan job uses separate build directory/target artifacts or cleans `target` to avoid mixing non-instrumented staticlib with instrumented objects; C harness and Rust tests in ASan job use the same sanitizer-instrumented staticlib.

### 3.3 Requirement Links (Coarse-Grained Ordering)

- **Updater Req 1 cluster**: `update-verifier` manifest parser (`INT-001`/`INT-002`) + validation errors; tests in `KeyKeyUpdaterTests`.
- **Updater Req 2 cluster**: `INT-001` metadata/provenance/URL/digest validation → `INT-002` digest cross-check.
- **Updater Req 3 cluster**: `INT-002` download/size/hash/atomic 0600 staging/cleanup → `INT-003` explicit open.
- **Updater Req 4 cluster**: `INT-001`/`INT-002` typed failures → `update-ui` localized status/next steps; `INT-003` explicit action/no auto-open.
- **Updater Req 5 cluster**: `INT-004` generated channel constants → `INT-001`/`INT-002` owner/repo/tag validation; build config rejection.
- **Release-trust Req 1 cluster**: `INT-005` build script signed/unsigned flow → `INT-006` verification helpers.
- **Release-trust Req 2 cluster**: `INT-005`/`INT-006` CI jobs, secret-gated fork workflow, verification gates.
- **Release-trust Req 3 cluster**: `INT-007` curated notes renderer → `release-docs`/GitHub Release.
- **Release-trust Req 4 cluster**: `release-docs` README verification/Gatekeeper/source-build steps + docs consistency tests.
- **Release-trust Req 5 cluster**: `release-docs` trust model + `INT-004`/`INT-005` channel/signing enablement docs.
- **QA Req 1 cluster**: `INT-008` Rust integration + C harness both layers.
- **QA Req 2 cluster**: `INT-009` ASan blocking + scheduled sanitizers.
- **QA Req 3 cluster**: `text-boundary-audit` fixes/tests + `INT-010` sync preservation.
- **QA Req 4 cluster**: `INT-005` existing build/package checks + `INT-008`/`INT-009` new checks all green and blocking.
- **Privacy Req 1 cluster**: `INT-006`/`INT-011` compile-list + source audit + existing `nm -u` firewall; IME zero network.
- **Privacy Req 2 cluster**: existing local data paths + `INT-011` docs/behavior consistency audit/tests.
- **Privacy Req 3 cluster**: `license-artifacts` + `INT-011` artifact audit (bundles/pkg/dmg).
- **Privacy Req 4 cluster**: `INT-010` sync guard/verifier + upstream/fork split docs/audit.
- **Privacy Req 5 cluster**: `INT-011` source/artifact allowlist audit in build & CI.

---

## 4. External Dependencies

### 4.1 Dependency Overview

| Dependency | Purpose | Official Documentation |
|---|---|---|
| GitHub REST Releases API | Fetch latest release metadata/assets and optional `sha256` asset digest | https://docs.github.com/en/rest/releases/releases · https://docs.github.com/en/rest/releases/assets |
| GitHub release/asset HTTPS hosts & redirects | Download `SHA256SUMS.txt` and installer assets via `browser_download_url` | https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases |
| GitHub CLI (`gh`) | Publish/update GitHub Release with curated notes and artifacts | https://cli.github.com/manual/gh_release_create |
| Apple Xcode notarization/signing tools | `codesign`, `productsign`, `xcrun notarytool`, `xcrun stapler`, `pkgutil`, `spctl` | https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution · https://developer.apple.com/documentation/security/customizing-the-notarization-workflow |
| Apple Gatekeeper user guidance | Document Gatekeeper warning handling | https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac |
| Rust nightly sanitizer toolchain | AddressSanitizer (blocking PR), ThreadSanitizer (scheduled) | https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html |
| Swift/Clang sanitizers | Optional scheduled Swift/Clang ASan/UBSan coverage | https://clang.llvm.org/docs/AddressSanitizer.html · https://developer.apple.com/documentation/xcode/diagnosing-memory-thread-and-crash-issues-early |
| GitHub Actions secrets + macOS runners | Fork-owned cert import, secret-gated release, pinned runner labels | https://docs.github.com/en/actions/security-guides/using-secrets-in-github-actions · https://github.com/actions/runner-images |
| Xcode CLT `clang` + system frameworks | Compile/link C ABI harness against `libkeykey_engine.a` | https://developer.apple.com/library/archive/documentation/Porting/Conceptual/PortingUnix/compiling/compiling.html · local `clang`/`ld` |
| CryptoKit (existing) | Local SHA-256 verification | https://developer.apple.com/documentation/cryptokit |
| MIT License | Project license/notice obligations | https://opensource.org/license/mit |

### 4.2 GitHub REST Releases API & Asset Delivery

#### Factual Basis

| Required Capability | Documentation Location |
|---|---|
| `GET /repos/{owner}/{repo}/releases/latest` returns `tag_name`, `html_url`, `assets[]` | GitHub REST docs — Releases |
| Asset object fields `name`, `browser_download_url`, `size`, `digest` (nullable string, example `sha256:...`) | GitHub REST docs — Release assets |
| Unauthenticated primary rate limit 60 requests/hour; secondary rate limits exist | GitHub REST docs — Rate limits |
| Release asset downloads redirect across GitHub-owned hosts (`github.com`, `objects.githubusercontent.com`, etc.) | GitHub Releases docs / existing `GitHubRedirectGuard` policy |

**Version assumption**: GitHub REST API v3 (`2022-11-28` compatible), `Accept: application/vnd.github+json`; no auth token; pinned by request headers/endpoints.

#### Limits and Failure Modes

| Category | Documented Fact | Coding Obligation |
|---|---|---|
| Quota / Rate | Unauthenticated 60 req/hour; secondary rate limits can return 403/429 with retry guidance | Treat 403/429/5xx as typed network failures with localized retry guidance; no automatic retry storm; single user-initiated request per check/download pair |
| Size / Timeout | Existing caps: JSON/manifest ≤ 1 MiB, installer ≤ 128 MiB; requests timeout 15s/20s, resource 25s/180s | Enforce before/after body read; reject over-cap with clear failure and cleanup; keep ephemeral session |
| Pagination | Latest endpoint is single object; assets array bounded by JSON cap | No pagination assumed; iterate in-memory after validating release identity |
| Digest availability | `digest` is nullable for older/unsupported assets | Cross-check when present and well-formed; reject malformed digest (`sha256:` prefix + 64 hex); absent digest accepted with documented same-channel limitation |
| Error / Degradation | HTTP error, TLS/DNS failure, offline, truncation, redirect loop/off-host | Fail closed; no partial installer; preserve technical detail as secondary UI text |

#### Security and Keys

| Concern | Constraint |
|---|---|
| Authentication / Scope | No GitHub token in Preferences/IME; anonymous public API; no credentials in User-Agent/query |
| Key Name | N/A (no GitHub API key); future detached-signature hook documented but not implemented |
| Transport | HTTPS only; allowlisted GitHub hosts; owner/repo/tag path validation; redirect per-task hop cap 5 |

#### Integration Anchors (`EXT-###`)

| ID | Integration Surface (as named in docs) | Non-Negotiable Handling | Prohibited Assumptions |
|---|---|---|---|
| `EXT-001` | `GET https://api.github.com/repos/{owner}/{repo}/releases/latest` | Validate configured owner/repo, 200 status, JSON object, `tag_name`, `html_url`; enforce 1 MiB cap | Do not assume unauthenticated calls are unlimited; no token |
| `EXT-002` | Release asset `digest` field (`sha256:...`, nullable) | If present, must parse and equal manifest digest; mismatch/malformed rejects | Do not assume digest exists for every asset; do not treat absent as failure |
| `EXT-003` | `browser_download_url` + redirect chain | Require HTTPS + expected `github.com/{owner}/{repo}/releases/download/{tag}/{assetName}` path; allow redirects only to allowlisted GitHub asset hosts, max 5 hops per transfer; verify final response URL host | Do not trust arbitrary `browser_download_url` host or shared hop counter across transfers |
| `EXT-004` | `SHA256SUMS.txt` asset download | Strict UTF-8/LF manifest grammar, exact filename, single 64-hex entry, ≤ 1 MiB | Do not use lenient trimming/BOM/`*`/duplicate first-match parsing |

### 4.3 Apple Signing, Notarization, and Gatekeeper Tools

#### Factual Basis

| Required Capability | Documentation Location |
|---|---|
| Developer ID Application/Installer signing, Hardened Runtime, secure timestamp | Apple — Notarizing macOS software before distribution |
| `xcrun notarytool submit <pkg\|dmg> --keychain-profile <profile> --wait` (also `--timeout`, `--output-format json`) | Apple — Customizing the notarization workflow; local `xcrun notarytool submit --help` |
| `xcrun stapler staple/validate <path>` supports UDIF disk images, code-signed bundles, flat installer packages | Local `xcrun stapler --help`; Apple workflow doc |
| Notary service limit 75 notarizations/day; typical completion 5–15 minutes; network access to S3/CloudKit endpoints required | Apple — Customizing the notarization workflow |
| Verification tools: `codesign --verify --deep --strict`, `pkgutil --check-signature`, `spctl --assess --type install/open` | Local man pages/help; Apple Gatekeeper docs |
| Gatekeeper user override UI: System Settings → Privacy & Security → Open Anyway (about 1 hour availability) | Apple Support Gatekeeper guide |

**Version assumption**: macOS 13+ target, Xcode 14+ `notarytool`/`stapler` on current runners; local host macOS 27.4 has tools present; CI pins macOS runner label.

#### Limits and Failure Modes

| Category | Documented Fact | Coding Obligation |
|---|---|---|
| Quota / Timing | Notary limit 75/day; typical 5–15 min, can be longer; `notarytool --wait` supports timeout | Set explicit timeout (e.g., `1h`), capture JSON submission id/status, fetch log on failure; fail release on non-Accepted |
| Error / Degradation | Invalid/expired cert, hardened runtime missing, invalid signature, notarization rejection, missing staple, Gatekeeper denial | Signed mode fails non-zero and prints actionable non-secret error; never silently falls back to ad-hoc; both pkg and dmg must pass before upload |
| Partial credentials | Installer cert without app cert, notary profile without certs, etc. | Validate all required env vars as an all-or-nothing group before build; reject partial config up front |
| Network | notarytool uses S3 Transfer Acceleration; stapler uses CloudKit IP ranges | Runner needs network; offline/unreachable is a hard signed-mode failure |

#### Security and Keys

| Concern | Constraint |
|---|---|
| Authentication / Scope | Developer ID certs + notary credentials supplied only via env/CI secrets; never committed/logged; notary profile in keychain, optional `--keychain` path for ephemeral CI keychain |
| Key Name | Required local env/CI secret names: `APPLE_DEV_ID_APP`, `APPLE_DEV_ID_INSTALLER`, `APPLE_NOTARY_PROFILE`; optional `APPLE_NOTARY_KEYCHAIN`; fork CI secret names documented in fork workflow (base64 p12 + password + installer cert/password + notary app-specific password/Apple ID/team ID or keychain profile generation) |
| Keychain hygiene | Ephemeral CI keychain created, unlocked, added to search list, deleted in `always()`; `security set-key-partition-list` for non-interactive codesign; never echo decoded secrets |

#### Integration Anchors (`EXT-###`)

| ID | Integration Surface (as named in docs) | Non-Negotiable Handling | Prohibited Assumptions |
|---|---|---|---|
| `EXT-005` | `codesign --force --options runtime --timestamp --sign "$APPLE_DEV_ID_APP"` (inside-out: prefs then IME) | Sign embedded prefs first, then IME; verify `--deep --strict --verbose=2` on both before packaging | Do not use `--deep` for signing; do not skip embedded bundle |
| `EXT-006` | `productsign --timestamp --sign "$APPLE_DEV_ID_INSTALLER"` + `pkgutil --check-signature` | Sign unsigned component product, verify signature chain/type; fail otherwise | Do not distribute ad-hoc pkg when installer signing requested |
| `EXT-007` | `xcrun notarytool submit <path> --keychain-profile ... --wait --timeout ... --output-format json` (+ optional `--keychain`) | Require `status == "Accepted"`; on failure fetch `notarytool log` and exit nonzero; never staple rejected artifact | Do not rely only on exit code; do not use removed `altool` |
| `EXT-008` | `xcrun stapler staple/validate`, `spctl --assess --type install/open`, `xcrun stapler validate` on both pkg/dmg | Staple and validate both final artifacts; run Gatekeeper assessment for pkg and dmg; block upload on any failure | Do not staple only staging folders; do not claim signed if either artifact fails |
| `EXT-009` | `xcrun notarytool store-credentials` / CI ephemeral keychain | Store/import credentials in temporary keychain; pass optional `--keychain`; delete keychain in cleanup | Do not write credentials to repo or logs; do not assume login keychain is writable/persistent on runners |

### 4.4 Rust Nightly Sanitizers & Swift/Clang Sanitizers

#### Factual Basis

| Required Capability | Documentation Location |
|---|---|
| `-Zsanitizer=address`, `-Zsanitizer=thread`; `RUSTFLAGS` + `--target` + `-Zbuild-std` | Rust Unstable Book — sanitizer |
| Supported targets include `aarch64-apple-darwin` and `x86_64-apple-darwin` for ASan and TSan | Rust Unstable Book — AddressSanitizer / ThreadSanitizer sections |
| Leak detection on macOS via `ASAN_OPTIONS=detect_leaks=1` | Rust Unstable Book — AddressSanitizer |
| `-Zexternal-clangrt` when Rust is mixed with clang-instrumented C code; build scripts/proc macros should not be instrumented (`--target` required) | Rust Unstable Book — Working with other languages / Build scripts |
| TSan limitations: requires awareness of all synchronization; no atomic fences/inline assembly | Rust Unstable Book — ThreadSanitizer |
| Swift/Clang sanitizer flag `-sanitize=<check>` (`address`, `undefined`, etc.) | Local `swiftc --help`; Apple Xcode diagnostics docs |

**Version assumption**: Pinned nightly toolchain with `rust-src` component and `aarch64-apple-darwin` target (blocking PR job); stable 1.98.1 remains default for normal build/tests; exact nightly date is stored in `Tools/ci-toolchains.env` after first verified install. `swiftc` from pinned Xcode on `macos-15` runner.

#### Limits and Failure Modes

| Category | Documented Fact | Coding Obligation |
|---|---|---|
| Toolchain availability | Nightly toolchain/rust-src may be unavailable or changed | `Tools/run-sanitizer-tests.sh` installs/validates pinned toolchain, fails visibly if unavailable; never skips silently |
| Architecture | ASan/TSan supported on both Darwin targets; cross-compiling sanitizers may need `-Zbuild-std` for target std | Run blocking ASan on host `aarch64-apple-darwin` (`macos-15` arm64) with `--target aarch64-apple-darwin`; optional x86_64 matrix only if scheduling budget allows |
| C interop | Clang C harness + Rust staticlib may conflict runtimes; `-Zexternal-clangrt` exists | Build ASan staticlib + harness with compatible Clang ASan runtime; verify linker options in plan-phase spike; document exact command |
| Runtime behavior | ASan leak detection opt-in on macOS; TSan false positives without full instrumentation | Set `ASAN_OPTIONS=detect_leaks=1` in blocking job; TSan/Swift-Clang scheduled job treated as triage signal, visible but not PR-blocking |
| Timeout/Flakiness | Sanitizer builds slower; scheduled job optional | Keep blocking ASan scoped to engine + C ABI tests, not full packaging; cache/pin toolchain to control timeout |

#### Security and Keys

| Concern | Constraint |
|---|---|
| Authentication / Scope | No secrets/signing creds in PR QA jobs; read-only permissions |
| Toolchain supply | Install pinned nightly via official rustup; no unverified binaries; toolchain pin reviewed/updated intentionally |
| Key Name | N/A |

#### Integration Anchors (`EXT-###`)

| ID | Integration Surface (as named in docs) | Non-Negotiable Handling | Prohibited Assumptions |
|---|---|---|---|
| `EXT-010` | `RUSTFLAGS="-Zsanitizer=address" cargo test --target aarch64-apple-darwin -Zbuild-std` (nightly + rust-src) | Separate target dir; deterministic toolchain; nonzero on finding/setup error | Do not run without `--target` so build scripts/proc macros get instrumented; do not use stable-only flags |
| `EXT-011` | `RUSTFLAGS="-Zsanitizer=thread" cargo test ... -Zbuild-std` (scheduled) | Optional scheduled workflow; visible logs; triage documented | Do not make scheduled TSan block PRs in this milestone |
| `EXT-012` | `clang -fsanitize=address -I include Tools/tests/kk_abi_smoke.c <combined-lib> -lsqlite3 -framework CoreFoundation` | Link C harness with ASan runtime; combine with `-Zexternal-clangrt` if duplicate runtime; run in both normal and ASan modes | Do not assume staticlib propagates system frameworks/libraries; pass `-lsqlite3 -framework CoreFoundation` explicitly |
| `EXT-013` | `swiftc -sanitize=address` / `undefined` optional scheduled harness | Isolate as scheduled; if toolchain rejects a sanitizer combo, fail visible and document | Do not silently omit scheduled job without reporting |

### 4.5 GitHub Actions Secrets, Runners & CLI

#### Factual Basis

| Required Capability | Documentation Location |
|---|---|
| Secrets not passed to fork PRs; secrets context empty when unset; 48 KB limit; base64 pattern for binary blobs; avoid command-line secret exposure | GitHub Actions secrets docs |
| Runner labels: `macos-15` (arm64), `macos-15-intel` (x64), `macos-26`/`macos-latest` (arm64 at research time) | `actions/runner-images` README |
| `gh release create/edit --notes-file`, `gh release upload --clobber`, `--generate-notes` prepend behavior | GitHub CLI manual / local `gh` help |

**Version assumption**: GitHub-hosted `ubuntu-latest` publish job / `macos-15` arm64 build+ASan jobs; GitHub CLI preinstalled on runners; repository secrets configured by owner in fork only.

#### Limits and Failure Modes

| Category | Documented Fact | Coding Obligation |
|---|---|---|
| Secrets exposure | Fork PRs do not receive secrets; `GITHUB_TOKEN` scoped by workflow permissions | Keep top-level `contents: read`; publish job only gets `contents: write`; no secrets in PR jobs; use `always()` keychain cleanup |
| Secret size / encoding | 48 KB max per secret; binary certs need base64 | Base64 decode to temp keychain file inside job; `chmod 600`; delete temp files/keychain |
| Runner labels | `macos-latest` migrates over time; arm64 label is explicit `macos-15`/`macos-26` | Pin `macos-15` (arm64) for build/test/ASan; document runner choice |
| Release overwrite | `gh release upload --clobber` replaces assets without notice | Only upload after all verification/audit gates; update notes with `gh release edit --notes-file`; never mix signed/unsigned states silently; print signing mode notice |

#### Security and Keys

| Concern | Constraint |
|---|---|
| Authentication / Scope | `GH_TOKEN` only in publish job; fork signing secrets only in fork release job; no secret echo/print; `set -x` forbidden around secret steps |
| Key Name | Fork-owned secret names documented in fork workflow/docs (e.g., `APPLE_DEV_ID_APP_CERT_P12_BASE64`, `APPLE_DEV_ID_APP_CERT_PASSWORD`, `APPLE_DEV_ID_INSTALLER_CERT_P12_BASE64`, `APPLE_DEV_ID_INSTALLER_CERT_PASSWORD`, `APPLE_NOTARY_APPLE_ID`, `APPLE_NOTARY_TEAM_ID`, `APPLE_NOTARY_PASSWORD`); upstream PR has no fork secret names |
| Runner keychain | Ephemeral keychain path in `$RUNNER_TEMP`, created/unlocked/imported with `security`, deleted in `always()`; notary profile stored in that keychain and passed via `--keychain` |

#### Integration Anchors (`EXT-###`)

| ID | Integration Surface (as named in docs) | Non-Negotiable Handling | Prohibited Assumptions |
|---|---|---|---|
| `EXT-014` | GitHub Actions `secrets.*` + fork pull_request isolation | Detect configured secrets via job env (not `if: secrets...` directly); empty secret => unsigned fallback; PR jobs never reference signing secrets | Do not assume fork PR can read repository secrets; do not put secrets in `if` expressions directly |
| `EXT-015` | `gh release create <tag> ... --notes-file <file>` / `gh release upload --clobber` / `gh release edit --notes-file` | Publish curated notes with generated signing-status notice + optional compare footer; update existing release notes too; use `--verify-tag` or validated tag/version | Do not use `--generate-notes` alone; do not `--clobber` before verification passes |
| `EXT-016` | Runner label `macos-15` (arm64) / `macos-15-intel` | Pin explicit label; verify `uname -m` and toolchain availability; keep cross-arch Rust builds for universal binaries | Do not rely on floating `macos-latest` for reproducible sanitizer/signing jobs |
| `EXT-017` | macOS `security` CLI ephemeral keychain (`create-keychain`, `unlock-keychain`, `import`, `set-key-partition-list`, `delete-keychain`) | Use temp keychain, restrictive permissions, delete in `always()`; pass keychain to `codesign`/`notarytool` | Do not mutate/assume login keychain on CI runner; do not leave certs in keychain after job |

---

## 5. Data Persistence

| Resource | Typical Readers / Writers (module key) | Consistency Expectation |
|---|---|---|
| `Tools/release-channel.conf` (`owner=<owner>`, `repo=<repo>`) | `update-channel-config` generator, build script, docs/tests; fork-only value change | Single validated config; missing/malformed fails build; fork value (`HarryW00/KeyKeyMac`) excluded from upstream PR; upstream default `keithligh/KeyKeyMac` |
| `build/generated/KeyKeyBuildConfig.swift` | Generated by `update-channel-config` from config + `Cargo.toml` version; read at compile time by `update-verifier`/`update-ui` and tests | Derived artifact under ignored `build/`; regenerated every build; never hand-edited; compiled only into Preferences/tests (not IME) |
| `dist/KeyKeyMac-<version>.pkg`, `dist/KeyKeyMac-<version>-Universal.dmg`, `dist/SHA256SUMS.txt` | `release-build-pipeline` writer; `release-ci-workflow` uploader; `privacy-license-audit`/`verify-signed-artifacts` readers | Cleaned before packaging; version/tag/file names match canonical Cargo version; sums exactly cover final pkg+dmg; signed artifacts verified before upload; unsigned notice honest |
| Staged installer `KEYKEY_TMP/KeyKeyMac-Update-<UUID>/<assetName>` | `update-verifier` writer; `update-ui` cleanup + explicit `NSWorkspace` open reader | Created atomically with 0600 mode only after manifest/download/hash checks; removed on failure/cancel/before next operation/stale cleanup; never used for partial install |
| `ReleaseNotes.md` + generated release notes temp file | `release-docs` curated source; `render-release-notes.py` composes temporary notice + footer; `gh release` consumes `--notes-file` | Curated bilingual notes retained; generated signing-status notice prepended from actual build mode; optional compare footer; missing/empty note source fails release gate |
| Ephemeral CI keychain + temp cert/notary files | Fork `release-ci-workflow` only | Exists only inside job under `$RUNNER_TEMP`; deleted in `always()`; never persisted/uploaded/logged |
| Sync temp dir `KEYKEYWIN_TMP` + after-sync tree | `upstream-sync-guard` (`sync-from-keykeywin.sh`, `sync-guards.py`, `verify-sync-guards.py`) | Upstream extraction staged before touching repo; guards applied idempotently; post-sync verifier fails if required fixes/tests absent; existing CRLF/line-ending preservation preserved |
| Existing user data `~/Library/Application Support/KeyKey` and bundled `Databases/`, `DataTables/` | IME/Preferences runtime readers/writers (unchanged behavior) | Never modified by updater verification beyond installing chosen package; preserved by pkg/DMG/uninstaller flows; local-only data |

---

## 6. System Invariants

| Invariant | How Architecture Could Violate It | Symptoms of Violation |
|---|---|---|
| IME (`KeyKey.app`) remains zero-network and zero-telemetry | Adding updater/generated channel/URL code to `SHARED_SRCS`/IME target or linking Network/CFNetwork | `nm -u` firewall fails; source audit finds `URLSession`/`CFNetwork`/`Network` in IME/Shared; privacy docs become false |
| Network access only after explicit user click in `KeyKeyPreferences.app` | Startup fetch, background task, auto-check, auto-open installer | Unexpected network request; UI opens installer without user action; review/tests fail |
| Update channel matches compiled build provenance | Runtime reading of unprefixed URL/config or falling back to upstream when fork config missing | Fork build accepts upstream release or vice versa; build with missing/malformed config succeeds silently; audit/path validation fails |
| Verification fails closed with no partial install | Opening/retaining staged file after mismatch, missing manifest/API digest disagreement, size/HTTP error; auto-open on verified state | Partial/tampered installer exists in temp or launches; UI shows success after failure; tests catch |
| Signed mode never silently degrades to unsigned; unsigned never mislabeled signed | Partial env config accepted; verification skipped on one artifact; release notes stale | Release uploads ad-hoc artifact while notes claim notarized; `pkg`/`dmg` one unverified; release gate fails |
| Both `.pkg` and `.dmg` pass signature/notarization-ticket/stapling/Gatekeeper checks before upload in signed mode | Notarizing only pkg or validating only staging; skipping DMG assessment | Gatekeeper rejects one deliverable; release verification script exits nonzero; tests fail |
| Curated `ReleaseNotes.md` is the release-note source with generated signing-status notice | Using `--generate-notes` alone or uploading existing release without updating notes; missing unsigned notice | Release page lacks unsigned/trust guidance or curated content; notes renderer test fails |
| No secrets/certificates in repo, logs, artifacts, or upstream PRs | Echoing secrets; baking fork URLs/secret names into upstream files; persisting keychain | Credential leak; upstream PR CI requires fork secrets; audit/workflow check fails |
| Existing engine/UI/package checks stay green and block merge/release | Removing/skipping a check; making new tests non-blocking; network-dependent tests | CI passes with broken Golden/Rust/package/offline checks; review catches |
| C ABI header and exports remain in parity; FFI never unwinds/crashes on invalid inputs | Header drift; missing `catch_unwind`; invalid `KkBytes` free/double free | C harness compile/link fails; Rust ABI smoke test panics/aborts or ASan reports; release gate fails |
| All user-controlled byte-index string slices are boundary-safe | New byte slicing assumptions; sync overwrites fixes | Unicode regression tests panic/fail; post-sync verifier/slice audit fails |
| License/notices present and accurate in bundles/pkg/dmg; MIT preserved | Removing files from package/DMG; adding incompatible dependency without notice | Artifact audit fails; release gate fails |
| Shared engine fixes/tests survive KeyKeyWin sync; upstream PR stays fork-agnostic | Sync script overwrites fixes; upstream branch contains fork channel/secret wiring | Post-sync verifier fails; upstream PR diff contains `HarryW00`/fork secrets; review blocks |

---

## 7. Technical Trade-offs

| Decision | Rejected Alternatives | Lock-in Effect on Implementation |
|---|---|---|
| Update channel via checked-in `Tools/release-channel.conf` → build-time generated Swift constants (`owner`, `repo`, version) compiled only into Preferences/tests | Runtime user-selectable channel; Info.plist keys read at runtime; hardcoding per-repo constants in `Localization.swift` | No runtime override surface; fork keeps a fork-only config change; upstream PR default stays `keithligh/KeyKeyMac`; build script/generator must validate config and fail missing/malformed; tests compile generated file |
| Strict `SHA256SUMS.txt` grammar (UTF-8 without BOM, LF lines, exact two-space `<64hex>  <filename>`, no duplicates/empty lines) | Lenient parser accepting `*`/CR/BOM/duplicates/first-match | Our CI `shasum -a 256` output matches strict grammar; user-supplied malformed manifests rejected with typed error; parser unit tests become contract |
| Defense-in-depth unsigned trust: strict manifest + owner/repo/tag validation + API digest equality when present + visible digest; documented future detached-signature hook; no project key now | Project-held Ed25519/minisign key now; relying on Apple notarization now | No key custody/rotation work now; same-channel limit documented; future hook is an extension point (`KeyKeyIntegrityVerifier`/documented no-op stage) without changing current UI/status contract |
| Explicit `Open Installer` action after verified state; no auto-open | Current immediate `NSWorkspace.open`; modal confirmation | Extra UI button/state and cleanup tests; `verifiedReady` carries URL+assetName+SHA; `PreferencesStore` no longer calls `NSWorkspace.open` automatically |
| Split updater into `UpdateModels.swift`/`UpdateChecker.swift`/`UpdateStrings.swift` + `UpdateCoordinator` slice, keep `PreferencesStore` as ObservableObject facade | Keep all in 205-line `UpdateChecker.swift` and 1,281-line `PreferencesStore` | Slightly more files compiled into `PREFS_SRCS`/Golden tests; pure parser/validator functions become directly unit-testable; `PreferencesStore` remains public state owner for minimal UI churn |
| Two-layer C ABI tests (Rust integration calling `extern "C"` + small C harness) with shared runner script | Rust-only tests; Swift-only tests; C-only harness | Adds `EngineRust/tests/ffi_abi_smoke.rs`, `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh`; C harness needs `-lsqlite3 -framework CoreFoundation`; catches header/export drift and malformed-input behavior |
| Hardened FFI buffer ownership via `LiveBufferRegistry` keyed by `(ptr,len,cap)` in `ffi.rs` to ignore invalid/duplicate structural frees | Leave `kk_bytes_free` trusting caller struct; change ABI `KkBytes` layout | Zero external crates; one process-wide `Mutex`/set on FFI allocations; immediate double-free/invalid-struct becomes safe no-op; `ffi.rs` sync guard must preserve registry if not upstreamed; tests cover invalid/free/double-free cases; ABA pointer reuse caveat documented in code comment/tests |
| Blocking PR ASan job on pinned nightly + `rust-src` covering Rust tests + C harness; optional scheduled TSan/Swift-Clang sanitizers in separate workflow | Stable-only tests without sanitizers; nightly-only non-blocking all-sanitizer job; Swift sanitizers on every PR | Pins nightly date/env file, requires rust-src install, adds separate ASan job/target dir; scheduled workflow handles slower/riskier sanitizers; implementation must verify toolchain/C link first |
| Targeted byte-slice audit + local boundary-safe operations/regression tests; no new shared Rust module | New `utf8_boundary.rs` module (would need `lib.rs` sync guard/upstream); ignoring audit because exact site unknown | Fixes concentrated around existing call sites using `is_char_boundary`/`get`/`strip_prefix`; tests in existing module test blocks + new integration tests; sync guards protect changed files |
| Curated `ReleaseNotes.md` + `Tools/release/render-release-notes.py` (prepend generated signing-status notice, optional compare footer), publish via `gh --notes-file` / `edit --notes-file` | `gh --generate-notes` alone; prepend notice via `--notes` with auto notes (loses curated content) | Release job depends on note renderer and current ReleaseNotes; note renderer unit tests cover unsigned/signed/empty/footer; `ReleaseNotes.md` becomes required release checklist item |
| All-or-nothing signed-mode env validation with shared `Tools/release/verify-signed-artifacts.sh` (both pkg & dmg) and stub-tool tests | Inline checks in build script; allowing partial env and ad-hoc fallback; pkg-only notarization | Build fails fast on partial env; helper script unit-testable with fake PATH tools; real signed path only runs when credentials supplied; CI fork workflow owns secret import, upstream workflow generic helper no-ops |
| Canonical version from `EngineRust/Cargo.toml`, `Tools/build-macos.sh` derives it, `Tools/check-version-consistency.py` validates all listed files | Multiple hardcoded version constants; one generated version file only | Build/Swift/docs/tests must be updated together; sync script version bump must keep consistency or check fails; removes current drift between Cargo/build script/Localization/README/ReleaseNotes |
| Lightweight Python allowlist audit (`Tools/audit-privacy-license.py`) for source + artifacts + upstream split mode; no third-party scanner | Shell grep-only audit; full SBOM/license scanner | Python stdlib only; allowlist is explicit/reviewable; strips comments to avoid doc URL false positives; new URLs/dependencies require allowlist/notice update; audit runs in build/CI and artifact job |
| Sync guards split into `Tools/sync-guards.py` + `Tools/verify-sync-guards.py` invoked by existing sync script; keep existing inline guards | Rewrite sync script; rely only on upstreaming | Existing guard behavior preserved; new required fixes/tests have idempotent patterns + post-sync verifier; sync failure exits nonzero with action required; full extraction of 503-line script deferred |

---

## 8. Design-Time Refactoring

Code health findings identified during the architecture survey, classified by module boundary scope (T1 single file/function, T2 cross-file within module, T3 cross-module).

| Finding | Affected Module | Tier (T1/T2/T3) | Disposition (Refactored / Scheduled / Deferred) | Test Evidence |
|---|---|---|---|---|
| `UpdateChecker.swift` (205 lines) mixes transport/redirect policy, metadata parsing, manifest parsing, URL policy, crypto, staging, and status modeling | `update-verifier` / `update-ui` | T2 | **Refactored** during updater-hardening: split pure parser/validator/models into `UpdateModels.swift`, transport/checker flow in `UpdateChecker.swift`, localized strings in `UpdateStrings.swift` | New `KeyKeyUpdaterTests` pure-function tests + existing S12 test updated; `swiftc` compile in `build-macos.sh` |
| `GitHubRedirectGuard.hopCount` accumulates across both `SHA256SUMS.txt` and installer requests in one session (`UpdateChecker.swift:17-44`), so 5-hop budget is shared incorrectly | `update-verifier` | T1 | **Refactored**: per-task hop counter map/reset per request; test multi-request redirect chains | Updater mock-transport test for per-transfer hop cap and off-host redirect rejection |
| `KeyKeyUpdateStatus` carries a bag of strings/URLs (`updateAvailable(latest, releaseURL, pkgURL, sumsURL, assetName)`) and failures are raw `String`, making localized failure classes impossible (`UpdateChecker.swift:4-14`, `PreferencesTabsExtra.swift:676-696`) | `update-verifier` / `update-ui` | T2 | **Refactored** into typed `KeyKeyReleaseCandidate`/`KeyKeyReleaseAsset`/`KeyKeyUpdateFailure` with localized mapping; status enum updated across Store/Tabs/tests | Updater UI state tests for all failure classes in 3 locales; compile/test golden suite |
| `PreferencesStore` is a 1,281-line `@MainActor` God object containing updater task/state plus 9 tabs; adding explicit Open Installer/cleanup directly would worsen cohesion | `update-ui` | T2 (full decomposition T3) | **Scheduled (T2 partial)**: extract updater task/status/staging coordinator into `UpdateCoordinator.swift` used by Store; full `PreferencesStore` decomposition **Deferred** with rationale (outside hardening scope, high regression risk in SwiftUI bindings) | Updater UI/coordinator tests + existing S14/S13 SwiftUI view tests; compiler/state checks |
| `KeyKeyMacTests.swift` is a single 6,071-line `runAllTests` function (`MacOS/Tests/KeyKeyMacTests.swift:132-6061`); adding updater/ABI/audit tests would bloat it further | `existing-qa-gate` | T2 | **Scheduled (T2 partial)**: add standalone `MacOS/Tests/KeyKeyUpdaterTests.swift` compiled alongside and invoked once from `runAllTests`; full test-file split **Deferred** (large mechanical diff, not required for hardening) | `build-macos.sh` compiles/runs both test files; new test functions execute via `expect` |
| Hardcoded version duplicated across `EngineRust/Cargo.toml`, `Tools/build-macos.sh:6`, `MacOS/Shared/Localization.swift:6`, `MacOS/IME/Info.plist`, `MacOS/Preferences/Info.plist`, `Packaging/macOS/Distribution.xml`, Welcome HTML, READMEs, `ReleaseNotes.md`, and tests (`KeyKeyMacTests.swift:1801`) | `release-build-pipeline` / `release-docs` | T3 | **Refactored/Scheduled**: canonical `Cargo.toml` version; `build-macos.sh` derives it; new `Tools/check-version-consistency.py` validates all release files; extend `sync-from-keykeywin.sh` version list to keep `ReleaseNotes.md` aligned or fail visibly | `check-version-consistency.py` mismatch fixture tests + build/CI version gate; existing test `KeyKeyLocalization.appVersion` updated by sync script |
| `Tools/build-macos.sh` (343 lines) mixes test/build/icon/sign/package/audit; adding signing verification, notes rendering, C harness, and privacy audit inline would make it fragile | `release-build-pipeline` | T2 | **Scheduled**: extract `Tools/release/verify-signed-artifacts.sh`, `Tools/release/render-release-notes.py`, `Tools/tests/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `Tools/audit-privacy-license.py`; build script orchestrates and preserves `set -euo pipefail` | Stub-tool release pipeline tests + CI build/audit jobs + local command docs |
| `KeyKeyLocalization` in `MacOS/Shared/Localization.swift:6-11` hardcodes version and upstream GitHub URLs used by Preferences; `githubRepoURL` appears unused in production code; shared file forces IME to compile preferences-owned channel constants | `update-channel-config` / `offline-firewall` | T2 | **Refactored**: remove hardcoded `githubReleasesApiURL`/`githubReleasesPageURL` from Shared (replace with generated `KeyKeyBuildConfig` in Preferences/tests); use `githubRepoURL` for trust link or remove dead constant; ensure IME/SwiftPM shared target stays channel-free | Privacy source audit (no GitHub/network URLs in Shared/IME) + `swift build` + updater/About tests |
| `KeyKeyPlistStore.writeDataAtomic` always creates new files with mode 0644 (`PlistStore.swift:353`); updater staging requires restrictive 0600 permissions | `update-verifier` / existing persistence | T1 | **Refactored**: add optional `newFileMode: mode_t? = nil` parameter defaulting to current behavior; updater passes 0600; existing callers/tests unchanged | Swift test asserting staging file mode `0600` and existing atomic persistence/private-mode tests remain green |
| `kk_bytes_free` trusts caller-supplied `KkBytes` struct (`ffi.rs:34-47,158-171`); immediate double-free or caller-owned pointer can crash/UB; C ABI boundary has no dedicated tests | `c-abi-tests` / `engine-ffi-boundary` | T2 | **Scheduled**: add `LiveBufferRegistry` (process-wide mutex + set of `(ptr,len,cap)` registered in `KkBytes::from_vec`, removed in `kk_bytes_free` before drop outside lock); keep `catch_unwind`; add Rust integration + C harness tests (invalid/null/zero/len>cap/immediate double-free). Document residual ABA caveat (no ABI layout change) | `EngineRust/tests/ffi_abi_smoke.rs` + C harness normal/ASan; existing 114 Rust tests + Golden wire tests green |
| Byte-index string slicing assumptions spread across `plist.rs`, `pinyin.rs`, `cantonese.rs`, `engine.rs`, `macos_ffi.rs`/`win_ffi.rs`, plus Swift `FloatingInputBufferPanel`/`CinHelper`/`PlistStore` | `text-boundary-audit` | T2 | **Scheduled**: targeted audit of every user-controlled byte-index slice; replace direct indexing with `get`/`is_char_boundary`/`strip_prefix`/`char_indices`; add failing-first Unicode regression tests (CJK, HKSCS Plane-2 `𨋢`, emoji surrogate pairs, combining marks, mixed scripts, odd paths) | Rust tests per audited site + Swift boundary tests + existing Golden suite; scan verifier/guard tests |
| `Tools/sync-from-keykeywin.sh` (503 lines) embeds ad-hoc Python guard patches and only warns on some drift; no post-sync verification for new boundary fixes/tests | `upstream-sync-guard` | T2 | **Scheduled (partial)**: keep existing inline guards and FFI header parity; add `Tools/sync-guards.py` with idempotent boundary-fix/test guards and `Tools/verify-sync-guards.py` called after sync; full script extraction **Deferred** with rationale | Guard fixture tests (upstream-like tree missing fix/test fails; guarded tree passes) + `sync-from-keykeywin.sh --dry-run` smoke if network/remotes available |
| Existing Swift source audit hardcodes four writer files (`KeyKeyMacTests.swift:5001-5017`); new updater Swift files would not be audited if they ever write files directly | `existing-qa-gate` / `privacy-license-audit` | T1 | **Refactored/Scheduled**: update source audit to scan `MacOS/Preferences/*.swift` + `MacOS/Shared/*.swift` rather than fixed list; new updater files must use `KeyKeyPlistStore.writeDataAtomic` and privacy audit scans them | Existing S13s source audit test updated; audit script source checks |
| `KeyKeyMacTests.swift` source audit list and README test counts are stale (README says 107 Rust tests; actual 114) | `release-docs` / `existing-qa-gate` | T1 | **Refactored**: update docs/test counts and assertions as part of QA/docs changes; no behavioral change | Docs consistency check + existing test assertions; CI green |

---

## 9. References

- **Designed code file paths**:
  - Updater: `MacOS/Preferences/UpdateChecker.swift`, `MacOS/Preferences/UpdateModels.swift` (new), `MacOS/Preferences/UpdateStrings.swift` (new), `MacOS/Preferences/UpdateCoordinator.swift` (new), `MacOS/Preferences/PreferencesStore.swift`, `MacOS/Preferences/PreferencesTabsExtra.swift`, `MacOS/Shared/Localization.swift`, `MacOS/Shared/PlistStore.swift`, `MacOS/Shared/KeyKeyWireDecoder.swift`.
  - Build/release/config: `Tools/build-macos.sh`, `Tools/generate-release-config.py` (new), `Tools/release-channel.conf` (new), `Tools/release/verify-signed-artifacts.sh` (new), `Tools/release/render-release-notes.py` (new), `Tools/check-version-consistency.py` (new), `.github/workflows/ci-release.yml`, `.github/workflows/ci-release-fork.yml` (new fork-only wiring, if split), `.github/workflows/ci-sanitizers.yml` (new), `EngineRust/Cargo.toml`, `MacOS/IME/Info.plist`, `MacOS/Preferences/Info.plist`, `Packaging/macOS/Distribution.xml`, `Packaging/macOS/Resources/*/Welcome.html`, `Packaging/macOS/Resources/*/Conclusion.html`.
  - Engine/ABI: `EngineRust/src/ffi.rs`, `EngineRust/src/macos_ffi.rs`, `EngineRust/src/win_ffi.rs`, `EngineRust/src/plist.rs`, `EngineRust/src/pinyin.rs`, `EngineRust/src/cantonese.rs`, `EngineRust/src/engine.rs`, `EngineRust/src/cin.rs`, `EngineRust/src/klm.rs`, `include/keykey_engine_ffi.h`, `EngineRust/tests/ffi_abi_smoke.rs` (new), `Tools/tests/kk_abi_smoke.c` (new), `Tools/run-c-abi-tests.sh` (new), `Tools/run-sanitizer-tests.sh` (new), `Tools/ci-toolchains.env` (new).
  - Guardrails/audit/tests: `Tools/audit-privacy-license.py` (new), `Tools/sync-from-keykeywin.sh`, `Tools/sync-guards.py` (new), `Tools/verify-sync-guards.py` (new), `Tools/BuildDatabase.py`, `MacOS/Tests/KeyKeyMacTests.swift`, `MacOS/Tests/KeyKeyUpdaterTests.swift` (new), `Tools/tests/test_release_pipeline.sh` (new), `Tools/tests/test_audit_privacy_license.py` (new), `Tools/tests/test_sync_guards.py` (new).
  - Docs/trust: `README.md`, `README.en.md`, `ReleaseNotes.md`, `LICENSE.txt`, `THIRD_PARTY_NOTICES.md`, `Packaging/macOS/Resources/*/Welcome.html`.
- **Project context files**:
  - `docs/SYSTEM_KNOWLEDGE.md` — macOS InputMethodKit/packaging/sync/FFI invariants (especially sections 9–10).
  - `docs/plans/2026-12-31/keykeymac-hardening/PROPOSAL.md` — owner-confirmed scope, constraints, success criteria.
  - All four `SPEC.md` files listed under **Source SPEC**.
  - `docs/plans/2026-12-31/keykeymac-hardening/CHECKLIST.md` — verification strategy and behavior-to-test mapping.
  - `docs/plans/2026-12-31/keykeymac-hardening/ARCHITECTURE_DIFF.md` and `architecture_diff/` overlay — C4 architecture diff generated with `apltk architecture`.
  - `docs/plans/2026-12-31/keykeymac-hardening/references/` — external method/API reference notes.
- **External research sources**:
  - GitHub REST releases/assets/rate limits: https://docs.github.com/en/rest/releases/releases · https://docs.github.com/en/rest/releases/assets · https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
  - Apple notarization/stapling: https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution · https://developer.apple.com/documentation/security/customizing-the-notarization-workflow
  - Apple Gatekeeper guidance: https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac
  - Rust sanitizers: https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
  - Rust FFI/unwinding: https://doc.rust-lang.org/nomicon/ffi.html
  - GitHub CLI release: https://cli.github.com/manual/gh_release_create
  - GitHub Actions secrets: https://docs.github.com/en/actions/security-guides/using-secrets-in-github-actions
  - GitHub-hosted runner labels: https://github.com/actions/runner-images
  - MIT license: https://opensource.org/license/mit
