#!/usr/bin/env python3
"""Fixture tests for Tools/check-ffi-contract.py and sync-guard artifact lists.

Runs the static FFI contract checker against the current repository (positive)
and against temporary mutated mini-repositories (negative/positive fixtures),
then verifies sync-guard artifact wiring and offline/stdlib-only constraints.
"""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "Tools/check-ffi-contract.py"
SYNC_GUARDS = ROOT / "Tools/sync-guards.py"
VERIFY_GUARDS = ROOT / "Tools/verify-sync-guards.py"
AUDIT = ROOT / "Tools/audit-privacy-license.py"

PASS_LINE = "[PASS] FFI contract verified (61 symbols, lock audit ok)"

REPO_FILES = (
    "include/keykey_engine_ffi.h",
    "EngineRust/src/ffi.rs",
    "docs/FFI_CONTRACT.md",
    "Tools/tests/kk_abi_property.c",
    "Tools/tests/kk_abi_smoke.c",
    "EngineRust/tests/ffi_abi_smoke.rs",
    "EngineRust/tests/text_boundary_unicode.rs",
    "MacOS/Shared/KeyKeyEngineWrapper.swift",
    "MacOS/Shared/KeyKeyWireDecoder.swift",
    "MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift",
    "MacOS/Tests/KeyKeyMacTests.swift",
    "MacOS/Tests/KeyKeyUpdaterTests.swift",
)

NEW_M2_ARTIFACTS = (
    "Tools/tests/kk_abi_property.c",
    "Tools/check-ffi-contract.py",
    "docs/FFI_CONTRACT.md",
)

FAILURES: list[str] = []


def check(ok: bool, message: str) -> None:
    if ok:
        print(f"[PASS] {message}")
    else:
        print(f"[FAIL] {message}", file=sys.stderr)
        FAILURES.append(message)


def run_checker(repo_root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECKER), "--repo-root", str(repo_root)],
        capture_output=True,
        text=True,
        timeout=25,
    )


def make_baseline(base: Path) -> Path:
    repo = base / "repo"
    for rel in REPO_FILES:
        src = ROOT / rel
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return repo


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def replace_text(path: Path, old: str, new: str) -> None:
    text = read_text(path)
    if old not in text:
        raise AssertionError(f"fixture mutation anchor not found in {path}: {old!r}")
    write_text(path, text.replace(old, new))


def replace_all(path: Path, old: str, new: str) -> None:
    text = read_text(path)
    if old not in text:
        raise AssertionError(f"fixture mutation token not found in {path}: {old!r}")
    write_text(path, text.replace(old, new))


def expect_failure(
    label: str, mutate, expected_fragments: list[str], *, verify_baseline: bool = False
) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_baseline(Path(tmp))
        if verify_baseline:
            baseline = run_checker(repo)
            if baseline.returncode != 0 or PASS_LINE not in baseline.stdout:
                check(False, f"{label}: baseline fixture unexpectedly failed")
                print(baseline.stdout + baseline.stderr, file=sys.stderr)
                return
        mutate(repo)
        result = run_checker(repo)
        combined = result.stdout + result.stderr
        ok = result.returncode != 0 and "[FAIL]" in combined
        for fragment in expected_fragments:
            ok = ok and fragment in combined
        if not ok:
            print(
                f"  checker rc={result.returncode} for {label}:\n"
                f"{combined.strip()}",
                file=sys.stderr,
            )
        check(
            ok,
            f"{label}: checker exits nonzero naming {' / '.join(expected_fragments)}",
        )


def expect_pass(label: str, mutate) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_baseline(Path(tmp))
        mutate(repo)
        result = run_checker(repo)
        combined = result.stdout + result.stderr
        ok = (
            result.returncode == 0
            and PASS_LINE in combined
            and "[FAIL]" not in combined
        )
        if not ok:
            print(
                f"  checker rc={result.returncode} for {label}:\n"
                f"{combined.strip()}",
                file=sys.stderr,
            )
        check(ok, f"{label}: checker passes without false positives")


