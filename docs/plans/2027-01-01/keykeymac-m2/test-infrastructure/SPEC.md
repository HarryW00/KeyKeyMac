# Spec: Reliable Test Harness, Timeouts, Isolation, and Truthful Coverage

- **Date**: 2027-01-01
- **Feature**: Reliable Test Harness, Timeouts, Isolation, and Truthful Coverage
- **Batch**: keykeymac-m2 (group 5 of 7)

## Goal
Make the local and CI test harness deterministic, isolated, and time-bounded so hangs or leaked state cannot stall or corrupt pipelines, close known coverage and dead-surface gaps, and ensure documented test counts and coverage match the actual suite.

## Scope

### In Scope
- Bounded execution time for every test tier in local and CI commands: Rust unit/integration tests, C ABI harness, Swift `KeyKeyMacTests`/`KeyKeyUpdaterTests`, Python fixture suites, shell release-pipeline tests, and sanitizer runs; a hung test must fail visibly with a non-zero exit and terminate its child/test process tree instead of stalling the job.
- Hermetic test isolation: every test run uses a unique temporary root, clean environment, and deterministic locale/timezone assumptions; no test reads or writes real user data (`~/Library/Application Support/KeyKey`), real preferences, real installed app bundles, or network; no test's cleanup scans/deletes another concurrent run's staging/temp artifacts; temporary files are removed even on failure (bounded retention if diagnostics needed).
- Fixing the known shared-staging/isolation hazards in updater and golden tests (e.g., global `KeyKeyMac-Update-*` scanning in `updaterStagingDirs()`/`cleanupStaleStagingDirectories()` and pid-named temp dirs) so parallel/concurrent local runs cannot interfere.
- A truthful, automated test inventory and coverage record: actual counts of Rust unit tests, Rust integration/ABI/Unicode tests, C harness/ABI cases, Swift golden/updater/uniboundary tests, and Python/shell suites derived from the source, checked against README/CONTRIBUTING/ReleaseNotes statements so stale claims (for example the current ReleaseNotes "114 Rust unit tests" versus the actual 126+) are corrected.
- Resolving dead/untested surfaces: inventory shipped/compiled/tooling surfaces that are not exercised by build, CI, or tests (observed candidate: `Tools/ScreenshotGen.swift`, which is not invoked by build/CI/tests) and either cover them with a deterministic check/smoke test, document the intentional manual-only status, or remove dead code; eliminate flaky/no-op/always-true assertions and un-wired suites.
- Wiring every test suite and new M2 suite into the documented local command set and CI so docs, CI, and actual execution agree.

### Out of Scope
- Replacing the Golden/Swift test architecture or rewriting the Rust engine/UI.
- Adding third-party test frameworks (XCTest server, Python pytest, Swift Testing packages, coverage SaaS) or external coverage services.
- Requiring live network access or downloading external corpora during default/PR tests (offline server build stays optional/documented).
- Achieving a numeric line-coverage percentage target or adding instrumentation that slows release builds; the goal is truthful contract/surface coverage and test reliability.
- Making scheduled sanitizer jobs blocking on every pull request (they remain optional scheduled triage as established in Milestone 1), though their failures stay visible.
- Changing app behavior, signing/notarization, version numbers, or release publication in this milestone.

## Functional Behaviors (BDD)

### Requirement 1: Every test tier is time-bounded and fails visibly on hangs
**GIVEN** a developer runs the documented local test commands or CI executes any test job
**WHEN** a Rust test, C harness, Swift golden/updater test, Python fixture suite, shell fixture test, or sanitizer test hangs, spins, or waits indefinitely on a RunLoop/async/pipe
**THEN** an outer bounded timeout terminates the stuck process tree, exits non-zero, and reports which suite/command timed out so the run/CI check fails instead of stalling the job
**AND** normal test runs finish under the configured bounds (with generous defaults and optional override for slow developer machines), CI job timeouts remain as defense-in-depth, and timeout wrappers work on macOS with the repository's standard tooling and no new third-party dependencies

**Uncertainty Level**: Known

