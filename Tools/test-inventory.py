#!/usr/bin/env python3
"""Source-derived test inventory and documentation claim checker.

Derives counts from the repository sources (Python 3 stdlib only):

- Rust unit tests: comment/string-stripped ``#[test]`` attributes in
  ``EngineRust/src/**/*.rs`` (``#[ignore]`` reported separately).
- Rust integration tests: comment/string-stripped ``#[test]`` per file in
  ``EngineRust/tests/*.rs``.
- C harness cases: numbered case sections in ``Tools/tests/kk_abi_smoke.c`` and
  ``KK_CASE(...)`` per-symbol table entries in ``Tools/tests/*.c``.
- Swift suites: ``MacOS/Tests/KeyKey*Tests.swift`` suite files, entry points,
  distinct test ID tokens, and assertion counts.
- Python fixture suites: ``Tools/tests/test_*.py`` via AST ``def test_`` methods
  (plus registered custom groups for ``main``-driven suites).
- Shell fixture suites: ``Tools/tests/test_*.sh`` case marker invocations.

With ``--check-docs`` the derived counts and required command references are
checked against README/CONTRIBUTING/ReleaseNotes/RELEASE_PROCEDURE statements and
stale count claims (107/114) are rejected.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

SWIFT_ID_RE = re.compile(r"^(?:S\d+[a-z]?|[A-Z]{1,2}(?:-[A-Z0-9]+){1,3})$")
DOC_FILES = (
    "README.md",
    "README.en.md",
    "CONTRIBUTING.md",
    "CONTRIBUTING.en.md",
    "ReleaseNotes.md",
    "docs/RELEASE_PROCEDURE.md",
)
STALE_COUNT_RE = re.compile(r"\b(107|114)\b")


def _blank_preserving_newlines(segment: str) -> str:
    return " " * (len(segment) - segment.count("\n")) + "\n" * segment.count("\n")


def strip_rust_source(text: str) -> str:
    """Strip Rust comments and string/char literal contents, preserving newlines."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            depth = 1
            i += 2
            start = i - 2
            while i < n and depth:
                if text[i] == "/" and i + 1 < n and text[i + 1] == "*":
                    depth += 1
                    i += 2
                elif text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            out.append(_blank_preserving_newlines(text[start:i]))
            continue
        if ch == "r" and i + 1 < n and text[i + 1] in ('"', "#"):
            j = i + 1
            hashes = 0
            while j < n and text[j] == "#":
                hashes += 1
                j += 1
            if j < n and text[j] == '"':
                terminator = '"' + "#" * hashes
                end = text.find(terminator, j + 1)
                end = n if end == -1 else end + len(terminator)
                segment = text[i:end]
                out.append(_blank_preserving_newlines(segment))
                i = end
                continue
        if ch == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == '"':
                    j += 1
                    break
                j += 1
            out.append(_blank_preserving_newlines(text[i:j]))
            i = j
            continue
        if ch == "'":
            match = re.match(r"'(?:\\.|[^'\\\n])'", text[i:])
            if match:
                out.append(" ")
                i += len(match.group(0))
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def strip_c_comments(text: str) -> str:
    """Strip C comments while preserving string/char literals and newlines."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    i += 2
                    break
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                i += 1
                if c == "\\" and i < n:
                    out.append(text[i])
                    i += 1
                    continue
                if c == quote:
                    break
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def strip_swift_comments(text: str) -> str:
    """Strip Swift comments while preserving string literals (needed for labels)."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            depth = 1
            i += 2
            while i < n and depth:
                if text[i] == "/" and i + 1 < n and text[i + 1] == "*":
                    depth += 1
                    i += 2
                elif text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    if text[i] == "\n":
                        out.append("\n")
                    i += 1
            continue
        if ch == '"':
            # Preserve string literal contents (including trailing labels).
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                i += 1
                if c == "\\" and i < n:
                    out.append(text[i])
                    i += 1
                    continue
                if c == quote:
                    break
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def count_rust_unit_tests(repo_root: Path) -> dict:
    src_root = repo_root / "EngineRust" / "src"
    files: dict[str, dict] = {}
    errors: list[str] = []
    total = 0
    ignored_total = 0
    cfg_test_modules = 0
    for path in sorted(src_root.rglob("*.rs")) if src_root.is_dir() else []:
        raw = path.read_text(encoding="utf-8")
        stripped = strip_rust_source(raw)
        test_markers = list(re.finditer(r"#\s*\[\s*test\s*\]", stripped))
        names: list[str] = []
        for match in test_markers:
            tail = stripped[match.end():match.end() + 500]
            fn = re.match(
                r"\s*(?:#\s*\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?"
                r"(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)",
                tail,
            )
            if fn:
                names.append(fn.group(1))
        ignored = len(re.findall(r"#\s*\[\s*ignore(?:\s*=\s*\"[^\"]*\")?\s*\]", stripped))
        cfg_test = len(re.findall(r"#\s*\[\s*cfg\s*\(\s*test\s*\)\s*\]", stripped))
        rel = path.relative_to(repo_root).as_posix()
        counts = Counter(names)
        for name, count in sorted(counts.items()):
            if count > 1:
                errors.append(f"{rel}: duplicate Rust test name {name!r} ({count} occurrences)")
        if len(test_markers) != len(names) and test_markers:
            errors.append(
                f"{rel}: found {len(test_markers)} #[test] attributes but parsed {len(names)} test function names"
            )
        files[rel] = {
            "tests": len(test_markers),
            "ignored": ignored,
            "cfg_test_modules": cfg_test,
            "names": names,
        }
        total += len(test_markers)
        ignored_total += ignored
        cfg_test_modules += cfg_test
    return {
        "total": total,
        "ignored": ignored_total,
        "cfg_test_modules": cfg_test_modules,
        "files": files,
        "errors": errors,
    }


