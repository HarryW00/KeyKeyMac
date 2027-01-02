#!/usr/bin/env python3
"""Post-sync verifier for KeyKeyMac sync guards and shared-engine invariants.

Read-only counterpart to `Tools/sync-guards.py`: run after a KeyKeyWin sync to
confirm required fork artifacts exist, every guarded fork fix is present, the
existing macOS-specific guards are intact, FFI exports match the C header, and
`Tools/sync-from-keykeywin.sh` still wires the guard apply/verify hooks plus the
`ReleaseNotes.md` version sync entry.

Exits nonzero with `[FAIL]` lines naming the file/invariant; on success prints
`[PASS] Sync guards verified (N checks)`.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

REQUIRED_FORK_FILES = (
    "EngineRust/tests/ffi_abi_smoke.rs",
    "EngineRust/tests/text_boundary_unicode.rs",
    "Tools/tests/kk_abi_smoke.c",
    "Tools/tests/kk_abi_property.c",
    "Tools/check-ffi-contract.py",
    "docs/FFI_CONTRACT.md",
    "Tools/run-c-abi-tests.sh",
    "Tools/audit-privacy-license.py",
    "Tools/sync-guards.py",
    "Tools/verify-sync-guards.py",
)

REQUIRED_SYNC_SCRIPT_MODULE_GUARDS = (
    "lib.rs",
    "klm.rs",
    "engine.rs",
    "user_db.rs",
)


def read_text(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def nonempty_file(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def load_sync_guards():
    script = Path(__file__).resolve().with_name("sync-guards.py")
    if not script.is_file():
        raise FileNotFoundError(f"missing guard definitions: {script}")
    spec = importlib.util.spec_from_file_location("keykeymac_sync_guards", script)
    if spec is None or spec.loader is None:
        raise ImportError(f"unable to load guard definitions: {script}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    # Avoid leaving Tools/__pycache__ behind in the synced working tree.
    previous_dont_write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous_dont_write_bytecode
    return module


def verify(repo_root: Path) -> int:
    failures: list[str] = []
    checks = 0

    def record(ok: bool, message: str) -> bool:
        nonlocal checks
        checks += 1
        if not ok:
            failures.append(message)
        return ok

    # 1. Required fork test/script artifacts.
    for rel in REQUIRED_FORK_FILES:
        record(
            nonempty_file(repo_root / rel),
            f"[FAIL] missing or empty required fork artifact: {rel}",
        )

    # 2. Existing macOS-specific invariants that must survive a sync.
    lib_text = read_text(repo_root / "EngineRust/src/lib.rs")
    record(
        lib_text is not None and "#[cfg(windows)]\npub mod win_ffi;" in lib_text,
        "[FAIL] EngineRust/src/lib.rs: missing '#[cfg(windows)] pub mod win_ffi;'",
    )
    record(
        lib_text is not None
        and '#[cfg(target_os = "macos")]' in lib_text
        and "pub mod macos_ffi;" in lib_text,
        "[FAIL] EngineRust/src/lib.rs: missing macOS macos_ffi module cfg",
    )
    record(
        lib_text is not None and "pub use macos_ffi as win_ffi;" in lib_text,
        "[FAIL] EngineRust/src/lib.rs: missing 'pub use macos_ffi as win_ffi;'",
    )

    klm_text = read_text(repo_root / "EngineRust/src/klm.rs")
    record(
        klm_text is not None and "ERROR_SHARING_VIOLATION" in klm_text,
        "[FAIL] EngineRust/src/klm.rs: missing Windows ERROR_SHARING_VIOLATION guard",
    )
    if klm_text is not None and "ERROR_SHARING_VIOLATION" in klm_text:
        after_violation = klm_text.split("ERROR_SHARING_VIOLATION", 1)[1][:300]
        record(
            "#[cfg(windows)]" in after_violation,
            "[FAIL] EngineRust/src/klm.rs: ERROR_SHARING_VIOLATION guard is not #[cfg(windows)]-gated",
        )
    else:
        record(False, "[FAIL] EngineRust/src/klm.rs: ERROR_SHARING_VIOLATION guard missing")
    record(
        klm_text is not None and "is_char_boundary" in klm_text,
        "[FAIL] EngineRust/src/klm.rs: missing StringArenaBuilder is_char_boundary guard",
    )

    engine_text = read_text(repo_root / "EngineRust/src/engine.rs")
    record(
        engine_text is not None and "app.candidate_font_size = sz.clamp(11, 32);" in engine_text,
        "[FAIL] EngineRust/src/engine.rs: missing CandidateListFontSize clamp(11, 32) guard",
    )
    record(
        engine_text is not None
        and 'root.get_str("KeyboardFormShouldFollowCursor").is_some()' in engine_text
        and 'root.get_bool("ShouldKeyboardFollowCursor", true)' in engine_text,
        "[FAIL] EngineRust/src/engine.rs: missing canonical KeyboardFormShouldFollowCursor handling",
    )

    user_db_text = read_text(repo_root / "EngineRust/src/user_db.rs")
    record(
        user_db_text is not None
        and "fn is_checkpointed_for_immutable_read(&self) -> bool" in user_db_text,
        "[FAIL] EngineRust/src/user_db.rs: missing is_checkpointed_for_immutable_read guard",
    )
    record(
        user_db_text is not None and "last_verified_storage" in user_db_text,
        "[FAIL] EngineRust/src/user_db.rs: missing last_verified_storage guard",
    )

    record(
        nonempty_file(repo_root / "EngineRust/src/macos_ffi.rs"),
        "[FAIL] EngineRust/src/macos_ffi.rs missing or empty",
    )

    # 3. Shared guard definitions from Tools/sync-guards.py (fork boundary fixes +
    #    verify-only invariants such as macos_ffi path-prefix checks).
    try:
        sync_guards = load_sync_guards()
    except Exception as exc:  # noqa: BLE001 - surface any load failure as a check failure
        record(False, f"[FAIL] unable to load Tools/sync-guards.py guard definitions: {exc}")
    else:
        guard_texts: dict[str, str | None] = {}
        reported_missing: set[str] = set()
        for guard in sync_guards.GUARDS:
            if guard.file not in guard_texts:
                raw_text = read_text(repo_root / guard.file)
                guard_texts[guard.file] = (
                    raw_text.replace("\r\n", "\n") if raw_text is not None else None
                )
            text = guard_texts[guard.file]
            if text is None:
                if guard.file not in reported_missing:
                    reported_missing.add(guard.file)
                    record(False, f"[FAIL] missing file required by sync guards: {guard.file}")
                continue
            for pattern in guard.checks:
                record(
                    pattern in text,
                    f"[FAIL] {guard.file}: missing guard pattern for '{guard.name}': {pattern!r}",
                )

    # 4. C ABI header parity: every exported extern "C" fn must exist in the header.
    ffi_text = read_text(repo_root / "EngineRust/src/ffi.rs")
    header_text = read_text(repo_root / "include/keykey_engine_ffi.h")
    record(header_text is not None, "[FAIL] include/keykey_engine_ffi.h missing")
    exports = sorted(set(re.findall(r'extern "C" fn ([A-Za-z0-9_]+)', ffi_text or "")))
    record(
        len(exports) > 0,
        '[FAIL] EngineRust/src/ffi.rs: no extern "C" fn exports found',
    )
    for name in exports:
        present = header_text is not None and re.search(rf"\b{re.escape(name)}\b", header_text) is not None
        record(
            present,
            f'[FAIL] include/keykey_engine_ffi.h: missing extern "C" symbol \'{name}\'',
        )

    # 5. Sync script wiring invariants.
    sync_script_path = repo_root / "Tools/sync-from-keykeywin.sh"
    sync_script = read_text(sync_script_path)
    record(sync_script is not None, "[FAIL] Tools/sync-from-keykeywin.sh missing")
    if sync_script is not None:
        record(
            "Tools/sync-guards.py" in sync_script,
            "[FAIL] Tools/sync-from-keykeywin.sh: missing Tools/sync-guards.py invocation",
        )
        record(
            "Tools/verify-sync-guards.py" in sync_script,
            "[FAIL] Tools/sync-from-keykeywin.sh: missing Tools/verify-sync-guards.py invocation",
        )
        record(
            "include/keykey_engine_ffi.h" in sync_script,
            "[FAIL] Tools/sync-from-keykeywin.sh: missing extern \"C\" FFI header parity check",
        )
        record(
            "git status --porcelain" in sync_script,
            "[FAIL] Tools/sync-from-keykeywin.sh: missing dirty-tree protection",
        )
        record(
            "MACOS_FFI_PATH" in sync_script and "macos_ffi.rs" in sync_script,
            "[FAIL] Tools/sync-from-keykeywin.sh: missing macos_ffi.rs preservation guard",
        )
        for module in REQUIRED_SYNC_SCRIPT_MODULE_GUARDS:
            record(
                f'"EngineRust" / "src" / "{module}"' in sync_script,
                "[FAIL] Tools/sync-from-keykeywin.sh: missing existing guard for "
                f"EngineRust/src/{module}",
            )
        version_block = re.search(r"version_files\s*=\s*\[(.*?)\]", sync_script, re.S)
        record(
            version_block is not None and '"ReleaseNotes.md"' in version_block.group(1),
            "[FAIL] Tools/sync-from-keykeywin.sh: version_files must include \"ReleaseNotes.md\"",
        )
        bash = shutil.which("bash")
        if bash:
            result = subprocess.run(
                [bash, "-n", str(sync_script_path)],
                capture_output=True,
                text=True,
            )
            record(
                result.returncode == 0,
                "[FAIL] Tools/sync-from-keykeywin.sh: bash -n failed: "
                + result.stderr.strip(),
            )

    if failures:
        for message in failures:
            print(message, file=sys.stderr)
        print(
            f"[FAIL] Sync guards verification failed ({len(failures)} of {checks} checks)",
            file=sys.stderr,
        )
        return 1
    print(f"[PASS] Sync guards verified ({checks} checks)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify KeyKeyMac sync guards, shared-engine invariants, FFI header "
            "parity, and sync script wiring after a KeyKeyWin sync."
        )
    )
    parser.add_argument(
        "--repo-root",
        default=".",
        help="Repository root containing EngineRust/ and Tools/ (default: cwd)",
    )
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    if not repo_root.is_dir():
        print(f"[ERROR] Repository root not found: {repo_root}", file=sys.stderr)
        return 1
    return verify(repo_root)


if __name__ == "__main__":
    raise SystemExit(main())
