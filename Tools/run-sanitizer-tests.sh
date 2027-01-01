#!/usr/bin/env bash
# Run Rust/Swift sanitizer checks with the pinned toolchain.
#
# Usage: Tools/run-sanitizer-tests.sh [asan|tsan|swift|scheduled]
#
#   asan      Blocking AddressSanitizer gate: Rust engine tests + C ABI smoke.
#   tsan      Scheduled ThreadSanitizer gate: Rust engine tests.
#   swift     Scheduled Swift/Clang ASan/UBSan smoke with a bounded watchdog.
#   scheduled Run tsan then swift, reporting failure if either fails.
#
# NOTE: do not enable AddressSanitizer leak detection; it is unsupported on the
# Darwin ASan runtime and aborts.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=Tools/ci-toolchains.env
source "$ROOT_DIR/Tools/ci-toolchains.env"
set -a
# shellcheck source=Tools/test-timeouts.env
source "$ROOT_DIR/Tools/test-timeouts.env"
set +a

CARGO_BIN="${CARGO_BIN:-cargo}"
TARGET="${KEYKEY_SANITIZER_TARGET:-$(uname -m)-apple-darwin}"
case "$TARGET" in
    arm64-apple-darwin) TARGET="aarch64-apple-darwin" ;;
esac
NIGHTLY="${RUST_NIGHTLY}"
VERIFIED_VERSION="${RUST_NIGHTLY_VERIFIED_VERSION}"
export RUST_NIGHTLY

MODE="${1:-asan}"
if [[ $# -gt 1 ]]; then
    echo "usage: $0 [asan|tsan|swift|scheduled]" >&2
    exit 2
fi
case "$MODE" in
    asan|tsan|swift|scheduled) ;;
    *)
        echo "usage: $0 [asan|tsan|swift|scheduled]" >&2
        exit 2
        ;;
esac

ensure_nightly() {
    if ! rustc +"$NIGHTLY" --version >/dev/null 2>&1; then
        echo "[INFO] Installing pinned sanitizer toolchain $NIGHTLY (including rust-src and $TARGET)..."
        if ! rustup toolchain install "$NIGHTLY" \
            --profile minimal \
            --component rust-src \
            --target "$TARGET"; then
            echo "[ERROR] Failed to install pinned sanitizer toolchain $NIGHTLY" >&2
            exit 1
        fi
    fi

    local version
    if ! version="$(rustc +"$NIGHTLY" --version 2>&1)"; then
        echo "[ERROR] Pinned sanitizer toolchain $NIGHTLY is unavailable: $version" >&2
        exit 1
    fi
    if [[ "$version" != *"$VERIFIED_VERSION"* ]]; then
        echo "[ERROR] Pinned sanitizer toolchain $NIGHTLY reports '$version'; expected ${VERIFIED_VERSION}" >&2
        exit 1
    fi

    # rustup may have auto-installed a bare toolchain (without rust-src) on first
    # use; always ensure the rust-src component is present for -Zbuild-std.
    if ! rustup component add rust-src --toolchain "$NIGHTLY" >/dev/null 2>&1; then
        echo "[ERROR] Failed to install rust-src component for pinned sanitizer toolchain $NIGHTLY" >&2
        exit 1
    fi

    if ! rustup target add --toolchain "$NIGHTLY" "$TARGET" >/dev/null 2>&1; then
        echo "[ERROR] Failed to install target $TARGET for $NIGHTLY" >&2
        exit 1
    fi
}

run_asan() {
    ensure_nightly
    CARGO_TARGET_DIR="${KEYKEY_ASAN_TARGET_DIR:-$ROOT_DIR/build/asan-target}" \
        RUSTFLAGS="-Zsanitizer=address" \
        python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label sanitizer-asan-rust \
        --phase test --tier sanitizers -- \
        "$CARGO_BIN" +"$NIGHTLY" test \
        --manifest-path "$ROOT_DIR/EngineRust/Cargo.toml" \
        --target "$TARGET" \
        -Zbuild-std
    "$ROOT_DIR/Tools/run-c-abi-tests.sh" --asan
    echo "[PASS] Blocking AddressSanitizer gate (Rust engine + C ABI)"
}

run_tsan() {
    ensure_nightly
    CARGO_TARGET_DIR="${KEYKEY_TSAN_TARGET_DIR:-$ROOT_DIR/build/tsan-target}" \
        RUSTFLAGS="-Zsanitizer=thread" \
        python3 "$ROOT_DIR/Tools/run-with-timeout.py" --label sanitizer-tsan-rust \
        --phase test --tier sanitizers -- \
        "$CARGO_BIN" +"$NIGHTLY" test \
        --manifest-path "$ROOT_DIR/EngineRust/Cargo.toml" \
        --target "$TARGET" \
        -Zbuild-std
    echo "[PASS] Scheduled ThreadSanitizer gate (Rust engine)"
}

run_swift() {
    local tmp_dir
    tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/kk-swift-san.XXXXXX")"
    cleanup_swift() {
        rm -rf "$tmp_dir"
    }
    trap cleanup_swift RETURN

    python3 - "$ROOT_DIR" "$tmp_dir" <<'PY'
import os
import subprocess
import sys

root_dir, tmp_dir = sys.argv[1], sys.argv[2]
src = os.path.join(root_dir, "Tools", "tests", "kk_swift_sanitizer_smoke.swift")
bin_path = os.path.join(tmp_dir, "kk_swift_sanitizer_smoke")


def fail(message: str) -> int:
    print(f"[FAIL] {message}", file=sys.stderr)
    return 1


try:
    compile_cmd = [
        "swiftc",
        "-sanitize=address",
        "-sanitize=undefined",
        "-Onone",
        src,
        "-o",
        bin_path,
    ]
    try:
        compiled = subprocess.run(compile_cmd, timeout=120)
    except subprocess.TimeoutExpired:
        sys.exit(fail("Swift sanitizer smoke failed or timed out (scheduled triage): compile timed out"))
    if compiled.returncode != 0:
        print("[NOTE] swiftc -sanitize=undefined unsupported/failed; retrying with -sanitize=address only")
        compile_cmd = [
            "swiftc",
            "-sanitize=address",
            "-Onone",
            src,
            "-o",
            bin_path,
        ]
        try:
            compiled = subprocess.run(compile_cmd, timeout=120)
        except subprocess.TimeoutExpired:
            sys.exit(fail("Swift sanitizer smoke failed or timed out (scheduled triage): compile timed out"))
        if compiled.returncode != 0:
            sys.exit(fail("Swift sanitizer smoke failed or timed out (scheduled triage): compile failed"))

    try:
        ran = subprocess.run([bin_path], timeout=30)
    except subprocess.TimeoutExpired:
        sys.exit(fail("Swift sanitizer smoke failed or timed out (scheduled triage): run timed out after 30s"))
    if ran.returncode != 0:
        sys.exit(fail(f"Swift sanitizer smoke failed or timed out (scheduled triage): exit {ran.returncode}"))
except OSError as exc:
    sys.exit(fail(f"Swift sanitizer smoke failed or timed out (scheduled triage): {exc}"))

print("[PASS] Swift/Clang sanitizer smoke")
PY
}

case "$MODE" in
    asan)
        run_asan
        ;;
    tsan)
        run_tsan
        ;;
    swift)
        run_swift
        ;;
    scheduled)
        rc=0
        run_tsan || rc=1
        run_swift || rc=1
        exit "$rc"
        ;;
esac
