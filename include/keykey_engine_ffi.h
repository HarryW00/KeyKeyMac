/*
 * keykey_engine_ffi.h
 *
 * C99 / Objective-C / Swift Bridging-Header for EngineRust (libkeykey_engine.a)
 * Derived 1:1 from KeyKeyWin v1.0.16 EngineRust/src/ffi.rs & KeyKeyEngine.h.
 * KeyKeyWin created by Keith Li. MIT License.
 *
 * ---------------------------------------------------------------------------
 * FFI CONTRACT SUMMARY (full spec: docs/FFI_CONTRACT.md)
 * ---------------------------------------------------------------------------
 * Stability: this C ABI is frozen in the current milestone. There are exactly
 * 61 exported kk_* symbols across five families: memory & diagnostics (3),
 * runtime lifecycle/queries/settings (20), session lifecycle & input (20),
 * phrase/exclusion bridge (13), and plist bridge (5). Do not add, remove, or
 * reorder declarations, change signatures, or change the KkBytes layout.
 *
 * Panic containment: every exported function is implemented in Rust with
 * catch_unwind; no panic unwinds across the C boundary. On panic each function
 * returns its safe fallback for its return type: an empty KkBytes (NULL/0/0),
 * 0, -1 (the two count getters), NULL, or a no-op for void/destroy functions.
 *
 * Strings: every (ptr, len) pair is a UTF-8 byte slice. A NULL pointer, zero
 * length, len > isize::MAX, or invalid UTF-8 yields the empty string "" (see
 * slice_to_str in ffi.rs); NUL termination is not required, and embedded NUL
 * bytes are valid UTF-8 and pass through unchanged. Caller precondition: when
 * ptr != NULL and 0 < len <= isize::MAX, the memory must be readable for len
 * bytes; a lying pointer or wrong-sized/read-only buffer is caller UB that
 * Rust cannot validate.
 *
 * Threading classes:
 *   - independent: no shared mutable handle state; safe from any thread.
 *     kk_bytes_free, kk_sqlite_runtime_version, kk_compose_bopomofo_keys, and
 *     every phrase/exclusion bridge call (each opens its SQLite file itself).
 *   - caller-serialized: raw Rust Box handles with no internal lock. The
 *     caller must hold one mutex per KkRuntime for all runtime calls and for
 *     every session call that takes that runtime.
 *   - runtime-coupled: a session belongs to the live runtime it was activated
 *     with and must be used under that same runtime's mutex and pointer.
 *   - per-handle serialized: each KkPlist handle is used by at most one thread
 *     at a time; distinct handles are independent.
 *
 * Lock ordering: never acquire the plist/phrase lock while holding a runtime
 * lock or vice versa (no cross-calls exist today; keep it that way).
 *
 * KkBytes ownership: every non-empty KkBytes returned by any function (and a
 * non-empty *out_err written by kk_runtime_create) is owned by the caller and
 * must be freed exactly once with kk_bytes_free. NULL/zero, len > cap,
 * cap > isize::MAX, caller-owned/stack, and already-freed structs are safe
 * no-ops in kk_bytes_free, but single-free remains the caller's obligation
 * (the live-allocation registry has a documented ABA caveat). Never free a
 * pointer not produced by this library.
 *
 * Handle lifetime: passing NULL handles is safe and returns the documented
 * empty/0/false/no-op fallback. Passing an already-destroyed handle, or using
 * a session with a wrong or destroyed runtime, is caller UB at the raw C
 * level; raw C callers must destroy each non-NULL handle exactly once and
 * never reuse it afterwards. The macOS Swift facade (KeyKeyRuntime.lock,
 * KeyKeyPlistHandle, KeyKeyPhraseBridge) serializes calls and guards
 * invalidated handles; see docs/FFI_CONTRACT.md.
 *
 * Memory rule: Every KkBytes returned by any kk_* function MUST be freed with
 * kk_bytes_free(buf). All string inputs are UTF-8 byte slices (ptr + byte_len);
 * they do NOT need NUL termination.
 */

#ifndef KEYKEY_ENGINE_FFI_H
#define KEYKEY_ENGINE_FFI_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Opaque Rust handles */
typedef struct KkRuntime KkRuntime;
typedef struct KkSession KkSession;
typedef struct KkPlist   KkPlist;

