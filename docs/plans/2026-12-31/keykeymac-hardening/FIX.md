# Fix Coordinator Prompt: keykeymac-hardening (Round 1)

- **Source review**: `docs/plans/2026-12-31/keykeymac-hardening/REPORT.md` (Verdict: Needs Work)
- **Branch**: `feature/keykeymac-hardening`
- **Scope**: Fix every P0–P3 finding in REPORT.md with regression coverage; no P0 findings existed.

---

## ROLE

You are the **fix coordinator** for the `keykeymac-hardening` batch. Workers implement and test; the coordinator dispatches in dependency-safe batches and runs each batch gate. This round was executed by the agent directly (no sub-workers available in this environment), following the batch order below; worker task specs are embedded inline.

---

## RULES

- Only edit files required by the listed issues; keep changes minimal and preserve existing behavior/tests.
- Regression tests must fail on the unfixed behavior and pass after the fix (or verify the fixed invariant where the fix is structural).
- Do not remove or weaken existing auth/firewall/license/sync safeguards.
- Every batch gate must pass before advancing; final gate must run the full test/build suite.

---

## ISSUE INVENTORY & BATCHES

### Batch 1 — Swift updater + UI boundary (files: UpdateCoordinator.swift, UpdateModels.swift, UpdateChecker.swift, FloatingInputBufferPanel.swift, KeyKeyMacTests.swift, KeyKeyUpdaterTests.swift)

- **P1-001 (Swift boundary)**: Add `KeyKeyFloatingBufferBoundary.clampedPrefixLength(text:cursorUtf16:)` that backs up to the composed-character-sequence start (surrogate pairs, ZWJ emoji, combining marks) and use it in `FloatingBufferView.draw`. Add `runUnicodeBoundaryTests()` in `KeyKeyMacTests.swift` (called from `runAllTests`) covering floating buffer clamp corpus (`"a👨‍👩‍👧‍👦b"`, `"𨋢"`, `"e\u{0301}"`, empty/overlong/negative), `KeyKeyCinHelper.decodeTraditionalTextBytes` BOM-only/truncated UTF-16/multibyte UTF-8/UTF-16LE surrogate round-trip, and `KeyKeyPlistStore.parseCustomAssociatedPhrasesBytes` Unicode/malformed UTF-8 cases.
- **P1-004 (cancel race)**: In `KeyKeyUpdateCoordinator.startDownload`, clean up `.verifiedReady` staging directories on the late-result paths (self deallocated, or cancelled/generation mismatch). Regression: add `UpdaterTestGate` + cancellation-race test in `KeyKeyUpdaterTests.swift` where installer fetch completes after `cancel()`; assert no `KeyKeyMac-Update-*` staging dirs remain and no `.verifiedReady` is emitted.
- **P2-001 (redirect allowlist)**: `KeyKeyRedirectPolicy.isAllowedURL` accepts only exact `allowedHosts` (remove `*.githubusercontent.com` suffix wildcard). Update `U-META-05` expectation: arbitrary `githubusercontent.com` subdomain rejected; enumerated CDN hosts still allowed.
- **P3-002 (upToDate ordering)**: Validate release `html_url`/channel/tag before the semver `.upToDate` early return in `KeyKeyUpdateChecker.checkLatestRelease`.

**Gate**: `./Tools/build-macos.sh --package` (compiles Swift; runs Golden suite incl. new `Q-STR-02`/`U-UI-03` assertions).

### Batch 2 — CI / release workflow security and wiring (files: .github/workflows/ci-release.yml, ci-release-fork.yml, Tools/tests/test_ci_workflows.py, README.md, README.en.md)

