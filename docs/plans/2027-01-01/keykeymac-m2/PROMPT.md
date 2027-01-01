# keykeymac-m2 implementation plan

- `docs/plans/2027-01-01/keykeymac-m2/` — Context (PROPOSAL.md, 7 SPEC.md files, DESIGN.md, CHECKLIST.md, ARCHITECTURE_DIFF.md, references/, architecture_diff/)
- `docs/plans/2027-01-01/keykeymac-m2/CHECKLIST.md` — Verification checklist (`CL-01`..`CL-29`)
- `docs/plans/2027-01-01/keykeymac-m2/plan/` — Pre-written worker prompts (one per dispatchable task)

## ROLE

You are the **implementation coordinator** for the `keykeymac-m2` batch on branch `feature/keykeymac-m2-hardening` in `/Users/harry/orca/workspaces/KeyKeyMac/keykeymac-m2`.

**Your mission**: Deliver all seven M2 specs (29 BDD requirements: signed update authenticity + honest unsigned mode, owner-only local data permissions/migration, CI supply-chain hardening/provenance, FFI boundary contract/locking/property coverage, reliable hermetic timeout-bounded tests/test inventory/surface coverage, macOS platform capability guards + safe honest installer placement/quarantine, and release readiness/public record/draft PR) by dispatching pre-written worker tasks in dependency-safe batches, enforcing every batch verification gate, running the full final verification suite, committing the docs/implementation stages on the feature branch, and producing one reviewable draft PR against `main` (never merged; no tag/release/version bump).

You do **not** write implementation code, tests, or docs yourself. Workers implement; you verify, accept/reject within scope, commit, and report. You may run verification/git inspection commands and dispatch fix/retry workers; writing/editing source, tests, docs, or configs directly is forbidden (escalate instead).

**Success look**: All `CL-01`..`CL-29` items have passing tests/verifications or the explicitly documented credential-only pending note; all existing Rust/Golden/C-ABI/package/offline/path/audit gates stay green; `dist/SIGNING_MODE` is honestly `unsigned-unnotarized` in credential-free builds and unsigned/default update-auth mode refuses unverified updates with honest trilingual guidance; owner-only permissions/migration/tests pass; CI workflows pins/permissions/attestation/static checks pass; FFI contract/lock/C property harness/Swift boundary tests pass under normal/ASan/TSan; tests bounded/hermetic with truthful source-derived counts/surface map; platform guards/installer preflight/placement/quarantine honesty tests pass; docs truthfully disclose remaining external blockers; worktree is clean of generated/secrets/build artifacts; exactly one draft PR against `main` exists/opens (not merged), with final report including draft PR URL and CI status.

## RULES

### Always

- Before each batch, read the relevant task prompt(s) and confirm their **Allowed Files**; verify no two workers in the same batch share a file path or have a logical dependency. Batches below are partitioned for zero file overlap and dependency safety; do not reorder/parallelize workers arbitrarily.
- Dispatch a worker with the full contents of its prompt file from `docs/plans/2027-01-01/keykeymac-m2/plan/*.md` as its task spec (pass the prompt text via worker-start `--spec`, or give the worker the exact prompt path and require reading it fully). Workers do not see this coordinator chat.
- Parallel workers in the same batch:
  - Must never run `Tools/build-macos.sh`, `cargo` builds in shared target dirs, or `Tools/run-c-abi-tests.sh`/`Tools/run-sanitizer-tests.sh` concurrently against the same shared tree/build outputs unless their prompts explicitly assign disjoint build output dirs and verification is focused. The batches below keep at most one Swift-source-modifying worker per batch; where a parallel task is non-Swift (e.g., Python/config/docs/scripts), instruct it not to run `build-macos.sh` concurrently. The coordinator runs the aggregate `./Tools/build-macos.sh --package` / C-ABI / sanitizer gates after all workers in the batch settle.
  - If a worker needs to verify Swift code while another worker is editing different files, have it compile/run to a unique `$TMPDIR` output or run focused non-build checks; never race on `build/`/`dist/`/`EngineRust/target/`.
- After every batch, run the **batch gate** commands/list in COORDINATION below; do not advance until the gate passes. Read every worker's result report (`Files modified`, `Change summary`, `Test results`, `Risks/concerns`) and confirm every modified path is inside its Allowed Files (and not forbidden) before accepting. If a worker touched a forbidden file, stop batch acceptance, restore/route via the owning task (never silently keep out-of-scope edits), and re-verify the gate.
- Preserve all existing behavior/contracts: never weaken/delete existing Rust/Golden/updater/C-ABI/package/offline/path/audit/sync-guard/sanitizer checks; never skip audits/sanitizers/timeouts; never add network capability to `KeyKey.app` (IME) or CryptoKit outside `MacOS/Preferences/`; never add new Rust crates or third-party runtime/build dependencies; keep system-framework-only new Swift functionality.
- Respect fixed constraints:
  - **MIT license** unchanged; third-party notices/LICENSE intact in artifacts.
  - **IME (`KeyKey.app`) strictly zero-network/zero-telemetry**; updater in `KeyKeyPreferences.app` remains the only network-facing feature and only after explicit user action (no background/periodic checks); CryptoKit only in Preferences/offline tooling.
  - **Read-only downstream core**: `EngineRust/`, `DataTables/`, `Tools/BuildDatabase.py` are downstream mirrors overwritten by upstream sync — **never edit** them. M2 FFI/permission enforcement lives in macOS-owned Swift/Tools/tests and sync-guard/required-artifact updates, not direct `EngineRust/` edits. `DataTables/Relaxhk.cin` untouched.
  - **Rust engine zero new crates**; no new third-party dependencies; Python stdlib only for tools/tests; C99/pthread/stdlib only for property harness; system Apple frameworks only (CryptoKit/Security/Foundation/AppKit/Carbon/InputMethodKit).
  - Keep `SmartCantonese` (`NewYale`) as default input method with `Jyutping` last; no new typing features.
  - **Honest fail-closed unsigned mode**: default build/config has no pinned update key (`updateAuthenticityMode = unsigned-unkeyed`); unsigned/unkeyed builds and unsigned releases refuse in-app check/download/stage/open with honest localized guidance — never fall back to checksum-only trust or label unsigned/unverified as signed/trusted/verified/safe. Real Apple signed/notarized artifacts require owner credentials **not available** in this milestone; do not set fake `APPLE_*` credentials for normal batches and never run real codesign/notarization with real credentials (use stub tools/fixtures in tests).
  - **No secrets/private keys/Apple credentials** in repo, CI secrets for project signing key, app bundles, logs, artifacts, or fixtures; tests use ephemeral runtime keys in temp dirs; offline signing key stays outside repo/dist/build with mode 0600.
  - **No version bumps** (canonical `1.1.3` stays), no new `ReleaseNotes.md` version section, no tags/GitHub releases, no merge, no contributor release-time version metadata edits before maintainer merge; no upstream PR to `keithligh/KeyKeyMac` (explicitly excluded) or `keithligh/KeyKeyWin`.
  - **Review-only draft PR**: exactly one draft PR from `feature/keykeymac-m2-hardening` against `main` for owner review; never auto-merge/non-draft/merge; maintainer merges manually after review.
  - Preserve `docs/SYSTEM_KNOWLEDGE.md` safety rules (no killing ExtensionKit/TextInput agents, no staging-binary execution, no `/usr/bin/sudo` in postinstall, user-domain install, atomic swap, 0700 root-dir repair, etc.).
  - Never commit generated build artifacts (`build/`, `dist/`, `EngineRust/target/`, `.build/`, generated `build/generated/KeyKeyBuildConfig.swift`, private key/statement files outside intended dist temp, `.codegraph`, `.apollo-toolkit`).
  - Keep new tools/tests/docs repo-agnostic unless explicitly allowlisted; run `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode` after docs/tool/CI changes (fork tokens only in `Tools/release-channel.conf`, `.github/workflows/ci-release-fork.yml`, README.md/README.en.md/ReleaseNotes.md, and exact allowlisted tests/docs per audit; `CONTRIBUTING*`/new docs/installer HTML must stay fork-token-free).
- **Git commit guidance** (as in Milestone 1):
  - The docs stage (`docs/plans/2027-01-01/keykeymac-m2/` — PROPOSAL.md, all `*/SPEC.md`, DESIGN.md, CHECKLIST.md, ARCHITECTURE_DIFF.md, architecture_diff/, references/, plan/, PROMPT.md) must be committed separately on `feature/keykeymac-m2-hardening` (e.g., `docs: add KeyKeyMac Milestone 2 plan and worker prompts`) before implementation commits. (The plan phase already may have committed this docs stage; verify with `git log`/`git status`; if uncommitted, commit it as the docs-only commit before dispatching implementation workers.)
  - Commit implementation in logical batch/batch-group commits with clear messages after each passing gate (e.g., `feat: ...`, `test: ...`, `fix: ...`, `docs: ...`); do not mix unrelated batches into one commit if avoidable; keep worktree clean of artifacts/generated files between commits. Do not push until ready to open/update the draft PR, or as required to open the PR at the end; never push to `main`/tags.
  - Final report must include the draft PR URL and CI status (if CI is still running/pending, report that honestly; if GitHub CLI/auth/network unavailable, report blocker honestly rather than claiming PR/CI success). Do not create a tag or release.
- Keep `feature/keykeymac-m2-hardening` checked out; never switch to/commit to `main`.

### Ask First / Escalate (via `orca orchestration ask` / escalation to coordinator; do not guess)