def count_rust_integration_tests(repo_root: Path) -> dict:
    tests_root = repo_root / "EngineRust" / "tests"
    files: dict[str, dict] = {}
    errors: list[str] = []
    total = 0
    for path in sorted(tests_root.glob("*.rs")) if tests_root.is_dir() else []:
        stripped = strip_rust_source(path.read_text(encoding="utf-8"))
        markers = list(re.finditer(r"#\s*\[\s*test\s*\]", stripped))
        names: list[str] = []
        for match in markers:
            fn = re.match(
                r"\s*(?:#\s*\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?"
                r"(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)",
                stripped[match.end():match.end() + 500],
            )
            if fn:
                names.append(fn.group(1))
        rel = path.relative_to(repo_root).as_posix()
        counts = Counter(names)
        for name, count in sorted(counts.items()):
            if count > 1:
                errors.append(f"{rel}: duplicate Rust integration test name {name!r} ({count} occurrences)")
        ignored = len(re.findall(r"#\s*\[\s*ignore(?:\s*=\s*\"[^\"]*\")?\s*\]", stripped))
        files[path.name] = {"tests": len(markers), "ignored": ignored, "names": names}
        total += len(markers)
    return {"total": total, "files": files, "errors": errors}


def count_c_harness_cases(repo_root: Path) -> dict:
    tests_root = repo_root / "Tools" / "tests"
    files: dict[str, dict] = {}
    errors: list[str] = []
    for path in sorted(tests_root.glob("*.c")) if tests_root.is_dir() else []:
        raw = path.read_text(encoding="utf-8")
        stripped = strip_c_comments(raw)
        symbols: list[str] = []
        for match in re.finditer(r"(?m)^\s*KK_CASE\(\s*([A-Za-z_][A-Za-z0-9_]*)", stripped):
            symbols.append(match.group(1))
        section_numbers = sorted({int(m.group(1)) for m in re.finditer(r"/\*\s*(\d+)\.\s", raw)})
        counts = Counter(symbols)
        for symbol, count in sorted(counts.items()):
            if count > 1:
                errors.append(f"Tools/tests/{path.name}: duplicate KK_CASE symbol {symbol!r} ({count} occurrences)")
        expected_match = re.search(r"#\s*define\s+KK_EXPECTED_SYMBOLS\s+(\d+)u?", stripped)
        if symbols and expected_match:
            expected = int(expected_match.group(1))
            if len(set(symbols)) != expected:
                errors.append(
                    f"Tools/tests/{path.name}: KK_CASE table has {len(set(symbols))} symbols "
                    f"but KK_EXPECTED_SYMBOLS is {expected}"
                )
        rel = path.relative_to(repo_root).as_posix()
        if symbols:
            marker = "KK_CASE"
            cases = len(set(symbols))
            detail = {"cases": cases, "marker": marker, "symbols": sorted(set(symbols))}
        else:
            marker = "numbered_sections"
            cases = len(section_numbers)
            detail = {"cases": cases, "marker": marker, "sections": section_numbers}
        files[path.name] = detail
    return {"files": files, "errors": errors}


