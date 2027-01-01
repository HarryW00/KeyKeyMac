# Reference: C ABI Threading/Ownership Contract, Swift Locking, and Deterministic Property Harness

- **Verified**: 2027-01-01 by inspecting `include/keykey_engine_ffi.h` (214 lines, **61 exported `kk_*` symbols**), `EngineRust/src/ffi.rs` (1112 lines, every export wrapped in `catch_unwind`), `MacOS/Shared/KeyKeyEngineWrapper.swift`, `MacOS/Shared/KeyKeyWireDecoder.swift`, `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`, `EngineRust/tests/ffi_abi_smoke.rs` (12 tests), `EngineRust/tests/text_boundary_unicode.rs` (5 tests), `Tools/tests/kk_abi_smoke.c`.

## Header Symbol Inventory (61 symbols, grouped)

| Family | Count | Symbols |
|---|---|---|---|
| Memory & diagnostics | 3 | `kk_bytes_free`, `kk_sqlite_runtime_version`, `kk_compose_bopomofo_keys` |
| Runtime lifecycle/queries/settings | 20 | `kk_runtime_create`, `kk_runtime_destroy`, `kk_runtime_database_version`, `kk_runtime_is_mmap_active`, `kk_runtime_unigram_count`, `kk_runtime_bigram_count`, `kk_runtime_check_reload`, `kk_runtime_get_appearance`, `kk_runtime_available_ims`, `kk_runtime_primary_im`, `kk_runtime_primary_im_localized`, `kk_runtime_set_primary_im`, `kk_runtime_cycle_next_im`, `kk_runtime_is_sc_enabled`, `kk_runtime_toggle_sc`, `kk_runtime_set_sc_enabled`, `kk_runtime_active_reverse_lookup`, `kk_runtime_set_reverse_lookup`, `kk_runtime_symbol_categories`, `kk_runtime_convert_output_filters` |
| Session lifecycle & input | 20 | `kk_session_create`, `kk_session_destroy`, `kk_session_activate`, `kk_session_deactivate`, `kk_session_clear`, `kk_session_is_composing`, `kk_session_is_candidate_visible`, `kk_session_residue_text`, `kk_session_shift_toggle_raw_text`, `kk_session_test_key`, `kk_session_note_passthrough_key`, `kk_session_dismiss_associated_if_any`, `kk_session_handle_key`, `kk_session_highlight_candidate`, `kk_session_select_candidate`, `kk_session_change_page`, `kk_session_cancel_candidates`, `kk_session_commit_direct`, `kk_session_repeat_last_commit`, `kk_session_snapshot` |
| Phrase/exclusion bridge | 13 | `kk_phrase_get_count`, `kk_phrase_get_row`, `kk_phrase_get_all`, `kk_phrase_get_readings_for_char`, `kk_phrase_add_or_update`, `kk_phrase_delete_row`, `kk_phrase_delete_phrase`, `kk_phrase_import_file`, `kk_phrase_export_file`, `kk_phrase_get_exclusion_count`, `kk_phrase_get_exclusion_row`, `kk_phrase_add_exclusion`, `kk_phrase_remove_exclusion` |
| Plist bridge | 5 | `kk_plist_open`, `kk_plist_destroy`, `kk_plist_set_string`, `kk_plist_get_string`, `kk_plist_write` |

(Exact count is asserted by the static contract checker against the header; it must remain 61 unless the header/implementation parity changes via upstream/sync guard.)

## Threading & Ownership Classification (contract to document in header + `docs/FFI_CONTRACT.md`)

| Class | Symbols | Rule |
|---|---|---|
| **Independent / fully reusable** | `kk_sqlite_runtime_version`, `kk_compose_bopomofo_keys`, `kk_bytes_free`, `kk_phrase_*` | No shared mutable handle state in Rust. `kk_bytes_free` uses a process-wide `Mutex<HashSet<(ptr,len,cap)>>` live-buffer registry; invalid/null/len>cap/caller-owned/already-freed structs are safe no-ops; single-free ownership remains caller's obligation (ABA caveat documented in `ffi.rs:34-47`). `kk_phrase_*` each open the SQLite file per call; Swift `KeyKeyPhraseBridge` serializes calls with a static lock to avoid SQLite busy/lock contention and permission races. |
| **Caller-serialized (external mutex required)** | `kk_runtime_*` (excluding independent helpers) | Handles are raw `Box` pointers; no internal lock. Caller must hold one lock per `KkRuntime` for all `kk_runtime_*` calls and every `kk_session_*` call that takes that runtime. Swift `KeyKeyRuntime.lock` (`NSRecursiveLock`) serializes all runtime/session calls. |
| **Runtime-coupled (same lock as owning runtime)** | `kk_session_*` | A session may only be used with a live runtime pointer it was activated with, and only while holding the owning runtime's lock. Null `s`/`rt` returns documented empty/0/void no-op; caller must not pass a destroyed handle (UB; Swift `KeyKeySession` nils raw pointer on destroy and checks `runtime.rawRuntime`). |
| **Per-handle serialized** | `kk_plist_*` | Each `KkPlist` handle must be used by one thread at a time. Swift `KeyKeyPlistHandle` gets an internal `NSRecursiveLock` guarding all calls incl. `deinit`; C callers must serialize per handle. Distinct handles are independent. |

