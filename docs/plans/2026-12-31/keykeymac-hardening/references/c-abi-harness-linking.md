# Reference: C ABI Harness Compilation, Linking & FFI Safety

- **Verified**: 2026-12-31 with local toolchain spike (macOS 27.4, Apple Swift 6.2/clang, Rust 1.98.1).
- **Official / local references**:
  - Local `clang`, `nm`, `ld`
  - https://doc.rust-lang.org/nomicon/ffi.html
  - https://doc.rust-lang.org/std/panic/fn.catch_unwind.html
  - `include/keykey_engine_ffi.h`

## Verified local spike (feasibility evidence)

Commands used against a debug staticlib (no repo code changes; temp source in `/tmp` removed after run):

```sh
cargo build --manifest-path EngineRust/Cargo.toml --lib
clang -I include /tmp/kk_smoke_test.c \
  EngineRust/target/debug/libkeykey_engine.a \
  -lsqlite3 -framework CoreFoundation \
  -o /tmp/kk_smoke_test
/tmp/kk_smoke_test
# observed output:
# sqlite=3.54.0
# bpmf_len=8
```

- `libkeykey_engine.a` is Rust `crate-type = ["staticlib", "rlib"]`; exported symbols have C names `_kk_*` (`nm -gU`).
- Static library dependencies are **not propagated** at final link boundary; pass `-lsqlite3 -framework CoreFoundation` (and any additional native libs required by future code) explicitly.
- Universal `build/universal/libkeykey_engine.a` produced by `lipo` works on host architecture; for C harness run on host arm64 use `aarch64-apple-darwin` build or universal archive.
- Existing `Tools/build-macos.sh` Swift link flags provide comparison: `-lsqlite3 -framework CoreFoundation -framework CoreText -framework Carbon -framework InputMethodKit -framework AppKit`; C harness only directly calls Rust FFI/sqlite/CoreFoundation, so minimal flags should be verified as harness evolves.

## Project harness plan

- **Rust integration layer** (`EngineRust/tests/ffi_abi_smoke.rs`):
  - Calls exported `extern "C"` functions from `keykey_engine::ffi` directly.
  - Families: memory/diagnostics (`kk_sqlite_runtime_version`, `kk_bytes_free`, `kk_compose_bopomofo_keys`), runtime lifecycle (`kk_runtime_create/destroy`, setters, appearance/IMs/symbols/filters), session lifecycle (`kk_session_create/activate/test_key/handle_key/snapshot/commit_direct/select/highlight/change_page/cancel/destroy`), phrase bridge (`kk_phrase_*`), plist bridge (`kk_plist_*`).
  - Valid calls: assert documented success/empty semantics, deterministic little-endian `KkBytes` wire decode, buffer free exactly once.
  - Malformed matrix: null pointers with non-zero/zero length, invalid/overlong UTF-8, embedded NUL, `len > isize::MAX`-style structural bounds where safely constructible, truncated/oversized wire payloads (caller-controlled Swift decoder tests), repeated destroy of null handles, `KkBytes` null/empty/len>cap.
  - Panic containment: every exported function wraps in `catch_unwind`; tests assert malformed inputs return documented fallback/empty/error and never unwind/abort. Source-level check in audit can verify every `#[no_mangle] pub extern "C" fn` contains `catch_unwind`.
- **C harness layer** (`Tools/tests/kk_abi_smoke.c` + `Tools/run-c-abi-tests.sh`):
  - Compile against `include/keykey_engine_ffi.h`, link static library + `-lsqlite3 -framework CoreFoundation`; catches header/export drift and C call-site ABI mismatch.
  - Exercise representative families (diagnostics, runtime/session lifecycle, phrase/plist, byte free); exit nonzero on assertion/compile/link failure.
  - `Tools/run-c-abi-tests.sh` supports normal and ASan modes and is used locally/CI.
- **FFI free registry design**:
  - `KkBytes` struct layout in `include/keykey_engine_ffi.h` remains unchanged (`ptr`, `len`, `cap`).
  - In `ffi.rs`, `KkBytes::from_vec` registers `(ptr, len, cap)` in a process-wide `Mutex<HashSet<(usize, usize, usize)>>`; `kk_bytes_free` checks exact record, removes it under lock, drops `Vec` outside lock; invalid/null/zero/len>cap/unmatched/double-freed structs become safe no-ops under `catch_unwind`.
  - Caveat documented in code/tests: pointer reuse ABA could make a stale duplicate free match a new allocation; callers still must follow single-free ownership contract (no ABI layout change). Tests cover invalid/null/repeated free deterministically without allocation interleaving.
- **Validated Rust/C sanitizer note**: when building staticlib with `-Zsanitizer=address`, link C harness with Clang `-fsanitize=address`; if duplicate sanitizer runtime symbols occur, add `-Zexternal-clangrt` to Rust build as documented in `rust-sanitizers.md`.