/*
 * Owned byte buffer allocated by Rust; release via kk_bytes_free().
 *
 * An empty/failed result is { NULL, 0, 0 }. A non-empty buffer is owned by the
 * caller and must be passed to kk_bytes_free exactly once. The same struct
 * value must not be freed twice; the null/zero and len > cap checks in
 * kk_bytes_free are safe no-ops, while duplicate frees of distinct copies of
 * a live record are only guarded best-effort (live-buffer registry ABA caveat
 * documented in ffi.rs). The layout of this struct is frozen.
 */
typedef struct KkBytes {
    uint8_t *ptr;
    size_t   len;
    size_t   cap;
} KkBytes;

/* OpenVanilla / KeyKey canonical non-printable key codes (OVKeyCode) */
enum {
    KK_KEY_HOME      = 1,
    KK_KEY_END       = 4,
    KK_KEY_BACKSPACE = 8,
    KK_KEY_TAB       = 9,
    KK_KEY_PAGE_UP   = 11,
    KK_KEY_PAGE_DOWN = 12,
    KK_KEY_RETURN    = 13,
    KK_KEY_ESC       = 27,
    KK_KEY_LEFT      = 28,
    KK_KEY_RIGHT     = 29,
    KK_KEY_UP        = 30,
    KK_KEY_DOWN      = 31,
    KK_KEY_SPACE     = 32,
    KK_KEY_DELETE    = 127
};

/* OpenVanilla / KeyKey modifier bitmask (OVKeyMask) */
enum {
    KK_MOD_ALT         = 0x0001u,
    KK_MOD_OPT         = 0x0002u,
    KK_MOD_ALT_OPT     = 0x0003u,
    KK_MOD_CTRL        = 0x0004u,
    KK_MOD_SHIFT       = 0x0008u,
    KK_MOD_COMMAND     = 0x0010u,
    KK_MOD_NUMLOCK     = 0x0020u, /* Set for physical Numpad keys (0-9, ., +, -, *, /) */
    KK_MOD_CAPSLOCK    = 0x0040u,
    KK_MOD_DIRECT_TEXT = 0x0080u
};

/* -------------------------------------------------------------------------
 * Memory & Diagnostics (3 symbols)
 *
 * Threading: independent - no shared mutable handle state; safe from any
 * thread. kk_bytes_free uses a process-wide live-allocation registry under an
 * internal mutex; it is thread-safe, but single-free of a given KkBytes value
 * remains the caller's obligation.
 * Ownership: returned KkBytes are caller-owned (free with kk_bytes_free).
 * NULL/zero, len > cap, cap > isize::MAX, caller-owned, and already-freed
 * structs are safe no-ops (best-effort; ABA caveat documented in ffi.rs).
 * Lifetime/preconditions: string inputs follow the (ptr, len) UTF-8 slice
 * rules above. A non-null pointer with len > 0 requires readable memory for
 * len bytes (caller UB otherwise).
 * Panic containment: every symbol is catch_unwind-wrapped; panic yields an
 * empty KkBytes or a no-op.
 * ------------------------------------------------------------------------- */

/* Independent; frees exactly one caller-owned KkBytes. Invalid/null/already-
 * freed structs are safe no-ops (single-free obligation; ABA caveat). */
void    kk_bytes_free(KkBytes buf);
/* Independent; returns the SQLite library version string, or empty on panic.
 * Caller frees the result with kk_bytes_free. */
KkBytes kk_sqlite_runtime_version(void);
/* Independent; layout and keys are UTF-8 slices (invalid/overlong -> "");
 * returns the composed Bopomofo syllable string, or empty on panic. */
KkBytes kk_compose_bopomofo_keys(
    const uint8_t *layout_ptr, size_t layout_len,
    const uint8_t *keys_ptr,   size_t keys_len);

/* -------------------------------------------------------------------------
 * Engine Runtime (20 symbols)
 *
 * Threading: caller-serialized. Raw KkRuntime* is a Rust Box pointer with no
 * internal lock. The caller must hold one mutex per runtime for every call in
 * this family and for every session call that takes that runtime. Concurrent
 * access to the same runtime without that mutex is a data race (caller UB).
 * Distinct runtimes are independent and may run concurrently.
 * Ownership: kk_runtime_create returns a caller-owned handle destroyed exactly
 * once with kk_runtime_destroy; returned KkBytes are caller-owned (free with
 * kk_bytes_free). On failure kk_runtime_create returns NULL and writes an
 * owned message into *out_err when out_err is non-NULL; on success *out_err is
 * untouched (zero-initialize it before the call).
 * Lifetime/preconditions: NULL rt is safe and returns the documented empty/0/
 * false fallback; destroying NULL is a no-op. Using a destroyed handle or
 * destroying it twice is caller UB at the raw C level. kk_runtime_destroy
 * invalidates every session associated with the runtime.
 * Panic containment: every symbol is catch_unwind-wrapped; panic yields an
 * empty KkBytes, 0, or a no-op.
 * ------------------------------------------------------------------------- */