- **P1-002 (CI fixture coverage)**: Add a step running all `Tools/tests/test_*.py` suites, `test_release_pipeline.sh`, and `Tools/verify-sync-guards.py --repo-root .` to `ci-release.yml` build-and-test and to `ci-release-fork.yml` after packaging. Document same command in both READMEs.
- **P1-003 (ephemeral keychain visibility)**: Add `security list-keychains -d user -s "$KEYCHAIN"` after creating/unlocking the ephemeral keychain in `ci-release-fork.yml`.
- **P1-005 (checksum gate)**: Add fork workflow step running `(cd dist && shasum -a 256 -c SHA256SUMS.txt)` before publish.
- **P2-002 (tag checkout)**: Add `ref: ${{ inputs.tag || github.ref }}` to fork workflow checkout.
- **P2-003 (secret scoping)**: Move the 7 signing/notary secrets from job-level `env` to the "Prepare ephemeral signing keychain" step `env` only.
- **Regression tests**: extend `Tools/tests/test_ci_workflows.py` to require fixture-test invocations, `shasum -a 256 -c SHA256SUMS.txt`, `security list-keychains -d user -s`, `inputs.tag || github.ref`, and forbid job-level secret env.

**Gate**: `python3 Tools/tests/test_ci_workflows.py` and `python3 Tools/tests/test_release_docs.py`.

### Batch 3 — Sync guard fail-closed for inline tests + audit/script hardening (files: Tools/sync-guards.py, Tools/audit-privacy-license.py, Tools/run-c-abi-tests.sh, Tools/release/verify-signed-artifacts.sh, Tools/tests/test_audit_privacy_license.py, Tools/tests/test_release_pipeline.sh)

- **P2-004 (inline regression tests dropped by sync)**: Add verify-only guards for the in-module T4.1 regression tests and existing local test markers (`pinyin`, `cantonese`, `plist`, `engine`, `cin`, `klm` plane2 arena, `macos_ffi` verbatim Unicode) so `Tools/sync-guards.py`/`verify-sync-guards.py` fail closed with `[ACTION REQUIRED]` instead of silently dropping them.
- **P3-004 (audit firewall presence)**: `audit_source` fails if `Tools/build-macos.sh` lacks the `nm -u URLSession|CFNetwork` firewall check or the `/Users/` path-hygiene check; update audit fixtures' build script helper accordingly.
- **P3-001 (toolchain pin single source)**: `Tools/run-c-abi-tests.sh` sources `Tools/ci-toolchains.env` (preserving caller override) and validates `RUST_NIGHTLY_VERIFIED_VERSION` in ASan mode.
- **P3-003 (hardened runtime verification)**: `verify-signed-artifacts.sh` asserts `flags=...runtime` from `codesign -dv --verbose=4` for provided bundles; extend pipeline stubs/expectations plus a `STUB_CODESIGN_NO_RUNTIME=1` negative case.

**Gate**: `python3 Tools/tests/test_sync_guards.py`, `python3 Tools/tests/test_audit_privacy_license.py`, `bash Tools/tests/test_release_pipeline.sh`, `python3 Tools/sync-guards.py --repo-root .`, `python3 Tools/verify-sync-guards.py --repo-root .`, `python3 Tools/audit-privacy-license.py --repo-root . --source-only`, `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode`.

---

## FINAL VERIFICATION GATE

```bash
cargo test --manifest-path EngineRust/Cargo.toml
./Tools/run-c-abi-tests.sh
./Tools/run-c-abi-tests.sh --asan
./Tools/run-sanitizer-tests.sh asan
./Tools/build-macos.sh --package
python3 Tools/check-version-consistency.py --repo-root .
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
python3 Tools/verify-sync-guards.py --repo-root .
for t in test_config_version test_audit_privacy_license test_render_notes test_release_docs test_ci_workflows test_sync_guards; do python3 "Tools/tests/$t.py"; done
bash Tools/tests/test_release_pipeline.sh
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
```

Expected: every command passes; `dist/SIGNING_MODE` is `unsigned-unnotarized`; working tree contains only intended changes.

---

## REFERENCES

- `docs/plans/2026-12-31/keykeymac-hardening/REPORT.md` — findings P1-001..P3-004.
- `docs/plans/2026-12-31/keykeymac-hardening/{updater-hardening,release-trust,qa-foundation,privacy-and-upstream}/SPEC.md`
- `docs/plans/2026-12-31/keykeymac-hardening/DESIGN.md`, `CHECKLIST.md`, `docs/SYSTEM_KNOWLEDGE.md`
