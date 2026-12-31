# Reference: Rust Nightly Sanitizers & Swift/Clang Sanitizers

- **Verified**: 2026-12-31
- **Official docs**:
  - https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
  - https://raw.githubusercontent.com/rust-lang/rust/master/src/doc/unstable-book/src/compiler-flags/sanitizer.md
  - https://clang.llvm.org/docs/AddressSanitizer.html
  - Local `swiftc --help` (`-sanitize=<check>`, `-sanitize-recover=<check>`)

## Rust sanitizer flags (official unstable book)

- Enable: `-Zsanitizer=address`, `-Zsanitizer=thread` (also cfi, dataflow, hwaddress, leak, memory, memtag, realtime, shadow-call-stack; project uses address + thread).
- Typical invocation:
  ```sh
  RUSTFLAGS="-Zsanitizer=address" \
    cargo test --target aarch64-apple-darwin -Zbuild-std
  ```
- **Supported targets** (official doc):
  - AddressSanitizer: `aarch64-apple-darwin`, `aarch64-unknown-fuchsia`, `aarch64-unknown-linux-gnu`, `x86_64-apple-darwin`, `x86_64-unknown-fuchsia`, `x86_64-unknown-freebsd`, `x86_64-unknown-linux-gnu`.
  - ThreadSanitizer: `aarch64-apple-darwin`, `aarch64-unknown-linux-gnu`, `x86_64-apple-darwin`, `x86_64-unknown-freebsd`, `x86_64-unknown-linux-gnu`.
- **Requirements/constraints**:
  - Nightly Rust toolchain; `rust-src` component required for `-Zbuild-std`.
  - Always pass `--target` when using Cargo so `RUSTFLAGS` do not instrument build scripts/proc macros.
  - Memory leak detection is enabled by default on Linux; on macOS enable with runtime env `ASAN_OPTIONS=detect_leaks=1`.
  - ThreadSanitizer requires awareness of all synchronization; it does not support `std::sync::atomic::fence` or inline-assembly synchronization.
  - Mixing with C/clang-instrumented code: `-Zexternal-clangrt` makes rustc skip linking its compiler runtime so an external Clang sanitizer runtime can be linked instead. Project C harness must link the Clang ASan runtime (`clang -fsanitize=address`), and the implementation plan must verify whether `-Zexternal-clangrt` is needed for the staticlib + C harness link (record exact command in `Tools/run-sanitizer-tests.sh`).
  - Symbolization uses `llvm-symbolizer` in `PATH` when available.

## Swift/Clang sanitizers

- `swiftc --help` documents `-sanitize=<check>` (e.g., `address`, `undefined`, `thread` dependent on toolchain) and `-sanitize-recover=<check>`.
- Design scope: optional scheduled job runs Swift/Clang AddressSanitizer/UndefinedBehaviorSanitizer coverage (e.g., compile Golden/Swift boundary harness with `swiftc -sanitize=address` and optionally `-sanitize=undefined` if accepted by pinned Xcode); failures are visible/triaged, not blocking PRs in this milestone.

## Project CI / local policy

- Blocking PR job (pinned nightly from `Tools/ci-toolchains.env`, `macos-15` arm64):
  1. Install pinned nightly + `rust-src` + `aarch64-apple-darwin` target.
  2. Run Rust engine tests under ASan (separate target dir).
  3. Build Rust staticlib with ASan and run Rust integration ABI tests + C harness under ASan (`ASAN_OPTIONS=detect_leaks=1`).
  4. Any sanitizer finding or toolchain/setup error exits nonzero and blocks PR/release.
- Optional scheduled workflow (`.github/workflows/ci-sanitizers.yml`, `schedule` + `workflow_dispatch`):
  - Rust ThreadSanitizer run of engine tests on `aarch64-apple-darwin`.
  - Swift/Clang ASan/UBSan harness if stable on pinned runner; job failures visible/triaged.
- Local docs use the same `Tools/run-sanitizer-tests.sh asan` and `scheduled` commands.