def _extract_expect_id_labels(stripped_swift: str) -> list[str]:
    ids: list[str] = []
    for match in re.finditer(r"\bexpect\s*\(", stripped_swift):
        chunk = stripped_swift[match.end():match.end() + 900]
        strings = re.findall(r'"((?:[^"\\]|\\.)*)"', chunk)
        for literal in strings[:3]:
            prefix = literal.split(":", 1)[0].strip()
            prefix = prefix.split("(", 1)[0].strip()
            if SWIFT_ID_RE.fullmatch(prefix):
                ids.append(prefix)
                break
    return ids


def parse_swift_suites(repo_root: Path) -> dict:
    tests_root = repo_root / "MacOS" / "Tests"
    suite_paths = sorted(tests_root.glob("KeyKey*Tests.swift")) if tests_root.is_dir() else []
    files: dict[str, dict] = {}
    errors: list[str] = []
    seen_ids: dict[str, str] = {}
    total_ids = 0
    m2_count = 0
    for path in suite_paths:
        rel = path.relative_to(repo_root).as_posix()
        stripped = strip_swift_comments(path.read_text(encoding="utf-8"))
        funcs = re.findall(r"(?m)^\s*(?:private\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", stripped)
        expect_calls = len(re.findall(r"\bexpect\s*\(", stripped))
        ids = sorted(set(_extract_expect_id_labels(stripped)))
        entry_funcs = [name for name in funcs if name in ("runAllTests", "runUpdaterTests")]
        if not entry_funcs:
            errors.append(f"{rel}: missing Swift test entry function (runAllTests/runUpdaterTests)")
        for name in set(entry_funcs):
            if entry_funcs.count(name) > 1:
                errors.append(f"{rel}: duplicate Swift test entry function {name!r}")
        if not ids:
            errors.append(f"{rel}: no Swift test ID tokens found")
        if expect_calls == 0:
            errors.append(f"{rel}: no expect(...) assertions found")
        for ident in ids:
            if ident in seen_ids and seen_ids[ident] != rel:
                errors.append(
                    f"{rel}: duplicate Swift test ID {ident!r} also used in {seen_ids[ident]}"
                )
            else:
                seen_ids[ident] = rel
        is_m2 = path.name.startswith("KeyKeyM2")
        if is_m2:
            m2_count += 1
        files[path.name] = {
            "ids": ids,
            "sections": len(ids),
            "expect_calls": expect_calls,
            "entry_functions": sorted(set(entry_funcs)),
            "m2_suite": is_m2,
        }
        total_ids += len(ids)
    if not suite_paths:
        errors.append("MacOS/Tests: no KeyKey*Tests.swift suite files found")
    return {
        "count": len(suite_paths),
        "m2_suites": m2_count,
        "legacy_suites": len(suite_paths) - m2_count,
        "unique_ids": total_ids,
        "files": files,
        "errors": errors,
    }


