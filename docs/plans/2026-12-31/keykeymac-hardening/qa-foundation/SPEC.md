# Spec: QA Foundation for the Rust C ABI, Sanitizers, and String Boundary Safety

- **Date**: 2026-12-31
- **Feature**: QA Foundation: C ABI Smoke Tests, Sanitizer Checks, and String-Slicing Boundary Fix
- **Batch**: keykeymac-hardening (group 3 of 4)

## Goal
Turn the Rust engine's C ABI boundary and string-handling boundaries into continuously verified safety contracts by adding smoke-level C ABI tests, sanitizer checks in CI, a fix for the identified string-slicing boundary defect, and a locally reproducible regression gate that keeps all existing engine, UI, and packaging checks green.

## Scope

### In Scope
- Two-layer smoke-level C ABI tests around `EngineRust/src/ffi.rs` and `include/keykey_engine_ffi.h`: (a) Rust integration tests calling the exported `extern "C"` symbols for malformed pointers, invalid/empty UTF-8, buffer-free, wire-decoding and panic-containment cases, plus (b) a small C harness compiled against `include/keykey_engine_ffi.h` and linked to the static library, run in CI and locally.
- Memory-safety sanitizer checks wired into CI and documented for local reproduction: a blocking pull-request AddressSanitizer job on a pinned compatible nightly toolchain covering Rust engine tests plus C ABI smoke tests, and an optional scheduled job for ThreadSanitizer and Swift/Clang AddressSanitizer/UndefinedBehaviorSanitizer coverage.
- Fixing the identified string-slicing boundary defect plus a targeted audit of every user-controlled byte-index string slice (FFI boundary decoding, path normalization, `.plist`/`.cin`/custom phrase parsing, Cantonese/Pinyin segmentation, OneKey query prefixes), fixing unguarded sites with failing-first Unicode regression tests.
- Keeping existing Rust unit tests, Swift/AppKit golden tests, `swift build`, database cooking, package structure/uninstaller checks, offline firewall/path hygiene, and checksum validation green and blocking in CI.
- Documenting the contributor-facing local commands that match CI for default unsigned pull-request checks, including the C harness build/run and ASan command.

### Out of Scope
- Rewriting the engine, the C ABI, or the wire format; adding new typing/input-method features.
- Replacing the existing Golden verification suite or the packaging pipeline.
- Making sanitizer runs a substitute for functional golden tests; sanitizers supplement the existing suites.
- Making ThreadSanitizer or Swift/Clang ASan/UBSan runs mandatory blocking pull-request checks in this milestone; they are optional scheduled coverage until proven stable.
- Adding Apple signing credentials or fork release-channel behavior (covered by sibling specs).
- Performance benchmarking or fuzzing infrastructure beyond the targeted boundary regression tests required here.

## Functional Behaviors (BDD)

### Requirement 1: Two-layer C ABI smoke tests exercise the exported boundary contracts
**GIVEN** the C ABI header `include/keykey_engine_ffi.h` and the `#[no_mangle] extern "C"` exports in `EngineRust/src/ffi.rs`
**WHEN** the C ABI smoke test suite runs in CI and locally
**THEN** the Rust integration layer directly calls representative exported functions from memory/diagnostics, runtime lifecycle, session lifecycle, phrase/plist bridge, and `kk_bytes_free`, verifying valid calls produce their documented success or empty-result behavior, returned `KkBytes` payloads decode with the deterministic little-endian schema, and every returned buffer can be freed exactly once
**AND** for every exercised family the Rust layer tests null handles/pointers, zero lengths, embedded NUL or invalid/overlong UTF-8 input bytes, truncated/oversized wire-like inputs where caller-controlled, and repeated destroy/free paths, confirming the call returns the documented safe fallback or error without panicking, aborting, or unwinding across the C boundary
**AND** a small C harness compiled against `include/keykey_engine_ffi.h` and linked to the built static library exercises the same representative families from a real C caller, catching header/export drift and C call-site ABI mismatches, and both layers run in the CI QA/build job and via documented local commands

**Uncertainty Level**: Known

### Requirement 2: Blocking PR AddressSanitizer job and optional scheduled sanitizer coverage
**GIVEN** a pull request or push to the main/tag workflow
**WHEN** the CI QA job runs the Rust engine tests and both C ABI smoke test layers under the pinned compatible nightly AddressSanitizer toolchain
**THEN** any AddressSanitizer-detected memory error, invalid access, or runtime undefined-behavior finding causes the job to exit non-zero, be reported as a failed check, and block the pull request/release from being considered complete
**AND** the blocking AddressSanitizer job runs against the same repository inputs as the normal engine tests, does not require signing secrets, installs/uses the pinned nightly toolchain deterministically, and its exact local reproduction command is documented for contributors
**AND** ThreadSanitizer and Swift/Clang AddressSanitizer/UndefinedBehaviorSanitizer coverage runs in an optional scheduled job (not required for every pull request) whose failures remain visible and are triaged rather than silently ignored

