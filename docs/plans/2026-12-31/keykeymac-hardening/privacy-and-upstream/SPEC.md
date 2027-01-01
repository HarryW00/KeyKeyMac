# Spec: Privacy, License, and Fork/Upstream Guardrails

- **Date**: 2026-12-31
- **Feature**: Privacy, License, and Fork/Upstream Contribution Guardrails
- **Batch**: keykeymac-hardening (group 4 of 4)

## Goal
Keep KeyKeyMac's privacy-first, offline, MIT-licensed, fully local design intact while hardening changes are made on the `HarryW00/KeyKeyMac` fork and offered upstream to `keithligh/KeyKeyMac`, ensuring shared-engine fixes survive upstream syncs and fork-only release behavior does not leak into upstream contributions.

## Scope

### In Scope
- Preserving the zero-network/zero-telemetry IME behavior, user-initiated-only updater networking, and local-only English-to-Cantonese dictionary/corpus design across all hardening work.
- Preserving MIT licensing, third-party notice integrity, and license/notice inclusion in app bundles, packages, and disk images.
- Fork/upstream contribution boundaries: the upstream PR set contains repository-agnostic safety work only (string-slicing fix, C ABI smoke tests, sanitizer/QA CI, generic signing/verification helpers that no-op without credentials); fork release-channel configuration, fork signing-secret wiring, fork release notes/unsigned notice, and fork-specific documentation remain fork-only or parameterized.
- Upstreaming shared `EngineRust` fixes to `keithligh/KeyKeyWin` when repository-agnostic; until then, adding idempotent `Tools/sync-from-keykeywin.sh` guards/tests so shared fixes survive a KeyKeyWin sync, and keeping existing guards intact.
- Lightweight allowlist-based privacy/license audit: verify the IME compile-unit list contains no updater/network source file and keep the `nm -u` offline firewall check; scan IME/`KeyKeyShared` sources for networking APIs and non-documentation URLs, allowing only known GitHub release/API URLs in Preferences updater code; verify license/notices presence in both app bundles and DMG artifacts.
- Documenting the fork/upstream workflow enough that a contributor can reproduce checks and prepare an upstream pull request to `keithligh/KeyKeyMac`.

### Out of Scope
- Changing the license away from MIT or adding paid/closed components.
- Adding any cloud/network feature, telemetry, remote dictionary, or server-side candidate service.
- Replacing the upstream project, renaming the app, or managing GitHub organization settings outside the fork's repository rights.
- Rewriting `Tools/sync-from-keykeywin.sh` into a new sync architecture; only guardrail-preserving changes are in scope.
- Building a full SBOM or third-party license-scanning toolchain; the lightweight allowlist audit in scope is sufficient.
- Guaranteeing upstream maintainer acceptance; the business outcome is upstream-ready contributions plus at least one submitted PR with review/merge/positive response as a process success criterion.

## Functional Behaviors (BDD)

### Requirement 1: Offline IME firewall and user-initiated-only networking remain enforced
**GIVEN** any hardening change to updater, engine, Swift shared code, build scripts, or CI
**WHEN** the release build and verification pipeline runs
**THEN** the IME binary `KeyKey.app/Contents/MacOS/KeyKey` still links zero networking symbols (`nm -u` finds no `URLSession` or `CFNetwork`), no network framework or network-capable source file is added to the IME target, and `KeyKeyPreferences.app` performs network access only after an explicit user click on Check for Updates or Download & Verify
**AND** there are zero startup/background/periodic requests, zero telemetry or analytics, zero crash/remote logging, and all typing, candidate generation, and English-to-Cantonese dictionary lookup remain fully local with no cloud fallback

**Uncertainty Level**: Known

### Requirement 2: Local dictionary, user data, and privacy statements stay consistent
**GIVEN** a user runs KeyKeyMac offline or inspects documented privacy claims
**WHEN** the app initializes, types, imports custom tables, checks updates, or reads README/installer text
**THEN** the bundled lexicon/databases and local user data under `~/Library/Application Support/KeyKey` provide all typing and translation functionality without network access, the only outbound network capability is the manually triggered updater in `KeyKeyPreferences.app`, and README/release/installer privacy statements match the verified behavior (no over-claiming or stale claims about networking)

**Uncertainty Level**: Known

### Requirement 3: MIT license and third-party notices remain intact in repository and artifacts
**GIVEN** the repository and any packaged release
**WHEN** license and distribution artifacts are inspected
**THEN** the project remains MIT-licensed, `LICENSE.txt` and `THIRD_PARTY_NOTICES.md` remain present and accurate for all bundled datasets/tools/dependencies, both app bundles and the `.pkg`/`.dmg` artifacts include the license and notices, the Preferences license/notices view still displays them, and no new dependency, corpus, script, or tool with an incompatible license is introduced without updating notices and passing build/CI checks

**Uncertainty Level**: Known

