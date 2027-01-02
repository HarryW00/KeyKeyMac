# FFI Threading, Ownership, and Error Contract

This document is the normative contract for the C ABI exported by the KeyKey
sound engine (`libkeykey_engine.a`) and consumed by the macOS app through
`include/keykey_engine_ffi.h`. It matches the actual behavior of
`EngineRust/src/ffi.rs` and the frozen header declarations. It does not propose
ABI changes or new error codes.

`EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` are **read-only
downstream mirrors** synced one-way from `keithligh/KeyKeyWin`. Any shared Rust
behavior change (including a future handle-generation/lifetime safety redesign)
must be routed upstream and preserved through `Tools/sync-guards.py` and
`Tools/verify-sync-guards.py`; it must never be edited directly in this
repository as part of macOS work.

## 1. Purpose & Stability

- **Frozen C ABI:** the header declares exactly **61 exported `kk_*` symbols**
  across five families. In Milestone 2 the declarations, signatures, symbol
  order, constants, and the `KkBytes` struct layout are frozen: documentation
  comments only. No symbols are added or removed without an upstream/sync-guard
  change.
- **Families and counts:**
  - Memory & diagnostics: 3 symbols
  - Runtime lifecycle/queries/settings: 20 symbols
  - Session lifecycle & input: 20 symbols
  - Phrase/exclusion bridge: 13 symbols
  - Plist bridge: 5 symbols
- **Source of truth:** `include/keykey_engine_ffi.h` is the public declaration
  surface; `EngineRust/src/ffi.rs` is the read-only reference implementation.
  Header/export parity is already checked by `Tools/verify-sync-guards.py` and
  is extended by the static contract checker `Tools/check-ffi-contract.py`
  added by the FFI static-audit task.
- **How this contract is enforced:** static checks
  (`Tools/check-ffi-contract.py`), header/export parity and sync guards
  (`Tools/verify-sync-guards.py`, `Tools/sync-guards.py`), deterministic
  property/mutation/concurrency tests (`Tools/tests/kk_abi_property.c`,
  `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift`), existing Rust/C ABI smoke and
  Unicode boundary tests, and the privacy/offline firewall audit
  (`Tools/audit-privacy-license.py`). See Section 9.

## 2. Symbol Inventory

Every exported symbol is listed below with its family, threading class, and
ownership/lifetime notes. Threading classes are defined in Section 3.
`caller-owned` `KkBytes` are always released with `kk_bytes_free` exactly once.

### 2.1 Memory & diagnostics (3)

| Symbol | Threading class | Ownership / lifetime / return notes |
|---|---|---|
| `kk_bytes_free` | independent | Frees one caller-owned `KkBytes`. NULL/zero, `len > cap`, `cap > isize::MAX`, caller-owned/stack, and already-freed structs are safe no-ops (best-effort; ABA caveat in Section 4). Single-free remains the caller's obligation. |
| `kk_sqlite_runtime_version` | independent | Returns a caller-owned string `KkBytes` (SQLite library version); empty `KkBytes` on panic. No handles. |
| `kk_compose_bopomofo_keys` | independent | `(layout, keys)` are UTF-8 slices; returns a caller-owned composed syllable `KkBytes`; empty `KkBytes` on invalid input/panic. No handles. |

### 2.2 Runtime lifecycle/queries/settings (20)