**Uncertainty Level**: Known

### Requirement 3: String-slicing boundary defect and user-controlled byte-slice audit are fixed with failing-first Unicode tests
**GIVEN** user-controlled text and path inputs containing multibyte Unicode (CJK, HKSCS Plane-2 characters such as `𨋢`, emoji with surrogate pairs, combining marks, mixed ASCII/CJK strings, and unusual directory names)
**WHEN** the affected engine parsing, path, query, or UI boundary logic processes those inputs
**THEN** no panic, abort, invalid UTF-8 boundary slice, or incorrect byte-boundary behavior occurs; the result is either the correct output or a documented safe fallback
**AND** the identified defect (when its exact site is known) and every unguarded user-controlled byte-index string slice found by the targeted audit — covering FFI boundary decoding, path normalization, `.plist`/`.cin`/custom-phrase parsing, Cantonese/Pinyin segmentation, and OneKey query prefixes — is fixed with a regression test that fails on the pre-fix behavior and passes after the fix
**AND** additional boundary cases cover empty/single-byte/max-length/mixed-script inputs, and all existing Cantonese, Pinyin, Cangjie, and Golden behaviors remain green

**Uncertainty Level**: Known

### Requirement 4: Existing engine, UI, and package checks stay green and reproducible
**GIVEN** a contributor changes engine, shared Swift, preferences, packaging, or CI files
**WHEN** the documented local check suite or the CI `build-and-test` workflow runs
**THEN** all existing Rust unit tests (the 114-test baseline plus new tests), `swift build`, `Tools/build-macos.sh --package` (including the Golden `KeyKeyMacTests`, offline IME firewall symbol check, binary path-hygiene check, `.pkg` structure audit, uninstaller self-test, and `SHA256SUMS.txt` verification), `BuildDatabase.py --from-source-only`, and the new C ABI/sanitizer checks pass
**AND** any failure is surfaced as a clear non-zero exit or failed CI check that blocks merge/release, and the documented local commands match the unsigned pull-request CI path without requiring secrets or live network corpus access

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: QA jobs have read-only repository permissions and no access to signing/notary secrets; tests never use real user home data, real preference databases, or persisted credentials; test fixtures are temporary directories created and removed per run and must not write outside them; failure artifacts/logs must not contain sensitive host paths when uploaded.
- **Data boundaries**: FFI tests cover null pointer with non-zero length, non-null pointer with zero length, length exceeding addressable/isize limits, invalid UTF-8 and overlong byte sequences, embedded NUL in paths/phrases, `KkBytes` with null pointer/zero cap/`len > cap`, malformed wire payloads with truncated lengths, huge counts, trailing bytes, Unicode 1–4 byte scalars, surrogate-pair emoji, combining sequences, HKSCS Plane-2 characters, empty strings, max-length strings, and paths with spaces/CJK/backslashes/percent signs.
- **External dependency anomalies**: nightly/sanitizer Rust component unavailable on the runner, sanitizer runtime missing or incompatible with the target architecture (arm64 vs x86_64), runner macOS/Xcode updates changing Swift/Clang behavior, missing cached Rust targets, or attempts to fetch corpus data during tests must fail with a diagnostic that identifies the setup cause rather than silently skipping the check; default tests must remain runnable offline.
- **Abuse and invalid state transitions**: double free or freeing a caller-owned/invalid `KkBytes`, destroying null or already-destroyed handles, using a session after runtime teardown, passing mismatched runtime/session pointers, re-initializing runtime repeatedly, concurrent/shared runtime use in tests, and sanitizer aborts must be handled without process crashes in production paths and must be caught deterministically in tests; tests must not swallow failures with unconditional `try`/`catch` or ignore exit codes.
- **Failure handling**: a failing Rust test, Swift/Golden test, packaging audit, C harness compile/run, ABI smoke test, or AddressSanitizer check must produce a non-zero exit and a clear failure label, must not be hidden behind `continue-on-error` or skipped conditions, and must block publication; the pinned compatible nightly toolchain must install deterministically and any toolchain/runtime setup failure fails the blocking job visibly rather than skipping it; regression tests for the string-boundary defect and audited byte-slice sites must be committed alongside the fixes and documented so local and CI runs execute the same cases; flaky tests must be fixed rather than ignored.

## Clarification Questions

None open. All previously raised questions were reviewed by the owner and accepted on 2026-12-31; the accepted decisions are recorded here for traceability and folded into Scope, BDD and Error cases above.