/* Caller-serialized. Creates a runtime; returns NULL on error (storing a
 * caller-owned error KkBytes in *out_err when non-NULL) or on panic (out_err
 * is untouched). */
KkRuntime *kk_runtime_create(
    const uint8_t *data_dir_ptr, size_t data_dir_len,
    const uint8_t *user_dir_ptr, size_t user_dir_len,
    const uint8_t *locale_ptr,   size_t locale_len,
    KkBytes       *out_err);

/* Caller-serialized. NULL is a no-op. Destroys the handle and invalidates
 * sessions bound to it; reuse or double destroy is caller UB. */
void     kk_runtime_destroy(KkRuntime *rt);
KkBytes  kk_runtime_database_version(const KkRuntime *rt);
int32_t  kk_runtime_is_mmap_active(const KkRuntime *rt);
uint64_t kk_runtime_unigram_count(const KkRuntime *rt);
uint64_t kk_runtime_bigram_count(const KkRuntime *rt);

/* Caller-serialized. force: 0=throttled, 1=force reload, 2=check file stamps
 * immediately. Returns nonzero when a reload occurred; 0 on NULL/panic. */
int32_t  kk_runtime_check_reload(KkRuntime *rt, int32_t force, int32_t signaled);

KkBytes  kk_runtime_get_appearance(const KkRuntime *rt);
KkBytes  kk_runtime_available_ims(const KkRuntime *rt);
KkBytes  kk_runtime_primary_im(const KkRuntime *rt);
KkBytes  kk_runtime_primary_im_localized(const KkRuntime *rt);
/* Caller-serialized. Returns nonzero on success; 0 on NULL/invalid/panic. */
int32_t  kk_runtime_set_primary_im(KkRuntime *rt, const uint8_t *id_ptr, size_t id_len);
KkBytes  kk_runtime_cycle_next_im(KkRuntime *rt);

int32_t  kk_runtime_is_sc_enabled(const KkRuntime *rt);
/* Caller-serialized. Returns the new enabled state as i32; 0 on NULL/panic. */
int32_t  kk_runtime_toggle_sc(KkRuntime *rt);
/* Caller-serialized. enabled != 0 enables; returns nonzero on success; 0 on
 * NULL/panic. */
int32_t  kk_runtime_set_sc_enabled(KkRuntime *rt, int32_t enabled);

KkBytes  kk_runtime_active_reverse_lookup(const KkRuntime *rt);
/* Caller-serialized. Returns nonzero on success; 0 on NULL/invalid/panic. */
int32_t  kk_runtime_set_reverse_lookup(KkRuntime *rt, const uint8_t *id_ptr, size_t id_len);

KkBytes  kk_runtime_symbol_categories(const KkRuntime *rt);
KkBytes  kk_runtime_convert_output_filters(
    const KkRuntime *rt, const uint8_t *text_ptr, size_t text_len);

/* -------------------------------------------------------------------------
 * Input Session (20 symbols; one per active IMKInputController / text client)
 *
 * Threading: runtime-coupled. A session is bound to the live runtime it was
 * activated with and must be used only while holding that runtime's mutex (the
 * same lock that serializes its KkRuntime). No internal locks exist. Distinct
 * session/runtime pairs may run concurrently when each uses its own lock.
 * Ownership: handles come from kk_session_create and are destroyed exactly once
 * with kk_session_destroy (NULL is a no-op). Returned snapshot/string KkBytes
 * are caller-owned and freed with kk_bytes_free.
 * Lifetime/preconditions: NULL s or rt is safe and returns empty/0/no-op.
 * Never use a session with a different or NULL runtime, never after
 * kk_runtime_destroy or kk_session_destroy (caller UB at raw C level). Pass
 * the same live runtime that was used for activation.
 * Panic containment: every symbol is catch_unwind-wrapped; panic yields an
 * empty KkBytes, 0, or a no-op.
 * ------------------------------------------------------------------------- */

/* Creates a detached session (NULL on panic). Bind it to a live runtime via
 * kk_session_activate while holding that runtime's mutex. */