| Symbol | Threading class | Ownership / lifetime / return notes |
|---|---|---|
| `kk_runtime_create` | caller-serialized | Returns a caller-owned `KkRuntime*`; NULL on error or panic. On error, writes a caller-owned error `KkBytes` into `*out_err` when non-NULL; on success and on panic `*out_err` is untouched (zero-initialize it). Destroy exactly once. |
| `kk_runtime_destroy` | caller-serialized | NULL is a no-op. Destroys the handle and invalidates sessions bound to it; reuse or double destroy is caller UB. |
| `kk_runtime_database_version` | caller-serialized | Caller-owned string `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_is_mmap_active` | caller-serialized | `1`/`0`; `0` on NULL `rt`/panic. |
| `kk_runtime_unigram_count` | caller-serialized | Count; `0` on NULL `rt`/panic. |
| `kk_runtime_bigram_count` | caller-serialized | Count; `0` on NULL `rt`/panic. |
| `kk_runtime_check_reload` | caller-serialized | `force` 0=throttled, 1=force reload, 2=check file stamps now; returns nonzero when a reload occurred; `0` on NULL `rt`/panic. |
| `kk_runtime_get_appearance` | caller-serialized | Encoded appearance `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_available_ims` | caller-serialized | Encoded IM list `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_primary_im` | caller-serialized | Caller-owned identifier `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_primary_im_localized` | caller-serialized | Caller-owned localized name `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_set_primary_im` | caller-serialized | `id` is a UTF-8 slice; returns nonzero on success; `0` on NULL `rt`/invalid input/panic. |
| `kk_runtime_cycle_next_im` | caller-serialized | Caller-owned new primary identifier `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_is_sc_enabled` | caller-serialized | `1`/`0`; `0` on NULL `rt`/panic. |
| `kk_runtime_toggle_sc` | caller-serialized | Returns the new enabled state as `i32`; `0` on NULL `rt`/panic. |
| `kk_runtime_set_sc_enabled` | caller-serialized | `enabled != 0` enables; returns nonzero on success; `0` on NULL `rt`/panic. |
| `kk_runtime_active_reverse_lookup` | caller-serialized | Caller-owned active reverse-lookup identifier `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_set_reverse_lookup` | caller-serialized | `id` is a UTF-8 slice; returns nonzero on success; `0` on NULL `rt`/invalid input/panic. |
| `kk_runtime_symbol_categories` | caller-serialized | Encoded symbol categories `KkBytes`; empty on NULL `rt`/panic. |
| `kk_runtime_convert_output_filters` | caller-serialized | `text` is a UTF-8 slice; returns caller-owned converted text `KkBytes`; empty on NULL `rt`/panic. |

### 2.3 Session lifecycle & input (20)

| Symbol | Threading class | Ownership / lifetime / return notes |
|---|---|---|
| `kk_session_create` | runtime-coupled | Returns a caller-owned `KkSession*` (NULL on panic). Created detached; bind with `kk_session_activate` under the owning runtime lock. Destroy exactly once. |
| `kk_session_destroy` | runtime-coupled | NULL is a no-op. Destroy exactly once; reuse or double destroy is caller UB. |
| `kk_session_activate` | runtime-coupled | Binds `s` to the live `rt` while holding `rt`'s lock; NULL `s`/`rt` is a no-op. |
| `kk_session_deactivate` | runtime-coupled | Releases the runtime association under `rt`'s lock; NULL `s`/`rt` is a no-op. |
| `kk_session_clear` | runtime-coupled | Clears composition state under the owning runtime lock; NULL `s` is a no-op. |
| `kk_session_is_composing` | runtime-coupled | `1`/`0`; `0` on NULL `s`/panic. |
| `kk_session_is_candidate_visible` | runtime-coupled | `1`/`0`; `0` on NULL `s`/panic. |
| `kk_session_residue_text` | runtime-coupled | Caller-owned residue text `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_shift_toggle_raw_text` | runtime-coupled | Caller-owned raw-ASCII text `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_test_key` | runtime-coupled | Returns nonzero if the key would be handled; `0` on NULL `s`/`rt` or panic. |
| `kk_session_note_passthrough_key` | runtime-coupled | Requires the owning runtime lock; returns void; NULL `s` is a no-op. |
| `kk_session_dismiss_associated_if_any` | runtime-coupled | Encoded snapshot `KkBytes`, or empty when nothing was dismissed / NULL `s`/`rt` / panic. |
| `kk_session_handle_key` | runtime-coupled | `direct` is a UTF-8 slice; returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_highlight_candidate` | runtime-coupled | Returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_select_candidate` | runtime-coupled | Returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_change_page` | runtime-coupled | Returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_cancel_candidates` | runtime-coupled | Returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_commit_direct` | runtime-coupled | `text` is a UTF-8 slice; returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_repeat_last_commit` | runtime-coupled | Returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |
| `kk_session_snapshot` | runtime-coupled | Returns caller-owned encoded snapshot `KkBytes`; empty on NULL `s`/`rt` or panic. |

### 2.4 Phrase/exclusion bridge (13)

All 13 phrase/exclusion bridge symbols are `independent`: they take a path
(`db_ptr`/`db_len`) and open the SQLite file per call, with no shared mutable
handle state in Rust. The Swift `KeyKeyPhraseBridge` serializes calls with a
static lock to avoid SQLite busy/lock contention and permission races.

