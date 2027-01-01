#!/usr/bin/env python3
"""Fixture tests for the bounded timeout wrapper and fixture runner.

Covers child exit-code/stdout/stderr propagation, timeout diagnostics and
process-group termination, timeout precedence/validation, unusual paths, and
static wiring of the build/test shell scripts.
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WRAPPER = ROOT / "Tools/run-with-timeout.py"
TIMEOUTS_ENV = ROOT / "Tools/test-timeouts.env"
FIXTURE_RUNNER = ROOT / "Tools/run-fixture-tests.sh"
BUILD_SCRIPT = ROOT / "Tools/build-macos.sh"
C_ABI_SCRIPT = ROOT / "Tools/run-c-abi-tests.sh"
SANITIZER_SCRIPT = ROOT / "Tools/run-sanitizer-tests.sh"

REQUIRED_TIMEOUTS = {
    "KEYKEY_TIMEOUT_BUILD": "900",
    "KEYKEY_TIMEOUT_TEST": "300",
    "KEYKEY_TIMEOUT_RUST_TESTS": "300",
    "KEYKEY_TIMEOUT_RUST_BUILD": "900",
    "KEYKEY_TIMEOUT_SWIFT_BUILD": "900",
    "KEYKEY_TIMEOUT_C_ABI_BUILD": "180",
    "KEYKEY_TIMEOUT_C_ABI_TESTS": "120",
    "KEYKEY_TIMEOUT_SWIFT_TESTS": "300",
    "KEYKEY_TIMEOUT_PYTHON_FIXTURES": "60",
    "KEYKEY_TIMEOUT_SHELL_FIXTURES": "180",
    "KEYKEY_TIMEOUT_SANITIZERS": "1800",
    "KEYKEY_TIMEOUT_SWIFT_SANITIZER": "60",
}

FAILURES: list[str] = []


def check(ok: bool, message: str) -> None:
    if ok:
        print(f"[PASS] {message}")
    else:
        print(f"[FAIL] {message}", file=sys.stderr)
        FAILURES.append(message)


def clean_env(overrides: dict[str, str] | None = None) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("KEYKEY_TIMEOUT")
        and key not in ("KEYKEY_TEST_TIMEOUT_SECONDS", "KEYKEY_BUILD_TIMEOUT_SECONDS")
    }
    if overrides:
        env.update(overrides)
    return env


def run_wrapper(
    args: list[str],
    *,
    timeout: float = 20.0,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(WRAPPER), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=clean_env() if env is None else env,
        cwd=cwd,
    )


def load_wrapper_module():
    spec = importlib.util.spec_from_file_location("kk_run_with_timeout_fixture", WRAPPER)
    if spec is None or spec.loader is None:
        raise RuntimeError("unable to load run-with-timeout.py module")
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        result = subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode != 0:
            return False
        state = result.stdout.strip()
        if not state or state.startswith("Z"):
            return False
    except (OSError, subprocess.SubprocessError):
        pass
    return True


def wait_dead(pid: int, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.05)
    return not pid_alive(pid)


def test_fast_command_and_exit_codes() -> None:
    result = run_wrapper(
        [
            "--label",
            "fast-ok",
            "--phase",
            "test",
            "--timeout",
            "10",
            "--",
            sys.executable,
            "-c",
            "import sys; print('out-line'); print('err-line', file=sys.stderr)",
        ]
    )
    check(
        result.returncode == 0
        and "out-line" in result.stdout
        and "err-line" in result.stderr,
        "fast command exit 0 with stdout/stderr passthrough",
    )

    result = run_wrapper(
        ["--label", "fast-fail", "--phase", "test", "--timeout", "10", "--", "bash", "-c", "exit 7"]
    )
    check(result.returncode == 7, "nonzero child exit code 7 is preserved")

    result = run_wrapper(
        [
            "--label",
            "signal-exit",
            "--phase",
            "test",
            "--timeout",
            "10",
            "--",
            sys.executable,
            "-c",
            "import os, signal; os.kill(os.getpid(), signal.SIGTERM)",
        ]
    )
    check(result.returncode == 143, "signal child exit maps to 128 + signal (143)")


def test_timeout_diagnostic() -> None:
    started = time.monotonic()
    result = run_wrapper(
        [
            "--label",
            "sleepy-test",
            "--phase",
            "test",
            "--timeout",
            "0.5",
            "--",
            sys.executable,
            "-c",
            "import time; time.sleep(30)",
        ],
        timeout=15,
    )
    elapsed = time.monotonic() - started
    check(result.returncode == 124, "sleeping command exits 124 on timeout")
    check(
        "[TIMEOUT] sleepy-test exceeded 0.5s (phase=test); terminated process group "
        in result.stderr,
        "timeout diagnostic names label, bound, phase, and process group",
    )
    check(elapsed < 10.0, f"timeout returned promptly in {elapsed:.2f}s")


def test_child_and_grandchild_terminated() -> None:
    proc = subprocess.Popen(
        [
            sys.executable,
            str(WRAPPER),
            "--label",
            "tree-timeout",
            "--phase",
            "test",
            "--timeout",
            "1",
            "--",
            "bash",
            "-c",
            "echo $$; sleep 30 & echo $!; wait",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=clean_env(),
    )
    try:
        child_line = proc.stdout.readline().strip() if proc.stdout else ""
        grandchild_line = proc.stdout.readline().strip() if proc.stdout else ""
        try:
            returncode = proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
            returncode = -1
        stderr = proc.stderr.read() if proc.stderr else ""
    finally:
        if proc.stdout:
            proc.stdout.close()
        if proc.stderr:
            proc.stderr.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)

    try:
        child_pid = int(child_line)
        grandchild_pid = int(grandchild_line)
    except ValueError:
        child_pid = grandchild_pid = -1

    check(returncode == 124, "process-tree timeout exits 124")
    check(
        child_pid > 0 and grandchild_pid > 0 and child_pid != grandchild_pid,
        "process-tree command reported child and grandchild PIDs",
    )
    check(
        child_pid > 0 and wait_dead(child_pid) and grandchild_pid > 0 and wait_dead(grandchild_pid),
        "timeout terminates child and grandchild processes",
    )
    check(
        "[TIMEOUT] tree-timeout exceeded 1s (phase=test)" in stderr,
        "process-tree timeout emits visible diagnostic",
    )


def test_timeout_precedence_and_validation() -> None:
    mod = load_wrapper_module()
    env = {
        "KEYKEY_TIMEOUT_RUST_TESTS": "111",
        "KEYKEY_TEST_TIMEOUT_SECONDS": "222",
        "KEYKEY_BUILD_TIMEOUT_SECONDS": "333",
    }
    check(mod.resolve_timeout("5", "test", "rust-tests", env) == 5.0, "explicit --timeout wins")
    check(
        mod.resolve_timeout(None, "test", "rust-tests", env) == 111.0,
        "tier env var overrides phase global env",
    )
    check(
        mod.resolve_timeout(None, "test", None, env) == 222.0,
        "KEYKEY_TEST_TIMEOUT_SECONDS selected for test phase",
    )
    check(
        mod.resolve_timeout(None, "build", None, env) == 333.0,
        "KEYKEY_BUILD_TIMEOUT_SECONDS selected for build phase",
    )
    check(
        mod.resolve_timeout(None, "test", "python-fixtures", {}) == 300.0,
        "built-in test default is 300s",
    )
    check(
        mod.resolve_timeout(None, "build", "swift-build", {}) == 900.0,
        "built-in build default is 900s",
    )

    invalid_values = ["0", "-1", "abc", "nan", "inf", ""]
    rejected = True
    for raw in invalid_values:
        try:
            mod.resolve_timeout(raw, "test", "rust-tests", {})
            rejected = False
            break
        except mod.UsageError:
            pass
    check(rejected, "explicit invalid/zero/non-finite timeout values are rejected")

    result = run_wrapper(
        ["--label", "explicit-wins", "--phase", "test", "--timeout", "5", "--", "bash", "-c", "sleep 0.2"],
        env=clean_env({"KEYKEY_TEST_TIMEOUT_SECONDS": "0.1"}),
    )
    check(result.returncode == 0, "explicit --timeout overrides shorter global env bound")

    result = run_wrapper(
        ["--label", "global-env", "--phase", "test", "--", "bash", "-c", "sleep 5"],
        env=clean_env({"KEYKEY_TEST_TIMEOUT_SECONDS": "0.3"}),
    )
    check(
        result.returncode == 124 and "[TIMEOUT] global-env exceeded 0.3s" in result.stderr,
        "global test env override bounds execution",
    )

    result = run_wrapper(
        [
            "--label",
            "tier-env",
            "--phase",
            "test",
            "--tier",
            "python-fixtures",
            "--",
            "bash",
            "-c",
            "sleep 5",
        ],
        env=clean_env(
            {
                "KEYKEY_TIMEOUT_PYTHON_FIXTURES": "0.3",
                "KEYKEY_TEST_TIMEOUT_SECONDS": "5",
            }
        ),
    )
    check(
        result.returncode == 124 and "[TIMEOUT] tier-env exceeded 0.3s" in result.stderr,
        "tier env override bounds execution",
    )

    result = run_wrapper(
        ["--label", "build-env", "--phase", "build", "--", "bash", "-c", "sleep 5"],
        env=clean_env(
            {
                "KEYKEY_BUILD_TIMEOUT_SECONDS": "0.3",
                "KEYKEY_TEST_TIMEOUT_SECONDS": "5",
            }
        ),
    )
    check(
        result.returncode == 124 and "[TIMEOUT] build-env exceeded 0.3s" in result.stderr,
        "build phase env override bounds execution",
    )

    invalid_cases = [
        (
            ["--label", "bad-explicit", "--phase", "test", "--timeout", "0", "--", "bash", "-c", "exit 0"],
            {},
            "--timeout",
        ),
        (
            ["--label", "bad-tier", "--phase", "test", "--tier", "rust-tests", "--", "bash", "-c", "exit 0"],
            {"KEYKEY_TIMEOUT_RUST_TESTS": "0"},
            "KEYKEY_TIMEOUT_RUST_TESTS",
        ),
        (
            ["--label", "bad-global", "--phase", "test", "--", "bash", "-c", "exit 0"],
            {"KEYKEY_TEST_TIMEOUT_SECONDS": "abc"},
            "KEYKEY_TEST_TIMEOUT_SECONDS",
        ),
        (
            ["--label", "bad-build", "--phase", "build", "--", "bash", "-c", "exit 0"],
            {"KEYKEY_BUILD_TIMEOUT_SECONDS": "-4"},
            "KEYKEY_BUILD_TIMEOUT_SECONDS",
        ),
    ]
    for args, overrides, token in invalid_cases:
        result = run_wrapper(args, env=clean_env(overrides))
        check(
            result.returncode != 0 and token in result.stderr,
            f"invalid env/config timeout fails visibly ({token})",
        )

    result = run_wrapper([])
    check(result.returncode == 2 and "missing command" in result.stderr, "missing command is usage error 2")

    result = run_wrapper(["--label", "bad-phase", "--phase", "nope", "--", "bash", "-c", "exit 0"])
    check(result.returncode == 2 and "--phase" in result.stderr, "invalid phase is usage error 2")

    result = run_wrapper(
        ["--label", "missing-cmd", "--phase", "test", "--timeout", "5", "--", "/definitely/not/a/command-xyz"]
    )
    check(
        result.returncode != 0 and "command not found" in result.stderr,
        "missing command binary fails with clear diagnostic",
    )


def test_paths_with_spaces_cjk_emoji() -> None:
    with tempfile.TemporaryDirectory(prefix="kk-harness-測試 🚀 ") as temp_root:
        script = Path(temp_root) / "my script 測試 🚀.sh"
        script.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$1\"\n", encoding="utf-8")
        script.chmod(0o755)
        result = run_wrapper(
            [
                "--label",
                "標籤 🚀 space",
                "--phase",
                "test",
                "--timeout",
                "10",
                "--",
                str(script),
                "arg with space 漢字 🚀",
            ],
            env=clean_env(),
            cwd=temp_root,
        )
        check(
            result.returncode == 0 and result.stdout.strip() == "arg with space 漢字 🚀",
            "command path/label/args with spaces, CJK, and emoji pass through intact",
        )

        result = run_wrapper(
            [
                "--label",
                "慢 測試 🚀",
                "--phase",
                "test",
                "--timeout",
                "0.3",
                "--",
                sys.executable,
                "-c",
                "import time; time.sleep(10)",
            ],
            env=clean_env(),
        )
        check(
            result.returncode == 124 and "[TIMEOUT] 慢 測試 🚀 exceeded 0.3s" in result.stderr,
            "timeout diagnostic preserves unicode label",
        )


def test_static_script_wiring() -> None:
    for script in (BUILD_SCRIPT, C_ABI_SCRIPT, SANITIZER_SCRIPT, FIXTURE_RUNNER):
        result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, timeout=10)
        check(result.returncode == 0, f"bash -n passes for {script.relative_to(ROOT)}")

    for path in (WRAPPER, FIXTURE_RUNNER):
        check(os.access(path, os.X_OK), f"{path.relative_to(ROOT)} is executable")

    source_code = (
        'set -euo pipefail; source "$1"; shift; '
        'for name in "$@"; do printf "%s=%s\\n" "$name" "${!name}"; done'
    )
    result = subprocess.run(
        ["bash", "-c", source_code, "timeouts-env-test", str(TIMEOUTS_ENV), *REQUIRED_TIMEOUTS],
        capture_output=True,
        text=True,
        timeout=10,
        env=clean_env(),
    )
    parsed = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    check(
        result.returncode == 0 and parsed == REQUIRED_TIMEOUTS,
        "Tools/test-timeouts.env is sourceable with all required default values",
    )

    result = subprocess.run(
        ["bash", "-c", source_code, "timeouts-env-override", str(TIMEOUTS_ENV), "KEYKEY_TIMEOUT_PYTHON_FIXTURES"],
        capture_output=True,
        text=True,
        timeout=10,
        env=clean_env({"KEYKEY_TIMEOUT_PYTHON_FIXTURES": "123"}),
    )
    check(
        result.returncode == 0 and result.stdout.strip() == "KEYKEY_TIMEOUT_PYTHON_FIXTURES=123",
        "Tools/test-timeouts.env preserves caller tier overrides",
    )

    build_text = BUILD_SCRIPT.read_text(encoding="utf-8")
    for needle in [
        "Tools/test-timeouts.env",
        "Tools/run-with-timeout.py",
        "--tier rust-tests",
        "--tier rust-build",
        "--tier swift-build",
        "--tier swift-tests",
        "KeyKeyM2*Tests.swift",
        "KeyKeyTestIsolation.swift",
        "MacOS/Shared",
        "MacOS/IME",
        "MacOS/Preferences",
        'while IFS= read -r',
        "LC_ALL=C sort",
    ]:
        check(needle in build_text, f"build-macos.sh contains {needle!r}")

    c_abi_text = C_ABI_SCRIPT.read_text(encoding="utf-8")
    for needle in [
        "Tools/test-timeouts.env",
        "Tools/run-with-timeout.py",
        "--tier c-abi-build",
        "--tier c-abi-tests",
        "-Zbuild-std",
        "-lrustc-nightly_rt.asan",
        "env -u ASAN_OPTIONS",
    ]:
        check(needle in c_abi_text, f"run-c-abi-tests.sh contains {needle!r}")

    sanitizer_text = SANITIZER_SCRIPT.read_text(encoding="utf-8")
    for needle in [
        "Tools/test-timeouts.env",
        "Tools/run-with-timeout.py",
        "--tier sanitizers",
        "timeout=120",
        'Tools/run-c-abi-tests.sh" --asan',
    ]:
        check(needle in sanitizer_text, f"run-sanitizer-tests.sh contains {needle!r}")

    runner_text = FIXTURE_RUNNER.read_text(encoding="utf-8")
    for needle in [
        "Tools/test-timeouts.env",
        "Tools/run-with-timeout.py",
        "python-fixtures",
        "shell-fixtures",
        "verify-sync-guards.py",
        "test_*.py",
        "test_*.sh",
        "fixture:",
        "[PASS] All fixture suites passed",
    ]:
        check(needle in runner_text, f"run-fixture-tests.sh contains {needle!r}")

    forbidden_command = re.compile(r"(?m)^\s*(?:/\S*/)?g?timeout\s+")
    for script in (BUILD_SCRIPT, C_ABI_SCRIPT, SANITIZER_SCRIPT, FIXTURE_RUNNER):
        text = script.read_text(encoding="utf-8")
        check(
            not forbidden_command.search(text) and "gtimeout" not in text,
            f"{script.relative_to(ROOT)} does not depend on timeout/gtimeout commands",
        )


def test_fixture_runner_error_paths() -> None:
    result = subprocess.run(
        ["bash", str(FIXTURE_RUNNER), "__no_such_fixture_suite__"],
        capture_output=True,
        text=True,
        timeout=15,
        env=clean_env(),
    )
    check(
        result.returncode != 0
        and "Unknown fixture suite" in result.stderr
        and "[PASS] All fixture suites passed" not in result.stdout,
        "run-fixture-tests.sh rejects unknown suite before running tests",
    )

    result = subprocess.run(
        ["bash", str(FIXTURE_RUNNER), "--help"],
        capture_output=True,
        text=True,
        timeout=15,
        env=clean_env(),
    )
    check(
        result.returncode == 0 and "usage:" in (result.stdout + result.stderr).lower(),
        "run-fixture-tests.sh --help prints usage",
    )


def main() -> int:
    tests = [
        test_fast_command_and_exit_codes,
        test_timeout_diagnostic,
        test_child_and_grandchild_terminated,
        test_timeout_precedence_and_validation,
        test_paths_with_spaces_cjk_emoji,
        test_static_script_wiring,
        test_fixture_runner_error_paths,
    ]
    for test in tests:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - fixture harness reports failures
            check(False, f"{test.__name__} raised {type(exc).__name__}: {exc}")
    if FAILURES:
        print(f"[FAIL] Test harness checks failed ({len(FAILURES)} failures)", file=sys.stderr)
        return 1
    print("[PASS] Test harness and timeout wrapper checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