### Requirement 4: Fork/upstream boundary and upstream-sync protections are preserved
**GIVEN** work is performed on `HarryW00/KeyKeyMac` and shared engine files are periodically synced by `Tools/sync-from-keykeywin.sh` from `keithligh/KeyKeyWin`
**WHEN** shared engine fixes, ABI/sanitizer tests, C ABI headers, or build/packaging guards are modified and later synced
**THEN** the upstream PR set contains repository-agnostic safety work only — the string-slicing fix with regression tests, C ABI smoke tests, sanitizer/QA CI checks, and generic signing/verification helpers that no-op without credentials — while fork release-channel configuration, fork signing-secret wiring, fork release notes/unsigned notice, and fork-specific documentation remain fork-only or parameterized
**AND** repository-agnostic shared `EngineRust` fixes are also offered upstream to `keithligh/KeyKeyWin` when applicable, and until they land (or when a fix is macOS-specific) idempotent guards/tests in `Tools/sync-from-keykeywin.sh` and its audit hooks preserve the string-slicing fix, C ABI/regression tests, and existing macOS-specific guards so a sync never silently drops them
**AND** any upstream pull request branch contains a clean, reviewable diff free of fork-only URLs/secrets/assumptions and passes CI without fork secrets or live corpus access

**Uncertainty Level**: Known

### Requirement 5: Automated allowlist-based privacy and license audit runs in CI
**GIVEN** repository source files, build scripts, and packaged artifacts
**WHEN** the privacy/license audit runs in CI and locally
**THEN** it verifies the IME compile-unit list contains no updater or network source file and retains the existing `nm -u` offline firewall check, scans IME and `KeyKeyShared` sources for networking APIs/frameworks and non-documentation URLs, and allows only the known GitHub release/API URLs in the Preferences updater code
**AND** it verifies `LICENSE.txt` and `THIRD_PARTY_NOTICES.md` are present in both app bundles and in the `.pkg`/`.dmg` artifacts, and any violation exits non-zero with the offending file/symbol/artifact named so the build or CI check blocks

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: repository secrets and fork admin rights are not embedded in source or upstream PRs; fork-only release/channel credentials or variables never become required for upstream CI or local unsigned builds; only explicit user action in Preferences triggers network; IME target cannot gain network capability through shared files (`MacOS/Shared`) or added frameworks.
- **Data boundaries**: bundled lexicon/KLM/SQLite/custom `.cin`/custom phrase/English translation data remain local and readable offline; user data under `~/Library/Application Support/KeyKey` is preserved by installer/updater/uninstaller paths; license and notice files must be included in both app bundles and DMG regardless of packaging options; new data files must have documented license/provenance and size caps; host-path hygiene (`/Users/` in Mach-O) remains clean.
- **External dependency anomalies**: `Tools/sync-from-keykeywin.sh` cannot reach or fetch `keithligh/KeyKeyWin`, upstream changes rename/move files, upstream license/notice changes appear, or GitHub release/corpus sources are unavailable; sync failure must leave the working tree clean or clearly recoverable and must not corrupt local fork guards; offline `--from-source-only` build must continue to work without network access; upstream CI may not have fork secrets and must still run full unsigned checks.
- **Abuse and invalid state transitions**: accidentally adding `URLSession`/`CFNetwork` or a networking dependency to the IME or `KeyKeyShared`; adding telemetry, remote logging, or cloud dictionary fallback behind a flag; adding a non-allowlisted URL/API or new network framework not caught by the audit; removing license/notice files from artifacts or dropping attribution for a corpus; running sync with `--force` over uncommitted work or having a sync overwrite the string-boundary fix/ABI tests/macOS guards; accidentally including fork URLs, fork-only secrets, or fork-only update-channel assumptions in an upstream PR; force-pushing or rewriting upstream main/tags; license laundering by relicensing upstream-derived engine code.
- **Failure handling**: offline firewall, path-hygiene, license/notice, privacy-allowlist, or sync-guard checks must fail the build/CI loudly with the offending file/symbol/artifact named; a legitimate new URL or dependency requires an explicit, reviewable allowlist/notice update rather than bypassing the audit; sync script must continue enforcing clean-tree protection and preserve guarded patches, failing visibly when a guard cannot be applied; upstream PRs must remain buildable and testable by upstream maintainers with documented unsigned commands; privacy/license statements must be updated whenever behavior or bundled data changes.

## Clarification Questions

None open. All previously raised questions were reviewed by the owner and accepted on 2026-12-31; the accepted decisions are recorded here for traceability and folded into Scope, BDD and Error cases above.

### Resolved: Upstream Contribution Split Between Shared Hardening and Fork-Only Release Work
- **Owner-Accepted Decision**: The upstream PR set contains repository-agnostic safety work only (string-slicing fix with regression tests, C ABI smoke tests, sanitizer/QA CI checks, generic signing/verification helpers that no-op without credentials); fork release-channel configuration, fork signing-secret wiring, fork release notes/unsigned notice, and fork-specific documentation remain fork-only or parameterized so upstream keeps `keithligh/KeyKeyMac`.
- **Status**: Resolved — folded into Scope (In/Out of Scope), Requirement 4, and Error/Edge abuse/failure handling; no open question.