| Symbol | Threading class | Ownership / lifetime / return notes |
|---|---|---|
| `kk_phrase_get_count` | independent | Returns count `>= 0` (`0` when DB/table absent), or `-1` on error/panic. No handles. |
| `kk_phrase_get_row` | independent | Returns one encoded row `KkBytes`, or empty when absent/error/panic. |
| `kk_phrase_get_all` | independent | Returns encoded list of all rows `KkBytes`, or empty on error/panic. |
| `kk_phrase_get_readings_for_char` | independent | `(sys_db, ch)` are UTF-8 slices; returns '|'-delimited readings `KkBytes`, or empty on missing/invalid input/panic. |
| `kk_phrase_add_or_update` | independent | `phrase`/`reading` are UTF-8 slices; returns nonzero on success; `0` on invalid input/DB error/panic. |
| `kk_phrase_delete_row` | independent | Returns nonzero on success; `0` on invalid index/DB error/panic. |
| `kk_phrase_delete_phrase` | independent | `phrase`/`reading` are UTF-8 slices; returns nonzero on success; `0` on invalid input/DB error/panic. |
| `kk_phrase_import_file` | independent | `db`/`file` paths are UTF-8 slices; returns nonzero on success; `0` on invalid path/IO error/panic. |
| `kk_phrase_export_file` | independent | `db`/`file` paths are UTF-8 slices; returns nonzero on success; `0` on invalid path/IO error/panic. |
| `kk_phrase_get_exclusion_count` | independent | Returns count `>= 0` (`0` when DB/table absent), or `-1` on error/panic. |
| `kk_phrase_get_exclusion_row` | independent | Returns one encoded exclusion row `KkBytes`, or empty when absent/error/panic. |
| `kk_phrase_add_exclusion` | independent | `phrase`/`reading` are UTF-8 slices; returns nonzero on success; `0` on invalid input/DB error/panic. |
| `kk_phrase_remove_exclusion` | independent | `phrase`/`reading` are UTF-8 slices; returns nonzero on success; `0` on invalid input/DB error/panic. |

### 2.5 Plist bridge (5)

All 5 plist bridge symbols are `per-handle serialized`: each `KkPlist` handle is
used by at most one thread at a time; distinct handles are independent.

| Symbol | Threading class | Ownership / lifetime / return notes |
|---|---|---|
| `kk_plist_open` | per-handle serialized | `path` is a UTF-8 slice; `read_if_exists != 0` reads an existing file; returns a caller-owned `KkPlist*` (NULL on panic). Destroy exactly once. |
| `kk_plist_destroy` | per-handle serialized | NULL is a no-op. Destroy exactly once; reuse or double destroy is caller UB. |
| `kk_plist_set_string` | per-handle serialized | `key`/`value` are UTF-8 slices; returns void; NULL `p` is a no-op. |
| `kk_plist_get_string` | per-handle serialized | `key` is a UTF-8 slice; returns caller-owned string `KkBytes`, or empty on NULL `p`/missing key/panic. |
| `kk_plist_write` | per-handle serialized | Returns nonzero on write success; `0` on NULL `p`/error/panic. |

## 3. Threading & Locking Contract

### 3.1 Threading classes

| Class | Meaning | Symbols |
|---|---|---|
| **independent** | No shared mutable handle state in Rust; safe from any thread (internal process-wide registry locks are handled inside Rust). | `kk_bytes_free`, `kk_sqlite_runtime_version`, `kk_compose_bopomofo_keys`, all 13 phrase/exclusion bridge symbols |
| **caller-serialized** | Raw Rust `Box` handle with no internal lock. The caller must hold one mutex per `KkRuntime` for all runtime calls and for every session call that takes that runtime. Distinct runtimes are independent. | all 20 runtime lifecycle/queries/settings symbols |
| **runtime-coupled** | A session must be used only with the live runtime it was activated with, and only while holding that runtime's mutex. | all 20 session lifecycle & input symbols |
| **per-handle serialized** | Each handle must be accessed by one thread at a time; distinct handles are independent. | all 5 plist bridge symbols |

Concurrent access to the same runtime/session without the owning runtime mutex,
or to the same plist handle from two threads at once, is a data race and caller
UB at the raw C level. Separate runtimes/sessions/handles may run in parallel.

### 3.2 Raw C caller obligations

1. Create one `KkRuntime` per independent engine instance. Guard every runtime
   symbol and every session symbol that takes that runtime with the same mutex.
2. Create, activate, use, deactivate, and destroy a session only while holding
   the owning runtime's mutex, always passing that same live runtime pointer.
