#!/usr/bin/env bash
# Run the C ABI smoke harness against the Rust staticlib.
#
# Usage: Tools/run-c-abi-tests.sh [--asan]
#
# Normal mode builds the staticlib with cargo and links the C harness with
# clang. ASan mode builds the staticlib with the pinned nightly AddressSanitizer
# and links the clang-instrumented harness object against Rust's ASan runtime
# only. NOTE: we deliberately do NOT pass -fsanitize=address at the final link
# (that pulls in Apple's clang ASan runtime alongside Rust's and can hang), and
# we never set ASAN_OPTIONS=detect_leaks=1 (unsupported on this Darwin runtime;
# it aborts).

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
set -a
# shellcheck source=Tools/test-timeouts.env
source "$ROOT_DIR/Tools/test-timeouts.env"
set +a
CARGO_BIN="${CARGO_BIN:-cargo}"
CALLER_RUST_NIGHTLY="${RUST_NIGHTLY:-}"
# shellcheck source=Tools/ci-toolchains.env
source "$ROOT_DIR/Tools/ci-toolchains.env"
if [[ -n "$CALLER_RUST_NIGHTLY" ]]; then
    RUST_NIGHTLY="$CALLER_RUST_NIGHTLY"
fi
RUST_NIGHTLY="${RUST_NIGHTLY:-nightly-2026-12-30}"
RUST_NIGHTLY_VERIFIED_VERSION="${RUST_NIGHTLY_VERIFIED_VERSION:-}"
TARGET="$(uname -m)-apple-darwin"
case "$TARGET" in
    arm64-apple-darwin) TARGET="aarch64-apple-darwin" ;;
esac

MODE="normal"
if [[ "${1:-}" == "--asan" ]]; then
    MODE="asan"
