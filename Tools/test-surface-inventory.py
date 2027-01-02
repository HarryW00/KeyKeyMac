#!/usr/bin/env python3
"""Surface coverage inventory and validator for KeyKeyMac.

Enumerates shipped/compiled Swift sources, repository tools, release scripts,
fixture tests/harnesses, packaging scripts, and engine integration tests, then
compares the discovered surface set with ``Tools/test-surface-map.json``.

Every surface must be mapped to:
- ``automated``: a non-empty list of existing/wired covering suites or build/CI
  steps, or
- ``manual-only``: explicit ``rationale`` + reproducible ``command`` (plus an
  optional deterministic ``smoke`` command, required for ScreenshotGen.swift).

Required build/updater/installer/privacy/ABI contracts may not be manual-only.
With ``--check-smoke`` the manifest's bounded smoke commands are executed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REQUIRED_CONTRACT_EXACT = {
    "Tools/build-macos.sh",
    "Tools/run-c-abi-tests.sh",
    "Tools/run-sanitizer-tests.sh",
    "Tools/run-fixture-tests.sh",
    "Tools/run-with-timeout.py",
    "Tools/audit-privacy-license.py",
    "Tools/check-ffi-contract.py",
    "Tools/verify-sync-guards.py",
    "Tools/sync-guards.py",
    "Tools/sync-from-keykeywin.sh",
    "Tools/check-version-consistency.py",
    "Tools/generate-release-config.py",
    "Tools/ci-attestation-support.py",
    "Tools/test-inventory.py",
    "Tools/test-surface-inventory.py",
    "Packaging/macOS/scripts/postinstall",
    "Packaging/macOS/scripts/preinstall",
    "Packaging/macOS/Uninstall KeyKeyMac.command",
    "EngineRust/tests/ffi_abi_smoke.rs",
    "EngineRust/tests/text_boundary_unicode.rs",
    "Tools/tests/kk_abi_smoke.c",
    "Tools/tests/kk_abi_property.c",
}
REQUIRED_CONTRACT_PREFIXES = (
    "Packaging/macOS/scripts/",
    "Tools/tests/",
    "Tools/release/",
    "EngineRust/tests/",
)
REQUIRED_CONTRACT_TOKENS = (
    "UpdateChecker",
    "UpdateCoordinator",
    "UpdateModels",
    "UpdateStrings",
    "UpdateAuthenticity",
    "KeyKeyBundleValidation",
    "UserDataPermissions",
    "KeyKeyPlatformGuards",
)


def discover_surfaces(repo_root: Path) -> set[str]:
    surfaces: set[str] = set()

    def add_glob(directory: str, pattern: str, *, recursive: bool = False) -> None:
        base = repo_root / directory
        if not base.is_dir():
            return
        iterator = base.rglob(pattern) if recursive else base.glob(pattern)
        for path in iterator:
            if path.is_file() and "__pycache__" not in path.parts:
                surfaces.add(path.relative_to(repo_root).as_posix())

    for swift_dir in ("MacOS/IME", "MacOS/Preferences", "MacOS/Shared"):
        add_glob(swift_dir, "*.swift")
    for tool_pattern in ("*.py", "*.sh", "*.swift"):
        add_glob("Tools", tool_pattern)
    add_glob("Tools/release", "*")
    add_glob("Tools/tests", "*")
    add_glob("Packaging/macOS/scripts", "*")
    uninstall = repo_root / "Packaging" / "macOS" / "Uninstall KeyKeyMac.command"
    if uninstall.is_file():
        surfaces.add(uninstall.relative_to(repo_root).as_posix())
    add_glob("EngineRust/tests", "*")
    return surfaces


def is_required_contract(rel: str) -> bool:
    if rel in REQUIRED_CONTRACT_EXACT:
        return True
    if rel.startswith(REQUIRED_CONTRACT_PREFIXES):
        return True
    if rel.startswith("MacOS/Preferences/Update"):
        return True
    name = Path(rel).name
    if name.startswith("Update") or name.endswith("UpdateChecker.swift"):
        return True
    return any(token in rel for token in REQUIRED_CONTRACT_TOKENS)


def _wiring_corpus(repo_root: Path, exclude: Path) -> str:
    parts: list[str] = []
    workflow_dir = repo_root / ".github" / "workflows"
    candidates: list[Path] = []
    if workflow_dir.is_dir():
        candidates.extend(sorted(workflow_dir.glob("*.yml")))
        candidates.extend(sorted(workflow_dir.glob("*.yaml")))
    for rel in (
        "Tools/build-macos.sh",
        "Tools/run-fixture-tests.sh",
        "Tools/run-c-abi-tests.sh",
        "Tools/run-sanitizer-tests.sh",
    ):
        path = repo_root / rel
        if path.is_file():
            candidates.append(path)
    for dir_name in ("Tools/tests", "Tools/release"):
        base = repo_root / dir_name
        if base.is_dir():
            candidates.extend(
                sorted(
                    p
                    for p in base.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts
                )
            )
    for path in candidates:
        try:
            if path.resolve() == exclude.resolve():
                continue
        except OSError:
            continue
        try:
            parts.append(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
    return "\n".join(parts)


def _validate_suite(repo_root: Path, surface_rel: str, suite: object, corpus_cache: dict[Path, str]) -> list[str]:
    errors: list[str] = []
    if not isinstance(suite, str) or not suite.strip():
        return [f"{surface_rel}: automated suite entry must be a non-empty string"]
    suite = suite.strip()
    if suite.startswith("/") or ".." in Path(suite).parts:
        return [f"{surface_rel}: suite reference must be a repo-relative path: {suite!r}"]
    suite_path = repo_root / suite
    if not suite_path.is_file():
        return [f"{surface_rel}: automated suite does not exist: {suite}"]
    if suite == surface_rel:
        return [f"{surface_rel}: automated suite must not reference the surface itself"]

    runner_path = repo_root / "Tools" / "run-fixture-tests.sh"
    runner_text = runner_path.read_text(encoding="utf-8") if runner_path.is_file() else ""
    build_path = repo_root / "Tools" / "build-macos.sh"
    build_text = build_path.read_text(encoding="utf-8") if build_path.is_file() else ""

    name = Path(suite).name
    if suite.startswith("Tools/tests/test_") and suite.endswith((".py", ".sh")):
        pattern = "-name 'test_*.py'" if suite.endswith(".py") else "-name 'test_*.sh'"
        if pattern not in runner_text:
            errors.append(
                f"{surface_rel}: covering suite {suite} is not auto-discovered by Tools/run-fixture-tests.sh ({pattern})"
            )
        return errors
    if suite.startswith("MacOS/Tests/KeyKey") and suite.endswith("Tests.swift"):
        if name in ("KeyKeyMacTests.swift", "KeyKeyUpdaterTests.swift"):
            if name not in build_text:
                errors.append(f"{surface_rel}: covering suite {suite} is not compiled by Tools/build-macos.sh")
        elif name.startswith("KeyKeyM2") and name.endswith("Tests.swift"):
            if "KeyKeyM2*Tests.swift" not in build_text:
                errors.append(
                    f"{surface_rel}: M2 covering suite {suite} is not discovered by Tools/build-macos.sh"
                )
        elif name not in build_text:
            errors.append(f"{surface_rel}: covering suite {suite} is not compiled by Tools/build-macos.sh")
        return errors
    if suite.startswith("EngineRust/tests/") and suite.endswith(".rs"):
        if "EngineRust/Cargo.toml" not in build_text:
            errors.append(f"{surface_rel}: covering suite {suite} is not run by Tools/build-macos.sh cargo test")
        return errors
    if suite.startswith(".github/workflows/") and suite.endswith((".yml", ".yaml")):
        if not suite_path.read_text(encoding="utf-8").strip():
            errors.append(f"{surface_rel}: covering workflow {suite} is empty")
        return errors
    # Generic step/script/test reference: its basename must appear in the
    # wiring corpus (build/runner/CI/other tests/scripts), excluding itself.
    cache_key = suite_path
    if cache_key not in corpus_cache:
        corpus_cache[cache_key] = _wiring_corpus(repo_root, suite_path)
    if name not in corpus_cache[cache_key]:
        errors.append(
            f"{surface_rel}: covering step/suite {suite} is not referenced by build, runner, CI, or other tests"
        )
    return errors


def validate_map(repo_root: Path, map_path: Path) -> tuple[list[str], dict]:
    errors: list[str] = []
    surfaces = discover_surfaces(repo_root)
    if not map_path.is_file():
        return [f"{map_path}: surface map file is missing"], {}
    try:
        data = json.loads(map_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{map_path}: invalid JSON: {exc}"], {}
    if not isinstance(data, dict):
        return [f"{map_path}: surface map must be a JSON object mapping paths to entries"], {}

    map_keys = set(data.keys())
    for missing in sorted(surfaces - map_keys):
        errors.append(f"unlisted surface: {missing} (not present in {map_path.name})")
    for key in sorted(map_keys):
        if not isinstance(key, str) or not key:
            errors.append(f"{map_path}: invalid surface key {key!r}")
            continue
        if key.startswith("/") or ".." in Path(key).parts:
            errors.append(f"{key}: map key must be a repo-relative path")
            continue
        if not (repo_root / key).is_file():
            errors.append(f"{key}: map path does not exist")
            continue
        if key not in surfaces:
            errors.append(f"{key}: map entry is not an enumerated surface")

    corpus_cache: dict[Path, str] = {}
    for key in sorted(k for k in map_keys if isinstance(k, str)):
        entry = data[key]
        if not isinstance(entry, dict):
            errors.append(f"{key}: map entry must be a JSON object")
            continue
        entry_type = entry.get("type")
        if entry_type == "automated":
            suites = entry.get("suites")
            if not isinstance(suites, list) or not suites:
                errors.append(f"{key}: automated entry requires a non-empty 'suites' list")
                continue
            for suite in suites:
                errors.extend(_validate_suite(repo_root, key, suite, corpus_cache))
        elif entry_type == "manual-only":
            rationale = entry.get("rationale")
            command = entry.get("command")
            if not isinstance(rationale, str) or not rationale.strip():
                errors.append(f"{key}: manual-only entry requires a non-empty 'rationale'")
            if not isinstance(command, str) or not command.strip():
                errors.append(f"{key}: manual-only entry requires a non-empty reproducible 'command'")
            if "smoke" in entry and (not isinstance(entry["smoke"], str) or not entry["smoke"].strip()):
                errors.append(f"{key}: manual-only 'smoke' must be a non-empty command string when present")
            if is_required_contract(key):
                errors.append(f"{key}: required contract surface cannot be manual-only")
            if key == "Tools/ScreenshotGen.swift" and not entry.get("smoke"):
                errors.append(f"{key}: manual-only visual generator requires a deterministic 'smoke' command")
        else:
            errors.append(f"{key}: unknown or missing entry type {entry_type!r} (expected automated or manual-only)")
    return errors, data


def run_smoke_checks(repo_root: Path, data: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    passed: list[str] = []
    env = dict(os.environ)
    for key in ("KEYKEY_USER_DIR", "KEYKEY_DATA_DIR", "KEYKEY_UPDATE_STAGING_ROOT"):
        env.pop(key, None)
    for rel in sorted(data):
        entry = data[rel]
        if not isinstance(entry, dict) or entry.get("type") != "manual-only":
            continue
        smoke = entry.get("smoke")
        if not smoke:
            continue
        try:
            result = subprocess.run(
                ["bash", "-c", smoke],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=180,
                env=env,
            )
        except subprocess.TimeoutExpired:
            errors.append(f"{rel}: manual-only smoke timed out after 180s: {smoke}")
            continue
        except OSError as exc:
            errors.append(f"{rel}: manual-only smoke could not execute: {exc}")
            continue
        if result.returncode != 0:
            tail = (result.stderr or result.stdout or "").strip().splitlines()[-8:]
            errors.append(
                f"{rel}: manual-only smoke failed (rc={result.returncode}): {smoke}: {' | '.join(tail)}"
            )
        else:
            passed.append(rel)
    return errors, passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate surface coverage inventory map.")
    parser.add_argument("--repo-root", default=".", help="Repository root (default: .)")
    parser.add_argument("--map", default=None, help="Path to test-surface-map.json")
    parser.add_argument(
        "--check-smoke",
        action="store_true",
        help="Execute deterministic smoke commands declared for manual-only surfaces",
    )
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    if not repo_root.is_dir():
        print(f"[FAIL] repository root does not exist: {repo_root}", file=sys.stderr)
        return 2
    map_path = Path(args.map).resolve() if args.map else repo_root / "Tools" / "test-surface-map.json"
    errors, data = validate_map(repo_root, map_path)
    passed_smoke: list[str] = []
    if args.check_smoke and not errors:
        smoke_errors, passed_smoke = run_smoke_checks(repo_root, data)
        errors.extend(smoke_errors)
    for error in errors:
        print(f"[FAIL] {error}", file=sys.stderr)
    if errors:
        return 1
    surfaces = discover_surfaces(repo_root)
    automated = sum(
        1 for entry in data.values() if isinstance(entry, dict) and entry.get("type") == "automated"
    )
    manual = sum(
        1 for entry in data.values() if isinstance(entry, dict) and entry.get("type") == "manual-only"
    )
    extra = ""
    if args.check_smoke:
        extra = f"; smoke checks passed: {', '.join(passed_smoke) if passed_smoke else 'none'}"
    print(
        f"[PASS] Surface inventory verified ({len(surfaces)} surfaces: "
        f"{automated} automated, {manual} manual-only{extra})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