3. Use each `KkPlist` handle from one thread at a time; create/destroy handles
   under the same per-handle discipline.
4. Phrase/exclusion bridge calls are thread-safe at the Rust level, but callers
   that share a database file should serialize per database to avoid SQLite
   busy/lock contention and permission races.
5. Lock ordering rule: never acquire a plist or phrase lock while holding a
   runtime lock, and never acquire a runtime lock while holding a plist or
   phrase lock. No cross-calls exist in the current implementation; keep it
   that way to avoid lock-order inversion.

### 3.3 Supported macOS Swift facade lock discipline

The Swift facade in `MacOS/Shared/KeyKeyEngineWrapper.swift` is the supported
app path. Its required lock discipline is:

- **`KeyKeyRuntime.lock` (`NSRecursiveLock`)** serializes every runtime call,
  every session call that takes the runtime, and runtime/session
  initialization and teardown (`kk_runtime_create`, `kk_runtime_destroy`,
  `kk_session_create`, `kk_session_destroy`, `kk_runtime_check_reload`,
  output filters, etc.). `KeyKeySession` holds its owning runtime's lock around
  all session calls, and nils/invalidates the raw session pointer on destroy so
  later Swift-level calls return safe empty/no-op results.
- **`KeyKeyPlistHandle` internal lock** serializes all `kk_plist_open`,
  `kk_plist_set_string`, `kk_plist_get_string`, `kk_plist_write`, and `deinit`
  destroy calls, with nil raw-handle guards; invalid/nil handles return safe
  defaults (`""` / `false` / no-op).
- **`KeyKeyPhraseBridge` static lock** serializes every phrase/exclusion bridge
  call (the Swift wrapper methods each lock around their FFI call, including
  path conversion). Mutating calls may tighten DB sidecar permissions after
  the FFI call under the same lock (see the data-permissions work).
- **Independent helper allowlist:** the only Swift `kk_*` call sites permitted
  outside a lock region are `kk_sqlite_runtime_version`,
  `kk_compose_bopomofo_keys`, and `kk_bytes_free` (each is independent), plus
  `KeyKeyPlistHandle` and `KeyKeyPhraseBridge` methods whose entire body is
  covered by their own lock.
- **Safe nil/invalidated guards:** Swift wrapper handles (`KeyKeyRuntime`,
  `KeyKeySession`, `KeyKeyPlistHandle`) check their raw pointer and return
  documented safe fallbacks after invalidation; they never pass a destroyed
  pointer to C.
- **`KeyKeyWireDecoder` ownership notes:** `KeyKeyWireReader` owns the `KkBytes`
  returned by the runtime/session symbols and frees it exactly once in `deinit`;
  `kkConsumeBytesToString` frees its `KkBytes` argument with `defer` and
  returns `""` for a NULL/zero-length buffer. `kk_bytes_free` is independent and
  needs no runtime lock. Decoders never retain a freed buffer or free the same
  value twice.
- **Enforcement:** this lock discipline is enforced by the static Swift lock
  audit in `Tools/check-ffi-contract.py` (added by the static-audit task, which
  tokenizes functions and requires every `kk_*` call site to be inside its
  owning lock region or on the allowlist) and by the Swift concurrency/misuse
  tests in `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift`.

## 4. Ownership & Free Rules

- **`KkBytes` layout (frozen):** `{ uint8_t *ptr; size_t len; size_t cap; }`.
  The empty/failure value is `{ NULL, 0, 0 }`. Every non-empty `KkBytes`
  returned by any function is owned by the caller and must be passed to
  `kk_bytes_free` exactly once; it must never be freed with `free()`/`delete`.
- **Out-parameters:** `kk_runtime_create` writes a caller-owned `KkBytes` into
  `*out_err` only when `out_err != NULL` and initialization fails; free it with
  `kk_bytes_free` (freeing the zero-initialized success value is a safe no-op).
  On success and on panic, `*out_err` is untouched.
- **Live-buffer registry:** `kk_bytes_free` only reconstructs and drops the
  original Rust `Vec` when the exact `(ptr, len, cap)` triple is present in a
  process-wide `Mutex<HashSet<...>>` live-allocation registry. Therefore:
  - NULL pointer, `len == 0`, `cap == 0`, `len > cap`, `cap > isize::MAX`,
    caller-owned/stack pointers, and already-freed structs are safe no-ops.
  - This is best-effort hardening, not a general ownership oracle. **ABA
    caveat:** records are raw `(ptr, len, cap)` triples with no allocation
    generation; if a freed allocation's address range is reused by a later
    allocation with an identical `(ptr, len, cap)`, a stale duplicate struct
    could match the new record. Callers must still honor single-free ownership
    semantics.
  - Freeing arbitrary non-library pointers (for example a stack `KkBytes` whose
    fields happen to collide with a live record) is not safe and violates the
    caller precondition.
