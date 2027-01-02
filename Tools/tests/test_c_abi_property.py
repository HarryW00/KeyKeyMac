#!/usr/bin/env python3
"""Static/fixture checks for the deterministic C ABI property harness wiring.

Verifies:
- Tools/tests/kk_abi_property.c covers every exported kk_* header symbol
  exactly once with valid + malformed callbacks in the KK_CASE table,
- PRNG/default seed/env/regression/failure-format tokens are present,
- no forbidden network/third-party/fork tokens or non-stdlib includes exist,
- run-c-abi-tests.sh builds/runs the property harness in normal and ASan modes
  while preserving the strict ASan link recipe,
- run-sanitizer-tests.sh tsan builds/runs the property harness against the
  TSan-instrumented Rust staticlib and preserves pinned nightly checks.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HEADER = ROOT / "include/keykey_engine_ffi.h"
PROPERTY_C = ROOT / "Tools/tests/kk_abi_property.c"
C_ABI_SCRIPT = ROOT / "Tools/run-c-abi-tests.sh"
SANITIZER_SCRIPT = ROOT / "Tools/run-sanitizer-tests.sh"
TIMEOUTS_ENV = ROOT / "Tools/test-timeouts.env"

FAILURES: list[str] = []


def check(ok: bool, message: str) -> None:
    if ok:
        print(f"[PASS] {message}")
    else:
        print(f"[FAIL] {message}", file=sys.stderr)
        FAILURES.append(message)


def strip_c_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    return text


def header_symbols(text: str) -> list[str]:
    clean = strip_c_comments(text)
    decls = re.findall(
        r'(?m)^\s*(?:extern\s+"C"\s+)?(?:const\s+)?'
        r"[A-Za-z_][A-Za-z0-9_]*\s*\*?\s*(kk_[A-Za-z0-9_]+)\s*\(",
        clean,
    )
    return decls


def logical_shell_commands(text: str) -> list[str]:
    commands: list[str] = []
    current: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("\\"):
            current.append(line[:-1].strip())
            continue
        current.append(line)
        commands.append(" ".join(current))
        current = []
    if current:
        commands.append(" ".join(current))
    return commands


def main() -> int:
    check(HEADER.is_file(), "include/keykey_engine_ffi.h exists")
    check(PROPERTY_C.is_file(), "Tools/tests/kk_abi_property.c exists")
    check(C_ABI_SCRIPT.is_file(), "Tools/run-c-abi-tests.sh exists")
    check(SANITIZER_SCRIPT.is_file(), "Tools/run-sanitizer-tests.sh exists")
    check(TIMEOUTS_ENV.is_file(), "Tools/test-timeouts.env exists")

    header_text = HEADER.read_text(encoding="utf-8")
    prop_text = PROPERTY_C.read_text(encoding="utf-8")
    c_abi_text = C_ABI_SCRIPT.read_text(encoding="utf-8")
    sanitizer_text = SANITIZER_SCRIPT.read_text(encoding="utf-8")
    timeouts_text = TIMEOUTS_ENV.read_text(encoding="utf-8")

    # ------------------------------------------------------------------
    # Header parity and per-symbol table coverage
    # ------------------------------------------------------------------
    symbols = header_symbols(header_text)
    check(len(symbols) == 61, "header declares exactly 61 kk_* symbols")
    check(len(set(symbols)) == 61, "header kk_* symbol set has no duplicates")

    cases = re.findall(
        r"KK_CASE\(\s*(kk_[A-Za-z0-9_]+)\s*,\s*\"([^\"]+)\"\s*,\s*"
        r"([A-Za-z0-9_]+)\s*,\s*([A-Za-z0-9_]+)\s*\)",
        prop_text,
    )
    case_symbols = [c[0] for c in cases]
    check(len(cases) == 61, "kk_symbol_cases KK_CASE table has exactly 61 entries")
    check(len(set(case_symbols)) == len(case_symbols),
          "kk_symbol_cases has no duplicate symbols")
    check(set(case_symbols) == set(symbols),
          "kk_symbol_cases covers every header symbol with no extras")
    check(all(v and m and v != m for _, _, v, m in cases),
          "every KK_CASE entry has distinct valid and malformed callbacks")
    check("#define KK_CASE(sym, fam, valid_fn, malformed_fn)" in prop_text,
          "property harness uses machine-parseable KK_CASE macro format")
    check("kk_symbol_cases[]" in prop_text, "property harness defines kk_symbol_cases[]")
    check("KK_EXPECTED_SYMBOLS 61u" in prop_text,
          "property harness asserts expected 61-symbol count")

    # ------------------------------------------------------------------
    # Deterministic PRNG / env / regression / failure output contract
    # ------------------------------------------------------------------
    for token in [
        "0x4B4B4D3200000001ULL",
        "xorshift64*",
        ">> 12",
        "<< 25",
        ">> 27",
        "0x2545F4914F6CDD1DULL",
        "KK_REGRESSION_SEEDS",
        "KK_FUZZ_SEED",
        "KK_FUZZ_ITERATIONS",
        "KK_FUZZ_REGRESSION_ONLY",
        "KK_MAX_ITERATIONS 100000ULL",
        "KK_DEFAULT_ITERATIONS 2000ULL",
    ]:
        check(token in prop_text, f"property harness contains {token!r}")

    for token in [
        "hkscs_plane2",
        "emoji_surrogates",
        "combining_marks",
        "embedded_nul",
        "overlong2",
        "truncated_utf8",
        "long_ascii",
        "path_weird",
        "path_traversal",
        "wire_truncated_len",
        "wire_count_gt_remaining",
        "wire_trailing_bytes",
        "malformed_plist",
        "malformed_cin",
        "malformed_custom_phrase",
        "malformed_english",
    ]:
        check(token in prop_text, f"corpus/mutation class {token!r} present")

    for token in [
        "[FAIL] seed=0x",
        " iter=",
        " symbol=",
        " case=",
        " input_hex=",
        "[PASS] C ABI property harness (seed=0x",
        "symbols=%zu concurrency=ok",
        "pthread_create",
        "pthread_mutex_lock",
    ]:
        check(token in prop_text, f"property harness contains {token!r}")

    # ------------------------------------------------------------------
    # Forbidden content / dependencies
    # ------------------------------------------------------------------
    for token in [
        "URLSession",
        "CFNetwork",
        "#include <sys/socket.h>",
        "socket(",
        "http://",
        "https://",
        "proptest",
        "libFuzzer",
        "cargo-fuzz",
        "Harry" + "W00",
        "ci-release-" + "fork",
        "KEYKEY_" + "FORK_RELEASE",
    ]:
        check(token not in prop_text, f"property harness avoids forbidden token {token!r}")

    includes = re.findall(r'(?m)^#include\s+([<"][^>"]+[>"])', prop_text)
    allowed_includes = {
        '"keykey_engine_ffi.h"',
        "<ctype.h>",
        "<dirent.h>",
        "<errno.h>",
        "<inttypes.h>",
        "<limits.h>",
        "<pthread.h>",
        "<stdarg.h>",
        "<stdint.h>",
        "<stdio.h>",
        "<stdlib.h>",
        "<string.h>",
        "<sys/stat.h>",
        "<unistd.h>",
    }
    check(bool(includes) and set(includes) <= allowed_includes,
          "property harness includes only public header + C99/POSIX stdlib")

    # ------------------------------------------------------------------
    # run-c-abi-tests.sh normal + ASan wiring
    # ------------------------------------------------------------------
    check("Tools/test-timeouts.env" in c_abi_text,
          "run-c-abi-tests.sh sources timeout env")
    check("Tools/run-with-timeout.py" in c_abi_text,
          "run-c-abi-tests.sh uses timeout wrapper")
    check("--tier c-abi-build" in c_abi_text and "--tier c-abi-tests" in c_abi_text,
          "run-c-abi-tests.sh uses c-abi build/test timeout tiers")
    check("-Zbuild-std" in c_abi_text, "run-c-abi-tests.sh builds Rust ASan with build-std")
    check("-lrustc-nightly_rt.asan" in c_abi_text,
          "run-c-abi-tests.sh links Rust ASan runtime dylib")
    check("env -u ASAN_OPTIONS" in c_abi_text,
          "run-c-abi-tests.sh clears ASAN_OPTIONS on run")
    c_abi_commands = logical_shell_commands(c_abi_text)
    check(all("ASAN_OPTIONS=detect_leaks=1" not in cmd for cmd in c_abi_commands),
          "run-c-abi-tests.sh never enables ASAN leak detection")
    check("Tools/tests/kk_abi_property.c" in c_abi_text,
          "run-c-abi-tests.sh compiles the property harness")
    check("kk_abi_smoke.c" in c_abi_text,
          "run-c-abi-tests.sh preserves smoke harness wiring")

    if "# --- ASan mode ---" in c_abi_text:
        normal_part, asan_part = c_abi_text.split("# --- ASan mode ---", 1)
    else:
        normal_part, asan_part = c_abi_text, ""
    check("kk_abi_property.c" in normal_part and '"$PROP_BIN"' in normal_part,
          "run-c-abi-tests.sh runs property harness in normal mode")
    check("kk_abi_property.c" in asan_part and '"$PROP_BIN"' in asan_part,
          "run-c-abi-tests.sh runs property harness in ASan mode")
    check("-std=c99" in normal_part and "-pthread" in normal_part,
          "normal property harness compiled as C99 + pthread")
    check("[PASS] C ABI smoke (ASan)" in c_abi_text,
          "run-c-abi-tests.sh keeps ASan smoke PASS token")

    asan_flag_commands = [
        cmd for cmd in c_abi_commands if "-fsanitize=address" in cmd
    ]
    check(len(asan_flag_commands) >= 2 and all(" -c " in f" {cmd} " for cmd in asan_flag_commands),
          "run-c-abi-tests.sh uses -fsanitize=address only on compile (-c) commands")
    check(all("-fsanitize=address" not in cmd for cmd in c_abi_commands
              if " -c " not in f" {cmd} "),
          "run-c-abi-tests.sh final ASan links omit -fsanitize=address")

    # ------------------------------------------------------------------
    # run-sanitizer-tests.sh tsan wiring and preserved modes/pins
    # ------------------------------------------------------------------
    for token in [
        "Tools/ci-toolchains.env",
        "RUST_NIGHTLY",
        "RUST_NIGHTLY_VERIFIED_VERSION",
        'rustc +"$NIGHTLY" --version',
        "rustup component add rust-src",
        "rustup target add",
        "-Zsanitizer=thread",
        "-Zbuild-std",
        "-lrustc-nightly_rt.tsan",
        "Tools/tests/kk_abi_property.c",
        "libkeykey_engine.a",
        "env TMPDIR=",
        'Tools/run-c-abi-tests.sh" --asan',
        "run_swift",
        "scheduled)",
        "timeout=120",
        "[PASS] Scheduled ThreadSanitizer gate (Rust engine + C ABI property harness)",
    ]:
        check(token in sanitizer_text,
              f"run-sanitizer-tests.sh contains {token!r}")
    sanitizer_commands = logical_shell_commands(sanitizer_text)
    check(all("ASAN_OPTIONS=detect_leaks=1" not in cmd for cmd in sanitizer_commands),
          "run-sanitizer-tests.sh never enables ASAN leak detection")
    tsan_flag_commands = [
        cmd for cmd in sanitizer_commands if "-fsanitize=thread" in cmd
    ]
    check(len(tsan_flag_commands) >= 1 and
          all(" -c " in f" {cmd} " for cmd in tsan_flag_commands),
          "run-sanitizer-tests.sh uses clang -fsanitize=thread only on compile (-c) commands")
    check(any("-c " in f" {cmd} " and "kk_abi_property.c" in cmd
              and "-fsanitize=thread" in cmd for cmd in sanitizer_commands),
          "tsan mode compiles property harness with TSan instrumentation")
    check(any("-lrustc-nightly_rt.tsan" in cmd and " -c " not in f" {cmd} "
              for cmd in sanitizer_commands),
          "tsan mode links property binary against Rust TSan runtime")
    check(any('"$prop_bin"' in cmd and "env TMPDIR=" in cmd
              for cmd in sanitizer_commands),
          "tsan mode runs the TSan property binary")
    check(all("-fsanitize=thread" not in cmd
              for cmd in sanitizer_commands
              if "-lrustc-nightly_rt.tsan" in cmd),
          "tsan property binary final link omits -fsanitize=thread")

    # ------------------------------------------------------------------
    # Timeout tier and shell syntax
    # ------------------------------------------------------------------
    check("KEYKEY_TIMEOUT_C_ABI_TESTS" in timeouts_text,
          "Tools/test-timeouts.env defines KEYKEY_TIMEOUT_C_ABI_TESTS")
    for script in (C_ABI_SCRIPT, SANITIZER_SCRIPT):
        result = subprocess.run(
            ["bash", "-n", str(script)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        check(result.returncode == 0, f"{script.relative_to(ROOT)} passes bash -n")

    if FAILURES:
        print(f"[FAIL] {len(FAILURES)} C ABI property harness check(s) failed", file=sys.stderr)
        return 1
    print("[PASS] C ABI property harness fixtures")
    return 0


if __name__ == "__main__":
    sys.exit(main())