KkSession *kk_session_create(void);
/* NULL is a no-op. Destroy exactly once; reuse is caller UB. */
void       kk_session_destroy(KkSession *s);
/* Runtime-coupled. Binds s to the live rt under rt's lock; NULL is a no-op. */
void       kk_session_activate(KkSession *s, KkRuntime *rt);
/* Runtime-coupled. Releases association with rt; NULL is a no-op. */
void       kk_session_deactivate(KkSession *s, KkRuntime *rt);
void       kk_session_clear(KkSession *s);

int32_t    kk_session_is_composing(const KkSession *s);
int32_t    kk_session_is_candidate_visible(const KkSession *s);
KkBytes    kk_session_residue_text(const KkSession *s, const KkRuntime *rt);
KkBytes    kk_session_shift_toggle_raw_text(const KkSession *s, const KkRuntime *rt);

/* Runtime-coupled. Returns nonzero if the key is handled; 0 on NULL/panic. */
int32_t    kk_session_test_key(
    KkSession *s, KkRuntime *rt, uint32_t key_code, uint32_t mods);
/* Runtime-coupled; requires s's owning runtime lock. NULL is a no-op. */
void       kk_session_note_passthrough_key(
    KkSession *s, uint32_t key_code, uint32_t mods);

/* Runtime-coupled. Returns an empty KkBytes when there is nothing to dismiss
 * or when s/rt is NULL or a panic occurs. */
KkBytes    kk_session_dismiss_associated_if_any(KkSession *s, const KkRuntime *rt);

/* Runtime-coupled. direct is a UTF-8 slice; returns an empty KkBytes on
 * NULL s/rt or panic. Caller frees the snapshot bytes. */
KkBytes    kk_session_handle_key(
    KkSession *s, KkRuntime *rt,
    uint32_t key_code, uint32_t mods,
    const uint8_t *direct_ptr, size_t direct_len);

KkBytes    kk_session_highlight_candidate(
    KkSession *s, KkRuntime *rt, size_t global_idx);
KkBytes    kk_session_select_candidate(
    KkSession *s, KkRuntime *rt, size_t page_local_idx);
KkBytes    kk_session_change_page(
    KkSession *s, KkRuntime *rt, int32_t next_page);
KkBytes    kk_session_cancel_candidates(KkSession *s, KkRuntime *rt);

/* Runtime-coupled. text is a UTF-8 slice; returns an empty KkBytes on NULL
 * s/rt or panic. */
KkBytes    kk_session_commit_direct(
    KkSession *s, KkRuntime *rt,
    const uint8_t *text_ptr, size_t text_len);
KkBytes    kk_session_repeat_last_commit(KkSession *s, KkRuntime *rt);
KkBytes    kk_session_snapshot(
    const KkSession *s, const KkRuntime *rt, int32_t handled);

/* -------------------------------------------------------------------------
 * User Phrase & Exclusion Database Bridge (13 symbols; Preferences App)
 *
 * Threading: independent. No shared mutable handle state in Rust; each call
 * takes a path (db_ptr/db_len) and opens the SQLite file itself, so it is safe
 * from any thread. App-level callers (macOS Swift KeyKeyPhraseBridge)
 * serialize calls per database with a static lock to avoid SQLite busy/lock
 * contention and permission races.
 * Ownership: returned KkBytes are caller-owned (free with kk_bytes_free).
 * Path/text arguments follow the (ptr, len) UTF-8 slice rules above (NULL/
 * zero/overlong/invalid UTF-8 -> empty string, which does not name a valid
 * database/file). Count getters return -1 on error/panic, boolean-style
 * mutations return 0 on failure/panic and nonzero on success, and row getters
 * return an empty KkBytes when absent/error/panic.
 * Lifetime/preconditions: no handles to destroy. A non-empty slice requires
 * readable memory for len bytes (caller UB otherwise). Mutating calls require
 * a writable database path and may create/initialize the DB per user_db rules.
 * Panic containment: every symbol is catch_unwind-wrapped; panic yields an
 * empty KkBytes, -1 (count getters), or 0.
 * ------------------------------------------------------------------------- */

/* Independent. Returns count >= 0 (0 when absent), or -1 on error/panic. */
int32_t kk_phrase_get_count(const uint8_t *db_ptr, size_t db_len);
/* Independent. Returns one encoded row, or empty when absent/error/panic. */
KkBytes kk_phrase_get_row(const uint8_t *db_ptr, size_t db_len, int32_t row_index);
/* Independent. Returns all encoded rows, or empty on error/panic. */
KkBytes kk_phrase_get_all(const uint8_t *db_ptr, size_t db_len);

