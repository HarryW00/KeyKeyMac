# Reference: Bounded Test Runner, Hermetic Isolation, and Test Inventory

- **Verified**: 2027-01-01 locally on macOS 28.0 (arm64), Python 3.13.0, `/usr/bin/perl` present, `swiftc` Swift 6.2, `cargo`/`rustc` 1.98.1. `/usr/bin/timeout` exists on this host but is **not** assumed on stock macOS Command Line Tools installations (GNU coreutils not guaranteed).

## Timeout Mechanism Decision

- **Chosen**: repository-owned `Tools/run-with-timeout.py` using Python 3 stdlib only:
  - `subprocess.Popen(cmd, start_new_session=True)` (child becomes process-group leader).
  - `proc.wait(timeout=timeout_seconds)`; on `subprocess.TimeoutExpired`: `os.killpg(proc.pid, SIGTERM)`, wait grace e.g. 5s, then `os.killpg(proc.pid, SIGKILL)`, reap child, print `[TIMEOUT] <label> exceeded <N>s (phase=<phase>); terminated process group <pid>` to stderr, exit `124`.
  - Propagates child exit code otherwise (including signal codes); supports `--` command separation, paths with spaces/CJK/emoji, stdout/stderr passthrough, `--label`, `--phase build|test`, `--timeout <seconds>`.
  - Env overrides: `KEYKEY_TEST_TIMEOUT_SECONDS` (global test override), `KEYKEY_BUILD_TIMEOUT_SECONDS` (compile/build override), tier-specific `KEYKEY_TIMEOUT_<TIER>` (e.g. `KEYKEY_TIMEOUT_SWIFT_TESTS`, `KEYKEY_TIMEOUT_PYTHON_FIXTURES`, `KEYKEY_TIMEOUT_SHELL_FIXTURES`, `KEYKEY_TIMEOUT_SANITIZERS`).
  - No new dependency; works on macOS with `python3` (already required by `Tools/BuildDatabase.py`, build script, and fixture tests). `/usr/bin/perl` alarm fallback is not needed; do not rely on `timeout`/`gtimeout`.
- **Default bounds** (generous; documented in README/CONTRIBUTING and `Tools/test-timeouts.env`):
  | Tier | Phase | Default (s) |
  |---|---|---|
  | Rust unit tests (`cargo test --manifest-path EngineRust/Cargo.toml`) | test | 300 |
  | Rust build/compile (`cargo build`, Swift `swiftc`) | build | 900 |
  | C ABI smoke + property harness compile/run | build/test | 180 / 120 |
  | Swift Golden + boundary/updater tests run binary | test | 300 |
  | Each Python fixture suite | test | 60 |
  | Shell release-pipeline fixture suite | test | 180 |
  | Sanitizer Rust/C property tests | test | 1800 |
  | Swift sanitizer smoke (existing internal 120/30s) | test | 60 nested |