def tuple_block(path: Path, name: str) -> str:
    text = read_text(path)
    marker = f"{name} = ("
    if marker not in text:
        raise AssertionError(f"missing tuple {name} in {path}")
    return text.split(marker, 1)[1].split(")", 1)[0]


def header_symbols() -> list[str]:
    text = read_text(ROOT / "include/keykey_engine_ffi.h")
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    return re.findall(r"\b(kk_[a-z0-9_]+)\s*\(", text)


def imported_roots(path: Path) -> set[str]:
    tree = ast.parse(read_text(path), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.level == 0:
                roots.add(node.module.split(".")[0])
    return roots


def main() -> int:
    # ------------------------------------------------------------------
    # 1. Positive current-tree check
    # ------------------------------------------------------------------
    check(CHECKER.is_file(), "Tools/check-ffi-contract.py exists")
    symbols = header_symbols()
    check(len(symbols) == 61 and len(set(symbols)) == 61,
          "header independently declares 61 unique kk_* symbols")
    result = run_checker(ROOT)
    combined = result.stdout + result.stderr
    check(
        result.returncode == 0
        and PASS_LINE in combined
        and "[FAIL]" not in combined,
        "current repo passes static FFI contract checker",
    )
    if result.returncode != 0:
        print(combined, file=sys.stderr)

    # ------------------------------------------------------------------
    # 2. Negative fixture: contract documentation coverage/tokens
    # ------------------------------------------------------------------
    def mutate_docs_missing_symbol(repo: Path) -> None:
        replace_all(repo / "docs/FFI_CONTRACT.md", "kk_plist_write", "kk_plist_write_removed")

    expect_failure(
        "docs missing symbol",
        mutate_docs_missing_symbol,
        ["[FAIL] docs/FFI_CONTRACT.md:kk_plist_write"],
    )

    for token, replacement in (
        ("KkBytes", "BytesBuffer"),
        ("catch_unwind", "panic_guard"),
        ("NSRecursiveLock", "NSLock"),
        ("Residual Limitations", "Open Issues"),
    ):
        def mutate_docs_token(repo: Path, tok: str = token, rep: str = replacement) -> None:
            replace_all(repo / "docs/FFI_CONTRACT.md", tok, rep)

        expect_failure(
            f"docs missing token {token}",
            mutate_docs_token,
            [f"[FAIL] docs/FFI_CONTRACT.md:{token}"],
        )

    # ------------------------------------------------------------------
    # 3. Negative fixture: property harness table coverage/callbacks
    # ------------------------------------------------------------------
    def mutate_property_table_line(repo: Path, transform) -> None:
        path = repo / "Tools/tests/kk_abi_property.c"
        lines = read_text(path).splitlines(keepends=True)
        changed = False
        out: list[str] = []
        for line in lines:
            if "KK_CASE(kk_plist_write," in line:
                out.extend(transform(line))
                changed = True
            else:
                out.append(line)
        if not changed:
            raise AssertionError("kk_plist_write KK_CASE line not found")
        write_text(path, "".join(out))

    expect_failure(
        "property table missing symbol entry",
        lambda repo: mutate_property_table_line(repo, lambda line: []),
        ["[FAIL] Tools/tests/kk_abi_property.c:kk_plist_write"],
    )
    expect_failure(
        "property table duplicate symbol entry",
        lambda repo: mutate_property_table_line(repo, lambda line: [line, line]),
        ["[FAIL] Tools/tests/kk_abi_property.c:kk_plist_write", "duplicate"],
    )

    def mutate_property_callback(repo: Path, old_line: str, new_line: str) -> None:
        path = repo / "Tools/tests/kk_abi_property.c"
        text = read_text(path)
        if old_line not in text:
            raise AssertionError("target KK_CASE line not found")
        write_text(path, text.replace(old_line, new_line, 1))

    expect_failure(
        "property table missing valid callback",
        lambda repo: mutate_property_callback(
            repo,
            "    KK_CASE(kk_phrase_get_count, \"phrase\", kk_phrase_valid, kk_phrase_malformed),\n",
            "    KK_CASE(kk_phrase_get_count, \"phrase\", NULL, kk_phrase_malformed),\n",
        ),
        ["[FAIL] Tools/tests/kk_abi_property.c:kk_phrase_get_count", "valid"],
    )
    expect_failure(
        "property table missing malformed callback",
        lambda repo: mutate_property_callback(
            repo,
            "    KK_CASE(kk_phrase_get_count, \"phrase\", kk_phrase_valid, kk_phrase_malformed),\n",
            "    KK_CASE(kk_phrase_get_count, \"phrase\", kk_phrase_valid, NULL),\n",
        ),
        ["[FAIL] Tools/tests/kk_abi_property.c:kk_phrase_get_count", "malformed"],
    )

    # ------------------------------------------------------------------
    # 4. Negative fixture: header/export parity
    # ------------------------------------------------------------------
    def mutate_extra_header_symbol(repo: Path) -> None:
        path = repo / "include/keykey_engine_ffi.h"
        text = read_text(path)
        anchor = "#ifdef __cplusplus\n}\n#endif"
        if anchor not in text:
            raise AssertionError("header closing anchor not found")
        write_text(
            path,
            text.replace(
                anchor,
                "void kk_extra_header_symbol(void);\n\n" + anchor,
                1,
            ),
        )

    expect_failure(
        "extra header declaration breaks parity",
        mutate_extra_header_symbol,
        ["[FAIL] include/keykey_engine_ffi.h:symbol-count", "kk_extra_header_symbol"],
    )

    def mutate_extra_export(repo: Path) -> None:
        path = repo / "EngineRust/src/ffi.rs"
        text = read_text(path)
        write_text(
            path,
            text
            + '\n#[no_mangle]\npub extern "C" fn kk_extra_exported_symbol() {\n'
            + "    let _ = catch_unwind(AssertUnwindSafe(|| {}));\n}\n",
        )

    expect_failure(
        "extra ffi.rs export breaks parity",
        mutate_extra_export,
        ["[FAIL] include/keykey_engine_ffi.h:kk_extra_exported_symbol"],
    )

    def mutate_missing_export(repo: Path) -> None:
        path = repo / "EngineRust/src/ffi.rs"
        text = read_text(path)
        old = 'pub extern "C" fn kk_plist_write('
        new = 'pub extern "C" fn kk_plist_write_removed('
        if old not in text:
            raise AssertionError("kk_plist_write export not found")
        write_text(path, text.replace(old, new, 1))

    expect_failure(
        "missing ffi.rs export breaks parity",
        mutate_missing_export,
        ["[FAIL] EngineRust/src/ffi.rs:kk_plist_write"],
    )

    # ------------------------------------------------------------------
    # 5. Negative fixture: catch_unwind containment
    # ------------------------------------------------------------------
    clear_function = '''#[no_mangle]
pub extern "C" fn kk_session_clear(s: *mut KkSession) {
    let _ = catch_unwind(AssertUnwindSafe(|| {
        if s.is_null() {
            return;
        }
        unsafe { (*s).0.clear() };
    }));
}'''
    clear_function_uncontained = '''#[no_mangle]
pub extern "C" fn kk_session_clear(s: *mut KkSession) {
    if s.is_null() {
        return;
    }
    unsafe { (*s).0.clear() };
}'''

    def mutate_remove_catch_unwind(repo: Path) -> None:
        path = repo / "EngineRust/src/ffi.rs"
        text = read_text(path)
        if clear_function not in text:
            raise AssertionError("kk_session_clear function anchor not found")
        write_text(path, text.replace(clear_function, clear_function_uncontained, 1))

    expect_failure(
        "export missing catch_unwind fails panic containment",
        mutate_remove_catch_unwind,
        ["[FAIL] EngineRust/src/ffi.rs:kk_session_clear", "catch_unwind"],
    )

    # ------------------------------------------------------------------
    # 6. Swift lock audit fixtures
    # ------------------------------------------------------------------
    plist_locked = """    @discardableResult
    public func write() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard let handle = raw else { return false }
        guard kk_plist_write(handle) != 0 else { return false }
        // Rust's atomic writer creates the replacement with the process umask (0644),
        // so re-enforce owner-only 0600 after every successful FFI plist write.
        if let failure = KeyKeyUserDataPermissions.tightenFile(path: path) {
            NSLog("[KeyKey] FFI plist write permissions tightening failed (step=%@, errno=%d)",
                  failure.step, failure.errno)
            return false
        }
        return true
    }"""
    plist_unlocked = """    @discardableResult
    public func write() -> Bool {
        guard let handle = raw else { return false }
        return kk_plist_write(handle) != 0
    }"""

    def mutate_plist_unlocked(repo: Path) -> None:
        replace_text(
            repo / "MacOS/Shared/KeyKeyEngineWrapper.swift",
            plist_locked,
            plist_unlocked,
        )

    expect_failure(
        "Swift unlocked kk_plist_write call",
        mutate_plist_unlocked,
        [
            "[FAIL] MacOS/Shared/KeyKeyEngineWrapper.swift:kk_plist_write",
            "outside its lock region",
        ],
    )

    runtime_locked = """    public var unigramCount: UInt64 {
        lock.lock()
        defer { lock.unlock() }
        guard let rt = rawRuntime else { return 0 }
        return kk_runtime_unigram_count(rt)
    }"""
    runtime_unlocked = """    public var unigramCount: UInt64 {
        guard let rt = rawRuntime else { return 0 }
        return kk_runtime_unigram_count(rt)
    }"""

    def mutate_runtime_unlocked(repo: Path) -> None:
        replace_text(
            repo / "MacOS/Shared/KeyKeyEngineWrapper.swift",
            runtime_locked,
            runtime_unlocked,
        )

    expect_failure(
        "Swift unlocked kk_runtime_* call in computed property",
        mutate_runtime_unlocked,
        [
            "[FAIL] MacOS/Shared/KeyKeyEngineWrapper.swift:kk_runtime_unigram_count",
            "outside its lock region",
        ],
    )

    def mutate_unbalanced_lock(repo: Path) -> None:
        replace_text(
            repo / "MacOS/Shared/KeyKeyEngineWrapper.swift",
            plist_locked,
            """    @discardableResult
    public func write() -> Bool {
        lock.lock()
        guard let handle = raw else { return false }
        return kk_plist_write(handle) != 0
    }""",
        )

    expect_failure(
        "Swift unbalanced lock/unlock region",
        mutate_unbalanced_lock,
        ["[FAIL] MacOS/Shared/KeyKeyEngineWrapper.swift:", "unbalanced"],
    )

    def mutate_add_independent_helper(repo: Path) -> None:
        path = repo / "MacOS/Shared/KeyKeyEngineWrapper.swift"
        text = read_text(path)
        anchor = "private func withUtf8Bytes"
        if anchor not in text:
            raise AssertionError("wrapper helper anchor not found")
        helper = (
            "private func kkFixtureIndependentFree(_ bytes: KkBytes) {\n"
            "    kk_bytes_free(bytes)\n"
            "}\n\n"
        )
        write_text(path, text.replace(anchor, helper + anchor, 1))

    expect_pass(
        "Swift allowlisted independent kk_bytes_free outside lock",
        mutate_add_independent_helper,
    )

    # ------------------------------------------------------------------
    # 7. Rust/C/Swift family coverage negatives
    # ------------------------------------------------------------------
    def mutate_rust_family_missing(repo: Path) -> None:
        for rel in (
            "EngineRust/tests/ffi_abi_smoke.rs",
            "EngineRust/tests/text_boundary_unicode.rs",
        ):
            path = repo / rel
            text = read_text(path)
            path.write_text(text.replace("kk_phrase_", "kk_removed_"), encoding="utf-8")

    expect_failure(
        "Rust tests missing phrase family coverage",
        mutate_rust_family_missing,
        ["[FAIL] EngineRust/tests/ffi_abi_smoke.rs:phrase"],
    )

    def mutate_swift_family_missing(repo: Path) -> None:
        for rel in (
            "MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift",
            "MacOS/Tests/KeyKeyMacTests.swift",
            "MacOS/Tests/KeyKeyUpdaterTests.swift",
        ):
            path = repo / rel
            text = read_text(path)
            path.write_text(text.replace("kk_plist_", "kk_removed_"), encoding="utf-8")

    expect_failure(
        "Swift tests missing plist family coverage",
        mutate_swift_family_missing,
        ["[FAIL] MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift:plist"],
    )

    def mutate_c_family_missing(repo: Path) -> None:
        replace_all(repo / "Tools/tests/kk_abi_smoke.c", "kk_phrase_", "kk_removed_")

    expect_failure(
        "C smoke tests missing phrase family coverage",
        mutate_c_family_missing,
        ["[FAIL] Tools/tests/kk_abi_smoke.c:phrase"],
    )

    # ------------------------------------------------------------------
    # 8. Sync guards required-artifact integration
    # ------------------------------------------------------------------
    verify_result = subprocess.run(
        [sys.executable, str(VERIFY_GUARDS), "--repo-root", str(ROOT)],
        capture_output=True,
        text=True,
        timeout=25,
    )
    check(
        verify_result.returncode == 0
        and "[PASS] Sync guards verified" in verify_result.stdout
        and "[FAIL]" not in verify_result.stderr,
        "verify-sync-guards.py passes on current repo",
    )
    sync_block = tuple_block(SYNC_GUARDS, "REQUIRED_ARTIFACTS")
    verify_block = tuple_block(VERIFY_GUARDS, "REQUIRED_FORK_FILES")
    for rel in NEW_M2_ARTIFACTS:
        check(rel in sync_block, f"Tools/sync-guards.py requires {rel}")
        check(rel in verify_block, f"Tools/verify-sync-guards.py requires {rel}")

    # ------------------------------------------------------------------
    # 9. Offline/privacy audit and stdlib-only/network-free static checks
    # ------------------------------------------------------------------
    audit_source = read_text(AUDIT)
    for token in (
        "--source-only",
        "--upstream-mode",
        "FORBIDDEN_NETWORK_TOKENS",
        "CryptoKit",
    ):
        check(token in audit_source, f"audit-privacy-license.py keeps {token!r} marker")
    for mode in ("--source-only", "--upstream-mode"):
        audit_result = subprocess.run(
            [sys.executable, str(AUDIT), "--repo-root", str(ROOT), mode],
            capture_output=True,
            text=True,
            timeout=25,
        )
        check(
            audit_result.returncode == 0 and "[FAIL]" not in audit_result.stdout,
            f"privacy/license audit {mode} passes",
        )

    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    network_modules = {
        "socket",
        "ssl",
        "urllib",
        "http",
        "ftplib",
        "smtplib",
        "requests",
        "httpx",
        "asyncio",
    }
    for rel_path in (CHECKER, Path(__file__).resolve()):
        roots = imported_roots(rel_path)
        if stdlib:
            non_stdlib = sorted(root for root in roots if root not in stdlib)
        else:  # pragma: no cover - Python without stdlib_module_names
            non_stdlib = []
        check(not non_stdlib, f"{rel_path.name} imports stdlib-only modules")
        check(
            not (roots & network_modules),
            f"{rel_path.name} does not import network modules",
        )
        source = read_text(rel_path)
        check(
            ("ht" + "tp://") not in source and ("ht" + "tps://") not in source,
            f"{rel_path.name} contains no network URL literals",
        )

    if FAILURES:
        print(f"[FAIL] FFI contract fixture tests failed ({len(FAILURES)} checks)", file=sys.stderr)
        return 1
    print("[PASS] FFI contract fixture tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
