# Spec: Engine Boundary Resilience, Threading Contract, and Property/Fuzz Coverage

- **Date**: 2027-01-01
- **Feature**: Engine Boundary Resilience, Threading Contract, and Property/Fuzz Coverage
- **Batch**: keykeymac-m2 (group 4 of 7)

## Goal
Make the boundary between the macOS app and its Rust sound engine resilient against malformed, hostile, and extreme inputs, document and enforce a clear threading/ownership contract, and close edge-case, concurrency, and property/fuzz coverage gaps without adding third-party crates or weakening existing engine behavior.

## Scope

### In Scope
- A documented and tested threading/ownership contract for every C ABI object and function in `include/keykey_engine_ffi.h`: runtime, session, plist, and owned byte buffers; lifetime/destruction order; single-thread-at-a-time raw handle access versus serialized supported access; `KkBytes` single-free ownership and invalid-free behavior; exception/panic containment across the C boundary.
- Enforcement on the supported macOS path: the Swift facade's locks serialize all `KeyKeyRuntime`/`KeyKeySession` calls, `KeyKeyPlistHandle` and phrase-bridge calls obey the same rule, and no FFI handle is accessed without the appropriate lock; tests and static audits prevent regression.
- Hardened handling of malformed/hostile/extreme inputs across all exported `kk_*` families and Swift wire-decoding/parsing boundaries: null/invalid pointers, zero/oversized lengths, invalid/overlong UTF-8, embedded NULs, malformed/truncated wire payloads, malformed plist/CIN/custom text inputs, and extreme string/path sizes.
- Bounded, well-defined errors or safe fallbacks for invalid/extreme input with no panic, abort, unwinding across C, memory leak, use-after-free, double-free, out-of-bounds access, or silent substitution of incorrect committed content.
- Deterministic property/fuzz-style coverage added to the test suite: seeded pseudo-random and mutation-based input generation, fixed reproducible seeds, bounded iteration counts/time, regression capture for discovered failure seeds, and sanitizer/concurrency runs — using only Rust `std`, C, Swift/Foundation system libraries, and the existing build/test tooling (no new crates or runtime dependencies).
- Full exported-symbol coverage: each public symbol declared in `include/keykey_engine_ffi.h` is exercised by at least one valid-path and one malformed/extreme/ownership edge-case test across the Rust/C/Swift layers, with header/export parity and panic-containment checks enforced.

### Out of Scope
- Changing the public C ABI layout, wire format, adding new typing features, or rewriting the engine.
- Adding third-party crates (`proptest`, `cargo-fuzz`, `libFuzzer` dependencies, `arbitrary`, etc.) or new runtime/build dependencies.
- Directly editing read-only downstream `EngineRust/`, `DataTables/`, or `Tools/BuildDatabase.py` for shared-engine changes; any required shared-engine fix belongs upstream to `keithligh/KeyKeyWin` and/or idempotent sync guards, while macOS-owned wrappers/tests/harnesses stay in macOS-owned paths.
- Running unbounded/exhaustive fuzzing as a blocking PR gate, or enabling leak detection on Darwin sanitizers (unsupported and previously documented as aborts).
- Weakening the existing Golden typing/candidate behavior, sanitizer pins, offline firewall, or upstream-sync guardrails.
- Fixing Apple signing/notarization, CI action pinning, or local file permissions covered by sibling specs.

## Functional Behaviors (BDD)

### Requirement 1: Threading and ownership contract is documented, enforced, and concurrency-tested
**GIVEN** the C ABI header, the Rust FFI implementation, and the Swift facade used by the app
**WHEN** developers/auditors inspect the contract and the concurrency tests run under normal and ThreadSanitizer builds
**THEN** the documentation states for every handle/function whether it is single-thread-at-a-time, serialized by the caller's mutex, or independent; ownership/free rules; allowed/handle-mismatch lifetime rules; and panic-containment guarantees, matching the actual exported behavior
**AND** the supported Swift path holds its lock for every runtime/session/plist/phrase FFI access (no unlocked escape), concurrent calls on separate runtimes/sessions and serialized shared-runtime calls complete deterministically with no data race/use-after-free/deadlock under TSan, and misuse patterns (null handles, destroyed handles, wrong runtime/session pairing, duplicate `KkBytes` frees) return documented safe results or are caught deterministically in tests rather than crashing the process in production paths

**Uncertainty Level**: Known

