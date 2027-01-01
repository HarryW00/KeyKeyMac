# Review Report

- **Spec**: keykeymac-hardening (batch: updater-hardening, release-trust, qa-foundation, privacy-and-upstream)
- **Date**: 2026-01-01
- **Reviewer**: pi (coding agent)
- **Verdict**: Needs Work

---

## Verdict

**Needs Work**

---

## Requirement Status Summary

| Requirement | Status | Evidence Location | Open Findings |
|---|---|---|---|
| Updater Req 1 (strict checksum manifest) | ✅ Complete | `MacOS/Preferences/UpdateModels.swift` L287-L380 | 0 |
| Updater Req 2 (release metadata & asset provenance) | ✅ Complete | `MacOS/Preferences/UpdateModels.swift` L145-L288, `MacOS/Preferences/UpdateChecker.swift` L146-L320 | 1 / P2-001 |
| Updater Req 3 (verified staging & fail-closed download) | ⚠️ Partial | `MacOS/Preferences/UpdateChecker.swift` L322-L500, `MacOS/Preferences/UpdateCoordinator.swift` L44-L85 | 1 / P1-004 |
| Updater Req 4 (localized results & failure guidance) | ⚠️ Partial | `MacOS/Preferences/UpdateStrings.swift`, `MacOS/Preferences/PreferencesTabsExtra.swift` L598-L735 | 1 / P1-004 |
| Updater Req 5 (build-time channel provenance) | ✅ Complete | `Tools/generate-release-config.py`, `Tools/release-channel.conf`, `MacOS/Preferences/UpdateModels.swift` L130-L288 | 0 |
| Release-trust Req 1 (unsigned default + fail-closed signed build) | ⚠️ Partial | `Tools/build-macos.sh` L40-L63, L222-L234, L396-L470, `Tools/release/verify-signed-artifacts.sh` | 1 / P1-003 |
| Release-trust Req 2 (CI secret gating, verify before publish) | ⚠️ Partial | `.github/workflows/ci-release.yml`, `.github/workflows/ci-release-fork.yml`, `Tools/tests/test_ci_workflows.py` | 4 / P1-002, P1-003, P1-005, P2-002, P2-003 |
| Release-trust Req 3 (honest unsigned release materials) | ✅ Complete | `ReleaseNotes.md`, `Tools/release/render-release-notes.py`, `Packaging/macOS/Resources/*/Welcome.html` | 0 |
| Release-trust Req 4 (verification/Gatekeeper/source instructions) | ✅ Complete | `README.md` L104-L145, L286-L325, `README.en.md` L104-L145, L286-L328 | 0 |
| Release-trust Req 5 (trust model & signed enablement docs) | ✅ Complete | `README.md` L264-L280, `README.en.md` L264-L280 | 0 |
| QA Req 1 (two-layer C ABI smoke tests) | ✅ Complete | `EngineRust/tests/ffi_abi_smoke.rs`, `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh`, `EngineRust/src/ffi.rs` L27-L85, L195-L215 | 0 |
| QA Req 2 (blocking ASan job + scheduled sanitizers) | ✅ Complete | `.github/workflows/ci-release.yml` L71-L87, `.github/workflows/ci-sanitizers.yml`, `Tools/run-sanitizer-tests.sh`, `Tools/ci-toolchains.env` | 0 |
| QA Req 3 (string-boundary fixes & Unicode tests) | ⚠️ Partial | `EngineRust/src/{ffi,pinyin,cantonese,plist,engine,cin,macos_ffi,klm,user_db}.rs`, `EngineRust/tests/text_boundary_unicode.rs`, `MacOS/IME/FloatingInputBufferPanel.swift` L29-L31, `MacOS/Tests/KeyKeyMacTests.swift` L132-L140 | 1 / P1-001 |
| QA Req 4 (existing checks green, blocking, reproducible) | ⚠️ Partial | `Tools/build-macos.sh`, `.github/workflows/ci-release.yml` L17-L68, `Tools/tests/`, `Tools/verify-sync-guards.py` | 1 / P1-002 |
| Privacy Req 1 (offline IME firewall + user-initiated networking) | ✅ Complete | `Tools/audit-privacy-license.py` L585-L745, `Tools/build-macos.sh` L236-L242, `MacOS/Preferences/UpdateChecker.swift` | 0 |
| Privacy Req 2 (local data & privacy statements consistent) | ✅ Complete | `README.md` L141, L252-L268, `README.en.md` L141, L252-L268 | 0 |
| Privacy Req 3 (MIT license & notices in repo/artifacts) | ✅ Complete | `LICENSE.txt`, `THIRD_PARTY_NOTICES.md`, `Tools/audit-privacy-license.py` L761-L980, `MacOS/Preferences/PreferencesTabsExtra.swift` L640-L689 | 0 |
| Privacy Req 4 (fork/upstream boundary & upstream-sync protections) | ⚠️ Partial | `Tools/sync-guards.py`, `Tools/verify-sync-guards.py`, `Tools/sync-from-keykeywin.sh`, `Tools/audit-privacy-license.py` L982-L1045 | 3 / P1-002, P2-004 |
| Privacy Req 5 (automated allowlist privacy/license audit in CI) | ✅ Complete | `Tools/audit-privacy-license.py` L1046-L1132, `.github/workflows/ci-release.yml` L89-L101, `Tools/build-macos.sh` L69, L471-L473 | 1 / P3-004 |