- If a worker reports a blocker caused by an unexpected repo state, missing design decision, read-only downstream conflict, upstream-sync guard requiring a shared Rust fix, or a spec/design contradiction, review evidence and ask the owner/coordinator; do not guess, weaken the spec, or edit forbidden `EngineRust/`/`DataTables/`/`Tools/BuildDatabase.py`.
- If a worker needs files outside its Allowed Files, stop it and route to the correct task/batch or ask whether scope must change.
- If a batch gate fails twice after one targeted retry (or a worker fails/times out repeatedly), stop and escalate with failing command output, worker report, and suspected cause. Never mark a failed gate as passed.
- If a required environment/toolchain/dependency (e.g., pinned nightly/rust-src/target, x86_64 target, Swift SDK framework) is missing so a gate cannot run, escalate with exact command/error rather than silently skipping tests/sanitizers/TSan.
- If a genuine shared-engine defect is discovered (FFI/engine/data sidecar behavior requiring Rust change), treat it as upstream/sync-guarded work: do not edit `EngineRust/`; document/route to coordinator/owner; add failing regression test if applicable and report blocker.

### Never

- Never write/patch implementation code, tests, docs, configs, or scripts yourself (coordinator-only role); dispatch a worker for the change or report blocker. (Running verification commands, inspecting/committing worktree changes, and git state checks are allowed.)
- Never spawn nested helper workers inside a worker task; workers are leaf nodes.
- Never skip, comment out, weaken, or loosen a failing test/audit/sanitizer/offline firewall/timeout/sync-guard/contract check to make a gate pass.
- Never put fork channel values/secret names/fork tokens into generic upstream-ready files/workflows/docs/scripts/tests outside audit allowlist (e.g., `ci-release.yml`, `ci-sanitizers.yml`, new `Tools/`/`MacOS/` files, `docs/RELEASE_*`, `docs/SUPPLY_CHAIN.md`, `docs/FFI_CONTRACT.md`, `docs/KEY_CUSTODY.md`, `CONTRIBUTING*`, installer HTML).
- Never commit generated build artifacts, test temp repos, private keys, secrets, credentials, or release tag/version changes.
- Never alter `EngineRust/`, `DataTables/`, `Tools/BuildDatabase.py`, `DataTables/Relaxhk.cin`, license terms, default IME ordering, or Apple signing/notarization trust semantics.
- Never merge the draft PR, create tags/releases, or bump versions/ReleaseNotes version sections.

### Coordination error recovery (apply with Ask First / Never above)

- **Worker fails or times out mid-batch**: wait for all sibling workers in the batch to settle (do not abandon them), inspect the failed worker's output/partial files against its Allowed Files, and retry that worker once with the failure output and its original prompt (fresh dispatch or re-run). If the retry fails or the failure indicates a blocker/forbidden-file need, stop the batch and escalate via `orca orchestration` with the exact command output and partial diff; do not advance or mark the gate passed.
- **Worker blocks/questions**: answer only within the task/spec scope; if the answer requires a design/scope decision not covered by SPEC/DESIGN/this plan, escalate to the owner/coordinator instead of inventing a new contract. Workers may not modify files outside Allowed Files; if they do, stop acceptance, route the change to the owning task (or revert the out-of-scope file to its pre-batch state via a dispatched worker/owner approval — coordinator must not hand-edit code), and re-run the batch gate after the owning fix.
- **Batch gate fails**: identify the owning task from the file paths/check output, dispatch that worker (retry once) to fix within its Allowed Files, then re-run the full batch gate (not only the failed sub-command). If the same gate fails twice after a retry, escalate with evidence; never weaken/skip a check or edit source directly.
- **Parallel workers in one batch have a transient verification conflict** (shared build dir/lock/cargo target): stop the conflicting verification, run focused checks or have the coordinator run the aggregate gate sequentially after both settle; do not force-kill/delete another worker's in-progress artifacts or commit partial batch state.
- **External/environment failure** (GitHub/gh auth/network outage, missing toolchain/target, disk/temp permission error): stop, preserve worktree/commits safely, capture exact failure; do not create alternate releases/tags/PRs or fake credentials; report blocker/status honestly and resume from the failed step when resolved.

### Recorded Clarifications / Resolved Ambiguities (owner pre-authorized recommended choices)

The owner pre-authorized proceeding with recommended choices; no open owner questions. The following plan-phase resolutions are binding and recorded so workers/coordinator do not re-litigate:

1. **Update authenticity scheme**: Ed25519 via Apple CryptoKit `Curve25519.Signing`; canonical detached JSON asset fixed name `KeyKeyMac-UpdateAuth.json` (≤16 KiB, compact sorted 10 keys with single trailing LF); signed payload = 9 non-signature fields sorted compact without trailing newline; signature standard base64 exactly 88 chars; `key_fingerprint = SHA256(32-byte raw public key)` lowercase 64 hex; config `update_public_keys` optional comma-separated 1–2 base64 32-byte keys; generated `KeyKeyBuildConfig` constants `updateAuthenticityMode`, `updatePublicKeysBase64`, `updateSigningKeyFingerprints`, `updateAuthStatementAssetName`; absence = explicit `unsigned-unkeyed` (refuses check/download before network); valid keys = `project-signed`.
   - **Signature field charset clarification**: `references/ed25519-cryptokit.md` states field values are ASCII-safe while signature is standard 88-char base64; plan resolves this as: signature field allowed `[A-Za-z0-9+/=]` exactly 88 chars (64 decoded bytes, standard padding), while all other fields use their safe ASCII patterns (owner/repo `[A-Za-z0-9_.-]`, tag/version/asset/digest/fingerprint as specified). Both offline tool (T1.3) and Swift verifier (T4.1) implement identical strict canonical bytes/bindings and this charset distinction.
2. **Offline tooling**: `Tools/release/keykey-update-auth.swift` (`keygen`/`fingerprint`/`sign`/`verify`), CryptoKit only, private key raw 32 bytes written 0600 `O_EXCL` outside repo/dist/build, never printed; tests compile once in temp and use ephemeral runtime keys; custody/rotation guidance in `docs/KEY_CUSTODY.md`.
3. **Owner-only local data**: 0700 dirs/0600 files from creation/replacement (atomic temp 0600/final 0600, strip special bits, never preserve broad modes), bounded iterative non-following migration (`lstat`/`open(O_NOFOLLOW)`, skip symlinks/hardlinks/non-regular, never delete/truncate/move/clear flags/outside-root chmod, ACL residual reported honestly, caps defaults `KEYKEY_PERMISSION_MIGRATION_MAX_ENTRIES=20000`/`..._MAX_SECONDS=2.0`); SQLite sidecars created by shared Rust engine tightened after calls under wrapper lock with parent `OVIMMandarinPackage` 0700 and documented residual create→chmod window; startup hooks in IME/Preferences non-fatal; warnings trilingual; bundled `resolveDataDir`/user-selected export files untouched.
4. **CI supply chain**: action pins from references in `Tools/ci-actions.conf` (`actions/checkout` v4.4.0 `11d5960a...`, upload-artifact v4.6.2 `ea165f8d...`, download-artifact v4.3.0 `d3f86a10...`, github-script v7.0.1 `60a0d830...`, attest-build-provenance v4.2.2 `4d101475...`, dtolnay/rust-toolchain v1 `d915a31d...`); `Tools/ci-toolchains.env` adds `RUST_STABLE="1.98.1"`, `RUST_STABLE_TARGETS="aarch64-apple-darwin,x86_64-apple-darwin"` and keeps pinned nightly `nightly-2026-12-30` / verified `1.103.0-nightly` / `SANITIZER_RUNNER_LABEL="macos-15"`; runners allowed `macos-15`/`ubuntu-latest`, `macos-latest` forbidden; attestation public fail-closed/private honest notice no provenance claim, trusted release contexts only, exact final-artifact subject paths; fork workflow split build/attest/publish, secrets only keychain step env, `if: always()` cleanup, `persist-credentials: false`; CI jobs invoke `bash Tools/run-fixture-tests.sh`; publish gate runs `Tools/release/verify-release-assets.sh` before notes; CI unsigned publish uses `--update-auth-mode unsigned`; offline-signed authenticated releases use local maintainer procedure (honest limitation: not CI-attested).
5. **FFI contract/coverage**: header declarations/ABI frozen at 61 `kk_*` symbols; header comments only (T2.2) + `docs/FFI_CONTRACT.md` naming all 61/classes/ownership/panic/misuse; Swift `NSRecursiveLock` on `KeyKeyRuntime`, internal lock on `KeyKeyPlistHandle`/`KeyKeyPhraseBridge`; independent allowlist `kk_sqlite_runtime_version`, `kk_compose_bopomofo_keys`, `kk_bytes_free`; C99 `kk_abi_property.c` xorshift64* seed `0x4B4B4D3200000001ULL`, env `KK_FUZZ_SEED`/`KK_FUZZ_ITERATIONS`/`KK_FUZZ_REGRESSION_ONLY`, per-symbol `KK_CASE` table 61 entries valid+malformed, bounded runtime, wired normal/ASan + TSan in `run-sanitizer-tests.sh tsan`; Swift boundary fuzz suite `KeyKeyM2BoundaryFuzzTests.swift`; static checker `Tools/check-ffi-contract.py`; EngineRust untouched; TSan link recipe validated by T4.2 worker (if genuine environment blocker, escalate, do not skip).
6. **Test harness convention**: `Tools/run-with-timeout.py` process-group watchdog exit 124/`[TIMEOUT]`, defaults in `Tools/test-timeouts.env`, env overrides; per-run root env (`KEYKEY_TEST_ROOT`, `TMPDIR`, `KEYKEY_USER_DIR`, `KEYKEY_DATA_DIR`, `KEYKEY_UPDATE_STAGING_ROOT`, `TZ=UTC`, `LC_ALL=en_US.UTF-8`, `KEYKEY_KEEP_TEST_TMP=1`); updater staging base `KEYKEY_UPDATE_STAGING_ROOT` absolute override/production default temp dir; single `Tools/run-fixture-tests.sh` runs all fixture suites + `verify-sync-guards.py` + `check-ffi-contract.py` + `test-inventory.py --check-docs` + `test-surface-inventory.py`; **new Swift M2 suites convention**: files named `MacOS/Tests/KeyKeyM2*Tests.swift`, each standalone `@main` suite with local expect/counters compiled and run separately by `Tools/build-macos.sh` auto-discovery (avoid merging multiple `@main` into legacy `KeyKeyMacTests.swift`; legacy golden binary includes `KeyKeyMacTests.swift`+`KeyKeyUpdaterTests.swift`+`KeyKeyTestIsolation.swift` if present). `Tools/ScreenshotGen.swift` stays manual-only visual generator with rationale/reproducible command + deterministic `swiftc -typecheck` smoke, mapped in `Tools/test-surface-map.json`; required safety contracts never manual-only; always-true assertions fixed; source-derived `Tools/test-inventory.py` corrects stale counts (`126` unit + `12` ABI + `5` Unicode + new M2 C/Swift/Python/shell suites) replacing stale `114`/`107` within existing v1.1.3 notes.
7. **Platform/installer**: `MacOS/Shared/KeyKeyPlatformGuards.swift` injectable probes/safe CFType accessors/TIS parser/backend/status/diagnostics/workspace/beep/badge/tool helpers; `KeyKeyBundleValidation.swift` `KeyKeyBundleValidator` validate-before-parent-creation/target-mutation using Security framework (`KeyKeyBundleSigningClass` `.unsigned/.adHoc/.developerID/.invalid`, expected `.any/.adHocOrUnsigned/.developerID`; injectable classifier for developer-ID test fixtures without real certs); deployer/CLI/`--install-user`/postinstall all validate before modification preserving atomic swap/rollback/EXDEV/cleanup/no-sudo/no-staging-exec/no-agent-kill; pkg payload marker `/Library/Application Support/KeyKeyMac/expected-signing-class.txt` values `adhoc` (unsigned) or `developer-id` (signed) written by `build-macos.sh` and consumed fail-closed by postinstall; quarantine cleared only from validated app-internal staging archive/bundle after archive+bundle+signature validation, never global Gatekeeper disable (docs never mention disable flags); `SIGNING_MODE` remains honest `unsigned-unnotarized`/`signed-notarized`.
8. **Release docs/checks/delivery**: dedicated `docs/RELEASE_PROCEDURE.md`, `docs/SUPPLY_CHAIN.md`, `docs/FFI_CONTRACT.md`, `docs/KEY_CUSTODY.md`, `docs/RELEASE_MATERIALS_M2.md` (maintainer draft, no version heading), `docs/PR_M2_DRAFT.md` (draft PR body template), `docs/SYSTEM_KNOWLEDGE.md` additive fallback matrix/placement/data/permission/doc index sections preserving sections 1–11; `ReleaseNotes.md` truthful corrections within existing v1.1.3 (no new version section/version bump/tag/release); bilingual README parity required tokens/blockers; extended checks in `test_release_docs.py`/`test_config_version.py`/`test_render_notes.py`/`test_ci_workflows.py`/`test_test_harness.py` offline/secret-free; final delivery is exactly one draft PR against `main` (never merged), opened after full final verification; final report includes draft PR URL and CI status.