### Requirement 2: Malformed, hostile, and extreme inputs never crash or silently corrupt output
**GIVEN** any exported FFI function family (memory/diagnostics, runtime lifecycle, session lifecycle and key handling, phrase/exclusion bridge, lexicon readings, plist bridge) and the app-side wire decoder/parsers
**WHEN** it receives null pointers, null handles, zero lengths, lengths exceeding addressable/isize limits, invalid/overlong/truncated UTF-8, embedded NUL bytes, malformed/truncated wire payloads with huge counts/lengths/trailing bytes, deeply malformed plist/CIN/custom phrase/English inputs, or huge-but-legal/extreme-length strings and paths
**THEN** the call returns the documented empty/error/false-like result or safe fallback without panicking, aborting, unwinding across the C boundary, leaking allocated buffers, or corrupting adjacent state
**AND** no invalid input causes the app to commit incorrect text/candidates as if it were valid input, and any size/structural cap is enforced before unbounded allocation or work so hostile input cannot exhaust memory/time in the app process

**Uncertainty Level**: Known

### Requirement 3: Deterministic property/fuzz-style harness covers the boundary and is reproducible
**GIVEN** the repository test tooling and built engine library
**WHEN** the property/fuzz-style suite runs locally and in normal/ASan/TSan CI paths
**THEN** a deterministic seeded generator plus mutation strategy exercises every exported `kk_*` family and Swift wire/parser boundaries over a documented bounded corpus of valid, boundary, malformed, UTF-8/Unicode, path, and oversized inputs with bounded iterations/time and zero external crates/network
**AND** any failure prints a reproducible seed/input case, the same seed reproduces the failure deterministically, newly found regressions are added as fixed regression cases, and the suite runs as part of the documented local/CI commands rather than as an optional unrun script

**Uncertainty Level**: Known

### Requirement 4: Contract coverage and static invariants are continuously enforced
**GIVEN** changes to `include/keykey_engine_ffi.h`, the Rust FFI exports, the Swift wrapper, or parsers/decoders
**WHEN** the build/CI test suites and static audits run
**THEN** every symbol declared in `include/keykey_engine_ffi.h` matches an exported implementation (no missing/extra declarations), every `extern "C"` export remains `catch_unwind`-contained, and every exported family has at least one valid-path and one malformed/extreme/ownership test in the Rust/C/Swift layers
**AND** a static test fails non-zero naming the uncovered or unlocked symbol if a new export lacks contract documentation/tests, if the Swift wrapper accesses FFI without its lock, if header/export parity or panic containment regresses, or if the offline IME firewall/privacy audit finds a forbidden framework/source in the IME boundary

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: the FFI boundary grants no filesystem/network privilege beyond caller-supplied paths and existing app sandbox/permissions; tests run in temporary user/data directories and never read/write the real home directory, real preference database, or network; C/Swift harnesses run with least privilege and no signing secrets; only `KeyKeyPreferences` may contain updater/network code, never the IME or engine wrapper.
- **Data boundaries**: cover null pointer with non-zero length, non-null pointer with zero length, `len = usize::MAX`/`isize::MAX+1`, capacities with `len > cap`/`cap > isize::MAX`, invalid/overlong UTF-8, lone surrogate/Unicode edge cases, embedded NUL in paths/phrases/keys/values, wire payloads with truncated lengths, counts larger than remaining bytes, trailing garbage, negative/extreme indices/pages, oversized plist/CIN/custom phrase/English inputs, paths with spaces/CJK/emoji/percent/backslash/traversal/empty components, and repeated/empty/max-length valid inputs.
- **External dependency anomalies**: SQLite library open/busy/corrupt-file errors, missing or corrupted lexicon/KLM/data directory, unwritable user directory, unavailable macOS FFI symbol/framework behavior, ASan/TSan runtime/toolchain absence or incompatibility, and refusal to fetch corpus data during tests must fail with a clear diagnostic or documented fallback; normal/property tests must remain runnable offline, and sanitizer setup failures must fail the gate visibly rather than silently skipping.
- **Abuse and invalid state transitions**: double/repeated free or freeing caller-owned/stack/invalid `KkBytes`, destroying null/already-destroyed handles, using a session after runtime teardown, activating a session with a different/null runtime, closing a plist handle then using it, runtime re-initialization, concurrent shared-runtime access outside the lock, cancellation/reentrancy during handling, and a hostile caller passing a valid pointer with a lying huge length (must be rejected before dereference/without UB where detectable, and bounded by the documented contract) must be handled without process crash or silent state corruption in production paths and caught deterministically in tests.
- **Failure handling**: any panic/memory error/race/UB finding under normal, ASan, or TSan runs must exit non-zero and be visible in CI/local output; property/fuzz failures must report the reproducible seed and case; tests must not swallow failures with unconditional `try`/catch/exit-code ignoring or `continue-on-error`; any newly discovered boundary defect needs a failing-first regression test and an honest fix (upstream/sync-guarded for shared Rust paths) before the suite is considered green; coverage/contract static checks must remain wired into the documented build/CI commands.