- **Handles:** `KkRuntime*`, `KkSession*`, and `KkPlist*` are caller-owned
  opaque Rust `Box` pointers. Destroy each non-NULL handle exactly once with
  its matching destroy symbol. Destroying NULL is a no-op. Destroying the same
  handle twice, or using it after destruction, is caller UB at the raw C level.
- **Stack/caller-owned structs:** never pass a caller-allocated `KkBytes` to
  `kk_bytes_free` unless it was returned by a `kk_*` function (or `*out_err`).

## 5. Error & Safe-Fallback Semantics

All error handling preserves the frozen ABI: there are no enriched error
returns or new error codes. Failures and panic map to per-return-type safe
fallbacks:

| Return type | Safe fallback |
|---|---|
| `KkBytes` | empty `KkBytes` (`ptr = NULL`, `len = 0`, `cap = 0`) |
| pointer (`KkRuntime*`, `KkSession*`, `KkPlist*`) | `NULL` |
| `int32_t` status / flag | `0` (false/failed/no-op) |
| count getters (`kk_phrase_get_count`, `kk_phrase_get_exclusion_count`) | `-1` on error/panic (`0` when DB/table is absent) |
| `uint64_t` counts / `i32` flags | `0` |
| `void` / destroy functions | no-op |

### 5.1 `(ptr, len)` string slice semantics

Every string/path argument is a `(const uint8_t *ptr, size_t len)` UTF-8 byte
slice, processed by `slice_to_str` in `ffi.rs`:

- `ptr == NULL` → `""` (regardless of `len`).
- `len == 0` → `""` (even if `ptr` is non-NULL).
- `len > isize::MAX` → `""` (checked before any slice construction).
- Invalid UTF-8 (including overlong encodings, truncated sequences, and lone
  surrogates encoded as bytes) → `""`.
- NUL termination is **not** required; `len` bytes are the whole string.
- Embedded NUL bytes are valid UTF-8 and pass through unchanged (including in
  paths, keys, values, phrases, and readings).
- **Caller memory precondition:** when `ptr != NULL` and
  `0 < len <= isize::MAX`, the memory must be readable for `len` bytes. A
  malicious or buggy "lying pointer" with a huge `len` below `isize::MAX`
  cannot be validated in safe Rust; it is caller UB. Tests exercise the safe
  cases (NULL pointer with huge length, or small readable buffers).

### 5.2 Function-specific safe fallbacks

- `kk_runtime_create`: NULL handle on engine initialization failure or panic;
  error text written to `*out_err` on initialization failure only.
- `kk_runtime_check_reload`: `0` on NULL handle or panic (no reload reported).
- `kk_runtime_set_primary_im`, `kk_runtime_set_reverse_lookup`,
  `kk_runtime_toggle_sc`, `kk_runtime_set_sc_enabled`: `0`/false on NULL handle,
  invalid input, or panic.
- Session navigation/input/snapshot functions: empty `KkBytes` on NULL `s`/`rt`
  or panic; boolean probes return `0` on NULL handle or panic.
- `kk_session_dismiss_associated_if_any`: empty `KkBytes` when there is no
  snapshot to dismiss, or on NULL handles/panic.
- Phrase/exclusion bridge: row getters return empty `KkBytes`; count getters
  return `-1` on DB error or panic; boolean-style mutations return `0` on
  failure/panic and nonzero on success; invalid UTF-8 paths become `""`, which
  does not name a valid database/file and yields the safe failure/default.
- Plist bridge: `kk_plist_open` returns NULL on panic; NULL `p` makes
  `kk_plist_set_string` a no-op, `kk_plist_get_string` return empty, and
  `kk_plist_write` return `0`; missing keys return empty string.

### 5.3 App-side non-silent handling