### Resolved: Should Shared Engine Fixes Also Be Offered to `keithligh/KeyKeyWin`?
- **Owner-Accepted Decision**: Yes — upstream repository-agnostic shared `EngineRust` fixes to `keithligh/KeyKeyWin` when applicable; until then, add idempotent `Tools/sync-from-keykeywin.sh` guards/tests so the string-slicing fix, C ABI/regression tests, and existing macOS-specific guards survive KeyKeyWin sync.
- **Status**: Resolved — folded into Scope, Requirement 4, and Error/Edge external dependency/failure handling; no open question.

### Resolved: Strictness of the Automated Privacy/License Audit
- **Owner-Accepted Decision**: Add a lightweight allowlist-based audit that verifies the IME compile-unit list contains no updater/network source file and keeps the `nm -u` firewall check; scans IME/`KeyKeyShared` sources for networking APIs/frameworks and non-documentation URLs while allowing only known GitHub release/API URLs in Preferences updater code; and verifies license/notices presence in both app bundles and DMG artifacts. Full SBOM/license-scanner tooling is out of scope.
- **Status**: Resolved — folded into Scope, Requirement 5, and Error/Edge data boundaries and failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `Tools/build-macos.sh` — `SHARED_SRCS`/`IME_SRCS`/`PREFS_SRCS` separation (lines 74-100), offline IME firewall `nm -u` check (lines 193-198), `/Users/` binary path-hygiene check (lines 201-204), bundle/DMG inclusion of `LICENSE.txt` and `THIRD_PARTY_NOTICES.md` (lines 166-173, 290, 317), package/checksum verification (lines 255-341).
  - `MacOS/Preferences/UpdateChecker.swift` — the only updater networking code, `URLSessionConfiguration.ephemeral`, GitHub host allowlist, user-triggered updater comments and flows.
  - `MacOS/Preferences/PreferencesStore.swift` and `MacOS/Preferences/PreferencesTabsExtra.swift` — explicit update button triggers, absence of startup/background checks, license/notices display.
  - `MacOS/Shared/Localization.swift` — hardcoded upstream GitHub URLs and version; candidate fork-vs-upstream separation point.
  - `Package.swift` — `KeyKeyShared` system library/linker settings; must remain free of networking frameworks.
  - `LICENSE.txt`, `THIRD_PARTY_NOTICES.md` — MIT license and 27-dataset/upstream attribution record.
  - `Tools/sync-from-keykeywin.sh` — 503-line one-way sync from `keithligh/KeyKeyWin`; existing idempotent guards preserve `macos_ffi.rs` (lines 158-201), `lib.rs` module cfg (lines 225-242), `klm.rs` Windows-only test guard (lines 248-281), `engine.rs` font/cursor-follow guards (lines 286-315), and `user_db.rs` immutable-read/storage-stamp guards (lines 320-369); dirty-tree protection and test/audit hooks remain.
  - `docs/SYSTEM_KNOWLEDGE.md` — sections 9–10 documenting `EngineRust` sync guards and macOS FFI invariants.
  - `README.md`, `README.en.md` — privacy/offline/license claims and fork/upstream references (`keithligh/KeyKeyMac` links).
- **CodeGraph exploration findings**:
  - 49 indexed files include 18 Rust, 27 Swift, 1 Python, 1 C header and 1 workflow; CodeGraph shows the only `URLSession` symbols live under `MacOS/Preferences/UpdateChecker.swift` while the IME controller (`MacOS/IME/KeyKeyInputController.swift`) is documented and structured as offline-only.
  - `Tools/sync-from-keykeywin.sh` and build/packaging scripts are shell files not represented as symbol nodes in CodeGraph, so their contracts are verified by direct file inspection and `MacOS/Tests/KeyKeyMacTests.swift` source audits (e.g., Swift atomic-write source audit and offline/packaging assertions).
- **Official docs**:
  - MIT License text: https://opensource.org/license/mit
  - Apple privacy/security and notarization guidance: https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
  - GitHub fork and pull request workflow: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests
- **Related project context files**:
  - `docs/plans/2026-12-31/keykeymac-hardening/PROPOSAL.md` — hard constraints on privacy, license, fork/upstream workflow and success criteria.
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md` — this spec; owner-accepted clarifications are folded into Scope, BDD and Error cases on 2026-12-31.
  - `docs/SYSTEM_KNOWLEDGE.md`, `docs/SYSTEM_KNOWLEDGE_ARCHIVE.md` — platform and sync guardrails that must be preserved.
  - `MacOS/Tests/KeyKeyMacTests.swift` — existing source audits and artifact/packaging assertions.
