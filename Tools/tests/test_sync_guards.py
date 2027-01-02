#!/usr/bin/env python3
"""Fixture tests for Tools/sync-guards.py, Tools/verify-sync-guards.py, and wiring.

Builds minimal fake repository trees under temporary directories (no real
upstream network, no fork-specific names) and exercises:
- idempotent guard application on already-guarded and pre-fix upstream trees,
- fail-closed [ACTION REQUIRED] behavior on unrecognized upstream drift,
- required fork artifact checks,
- FFI header/export parity checks,
- sync script wiring invariants (apply/verify hooks, version_files, guards).
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
SYNC_GUARDS = TOOLS_DIR / "sync-guards.py"
VERIFY_GUARDS = TOOLS_DIR / "verify-sync-guards.py"
REAL_SYNC_SCRIPT = TOOLS_DIR / "sync-from-keykeywin.sh"

REQUIRED_ARTIFACTS = (
    "EngineRust/tests/ffi_abi_smoke.rs",
    "EngineRust/tests/text_boundary_unicode.rs",
    "Tools/tests/kk_abi_smoke.c",
    "Tools/tests/kk_abi_property.c",
    "Tools/check-ffi-contract.py",
    "docs/FFI_CONTRACT.md",
    "Tools/run-c-abi-tests.sh",
    "Tools/audit-privacy-license.py",
)

NEW_M2_REQUIRED_ARTIFACTS = (
    "Tools/tests/kk_abi_property.c",
    "Tools/check-ffi-contract.py",
    "docs/FFI_CONTRACT.md",
)

SYNC_SCRIPT_FIXTURE = """#!/usr/bin/env bash
set -euo pipefail
if [[ -n "$(git status --porcelain)" ]]; then
  echo "[ERROR] Working tree has uncommitted changes."
  exit 1