The Swift/decoder side must treat any empty/error return as "no valid result":
`KeyKeyWireReader` bounds-checks lengths/counts and returns `nil` on malformed
or truncated payloads; `KeyKeyWireDecoder` snapshots carrying malformed
payloads must not report engine/UI effects (`hasEngineOrUIEffects == false`)
and must never commit bogus text or candidates as if valid. Parsers for plist,
CIN, custom phrases, and English text treat malformed/oversized input as
empty/default and do not substitute approximated content for valid state.
Empty results are never reinterpreted as a valid empty-but-prefixed change that
commits content.

## 6. Misuse/Lifetime Matrix

`UB` means an unavoidable caller precondition violation at the raw C level
(Rust cannot validate pointer provenance); `safe` means the library returns a
documented fallback or no-op.

| Misuse / lifetime case | Raw C ABI behavior | Swift facade behavior |
|---|---|---|
| NULL handle (`NULL` `rt`/`s`/`p`) | safe: documented empty/`0`/no-op fallback | safe: nil/invalidated guard returns empty/default/no-op |
| Destroyed handle passed again | **caller UB** (raw `Box::from_raw` dereference); cannot be made safe without read-only `ffi.rs` changes | wrapper nils raw pointer on destroy; subsequent Swift calls return safe defaults and never reach C |
| Double destroy of same handle | **caller UB** | wrapper guards/nils pointer, so destroy path is idempotent at Swift level |
| Destroying NULL handle | safe no-op | safe no-op |
| Session used with wrong runtime | **caller UB** (runtime/session mismatch precondition) | `KeyKeySession` always pairs with its owning `KeyKeyRuntime`; pairing misuse is rejected/guarded at Swift level |
| Session used after runtime destroy / runtime re-init | **caller UB** | wrapper invalidates sessions when runtime is destroyed/torn down; Swift calls return safe defaults |
| Session activated with NULL runtime | safe no-op | guarded; no FFI call with NULL runtime |
| Duplicate/live `kk_bytes_free` of the same returned value | safe no-op for immediate structural duplicate; single-free still required (ABA caveat; duplicate of a `(ptr,len,cap)` later reused by a live allocation could corrupt) | `KeyKeyWireReader`/`kkConsumeBytesToString` free exactly once via `deinit`/`defer` |
| Freeing NULL/zero or `len > cap`/`cap > isize::MAX` `KkBytes` | safe no-op | safe no-op |
| Freeing caller-owned/stack/invalid `KkBytes` pointer | structurally invalid fields are no-ops; a forged triple colliding with a live record is **caller UB** | wrapper only frees FFI-returned buffers |
| Plist handle closed then used | **caller UB** at raw C | `KeyKeyPlistHandle` guards/nils after destroy; returns `""`/`false`/no-op |
| Runtime re-initialization after destroy | **caller UB** if old handles survive; new handle is independent | old Swift instance invalidated; new `KeyKeyRuntime` gets a fresh handle |
| Concurrent shared-runtime access without holding the runtime mutex | data race / **caller UB** | `KeyKeyRuntime.lock` serializes all access; parallel shared calls are deterministic |
| Concurrent per-handle plist use from two threads | data race / **caller UB** | `KeyKeyPlistHandle` internal lock serializes all calls |
| Cancellation/reentrancy during handling | not synchronized internally; caller must serialize via the owning runtime mutex | recursive runtime lock allows reentrant Swift calls on the same thread; no cross-lock inversion with plist/phrase locks |
| Non-NULL pointer with zero length | safe → `""` | same through UTF-8 helper |
| NULL pointer with non-zero length | safe → `""` | same |
| `len == usize::MAX` / `isize::MAX + 1` | safe → `""` before slice construction (for string slices); no dereference | same |
| Invalid/overlong/truncated UTF-8 | safe → `""` for string inputs | same; decoders return empty/default |
| Embedded NUL in paths/keys/values/phrases | valid UTF-8, passes through unchanged | same (filesystem calls receive the embedded-NUL path byte-for-byte and fail safely as an invalid path) |
| Lying pointer with huge `len <= isize::MAX` | **caller UB** (unreadable memory cannot be validated in safe Rust) | Swift helpers pass only valid buffer pointers/lengths |
| Oversized strings/paths | accepted as long as readable and `<= isize::MAX`; no ABI-level cap; callers/parsers enforce app-side caps before unbounded work | decoders/parsers enforce bounds and return empty/default |
| Truncated wire payload / huge counts or lengths / trailing bytes | N/A (wire decoding is app-side) | `KeyKeyWireReader` returns `nil`/bounded reads; `KeyKeyWireDecoder` yields default/empty snapshot with no engine/UI effects |
| Malformed plist/CIN/custom phrase/English input | N/A (parsing is app-side) | parsers return empty/default without committing bogus content |