/* Independent. Returns '|'-delimited readings for a single Hanzi from system
 * lexicon/KLM, or empty on missing/invalid input/panic. */
KkBytes kk_phrase_get_readings_for_char(
    const uint8_t *sys_db_ptr, size_t sys_db_len,
    const uint8_t *ch_ptr,     size_t ch_len);

/* Independent. Returns nonzero on success; 0 on invalid input/DB error/panic. */
int32_t kk_phrase_add_or_update(
    const uint8_t *db_ptr,      size_t db_len,
    const uint8_t *phrase_ptr,  size_t phrase_len,
    const uint8_t *reading_ptr, size_t reading_len);

int32_t kk_phrase_delete_row(const uint8_t *db_ptr, size_t db_len, int32_t row_index);
int32_t kk_phrase_delete_phrase(
    const uint8_t *db_ptr,      size_t db_len,
    const uint8_t *phrase_ptr,  size_t phrase_len,
    const uint8_t *reading_ptr, size_t reading_len);

/* Independent. Return nonzero on success; 0 on invalid path/IO error/panic. */
int32_t kk_phrase_import_file(
    const uint8_t *db_ptr,   size_t db_len,
    const uint8_t *file_ptr, size_t file_len);
int32_t kk_phrase_export_file(
    const uint8_t *db_ptr,   size_t db_len,
    const uint8_t *file_ptr, size_t file_len);

/* Independent. Returns count >= 0 (0 when absent), or -1 on error/panic. */
int32_t kk_phrase_get_exclusion_count(const uint8_t *db_ptr, size_t db_len);
KkBytes kk_phrase_get_exclusion_row(const uint8_t *db_ptr, size_t db_len, int32_t row_index);
int32_t kk_phrase_add_exclusion(
    const uint8_t *db_ptr,      size_t db_len,
    const uint8_t *phrase_ptr,  size_t phrase_len,
    const uint8_t *reading_ptr, size_t reading_len);
int32_t kk_phrase_remove_exclusion(
    const uint8_t *db_ptr,      size_t db_len,
    const uint8_t *phrase_ptr,  size_t phrase_len,
    const uint8_t *reading_ptr, size_t reading_len);

/* -------------------------------------------------------------------------
 * Atomic Apple XML Plist Helper (5 symbols)
 *
 * Threading: per-handle serialized. Each KkPlist handle must be used by at
 * most one thread at a time (no internal lock in Rust). Distinct handles are
 * independent and may be used concurrently. The macOS Swift facade
 * (KeyKeyPlistHandle) wraps every call, including deinit, in an internal
 * NSRecursiveLock.
 * Ownership: kk_plist_open returns a caller-owned handle (NULL only on panic),
 * destroyed exactly once with kk_plist_destroy (NULL is a no-op). Returned
 * KkBytes are caller-owned (free with kk_bytes_free).
 * Lifetime/preconditions: NULL p is safe: set_string is a no-op, get_string
 * returns empty, write returns 0. Using a handle after kk_plist_destroy or
 * destroying it twice is caller UB at the raw C level. Path/keys/values follow
 * the (ptr, len) UTF-8 slice rules above.
 * Panic containment: every symbol is catch_unwind-wrapped; panic yields NULL,
 * an empty KkBytes, 0, or a no-op.
 * ------------------------------------------------------------------------- */

/* Per-handle serialized. read_if_exists != 0 reads an existing file; returns
 * NULL on panic. Caller destroys the handle with kk_plist_destroy. */
KkPlist *kk_plist_open(const uint8_t *path_ptr, size_t path_len, int32_t read_if_exists);
/* Per-handle serialized. NULL is a no-op; destroy exactly once; reuse is UB. */
void     kk_plist_destroy(KkPlist *p);
/* Per-handle serialized. NULL p is a no-op; keys/values are UTF-8 slices. */
void     kk_plist_set_string(
    KkPlist *p,
    const uint8_t *k_ptr, size_t k_len,
    const uint8_t *v_ptr, size_t v_len);
/* Per-handle serialized. Returns empty on NULL p/missing key/panic. */
KkBytes  kk_plist_get_string(KkPlist *p, const uint8_t *k_ptr, size_t k_len);
/* Per-handle serialized. Returns nonzero on write success; 0 on NULL/error/
 * panic. */
int32_t  kk_plist_write(KkPlist *p);

#ifdef __cplusplus
}
#endif

#endif /* KEYKEY_ENGINE_FFI_H */