elif [[ $# -gt 0 ]]; then
    echo "usage: $0 [--asan]" >&2
    exit 2
fi

# Per-run temp workspace: user data dir, harness object, binaries.
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/kk-abi.XXXXXX")"
TMP_USER="$WORK_DIR/user"
TMP_TMP="$WORK_DIR/tmp"
BIN="$WORK_DIR/kk_abi_smoke"
OBJ="$WORK_DIR/kk_abi_smoke.o"
PROP_BIN="$WORK_DIR/kk_abi_property"
PROP_OBJ="$WORK_DIR/kk_abi_property.o"
SHIM_SRC="$WORK_DIR/asan_version_shim.c"
SHIM_OBJ="$WORK_DIR/asan_version_shim.o"
PROP_SHIM_SRC="$WORK_DIR/asan_version_shim_property.c"
PROP_SHIM_OBJ="$WORK_DIR/asan_version_shim_property.o"

cleanup() {
    rm -rf "$WORK_DIR"
}
trap cleanup EXIT

mkdir -p "$TMP_USER" "$TMP_TMP"

if [[ "$MODE" == "normal" ]]; then
    TARGET_DIR="$ROOT_DIR/build/c-abi-normal"
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-cargo-build \
        --phase build --tier c-abi-build -- \
        "$CARGO_BIN" build \
        --manifest-path "$ROOT_DIR/EngineRust/Cargo.toml" \
        --lib \
        --target-dir "$TARGET_DIR"
    LIB="$TARGET_DIR/debug/libkeykey_engine.a"
    if [[ ! -f "$LIB" ]]; then
        echo "[FAIL] C ABI smoke: static library missing at $LIB" >&2
        exit 1
    fi
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-clang-build \
        --phase build --tier c-abi-build -- \
        clang \
        -I "$ROOT_DIR/include" \
        "$ROOT_DIR/Tools/tests/kk_abi_smoke.c" \
        "$LIB" \
        -lsqlite3 -framework CoreFoundation \
        -o "$BIN"
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-property-clang-build \
        --phase build --tier c-abi-build -- \
        clang -O1 -std=c99 -pthread \
        -I "$ROOT_DIR/include" \
        "$ROOT_DIR/Tools/tests/kk_abi_property.c" \
        "$LIB" \
        -lsqlite3 -framework CoreFoundation \
        -o "$PROP_BIN"
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-smoke \
        --phase test --tier c-abi-tests -- \
        "$BIN" "$ROOT_DIR" "$TMP_USER"
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-property \
        --phase test --tier c-abi-tests -- \
        env TMPDIR="$TMP_TMP" "$PROP_BIN" "$ROOT_DIR" "$TMP_USER"
    exit 0
fi

# --- ASan mode ---
if ! rustc +"$RUST_NIGHTLY" --version >/dev/null 2>&1; then
    echo "[FAIL] C ABI smoke (ASan): Rust toolchain '$RUST_NIGHTLY' is not installed." >&2
    echo "Install it with:" >&2
    echo "  rustup toolchain install \"$RUST_NIGHTLY\" --profile minimal --component rust-src --target \"$TARGET\"" >&2
    exit 1
fi
if [[ -n "$RUST_NIGHTLY_VERIFIED_VERSION" ]]; then
    ACTUAL_NIGHTLY_VERSION="$(rustc +"$RUST_NIGHTLY" --version 2>&1 || true)"
    if [[ "$ACTUAL_NIGHTLY_VERSION" != *"$RUST_NIGHTLY_VERIFIED_VERSION"* ]]; then
        echo "[FAIL] C ABI smoke (ASan): toolchain $RUST_NIGHTLY reports '$ACTUAL_NIGHTLY_VERSION'; expected ${RUST_NIGHTLY_VERIFIED_VERSION}" >&2
        exit 1
    fi
fi
if ! rustup component add rust-src --toolchain "$RUST_NIGHTLY" >/dev/null 2>&1; then
    echo "[FAIL] C ABI smoke (ASan): rust-src component unavailable for toolchain $RUST_NIGHTLY" >&2
    echo "Install it with:" >&2
    echo "  rustup component add rust-src --toolchain \"$RUST_NIGHTLY\"" >&2
    exit 1
fi
if ! rustup target add --toolchain "$RUST_NIGHTLY" "$TARGET" >/dev/null 2>&1; then
    echo "[FAIL] C ABI smoke (ASan): failed to install target $TARGET for toolchain $RUST_NIGHTLY" >&2
    exit 1
fi

TARGET_DIR="$ROOT_DIR/build/c-abi-asan"
CARGO_TARGET_DIR="$TARGET_DIR" RUSTFLAGS="-Zsanitizer=address" \
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-cargo-build \
    --phase build --tier c-abi-build -- \
    "$CARGO_BIN" +"$RUST_NIGHTLY" build \
    --manifest-path "$ROOT_DIR/EngineRust/Cargo.toml" \
    --lib \
    --target "$TARGET" \
    -Zbuild-std

LIB="$TARGET_DIR/$TARGET/debug/libkeykey_engine.a"
if [[ ! -f "$LIB" ]]; then
    echo "[FAIL] C ABI smoke (ASan): static library missing at $LIB" >&2
    exit 1
fi

# Compile the harness objects with clang ASan instrumentation only.
python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-clang-object \
    --phase build --tier c-abi-build -- \
    clang -O0 -fsanitize=address -fno-omit-frame-pointer -g \
    -I "$ROOT_DIR/include" \
    -c "$ROOT_DIR/Tools/tests/kk_abi_smoke.c" \
    -o "$OBJ"
python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-property-clang-object \
    --phase build --tier c-abi-build -- \
    clang -O0 -std=c99 -pthread -fsanitize=address -fno-omit-frame-pointer -g \
    -I "$ROOT_DIR/include" \
    -c "$ROOT_DIR/Tools/tests/kk_abi_property.c" \
    -o "$PROP_OBJ"

# Apple clang's ASan object references a version-mismatch symbol. The Rust ASan
# runtime does not define it, so detect the undefined symbol for each harness
# object and provide a shim defining the C symbol without one leading underscore.
CLANG_ASAN_SYM="$(nm -u "$OBJ" | tr -d ' ' | grep '^___asan_version_mismatch_check_apple_clang_' | head -n 1 || true)"
SHIM_ARGS=()
if [[ -n "$CLANG_ASAN_SYM" ]]; then
    CSYM="${CLANG_ASAN_SYM#_}"
    printf 'void %s(void) {}\n' "$CSYM" > "$SHIM_SRC"
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-clang-shim \
        --phase build --tier c-abi-build -- \
        clang -c "$SHIM_SRC" -o "$SHIM_OBJ"
    SHIM_ARGS=("$SHIM_OBJ")
fi
PROP_CLANG_ASAN_SYM="$(nm -u "$PROP_OBJ" | tr -d ' ' | grep '^___asan_version_mismatch_check_apple_clang_' | head -n 1 || true)"
PROP_SHIM_ARGS=()
if [[ -n "$PROP_CLANG_ASAN_SYM" ]]; then
    PROP_CSYM="${PROP_CLANG_ASAN_SYM#_}"
    printf 'void %s(void) {}\n' "$PROP_CSYM" > "$PROP_SHIM_SRC"
    python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-property-clang-shim \
        --phase build --tier c-abi-build -- \
        clang -c "$PROP_SHIM_SRC" -o "$PROP_SHIM_OBJ"
    PROP_SHIM_ARGS=("$PROP_SHIM_OBJ")
fi

RUST_LIBDIR="$(rustc +"$RUST_NIGHTLY" --print target-libdir --target "$TARGET")"

# Final links WITHOUT -fsanitize=address; link only Rust's ASan runtime dylib.
python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-clang-link \
    --phase build --tier c-abi-build -- \
    clang \
    "$OBJ" \
    ${SHIM_ARGS[@]+"${SHIM_ARGS[@]}"} \
    "$LIB" \
    -L"$RUST_LIBDIR" \
    -lrustc-nightly_rt.asan \
    -Wl,-rpath,"$RUST_LIBDIR" \
    -lsqlite3 -framework CoreFoundation \
    -o "$BIN"
python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-property-clang-link \
    --phase build --tier c-abi-build -- \
    clang \
    "$PROP_OBJ" \
    ${PROP_SHIM_ARGS[@]+"${PROP_SHIM_ARGS[@]}"} \
    "$LIB" \
    -L"$RUST_LIBDIR" \
    -lrustc-nightly_rt.asan \
    -Wl,-rpath,"$RUST_LIBDIR" \
    -lsqlite3 -framework CoreFoundation -pthread \
    -o "$PROP_BIN"

# Run with default environment; never set ASAN_OPTIONS=detect_leaks=1.
python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-smoke \
    --phase test --tier c-abi-tests -- \
    env -u ASAN_OPTIONS "$BIN" "$ROOT_DIR" "$TMP_USER"
python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label c-abi-asan-property \
    --phase test --tier c-abi-tests -- \
    env -u ASAN_OPTIONS TMPDIR="$TMP_TMP" "$PROP_BIN" "$ROOT_DIR" "$TMP_USER"
echo "[PASS] C ABI smoke (ASan)"
echo "[PASS] C ABI property harness (ASan)"