---

## Findings

### P0 — Requirement Blocked

None.

### P1 — Requirement Defect

| # | Description | Impact | File | Line | Dimension | Requirement |
|---|---|---|---|---|---|---|
| P1-001 | Swift UI boundary hardening and Swift boundary regression tests from the audit plan are absent: cursor prefix computation still clamps an arbitrary UTF-16 offset without checking surrogate-pair or composed-character boundaries, and no Swift boundary test suite (e.g. `runUnicodeBoundaryTests`) is present or invoked from `runAllTests`. | User-controlled emoji/surrogate-pair/HKSCS/combining-mark text can be split mid-scalar or mid-composed-sequence in the floating input buffer, and a sync-relevant Swift boundary contract is untested; QA Req 3's UI boundary clause and `Q-STR-02` are not satisfied. | `MacOS/IME/FloatingInputBufferPanel.swift`, `MacOS/Tests/KeyKeyMacTests.swift` | L29-L31, L132-L140 | Spec implementation omission | QA Req 3 |
| P1-002 | None of the new fixture test suites are wired into CI or the build script: `Tools/tests/test_config_version.py`, `test_audit_privacy_license.py`, `test_render_notes.py`, `test_release_docs.py`, `test_ci_workflows.py`, `test_sync_guards.py`, `Tools/tests/test_release_pipeline.sh`, and `Tools/verify-sync-guards.py` are never invoked by `.github/workflows/*` or `Tools/build-macos.sh`. | Failures in the new release-pipeline stub tests, release-notes renderer tests, release-docs assertions, config/version checks, audit fixtures, and sync-guard fixtures cannot block a PR or release; the "new QA checks block publication" and post-sync verifier coverage claims are not met in CI. | `.github/workflows/ci-release.yml`, `.github/workflows/ci-release-fork.yml`, `Tools/build-macos.sh` | L17-L68, L71-L87, L90-L100 (ci-release.yml) | Spec implementation omission | Release-trust Req 2; QA Req 4; Privacy Req 4 |
| P1-003 | The fork workflow imports Developer ID identities into a freshly created ephemeral keychain but never adds that keychain to the user keychain search list and never passes its path to `codesign`/`productsign`; `security create-keychain` does not update the search list (observed on review host). | With the documented fork signed build configuration, `codesign` and `productsign` cannot resolve `APPLE_DEV_ID_APP` / `APPLE_DEV_ID_INSTALLER` from the ephemeral keychain, so the signed path fails rather than completing hardened-runtime signing and installer signing. | `.github/workflows/ci-release-fork.yml`, `Tools/build-macos.sh` | L78-L91 (workflow), L226-L227, L429, L455 (build script) | Spec implementation deviation | Release-trust Req 1; Release-trust Req 2 |
| P1-004 | A cancelled or superseded download task can still complete after cancellation: the late-result guard returns without cleaning an already-produced `.verifiedReady` staging directory, and the cancel/new-operation cleanup runs before the stale task finishes staging. | Under a cancellation race, a verified installer directory can remain in the temporary staging area after cancellation or after a newer operation starts; cancellation cleanup semantics are not satisfied. | `MacOS/Preferences/UpdateCoordinator.swift`, `MacOS/Preferences/UpdateChecker.swift` | L64-L65, L78-L85 (coordinator), L471-L497 (checker) | Spec implementation deviation | Updater Req 3; Updater Req 4 |
| P1-005 | The fork signed release workflow generates `SHA256SUMS.txt` during the build step but has no checksum verification gate (`shasum -a 256 -c`) before uploading artifacts; the generic unsigned workflow has such a step, the fork workflow does not. | In the signed publish path, checksum verification of both `.pkg` and `.dmg` before upload is not enforced, so a checksum-file/artifact inconsistency cannot fail the release gate. | `.github/workflows/ci-release-fork.yml`, `Tools/build-macos.sh` | L115-L187 (workflow), L459 (build script) | Spec implementation omission | Release-trust Req 2 |

### P2 — Requirement Risk

