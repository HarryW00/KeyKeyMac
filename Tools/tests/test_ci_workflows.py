#!/usr/bin/env python3
"""Static checks for GitHub Actions workflows and sanitizer runner inputs."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RELEASE_WF = ROOT / ".github/workflows/ci-release.yml"
FORK_WF = ROOT / ".github/workflows/ci-release-fork.yml"
SANITIZERS_WF = ROOT / ".github/workflows/ci-sanitizers.yml"
TOOLCHAINS_ENV = ROOT / "Tools/ci-toolchains.env"
RUN_SANITIZER = ROOT / "Tools/run-sanitizer-tests.sh"

FAILURES: list[str] = []


def text_of(path: Path) -> str:
    if not path.is_file():
        FAILURES.append(f"missing file: {path.relative_to(ROOT)}")
        return ""
    return path.read_text(encoding="utf-8")


def require(haystack: str, needle: str, label: str) -> None:
    if needle not in haystack:
        FAILURES.append(f"{label}: missing {needle!r}")


def forbid(haystack: str, needle: str, label: str) -> None:
    if needle in haystack:
        FAILURES.append(f"{label}: forbidden {needle!r}")


def test_release_workflow() -> None:
    text = text_of(RELEASE_WF)
    label = "ci-release.yml"
    for needle in [
        "runs-on: macos-15",
        "swift build",
        "BuildDatabase.py",
        "--from-source-only",
        "asan-c-abi",
        "./Tools/run-sanitizer-tests.sh asan",
        "privacy-license-audit",
        "--source-only",
        "--upstream-mode",
        "publish-release",
        "--notes-file",
        "render-release-notes.py",
        "vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW",
        "dist/SIGNING_MODE",
        "permissions:\n  contents: read",
        "test_config_version",
        "test_audit_privacy_license",
        "test_render_notes",
        "test_release_docs",
        "test_ci_workflows",
        "test_sync_guards",
        "test_release_pipeline.sh",
        "verify-sync-guards.py",
        "allow_signing_mode_change",
        "ALLOW_SIGNING_MODE_CHANGE",
        "Refusing --clobber replacement",
        "timeout-minutes:",
    ]:
        require(text, needle, label)

    needs_line = next(
        (line for line in text.splitlines() if "needs:" in line and "build-and-test" in line),
        "",
    )
    if not needs_line:
        FAILURES.append(f"{label}: missing publish-release needs line")
    for job in ["build-and-test", "asan-c-abi", "privacy-license-audit"]:
        require(needs_line, job, f"{label} publish needs")

    for needle in [
        "--generate-notes",
        "secrets.APPLE_",
        "HarryW00",
        "ci-release-fork",
        "KEYKEY_FORK_RELEASE",
        "APPLE_NOTARY_PASSWORD",
        "APPLE_DEV_ID_APP_CERT_P12_BASE64",
        "continue-on-error",
        "macos-latest",
    ]:
        forbid(text, needle, label)


def test_fork_workflow() -> None:
    text = text_of(FORK_WF)
    label = "ci-release-fork.yml"
    for needle in [
        "APPLE_DEV_ID_APP_CERT_P12_BASE64",
        "APPLE_DEV_ID_APP_CERT_PASSWORD",
        "APPLE_DEV_ID_INSTALLER_CERT_P12_BASE64",
        "APPLE_DEV_ID_INSTALLER_CERT_PASSWORD",
        "APPLE_NOTARY_APPLE_ID",
        "APPLE_NOTARY_TEAM_ID",
        "APPLE_NOTARY_PASSWORD",
        "security create-keychain",
        "security list-keychains -d user -s",
        "security import",
        "security set-key-partition-list",
        "notarytool store-credentials",
        "security delete-keychain",
        "if: always()",
        "macos-15",
        "dist/SIGNING_MODE",
        "shasum -a 256 -c SHA256SUMS.txt",
        "inputs.tag || github.ref",
        "test_sync_guards",
        "test_release_pipeline.sh",
        "verify-sync-guards.py",
        "allow_signing_mode_change",
        "ALLOW_SIGNING_MODE_CHANGE",
        "Refusing --clobber replacement",
        "persist-credentials: false",
        "timeout-minutes:",
        "concurrency:",
        "render-release-notes.py",
        "--notes-file",
    ]:
        require(text, needle, label)
    # Secrets must be scoped to the keychain-preparation step, never job-level env.
    forbid(text, "\n    env:\n      APPLE_DEV_ID_APP_CERT_P12_BASE64", label)
    for needle in ["--generate-notes", "continue-on-error", "macos-latest"]:
        forbid(text, needle, label)


def test_sanitizer_workflow() -> None:
    text = text_of(SANITIZERS_WF)
    label = "ci-sanitizers.yml"
    for needle in [
        "schedule",
        "workflow_dispatch",
        "macos-15",
        "./Tools/run-sanitizer-tests.sh tsan",
        "./Tools/run-sanitizer-tests.sh swift",
        "timeout-minutes: 90",
    ]:
        require(text, needle, label)
    for needle in ["secrets.", "continue-on-error", "macos-latest"]:
        forbid(text, needle, label)


def test_toolchain_env() -> None:
    text = text_of(TOOLCHAINS_ENV)
    label = "Tools/ci-toolchains.env"
    require(text, 'RUST_NIGHTLY="nightly-2026-12-30"', label)
    require(text, 'RUST_NIGHTLY_VERIFIED_VERSION="1.103.0-nightly"', label)
    require(text, 'SANITIZER_RUNNER_LABEL="macos-15"', label)
    for needle in ["HarryW00", "ci-release-fork", "KEYKEY_FORK_RELEASE"]:
        forbid(text, needle, label)


def test_sanitizer_script() -> None:
    text = text_of(RUN_SANITIZER)
    label = "Tools/run-sanitizer-tests.sh"
    for needle in [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "-Zsanitizer=address",
        "-Zsanitizer=thread",
        "-Zbuild-std",
        "Tools/run-c-abi-tests.sh\" --asan",
        "rustup component add rust-src",
        "timeout=120",
    ]:
        require(text, needle, label)
    for needle in ["ASAN_OPTIONS=detect_leaks=1", "HarryW00", "ci-release-fork", "KEYKEY_FORK_RELEASE"]:
        forbid(text, needle, label)


def main() -> int:
    test_release_workflow()
    test_fork_workflow()
    test_sanitizer_workflow()
    test_toolchain_env()
    test_sanitizer_script()
    if FAILURES:
        for failure in FAILURES:
            print(f"[FAIL] {failure}", file=sys.stderr)
        return 1
    print("[PASS] CI workflows static checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