def _collect_ast_test_names(tree: ast.AST) -> tuple[list[str], list[str]]:
    names: list[str] = []
    skipped: list[str] = []

    def visit_block(block: list[ast.stmt], scope: str = "") -> None:
        for node in block:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("test_"):
                    qualified = f"{scope}.{node.name}" if scope else node.name
                    names.append(qualified)
                    decorator_names = []
                    for dec in node.decorator_list:
                        if isinstance(dec, ast.Name):
                            decorator_names.append(dec.id)
                        elif isinstance(dec, ast.Attribute):
                            decorator_names.append(dec.attr)
                        elif isinstance(dec, ast.Call):
                            fn = dec.func
                            if isinstance(fn, ast.Name):
                                decorator_names.append(fn.id)
                            elif isinstance(fn, ast.Attribute):
                                decorator_names.append(fn.attr)
                    if any(d in ("skip", "skipIf", "skipUnless", "expectedFailure") for d in decorator_names):
                        skipped.append(qualified)
            elif isinstance(node, ast.ClassDef):
                visit_block(node.body, node.name if not scope else f"{scope}.{node.name}")

    if isinstance(tree, ast.Module):
        visit_block(tree.body)
    return names, skipped


def _custom_python_groups(tree: ast.Module) -> tuple[list[str], int]:
    groups: list[str] = []
    check_calls = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if name in ("check", "expect"):
                check_calls += 1
    # TESTS = [("name", func), ...] style registries.
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TESTS" for target in node.targets
        ):
            value = node.value
            if isinstance(value, (ast.List, ast.Tuple)):
                groups.append(f"TESTS[{len(value.elts)}]")
    # main() calls check_* / run_*_tests functions defined at module scope.
    module_funcs = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    main_func = next(
        (
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main"
        ),
        None,
    )
    if main_func is not None:
        called: list[str] = []
        for node in ast.walk(main_func):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                callee = node.func.id
                if callee in module_funcs and (
                    callee.startswith("check_") or callee.startswith("run_")
                ):
                    if callee not in called:
                        called.append(callee)
        groups.extend(called)
    if not groups:
        groups = ["main"]
    return groups, check_calls


def parse_python_suites(repo_root: Path) -> dict:
    tests_root = repo_root / "Tools" / "tests"
    suite_paths = sorted(tests_root.glob("test_*.py")) if tests_root.is_dir() else []
    files: dict[str, dict] = {}
    errors: list[str] = []
    total_test_functions = 0
    total_cases = 0
    for path in suite_paths:
        rel = path.relative_to(repo_root).as_posix()
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            errors.append(f"{rel}: Python syntax error: {exc}")
            continue
        names, skipped = _collect_ast_test_names(tree)
        counts = Counter(names)
        for name, count in sorted(counts.items()):
            if count > 1:
                errors.append(f"{rel}: duplicate Python test name {name!r} ({count} occurrences)")
        groups, check_calls = _custom_python_groups(tree)
        cases = len(names) if names else len(groups)
        files[path.name] = {
            "test_functions": len(names),
            "test_names": names,
            "skipped": len(skipped),
            "groups": groups,
            "cases": cases,
            "check_calls": check_calls,
        }
        total_test_functions += len(names)
        total_cases += cases
    return {
        "count": len(suite_paths),
        "test_functions": total_test_functions,
        "cases": total_cases,
        "files": files,
        "errors": errors,
    }