fi
MACOS_FFI_PATH="$ROOT_DIR/EngineRust/src/macos_ffi.rs"
python3 - "$ROOT_DIR" <<'PY'
import pathlib
root = pathlib.Path(".")
lib_path = root / "EngineRust" / "src" / "lib.rs"
klm_path = root / "EngineRust" / "src" / "klm.rs"
engine_path = root / "EngineRust" / "src" / "engine.rs"
user_db_path = root / "EngineRust" / "src" / "user_db.rs"
PY
echo "=== Checking extern \\"C\\" FFI Header Parity (include/keykey_engine_ffi.h) ==="
echo "=== Applying KeyKeyMac sync guards ==="
python3 "$ROOT_DIR/Tools/sync-guards.py" --repo-root "$ROOT_DIR"
python3 - "$ROOT_DIR" <<'PY'
version_files = [
    "README.md",
    "ReleaseNotes.md",
]
PY
echo "=== Verifying KeyKeyMac sync guards ==="
python3 "$ROOT_DIR/Tools/verify-sync-guards.py" --repo-root "$ROOT_DIR"
"""


def load_sync_guards():
    spec = importlib.util.spec_from_file_location("kk_sync_guards_fixture", SYNC_GUARDS)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    previous_dont_write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous_dont_write_bytecode
    return module


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class SyncGuardsFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.mod = load_sync_guards()
        self.by_file: dict[str, list] = defaultdict(list)
        for guard in self.mod.GUARDS:
            self.by_file[guard.file].append(guard)

    def tearDown(self):
        self.tmp.cleanup()

    # ------------------------------------------------------------------
    # Fixture helpers
    # ------------------------------------------------------------------
    def make_repo(self, *, states=None, omit=(), mutate=None) -> Path:
        root = Path(tempfile.mkdtemp(dir=self.base))
        states = states or {}
        for rel, guards in self.by_file.items():
            parts: list[str] = []
            for guard in guards:
                state = states.get(guard.name, "guarded")
                if state == "guarded":
                    parts.extend(guard.checks)
                elif state == "prefix":
                    parts.extend(patch.before for patch in guard.patches)
                elif state == "broken":
                    parts.append(f"// upstream rewrote the {guard.name} area differently")
                else:
                    raise ValueError(f"unknown fixture state: {state}")
            if rel == "EngineRust/src/ffi.rs":
                parts.append('pub extern "C" fn kk_fixture_smoke() {')
            if rel == "EngineRust/src/klm.rs" and (
                "ERROR_SHARING_VIOLATION" in parts and "#[cfg(windows)]" in parts
            ):
                # Keep #[cfg(windows)] adjacent after the violation marker so the
                # verifier's proximity invariant matches the real source shape.
                parts = [
                    "ERROR_SHARING_VIOLATION",
                    "#[cfg(windows)]",
                ] + [p for p in parts if p not in ("ERROR_SHARING_VIOLATION", "#[cfg(windows)]")]
            content = "\n".join(parts) + f"\n// fixture file {rel}\n"
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        header = root / "include" / "keykey_engine_ffi.h"
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text("void kk_fixture_smoke(void);\n", encoding="utf-8")

        for rel in REQUIRED_ARTIFACTS + (
            "Tools/sync-guards.py",
            "Tools/verify-sync-guards.py",
        ):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/usr/bin/env python3\n# fixture artifact\n", encoding="utf-8")

        script = root / "Tools" / "sync-from-keykeywin.sh"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(SYNC_SCRIPT_FIXTURE, encoding="utf-8")

        for rel in omit:
            target = root / rel
            if target.exists():
                target.unlink()
        if mutate is not None:
            mutate(root)
        return root

    def run_sync(self, root: Path):
        return subprocess.run(
            [sys.executable, str(SYNC_GUARDS), "--repo-root", str(root)],
            capture_output=True,
            text=True,
        )

    def run_verify(self, root: Path):
        return subprocess.run(
            [sys.executable, str(VERIFY_GUARDS), "--repo-root", str(root)],
            capture_output=True,
            text=True,
        )

    def mutate_sync_script(self, root: Path, old: str, new: str) -> None:
        script = root / "Tools" / "sync-from-keykeywin.sh"
        text = script.read_text(encoding="utf-8")
        self.assertIn(old, text)
        script.write_text(text.replace(old, new), encoding="utf-8")

    def mutate_file(self, root: Path, rel: str, old: str, new: str) -> None:
        path = root / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    # ------------------------------------------------------------------
    # Guard definition sanity
    # ------------------------------------------------------------------
    def test_required_artifact_lists_include_m2_artifacts(self):
        for rel in NEW_M2_REQUIRED_ARTIFACTS:
            with self.subTest(artifact=rel):
                self.assertIn(rel, self.mod.REQUIRED_ARTIFACTS)
        verify_text = VERIFY_GUARDS.read_text(encoding="utf-8")
        verify_block = verify_text.split("REQUIRED_FORK_FILES = (", 1)[1].split(")", 1)[0]
        for rel in NEW_M2_REQUIRED_ARTIFACTS + ("Tools/sync-guards.py", "Tools/verify-sync-guards.py"):
            with self.subTest(verify_artifact=rel):
                self.assertIn(rel, verify_block)

    def test_missing_new_m2_required_artifact_fails_with_file_name(self):
        for rel in NEW_M2_REQUIRED_ARTIFACTS:
            with self.subTest(artifact=rel):
                root = self.make_repo(omit=(rel,))
                result = self.run_sync(root)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("[ACTION REQUIRED]", result.stderr)
                self.assertIn(rel, result.stderr)

                verified = self.run_verify(root)
                self.assertNotEqual(verified.returncode, 0)
                self.assertIn("[FAIL]", verified.stderr)
                self.assertIn(rel, verified.stderr)

    def test_current_tree_sync_guards_are_idempotent_in_isolated_copy(self):
        repo_root = TOOLS_DIR.parent
        root = Path(tempfile.mkdtemp(dir=self.base))
        shutil.copytree(repo_root / "EngineRust" / "src", root / "EngineRust" / "src")
        shutil.copytree(repo_root / "EngineRust" / "tests", root / "EngineRust" / "tests")
        header_src = repo_root / "include" / "keykey_engine_ffi.h"
        header_dst = root / "include" / "keykey_engine_ffi.h"
        header_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(header_src, header_dst)
        for rel in REQUIRED_ARTIFACTS + (
            "Tools/sync-guards.py",
            "Tools/verify-sync-guards.py",
            "Tools/sync-from-keykeywin.sh",
        ):
            src = repo_root / rel
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        before = snapshot(root / "EngineRust")

        result = self.run_sync(root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[PASS] Applied/verified", result.stdout)
        self.assertNotIn("[GUARD] applied", result.stdout)
        self.assertEqual(before, snapshot(root / "EngineRust"))

        verified = self.run_verify(root)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertIn("[PASS] Sync guards verified", verified.stdout)

    def test_guard_definitions_are_unique_and_well_formed(self):
        names = [guard.name for guard in self.mod.GUARDS]
        self.assertEqual(len(names), len(set(names)))
        self.assertGreaterEqual(len(names), 20)
        for guard in self.mod.GUARDS:
            self.assertTrue(guard.file.startswith("EngineRust/src/"), guard.file)
            self.assertTrue(guard.checks, f"{guard.name} has no checks")
            for patch in guard.patches:
                self.assertTrue(patch.before, f"{guard.name} has empty patch anchor")
                self.assertNotEqual(patch.before, patch.after, guard.name)

    # ------------------------------------------------------------------
    # Positive paths
    # ------------------------------------------------------------------
    def test_guarded_fixture_passes_both_scripts_and_is_unchanged(self):
        root = self.make_repo()
        before = snapshot(root)

        result = self.run_sync(root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[PASS] Applied/verified", result.stdout)
        self.assertNotIn("[GUARD] applied", result.stdout)
        self.assertEqual(before, snapshot(root))

        verified = self.run_verify(root)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertIn("[PASS] Sync guards verified", verified.stdout)

    def test_patch_guard_applies_prefixed_upstream_file_idempotently(self):
        patch_guards = [guard for guard in self.mod.GUARDS if guard.patches]
        self.assertTrue(patch_guards)
        for guard in patch_guards:
            with self.subTest(guard=guard.name):
                root = self.make_repo(states={guard.name: "prefix"})
                result = self.run_sync(root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(
                    f"[GUARD] applied {guard.name} to {guard.file}",
                    result.stdout,
                )
                self.assertIn("[PASS] Applied/verified", result.stdout)

                patched = (root / guard.file).read_text(encoding="utf-8")
                for check in guard.checks:
                    self.assertIn(check, patched)

                after_first = snapshot(root)
                second = self.run_sync(root)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertNotIn("[GUARD] applied", second.stdout)
                self.assertEqual(after_first, snapshot(root))

                verified = self.run_verify(root)
                self.assertEqual(verified.returncode, 0, verified.stderr)

    # ------------------------------------------------------------------
    # Negative paths
    # ------------------------------------------------------------------
    def test_unrecognized_upstream_drift_fails_closed(self):
        for guard in self.mod.GUARDS:
            with self.subTest(guard=guard.name):
                root = self.make_repo(states={guard.name: "broken"})
                before = snapshot(root)
                result = self.run_sync(root)
                self.assertNotEqual(result.returncode, 0, guard.name)
                self.assertIn("[ACTION REQUIRED]", result.stderr)
                self.assertIn(guard.name, result.stderr)
                self.assertIn(guard.file, result.stderr)
                self.assertEqual(before, snapshot(root))

    def test_missing_required_artifact_fails_both_scripts(self):
        for rel in REQUIRED_ARTIFACTS:
            with self.subTest(artifact=rel):
                root = self.make_repo(omit=(rel,))
                result = self.run_sync(root)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("[ACTION REQUIRED]", result.stderr)
                self.assertIn(rel, result.stderr)

                verified = self.run_verify(root)
                self.assertNotEqual(verified.returncode, 0)
                self.assertIn("[FAIL]", verified.stderr)
                self.assertIn(rel, verified.stderr)

        for rel in ("Tools/sync-guards.py", "Tools/verify-sync-guards.py"):
            with self.subTest(artifact=rel):
                root = self.make_repo(omit=(rel,))
                verified = self.run_verify(root)
                self.assertNotEqual(verified.returncode, 0)
                self.assertIn("[FAIL]", verified.stderr)
                self.assertIn(rel, verified.stderr)

    def test_verifier_rejects_ffi_header_parity_gaps(self):
        root = self.make_repo(
            mutate=lambda r: self.mutate_file(
                r,
                "include/keykey_engine_ffi.h",
                "void kk_fixture_smoke(void);",
                "void kk_other_symbol(void);",
            )
        )
        verified = self.run_verify(root)
        self.assertNotEqual(verified.returncode, 0)
        self.assertIn("[FAIL]", verified.stderr)
        self.assertIn("kk_fixture_smoke", verified.stderr)

        root = self.make_repo(omit=("include/keykey_engine_ffi.h",))
        verified = self.run_verify(root)
        self.assertNotEqual(verified.returncode, 0)
        self.assertIn("keykey_engine_ffi.h", verified.stderr)

        root = self.make_repo(
            mutate=lambda r: self.mutate_file(
                r,
                "EngineRust/src/ffi.rs",
                'pub extern "C" fn kk_fixture_smoke() {',
                "// no exported functions here",
            )
        )
        verified = self.run_verify(root)
        self.assertNotEqual(verified.returncode, 0)
        self.assertIn('[FAIL] EngineRust/src/ffi.rs: no extern "C" fn exports found', verified.stderr)

    def test_verifier_rejects_sync_script_wiring_drift(self):
        mutations = [
            ("Tools/sync-guards.py", "Tools/old-sync-guards.py"),
            ("Tools/verify-sync-guards.py", "Tools/old-verify-sync-guards.py"),
            ('"ReleaseNotes.md"', '"RemovedNotes.md"'),
            ("git status --porcelain", "git status --short"),
            ('"EngineRust" / "src" / "lib.rs"', '"EngineRust" / "src" / "renamed.rs"'),
            ("MACOS_FFI_PATH", "OTHER_FFI_PATH"),
            ("include/keykey_engine_ffi.h", "include/other_header.h"),
        ]
        for old, new in mutations:
            with self.subTest(marker=old):
                root = self.make_repo(
                    mutate=lambda r, o=old, n=new: self.mutate_sync_script(r, o, n)
                )
                verified = self.run_verify(root)
                self.assertNotEqual(verified.returncode, 0)
                self.assertIn("[FAIL]", verified.stderr)
                self.assertIn("sync-from-keykeywin.sh", verified.stderr)

    def test_verifier_rejects_broken_existing_macos_invariants(self):
        cases = [
            (
                "EngineRust/src/lib.rs",
                "pub use macos_ffi as win_ffi;",
                "// macos alias removed",
            ),
            (
                "EngineRust/src/klm.rs",
                "#[cfg(windows)]",
                "// windows cfg removed",
            ),
            (
                "EngineRust/src/engine.rs",
                "app.candidate_font_size = sz.clamp(11, 32);",
                "app.candidate_font_size = sz;",
            ),
            (
                "EngineRust/src/engine.rs",
                'root.get_bool("ShouldKeyboardFollowCursor", true)',
                "true",
            ),
            (
                "EngineRust/src/user_db.rs",
                "last_verified_storage",
                "removed_storage_stamp",
            ),
            (
                "EngineRust/src/macos_ffi.rs",
                "&raw_str[8..]",
                "// raw_str slice removed",
            ),
        ]
        for rel, old, new in cases:
            with self.subTest(file=rel, removed=old):
                root = self.make_repo(
                    mutate=lambda r, f=rel, o=old, n=new: self.mutate_file(r, f, o, n)
                )
                verified = self.run_verify(root)
                self.assertNotEqual(verified.returncode, 0)
                self.assertIn("[FAIL]", verified.stderr)
                self.assertIn(rel, verified.stderr)

    # ------------------------------------------------------------------
    # Real repo wiring
    # ------------------------------------------------------------------
    def test_real_sync_script_wires_guards_and_release_notes(self):
        self.assertTrue(REAL_SYNC_SCRIPT.is_file())
        text = REAL_SYNC_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("Tools/sync-guards.py", text)
        self.assertIn("Tools/verify-sync-guards.py", text)
        version_block = text.split("version_files = [", 1)[1].split("]", 1)[0]
        self.assertIn('"ReleaseNotes.md"', version_block)
        self.assertLess(
            text.index("Tools/sync-guards.py"),
            text.index("Checking extern"),
        )
        self.assertGreater(
            text.index("Tools/verify-sync-guards.py"),
            text.index("Syncing Version Strings"),
        )
        self.assertLess(
            text.index("Tools/verify-sync-guards.py"),
            text.index("=== Sync Complete ==="),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