## Clarification Questions

None open. The owner pre-authorized the recommended safe choices, recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: How to Harden Shared Engine Paths Without Violating the Read-Only Downstream Rule
- **Background**: `AGENTS.md`/`CONTRIBUTING.en.md` declare `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` read-only downstream mirrors synced from `keithligh/KeyKeyWin`, while this milestone's engine-boundary hardening and fuzz/edge tests touch behavior observable through that code and existing `EngineRust/tests/*` are guarded fork artifacts.
- **Impact**: Directly editing downstream Rust would be overwritten by the next sync and violates the contribution boundary; skipping engine tests would fail the milestone's robustness expectations.
- **Recommendation**: Put new macOS-owned harnesses/tests/wrapper enforcement under macOS-owned paths (`MacOS/`, `Tools/`, `Tools/tests/`, CI) where possible, keep existing downstream-guarded tests/guards consistent (update `Tools/sync-guards.py`/verifier and upstream them when shared), and route any genuinely shared engine fix to upstream `keithligh/KeyKeyWin`; do not silently rely on unguarded local edits to read-only paths.
- **Owner-Accepted Decision**: Enforce threading/validation on the macOS wrapper and test boundary, place new property/fuzz/concurrency harnesses in macOS-owned tooling, and treat any required shared Rust change as upstream/sync-guarded work documented explicitly.
- **Status**: Resolved — folded into Scope (In/Out), Requirements 1–4, and Error/Edge failure handling; no open question.

### Resolved: Property/Fuzz Tooling Without New Crates or Runtime Dependencies
- **Background**: The repository has a zero-third-party-crate guardrail and currently uses Rust `std` integration tests, a C harness, and Swift/Foundation tests; conventional Rust fuzzing (`cargo-fuzz`/`libFuzzer`/`proptest`) would add crates or toolchain dependencies.
- **Impact**: Determines whether property/fuzz coverage is a bounded deterministic harness or a new dependency/tooling pipeline.
- **Recommendation**: Implement a deterministic seeded pseudo-random + mutation harness using only `std`/C/Swift system facilities, with fixed default seeds, configurable seed/iteration bounds via environment, reproducible failure reporting, and integration into the existing normal/ASan/TSan commands; reserve optional longer local runs for developers without making them blocking.
- **Owner-Accepted Decision**: Add bounded deterministic property/fuzz-style coverage with zero external crates, wired into normal and sanitizer suites; no `cargo-fuzz`/`proptest` dependency.
- **Status**: Resolved — folded into Scope, Requirement 3, and Error/Edge external/failure handling; no open question.