- CI retains `timeout-minutes` per job as defense-in-depth (30–90 min).
- Applied in: `Tools/build-macos.sh` (all cargo/swiftc/test invocations), `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `Tools/run-fixture-tests.sh`, `.github/workflows/*`, documented local commands (`README.md`, `README.en.md`, `CONTRIBUTING*.md`, `docs/RELEASE_PROCEDURE.md`).
- A hung test (RunLoop wait, async continuation, spawned process pipe, thread join) must be terminated as a process tree; wrapper tests assert child+grandchild PIDs dead after timeout.

## Hermetic Test Isolation Contract

| Concern | Baseline | Target |
|---|---|---|
| Temp root | `KeyKeyMacTests` uses `KeyKeyMacTests_<pid>` temp user root; many `NSTemporaryDirectory()` UUID fixtures; Rust tests use `std::env::temp_dir()` + pid names; updater tests scan all `KeyKeyMac-Update-*` in shared system temp | Runner creates unique per-invocation root `RUN_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/kk-test-run.XXXXXX")"` and sets `KEYKEY_TEST_ROOT`, `TMPDIR="$RUN_ROOT/tmp"`, `KEYKEY_USER_DIR="$RUN_ROOT/user"`, `KEYKEY_DATA_DIR="$RUN_ROOT/data"` (data copied/pointed read-only fixture), `KEYKEY_UPDATE_STAGING_ROOT="$RUN_ROOT/staging"`, `TZ=UTC`, `LC_ALL=en_US.UTF-8`, `LANG=en_US.UTF-8`; unsets conflicting `KEYKEYWIN_USER_DIR`/`KEYKEYWIN_DATA_DIR`. Cleans `RUN_ROOT` on exit (success/failure) unless `KEYKEY_KEEP_TEST_TMP=1`; diagnostics retention summary printed when kept. |
| Updater staging | `KeyKeyUpdateChecker.cleanupStaleStagingDirectories()` lists shared `FileManager.default.temporaryDirectory` for `KeyKeyMac-Update-*` and `try? removeItem` all matching dirs | Add injectable staging base (`KeyKeyUpdateChecker.stagingBaseDirectory()` resolving `KEYKEY_UPDATE_STAGING_ROOT` env override only for tests? Design: internal parameter/environment `KEYKEY_UPDATE_STAGING_ROOT` validated as absolute path; production default remains `FileManager.default.temporaryDirectory`; tests set per-run base; `cleanupStaleStagingDirectories(baseDir:)` and `cleanupStagingDirectory(containing:baseDir:)` only inspect/remove inside the resolved base; never scan/delete dirs owned by another run). Existing `U-DL-01` test updated to use per-run base; stale cleanup test uses its own base and marker. |
| Swift tests | Some `RunLoop` waits up to 10s; run binary directly; temp cleanup not guaranteed on failure | New `MacOS/Tests/KeyKeyTestIsolation.swift` helper (compiled into test binary) creates/cleans per-test temp dirs with `defer`; `KeyKeyMacTests` top-level main wraps run in `defer` cleanup; tests never use real `~/Library/Application Support/KeyKey` or preferences; source static audit forbids real-home path literals in tests (except assertions about docs). |
| Rust/engine temp paths | `std::env::temp_dir()` (respects `TMPDIR` on macOS) + pid names; repeated runs could collide if stale file left with recycled pid | Per-invocation `TMPDIR` guarantees unique root; existing pid-based names remain unique within a run; no EngineRust edits needed (read-only boundary). Parallel/concurrent runs each get own `TMPDIR`. Two concurrent suite executions tested in fixture test. |
| Network | Default suites offline; updater tests use mock transport; audit tests mock subprocess | Runner does not enable network; tests use mock transports; optional offline corpus only. |
| Real preferences/app | `KeyKeyUpdateCoordinator` opener injectable; some AppDelegate/TIS code touches real system state in tests? Ensure new tests inject fakes; existing golden tests may use NSWorkspace/panel objects but do not open installed app | New platform tests use injected `KeyKeyTISBackend`, `KeyKeyWorkspaceOpening`, `KeyKeySymbolLookup`, `KeyKeySoundBeeping`; no real TIS mutations, no real installed bundle mutations, no real preferences writes. |

## Test Inventory & Surface Coverage Design

### `Tools/test-inventory.py` (new, Python stdlib)

Derives counts from source (no external tools):
- **Rust unit tests**: count `#[test]` attributes in `EngineRust/src/**/*.rs`, ignoring commented-out code (strip comments via simple lexer, reusing pattern from `audit-privacy-license.py` or local helper); separately report `#[ignore]` and `#[cfg(test)]` module locations; current baseline 126.
- **Rust integration**: count `#[test]` in `EngineRust/tests/*.rs` per file (`ffi_abi_smoke.rs` = 12, `text_boundary_unicode.rs` = 5, plus any new guarded test files).
- **C harness cases**: parse structured table macros in `Tools/tests/kk_abi_smoke.c` and `Tools/tests/kk_abi_property.c` (e.g. `KK_CASE("name", fn)` entries / `ARRAY_LEN`); report count per file.
- **Swift suites/sections**: parse test registration markers in `MacOS/Tests/KeyKeyMacTests.swift`, `KeyKeyUpdaterTests.swift`, `KeyKeyBoundaryFuzzTests.swift` (e.g. `func runXxxTests()` invoked from `runAllTests`, and test ID strings matching `[A-Z]+-[A-Z]+-[0-9]{2}`); report sections and IDs; reject empty/duplicate IDs.
- **Python fixture suites**: enumerate `Tools/tests/test_*.py` files (sorted) and count `def test_` methods per file via AST (stdlib `ast` module, ignores comments/strings).
- **Shell fixture suites**: enumerate `Tools/tests/test_*.sh` and count `run_*_case`/`pass`? Report file list + static case markers; minimum list.
- **Docs claim check** (`--check-docs`): reads `README.md`, `README.en.md`, `CONTRIBUTING.md`, `CONTRIBUTING.en.md`, `ReleaseNotes.md`, `docs/RELEASE_PROCEDURE.md`; enforces:
  - exact Rust unit count token (e.g. `126`) wherever documented (patterns: `Rust 測試 (126 單元 + 12 ABI + 5 Unicode)`, `Rust 測試`, `"126 Rust"`, `"126 個"`, etc. — define explicit required tokens per file);
  - absence of stale counts `107`, `114` in current claims;
  - every documented suite count/list matches discovered files/suites;
  - docs list every fixture suite name or the single runner command (`Tools/run-fixture-tests.sh`).