## 7. Panic Containment

- Every exported `kk_*` symbol is implemented as
  `#[no_mangle] pub extern "C" fn` in `EngineRust/src/ffi.rs`, and every body
  is wrapped in `std::panic::catch_unwind(AssertUnwindSafe(...))` (or the
  equivalent `let _ = catch_unwind(...)` for void functions).
- A Rust panic never unwinds across the C/Objective-C/Swift boundary. Per
  return type, a caught panic yields: `KkBytes::empty()` (NULL/0/0), `0`, `-1`
  (the two phrase count getters), a NULL handle pointer, or a no-op/void return.
- The live-buffer registry mutex recovers from poisoning with
  `unwrap_or_else(|e| e.into_inner())`, so a panic while holding it does not
  poison subsequent `kk_bytes_free` calls.
- Panic containment is verified statically by `Tools/check-ffi-contract.py`
  (every exported body must contain `catch_unwind`) and by existing Rust ABI
  smoke tests.

## 8. Size/Input Caps & App-Side Handling

- The C ABI does not add new size limits in Milestone 2. String slices already
  reject `len > isize::MAX` as empty before any slice construction, and
  functions do not preallocate from unvalidated length fields.
- Structural size/format caps belong in the app-side decoders/parsers and Swift
  wrappers and must be enforced **before** unbounded allocation or work:
  - `KeyKeyWireReader` checks that each `u32` length/count fits in the
    remaining payload before slicing; `readString` returns `nil` on truncation
    and the reader never advances past `raw.len`.
  - `KeyKeyWireDecoder` treats any truncated/malformed/trailing-byte payload as
    an invalid snapshot (defaults, `hasEngineOrUIEffects == false`) and never
    commits incorrect text/candidates.
  - Plist/CIN/custom-phrase/English parsers reject malformed or oversized
    structures with empty/default results rather than partial bogus content.
- No valid state is silently substituted for an invalid input: fallbacks are
  the documented empty/default/`0`/`-1`/`false` values, and the app treats them
  as "no valid result" rather than "empty valid value".
- These boundaries are exercised by `Tools/tests/kk_abi_property.c` (bounded
  deterministic corpus over all 61 symbols, including oversized strings, null
  plus huge lengths, invalid UTF-8, embedded NUL, and path/plist/CIN text
  cases) and `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift` (wire/parser fuzz
  and concurrency/misuse coverage).

## 9. Enforcement & Verification

| Check | What it enforces |
|---|---|
| `Tools/check-ffi-contract.py` (added by FFI static-audit task) | Header 61-symbol inventory; header/export parity against `EngineRust/src/ffi.rs`; `catch_unwind` presence for every export; `docs/FFI_CONTRACT.md` coverage of every symbol/family/threading class/ownership/panic contract; per-symbol valid + malformed test coverage in `Tools/tests/kk_abi_property.c` and the Rust/Swift test suites; Swift lock audit on `MacOS/Shared/KeyKeyEngineWrapper.swift` with the independent allowlist. Fails nonzero naming `file:symbol:reason`. |
| `Tools/verify-sync-guards.py --repo-root .` and `Tools/sync-guards.py` | Header/export parity, required fork test/tool artifacts, and shared-engine sync guards after upstream syncs. |
| `Tools/run-c-abi-tests.sh` (normal and `--asan`) | Builds/links the Rust staticlib with `Tools/tests/kk_abi_smoke.c` and the C ABI property harness; exercise valid/malformed/ownership cases for all 61 symbols and pthread concurrency (separate runtimes/sessions, serialized shared runtime, independent phrase/plist handles, duplicate/invalid `kk_bytes_free`). |
| `Tools/run-sanitizer-tests.sh asan` / `tsan` | AddressSanitizer and ThreadSanitizer passes over the Rust boundary tests and the C property/concurrency harness (TSan added for the property harness concurrency cases). |
| `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift` | Deterministic seeded wire/parser fuzz (returns empty/default/no bogus committed content), Swift lock-discipline concurrency tests, and misuse tests (nil/destroyed/wrong-pairing/repeated cleanup safe at Swift level). |
| `Tools/run-fixture-tests.sh` and CI workflows | Runs the fixture suites, `verify-sync-guards.py`, and the contract checker so regressions fail the documented local/CI commands. |
| `EngineRust/tests/ffi_abi_smoke.rs`, `EngineRust/tests/text_boundary_unicode.rs` | Existing Rust FFI ABI smoke (12 tests, including header/export parity and panic containment) and Unicode boundary (5 tests) coverage. |
| `Tools/audit-privacy-license.py --source-only` / `--upstream-mode` | Offline IME firewall (zero network in `KeyKey.app`/engine boundary) and fork/upstream token hygiene. |