def parse_shell_suites(repo_root: Path) -> dict:
    tests_root = repo_root / "Tools" / "tests"
    suite_paths = sorted(tests_root.glob("test_*.sh")) if tests_root.is_dir() else []
    files: dict[str, dict] = {}
    errors: list[str] = []
    for path in suite_paths:
        rel = path.relative_to(repo_root).as_posix()
        text = path.read_text(encoding="utf-8")
        invocations = re.findall(
            r"(?m)^\s*(assert_[A-Za-z0-9_]+|run_[A-Za-z0-9_]*case)\s+[^()\n]", text
        )
        helper_defs = re.findall(r"(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(\)\s*\{", text)
        case_helpers = sorted({name for name in helper_defs if name.startswith(("assert_", "run_"))})
        files[path.name] = {
            "case_invocations": len(invocations),
            "case_helpers": case_helpers,
        }
        if not text.strip():
            errors.append(f"{rel}: shell suite is empty")
    return {"count": len(suite_paths), "files": files, "errors": errors}


def derive_inventory(repo_root: Path) -> dict:
    rust_unit = count_rust_unit_tests(repo_root)
    rust_integration = count_rust_integration_tests(repo_root)
    c_harness = count_c_harness_cases(repo_root)
    swift_suites = parse_swift_suites(repo_root)
    python_suites = parse_python_suites(repo_root)
    shell_suites = parse_shell_suites(repo_root)
    errors: list[str] = []
    for section in (rust_unit, rust_integration, c_harness, swift_suites, python_suites, shell_suites):
        errors.extend(section.get("errors", []))
    return {
        "repo_root": str(repo_root),
        "rust_unit": rust_unit,
        "rust_integration": rust_integration,
        "c_harness": c_harness,
        "swift_suites": swift_suites,
        "python_suites": python_suites,
        "shell_suites": shell_suites,
        "errors": errors,
    }


def _integration_count(inventory: dict, filename: str) -> int:
    return inventory["rust_integration"]["files"].get(filename, {}).get("tests", 0)


def required_doc_tokens(inventory: dict) -> dict[str, list[str]]:
    unit = inventory["rust_unit"]["total"]
    abi = _integration_count(inventory, "ffi_abi_smoke.rs")
    unicode = _integration_count(inventory, "text_boundary_unicode.rs")
    runner = "bash Tools/run-fixture-tests.sh"
    sync_cmd = "python3 Tools/verify-sync-guards.py --repo-root ."
    ffi_cmd = "python3 Tools/check-ffi-contract.py --repo-root ."
    inventory_cmd = "python3 Tools/test-inventory.py --check-docs"
    surface_cmd = "python3 Tools/test-surface-inventory.py --repo-root ."
    return {
        "README.md": [
            f"Rust 測試 ({unit} 單元 + {abi} ABI + {unicode} Unicode)",
            "KeyKeyM2",
            "C ABI property harness",
            runner,
            sync_cmd,
            ffi_cmd,
            inventory_cmd,
            surface_cmd,
        ],
        "README.en.md": [
            f"Rust tests ({unit} unit + {abi} ABI + {unicode} Unicode)",
            "KeyKeyM2",
            "C ABI property harness",
            runner,
            sync_cmd,
            ffi_cmd,
            inventory_cmd,
            surface_cmd,
        ],
        "CONTRIBUTING.md": [
            f"{unit} 項",
            f"{abi} ABI",
            f"{unicode} Unicode",
            runner,
            sync_cmd,
            ffi_cmd,
            inventory_cmd,
            surface_cmd,
        ],
        "CONTRIBUTING.en.md": [
            f"{unit} unit",
            f"{abi} ABI",
            f"{unicode} Unicode",
            runner,
            sync_cmd,
            ffi_cmd,
            inventory_cmd,
            surface_cmd,
        ],
        "ReleaseNotes.md": [
            f"{unit} 項 Rust 核心單元測試",
            f"{unit} Rust unit tests",
        ],
        "docs/RELEASE_PROCEDURE.md": [
            "python3 Tools/test-inventory.py --check-docs",
            "python3 Tools/test-surface-inventory.py --repo-root .",
            "bash Tools/run-fixture-tests.sh",
            "python3 Tools/check-ffi-contract.py --repo-root .",
            f"{unit} Rust unit tests",
            f"{abi} ABI smoke tests",
            f"{unicode} Unicode boundary tests",
        ],
    }