- Output human summary + optional `--json`; exit nonzero naming file/claim on mismatch. Wired into `Tools/run-fixture-tests.sh` and CI.

### `Tools/test-surface-inventory.py` + `Tools/test-surface-map.json` (new)

- Enumerates repository surfaces:
  - Shipped/compiled Swift sources under `MacOS/IME`, `MacOS/Preferences`, `MacOS/Shared`;
  - Tools: `Tools/*.py`, `Tools/*.sh`, `Tools/release/*`, `Tools/tests/*`, `Tools/*.swift`;
  - Packaging scripts: `Packaging/macOS/scripts/*`, `Packaging/macOS/Uninstall KeyKeyMac.command`;
  - Engine integration tests `EngineRust/tests/*`.
- `Tools/test-surface-map.json` maps every discovered path to one of:
  - `{"type":"automated","suites":["..."]}` (covered by listed test suite / build step / CI job), or
  - `{"type":"manual-only","rationale":"...","command":"...","smoke":"swiftc -typecheck ..."}`.
- Fails if any surface is unlisted, or map references a missing path, or `automated` suite doesn't exist/wired in `Tools/run-fixture-tests.sh`/CI, or `manual-only` lacks rationale + reproducible command. Required contracts (build, updater, installer, privacy, ABI) cannot be `manual-only` (explicit denylist check).
- Disposition for `Tools/ScreenshotGen.swift`: keep as **manual-only visual generator** with rationale ("generates README screenshots for visual review; non-deterministic UI rasterization not suitable for golden CI") + reproducible manual command in map/docs + deterministic compile/typecheck smoke (`swiftc -typecheck -sdk "$(xcrun --show-sdk-path)" MacOS/Shared/KeyKeyIconRenderer.swift Tools/ScreenshotGen.swift -framework AppKit -framework CoreGraphics -framework CoreText` — verify exact framework set in implementation) invoked by `Tools/tests/test_test_harness.py` or `build-macos.sh`/CI. If typecheck is flaky, document alternative; removal allowed if owner prefers, but keep+smoke chosen to preserve screenshot workflow.

### Suite wiring

- New `Tools/run-fixture-tests.sh`: discovers/executes every `Tools/tests/test_*.py` and `test_*.sh` via `Tools/run-with-timeout.py` (per-suite timeout), then `Tools/verify-sync-guards.py`, `Tools/test-inventory.py --check-docs`, `Tools/test-surface-inventory.py`; nonzero on any failure with suite name; accepts optional suite args for local focus.
- `ci-release.yml` and `ci-release-fork.yml` invoke `Tools/run-fixture-tests.sh` instead of hardcoded loops (static test verifies every `Tools/tests/test_*` exists in runner discovery and CI invokes runner; docs list the same command).
- `Tools/build-macos.sh` invokes `Tools/run-with-timeout.py` around cargo/swiftc/test binary/C harness; `Tools/run-c-abi-tests.sh` invokes property harness with timeout; `Tools/run-sanitizer-tests.sh` wraps Rust/C/Swift sanitizer invocations.
- Remove/flip always-true assertions: static audit in `test_test_harness.py` rejects `expect(true,`/`XCTAssertTrue(true)`/`assert True`/`if true:` no-op assertions in `MacOS/Tests/` and `Tools/tests/`; existing occurrences (`KeyKeyMacTests.swift:190,224`, `KeyKeyUpdaterTests.swift:254,834`) must be replaced with observable assertions or explicitly justified (e.g., convert cleanup-safe test to assert path absence again; failure-matrix label test to assert expected failure category/detail). No silently skipped tests; `#[ignore]` reported separately.

## Documentation URLs

- GitHub Actions job/step timeouts (`timeout-minutes`): https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idtimeout-minutes
- Cargo test (`--test-threads`, ignored tests): https://doc.rust-lang.org/cargo/commands/cargo-test.html
- Python `subprocess` timeout / process groups: https://docs.python.org/3/library/subprocess.html#subprocess.Popen · https://docs.python.org/3/library/os.html#os.killpg
- Rust test harness / ignored tests: https://doc.rust-lang.org/rustc/tests/index.html