### Panic containment & error semantics (already implemented in `ffi.rs`)

- Every `extern "C" fn kk_*` wraps its body in `catch_unwind(AssertUnwindSafe(...))`; no Rust panic unwinds across C. On panic: `KkBytes::empty()`, `0`, `-1`, or no-op (per return type).
- String inputs are `(ptr, len)` UTF-8 byte slices: null pointer, `len == 0`, `len > isize::MAX`, or invalid UTF-8 yield `""` via `slice_to_str` (no NUL termination required; embedded NUL is valid UTF-8 and passed through).
- Caller precondition: when `ptr != null` and `0 < len <= isize::MAX`, memory must be readable for `len` bytes. A lying non-null pointer with huge length below `isize::MAX` cannot be validated in safe Rust and must be documented as caller UB (tests only use null + huge length, or small readable buffers).
- Size/structural caps belong in app-side decoders/parsers and Swift wrappers; ABI return shapes stay frozen (no ABI layout change).

## Swift Facade Lock Discipline (baseline gaps to fix)

| Site | Baseline | Target |
|---|---|---|
| `KeyKeyPlistHandle` (`KeyKeyEngineWrapper.swift:19-58`) | No internal lock; `init`/`setString`/`getString`/`write`/`deinit` call `kk_plist_*` unlocked | Add `private let lock = NSRecursiveLock()`; every FFI call and `deinit` destroy under lock; nil raw handle checks |
| `KeyKeyPhraseBridge` (`KeyKeyEngineWrapper.swift:59-160`) | Static methods call `kk_phrase_*` with no lock | Add `private static let bridgeLock = NSRecursiveLock()`; wrap every call; keep per-call path string handling; after mutating calls, invoke permission tightening for DB sidecars |
| `KeyKeyRuntime` (`:163-...`) | `NSRecursiveLock` used around most calls; verify every `kk_runtime_*`/`kk_session_*` site including init/deinit/reload/output filters | Static audit enumerates every `kk_` call site and verifies lock region; fix any unlocked site; `KeyKeyRuntime.deinit`/session teardown guard raw pointer |
| `KeyKeySession` (`:452-...`) | Locks runtime around all session calls; session init/deinit under runtime lock | Keep; add `activated`/`rawSession` invalidation on runtime destroy; tests misuse pairing returns no call/no crash at Swift level |
| `KeyKeyWireReader`/`kkConsumeBytesToString` (`KeyKeyWireDecoder.swift:8-56`) | Calls `kk_bytes_free` on init owner/deinit and helper defer (independent class) | Document `kk_bytes_free` independent; no lock needed; decoder property tests never leak/double-free |
| `KeyKeyRuntime.sqliteRuntimeVersion` / `composeBopomofoKeys` | Independent helpers | Document independent; no runtime lock required |

Lock ordering: never acquire `bridgeLock`/plist lock while holding a runtime lock and vice versa (no cross-calls today); document as rule. Static checker rejects `kk_` calls not covered by a lock/unlock region except allowlist (`kk_sqlite_runtime_version`, `kk_compose_bopomofo_keys`, `kk_bytes_free`, plus `KeyKeyPlistHandle`/`KeyKeyPhraseBridge` methods whose entire body is locked).

## Deterministic Property/Fuzz Harness (zero crates, zero network)

### `Tools/tests/kk_abi_property.c` (new, C99 + pthread)

