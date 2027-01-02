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
        and "cleanupStaleStagingDirectories(baseDir: URL? = nil)" in checker_text
        and "isSymbolicLink" in checker_text,
        "UpdateChecker resolves env-scoped staging base with symlink-safe direct-child cleanup",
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


def main() -> int:
    tests = [
        test_fast_command_and_exit_codes,
        test_timeout_diagnostic,
        test_child_and_grandchild_terminated,
        test_timeout_precedence_and_validation,
        test_paths_with_spaces_cjk_emoji,
        test_static_script_wiring,
        test_fixture_runner_error_paths,
        test_fixture_runner_isolation_contract,
        test_concurrent_run_isolation_simulation,
        test_swift_test_isolation_static_audit,
        test_timeout_wrapper_unique_tmpdir_concurrency,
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