| # | Description | Impact | File | Line | Dimension | Requirement |
|---|---|---|---|---|---|---|
| P2-001 | Redirect and final-URL trust checks accept any subdomain of `.githubusercontent.com` (beyond the enumerated host allowlist) and only validate the host/scheme, not the configured owner/repository/tag path, for redirect hops and the final URL. | The effective redirect allowlist is broader than the documented allowlisted hosts, and a redirect chain is not constrained to the configured release-channel path; defense-in-depth boundary is weaker than the spec text. | `MacOS/Preferences/UpdateModels.swift`, `MacOS/Preferences/UpdateChecker.swift` | L401-L421 (models), L61, L104 (checker) | Security weakness | Updater Req 2 (Error/Edge authorization boundaries) |
| P2-002 | The fork workflow's `workflow_dispatch` path checks out the default branch/ref and only asserts that the requested tag exists; it does not check out the tag commit that the `tag` input names. | A dispatch-triggered build can produce artifacts from a newer branch commit and publish them under an older tag whose version string happens to match; tag-to-artifact provenance is not enforced. | `.github/workflows/ci-release-fork.yml` | L6-L13, L33-L36, L136-L140 | Spec implementation omission | Release-trust Req 2 (Error/Edge abuse paths) |
| P2-003 | All seven signing/notary secrets are mapped as job-level environment variables, so they are present in every step of the fork job (including `actions/checkout`, `dtolnay/rust-toolchain`, publish, and cleanup steps). | Secret exposure surface is larger than the signing/notarization steps require; least-privilege handling of signing material in CI is weaker than the authorization-boundary requirement. | `.github/workflows/ci-release-fork.yml` | L23-L30, L32-L41, L129-L134, L189-L197 | Security weakness | Release-trust Req 2 (Error/Edge authorization boundaries) |
| P2-004 | Sync guards reapply non-test source fixes and require `EngineRust/tests/*` integration tests, but inline `#[cfg(test)]` regression tests inside `EngineRust/src/*.rs` (the T4.1 `test_unicode_boundary_*` unit tests and existing in-module FFI/plist/pinyin/cantonese tests) are not guarded and are replaced by the upstream copy during sync. | On the next KeyKeyWin sync, local in-module Unicode/boundary and FFI regression tests are silently dropped even though the production fixes are restored; regression-test preservation is only partial. | `Tools/sync-guards.py` | L21-L27, GUARDS definitions | Spec implementation omission | Privacy Req 4 |

### P3 — Suggestion

| # | Description | Impact | File | Line | Dimension | Requirement |
|---|---|---|---|---|---|---|
| P3-001 | `Tools/run-c-abi-tests.sh` hardcodes its own default `RUST_NIGHTLY` (`nightly-2026-12-30`) instead of sourcing `Tools/ci-toolchains.env`, and its standalone `--asan` path checks toolchain presence without validating the pinned `RUST_NIGHTLY_VERIFIED_VERSION`. | If the pinned nightly in `Tools/ci-toolchains.env` changes, standalone `--asan` invocations can drift from the CI-pinned toolchain without a visible mismatch error. | `Tools/run-c-abi-tests.sh` | L18, L59-L68 | Spec implementation omission | QA Req 2 |
| P3-002 | `checkLatestRelease` evaluates the semver "up to date" branch before validating the release `html_url` against the configured channel/tag. | A channel-scoped API response for an equal/older tag is accepted as up-to-date without the release-page provenance check; no install path is reached, so impact is defense-in-depth only. | `MacOS/Preferences/UpdateChecker.swift` | L216-L218, L224-L227 | Spec implementation deviation | Updater Req 2 |
| P3-003 | Signed-mode post-build verification validates bundle/package signatures but does not assert the Hardened Runtime flag on the signed bundles or final artifacts. | A signed artifact created without the `runtime` option would still pass signature/ticket/stapling/Gatekeeper checks, leaving the hardened-runtime requirement unverified after signing. | `Tools/release/verify-signed-artifacts.sh` | L96-L110 | Spec implementation omission | Release-trust Req 1 |
| P3-004 | Source-mode privacy audit verifies compile-unit separation and forbidden APIs/URLs but does not assert that the `nm -u` offline-firewall check and `/Users/` path-hygiene check remain present in `Tools/build-macos.sh`. | If those build-script checks were removed, the audit's source mode would not flag the regression before a build runs. | `Tools/audit-privacy-license.py` | L585-L745 | Architecture defect | Privacy Req 5 |

---

## Review History

### Round 1 — 2026-01-01
- **Verdict**: Needs Work
- **Issues**: P0:0, P1:5, P2:4, P3:4
- **Key findings**: Swift UI boundary audit/tests from QA Req 3 were not implemented; the new Python/shell fixture test suites and sync verifier are not wired into CI; the fork signed workflow's ephemeral keychain is unreachable to `codesign`/`productsign` and lacks a checksum verification gate; a cancellation race in the update coordinator can leave a staged installer behind.

---

## References

- **Project context files**: `docs/plans/2026-12-31/keykeymac-hardening/PROPOSAL.md`, `docs/plans/2026-12-31/keykeymac-hardening/{updater-hardening,release-trust,qa-foundation,privacy-and-upstream}/SPEC.md`, `docs/plans/2026-12-31/keykeymac-hardening/DESIGN.md`, `docs/plans/2026-12-31/keykeymac-hardening/CHECKLIST.md`, `docs/plans/2026-12-31/keykeymac-hardening/PROMPT.md`, `docs/SYSTEM_KNOWLEDGE.md`.
- **Related documents**: `docs/plans/2026-12-31/keykeymac-hardening/references/*`, `README.md`, `README.en.md`, `ReleaseNotes.md`.
- **Review environment note**: local `swift build` could not run on the review host (`SWBBuildService.framework` missing from the installed CommandLineTools); recorded as an environment condition, not a finding.