### Resolved: Exact Identity and Fallback Scope of the String-Slicing Boundary Issue
- **Owner-Accepted Decision**: If the exact defect site is unknown, scope the work as a targeted audit of every user-controlled byte-index string slice covering FFI boundary decoding, path normalization, `.plist`/`.cin`/custom phrase parsing, Cantonese/Pinyin segmentation, and OneKey query prefixes; fix unguarded sites with failing-first Unicode regression tests. If the owner later supplies the exact site, include it in the same regression set.
- **Status**: Resolved — folded into Scope, Requirement 3, and Error/Edge data boundaries and failure handling; no open question.

### Resolved: Sanitizer Toolchain and Scope
- **Owner-Accepted Decision**: Use a blocking pull-request AddressSanitizer job on a pinned compatible nightly toolchain covering Rust engine tests plus both C ABI smoke test layers; keep ThreadSanitizer and Swift/Clang ASan/UBSan in an optional scheduled job.
- **Status**: Resolved — folded into Scope (In/Out of Scope), Requirement 2 and Requirement 4, and Error/Edge external dependency and failure handling; no open question.

### Resolved: Shape of the C ABI Smoke Tests
- **Owner-Accepted Decision**: Use two layers: Rust integration tests calling the exported `extern "C"` symbols with malformed pointers/UTF-8/free/panic-containment cases, plus a small C harness compiled against `include/keykey_engine_ffi.h` and linked to the static library, run in CI and locally.
- **Status**: Resolved — folded into Scope, Requirement 1 and Requirement 4, and Error/Edge data boundaries; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `EngineRust/src/ffi.rs` — panic-safe `extern "C"` exports, `KkBytes`, `slice_to_str`, runtime/session/phrase/plist functions, `catch_unwind` boundary.
  - `include/keykey_engine_ffi.h` — C ABI declarations and memory-free rule.
  - `EngineRust/src/macos_ffi.rs` — macOS FFI wrappers; existing UTF-8 boundary safety test (`test_v111_macos_open_readonly_immutable_uri_encoding_and_utf8_safety`) and `get(..8)` guard.
  - `EngineRust/src/klm.rs` — `StringArenaBuilder::intern` `is_char_boundary` truncation guard.
  - `EngineRust/src/plist.rs`, `EngineRust/src/pinyin.rs`, `EngineRust/src/cantonese.rs`, `EngineRust/src/engine.rs` — candidate byte-index string slicing sites to audit against user-controlled input.
  - `EngineRust/src/{engine,cantonese,cin,pinyin,viterbi,klm,user_db,plist,tc2sc,mandarin,hkscs,atomic_io}.rs` — 114 Rust unit tests baseline.
  - `MacOS/Shared/KeyKeyWireDecoder.swift`, `MacOS/Shared/KeyKeyEngineWrapper.swift` — Swift wire decoding and FFI call patterns exercised by golden tests.
  - `MacOS/Tests/KeyKeyMacTests.swift` — 6,070-line Golden suite with source audits and packaging contracts.
  - `Tools/build-macos.sh` — Rust tests, Swift compilation, Golden tests, offline firewall `nm` check, path hygiene, packaging and checksum checks.
  - `Tools/BuildDatabase.py` — `--from-source-only` offline database cooking check.
  - `.github/workflows/ci-release.yml` — current CI checks where ABI and sanitizer steps must be added.
- **CodeGraph exploration findings**:
  - 49 indexed files, 2,155 nodes, 14,376 edges; `kk_runtime_create` (`EngineRust/src/ffi.rs:205-231`) and `kk_session_handle_key` (`EngineRust/src/ffi.rs:650-667`) are exported functions whose Swift-side consumer is `KeyKeySession::handleOVKey` (`MacOS/Shared/KeyKeyEngineWrapper.swift:1062-1080`).
  - `ffi.rs` is 1,070 lines and exposes the runtime/session/phrase/plist families; no C header-vs-export test exists in CodeGraph results.
  - Existing Rust tests cover engine behavior but call internal Rust APIs, not the C ABI functions as C consumers.
- **Official docs**:
  - Rust sanitizer flags and nightly requirements: https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
  - Rust FFI and `catch_unwind` safety guidance: https://doc.rust-lang.org/nomicon/ffi.html
  - AddressSanitizer: https://clang.llvm.org/docs/AddressSanitizer.html
  - Swift/Clang sanitizer options: https://developer.apple.com/documentation/xcode/diagnosing-memory-thread-and-crash-issues-early
- **Related project context files**:
  - `docs/plans/2026-12-31/keykeymac-hardening/PROPOSAL.md` — QA foundation scope, error handling, success criteria.
  - `docs/plans/2026-12-31/keykeymac-hardening/qa-foundation/SPEC.md` — this spec; owner-accepted clarifications are folded into Scope, BDD and Error cases on 2026-12-31.
  - `docs/SYSTEM_KNOWLEDGE.md` — macOS FFI, SQLite, packaging, and sync guardrails.