- **PRNG**: `uint64_t` xorshift64*; default seed `0x4B4B4D3200000001ULL`; env overrides `KK_FUZZ_SEED` (hex/decimal), `KK_FUZZ_ITERATIONS` (default e.g. 2000 per family, hard cap `100000`), `KK_FUZZ_REGRESSION_ONLY=1`.
- **Corpus classes**: empty; ASCII; CJK; HKSCS Plane-2 (`𨋢` U+28AE2 etc.); emoji/surrogate pairs; combining marks; embedded NUL; invalid UTF-8 (`0xFF`, truncated sequences, overlong); long strings (bounded max e.g. 64 KiB, plus null+`usize::MAX`/`isize::MAX+1` length tricks); paths with spaces/CJK/emoji/`..`/empty components; wire payloads with truncated lengths, count>remaining, trailing bytes, huge u32 lengths; malformed plist/CIN/custom phrase/English text.
- **Mutation**: bit flips, byte splices, length-field corruption, truncation, duplication, boundary values on PRNG-chosen generated seeds.
- **Per-symbol coverage table**: static C table `kk_symbol_cases[]` naming every header symbol with valid-path callback + malformed/extreme/ownership callback. Startup asserts table count == expected 61 (or generated from header by a fixture test); a fixture test (`test_ffi_contract.py`) parses header symbol list and asserts exact coverage in C table, Rust smoke tests, and Swift tests.
- **Concurrency**: pthread tests: (a) N=4 independent runtimes/sessions concurrently; (b) serialized shared runtime with pthread mutex for M operations; (c) concurrent `kk_phrase_*`/`kk_plist_*` independent handles; (d) duplicate/invalid `kk_bytes_free`; run under normal, ASan (`Tools/run-c-abi-tests.sh --asan` and `Tools/run-sanitizer-tests.sh asan`), and TSan (`Tools/run-sanitizer-tests.sh tsan` extended to link/run the C property harness against TSan-instrumented Rust staticlib with `-fsanitize=thread`).
- **Failure output**: `[FAIL] seed=0x... iter=N symbol=kk_... case=... input_hex=...` and nonzero exit; deterministic rerun with same env reproduces; regression seeds stored as fixed `KK_REGRESSION_SEEDS[]` entries plus fixed cases.

### `MacOS/Tests/KeyKeyBoundaryFuzzTests.swift` (new Swift test file)

- Deterministic seeded xorshift generator + mutation corpus for `KeyKeyWireDecoder` (`KeyKeyWireReader`/snapshot/appearance/IM list/candidate list decoders), `PlistStore` custom phrase/English parsers, `CinHelper` parser, UTF-16LE/UTF-8 decoding boundaries; asserts no crash/OOB/invalid slice and that malformed payloads produce empty/default state rather than committed bogus text (`hasEngineOrUIEffects == false` for rejected snapshots).
- Concurrency tests for Swift lock discipline: parallel shared `KeyKeyRuntime`, parallel independent runtimes, parallel `KeyKeyPlistHandle`, parallel `KeyKeyPhraseBridge` calls; misuse tests (destroyed/nil session, wrong runtime pairing, repeated cleanup, double-free avoidance at Swift layer).
- Compile/run via `Tools/build-macos.sh` test compile list and `runAllTests` (or a dedicated invocation called from `KeyKeyMacTests`), bounded by `run-with-timeout.py`.

### Static Contract/Audit Checks (`Tools/check-ffi-contract.py`, new)

1. Parse header `include/keykey_engine_ffi.h` declarations → set of 61 symbols; compare with `EngineRust/src/ffi.rs` `extern "C"` exports (existing sync parity + new static check).
2. Assert every `extern "C" fn kk_*` body contains `catch_unwind` (brace-aware simple scanner).
3. Assert `docs/FFI_CONTRACT.md` lists every symbol/family and the required classifications (caller-serialized/independent/ownership/panic).
4. Assert `kk_abi_property.c` table contains valid + malformed entries for every symbol and header parity; assert Rust smoke/ABI tests and Swift tests reference each family.
5. Swift lock audit on `MacOS/Shared/KeyKeyEngineWrapper.swift`: tokenize functions, find `kk_` call sites, require each is inside a `lock.lock()`…`lock.unlock()`/`defer` region for the owning lock (or static bridge/plist methods explicitly locked); fail naming symbol/site if unlocked.
6. Exit nonzero with `[FAIL] file:symbol:reason`; wired into `Tools/run-fixture-tests.sh`, `build-macos.sh` tests, and CI.

## Documentation URLs

- Rust Nomicon FFI / unwinding: https://doc.rust-lang.org/nomicon/ffi.html
- `std::panic::catch_unwind`: https://doc.rust-lang.org/std/panic/fn.catch_unwind.html
- `slice::from_raw_parts` safety preconditions: https://doc.rust-lang.org/std/slice/fn.from_raw_parts.html
- Rust sanitizer flags (pinned nightly): https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
- AddressSanitizer: https://clang.llvm.org/docs/AddressSanitizer.html · ThreadSanitizer: https://clang.llvm.org/docs/ThreadSanitizer.html