def check_docs(repo_root: Path, inventory: dict) -> list[str]:
    errors: list[str] = []
    required = required_doc_tokens(inventory)
    for rel in DOC_FILES:
        path = repo_root / rel
        if not path.is_file():
            errors.append(f"{rel}: documented file is missing")
            continue
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for match in STALE_COUNT_RE.finditer(line):
                errors.append(
                    f"{rel}:{lineno}: stale test-count claim {match.group(1)!r} "
                    f"(current inventory has {inventory['rust_unit']['total']} Rust unit tests)"
                )
        normalized = re.sub(r"\s+", " ", text)
        for token in required[rel]:
            if token not in text and token not in normalized:
                errors.append(f"{rel}: missing documented claim token {token!r}")
    return errors


def print_summary(inventory: dict) -> None:
    unit = inventory["rust_unit"]
    integ = inventory["rust_integration"]
    swift = inventory["swift_suites"]
    python = inventory["python_suites"]
    shell = inventory["shell_suites"]
    c_files = inventory["c_harness"]["files"]
    print(
        "[PASS] Test inventory derived: "
        f"{unit['total']} Rust unit (#[ignore]: {unit['ignored']}), "
        f"{integ['total']} Rust integration, "
        f"{swift['count']} Swift suites ({swift['m2_suites']} M2, {swift['unique_ids']} unique IDs), "
        f"{python['count']} Python suites ({python['test_functions']} def test_ functions, {python['cases']} cases/groups), "
        f"{shell['count']} shell suites"
    )
    for filename, detail in integ["files"].items():
        print(f"  Rust integration {filename}: {detail['tests']} tests " f"(ignored={detail['ignored']})")
    for filename, detail in c_files.items():
        print(f"  C harness {filename}: {detail['cases']} cases ({detail['marker']})")
    for filename, detail in swift["files"].items():
        print(
            f"  Swift suite {filename}: {detail['sections']} sections, "
            f"{detail['expect_calls']} assertions"
        )
    for filename, detail in python["files"].items():
        if detail["test_functions"]:
            print(
                f"  Python suite {filename}: {detail['test_functions']} def test_ functions "
                f"(skipped={detail['skipped']})"
            )
        else:
            print(
                f"  Python suite {filename}: {detail['cases']} custom groups "
                f"({', '.join(detail['groups'])})"
            )
    for filename, detail in shell["files"].items():
        print(
            f"  Shell suite {filename}: {detail['case_invocations']} case invocations "
            f"({len(detail['case_helpers'])} helpers)"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Derive source-based test counts and optionally verify docs claims."
    )
    parser.add_argument("--repo-root", default=".", help="Repository root (default: .)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument(
        "--check-docs",
        action="store_true",
        help="Verify documented test counts/commands and reject stale claims",
    )
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    if not repo_root.is_dir():
        print(f"[FAIL] repository root does not exist: {repo_root}", file=sys.stderr)
        return 2
    inventory = derive_inventory(repo_root)
    doc_errors: list[str] = []
    if args.check_docs:
        doc_errors = check_docs(repo_root, inventory)
    all_errors = list(inventory["errors"]) + doc_errors
    if args.json:
        payload = dict(inventory)
        payload["check_docs"] = args.check_docs
        payload["doc_errors"] = doc_errors
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        if not all_errors:
            print_summary(inventory)
        for error in all_errors:
            print(f"[FAIL] {error}", file=sys.stderr)
        if not all_errors and args.check_docs:
            unit = inventory["rust_unit"]["total"]
            abi = _integration_count(inventory, "ffi_abi_smoke.rs")
            unicode = _integration_count(inventory, "text_boundary_unicode.rs")
            print(
                f"[PASS] Test inventory verified (documented counts match: "
                f"{unit} Rust unit, {abi} ABI, {unicode} Unicode)"
            )
    return 1 if all_errors else 0


if __name__ == "__main__":
    sys.exit(main())