## 10. Residual Limitations

- **Raw C destroyed-handle/use-after-free cannot be made safe** without
  modifying the read-only downstream `EngineRust/src/ffi.rs` (for example, a
  handle-generation registry). This contract therefore documents destroyed
  handle reuse as a caller precondition/UB at the raw C level; the Swift facade
  guards it for the app path, and raw C tests cover the safe structural cases.
- **Any future shared-engine safety change** (handle generations, richer error
  returns, locking inside Rust) must be proposed upstream to
  `keithligh/KeyKeyWin` and preserved with a sync guard in
  `Tools/sync-guards.py` / `Tools/verify-sync-guards.py`; it must not be edited
  directly here.
- **`live_buffer_registry` ABA caveat:** the registry keys on raw
  `(ptr, len, cap)` without allocation generations, so it prevents structural
  and immediate repeated frees but cannot detect a stale duplicate whose range
  was reused by a later allocation with an identical triple. Single-free
  ownership remains the caller's obligation.
- **Lying non-NULL pointer with a large `len <= isize::MAX`** cannot be
  validated in safe Rust; callers must pass readable memory. ABI validators
  only reject NULL/zero/over-`isize::MAX` lengths and invalid UTF-8.
- **Frozen ABI:** fallback semantics (empty/`0`/`-1`/`false`/no-op) are the
  only error channel; enriched error types or extra symbols are out of scope
  for this milestone.
- **Read-only downstream mirror:** `EngineRust/` is not edited by macOS work;
  `ffi.rs` comments and behavior are reference only.

## 11. References

- `include/keykey_engine_ffi.h` — frozen C ABI declarations and contract
  comments.
- `EngineRust/src/ffi.rs` — read-only reference implementation (`KkBytes`,
  `live_buffer_registry`, `slice_to_str`, panic-contained exports).
- `MacOS/Shared/KeyKeyEngineWrapper.swift` — `KeyKeyRuntime`, `KeyKeySession`,
  `KeyKeyPlistHandle`, `KeyKeyPhraseBridge` lock discipline and guards.
- `MacOS/Shared/KeyKeyWireDecoder.swift` — `KeyKeyWireReader`,
  `kkConsumeBytesToString`, wire bounds checks and ownership.
- `MacOS/Shared/PlistStore.swift`, `MacOS/Shared/CinHelper.swift` —
  app-side plist/CIN/custom parser boundaries and caps.
- `Tools/verify-sync-guards.py`, `Tools/sync-guards.py` — header/export parity
  and upstream sync guards.
- `Tools/check-ffi-contract.py`, `Tools/tests/kk_abi_property.c`,
  `Tools/run-c-abi-tests.sh`, `Tools/run-sanitizer-tests.sh`,
  `Tools/run-fixture-tests.sh`, `Tools/audit-privacy-license.py` — enforcement
  tooling.
- `EngineRust/tests/ffi_abi_smoke.rs`, `EngineRust/tests/text_boundary_unicode.rs`,
  `Tools/tests/kk_abi_smoke.c` — existing ABI smoke and Unicode boundary tests.
- Prior milestone spec:
  `docs/plans/2026-12-31/keykeymac-hardening/qa-foundation/SPEC.md`.
- Current milestone spec and reference:
  `docs/plans/2027-01-01/keykeymac-m2/ffi-contract/SPEC.md`,
  `docs/plans/2027-01-01/keykeymac-m2/references/ffi-abi-threading-contract.md`.
- External references:
  - Rust Nomicon FFI / unwinding: https://doc.rust-lang.org/nomicon/ffi.html
  - `std::panic::catch_unwind`: https://doc.rust-lang.org/std/panic/fn.catch_unwind.html
  - `slice::from_raw_parts` preconditions: https://doc.rust-lang.org/std/slice/fn.from_raw_parts.html
  - Rust sanitizer flags: https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
  - AddressSanitizer: https://clang.llvm.org/docs/AddressSanitizer.html
  - ThreadSanitizer: https://clang.llvm.org/docs/ThreadSanitizer.html