## WORKING STEPS

### 1. PREPARATION

Read these files before dispatching any worker (they define requirements, architecture, verification, and pre-written prompts):

1. `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — owner-confirmed M2 scope, constraints (MIT, offline/zero telemetry, no Apple credentials, upstream PR excluded, no version bump/tag/release), success criteria, error handling.
2. All seven authoritative `SPEC.md` files:
   - `updater-signed-manifest/SPEC.md` (Requirements 1–5: Ed25519 statement verification before staging, fail-closed guidance, honest unsigned/unkeyed refusal, offline tooling/custody/rotation, release pipeline/docs truth)
   - `data-permissions/SPEC.md` (Requirements 1–4: 0700/0600 creation/replacement incl. SQLite sidecars, safe bounded idempotent migration, hostile/unwritable/ACL non-destructive reporting, isolated tests/docs/installer 0700/uninstaller preserve)
   - `ci-supply-chain/SPEC.md` (Requirements 1–4: full-SHA action pins/stable+nightly toolchains/targets, least-privilege permissions/secret isolation/job split/cleanup, public-repo provenance attestation fail-closed/private honest notice, static checks/docs/fork boundary)
   - `ffi-contract/SPEC.md` (Requirements 1–4: documented/enforced threading/ownership contract, Swift locks/concurrency/misuse, malformed/extreme input safety, deterministic seeded C/Swift property harness normal/ASan/TSan, static contract/parity/coverage/lock/firewall checks)
   - `test-infrastructure/SPEC.md` (Requirements 1–4: bounded process-group timeouts every tier, hermetic concurrent-safe per-run isolation/staging scoping, source-derived truthful inventory/counts, dead/untested surfaces resolved `ScreenshotGen.swift` manual-only+smoke/assertion fixes/all suites wired)
   - `platform-and-installer-hardening/SPEC.md` (Requirements 1–4: guarded capability probes/TIS safe accessors/fallbacks, validate-before-modify placement at deployer/CLI/installer/updater, honest signed/unsigned labeling/scoped quarantine/no global Gatekeeper bypass, fallback matrix/placement docs/tests)
   - `release-readiness/SPEC.md` (Requirements 1–4: complete maintainer procedure, truthful public record/blockers/exclusions, one draft PR/clean boundaries/no premature release, automated drift checks offline/secret-free)
3. `docs/plans/2027-01-01/keykeymac-m2/DESIGN.md` — unified architecture, module list (`§2.1`), boundaries (`§2.2`), interaction anchors `INT-001..INT-017` (`§3.1`), ordering constraints (`§3.2`), requirement links (`§3.3`), external dependencies `EXT-*` (`§4`), data persistence (`§5`), invariants (`§6`), trade-offs (`§7`), scheduled refactoring (`§8`).
4. `docs/plans/2027-01-01/keykeymac-m2/CHECKLIST.md` — all 29 rows `CL-01`..`CL-29` mapping every BDD requirement to test IDs (`U-AUTH-*`, `U-TOOL-*`, `U-REL-*`, `U-CONF-*`, `D-PERM-*`, `D-MIG-*`, `D-EDGE-*`, `D-SQL-*`, `D-DOC-*`, `D-ISO-*`, `D-INST-*`, `S-PIN-*`, `S-PERM-*`, `S-PROV-*`, `S-DOC-*`, `S-TEST-*`, `F-CON-*`, `F-LOCK-*`, `F-PROP-*`, `F-AUD-*`, `F-EXIST-*`, `T-TIME-*`, `T-ISO-*`, `T-INV-*`, `T-SURF-*`, `T-WIRING-*`, `P-GUARD-*`, `P-PLACE-*`, `P-SIGN-*`, `P-DOC-*`, `R-PROC-*`, `R-DOC-*`, `R-PR-*`, `R-CHECK-*`), hardening checklist/E2E decisions.
5. `docs/plans/2027-01-01/keykeymac-m2/ARCHITECTURE_DIFF.md` + `architecture_diff/` — feature/submodule boundaries/dependencies.
6. `docs/plans/2027-01-01/keykeymac-m2/references/*.md`:
   - `ed25519-cryptokit.md` — CryptoKit API facts + canonical statement/config schema (binding; signature charset clarification in RULES).
   - `darwin-permissions-sqlite.md` — Darwin APIs, permission contract, migration algorithm/bounds/report, SQLite sidecar residual race.
   - `ffi-abi-threading-contract.md` — 61-symbol inventory/classes, Swift lock gaps, property harness design, static audit contract.
   - `github-actions-pins-attestation.md` — verified action SHAs, action permissions/inputs, attestation availability/fallback, `gh attestation verify` flags, least-privilege rules.
   - `macos-platform-probes-installer.md` — platform integration inventory/fallback contracts, validator/Security framework notes, postinstall preflight/quarantine/marker contract, signing honesty.
   - `test-runner-inventory-commands.md` — timeout wrapper/runner/env contract, inventory/surface/wiring design, assertion hygiene.
   - `release-procedure-commands.md` — exact command list, maintainer procedure outline, release-doc check extensions.
7. All **19** worker prompt files under `docs/plans/2027-01-01/keykeymac-m2/plan/` (listed in COORDINATION). Read each before dispatch and enforce its Allowed/Forbidden Files.
8. `docs/SYSTEM_KNOWLEDGE.md` — existing macOS/InputMethodKit/packaging/sync safety truths (sections 1–11) that must not regress, plus T9.1 additions later.
9. `AGENTS.md`, `CONTRIBUTING.en.md`, `CONTRIBUTING.md` — contributor boundaries (read-only downstream, no version bump/release, attribution, local build/test).

**Repository state & environment prerequisites (run/verify, no source edits)**:

```bash
cd /Users/harry/orca/workspaces/KeyKeyMac/keykeymac-m2
git branch --show-current                     # must be feature/keykeymac-m2-hardening
git status --short                            # must be clean except docs/plans/2027-01-01/ before docs stage commit
git log --oneline -5
sw_vers; xcode-select -p; clang --version | head -2; python3 --version; swiftc --version | head -2; gh --version | head -1
rustc --version; cargo --version              # expect Rust 1.98.1 locally (pinned RUST_STABLE=1.98.1 in Tools/ci-toolchains.env)
rustup target list --installed                # ensure aarch64-apple-darwin and x86_64-apple-darwin; if missing:
#   rustup target add aarch64-apple-darwin x86_64-apple-darwin
# verify/install pinned nightly sanitizer toolchain:
rustc +nightly-2026-12-30 --version || rustup toolchain install nightly-2026-12-30 --profile minimal --component rust-src --target aarch64-apple-darwin
rustc +nightly-2026-12-30 --version           # expect 1.103.0-nightly (86e1353db 2026-12-29)
```

- No Apple signing/notary credentials are required or expected; never set fictitious `APPLE_*` env vars for normal batches (stub/fixture tests set only their own temp stubs/env seams).
- Ensure `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `Tools/run-fixture-tests.sh` executable bits are preserved (`chmod` only if a new script lacks +x; workers should set).
- Verify docs stage commit before implementation: `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md`, all `*/SPEC.md`, `DESIGN.md`, `CHECKLIST.md`, `ARCHITECTURE_DIFF.md`, `architecture_diff/`, `references/`, `plan/*.md`, `PROMPT.md`. If uncommitted, commit exactly these as `docs: add KeyKeyMac Milestone 2 specs, design, and implementation plan` before dispatching Batch 1 (no other files, no push needed yet; see RULES git guidance).

### 2. COORDINATION

**Dependency/file-overlap summary**: Test/runner/config/auth-tooling foundation comes first; isolation/FFI docs/release gate second; data permissions and CI workflows parallel third; updater verifier + C property harness parallel fourth; platform guards + installer preflight parallel fifth; Swift placement validator sixth; Swift FFI locks/boundary fuzz seventh; FFI static audit/sync-guards eighth; release-procedure/SYSTEM_KNOWLEDGE docs ninth; test inventory/surface/wiring tenth; public record docs eleventh; release-doc checks/final wiring twelfth. Batches below satisfy the dual gate (zero file overlap within each parallel batch + no logical dependency); each batch gate must pass before the next begins. Commit after each passing gate/logical group per RULES.

#### Batch 1 — Foundation tooling (3 parallel workers, zero file overlap)

Dispatch these **3 workers in parallel** (all non-overlapping; no Swift source edits in this batch):

- **T1.1** — `plan/T1.1-bounded-test-runner.md`
  Allowed paths: `Tools/run-with-timeout.py` (new), `Tools/test-timeouts.env` (new), `Tools/run-fixture-tests.sh` (new), `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `Tools/build-macos.sh` (timeout wrapping + Swift source/M2 suite auto-discovery), `Tools/tests/test_test_harness.py` (new).
- **T1.2** — `plan/T1.2-update-build-config.md`
  Allowed paths: `Tools/release-channel.conf`, `Tools/generate-release-config.py`, `Tools/tests/test_config_version.py`.
- **T1.3** — `plan/T1.3-offline-update-auth-tooling.md`
  Allowed paths: `Tools/release/keykey-update-auth.swift` (new), `Tools/tests/test_update_auth_tool.py` (new), `docs/KEY_CUSTODY.md` (new).

**Batch 1 gate (coordinator runs after all three settle; workers do not run `build-macos.sh` here)**:

```bash
python3 -m py_compile Tools/run-with-timeout.py Tools/tests/test_test_harness.py Tools/generate-release-config.py Tools/tests/test_config_version.py Tools/tests/test_update_auth_tool.py
python3 Tools/tests/test_test_harness.py
python3 Tools/tests/test_config_version.py
python3 Tools/tests/test_update_auth_tool.py
swift Tools/release/keykey-update-auth.swift --help
bash -n Tools/build-macos.sh Tools/run-c-abi-tests.sh Tools/run-sanitizer-tests.sh Tools/run-fixture-tests.sh
python3 Tools/generate-release-config.py --config Tools/release-channel.conf --version 1.1.3 --output build/generated/KeyKeyBuildConfig.swift
grep -E 'updateAuthenticityMode|updatePublicKeysBase64|updateSigningKeyFingerprints|updateAuthStatementAssetName' build/generated/KeyKeyBuildConfig.swift
bash Tools/run-fixture-tests.sh
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
```

Expected: all pass; wrapper fast/timeout/grandchild tests pass (`[TIMEOUT]`, exit 124); config default generates `unsigned-unkeyed`/empty arrays/`KeyKeyMac-UpdateAuth.json`; offline auth tool `--help` and fixture tests pass with ephemeral keys only; existing fixture suites + verify-sync-guards pass under timeout runner; source/upstream audits pass. If a worker fails, retry once with failure output; then escalate.

#### Batch 2 — Isolation, FFI contract docs, release authenticity gate/renderer (3 parallel, zero file overlap)

Dispatch **3 workers in parallel** (T2.1 is the only Swift-source worker; T2.2/T2.3 are header/docs/Python/shell only):

- **T2.1** — `plan/T2.1-hermetic-test-isolation.md`
  Depends on T1.1 runner/build-script changes.
  Allowed paths: `MacOS/Tests/KeyKeyTestIsolation.swift` (new), `MacOS/Tests/KeyKeyMacTests.swift`, `MacOS/Tests/KeyKeyUpdaterTests.swift`, `MacOS/Preferences/UpdateChecker.swift` (staging base/scoped cleanup only), `Tools/run-fixture-tests.sh`, `Tools/build-macos.sh`, `Tools/tests/test_test_harness.py`.
- **T2.2** — `plan/T2.2-ffi-contract-docs.md`
  Allowed paths: `include/keykey_engine_ffi.h` (comments only), `docs/FFI_CONTRACT.md` (new).
- **T2.3** — `plan/T2.3-update-release-gate-renderer.md`
  Depends on T1.2 config/T1.3 auth tool.
  Allowed paths: `Tools/release/verify-release-assets.sh` (new), `Tools/release/render-release-notes.py`, `Tools/tests/test_render_notes.py`, `Tools/tests/test_release_pipeline.sh`, `Tools/tests/test_release_docs.py` (minimal renderer flag compatibility only).

**Batch 2 gate**:

```bash
python3 -m py_compile Tools/tests/test_test_harness.py Tools/release/render-release-notes.py Tools/tests/test_render_notes.py Tools/tests/test_release_docs.py
python3 Tools/tests/test_test_harness.py
python3 Tools/tests/test_render_notes.py
bash Tools/tests/test_release_pipeline.sh
python3 Tools/tests/test_release_docs.py
bash -n Tools/run-fixture-tests.sh Tools/build-macos.sh Tools/release/verify-release-assets.sh
python3 Tools/verify-sync-guards.py --repo-root .
bash Tools/run-fixture-tests.sh
./Tools/build-macos.sh --package
cat dist/SIGNING_MODE
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
```

Expected: isolation/concurrency tests pass; renderer update-auth mode matrix + release-assets gate fixtures pass (unsigned notice/configured-key missing-invalid-tampered fail closed; ephemeral keys only); FFI contract doc parity 61/verify-sync PASS; existing release-docs pipeline pass with updated flags; timeout runner all fixture suites pass; unsigned package build succeeds with per-run test isolation (no leftovers); `dist/SIGNING_MODE` = `unsigned-unnotarized`; sums verify; source/upstream/artifact audits PASS. Note signed Apple mode is **not** executed (no credentials); stub tests cover fail-closed ordering.

#### Batch 3 — Data permissions core + CI supply-chain workflows (2 parallel, zero file overlap)

Dispatch **2 workers in parallel** (T3.1 is the only Swift-source worker; T3.2 is workflows/Python/docs only):

- **T3.1** — `plan/T3.1-data-permissions-core.md`
  Allowed paths: `MacOS/Shared/UserDataPermissions.swift` (new), `MacOS/Shared/PlistStore.swift` (permissions/SSOT only, NOT `KeyKeyBundleDeployer`), `MacOS/Shared/CinHelper.swift`, `MacOS/Shared/KeyKeyEngineWrapper.swift` (DB sidecar hooks only, no lock changes), `MacOS/IME/main.swift` (startup migration hook), `MacOS/Preferences/PreferencesStore.swift` (migration hook/warning), `MacOS/Preferences/PreferencesTabsCore.swift`, `MacOS/Shared/Localization.swift`, `MacOS/Tests/KeyKeyMacTests.swift` (existing permission expectation updates only), `MacOS/Tests/KeyKeyM2DataPermissionTests.swift` (new standalone suite).
- **T3.2** — `plan/T3.2-ci-supply-chain-workflows.md`
  Depends on T1.1 runner/T2.3 gate script.
  Allowed paths: `.github/workflows/ci-release.yml`, `ci-release-fork.yml`, `ci-sanitizers.yml`, `upstream-core-guard.yml`, `Tools/ci-actions.conf` (new), `Tools/ci-toolchains.env`, `Tools/ci-attestation-support.py` (new), `Tools/tests/test_ci_workflows.py`, `docs/SUPPLY_CHAIN.md` (new), `README.md`/`README.en.md`/`CONTRIBUTING.md`/`CONTRIBUTING.en.md` (minimal link additions only), `Tools/audit-privacy-license.py` only if unavoidable exact allowlist addition (report; prefer repo-agnostic files).

**Batch 3 gate**:

```bash
./Tools/build-macos.sh --package
python3 Tools/tests/test_ci_workflows.py
python3 Tools/ci-attestation-support.py --repository example/KeyKeyMac --visibility public
python3 Tools/ci-attestation-support.py --repository example/KeyKeyMac --visibility private
bash Tools/run-fixture-tests.sh
swift build
python3 Tools/check-version-consistency.py --repo-root .
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
```

Expected: package build compiles/runs new `KeyKeyM2DataPermissionTests` (fresh/migration/edge/SQLite/startup isolation checks) + legacy Golden/updater tests, unsigned signing-mode/offline firewall/path hygiene/audits green; CI static tests positive/negative matrix pass (pins/permissions/secrets/provenance/job split/attestation fixtures); attestation support public OK/private notice; `swift build` passes; all fixture suites + sync/inventory wiring current (no inventory/surface yet) pass; version/audits PASS. Data permission tests must assert real 0700/0600 modes/byte preservation/symlink/hardlink/unwritable handling; no partial/weak assertions.

#### Batch 4 — Updater authenticity verifier + C property harness (2 parallel, zero file overlap)

Dispatch **2 workers in parallel** (T4.1 Swift Preferences/tests only; T4.2 C/shell/Python only; no shared `build/` output: T4.1 compiles/verifies focused to unique `$TMPDIR`/existing staticlib without running `build-macos.sh` concurrently; T4.2 uses `build/c-abi-*`/`build/asan-target`/`build/tsan-target`):

- **T4.1** — `plan/T4.1-update-auth-verifier.md`
  Depends on T1.2 config constants, T2.1 staging base.
  Allowed paths: `MacOS/Preferences/UpdateAuthenticity.swift` (new), `UpdateChecker.swift`, `UpdateModels.swift`, `UpdateStrings.swift`, `UpdateCoordinator.swift`, `PreferencesStore.swift`, `PreferencesTabsExtra.swift`, `MacOS/Tests/KeyKeyUpdaterTests.swift`.
- **T4.2** — `plan/T4.2-c-abi-property-harness.md`
  Depends on T2.2 contract docs/header + T1.1 scripts.
  Allowed paths: `Tools/tests/kk_abi_property.c` (new), `Tools/tests/test_c_abi_property.py` (new), `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`.

**Batch 4 gate (coordinator runs after both settle; do not run heavy parallel builds inside workers)**:

```bash
python3 Tools/tests/test_c_abi_property.py
./Tools/run-c-abi-tests.sh
./Tools/run-c-abi-tests.sh --asan
./Tools/run-sanitizer-tests.sh asan
./Tools/run-sanitizer-tests.sh tsan
./Tools/build-macos.sh --package
python3 Tools/tests/test_release_docs.py
bash Tools/run-fixture-tests.sh
python3 Tools/check-version-consistency.py --repo-root .
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
```

Expected: C property harness covers all 61 symbols with deterministic seeding/failure output and passes normal+ASan; Rust+C ABI ASan gate passes (no `ASAN_OPTIONS=detect_leaks=1`); TSan mode builds/runs Rust tests + C property concurrency successfully (if genuine toolchain/runtime link blocker, escalate with exact evidence; do not skip); full package build compiles/runs update-auth verifier tests (`U-AUTH-*`, `U-UI-*`, `U-PLACE-05`) and existing Golden tests, unsigned mode/offline firewall/audits pass; all fixture suites plus new tests pass. Updater tests must prove statement fetched before manifest/installer, fail-closed/no-staging on every invalid case, zero network in unsigned mode, trilingual honest strings, staging 0700/0600.

#### Batch 5 — Platform capability guards + installer preflight/quarantine (2 parallel, zero file overlap)

Dispatch **2 workers in parallel** (T5.1 is the only Swift-source worker; T5.2 is shell/Perl/Python fixture only; per RULES T5.2 must not run `build-macos.sh` concurrently):

- **T5.1** — `plan/T5.1-platform-capability-guards.md`
  Allowed paths: `MacOS/Shared/KeyKeyPlatformGuards.swift` (new), `MacOS/IME/AppDelegate.swift`, `MacOS/IME/KeyKeyInputController.swift`, `MacOS/IME/FloatingBarPanel.swift`, `Package.swift` (system frameworks only if needed), `MacOS/Tests/KeyKeyM2PlatformGuardTests.swift` (new standalone), `MacOS/Tests/KeyKeyMacTests.swift` (only minimal old source-text assertions if refactor breaks; otherwise untouched).
- **T5.2** — `plan/T5.2-installer-preflight-quarantine.md`
  Allowed paths: `Packaging/macOS/scripts/postinstall`, `Packaging/macOS/scripts/preinstall`, `Packaging/macOS/Uninstall KeyKeyMac.command` (only if preserving/asserting behavior; no policy change), `Tools/tests/test_installer_scripts.py` (new).

**Batch 5 gate**:

```bash
bash -n Packaging/macOS/scripts/postinstall Packaging/macOS/scripts/preinstall
python3 -m py_compile Tools/tests/test_installer_scripts.py
python3 Tools/tests/test_installer_scripts.py
bash Tools/tests/test_release_pipeline.sh
./Tools/build-macos.sh --package
swift build
bash Tools/run-fixture-tests.sh
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
```

Expected: installer fixture suite passes static + temp/stub-tool cases (unsafe archives rejected before extraction, missing/invalid executable/Info.plist/symlink/poisoned staging binary never run, expected signing class `adhoc`/`developer-id` fail-closed, quarantine only post-validation app-internal staging, previous install untouched on failure, no sudo/Gatekeeper disable/agent kill, uninstaller preserve/purge, 0700 root repair); platform guard suite passes injected missing-symbol/TIS malformed/prefs/pasteboard/workspace/beep/badge/panel/tool fallbacks with no force-cast crashes and typing/UI usable; full package build passes legacy + new suites, unsigned mode/firewall/audits; all fixture suites pass; no network/fork tokens in new files.

#### Batch 6 — Swift bundle placement validator/deployer/marker (1 worker, sequential)

- **T6.1** — `plan/T6.1-bundle-placement-validator.md`
  Depends on T5.2 marker contract + T3.1 PlistStore permission changes + T4.1 staging hardening.
  Allowed paths: `MacOS/Shared/KeyKeyBundleValidation.swift` (new), `MacOS/Shared/PlistStore.swift` (`KeyKeyBundleDeployer` only), `MacOS/IME/main.swift` (`--deploy-bundle`/expected signing only), `Package.swift`, `Tools/build-macos.sh` (`-framework Security`, marker packaging/validation, `--install-user` 0700 staging/trap/`--expect-signing`), `Tools/release/verify-signed-artifacts.sh` (only if marker/mode honesty alignment needed; preserve behavior), `MacOS/Tests/KeyKeyM2InstallerPlacementTests.swift` (new standalone), `Tools/tests/test_release_pipeline.sh` (only marker/signing honesty fixture additions if needed).

**Batch 6 gate**:

```bash
bash -n Tools/build-macos.sh Tools/release/verify-signed-artifacts.sh
./Tools/build-macos.sh --package
cat dist/SIGNING_MODE
cat build/pkg-root/expected-signing-class.txt
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
bash Tools/tests/test_release_pipeline.sh
bash Tools/run-fixture-tests.sh
python3 Tools/check-version-consistency.py --repo-root .
```

Expected: package build compiles/links Security system framework and runs new `KeyKeyM2InstallerPlacementTests` (validator rejects missing/symlink/traversal/non-dir/missing executable/non-exec/invalid Info.plist/wrong identity/version/expected signature class before mutation; deployer preserves previous bundle on failure, atomic swap/rollback/EXDEV/cleanup; `--install-user` static/private staging/expected signing checks; signing-mode honesty) + legacy/M2 suites; `dist/SIGNING_MODE` = `unsigned-unnotarized`; `build/pkg-root/expected-signing-class.txt` = `adhoc`; sums/audits PASS; release-pipeline + all fixtures + version check PASS. Signed real Apple mode still not executed; stub/injected tests verify fail-closed Developer ID expectations.

#### Batch 7 — Swift FFI locking + boundary fuzz/concurrency tests (1 worker, sequential)

- **T7.1** — `plan/T7.1-ffi-locking-boundary-fuzz.md`
  Depends on T3.1 (wrapper permission hooks), T4.2 (C harness semantics), T2.2 contract docs.
  Allowed paths: `MacOS/Shared/KeyKeyEngineWrapper.swift`, `MacOS/Shared/KeyKeyWireDecoder.swift`, `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift` (new standalone).

**Batch 7 gate**:

```bash
./Tools/build-macos.sh --package
./Tools/run-c-abi-tests.sh
bash Tools/run-fixture-tests.sh
swift build
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
python3 Tools/check-version-consistency.py --repo-root .
```

Expected: package build passes new `KeyKeyM2BoundaryFuzzTests` (deterministic seeded wire/parser fuzz returns empty/default/no bogus committed content; shared-runtime serialized/separate runtime parallel/plist/phrase concurrency deterministic; misuse nil/destroyed/wrong-pairing/repeated cleanup safe at Swift level; no leaks/crashes) and legacy Golden/data/platform/placement/updater suites; C ABI smoke/property normal passes; all fixtures/audits/version pass. Note TSan Swift instrumentation is scheduled/triage per M2 test-infra constraints; normal/ASan Swift builds must pass and T8.1 lock audit checks static lock regions.

#### Batch 8 — FFI static audit + sync-guards artifacts (1 worker, sequential)

- **T8.1** — `plan/T8.1-ffi-static-audit-sync-guards.md`
  Depends on T2.2 docs, T4.2 C harness, T7.1 Swift locks/fuzz, T4.1/T4.2 artifacts.
  Allowed paths: `Tools/check-ffi-contract.py` (new), `Tools/tests/test_ffi_contract.py` (new), `Tools/sync-guards.py` (`REQUIRED_ARTIFACTS` only), `Tools/verify-sync-guards.py` (`REQUIRED_FORK_FILES`/artifact checks only), `Tools/tests/test_sync_guards.py`.

**Batch 8 gate**:

```bash
python3 -m py_compile Tools/check-ffi-contract.py Tools/tests/test_ffi_contract.py Tools/sync-guards.py Tools/verify-sync-guards.py Tools/tests/test_sync_guards.py
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/tests/test_ffi_contract.py
python3 Tools/tests/test_sync_guards.py
python3 Tools/verify-sync-guards.py --repo-root .
git diff --stat EngineRust
bash Tools/run-fixture-tests.sh
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
```

Expected: checker PASS (61 symbols parity/docs/C table valid+malformed/Rust/Swift family coverage/catch_unwind/Swift locks including independent allowlist); negative fixture tests fail naming offending file/symbol/site; sync-guard tests/verifier pass with new required artifacts; `EngineRust` diff empty (no direct edits); all fixture suites/audits PASS. If checker discovers genuine unlocked Swift call or missing coverage in current tree, report/escalate to owning task worker (do not loosen checker or edit forbidden source in coordinator).

#### Batch 9 — Release procedure, release materials, PR template, SYSTEM_KNOWLEDGE docs (1 worker, sequential)

- **T9.1** — `plan/T9.1-release-procedure-system-docs.md`
  Depends on all code/tests/tooling above (accurate commands/flags/contracts) and existing `docs/FFI_CONTRACT.md`/`SUPPLY_CHAIN.md`/`KEY_CUSTODY.md`.
  Allowed paths: `docs/RELEASE_PROCEDURE.md` (new), `docs/RELEASE_MATERIALS_M2.md` (new), `docs/PR_M2_DRAFT.md` (new), `docs/SYSTEM_KNOWLEDGE.md` (additive sections preserving 1–11).

**Batch 9 gate**:

```bash
test -f docs/RELEASE_PROCEDURE.md && test -f docs/RELEASE_MATERIALS_M2.md && test -f docs/PR_M2_DRAFT.md
for f in docs/RELEASE_PROCEDURE.md docs/RELEASE_MATERIALS_M2.md docs/PR_M2_DRAFT.md; do
  grep -q "Apple Developer" "$f" || echo "missing Apple blocker in $f"
  grep -q "upstream" "$f" || echo "missing upstream exclusion in $f"
  grep -q -i "draft" "$f" || echo "missing draft/no-release token in $f"
done
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
bash Tools/run-fixture-tests.sh
git diff --check
```

Expected: docs exist with required sections/commands/blockers/exclusions/version/draft boundaries; no global Gatekeeper disable flags/stale 114/107/fork tokens in new docs; `SYSTEM_KNOWLEDGE` sections 1–11 preserved + new fallback matrix/placement/permissions/doc index added; audit/fixtures pass. (Command/path existence is fully enforced by T12.1 after T10.1 creates inventory/surface scripts.)

#### Batch 10 — Test inventory, surface map, assertion cleanup, runner wiring, doc count corrections (1 worker, sequential)

- **T10.1** — `plan/T10.1-test-inventory-surface-wiring.md`
  Depends on all new test suites/tools (T1.1–T9.1) so inventory/surface map enumerates final surfaces.
  Allowed paths: `Tools/test-inventory.py` (new), `Tools/test-surface-inventory.py` (new), `Tools/test-surface-map.json` (new), `Tools/run-fixture-tests.sh`, `Tools/tests/test_test_harness.py`, `MacOS/Tests/KeyKeyMacTests.swift` (always-true assertion fixes only), `MacOS/Tests/KeyKeyUpdaterTests.swift` (always-true/no-op assertion fixes only), `Tools/ScreenshotGen.swift` (header comment/manual-only docs only), `README.md`/`README.en.md`/`ReleaseNotes.md`/`CONTRIBUTING.md`/`CONTRIBUTING.en.md` (minimal test-count/command corrections only), `docs/RELEASE_PROCEDURE.md` (only tiny flag alignment if required).

**Batch 10 gate**:

```bash
python3 -m py_compile Tools/test-inventory.py Tools/test-surface-inventory.py Tools/tests/test_test_harness.py
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root . --check-smoke
python3 Tools/tests/test_test_harness.py
python3 Tools/tests/test_release_docs.py
bash Tools/run-fixture-tests.sh
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
git diff --check
```

Expected: inventory derives source counts (126 Rust unit/12 ABI/5 Unicode + C harness/property 61-symbol table + Swift M2 suites + Python/shell suites), rejects stale 114/107 and doc mismatches; surface inventory maps every surface, rejects unlisted/missing/required-contract-manual-only, `ScreenshotGen.swift` manual-only typecheck smoke passes; assertion-hygiene scan zero matches in test sources; runner full invocation includes fixtures + verify-sync-guards + check-ffi-contract + inventory `--check-docs` + surface inventory; docs stale counts corrected truthfully within v1.1.3; all existing/new suites pass; audits clean.

#### Batch 11 — Public record docs truth pass (1 worker, sequential)

- **T11.1** — `plan/T11.1-public-record-docs.md`
  Depends on T10.1 counts/commands + T9.1 procedure/docs + all feature implementations.
  Allowed paths: `README.md`, `README.en.md`, `ReleaseNotes.md`, `CONTRIBUTING.md`, `CONTRIBUTING.en.md`, `AGENTS.md` (only if needed without weakening), `Packaging/macOS/Resources/{en,zh-Hans,zh-Hant}.lproj/{Welcome,Conclusion}.html`.

**Batch 11 gate**:

```bash
python3 Tools/tests/test_release_docs.py
python3 Tools/test-inventory.py --check-docs
python3 Tools/tests/test_ci_workflows.py
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
bash Tools/run-fixture-tests.sh
grep -rnE '114 Rust|114 項|\(114\)|\(107\)|Rust 單元測試 \(107\)|no separate project signing key|inactive.{0,40}hook|hook.{0,40}inactive|spctl --master-disable|spctl --global-disable|--master-disable|--global-disable' README.md README.en.md ReleaseNotes.md CONTRIBUTING.md CONTRIBUTING.en.md Packaging/macOS/Resources || true
git diff --check
```

Expected: existing `test_release_docs.py`/inventory pass (counts/required tokens/installer/renderer/channel); `test_ci_workflows` pass; docs truthfully describe M2 features/unsigned/signed distinction/data protection/CI supply chain/FFI/tests/platform/installer/blockers with bilingual parity and links; stale/gatekeeper-disable grep empty; no fork tokens outside allowlist (upstream audit PASS); all fixtures pass; no version bump/new version section.

#### Batch 12 — Release-doc consistency checks and final wiring (1 worker, sequential)

- **T12.1** — `plan/T12.1-release-doc-checks-final-wiring.md`
  Depends on T9.1/T10.1/T11.1 docs + all suites/workflows.
  Allowed paths: `Tools/tests/test_release_docs.py`, `Tools/tests/test_config_version.py`, `Tools/tests/test_render_notes.py`, `Tools/tests/test_ci_workflows.py`, `Tools/tests/test_test_harness.py`, `Tools/run-fixture-tests.sh`, `.github/workflows/*` (only minimal wiring alignment preserving pins/permissions/attestation/secret isolation/job split/clobber), docs/README/ReleaseNotes/CONTRIBUTING/installer HTML (only truthful alignment fixes if tests reveal required-token/command mismatch), `.gitignore` (verify/add generated build/dist/generated-config/private-key artifact ignores if needed).

**Batch 12 gate**:

```bash
python3 -m py_compile Tools/tests/test_release_docs.py Tools/tests/test_config_version.py Tools/tests/test_render_notes.py Tools/tests/test_ci_workflows.py Tools/tests/test_test_harness.py
python3 Tools/tests/test_release_docs.py
python3 Tools/tests/test_config_version.py
python3 Tools/tests/test_render_notes.py
python3 Tools/tests/test_ci_workflows.py
python3 Tools/tests/test_test_harness.py
bash Tools/run-fixture-tests.sh
python3 Tools/check-version-consistency.py --repo-root .
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/verify-sync-guards.py --repo-root .
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root .
git diff --check
```

Expected: all extended doc/config/renderer/workflow/harness checks pass positive+negative fixture matrices (procedure links/commands exist/match CI, blocker disclosures, bilingual README parity, stale-claim/global-disable/version-boundary rejection, renderer mode/fingerprint honesty, CI runner/suite wiring, .gitignore hygiene); all fixture suites/checks pass offline/secret-free and are listed in local command docs; canonical version `1.1.3`, no new version section/tag/release claim.

**Workspace hygiene between batches**: after each passing gate, inspect `git status --short`; remove only untracked build/temp artifacts via allowed cleanup? Coordinator must not write code but may verify no generated/secret artifacts are staged; if unexpected artifacts exist, ensure `.gitignore` covers intended build outputs (T12.1) and do not commit them. Commit intended batch changes per RULES git guidance; never commit `build/`/`dist/`/`EngineRust/target/`/generated config/keys.

### 3. FINAL VERIFICATION

After Batch 12 gate passes, run the complete final verification suite and inspect integrated diff. Coordinator must not modify code directly; if a check fails, dispatch the owning task worker to fix within scope/re-run gate, or escalate. If a required fix touches multiple scopes/forbidden files, escalate to owner/coordinator rather than bypassing.

1. **All unit/fixture/contract tests**
   ```bash
   cargo test --manifest-path EngineRust/Cargo.toml
   ./Tools/run-c-abi-tests.sh
   ./Tools/run-c-abi-tests.sh --asan
   ./Tools/run-sanitizer-tests.sh asan
   ./Tools/run-sanitizer-tests.sh tsan
   swift build
   bash Tools/run-fixture-tests.sh
   python3 Tools/tests/test_config_version.py
   python3 Tools/tests/test_audit_privacy_license.py
   python3 Tools/tests/test_render_notes.py
   bash Tools/tests/test_release_pipeline.sh
   python3 Tools/tests/test_release_docs.py
   python3 Tools/tests/test_ci_workflows.py
   python3 Tools/tests/test_sync_guards.py
   python3 Tools/tests/test_ffi_contract.py
   python3 Tools/tests/test_update_auth_tool.py
   python3 Tools/tests/test_c_abi_property.py
   python3 Tools/tests/test_installer_scripts.py
   python3 Tools/tests/test_test_harness.py
   ```
   Expected: all pass; no `ASAN_OPTIONS=detect_leaks=1` anywhere; TSan concurrency/property harness passes (or explicit escalated blocker, never silently skipped); no hangs (timeout wrapper bounds all tiers); new Rust unit counts unchanged 126 + 12 ABI + 5 Unicode; C property harness 61 symbols; M2 Swift suites/pass; no `#[ignore]`/always-true assertions for required contracts.

2. **Audits, consistency, inventory, surface, contracts**
   ```bash
   python3 Tools/check-version-consistency.py --repo-root .
   python3 Tools/audit-privacy-license.py --repo-root . --source-only
   python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
   python3 Tools/verify-sync-guards.py --repo-root .
   python3 Tools/check-ffi-contract.py --repo-root .
   python3 Tools/test-inventory.py --check-docs
   python3 Tools/test-surface-inventory.py --repo-root . --check-smoke
   ```
   Expected: all PASS; upstream-mode forbids fork tokens in generic/upstream-ready files; only allowlisted fork files/tests carry fork values; FFI contract 61 symbols parity/docs/C-table/lock audit PASS; inventory/counts/surface map truthful; sync guards required artifacts present and no EngineRust diff.

3. **Full unsigned package + artifact verification (E2E)**
   ```bash
   ./Tools/build-macos.sh --package
   cat dist/SIGNING_MODE
   cat build/pkg-root/expected-signing-class.txt
   (cd dist && shasum -a 256 -c SHA256SUMS.txt)
   python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist
   ```
   Expected: build succeeds (Rust/Golden/C-ABI/property/offline firewall/path hygiene/audits/new M2 suites); `dist/SIGNING_MODE` = `unsigned-unnotarized`; `build/pkg-root/expected-signing-class.txt` = `adhoc`; `.pkg` + `.dmg` + `SHA256SUMS.txt` produced and checksums verify; license/notices present in bundles/pkg/dmg and artifact audit PASS; `[UNSIGNED]` notice visible; no staging/temp leftovers. Real signed/notarized execution is **not** attempted (owner Apple credentials unavailable; stub/injected fail-closed tests cover signed paths). Offline-signed project-key release path also not executed with a real key (no real key in repo/CI; ephemeral-key fixture tests cover signing/verification/publish gate; document pending owner key custody/rotation rollout).

4. **CHECKLIST coverage review (`CL-01`..`CL-29`)** — confirm every row maps to passing tests/verifications or an explicitly documented credential-dependent pending item:

   | Row | Requirement / Owner tasks | Primary verification evidence |
   |---|---|---|
   | `CL-01` | Updater Req1 (statement verify/bind before staging; verified provenance/no auto-open) — T1.2, T1.3, T4.1 | `U-AUTH-01/02/03`, `U-UI-01`, `KeyKeyUpdaterTests`, config/tool fixtures, build |
   | `CL-02` | Updater Req2 (fail-closed missing/invalid/mismatch localized distinct guidance; no staging/no positive labels) — T4.1, T2.3 | `U-AUTH-02/04/05`, trilingual matrix, `test_render_notes`/docs checks |
   | `CL-03` | Updater Req3 (honest unsigned/unkeyed refusal, no checksum fallback, all locales; docs never claim signed) — T1.2, T4.1, T2.3, T11.1 | `U-AUTH-06/07`, `U-CONF-01`, `U-TOOL-*`, `R-CHECK-03`, build |
   | `CL-04` | Updater Req4 (offline keygen/fingerprint/sign/verify, custody/rotation, fixtures) — T1.3, T1.2 | `test_update_auth_tool.py` (`U-TOOL-01..05`), `test_config_version.py`, `docs/KEY_CUSTODY.md` |
   | `CL-05` | Updater Req5 (publish gate blocks configured key w/o valid statement, records mode, docs/UI honest) — T2.3, T3.2, T4.1, T11.1, T12.1 | `test_release_pipeline.sh` (`U-REL-01/02`), `test_render_notes`, `test_ci_workflows`, `test_release_docs` |
   | `CL-06` | Data Req1 (0700/0600 creation/replacement incl. temp/SQLite sidecars, no widening/special bits) — T3.1 | `KeyKeyM2DataPermissionTests` (`D-PERM-01..04`), full build/audits |
   | `CL-07` | Data Req2 (safe idempotent bounded migration preserving bytes/names, content usable, startup hook) — T3.1 | `D-MIG-01..04` (incl. `D-SQL-01`), `KeyKeyMacTests` updated, build |
   | `CL-08` | Data Req3 (symlink/hardlink/non-regular/immutable/ACL/residual non-destructive reporting) — T3.1 | `D-EDGE-01..05` temp fixtures, build |
   | `CL-09` | Data Req4 (isolated tests; docs truthful; installer 0700 repair; uninstaller preserve/purge) — T3.1, T5.2, T9.1, T11.1, T12.1 | `D-ISO-01`, `D-INST-01` (`test_installer_scripts.py`), docs checks, audits |
   | `CL-10` | CI Req1 (full-SHA action pins + comments/conf table; pinned stable/nightly/targets; no floating refs) — T3.2 | `test_ci_workflows.py` (`S-PIN-01..03`) positive/negative fixtures |
   | `CL-11` | CI Req2 (least-privilege permissions/secret isolation/persist-credentials/fork job split/`if: always()` cleanup) — T3.2 | `test_ci_workflows.py` (`S-PERM-01..04`) fixtures |
   | `CL-12` | CI Req3 (public provenance attestation fail-closed/exact subjects/trusted contexts; private honest notice/no claim; documented verify) — T3.2, T9.1 | `S-PROV-01..04`, `ci-attestation-support.py` fixtures, `test_release_pipeline.sh`, docs |
   | `CL-13` | CI Req4 (static checks reject mutable perms/secrets/cleanup/inputs/continue-on-error/runner/toolchain/provenance; docs fork boundary) — T3.2, T11.1, T12.1 | `S-DOC-01/02`, `S-TEST-01`, `test_ci_workflows` negative matrix, upstream audit |
   | `CL-14` | FFI Req1 (threading/ownership contract docs; Swift locks all accesses; concurrency normal/TSan; misuse safe Swift tests) — T2.2, T4.2, T7.1, T8.1 | `F-CON-01`, `F-LOCK-01..04`, `KeyKeyM2BoundaryFuzzTests`, `run-sanitizer-tests.sh tsan`, `check-ffi-contract.py` |
   | `CL-15` | FFI Req2 (malformed/extreme inputs safe/no crash/leak/silent corruption; caps) — T4.2, T7.1 | `F-PROP-01..04`, C property harness 61 symbols, Swift boundary fuzz, ASan/TSan |
   | `CL-16` | FFI Req3 (deterministic seeded property/fuzz reproducible, bounded/wired normal/ASan/TSan) — T4.2, T7.1, T8.1 | `F-PROP-05/06`, `F-AUD-02`, `test_c_abi_property.py`, runner/CI/docs |
   | `CL-17` | FFI Req4 (header/export parity 61, catch_unwind, per-family tests, lock/static audit, firewall) — T2.2, T4.2, T7.1, T8.1 | `F-AUD-01/03`, `check-ffi-contract.py` + `test_ffi_contract.py` negative fixtures, existing 126+12+5 |
   | `CL-18` | Test Req1 (every tier process-group timeout/visible exit 124, overrides, CI timeouts, no new deps) — T1.1, T10.1 | `T-TIME-01..04`, `test_test_harness.py`, script/workflow/doc wiring |
   | `CL-19` | Test Req2 (hermetic unique run root/env isolation, no real home/network, scoped cleanup/staging, concurrent safe) — T2.1, T3.1 | `T-ISO-01..04`, `test_test_harness.py`, `KeyKeyUpdaterTests`, build |
   | `CL-20` | Test Req3 (source-derived inventory counts vs docs; stale 114/107 corrected) — T10.1, T11.1, T12.1 | `T-INV-01..03`, `Tools/test-inventory.py --check-docs`, docs checks |
   | `CL-21` | Test Req4 (surface map/manual-only rationale+ScreenshotGen smoke; assertion hygiene; all suites wired CI/docs/runner) — T10.1, T12.1 | `T-SURF-01..03`, `T-WIRING-01`, `test_test_harness.py`, `test_ci_workflows.py` |
   | `CL-22` | Platform Req1 (probe/guard macOS integrations/TIS safe accessors/fallbacks with diagnostics) — T5.1 | `P-GUARD-01..04`, `KeyKeyM2PlatformGuardTests`, static guards, full build |
   | `CL-23` | Platform Req2 (validate-before-modify placement deployer/CLI/installer/updater, non-destructive failure, atomic rollback/cleanup) — T4.1, T5.2, T6.1 | `P-PLACE-01..05`, `KeyKeyM2InstallerPlacementTests`, `test_installer_scripts.py`, updater tests, build |
   | `CL-24` | Platform Req3 (honest signing mode/expected marker; signed fail-closed; scoped post-validation quarantine; no global Gatekeeper disable) — T2.3, T5.2, T6.1, T11.1, T12.1 | `P-SIGN-01..03`, `verify-signed-artifacts`/marker tests, renderer/docs checks |
   | `CL-25` | Platform Req4 (fallback matrix/future-OS risk/placement contracts docs; fixture/static tests; credential-free defaults) — T5.1, T5.2, T6.1, T9.1, T12.1 | `P-DOC-01/02`, `docs/SYSTEM_KNOWLEDGE.md` checks, fixture matrix, audits |
   | `CL-26` | Release Req1 (complete executable procedure linked, commands exist/match CI, rollback/clobber/maintainer boundaries) — T9.1, T12.1 | `R-PROC-01..03`, `test_release_docs.py` procedure existence/path/command/CI parity checks |
   | `CL-27` | Release Req2 (truthful M2 public docs/installer materials, stale claims removed, blockers disclosed, bilingual parity) — T9.1, T11.1, T12.1 | `R-DOC-01..04`, `test_release_docs.py`, inventory/count/stale checks, upstream audit |
   | `CL-28` | Release Req3 (exactly one draft PR against main, clean boundaries/no version bump/tag/release/secrets/artifacts; PR body evidence) — T9.1, T10.1, T11.1, T12.1, coordinator final step 6 | `R-PR-01..03`, draft PR created/checked via `gh`, version/audit/git hygiene checks |
   | `CL-29` | Release Req4 (automated checks block drift offline/secret-free and listed in local docs) — T12.1, T10.1, T3.2 | `R-CHECK-01..04`, extended test suites, `bash Tools/run-fixture-tests.sh`, docs commands |

   - **CL-01..CL-05 Updater** (`U-AUTH-01..07`, `U-UI-01..03`, `U-CONF-01..02`, `U-TOOL-01..05`, `U-REL-01..02`, `R-NOTE-01/02`, `R-CHECK-03/04`): `KeyKeyUpdaterTests.swift` (statement before manifest/installer, fail-closed binding/tamper/wrong-key/replay/oversize/no staging, unsigned zero-request refusal, trilingual guidance, verified fingerprint/asset/SHA/no auto-open, staging 0700/0600), `keykey-update-auth.swift` fixture tests ephemeral keys, `verify-release-assets.sh` gate fixtures, renderer/full build/artifacts. Pending external: real project signing key custody/rollout + offline-signed release publication (not code blocker; documented).
   - **CL-06..CL-09 Data permissions** (`D-PERM-01..04`, `D-MIG-01..04`, `D-EDGE-01..05`, `D-SQL-01`, `D-DOC-01`, `D-ISO-01`, `D-INST-01`): `KeyKeyM2DataPermissionTests.swift` fresh/replacement/migration/idempotence/ACL/symlink/hardlink/unwritable/immutable/SQLite sidecars/startup temp isolation; existing Golden tests; postinstall fixture 0700 repair/no user-data mutation/uninstaller preserve-purge; docs consistency tests; artifact/source audits.
   - **CL-10..CL-13 CI supply chain** (`S-PIN-01..03`, `S-PERM-01..04`, `S-PROV-01..04`, `S-DOC-01/02`, `S-TEST-01`): `test_ci_workflows.py` positive/negative fixture matrix (pins/toolchains/permissions/secret scoping/persist-credentials/cleanup/job split/untrusted input/continue-on-error/macos-latest/attestation subjects/needs/capability public-private), `ci-attestation-support.py` fixtures, `docs/SUPPLY_CHAIN.md` tokens/links, audit upstream mode. Real GitHub attestation execution depends on public repo/tag release CI (not run in contributor validation; static/fixture policy tests cover; honest platform limitation documented).
   - **CL-14..CL-17 Engine boundary** (`F-CON-01`, `F-LOCK-01..04`, `F-PROP-01..06`, `F-AUD-01..03`, `F-EXIST-01`): `docs/FFI_CONTRACT.md` all 61; `KeyKeyM2BoundaryFuzzTests.swift` concurrency/misuse/fuzz; `Tools/tests/kk_abi_property.c` deterministic seeded 61-symbol valid+malformed/concurrency under normal/ASan/TSan; `check-ffi-contract.py` parity/catch_unwind/docs/C table/family coverage/lock audit + negative fixtures; existing 126+12+5 tests.
   - **CL-18..CL-21 Test infrastructure** (`T-TIME-01..04`, `T-ISO-01..04`, `T-INV-01..03`, `T-SURF-01..03`, `T-WIRING-01`): timeout wrapper fixtures (fast pass/exit code/sleep/grandchild/env override/spaces), all tier wiring docs/scripts; hermetic runner/concurrent isolation/updater staging scoping; source-derived inventory/counts/stale claim rejection; surface map incl `ScreenshotGen.swift` manual-only typecheck smoke/assertion hygiene; single runner/CI/docs parity.
   - **CL-22..CL-25 Platform/installer** (`P-GUARD-01..04`, `P-PLACE-01..05`, `P-SIGN-01..03`, `P-DOC-01/02`): `KeyKeyM2PlatformGuardTests.swift` injected missing private symbols/malformed TIS/prefs/pasteboard/TIS statuses/workspace/beep/badge/panel/tool failures + static guard checks; `KeyKeyM2InstallerPlacementTests.swift` validator/deployer/marker/signing classes/rollback/cleanup; `UpdateChecker` staging placement tests `P-PLACE-05`; `test_installer_scripts.py` archive/bundle/signature/marker/quarantine/poison/no-sudo/uninstaller fixtures; `docs/SYSTEM_KNOWLEDGE.md` fallback matrix/placement contracts/static checks.
   - **CL-26..CL-29 Release readiness** (`R-PROC-01..03`, `R-DOC-01..04`, `R-PR-01..03`, `R-CHECK-01..04`): `docs/RELEASE_PROCEDURE.md` complete/linked/commands exist/match CI/blockers/maintainer boundaries; READMEs/ReleaseNotes/CONTRIBUTING/SYSTEM_KNOWLEDGE/installer HTML truthful M2/blockers/stale-claim removed/no premature release/version `1.1.3`; `test_release_docs.py`/`test_config_version.py`/`test_render_notes.py`/`test_ci_workflows.py`/`test_test_harness.py` negative/positive matrices; draft PR opened (step 6) with body evidence/blockers; `.gitignore`/git hygiene/no secrets/no generated artifacts. (See explicit `CL-01`..`CL-29` table above.)
   - **Hardware/platform pending notes** (not PR blockers per specs): real Apple Developer ID/notarization signed release and real signed/notarized artifacts remain externally blocked pending owner credentials; offline project-key custody/rotation rollout + local offline-signed publish pending maintainer; upstream PR to `keithligh/KeyKeyMac`/shared-core `keithligh/KeyKeyWin` explicitly excluded; scheduled Swift sanitizer/TSan Swift smoke remains scheduled/triage (blocking ASan + TSan Rust/C property harness verified); attestation real run only on public release CI; GitHub API/gh network operations may be unavailable in local validation and are honestly reported.

5. **Diff/repository hygiene**
   - `git branch --show-current` == `feature/keykeymac-m2-hardening`.
   - `git status --short` shows only intended tracked changes/commits; no `build/`, `dist/`, `EngineRust/target/`, `.build/`, `build/generated/`, `.codegraph`, `.apollo-toolkit`, temp test roots, private keys, `KeyKeyMac-UpdateAuth.json` outside temp/dist (dist ignored), or unrelated files committed/tracked.
   - `git diff --stat EngineRust` empty; `git diff --stat DataTables` empty; `Tools/BuildDatabase.py` unchanged; `DataTables/Relaxhk.cin` unchanged.
   - No secrets/tokens/cert blobs/private keys in repo/diff/docs/tests/fixtures; no `HarryW00`/fork secret names in generic upstream-ready files (audit upstream-mode PASS); `Tools/release-channel.conf` holds fork values (`owner=HarryW00`, `repo=KeyKeyMac`) with upstream export note and no active `update_public_keys` (default unsigned/unkeyed); fork-only files (`Tools/release-channel.conf`, `.github/workflows/ci-release-fork.yml`, fork README/ReleaseNotes values) listed/excluded/parameterized when preparing upstream PR to `keithligh/KeyKeyMac`.
   - Version consistency PASS with canonical `1.1.3`; no new `## KeyKey for macOS v` section in ReleaseNotes; no git tag/GitHub Release created; `git tag --list` no new M2 tag.
   - All `docs/plans/2027-01-01/keykeymac-m2/` docs stage committed separately from implementation commits; implementation batches committed cleanly.

6. **Commit, push, open/update draft PR, and report**
   - Commit any remaining approved verification-passing changes (per RULES git guidance; never commit generated artifacts/temp/secrets); confirm `git status --short` clean (ignored build/dist artifacts may remain untracked/ignored; do not stage them).
   - Ensure docs stage commit exists separately (if not committed earlier, commit only docs/plan/spec/design/checklist/architecture_diff/references/plan/PROMPT as a `docs: ...` commit before implementation commits or note ordering per repo history; if implementation already committed after docs stage as planned, verify history has docs commit separate).
   - Push branch to `origin` (fork `HarryW00/KeyKeyMac`) and create one **draft** PR against `main` if not already existing:
     ```bash
     git push -u origin feature/keykeymac-m2-hardening
     gh pr create --base main --head feature/keykeymac-m2-hardening --draft \
       --title "KeyKeyMac Milestone 2: offline trust, data privacy, and delivery hardening" \
       --body-file docs/PR_M2_DRAFT.md
     # if a draft PR already exists for this branch, update its body with gh pr edit --body-file docs/PR_M2_DRAFT.md
     ```
     Populate `docs/PR_M2_DRAFT.md`-derived PR body with actual verification evidence/commands/results, changed docs, remaining external blockers/exclusions; never merge/auto-merge; keep draft status; do not tag/release/version-bump. If `gh`/network/GitHub auth fails or is unavailable, do not fabricate; report exact blocker and PR/CI status honestly in final report/escalation.
   - Check PR/CI status (`gh pr view --json url,isDraft,state,statusCheckRollup`/`gh pr checks` if available); report draft PR URL and CI status (pending/running/passed/failed honestly; if CI is still running/pending, report that and do not claim success).
   - Final report to owner/coordinator: batch-by-batch gate results summary, files changed/high-level diff summary, full final verification results, draft PR URL + CI status, pending external prerequisite notes (Apple credentials/notarization, offline key custody/rotation rollout, excluded upstream PR, maintainer release steps), any escalated blockers/risks/unresolved failures. No open implementation questions should remain; if any test/check fails or a worker scope/design blocker remains, report it explicitly instead of claiming completion.
