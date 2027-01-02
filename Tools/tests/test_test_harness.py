#!/usr/bin/env python3
"""Fixture tests for the bounded timeout wrapper and fixture runner.

Covers child exit-code/stdout/stderr propagation, timeout diagnostics and
process-group termination, timeout precedence/validation, unusual paths, and
static wiring of the build/test shell scripts.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import json
import os
import re
import signal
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
INVENTORY_TOOL = ROOT / "Tools/test-inventory.py"
SURFACE_TOOL = ROOT / "Tools/test-surface-inventory.py"
SURFACE_MAP = ROOT / "Tools/test-surface-map.json"
WORKFLOW_DIR = ROOT / ".github" / "workflows"
RELEASE_WORKFLOWS = sorted(WORKFLOW_DIR.glob("ci-release*.yml"))
FORK_RELEASE_WORKFLOW = f".github/workflows/ci-release-" + "fork.yml"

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


def isolation_env(overrides: dict[str, str] | None = None) -> dict[str, str]:
    env = clean_env()
    for key in list(env):
        if key.startswith("KEYKEY_") or key.startswith("KEYKEYWIN_"):
            del env[key]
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


def load_python_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load module from {path}")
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


def test_interrupt_terminates_child_process_group() -> None:
    for sig, expected_rc in ((signal.SIGINT, 130), (signal.SIGTERM, 143)):
        proc = subprocess.Popen(
            [
                sys.executable,
                str(WRAPPER),
                "--label",
                f"interrupt-{sig}",
                "--phase",
                "test",
                "--timeout",
                "30",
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
            proc.send_signal(sig)
            try:
                returncode = proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
                returncode = -1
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
        check(
            returncode == expected_rc,
            f"wrapper interruption signal {sig} exits {expected_rc} (got {returncode})",
        )
        check(
            child_pid > 0
            and grandchild_pid > 0
            and wait_dead(child_pid)
            and wait_dead(grandchild_pid),
            f"wrapper interruption signal {sig} terminates child process group",
        )


def test_immediate_child_signal_after_launch_is_cleaned_up() -> None:
    with tempfile.TemporaryDirectory(prefix="kk-early-signal-") as tmp:
        pid_file = Path(tmp) / "child.pid"
        child_code = (
            "import os, signal, time; "
            f"open({str(pid_file)!r}, 'w').write(str(os.getpid())); "
            "os.kill(os.getppid(), signal.SIGTERM); "
            "time.sleep(30)"
        )
        result = subprocess.run(
            [
                sys.executable,
                str(WRAPPER),
                "--label",
                "early-signal",
                "--phase",
                "test",
                "--timeout",
                "30",
                "--",
                sys.executable,
                "-c",
                child_code,
            ],
            capture_output=True,
            text=True,
            timeout=15,
            env=clean_env(),
        )
        check(result.returncode == 143, f"immediate child SIGTERM exits 143 (got {result.returncode})")
        child_pid = -1
        if pid_file.exists():
            try:
                child_pid = int(pid_file.read_text(encoding="utf-8").strip())
            except ValueError:
                child_pid = -1
        check(
            child_pid > 0 and wait_dead(child_pid),
            f"signal between Popen and wait still terminates the child (pid={child_pid})",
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

    phase_source = (
        'set -euo pipefail; source "$1"; shift; '
        'for name in "$@"; do printf "%s=%s\\n" "$name" "${!name}"; done'
    )
    result = subprocess.run(
        [
            "bash",
            "-c",
            phase_source,
            "timeouts-env-phase-override",
            str(TIMEOUTS_ENV),
            "KEYKEY_TIMEOUT_SWIFT_TESTS",
            "KEYKEY_TIMEOUT_RUST_BUILD",
        ],
        capture_output=True,
        text=True,
        timeout=10,
        env=clean_env(
            {
                "KEYKEY_TEST_TIMEOUT_SECONDS": "600",
                "KEYKEY_BUILD_TIMEOUT_SECONDS": "1200",
            }
        ),
    )
    parsed_phase = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    check(
        result.returncode == 0
        and parsed_phase
        == {
            "KEYKEY_TIMEOUT_SWIFT_TESTS": "600",
            "KEYKEY_TIMEOUT_RUST_BUILD": "1200",
        },
        "Tools/test-timeouts.env tier defaults inherit global phase overrides",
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


def test_fixture_runner_isolation_contract() -> None:
    runner_text = FIXTURE_RUNNER.read_text(encoding="utf-8")
    for needle in [
        "kk-test-run.XXXXXX",
        'RUN_ROOT="$(mktemp -d',
        'export KEYKEY_TEST_ROOT="$RUN_ROOT"',
        'export TMPDIR="$RUN_ROOT/tmp"',
        'export KEYKEY_USER_DIR="$RUN_ROOT/user"',
        'export KEYKEY_DATA_DIR="$RUN_ROOT/data"',
        'export KEYKEY_UPDATE_STAGING_ROOT="$RUN_ROOT/staging"',
        "export TZ=UTC",
        "export LC_ALL=en_US.UTF-8",
        "export LANG=en_US.UTF-8",
        "unset KEYKEYWIN_USER_DIR KEYKEYWIN_DATA_DIR",
        "trap cleanup_run_root EXIT",
        'rm -rf -- "$RUN_ROOT"',
        "KEYKEY_KEEP_TEST_TMP",
        "[INFO] Kept test root:",
    ]:
        check(needle in runner_text, f"run-fixture-tests.sh isolation contract contains {needle!r}")

    with tempfile.TemporaryDirectory(prefix="kk-runner-clean-") as host_tmp:
        result = subprocess.run(
            ["bash", str(FIXTURE_RUNNER), "__nonexistent_fixture_suite__"],
            capture_output=True,
            text=True,
            timeout=15,
            env=isolation_env({"TMPDIR": host_tmp}),
        )
        leftovers = [p.name for p in Path(host_tmp).iterdir()]
        check(
            result.returncode != 0
            and "Unknown fixture suite" in result.stderr
            and leftovers == [],
            f"runner creates and removes its run root on failure (rc={result.returncode}, leftovers={leftovers})",
        )

    with tempfile.TemporaryDirectory(prefix="kk-runner-keep-") as host_tmp:
        result = subprocess.run(
            ["bash", str(FIXTURE_RUNNER), "__nonexistent_fixture_suite__"],
            capture_output=True,
            text=True,
            timeout=15,
            env=isolation_env({"TMPDIR": host_tmp, "KEYKEY_KEEP_TEST_TMP": "1"}),
        )
        kept_dirs = [p for p in Path(host_tmp).iterdir() if p.name.startswith("kk-test-run.")]
        combined = result.stdout + result.stderr
        check(
            result.returncode != 0
            and "[INFO] Kept test root:" in combined
            and len(kept_dirs) == 1
            and str(kept_dirs[0]) in combined,
            f"KEYKEY_KEEP_TEST_TMP=1 retains and reports the runner run root (rc={result.returncode})",
        )


def test_concurrent_run_isolation_simulation() -> None:
    helper_source = r'''
import os
import pathlib
import shutil
import sys
import tempfile
import time

host_tmp = pathlib.Path(sys.argv[1])
name = sys.argv[2]
keep = sys.argv[3] == "1"
state_dir = pathlib.Path(sys.argv[4])
foreign_base = pathlib.Path(sys.argv[5])
expected = int(sys.argv[6]) if len(sys.argv) > 6 else 2

run_root = pathlib.Path(tempfile.mkdtemp(prefix="kk-test-run.", dir=host_tmp))
for sub in ("tmp", "user", "data", "staging"):
    d = run_root / sub
    d.mkdir()
    os.chmod(d, 0o700)
os.environ["KEYKEY_TEST_ROOT"] = str(run_root)
os.environ["TMPDIR"] = str(run_root / "tmp")
os.environ["KEYKEY_USER_DIR"] = str(run_root / "user")
os.environ["KEYKEY_DATA_DIR"] = str(run_root / "data")
os.environ["KEYKEY_UPDATE_STAGING_ROOT"] = str(run_root / "staging")
os.environ["TZ"] = "UTC"
os.environ["LC_ALL"] = "en_US.UTF-8"
user_file = pathlib.Path(os.environ["KEYKEY_USER_DIR"]) / (name + ".txt")
user_file.write_text(name, encoding="utf-8")
staging_dir = pathlib.Path(os.environ["KEYKEY_UPDATE_STAGING_ROOT"]) / ("KeyKeyMac-Update-" + name)
staging_dir.mkdir()
(staging_dir / "marker.txt").write_text(name, encoding="utf-8")
(state_dir / (name + ".ready")).write_text(str(run_root), encoding="utf-8")

def wait_for(suffix: str, minimum: int) -> list[pathlib.Path]:
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        found = sorted(state_dir.glob("*" + suffix))
        if len(found) >= minimum:
            return found
        time.sleep(0.02)
    raise SystemExit(name + ": timed out waiting for " + suffix)

ready_files = wait_for(".ready", expected)
cross_ok = True
if expected >= 2:
    peer_ready = next(p for p in ready_files if p.name != name + ".ready")
    peer_root = pathlib.Path(peer_ready.read_text(encoding="utf-8"))
    peer_name = peer_ready.name[: -len(".ready")]
    peer_user_files = sorted((peer_root / "user").glob("*.txt"))
    peer_staging = peer_root / "staging" / ("KeyKeyMac-Update-" + peer_name)
    cross_ok = (
        len(peer_user_files) == 1
        and peer_user_files[0].name == peer_name + ".txt"
        and peer_user_files[0].read_text(encoding="utf-8") == peer_name
        and peer_staging.is_dir()
        and (peer_staging / "marker.txt").read_text(encoding="utf-8") == peer_name
    )
own_ok = (
    user_file.read_text(encoding="utf-8") == name
    and (staging_dir / "marker.txt").read_text(encoding="utf-8") == name
)
foreign_ok = (foreign_base / "KeyKeyMac-Update-foreign" / "owner.txt").read_text(encoding="utf-8") == "foreign-run"
if not (cross_ok and own_ok and foreign_ok):
    raise SystemExit(
        name + ": isolation violated cross=" + str(cross_ok) + " own=" + str(own_ok) + " foreign=" + str(foreign_ok)
    )
(state_dir / (name + ".verified")).write_text("ok", encoding="utf-8")
wait_for(".verified", expected)
if keep:
    os.environ["KEYKEY_KEEP_TEST_TMP"] = "1"
if os.environ.get("KEYKEY_KEEP_TEST_TMP") == "1":
    print("KEPT:" + str(run_root))
else:
    shutil.rmtree(run_root)
    print("CLEANED:" + str(run_root))
'''
    with tempfile.TemporaryDirectory(prefix="kk-iso-sim-") as root_text:
        root = Path(root_text)
        helper = root / "isolated_run.py"
        helper.write_text(helper_source, encoding="utf-8")
        foreign_base = root / "foreign-base"
        foreign_dir = foreign_base / "KeyKeyMac-Update-foreign"
        foreign_dir.mkdir(parents=True)
        (foreign_dir / "owner.txt").write_text("foreign-run", encoding="utf-8")
        host_tmp = root / "host-tmp"
        host_tmp.mkdir()
        state_dir = root / "state"
        state_dir.mkdir()

        procs = []
        for name in ("run-a", "run-b"):
            procs.append(
                subprocess.Popen(
                    [sys.executable, str(helper), str(host_tmp), name, "0", str(state_dir), str(foreign_base)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=isolation_env(),
                )
            )
        results = []
        for proc in procs:
            stdout, stderr = proc.communicate(timeout=20)
            results.append((proc.returncode, stdout.strip(), stderr.strip()))
        cleaned_roots = []
        for rc, stdout, stderr in results:
            lines = [line for line in stdout.splitlines() if line.startswith("CLEANED:")]
            if lines:
                cleaned_roots.append(lines[0].split("CLEANED:", 1)[1])
        check(
            all(rc == 0 for rc, _, _ in results)
            and len(cleaned_roots) == 2
            and len(set(cleaned_roots)) == 2
            and all(not Path(path).exists() for path in cleaned_roots)
            and str(host_tmp) in cleaned_roots[0]
            and str(host_tmp) in cleaned_roots[1],
            f"concurrent simulated runs use unique roots, cross-check data, and clean only their own roots: {results}",
        )
        check(
            (state_dir / "run-a.verified").exists()
            and (state_dir / "run-b.verified").exists()
            and (foreign_dir / "owner.txt").read_text(encoding="utf-8") == "foreign-run"
            and sorted(p.name for p in host_tmp.iterdir()) == [],
            "concurrent runs preserve foreign KeyKeyMac-Update-* dir and leave no cleaned run roots",
        )

        keep_host_tmp = root / "keep-host-tmp"
        keep_host_tmp.mkdir()
        keep_state = root / "keep-state"
        keep_state.mkdir()
        keep_result = subprocess.run(
            [sys.executable, str(helper), str(keep_host_tmp), "run-keep", "1", str(keep_state), str(foreign_base), "1"],
            capture_output=True,
            text=True,
            timeout=20,
            env=isolation_env(),
        )
        kept_lines = [line for line in keep_result.stdout.splitlines() if line.startswith("KEPT:")]
        kept_root_text = kept_lines[0].split("KEPT:", 1)[1] if kept_lines else ""
        check(
            keep_result.returncode == 0
            and kept_root_text != ""
            and Path(kept_root_text).is_dir()
            and (Path(kept_root_text) / "user" / "run-keep.txt").read_text(encoding="utf-8") == "run-keep"
            and (foreign_dir / "owner.txt").read_text(encoding="utf-8") == "foreign-run",
            f"kept simulated run retains its own root while preserving foreign dir (rc={keep_result.returncode})",
        )


def test_swift_test_isolation_static_audit() -> None:
    tests_dir = ROOT / "MacOS" / "Tests"
    swift_files = sorted(tests_dir.glob("*.swift"))
    check(len(swift_files) >= 3, f"MacOS/Tests contains Swift test sources ({len(swift_files)} files)")

    forced_write_tokens = [
        "NSHomeDirectory()",
        "homeDirectoryForCurrentUser",
        "~/Library/Application Support/KeyKey",
    ]
    for path in swift_files:
        violations = []
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
                continue
            for token in forced_write_tokens:
                if token in line:
                    # Allow documented/assertion-only references about source text.
                    allowed = "expect(" in line or ".contains(" in line or f'"{token}"' in line
                    if not allowed:
                        violations.append(f"{path.name}:{lineno}:{token}")
        check(not violations, f"{path.name} has no real-home write literals ({violations})")

    helper_path = tests_dir / "KeyKeyTestIsolation.swift"
    check(helper_path.is_file(), "MacOS/Tests/KeyKeyTestIsolation.swift exists")
    helper_text = helper_path.read_text(encoding="utf-8")
    check(
        "import Foundation" in helper_text and "import AppKit" not in helper_text and "@main" not in helper_text,
        "KeyKeyTestIsolation.swift imports Foundation only and defines no @main entry",
    )
    for needle in [
        "enum KeyKeyTestIsolation",
        "func runRoot()",
        "func makeDirectory(",
        "func makeTempFile(",
        "func remove(_",
        "func userDir()",
        "func updateStagingRoot()",
        "func dataDir()",
        "func setEnvironmentOverridesIfNeeded()",
        "func withTestTempDirectory<T>",
        "0o700",
        "KEYKEY_TEST_ROOT",
        "KEYKEY_USER_DIR",
        "KEYKEY_UPDATE_STAGING_ROOT",
        "KEYKEY_KEEP_TEST_TMP",
    ]:
        check(needle in helper_text, f"KeyKeyTestIsolation.swift provides {needle!r}")

    mac_tests_text = (tests_dir / "KeyKeyMacTests.swift").read_text(encoding="utf-8")
    check(
        'KeyKeyTestIsolation.makeDirectory(prefix: "KeyKeyMacTests")' in mac_tests_text
        and "defer { KeyKeyTestIsolation.remove(tempUser) }" in mac_tests_text
        and "KeyKeyTestIsolation.setEnvironmentOverridesIfNeeded()" in mac_tests_text,
        "KeyKeyMacTests uses KeyKeyTestIsolation per-run user root with defer cleanup",
    )
    check(
        "NSTemporaryDirectory()" not in mac_tests_text
        and 'KeyKeyMacTests_\\(ProcessInfo.processInfo.processIdentifier)' not in mac_tests_text,
        "KeyKeyMacTests no longer creates pid/NSTemporaryDirectory temp roots directly",
    )

    updater_tests_text = (tests_dir / "KeyKeyUpdaterTests.swift").read_text(encoding="utf-8")
    staging_dirs_match = re.search(
        r"private func updaterStagingDirs\(\)[^{]*\{(.*?)\n\}", updater_tests_text, re.DOTALL
    )
    staging_dirs_body = staging_dirs_match.group(1) if staging_dirs_match else ""
    check(
        staging_dirs_match is not None
        and "temporaryDirectory" not in staging_dirs_body
        and ("stagingDirectories()" in staging_dirs_body or "stagingBaseDirectory" in staging_dirs_body),
        "updaterStagingDirs enumerates the scoped staging base instead of shared system temp",
    )
    check(
        "KeyKeyTestIsolation.setEnvironmentOverridesIfNeeded()" in updater_tests_text
        and "KEYKEY_UPDATE_STAGING_ROOT" in updater_tests_text
        and "cleanupStaleStagingDirectories(baseDir:" in updater_tests_text
        and "baseDir: activeBaseURL" in updater_tests_text
        and "KeyKeyMac-Update-foreign" in updater_tests_text
        and "at: fm.temporaryDirectory" not in updater_tests_text,
        "KeyKeyUpdaterTests exercises per-run staging base and scoped cleanup with foreign marker",
    )

    checker_text = (ROOT / "MacOS" / "Preferences" / "UpdateChecker.swift").read_text(encoding="utf-8")
    check(
        "func stagingBaseDirectory() -> URL" in checker_text
        and "KEYKEY_UPDATE_STAGING_ROOT" in checker_text
        and "FileManager.default.temporaryDirectory" in checker_text
        and "public static func cleanupStaleStagingDirectories(" in checker_text
        and "gracePeriod: TimeInterval = handedOffInstallerGracePeriod" in checker_text
        and "handedOffInstallerGracePeriod" in checker_text
        and "isSymbolicLink" in checker_text,
        "UpdateChecker resolves env-scoped staging base with symlink-safe direct-child cleanup and handoff grace",
    )
    check(
        "private static func resolvedStagingBase(_ override: URL?) -> URL" in checker_text
        and "return (override ?? stagingBaseDirectory()).standardizedFileURL" in checker_text
        and "private static func isDirectStagingChild(_ candidate: URL, of base: URL) -> Bool" in checker_text
        and "let base = resolvedStagingBase(baseDir)" in checker_text
        and 'let dirName = fixedDirectoryName ?? "\\(stagingDirectoryPrefix)\\(UUID().uuidString)"' in checker_text
        and "guard dirName.hasPrefix(stagingDirectoryPrefix)" in checker_text
        and "let stageDir = base.appendingPathComponent(dirName, isDirectory: true)" in checker_text
        and "guard isDirectStagingChild(stageDir, of: base) else" in checker_text
        and "if Darwin.lstat(stageDir.path, &existingStat) == 0" in checker_text
        and "try fm.createDirectory(" in checker_text
        and "attributes: [.posixPermissions: 0o700]" in checker_text
        and "guard (mode & 0o777) == 0o700 else" in checker_text
        and "if Darwin.lstat(outURL.path, &targetStat) == 0" in checker_text
        and "newFileMode: 0o600" in checker_text
        and "guard (mode & 0o777) == 0o600 else" in checker_text,
        "UpdateChecker creates prefix-scoped staging dirs via resolved base with 0700/lstat guards and 0600 files",
    )

    build_text = BUILD_SCRIPT.read_text(encoding="utf-8")
    for needle in [
        "kk-build-test-run.XXXXXX",
        'export KEYKEY_TEST_ROOT="$run_root"',
        'export TMPDIR="$run_root/tmp"',
        'export KEYKEY_USER_DIR="$run_root/user"',
        'export KEYKEY_DATA_DIR="$run_root/data"',
        'export KEYKEY_UPDATE_STAGING_ROOT="$run_root/staging"',
        "export TZ=UTC",
        "export LC_ALL=en_US.UTF-8",
        "export LANG=en_US.UTF-8",
        "unset KEYKEYWIN_USER_DIR KEYKEYWIN_DATA_DIR",
        "trap cleanup_build_test_root EXIT",
        'rm -rf -- "$TEST_RUN_ROOT"',
        "KEYKEY_KEEP_TEST_TMP",
        "[INFO] Kept test root:",
        '( run_test_tiers "$TEST_RUN_ROOT" )',
    ]:
        check(needle in build_text, f"build-macos.sh test hermeticity contains {needle!r}")
    check(
        build_text.count("KeyKeyTestIsolation.swift") >= 2,
        "build-macos.sh compiles KeyKeyTestIsolation.swift into legacy and M2 test binaries",
    )


def test_timeout_wrapper_unique_tmpdir_concurrency() -> None:
    command_code = (
        "import os, pathlib, sys, tempfile; "
        "root = tempfile.mkdtemp(prefix='kk-iso-'); "
        "pathlib.Path(root, 'marker.txt').write_text('ok', encoding='utf-8'); "
        "print(root); sys.stdout.flush()"
    )
    with tempfile.TemporaryDirectory(prefix="kk-harness-tmpdirs-") as root_text:
        root = Path(root_text)
        tmp_a = root / "tmp-a 測試 🚀"
        tmp_b = root / "tmp-b 漢字"
        tmp_a.mkdir()
        tmp_b.mkdir()

        def launch(tmp_path: Path, label: str) -> subprocess.Popen[str]:
            return subprocess.Popen(
                [
                    sys.executable,
                    str(WRAPPER),
                    "--label",
                    label,
                    "--phase",
                    "test",
                    "--timeout",
                    "10",
                    "--",
                    sys.executable,
                    "-c",
                    command_code,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=isolation_env({"TMPDIR": str(tmp_path)}),
            )

        procs = [launch(tmp_a, "concurrent-a"), launch(tmp_b, "concurrent-b")]
        concurrent_results = []
        for proc in procs:
            stdout, stderr = proc.communicate(timeout=20)
            concurrent_results.append((proc.returncode, stdout.strip(), stderr.strip()))
        paths_concurrent = [stdout for _, stdout, _ in concurrent_results]
        check(
            all(rc == 0 for rc, _, _ in concurrent_results)
            and len(set(paths_concurrent)) == 2
            and paths_concurrent[0].startswith(str(tmp_a) + os.sep)
            and paths_concurrent[1].startswith(str(tmp_b) + os.sep)
            and not paths_concurrent[0].startswith(str(tmp_b))
            and not paths_concurrent[1].startswith(str(tmp_a)),
            f"concurrent timeout-wrapper runs keep temp files in their unique TMPDIR ({concurrent_results})",
        )

        sequential_paths = []
        for tmp_path, label in ((tmp_a, "sequential-a"), (tmp_b, "sequential-b")):
            result = subprocess.run(
                [
                    sys.executable,
                    str(WRAPPER),
                    "--label",
                    label,
                    "--phase",
                    "test",
                    "--timeout",
                    "10",
                    "--",
                    sys.executable,
                    "-c",
                    command_code,
                ],
                capture_output=True,
                text=True,
                timeout=20,
                env=isolation_env({"TMPDIR": str(tmp_path)}),
            )
            output_path = result.stdout.strip()
            sequential_paths.append(output_path)
            check(
                result.returncode == 0
                and output_path.startswith(str(tmp_path) + os.sep)
                and Path(output_path, "marker.txt").read_text(encoding="utf-8") == "ok",
                f"back-to-back timeout-wrapper run {label} uses its unique TMPDIR (rc={result.returncode})",
            )
        check(
            len(set(sequential_paths)) == 2
            and not set(sequential_paths) & set(paths_concurrent),
            "back-to-back and concurrent wrapper temp paths never collide",
        )



def test_inventory_parser_fixtures() -> None:
    inventory = load_python_module("kk_test_inventory_fixture", INVENTORY_TOOL)
    with tempfile.TemporaryDirectory(prefix="kk-inventory-parser-") as tmp_text:
        tmp = Path(tmp_text)
        (tmp / "EngineRust" / "src").mkdir(parents=True)
        (tmp / "EngineRust" / "tests").mkdir(parents=True)
        (tmp / "Tools" / "tests").mkdir(parents=True)
        (tmp / "MacOS" / "Tests").mkdir(parents=True)
        (tmp / "EngineRust" / "src" / "lib.rs").write_text(
            "#[test]\n"
            "fn alpha() {}\n"
            "// #[test]\n"
            "// fn commented_out() {}\n"
            "/*\n"
            "#[test]\n"
            "fn block_commented() {}\n"
            "*/\n"
            "#[test]\n"
            "#[ignore]\n"
            "fn ignored_one() {}\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    #[test]\n"
            "    fn beta() {}\n"
            "}\n",
            encoding="utf-8",
        )
        (tmp / "EngineRust" / "tests" / "ffi_abi_smoke.rs").write_text(
            "#[test]\nfn abi_one() {}\n#[test]\nfn abi_two() {}\n", encoding="utf-8"
        )
        (tmp / "EngineRust" / "tests" / "text_boundary_unicode.rs").write_text(
            "#[test]\nfn unicode_one() {}\n", encoding="utf-8"
        )
        (tmp / "Tools" / "tests" / "kk_abi_smoke.c").write_text(
            "/* 1. First */\nint main(void) { return 0; }\n/* 2. Second */\n", encoding="utf-8"
        )
        (tmp / "Tools" / "tests" / "kk_abi_property.c").write_text(
            "#define KK_EXPECTED_SYMBOLS 2u\n"
            "#define KK_CASE(sym, fam, valid_fn, malformed_fn) { #sym, fam, valid_fn, malformed_fn }\n"
            "static const KkSymbolCase cases[] = {\n"
            '    KK_CASE(kk_alpha, "memory", a, b),\n'
            "    // KK_CASE(kk_commented, \"memory\", a, b),\n"
            '    /* KK_CASE(kk_block, "memory", a, b), */\n'
            '    KK_CASE(kk_beta, "runtime", a, b),\n'
            "};\n",
            encoding="utf-8",
        )
        (tmp / "MacOS" / "Tests" / "KeyKeyMacTests.swift").write_text(
            "private func runAllTests() {\n"
            '    expect(false, "Q-STR-02: fixture sample")\n'
            '    // expect(false, "S9: commented")\n'
            '    expect(false, "S1: second sample")\n'
            "}\n",
            encoding="utf-8",
        )
        (tmp / "Tools" / "tests" / "test_dummy.py").write_text(
            "import unittest\n"
            "class SampleTests(unittest.TestCase):\n"
            "    def test_a(self):\n"
            "        pass\n"
            "    def test_b(self):\n"
            "        pass\n"
            "    # def test_comment(self): pass\n"
            '    TEXT = "def test_in_string(self): pass"\n'
            "def test_top():\n"
            "    pass\n"
            "@unittest.skip(\"later\")\n"
            "def test_skipped():\n"
            "    pass\n",
            encoding="utf-8",
        )
        (tmp / "Tools" / "tests" / "test_dummy.sh").write_text(
            '#!/usr/bin/env bash\nassert_failure "one"\nassert_failure "two"\n', encoding="utf-8"
        )
        derived = inventory.derive_inventory(tmp)
        check(
            derived["rust_unit"]["total"] == 3
            and derived["rust_unit"]["ignored"] == 1
            and derived["rust_unit"]["cfg_test_modules"] == 1,
            f"comment-stripped Rust unit counting reports 3 tests, 1 #[ignore], 1 cfg(test) ({derived['rust_unit']})",
        )
        check(
            derived["rust_integration"]["files"]["ffi_abi_smoke.rs"]["tests"] == 2
            and derived["rust_integration"]["files"]["text_boundary_unicode.rs"]["tests"] == 1,
            "Rust integration tests counted per file",
        )
        check(
            derived["c_harness"]["files"]["kk_abi_property.c"]["cases"] == 2
            and derived["c_harness"]["files"]["kk_abi_smoke.c"]["cases"] == 2
            and derived["c_harness"]["files"]["kk_abi_property.c"]["marker"] == "KK_CASE",
            f"C harness table/section counts ignore commented entries ({derived['c_harness']['files']})",
        )
        swift_files = derived["swift_suites"]["files"]
        check(
            "KeyKeyMacTests.swift" in swift_files
            and swift_files["KeyKeyMacTests.swift"]["ids"] == ["Q-STR-02", "S1"]
            and swift_files["KeyKeyMacTests.swift"]["entry_functions"] == ["runAllTests"],
            f"Swift suite parser counts IDs and entry function ({swift_files})",
        )
        dummy = derived["python_suites"]["files"]["test_dummy.py"]
        check(
            dummy["test_functions"] == 4
            and dummy["skipped"] == 1
            and dummy["test_names"].count("SampleTests.test_a") == 1,
            f"Python AST parser counts def test_ functions and reports skips separately ({dummy})",
        )
        check(
            derived["shell_suites"]["files"]["test_dummy.sh"]["case_invocations"] == 2,
            "shell suite parser counts case marker invocations",
        )
        check(not derived["errors"], f"clean parser fixture has no inventory errors ({derived['errors']})")

        # Duplicate names fail visibly.
        (tmp / "EngineRust" / "src" / "dup.rs").write_text(
            "#[test]\nfn same_name() {}\n#[test]\nfn same_name() {}\n", encoding="utf-8"
        )
        (tmp / "Tools" / "tests" / "test_dups.py").write_text(
            "def test_same():\n    pass\ndef test_same():\n    pass\n", encoding="utf-8"
        )
        (tmp / "MacOS" / "Tests" / "KeyKeyM2FakeTests.swift").write_text(
            "private func runAllTests() {\n"
            '    expect(false, "Q-STR-02: duplicate ID across suite files")\n'
            "}\n",
            encoding="utf-8",
        )
        dup_derived = inventory.derive_inventory(tmp)
        combined_errors = "\n".join(dup_derived["errors"])
        check(
            "duplicate Rust test name 'same_name'" in combined_errors
            and "duplicate Python test name 'test_same'" in combined_errors
            and "duplicate Swift test ID 'Q-STR-02'" in combined_errors,
            f"duplicate test names/IDs are reported with file names ({combined_errors})",
        )
        check(
            dup_derived["rust_unit"]["total"] == 5,
            "duplicate Rust test names are still counted before failing",
        )

    result = subprocess.run(
        [sys.executable, str(INVENTORY_TOOL), "--repo-root", str(ROOT), "--json"],
        capture_output=True,
        text=True,
        timeout=30,
        env=clean_env(),
    )
    parsed_ok = False
    try:
        payload = json.loads(result.stdout)
        parsed_ok = (
            payload["rust_unit"]["total"] == 129
            and payload["rust_integration"]["files"]["ffi_abi_smoke.rs"]["tests"] == 12
            and payload["rust_integration"]["files"]["text_boundary_unicode.rs"]["tests"] == 5
            and payload["c_harness"]["files"]["kk_abi_property.c"]["cases"] == 61
            and payload["c_harness"]["files"]["kk_abi_smoke.c"]["cases"] == 6
            and payload["swift_suites"]["count"] >= 6
            and payload["swift_suites"]["m2_suites"] == 4
        )
    except (json.JSONDecodeError, KeyError, TypeError):
        parsed_ok = False
    check(
        result.returncode == 0 and parsed_ok,
        f"test-inventory.py --json emits current derived counts (rc={result.returncode})",
    )


def _write_mini_inventory_repo(root: Path) -> None:
    (root / "EngineRust" / "src").mkdir(parents=True)
    (root / "EngineRust" / "tests").mkdir(parents=True)
    (root / "Tools" / "tests").mkdir(parents=True)
    (root / "MacOS" / "Tests").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)
    (root / "EngineRust" / "src" / "lib.rs").write_text(
        "#[test]\nfn a() {}\n#[test]\nfn b() {}\n", encoding="utf-8"
    )
    (root / "EngineRust" / "tests" / "ffi_abi_smoke.rs").write_text(
        "#[test]\nfn abi() {}\n", encoding="utf-8"
    )
    (root / "EngineRust" / "tests" / "text_boundary_unicode.rs").write_text(
        "#[test]\nfn unicode() {}\n", encoding="utf-8"
    )
    (root / "MacOS" / "Tests" / "KeyKeyMacTests.swift").write_text(
        'private func runAllTests() {\n    expect(false, "S1: fixture")\n}\n',
        encoding="utf-8",
    )
    (root / "Tools" / "tests" / "test_dummy.py").write_text(
        "def test_one():\n    pass\n", encoding="utf-8"
    )
    commands = (
        "bash Tools/run-fixture-tests.sh\n"
        "python3 Tools/verify-sync-guards.py --repo-root .\n"
        "python3 Tools/check-ffi-contract.py --repo-root .\n"
        "python3 Tools/test-inventory.py --check-docs\n"
        "python3 Tools/test-surface-inventory.py --repo-root .\n"
    )
    (root / "README.md").write_text(
        "Rust 測試 (2 單元 + 1 ABI + 1 Unicode)\nKeyKeyM2\nC ABI property harness\n" + commands,
        encoding="utf-8",
    )
    (root / "README.en.md").write_text(
        "Rust tests (2 unit + 1 ABI + 1 Unicode)\nKeyKeyM2\nC ABI property harness\n" + commands,
        encoding="utf-8",
    )
    (root / "CONTRIBUTING.md").write_text(
        "2 項\n1 ABI\n1 Unicode\n" + commands, encoding="utf-8"
    )
    (root / "CONTRIBUTING.en.md").write_text(
        "2 unit\n1 ABI\n1 Unicode\n" + commands, encoding="utf-8"
    )
    (root / "ReleaseNotes.md").write_text(
        "2 項 Rust 核心單元測試\n2 Rust unit tests\n", encoding="utf-8"
    )
    (root / "docs" / "RELEASE_PROCEDURE.md").write_text(
        "2 Rust unit tests\n1 ABI smoke tests\n1 Unicode boundary tests\n" + commands,
        encoding="utf-8",
    )


def test_inventory_docs_check_fixtures() -> None:
    current = subprocess.run(
        [sys.executable, str(INVENTORY_TOOL), "--repo-root", str(ROOT), "--check-docs"],
        capture_output=True,
        text=True,
        timeout=30,
        env=clean_env(),
    )
    check(
        current.returncode == 0
        and "[PASS] Test inventory verified" in current.stdout
        and "129 Rust unit" in current.stdout,
        f"current repo docs inventory check passes truthfully (rc={current.returncode})",
    )

    def run_check(root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(INVENTORY_TOOL), "--repo-root", str(root), "--check-docs"],
            capture_output=True,
            text=True,
            timeout=30,
            env=clean_env(),
        )

    with tempfile.TemporaryDirectory(prefix="kk-inventory-docs-") as tmp_text:
        tmp = Path(tmp_text)
        _write_mini_inventory_repo(tmp)
        baseline = run_check(tmp)
        check(
            baseline.returncode == 0 and "[PASS] Test inventory verified" in baseline.stdout,
            f"mini inventory docs fixture passes (rc={baseline.returncode}, err={baseline.stderr!r})",
        )

        readme = tmp / "README.md"
        original_readme = readme.read_text(encoding="utf-8")
        for stale in ("114", "107"):
            readme.write_text(
                original_readme + f"\nVerified all {stale} Rust unit tests\n", encoding="utf-8"
            )
            result = run_check(tmp)
            combined = result.stdout + result.stderr
            check(
                result.returncode != 0
                and "[FAIL]" in combined
                and "README.md" in combined
                and stale in combined,
                f"stale count {stale} fails naming README.md (rc={result.returncode})",
            )

        readme.write_text(
            original_readme.replace("1 ABI", "9 ABI"), encoding="utf-8"
        )
        wrong_abi = run_check(tmp)
        check(
            wrong_abi.returncode != 0
            and "README.md" in wrong_abi.stderr
            and "missing documented claim token" in wrong_abi.stderr,
            "wrong ABI count fails naming README.md and missing claim token",
        )
        readme.write_text(
            original_readme.replace("1 Unicode", "7 Unicode"), encoding="utf-8"
        )
        wrong_unicode = run_check(tmp)
        check(
            wrong_unicode.returncode != 0
            and "README.md" in wrong_unicode.stderr
            and "missing documented claim token" in wrong_unicode.stderr,
            "wrong Unicode count fails naming README.md and missing claim token",
        )
        readme.write_text(original_readme, encoding="utf-8")

        contributing_en = tmp / "CONTRIBUTING.en.md"
        original_contributing_en = contributing_en.read_text(encoding="utf-8")
        contributing_en.write_text(
            original_contributing_en.replace("bash Tools/run-fixture-tests.sh\n", ""),
            encoding="utf-8",
        )
        missing_runner = run_check(tmp)
        check(
            missing_runner.returncode != 0
            and "CONTRIBUTING.en.md" in missing_runner.stderr
            and "bash Tools/run-fixture-tests.sh" in missing_runner.stderr,
            "missing runner command fails naming CONTRIBUTING.en.md and the claim",
        )
        contributing_en.write_text(original_contributing_en, encoding="utf-8")

        release_notes = tmp / "ReleaseNotes.md"
        release_notes.write_text(
            release_notes.read_text(encoding="utf-8") + "\nRust 單元測試 (107)\n",
            encoding="utf-8",
        )
        stale_notes = run_check(tmp)
        check(
            stale_notes.returncode != 0
            and "ReleaseNotes.md" in stale_notes.stderr
            and "107" in stale_notes.stderr,
            "stale ReleaseNotes count fails naming file and claim",
        )


def _write_mini_surface_repo(root: Path) -> Path:
    (root / "MacOS" / "Shared").mkdir(parents=True)
    (root / "Tools" / "tests").mkdir(parents=True)
    (root / "MacOS" / "Shared" / "Foo.swift").write_text("public enum Foo {}\n", encoding="utf-8")
    (root / "Tools" / "tests" / "test_dummy.py").write_text(
        "# run-fixture-tests.sh discovers test_*.py\ndef test_one():\n    pass\n",
        encoding="utf-8",
    )
    (root / "Tools" / "run-fixture-tests.sh").write_text(
        "#!/usr/bin/env bash\nfind Tools/tests -name 'test_*.py' -o -name 'test_*.sh'\n",
        encoding="utf-8",
    )
    (root / "Tools" / "build-macos.sh").write_text("#!/usr/bin/env bash\necho build\n", encoding="utf-8")
    (root / "Tools" / "ScreenshotGen.swift").write_text("// visual generator\n", encoding="utf-8")
    map_path = root / "Tools" / "test-surface-map.json"
    valid_map = {
        "MacOS/Shared/Foo.swift": {
            "type": "automated",
            "suites": ["Tools/tests/test_dummy.py"],
        },
        "Tools/tests/test_dummy.py": {
            "type": "automated",
            "suites": ["Tools/run-fixture-tests.sh"],
        },
        "Tools/run-fixture-tests.sh": {
            "type": "automated",
            "suites": ["Tools/tests/test_dummy.py"],
        },
        "Tools/build-macos.sh": {
            "type": "automated",
            "suites": ["Tools/tests/test_dummy.py"],
        },
        "Tools/ScreenshotGen.swift": {
            "type": "manual-only",
            "rationale": "visual generator for manual review",
            "command": "echo render",
            "smoke": "true",
        },
    }
    map_path.write_text(json.dumps(valid_map, indent=2), encoding="utf-8")
    return map_path


def test_surface_inventory_fixtures() -> None:
    with tempfile.TemporaryDirectory(prefix="kk-surface-fixture-") as tmp_text:
        tmp = Path(tmp_text)
        map_path = _write_mini_surface_repo(tmp)
        base_map = json.loads(map_path.read_text(encoding="utf-8"))

        def run_surface(extra_args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
            args = [sys.executable, str(SURFACE_TOOL), "--repo-root", str(tmp)]
            if extra_args:
                args.extend(extra_args)
            return subprocess.run(
                args, capture_output=True, text=True, timeout=30, env=clean_env()
            )

        def write_map(data: dict) -> None:
            map_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

        valid = run_surface()
        check(
            valid.returncode == 0 and "[PASS] Surface inventory verified" in valid.stdout,
            f"valid surface map fixture passes (rc={valid.returncode}, err={valid.stderr!r})",
        )
        smoke_pass = run_surface(["--check-smoke"])
        check(
            smoke_pass.returncode == 0
            and "smoke checks passed: Tools/ScreenshotGen.swift" in smoke_pass.stdout,
            "surface --check-smoke executes manual-only smoke command",
        )

        unlisted = dict(base_map)
        del unlisted["MacOS/Shared/Foo.swift"]
        write_map(unlisted)
        result = run_surface()
        check(
            result.returncode != 0
            and "unlisted surface: MacOS/Shared/Foo.swift" in result.stderr,
            "unlisted surface fails naming the path",
        )

        missing_path = dict(base_map)
        missing_path["Tools/missing.py"] = {
            "type": "automated",
            "suites": ["Tools/tests/test_dummy.py"],
        }
        write_map(missing_path)
        result = run_surface()
        check(
            result.returncode != 0
            and "Tools/missing.py: map path does not exist" in result.stderr,
            "map entry referencing a missing path fails naming the path",
        )

        missing_suite = json.loads(json.dumps(base_map))
        missing_suite["MacOS/Shared/Foo.swift"]["suites"] = ["Tools/tests/nope.py"]
        write_map(missing_suite)
        result = run_surface()
        check(
            result.returncode != 0
            and "MacOS/Shared/Foo.swift: automated suite does not exist: Tools/tests/nope.py"
            in result.stderr,
            "automated entry with missing suite fails naming surface and suite",
        )

        no_rationale = json.loads(json.dumps(base_map))
        no_rationale["Tools/ScreenshotGen.swift"]["rationale"] = " "
        write_map(no_rationale)
        result = run_surface()
        check(
            result.returncode != 0
            and "Tools/ScreenshotGen.swift: manual-only entry requires a non-empty 'rationale'"
            in result.stderr,
            "manual-only entry without rationale fails",
        )

        no_command = json.loads(json.dumps(base_map))
        no_command["Tools/ScreenshotGen.swift"]["command"] = ""
        write_map(no_command)
        result = run_surface()
        check(
            result.returncode != 0
            and "Tools/ScreenshotGen.swift: manual-only entry requires a non-empty reproducible 'command'"
            in result.stderr,
            "manual-only entry without reproducible command fails",
        )

        contract_manual = json.loads(json.dumps(base_map))
        contract_manual["Tools/build-macos.sh"] = {
            "type": "manual-only",
            "rationale": "should not be allowed",
            "command": "echo forbidden",
        }
        write_map(contract_manual)
        result = run_surface()
        check(
            result.returncode != 0
            and "Tools/build-macos.sh: required contract surface cannot be manual-only"
            in result.stderr,
            "required build contract cannot be manual-only",
        )

        write_map(base_map)

    current = subprocess.run(
        [sys.executable, str(SURFACE_TOOL), "--repo-root", str(ROOT), "--check-smoke"],
        capture_output=True,
        text=True,
        timeout=120,
        env=clean_env(),
    )
    check(
        current.returncode == 0
        and "[PASS] Surface inventory verified" in current.stdout
        and "smoke checks passed: Tools/ScreenshotGen.swift" in current.stdout,
        f"current repo surface inventory and ScreenshotGen typecheck smoke pass "
        f"(rc={current.returncode}, err={current.stderr[-400:]!r})",
    )
    check(SURFACE_MAP.is_file(), "Tools/test-surface-map.json exists")


def _runner_parity_failures(root: Path) -> list[str]:
    """Return runner/doc/CI parity wiring failures for *root*."""
    failures: list[str] = []
    runner_rel = "Tools/run-fixture-tests.sh"
    runner_path = root / runner_rel
    if not runner_path.is_file():
        return [f"{runner_rel}: missing fixture runner"]
    runner_text = runner_path.read_text(encoding="utf-8")
    for needle in [
        "set -euo pipefail",
        "-name 'test_*.py'",
        "-name 'test_*.sh'",
        "run-with-timeout.py",
        "python-fixtures",
        "shell-fixtures",
        "verify-sync-guards.py",
        "run_global_check verify-sync-guards",
        "run_global_check check-ffi-contract",
        "check-ffi-contract.py",
        "run_global_check test-inventory",
        "test-inventory.py",
        "--check-docs",
        "run_global_check test-surface-inventory",
        "test-surface-inventory.py",
        'python3 "$suite"',
        'bash "$suite"',
        'python3 "$WRAPPER" --label "fixture:$base"',
    ]:
        if needle not in runner_text:
            failures.append(f"{runner_rel}: missing required check/wiring {needle!r}")
    patterns = re.findall(r"-name '([^']+)'", runner_text)
    tests_dir = root / "Tools" / "tests"
    if not tests_dir.is_dir():
        failures.append("Tools/tests: missing fixture directory")
    else:
        for path in sorted(tests_dir.iterdir()):
            if not path.is_file():
                continue
            if not path.name.startswith("test_") or path.suffix not in (".py", ".sh"):
                continue
            if not any(fnmatch.fnmatch(path.name, pat) for pat in patterns):
                failures.append(
                    f"{runner_rel}: fixture suite {path.relative_to(root).as_posix()} "
                    f"is not discovered/executed by runner patterns {patterns!r}"
                )
    for suite_match in re.finditer(
        r"Tools/tests/test_[A-Za-z0-9_]+\.(?:py|sh)", runner_text
    ):
        failures.append(
            f"{runner_rel}: hardcoded fixture suite {suite_match.group(0)!r} "
            f"instead of auto-discovery"
        )
    if re.search(r"(?m)^\s*(?:curl|wget)\b", runner_text) or "secrets." in runner_text:
        failures.append(f"{runner_rel}: must remain offline and secret-free")

    docs = (
        "README.md",
        "README.en.md",
        "CONTRIBUTING.md",
        "CONTRIBUTING.en.md",
        "docs/RELEASE_PROCEDURE.md",
    )
    required_commands = (
        "bash Tools/run-fixture-tests.sh",
        "python3 Tools/verify-sync-guards.py --repo-root .",
        "python3 Tools/check-ffi-contract.py --repo-root .",
        "python3 Tools/test-inventory.py --check-docs",
        "python3 Tools/test-surface-inventory.py --repo-root .",
    )
    for rel in docs:
        path = root / rel
        if not path.is_file():
            failures.append(f"{rel}: missing required local-command documentation")
            continue
        text = path.read_text(encoding="utf-8")
        for command in required_commands:
            if command not in text:
                failures.append(f"{rel}: missing documented local test command {command!r}")

    for rel in (
        ".github/workflows/ci-release.yml",
        FORK_RELEASE_WORKFLOW,
    ):
        path = root / rel
        if not path.is_file():
            failures.append(f"{rel}: missing release workflow")
            continue
        text = path.read_text(encoding="utf-8")
        if "bash Tools/run-fixture-tests.sh" not in text and "./Tools/run-fixture-tests.sh" not in text:
            failures.append(
                f"{rel}: missing fixture runner invocation 'bash Tools/run-fixture-tests.sh'"
            )
        if "Tools/tests/test_" in text or re.search(
            r"for\s+\w+\s+in\s+[^\n]*test_", text
        ):
            failures.append(
                f"{rel}: hardcoded fixture suite loop instead of single runner invocation"
            )
    return failures


def _seed_runner_fixture(
    root: Path,
    overrides: dict[str, str] | None = None,
) -> None:
    overrides = overrides or {}
    content_files = {
        "Tools/run-fixture-tests.sh": FIXTURE_RUNNER,
        "README.md": ROOT / "README.md",
        "README.en.md": ROOT / "README.en.md",
        "CONTRIBUTING.md": ROOT / "CONTRIBUTING.md",
        "CONTRIBUTING.en.md": ROOT / "CONTRIBUTING.en.md",
        "docs/RELEASE_PROCEDURE.md": ROOT / "docs" / "RELEASE_PROCEDURE.md",
    }
    for wf in RELEASE_WORKFLOWS:
        content_files[wf.relative_to(ROOT).as_posix()] = wf
    for rel, source in content_files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if rel in overrides:
            target.write_text(overrides[rel], encoding="utf-8")
        elif source.is_file():
            target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    tests_dir = ROOT / "Tools" / "tests"
    if tests_dir.is_dir():
        for path in sorted(tests_dir.iterdir()):
            if path.is_file() and path.name.startswith("test_") and path.suffix in (".py", ".sh"):
                target = root / "Tools" / "tests" / path.name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    for rel, text in overrides.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _expect_runner_failure(
    label: str,
    overrides: dict[str, str] | None = None,
    expect: list[str] | None = None,
) -> None:
    with tempfile.TemporaryDirectory(prefix="kk-runner-parity-fixture-") as tmp:
        root = Path(tmp)
        _seed_runner_fixture(root, overrides)
        failures = _runner_parity_failures(root)
    if not failures:
        raise AssertionError(f"{label}: expected runner parity failure but check passed")
    if expect:
        matched = [
            failure
            for failure in failures
            if all(substring in failure for substring in expect)
        ]
        if not matched:
            raise AssertionError(
                f"{label}: no failure named {expect}; got:\n" + "\n".join(failures[:20])
            )


def test_runner_wiring_and_docs_static() -> None:
    runner_text = FIXTURE_RUNNER.read_text(encoding="utf-8")
    for needle in [
        "-name 'test_*.py'",
        "-name 'test_*.sh'",
        "verify-sync-guards.py",
        "check-ffi-contract.py",
        "test-inventory.py",
        "--check-docs",
        "test-surface-inventory.py",
        "check-ffi-contract",
        "test-inventory",
        "test-surface-inventory",
        "run-with-timeout.py",
        "python-fixtures",
    ]:
        check(needle in runner_text, f"fixture runner invokes/wires {needle!r}")

    check(
        len(RELEASE_WORKFLOWS) >= 2,
        f"both release workflows are present ({[w.name for w in RELEASE_WORKFLOWS]})",
    )
    for workflow in RELEASE_WORKFLOWS:
        text = workflow.read_text(encoding="utf-8")
        check(
            "bash Tools/run-fixture-tests.sh" in text,
            f"{workflow.relative_to(ROOT)} invokes the single fixture runner",
        )
        check(
            "for t in test_" not in text and "Tools/tests/test_" not in text,
            f"{workflow.relative_to(ROOT)} has no hardcoded fixture suite loop",
        )

    docs = {
        "README.md": ROOT / "README.md",
        "README.en.md": ROOT / "README.en.md",
        "CONTRIBUTING.md": ROOT / "CONTRIBUTING.md",
        "CONTRIBUTING.en.md": ROOT / "CONTRIBUTING.en.md",
        "docs/RELEASE_PROCEDURE.md": ROOT / "docs/RELEASE_PROCEDURE.md",
    }
    required_doc_commands = [
        "bash Tools/run-fixture-tests.sh",
        "python3 Tools/verify-sync-guards.py --repo-root .",
        "python3 Tools/check-ffi-contract.py --repo-root .",
        "python3 Tools/test-inventory.py --check-docs",
        "python3 Tools/test-surface-inventory.py --repo-root .",
    ]
    for rel, path in docs.items():
        text = path.read_text(encoding="utf-8")
        for command in required_doc_commands:
            check(command in text, f"{rel} documents local test command {command!r}")

    parity_failures = _runner_parity_failures(ROOT)
    check(
        parity_failures == [],
        f"runner/doc/CI parity wiring has no drift ({parity_failures})",
    )


def test_runner_doc_ci_parity_negative_fixtures() -> None:
    runner_text = FIXTURE_RUNNER.read_text(encoding="utf-8")
    _expect_runner_failure(
        "runner missing check-ffi-contract",
        {
            "Tools/run-fixture-tests.sh": runner_text.replace(
                "check-ffi-contract", "other-contract"
            )
        },
        expect=["Tools/run-fixture-tests.sh", "check-ffi-contract"],
    )
    _expect_runner_failure(
        "runner missing test-inventory --check-docs",
        {
            "Tools/run-fixture-tests.sh": runner_text.replace(
                "--check-docs", "--no-docs"
            )
        },
        expect=["Tools/run-fixture-tests.sh", "--check-docs"],
    )
    _expect_runner_failure(
        "runner missing test-surface-inventory",
        {
            "Tools/run-fixture-tests.sh": runner_text.replace(
                "test-surface-inventory", "other-surface-inventory"
            )
        },
        expect=["Tools/run-fixture-tests.sh", "test-surface-inventory.py"],
    )
    _expect_runner_failure(
        "runner hardcodes a fixture suite allowlist",
        {
            "Tools/run-fixture-tests.sh": runner_text
            + "\n# Tools/tests/test_release_docs.py\n"
        },
        expect=["Tools/run-fixture-tests.sh", "hardcoded", "test_release_docs.py"],
    )
    restrictive_runner = runner_text.replace(
        "\\( -name 'test_*.py' -o -name 'test_*.sh' \\)",
        "\\( -name 'test_release_docs.py' \\)",
    )
    if restrictive_runner == runner_text:
        raise AssertionError("fixture setup: runner discovery line not found")
    _expect_runner_failure(
        "unlisted fixture file not discovered by runner",
        {
            "Tools/run-fixture-tests.sh": restrictive_runner,
            "Tools/tests/test_extra_fixture.py": "#!/usr/bin/env python3\n",
        },
        expect=[
            "Tools/run-fixture-tests.sh",
            "Tools/tests/test_extra_fixture.py",
            "not discovered/executed",
        ],
    )
    _expect_runner_failure(
        "README missing documented runner command",
        {
            "README.en.md": (ROOT / "README.en.md")
            .read_text(encoding="utf-8")
            .replace("bash Tools/run-fixture-tests.sh", "bash Tools/other.sh")
        },
        expect=["README.en.md", "bash Tools/run-fixture-tests.sh"],
    )
    _expect_runner_failure(
        "RELEASE_PROCEDURE missing documented surface inventory command",
        {
            "docs/RELEASE_PROCEDURE.md": (ROOT / "docs" / "RELEASE_PROCEDURE.md")
            .read_text(encoding="utf-8")
            .replace(
                "python3 Tools/test-surface-inventory.py --repo-root .",
                "python3 Tools/other-inventory.py --repo-root .",
            )
        },
        expect=[
            "docs/RELEASE_PROCEDURE.md",
            "python3 Tools/test-surface-inventory.py --repo-root .",
        ],
    )
    generic_rel = ".github/workflows/ci-release.yml"
    _expect_runner_failure(
        "CI workflow missing fixture runner invocation",
        {
            generic_rel: (ROOT / generic_rel)
            .read_text(encoding="utf-8")
            .replace(
                "run: bash Tools/run-fixture-tests.sh",
                "run: python3 Tools/verify-sync-guards.py --repo-root .",
            )
        },
        expect=[generic_rel, "bash Tools/run-fixture-tests.sh"],
    )


def _scan_assertion_hygiene(root: Path) -> list[str]:
    patterns = [
        ("always-true-expect", re.compile(r"expect\s*\(\s*" + "true" + r"\s*,")),
        ("always-true-xctest-assert", re.compile(r"XCTAssertTrue\s*\(\s*" + "true" + r"\s*\)")),
        ("python-assert-true", re.compile(r"^\s*assert\s+" + "True" + r"\b")),
        ("python-if-true", re.compile(r"\bif\s+" + "true" + r"\s*:")),
    ]
    violations: list[str] = []
    scan_dirs = [root / "MacOS" / "Tests", root / "Tools" / "tests"]
    for base in scan_dirs:
        if not base.is_dir():
            continue
        for path in sorted(base.iterdir()):
            if not path.is_file() or path.suffix not in (".swift", ".py", ".sh"):
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for lineno, line in enumerate(lines, 1):
                stripped = line.strip()
                if stripped.startswith(("//", "/*", "*", "#")):
                    continue
                for label, pattern in patterns:
                    if pattern.search(line):
                        violations.append(f"{path.relative_to(root).as_posix()}:{lineno}:{label}")
    return violations


def test_assertion_hygiene() -> None:
    violations = _scan_assertion_hygiene(ROOT)
    check(
        violations == [],
        f"test sources have no always-true/no-op assertions ({violations})",
    )
    with tempfile.TemporaryDirectory(prefix="kk-assertion-hygiene-") as tmp_text:
        tmp = Path(tmp_text)
        (tmp / "MacOS" / "Tests").mkdir(parents=True)
        (tmp / "Tools" / "tests").mkdir(parents=True)
        (tmp / "MacOS" / "Tests" / "Bad.swift").write_text(
            "func f() {\n"
            '    expect(' + 'true, "bad")\n'
            "    XCTAssertTrue(" + "true)\n"
            "}\n",
            encoding="utf-8",
        )
        (tmp / "Tools" / "tests" / "bad.py").write_text(
            "def test_bad():\n"
            "    assert " + "True\n"
            "    if " + "true" + ":\n"
            "        pass\n",
            encoding="utf-8",
        )
        found = _scan_assertion_hygiene(tmp)
        check(
            len(found) == 4
            and any(entry.startswith("MacOS/Tests/Bad.swift:2:") for entry in found)
            and any(entry.startswith("MacOS/Tests/Bad.swift:3:") for entry in found)
            and any(entry.startswith("Tools/tests/bad.py:2:") for entry in found)
            and any(entry.startswith("Tools/tests/bad.py:3:") for entry in found),
            f"assertion hygiene checker flags each fixture pattern with file:line ({found})",
        )


def main() -> int:
    tests = [
        test_fast_command_and_exit_codes,
        test_timeout_diagnostic,
        test_child_and_grandchild_terminated,
        test_interrupt_terminates_child_process_group,
        test_immediate_child_signal_after_launch_is_cleaned_up,
        test_timeout_precedence_and_validation,
        test_paths_with_spaces_cjk_emoji,
        test_static_script_wiring,
        test_fixture_runner_error_paths,
        test_fixture_runner_isolation_contract,
        test_concurrent_run_isolation_simulation,
        test_swift_test_isolation_static_audit,
        test_timeout_wrapper_unique_tmpdir_concurrency,
        test_inventory_parser_fixtures,
        test_inventory_docs_check_fixtures,
        test_surface_inventory_fixtures,
        test_runner_wiring_and_docs_static,
        test_runner_doc_ci_parity_negative_fixtures,
        test_assertion_hygiene,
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