### Resolved: What "Well-Defined Error" Means for Invalid UTF-8/Handles at the C ABI
- **Background**: Existing exports return empty `KkBytes`, `0`/`-1`-style status, or null/empty defaults for invalid pointers/handles and invalid UTF-8 (`slice_to_str` returns `""`); changing every signature to return enriched errors would break the frozen C ABI used by Swift/wire decoding.
- **Impact**: Determines whether the spec requires ABI changes or documents/enforces the existing safe-fallback semantics plus non-silent app-side handling.
- **Recommendation**: Preserve the existing C ABI layout and documented empty/default/status returns, strengthen/document ownership and threading preconditions, add bounds/caps where missing, and ensure the app-side decoder/bridge treats empty/error results as "no valid result" (never committing false content); tests assert both ABI-safe fallback and no incorrect committed output.
- **Owner-Accepted Decision**: Keep the C ABI stable with documented fail-safe empty/error returns; enforce app-side non-silent handling and add regression coverage for invalid inputs.
- **Status**: Resolved — folded into Scope, Requirement 2, and Error/Edge data/failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `include/keykey_engine_ffi.h` — frozen C ABI declarations, `KkBytes` ownership comment, runtime "shared per process; thread-safe when guarded by a mutex" note (line ~91), all `kk_*` families.
  - `EngineRust/src/ffi.rs` — panic-contained `extern "C"` exports, `KkBytes`/`live_buffer_registry` and ABA caveat (lines ~27–85), `slice_to_str` bounds/null/UTF-8 behavior (90–96), runtime/session/phrase/plist exports (205–1112), `catch_unwind` wrappers.
  - `EngineRust/src/macos_ffi.rs` — macOS inbox SQLite wrappers (`SqliteDb`, `open_readonly_immutable` URI encoding, `enable_wal_or_fallback`), mmap, CoreFoundation UTF-8/CP950 helpers, existing UTF-8 boundary test (lines 103–~400, 520–~810, 938–1041).
  - `EngineRust/src/engine.rs`, `user_db.rs`, `plist.rs`, `cin.rs`, `pinyin.rs`, `cantonese.rs`, `atomic_io.rs` — engine/parsing/storage public APIs exercised by boundary tests and fuzz harness; `EngineRust/src/win_ffi.rs` for shared platform-FFI parity context.
  - `MacOS/Shared/KeyKeyEngineWrapper.swift` — `KeyKeyPlistHandle` (unlocked handle surface, lines 19–58), `KeyKeyPhraseBridge` (59–160), `KeyKeyRuntime.lock = NSRecursiveLock()` (163–166) and locked calls through runtime/session facade (163–~1127).
  - `MacOS/Shared/KeyKeyWireDecoder.swift` — wire decoding of snapshots/appearance/candidates and `hasEngineOrUIEffects`; `MacOS/Shared/PlistStore.swift`, `MacOS/Shared/CinHelper.swift` — app-side plist/CIN/custom parsers and size caps.
  - `EngineRust/tests/ffi_abi_smoke.rs` (12 tests, including header/export parity and panic-containment checks), `EngineRust/tests/text_boundary_unicode.rs` (5 tests), `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh` (normal/ASan harness build/link), `Tools/run-sanitizer-tests.sh` (blocking ASan, scheduled TSan/Swift sanitizer), `.github/workflows/ci-release.yml` `asan-c-abi` job, `.github/workflows/ci-sanitizers.yml`.
  - `Tools/sync-guards.py`, `Tools/verify-sync-guards.py`, `Tools/sync-from-keykeywin.sh` — idempotent preservation of guarded FFI/Unicode fixes and required test artifacts (`REQUIRED_ARTIFACTS` includes `EngineRust/tests/ffi_abi_smoke.rs`, `text_boundary_unicode.rs`, `Tools/tests/kk_abi_smoke.c`, `Tools/run-c-abi-tests.sh`).
  - `Tools/audit-privacy-license.py` — C ABI/IME compile-unit separation, CryptoKit/network allowlists, offline firewall checks.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - `include/keykey_engine_ffi.h` declares the runtime as "shared per process; thread-safe when guarded by a mutex"; `ffi.rs` exports do not internally lock runtime/session/plist handles, and `KeyKeyRuntime` in Swift serializes all calls with `NSRecursiveLock`, while `KeyKeyPlistHandle` in `KeyKeyEngineWrapper.swift` has no lock of its own (callers currently invoke it from main-thread code paths).
  - `ffi.rs` already wraps every export in `catch_unwind`, has a live-allocation registry for `kk_bytes_free` with a documented ABA caveat, and `slice_to_str` treats null/zero/over-length/invalid-UTF-8 as empty; existing smoke tests cover representative families and header/export parity but not full per-symbol coverage, concurrent misuse, oversized allocations, or seeded property/mutation inputs.
  - `KeyKeyWireDecoder.swift` decodes lengths/counts from engine payloads; existing Swift/Unicode boundary tests cover surrogate/HKSCS/custom-parser cases, but there is no deterministic property/fuzz harness over the FFI/wire corpus.
  - `Tools/sync-guards.py` already preserves FFI live-buffer registry, Unicode boundary fixes, macOS FFI guards, and requires `EngineRust/tests/*` artifacts, confirming the fork's established mechanism for downstream-path preservation.
- **Official docs**:
  - Rust FFI / `catch_unwind` and unwind-safety guidance: https://doc.rust-lang.org/nomicon/ffi.html and https://doc.rust-lang.org/std/panic/fn.catch_unwind.html
  - Rust sanitizer flags and pinned nightly requirements: https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
  - AddressSanitizer / ThreadSanitizer: https://clang.llvm.org/docs/AddressSanitizer.html and https://clang.llvm.org/docs/ThreadSanitizer.html
  - C ABI/pointer validity and `from_raw_parts` safety preconditions: https://doc.rust-lang.org/std/slice/fn.from_raw_parts.html
  - Swift/Clang sanitizer options: https://developer.apple.com/documentation/xcode/diagnosing-memory-thread-and-crash-issues-early
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — engine boundary hardening scope, error handling, success criteria, constraints.
  - `docs/plans/2026-12-31/keykeymac-hardening/qa-foundation/SPEC.md` — prior C ABI smoke/sanitizer/string-boundary contracts to extend.
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md` — offline firewall and upstream-sync guardrails.
  - `docs/SYSTEM_KNOWLEDGE.md` — sections 6, 9, 10 on wire gating, appearance/FFI alignment, and SQLite/immutable-read contracts.
  - `AGENTS.md`, `CONTRIBUTING.en.md` — read-only downstream shared-core rule.