### Requirement 2: Test execution is hermetic and safe under concurrent runs
**GIVEN** one or more local or CI test runs execute in parallel on the same machine and the host already has real KeyKey user data/preferences/installed app/temp staging artifacts
**WHEN** the test suites run
**THEN** each run uses a unique temporary root for user/data/preferences/staging artifacts, sanitizes/overrides environment variables that could redirect writes (`KEYKEY_USER_DIR`, `KEYKEY_DATA_DIR`, `TMPDIR` behavior, locale/timezone), never touches the real home/Application Support/Network, and cleans up its own temporary files on success and failure
**AND** updater staging cleanup/assertions only inspect or remove artifacts owned by the current test run (no global deletion of another concurrent run's `KeyKeyMac-Update-*` directories), Rust/Swift temp paths cannot collide across repeated/parallel runs, and the test suite passes reliably when executed twice concurrently or back-to-back

**Uncertainty Level**: Known

### Requirement 3: Documented test counts and surface coverage match reality
**GIVEN** the repository's test sources, build scripts, CI workflows, and documentation
**WHEN** the automated test-inventory/coverage check and documentation consistency tests run
**THEN** a single verifiable inventory derives actual counts from the test sources (currently 126 Rust unit tests, 12 ABI integration tests, 5 Unicode boundary tests, Swift golden/updater/unicode-boundary sections, and Python/shell fixture suites) and compares them with every documented count/claim in `README.md`, `README.en.md`, `CONTRIBUTING*`, and `ReleaseNotes.md`
**AND** stale/incorrect claims (such as ReleaseNotes reporting 114 Rust unit tests while the suite has 126) fail the check and are corrected, so documentation statements and actual executed suites remain truthful

**Uncertainty Level**: Known

### Requirement 4: Dead or untested surfaces are resolved and all suites are wired
**GIVEN** the compiled/packaged surfaces and tools in the repository
**WHEN** the coverage/surface audit runs
**THEN** every shipped source file and helper tool is listed with its covering test/CI step or a documented intentional manual-only rationale; unexplained dead/unreferenced/untested surfaces (for example a generator such as `Tools/ScreenshotGen.swift` that no build/CI/test command invokes, or compiled-only UI/helper paths with no contract test) are either covered by a deterministic test/smoke build, documented as manual-only with a reproducible check, or removed
**AND** every test suite (including every new M2 suite and `Tools/verify-sync-guards.py`) is invoked by the documented local command list and CI, tests do not contain silently skipped/always-true assertions for required contracts, and documentation lists commands that actually exist and match CI

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: tests run as the local user only with no sudo/root, no signing secrets, no write scopes on GitHub, and no access to another account's home; CI test jobs stay read-only (except explicit publish/attestation jobs in sibling spec); test fixtures never include real credentials or personal data; generated artifacts/logs do not embed host `/Users/` paths or secrets.
- **Data boundaries**: temporary roots must handle paths with spaces/CJK/emoji, long paths, pre-existing stale files from crashed runs, low disk space, read-only parents, and file-descriptor/process leaks; timeout tests must cover both fast refusal and mid-operation hangs (RunLoop waits, async continuations, spawned `process` pipes, thread joins); inventory parsers must not be fooled by commented-out tests, `#[ignore]`/skipped cases (must be reported separately), duplicate names, or test helper assertions.
- **External dependency anomalies**: missing Command Line Tools/Xcode/SwiftPM behavior differences, Rust target/toolchain absence, `timeout`/watchdog tool availability differences on macOS, CI runner image changes, filesystem case-insensitivity, timezone/locale variations, and unavailable network/corpus downloads must be handled with clear diagnostics; default tests run offline; sanitizer setup failures fail their own job visibly without making default PR tests hang or silently pass.
- **Abuse and invalid state transitions**: tests creating files outside their temp root or mutating real preferences; a crashed previous test leaving a stale staging directory that blocks/affects the next run; two concurrent test binaries using the same pid-like name; an assertion helper that increments pass count despite skipped execution; a timeout wrapper killing the parent but leaving orphan child processes/pipe writers; a test that relies on a fixed wall-clock time or sleep race; and a suite accidentally removed from CI while docs still claim it runs must be prevented or detected by tests/checks.
- **Failure handling**: a hung test, timeout, cleanup failure, inventory/doc mismatch, uncovered surface, or unwired suite must exit non-zero and identify the offending suite/file/claim; temporary artifacts owned by the failed run must be summarized or cleaned deterministically without deleting other runs' data; flaky tests must be fixed or quarantined explicitly with a tracked reason rather than retried silently; documentation must be updated in the same change whenever counts, commands, or suite wiring change.

## Clarification Questions

None open. The owner pre-authorized the recommended safe choices, recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: Timeout Mechanism and Default Bounds
- **Background**: macOS does not guarantee GNU `timeout` on a stock Command Line Tools-only machine; current build/CI scripts invoke Swift test binaries and Python suites without per-suite deadlines, and only sanitizer Swift runs have Python subprocess timeouts.
- **Impact**: Determines whether a portable watchdog helper is needed and how long legitimate slow tests (Rust build/first Swift compile vs runtime test) may take.
- **Recommendation**: Provide a small repository-owned macOS-compatible watchdog wrapper (using `/usr/bin/perl` alarm/exec or Python `subprocess.run(timeout=...)`, both system-installed) that kills the child process group on timeout; distinguish build/compile timeout from test-execution timeout with generous defaults and environment overrides, and document local usage.
- **Owner-Accepted Decision**: Add a portable bounded-timeout wrapper applied to every test tier in build/CI/local commands, with configurable defaults and visible nonzero timeout diagnostics; no new third-party dependency.
- **Status**: Resolved — folded into Scope, Requirement 1, and Error/Edge external/failure handling; no open question.

### Resolved: How to Handle Dead/Untested Surfaces Such as `Tools/ScreenshotGen.swift`
- **Background**: `Tools/ScreenshotGen.swift` generates README screenshots but is not referenced by `Tools/build-macos.sh`, CI, or fixture tests; other surfaces may be similarly compile-only. The task requires "dead or untested surfaces are resolved" without rewriting the UI or adding heavy frameworks.
- **Impact**: Determines whether a manual-only generator is removed, smoke-tested, or documented, and how strict the coverage audit is for UI code that cannot be meaningfully unit-tested.
- **Recommendation**: Track every surface in an inventory; add a deterministic smoke compile/build check (or verify its outputs) for tools that must remain, remove genuinely dead/duplicated code, and allow an explicit documented manual-only rationale only for visual generators/manual QA flows with reproducible commands; never mark required contracts (build, updater, installer, privacy, ABI) as manual-only.
- **Owner-Accepted Decision**: Resolve unreferenced tools/code by covering with a deterministic smoke check, documenting an explicit manual-only rationale with command, or removing them; required safety/packaging/updater/ABI contracts must remain automated.
- **Status**: Resolved — folded into Scope, Requirement 4, and Error/Edge data/failure handling; no open question.

### Resolved: ReleaseNotes Test-Count Edits Within Contributor Constraints
- **Background**: `CONTRIBUTING.en.md`/`AGENTS.md` say contributors do not edit `ReleaseNotes.md` before maintainer release time, yet the milestone explicitly scopes release-readiness documentation and the current ReleaseNotes states 114 Rust unit tests while the suite has 126.
- **Impact**: Determines whether stale counts in ReleaseNotes are corrected as scoped release-readiness documentation or only in README/CONTRIBUTING.
- **Recommendation**: Treat truthful test-count/doc corrections as scoped release-readiness documentation (no version bump, tag, or release), correcting stale statements consistently across READMEs, CONTRIBUTING, ReleaseNotes, and the inventory check.
- **Owner-Accepted Decision**: Correct stale test-count/coverage statements across documentation as scoped release-readiness changes without bumping version or publishing; maintainer still owns final release notes at release time.
- **Status**: Resolved — folded into Scope (In/Out), Requirement 3, and Error/Edge failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `Tools/build-macos.sh` — invokes `cargo test` (line ~81), C ABI harness (`Tools/run-c-abi-tests.sh`, line 249), compiles and directly runs `"$UNIV_DIR/KeyKeyMacTests"` (lines 251–271) with no timeout; test counts documented near lines ~289–328 in README equivalents.
  - `MacOS/Tests/KeyKeyMacTests.swift` — `expect`/global `gPassed`/`gFailed` (lines 104–113), `runUnicodeBoundaryTests()` (132–230), `runAllTests` (231–239), per-run temp user root `KeyKeyMacTests_<pid>` (233), many `NSTemporaryDirectory()` UUID fixtures, RunLoop waits/sleeps (e.g., 5358–5649, 5767–6110), summary/exit (6225–6234).
  - `MacOS/Tests/KeyKeyUpdaterTests.swift` — `updaterAwait`/`updaterWaitUntil` only bounded 5/10s loops (lines 88–105), `updaterStagingDirs()` scans the shared system temp directory filtering `KeyKeyMac-Update-` (130–139), tests call global `cleanupStaleStagingDirectories()` (809, 839, 1345), transport mocks/timeouts (236–279).
  - `EngineRust/tests/ffi_abi_smoke.rs`, `EngineRust/tests/text_boundary_unicode.rs`, `EngineRust/src/*.rs` unit tests — count baseline (126 unit, 12 ABI, 5 Unicode); Rust unit tests use `std::env::temp_dir()` with process-id names (e.g., `atomic_io.rs:152`, `engine.rs` many sites, `user_db.rs`, `macos_ffi.rs:845/868/939`).
  - `Tools/tests/test_ci_workflows.py`, `test_config_version.py`, `test_audit_privacy_license.py`, `test_render_notes.py`, `test_release_docs.py`, `test_sync_guards.py`, `test_release_pipeline.sh`, `Tools/verify-sync-guards.py` — fixture suites wired in `.github/workflows/ci-release.yml` (lines ~61–68) and `ci-release-fork.yml` (~118–125) with no outer per-suite timeouts.
  - `Tools/run-sanitizer-tests.sh` — existing Python `subprocess.run(..., timeout=120/30)` model (lines 134–158).
  - `Tools/ScreenshotGen.swift` — 879+ lines, generates README screenshots, not referenced by `Tools/build-macos.sh` or `.github/workflows/*` or test suites.
  - `README.md` / `README.en.md` (lines 289–325), `ReleaseNotes.md` (lines 29, 39 say 114), `CONTRIBUTING.md` / `CONTRIBUTING.en.md` (lines 55–65) — documented commands and counts.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - Current actual test declarations total 126 Rust unit tests (`#[test]` across `EngineRust/src`), 12 ABI integration tests (`EngineRust/tests/ffi_abi_smoke.rs`), and 5 Unicode boundary tests (`EngineRust/tests/text_boundary_unicode.rs`); READMEs state 126+12+5 but `ReleaseNotes.md` still says 114 in both languages.
  - `KeyKeyUpdaterTests.updaterStagingDirs()` and `cleanupStaleStagingDirectories()` inspect/delete `KeyKeyMac-Update-*` under the shared system temp directory, which can interfere with a concurrent local test run or user temp content; `KeyKeyMacTests` uses a pid-named temp user directory and several UUID temp dirs without an outer run timeout.
  - `Tools/build-macos.sh` runs the Swift golden test binary directly with no watchdog, and Python/shell fixture suites in CI are also unbounded at the command level (only job-level `timeout-minutes` exists).
  - `Tools/ScreenshotGen.swift` is not invoked by any build/CI/test command; `Tools/IconGen.swift` and `Tools/LicenseGen.swift` are built and used by `Tools/build-macos.sh`.
- **Official docs**:
  - GitHub Actions job/step timeouts and `timeout-minutes`: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idtimeout-minutes
  - Rust `cargo test` documentation (test harness/`--test-threads`, ignored tests): https://doc.rust-lang.org/cargo/commands/cargo-test.html
  - Python `subprocess.run(timeout=...)`: https://docs.python.org/3/library/subprocess.html#subprocess.run
  - macOS `ulimit`/`perl alarm`/`kill` process-group management: `man 2 alarm`, `man 2 kill`
  - Swift `XCTest`/SPM testing overview: https://www.swift.org/documentation/package-manager/
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — test infrastructure/coverage scope, error handling, success criteria, constraints.
  - `docs/plans/2026-12-31/keykeymac-hardening/qa-foundation/SPEC.md` — prior sanitizer/ABI/Unicode test foundation to preserve and extend.
  - `docs/SYSTEM_KNOWLEDGE.md` — test/reader references and constraints that tests must keep exercising.
  - `AGENTS.md`, `CONTRIBUTING.en.md` — contributor rules and build/test quickstart that must match reality.
