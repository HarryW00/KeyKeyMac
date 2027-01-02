#!/usr/bin/env python3
"""Static audit of the KeyKeyMac C ABI FFI contract.

Checks (standard library only, no network, offline):
1. `include/keykey_engine_ffi.h` declares exactly 61 unique `kk_*` symbols.
2. `EngineRust/src/ffi.rs` exports exactly the header symbol set via
   `extern "C" fn`.
3. Every exported `extern "C" fn kk_*` body is wrapped in `catch_unwind`.
4. `docs/FFI_CONTRACT.md` documents every header symbol and the required
   threading/ownership/panic/lock/lifetime/residual-limitation contract tokens.
5. `Tools/tests/kk_abi_property.c` has exactly one `KK_CASE` table entry per
   header symbol with distinct valid and malformed callbacks.
6. Every family has representative coverage in the Rust/C/Swift test layers.
7. Swift FFI call sites in `MacOS/Shared/KeyKeyEngineWrapper.swift` and
   `MacOS/Shared/KeyKeyWireDecoder.swift` are inside their owning lock region,
   except for the documented independent helper allowlist.

Exits 0 with `[PASS] FFI contract verified (61 symbols, lock audit ok)`; on
violation exits nonzero and prints `[FAIL] file:site: reason` lines.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

EXPECTED_SYMBOL_COUNT = 61

HEADER_PATH = "include/keykey_engine_ffi.h"
FFI_PATH = "EngineRust/src/ffi.rs"
DOCS_PATH = "docs/FFI_CONTRACT.md"
PROPERTY_PATH = "Tools/tests/kk_abi_property.c"
RUST_TEST_FILES = (
    "EngineRust/tests/ffi_abi_smoke.rs",
    "EngineRust/tests/text_boundary_unicode.rs",
)
C_SMOKE_PATH = "Tools/tests/kk_abi_smoke.c"
SWIFT_TEST_FILES = (
    "MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift",
    "MacOS/Tests/KeyKeyMacTests.swift",
    "MacOS/Tests/KeyKeyUpdaterTests.swift",
)
SWIFT_WRAPPER_PATH = "MacOS/Shared/KeyKeyEngineWrapper.swift"
SWIFT_DECODER_PATH = "MacOS/Shared/KeyKeyWireDecoder.swift"

# Independent helpers carry no shared mutable handle state and are permitted
# without a Swift lock (documented in docs/FFI_CONTRACT.md section 3.3).
INDEPENDENT_ALLOWLIST = frozenset(
    {
        "kk_bytes_free",
        "kk_sqlite_runtime_version",
        "kk_compose_bopomofo_keys",
    }
)

MEMORY_SYMBOLS = frozenset(INDEPENDENT_ALLOWLIST)

FAMILY_PREFIXES = {
    "runtime": "kk_runtime_",
    "session": "kk_session_",
    "phrase": "kk_phrase_",
    "plist": "kk_plist_",
}

FAMILY_PATTERNS = {
    "memory": (
        r"\bkk_bytes_free\b",
        r"\bkk_sqlite_runtime_version\b",
        r"\bkk_compose_bopomofo_keys\b",
    ),
    "runtime": (r"\bkk_runtime_",),
    "session": (r"\bkk_session_",),
    "phrase": (r"\bkk_phrase_",),
    "plist": (r"\bkk_plist_",),
}

# (token, matching mode, description). "ci" = case-insensitive substring,
# "exact" = case-sensitive substring, "word" = case-sensitive word boundary.
REQUIRED_DOC_TOKENS = (
    ("independent", "ci", "independent threading class"),
    ("caller-serialized", "ci", "caller-serialized threading class"),
    ("runtime-coupled", "ci", "runtime-coupled threading class"),
    ("per-handle", "ci", "per-handle serialized threading class"),
    ("catch_unwind", "exact", "panic containment catch_unwind rule"),
    ("panic", "ci", "panic containment semantics"),
    ("KkBytes", "exact", "KkBytes ownership/type contract"),
    ("kk_bytes_free", "exact", "KkBytes free rule"),
    ("exactly once", "ci", "single-free ownership rule"),
    ("ownership", "ci", "ownership rules"),
    ("lifetime", "ci", "handle lifetime rules"),
    ("precondition", "ci", "caller precondition rules"),
    ("UB", "word", "caller UB/precondition documentation"),
    ("NSRecursiveLock", "exact", "Swift NSRecursiveLock discipline"),
    ("KeyKeyPlistHandle", "exact", "Swift plist handle lock documentation"),
    ("KeyKeyPhraseBridge", "exact", "Swift phrase bridge lock documentation"),
    ("KeyKeyRuntime", "exact", "Swift runtime lock documentation"),
    ("allowlist", "ci", "independent helper allowlist documentation"),
    ("lock ordering", "ci", "Swift lock ordering rule"),
    ("Residual Limitations", "ci", "residual limitations section"),
)

C_KEYWORDS_OR_NULL = frozenset({"", "NULL", "null", "0", "nullptr", "NIL", "nil"})


def strip_comments_only(text: str, lang: str) -> str:
    """Replace comments with spaces, preserving strings, positions and newlines."""
    chars = list(text)
    n = len(text)
    i = 0

    def blank(start: int, end: int) -> None:
        for j in range(start, end):
            if chars[j] != "\n":
                chars[j] = " "

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            j = i + 2
            while j < n and text[j] != "\n":
                j += 1
            blank(i, j)
            i = j
            continue
        if ch == "/" and nxt == "*":
            depth = 1
            j = i + 2
            while j < n and depth > 0:
                if lang in ("rust", "swift") and text.startswith("/*", j):
                    depth += 1
                    j += 2
                    continue
                if text.startswith("*/", j):
                    depth -= 1
                    j += 2
                    continue
                j += 1
            blank(i, j)
            i = j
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
            i = j
            continue
        if ch == "'" and lang in ("c", "rust"):
            j = i + 1
            if j < n and text[j] == "\\":
                j += 2
                while j < n and text[j] != "'" and j - i < 12:
                    j += 1
            elif j < n:
                j += 1
            if j < n and text[j] == "'":
                i = j + 1
                continue
        i += 1
    return "".join(chars)


def mask_comments_and_strings(text: str, lang: str) -> str:
    """Replace comments and string/char literals with spaces (same length)."""
    chars = list(text)
    n = len(text)
    i = 0

    def blank(start: int, end: int) -> None:
        for j in range(start, end):
            if chars[j] != "\n":
                chars[j] = " "

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            j = i + 2
            while j < n and text[j] != "\n":
                j += 1
            blank(i, j)
            i = j
            continue
        if ch == "/" and nxt == "*":
            depth = 1
            j = i + 2
            while j < n and depth > 0:
                if lang in ("rust", "swift") and text.startswith("/*", j):
                    depth += 1
                    j += 2
                    continue
                if text.startswith("*/", j):
                    depth -= 1
                    j += 2
                    continue
                j += 1
            blank(i, j)
            i = j
            continue
        if lang == "swift" and text.startswith('"""', i):
            j = i + 3
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text.startswith('"""', j):
                    j += 3
                    break
                j += 1
            blank(i, j)
            i = j
            continue
        if lang == "swift" and ch == "#":
            j = i
            hashes = 0
            while j < n and text[j] == "#":
                hashes += 1
                j += 1
            if j < n and text[j] == '"':
                j += 1
                terminator = '"' + "#" * hashes
                end = text.find(terminator, j)
                j = n if end == -1 else end + len(terminator)
                blank(i, j)
                i = j
                continue
        if lang == "rust" and (ch == "r" or (ch == "b" and nxt == "r")):
            start = i
            j = i + (2 if ch == "b" else 1)
            hashes = 0
            while j < n and text[j] == "#":
                hashes += 1
                j += 1
            if j < n and text[j] == '"':
                j += 1
                terminator = '"' + "#" * hashes
                end = text.find(terminator, j)
                j = n if end == -1 else end + len(terminator)
                blank(start, j)
                i = j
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
            blank(i, j)
            i = j
            continue
        if lang == "c" and ch == "'":
            j = i + 1
            if j < n and text[j] == "\\":
                j += 2
                while j < n and text[j] != "'" and j - i < 12:
                    j += 1
            elif j < n:
                j += 1
            if j < n and text[j] == "'":
                blank(i, j + 1)
                i = j + 1
                continue
        if lang == "rust" and ch == "'":
            # Mask Rust character literals, but leave lifetimes like 'static alone.
            j = i + 1
            if j < n and text[j] == "\\":
                k = j + 2
                while k < n and text[k] != "'" and k - i < 12:
                    k += 1
                if k < n and text[k] == "'":
                    blank(i, k + 1)
                    i = k + 1
                    continue
            elif j + 1 < n and text[j + 1] == "'":
                blank(i, j + 2)
                i = j + 2
                continue
        i += 1
    return "".join(chars)


def line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, max(0, pos)) + 1


def brace_map(masked: str) -> tuple[dict[int, int], bool]:
    mapping: dict[int, int] = {}
    stack: list[int] = []
    balanced = True
    for index, ch in enumerate(masked):
        if ch == "{":
            stack.append(index)
        elif ch == "}":
            if stack:
                opening = stack.pop()
                mapping[opening] = index
            else:
                balanced = False
    if stack:
        balanced = False
    return mapping, balanced


class Audit:
    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root
        self.failures: list[str] = []

    def fail(self, rel_file: str, site: str, reason: str) -> None:
        self.failures.append(f"[FAIL] {rel_file}:{site}: {reason}")

    def read(self, rel: str) -> str | None:
        path = self.repo_root / rel
        try:
            if not path.is_file():
                self.fail(rel, "missing", "required file not found")
                return None
            return path.read_text(encoding="utf-8")
        except OSError as exc:  # pragma: no cover - surfaced as audit failure
            self.fail(rel, "unreadable", f"unable to read file: {exc}")
            return None

    def read_optional(self, rel: str) -> tuple[bool, str | None]:
        path = self.repo_root / rel
        if not path.is_file():
            return False, None
        try:
            return True, path.read_text(encoding="utf-8")
        except OSError as exc:
            self.fail(rel, "unreadable", f"unable to read file: {exc}")
            return True, None

    # ------------------------------------------------------------------
    # 1. Header symbol inventory
    # ------------------------------------------------------------------
    def audit_header(self, header_text: str) -> set[str]:
        masked = mask_comments_and_strings(header_text, "c")
        declarations = [
            match.group(1)
            for match in re.finditer(r"\b(kk_[a-z0-9_]+)\s*\(", masked)
        ]
        seen: set[str] = set()
        reported_duplicates: set[str] = set()
        for name in declarations:
            if name in seen and name not in reported_duplicates:
                reported_duplicates.add(name)
                self.fail(
                    HEADER_PATH,
                    name,
                    "duplicate kk_* declaration in C header",
                )
            seen.add(name)
        if len(declarations) != EXPECTED_SYMBOL_COUNT:
            self.fail(
                HEADER_PATH,
                "symbol-count",
                f"expected exactly {EXPECTED_SYMBOL_COUNT} kk_* declarations, "
                f"found {len(declarations)}",
            )
        return seen

    # ------------------------------------------------------------------
    # 2. Export parity and 3. catch_unwind containment
    # ------------------------------------------------------------------
    def audit_exports(self, ffi_text: str, header_symbols: set[str]) -> set[str]:
        comments_stripped = strip_comments_only(ffi_text, "rust")
        masked = mask_comments_and_strings(ffi_text, "rust")
        braces, braces_balanced = brace_map(masked)
        if not braces_balanced:
            self.fail(FFI_PATH, "braces", "unbalanced braces in Rust FFI source")

        export_matches = []
        for match in re.finditer(
            r'extern\s+"C"\s+fn\s+([A-Za-z_][A-Za-z0-9_]*)', comments_stripped
        ):
            if match.start() < len(masked) and masked[match.start()] != " ":
                export_matches.append((match.group(1), match))

        export_names = [name for name, _ in export_matches]
        export_symbols = set(export_names)
        reported_duplicates: set[str] = set()
        for name in export_names:
            if export_names.count(name) > 1 and name not in reported_duplicates:
                reported_duplicates.add(name)
                self.fail(FFI_PATH, name, 'duplicate extern "C" export')

        for name in sorted(header_symbols - export_symbols):
            self.fail(
                FFI_PATH,
                name,
                "declared in include/keykey_engine_ffi.h but missing "
                'extern "C" export',
            )
        for name in sorted(export_symbols - header_symbols):
            self.fail(
                HEADER_PATH,
                name,
                f"exported by {FFI_PATH} but missing from the C header",
            )

        for name, match in export_matches:
            if not name.startswith("kk_"):
                continue
            open_brace = masked.find("{", match.end())
            if open_brace == -1 or open_brace not in braces:
                self.fail(
                    FFI_PATH,
                    name,
                    "unable to parse extern \"C\" function body braces",
                )
                continue
            close_brace = braces[open_brace]
            body = masked[open_brace : close_brace + 1]
            if "catch_unwind" not in body:
                self.fail(
                    FFI_PATH,
                    name,
                    "extern \"C\" export body lacks catch_unwind panic containment",
                )
        return export_symbols

    # ------------------------------------------------------------------
    # 4. Contract documentation coverage
    # ------------------------------------------------------------------
    def audit_docs(self, docs_text: str, header_symbols: set[str]) -> None:
        for name in sorted(header_symbols):
            if not re.search(rf"\b{re.escape(name)}\b", docs_text):
                self.fail(
                    DOCS_PATH,
                    name,
                    "symbol missing from FFI contract documentation",
                )
        lower_docs = docs_text.lower()
        for token, mode, description in REQUIRED_DOC_TOKENS:
            if mode == "exact":
                present = token in docs_text
            elif mode == "word":
                present = re.search(rf"\b{re.escape(token)}\b", docs_text) is not None
            else:
                present = token.lower() in lower_docs
            if not present:
                self.fail(
                    DOCS_PATH,
                    token,
                    f"missing required {description} token '{token}'",
                )

    # ------------------------------------------------------------------
    # 5. C property harness per-symbol coverage
    # ------------------------------------------------------------------
    def audit_property_table(
        self, property_text: str, header_symbols: set[str]
    ) -> None:
        comments_stripped = strip_comments_only(property_text, "c")
        masked = mask_comments_and_strings(property_text, "c")
        case_re = re.compile(
            r"KK_CASE\s*\(\s*(kk_[a-z0-9_]+)\s*,\s*\"([^\"]*)\"\s*,\s*"
            r"([^,]*?)\s*,\s*([^)]*?)\s*\)"
        )
        entries: list[tuple[str, str, str, str]] = []
        for match in case_re.finditer(comments_stripped):
            if match.start() < len(masked) and masked[match.start()] == " ":
                continue
            entries.append(
                (
                    match.group(1),
                    match.group(2).strip(),
                    match.group(3).strip(),
                    match.group(4).strip(),
                )
            )

        if len(entries) != EXPECTED_SYMBOL_COUNT:
            self.fail(
                PROPERTY_PATH,
                "symbol-table",
                f"expected {EXPECTED_SYMBOL_COUNT} KK_CASE entries, found {len(entries)}",
            )

        seen: dict[str, int] = {}
        for symbol, family, valid_fn, malformed_fn in entries:
            if symbol in seen:
                seen[symbol] += 1
                self.fail(
                    PROPERTY_PATH,
                    symbol,
                    "duplicate KK_CASE table entry",
                )
                continue
            seen[symbol] = 1
            if symbol not in header_symbols:
                self.fail(
                    PROPERTY_PATH,
                    symbol,
                    "KK_CASE entry names a symbol not declared in the C header",
                )
            expected_family = self.family_of(symbol)
            if expected_family is not None and family != expected_family:
                self.fail(
                    PROPERTY_PATH,
                    symbol,
                    f"KK_CASE family '{family}' does not match expected "
                    f"family '{expected_family}'",
                )
            if valid_fn in C_KEYWORDS_OR_NULL:
                self.fail(
                    PROPERTY_PATH,
                    symbol,
                    "KK_CASE entry is missing a valid-path callback",
                )
            if malformed_fn in C_KEYWORDS_OR_NULL:
                self.fail(
                    PROPERTY_PATH,
                    symbol,
                    "KK_CASE entry is missing a malformed/extreme/ownership callback",
                )
            if valid_fn not in C_KEYWORDS_OR_NULL and valid_fn == malformed_fn:
                self.fail(
                    PROPERTY_PATH,
                    symbol,
                    "KK_CASE valid and malformed callbacks must be distinct",
                )

        for symbol in sorted(header_symbols - set(seen)):
            self.fail(
                PROPERTY_PATH,
                symbol,
                "missing KK_CASE valid + malformed coverage for header symbol",
            )

    @staticmethod
    def family_of(symbol: str) -> str | None:
        if symbol in MEMORY_SYMBOLS:
            return "memory"
        for family, prefix in FAMILY_PREFIXES.items():
            if symbol.startswith(prefix):
                return family
        return None

    # ------------------------------------------------------------------
    # 6. Rust / C / Swift family coverage
    # ------------------------------------------------------------------
    def _family_present(self, masked_text: str, family: str) -> bool:
        return any(
            re.search(pattern, masked_text) for pattern in FAMILY_PATTERNS[family]
        )

    def audit_family_coverage(self) -> None:
        rust_texts: list[tuple[str, str]] = []
        for rel in RUST_TEST_FILES:
            text = self.read(rel)
            if text is not None:
                rust_texts.append((rel, mask_comments_and_strings(text, "rust")))

        swift_texts: list[tuple[str, str]] = []
        for index, rel in enumerate(SWIFT_TEST_FILES):
            if index == 0:
                # The M2 boundary suite is mandatory.
                text = self.read(rel)
            else:
                # Other Swift test files are "as applicable" and may legitimately
                # be absent in minimal fixtures.
                exists, text = self.read_optional(rel)
                if not exists:
                    continue
            if text is not None:
                swift_texts.append((rel, mask_comments_and_strings(text, "swift")))

        c_text = self.read(C_SMOKE_PATH)
        c_masked = (
            mask_comments_and_strings(c_text, "c") if c_text is not None else ""
        )

        for family in ("memory", "runtime", "session", "phrase", "plist"):
            if rust_texts and not any(
                self._family_present(text, family) for _, text in rust_texts
            ):
                self.fail(
                    RUST_TEST_FILES[0],
                    family,
                    f"no Rust ABI/Unicode integration test covers the '{family}' family",
                )
            if swift_texts and not any(
                self._family_present(text, family) for _, text in swift_texts
            ):
                self.fail(
                    SWIFT_TEST_FILES[0],
                    family,
                    f"no Swift boundary/misuse test covers the '{family}' family",
                )
            if c_text is not None and not self._family_present(c_masked, family):
                self.fail(
                    C_SMOKE_PATH,
                    family,
                    f"no C ABI smoke test covers the '{family}' family",
                )

    # ------------------------------------------------------------------
    # 7. Swift FFI lock discipline
    # ------------------------------------------------------------------
    def audit_swift_lock_file(self, rel: str) -> None:
        source = self.read(rel)
        if source is None:
            return
        masked = mask_comments_and_strings(source, "swift")
        braces, braces_balanced = brace_map(masked)
        if not braces_balanced:
            self.fail(rel, "braces", "unbalanced braces in Swift source")
            return

        call_re = re.compile(r"\b(kk_[a-z0-9_]+)\s*\(")
        calls = [
            (match.group(1), match.start())
            for match in call_re.finditer(masked)
        ]
        if not calls:
            return

        lock_event_re = re.compile(
            r"(?P<recv>[A-Za-z_][A-Za-z0-9_]*(?:\s*\.\s*[A-Za-z_][A-Za-z0-9_]*)*)"
            r"\s*\.\s*(?P<kind>lock|unlock)\s*\(\s*\)"
        )

        def valid_lock_receiver(receiver: str) -> bool:
            last = receiver.replace(" ", "").split(".")[-1]
            return last == "lock" or last == "bridgeLock" or last.endswith("Lock")

        lock_events: list[tuple[int, int, str]] = []
        for match in lock_event_re.finditer(masked):
            receiver = match.group("recv")
            if not valid_lock_receiver(receiver):
                continue
            delta = 1 if match.group("kind") == "lock" else -1
            lock_events.append((match.start(), delta, receiver.replace(" ", "")))

        # Deferred unlocks fire at the end of the enclosing lexical scope.
        all_brace_scopes = sorted(
            ((opening, closing) for opening, closing in braces.items()),
            key=lambda pair: pair[0],
        )
        deferred_unlock_positions: dict[int, int] = {}
        for match in re.finditer(r"\bdefer\s*\{", masked):
            defer_start = match.start()
            defer_open = match.end() - 1
            defer_close = braces.get(defer_open)
            if defer_close is None:
                continue
            enclosing_close = None
            best_open = -1
            for opening, closing in all_brace_scopes:
                if opening < defer_start < closing and opening > best_open:
                    best_open = opening
                    enclosing_close = closing
            release_pos = enclosing_close if enclosing_close is not None else defer_close
            for pos, delta, receiver in lock_events:
                if delta == -1 and defer_open < pos < defer_close:
                    deferred_unlock_positions[pos] = release_pos

        # Extract function, initializer, deinitializer, and computed property
        # scopes. Closures inside a method inherit the enclosing method's
        # simulated lock state because we only partition by these scopes.
        modifiers = (
            r"(?:(?:public|private|fileprivate|internal|open|static|class|final|"
            r"override|mutating|nonmutating|required|convenience|indirect|lazy|"
            r"weak|unowned|dynamic)\s+)*"
        )
        attributes = r"(?:@[A-Za-z_][A-Za-z0-9_]*(?:\([^)\n]*\))?\s*\n?\s*)*"
        decl_re = re.compile(
            r"(?m)^[ \t]*"
            + attributes
            + modifiers
            + r"(?:func\s+(?P<func>[A-Za-z_][A-Za-z0-9_]*)\s*"
            r"(?:<[^>{\n]*>)?\s*\(|"
            r"(?P<init>init\??)\s*\(|"
            r"(?P<deinit>deinit)\b|"
            r"var\s+(?P<prop>[A-Za-z_][A-Za-z0-9_]*)\s*:\s*[^={\n]+?\{)"
        )
        scopes: list[tuple[int, int, str]] = []
        for match in decl_re.finditer(masked):
            if match.group("prop"):
                open_brace = match.end() - 1
                kind = "var"
                name = match.group("prop")
            elif match.group("func"):
                kind = "func"
                name = match.group("func")
                open_brace = self._find_swift_body_brace(masked, match.end())
            elif match.group("init"):
                kind = "init"
                name = match.group("init")
                open_brace = self._find_swift_body_brace(masked, match.end())
            else:
                kind = "deinit"
                name = "deinit"
                open_brace = masked.find("{", match.end())
            if open_brace == -1 or open_brace not in braces:
                if kind in ("func", "init", "deinit", "var"):
                    self.fail(
                        rel,
                        name,
                        f"unable to parse Swift {kind} body braces near line "
                        f"{line_number(masked, match.start())}",
                    )
                continue
            close_brace = braces[open_brace]
            scopes.append((open_brace, close_brace, f"{kind} {name}"))

        def scope_for_call(pos: int) -> tuple[int, int, str] | None:
            best = None
            best_open = -1
            for opening, closing, label in scopes:
                if opening < pos < closing and opening > best_open:
                    best_open = opening
                    best = (opening, closing, label)
            return best

        calls_by_scope: dict[int, list[tuple[str, int]]] = {}
        scope_index = {opening: (closing, label) for opening, closing, label in scopes}
        for symbol, pos in calls:
            if symbol in INDEPENDENT_ALLOWLIST:
                continue
            scope = scope_for_call(pos)
            line = line_number(masked, pos)
            if scope is None:
                self.fail(
                    rel,
                    symbol,
                    f"line {line}: kk_* call outside a locked function/property scope",
                )
                continue
            opening, _, label = scope
            calls_by_scope.setdefault(opening, []).append((symbol, pos))

        for opening, scope_calls in sorted(calls_by_scope.items()):
            closing, label = scope_index[opening]
            events: list[tuple[int, int, str]] = []
            for pos, delta, receiver in lock_events:
                if not (opening <= pos <= closing):
                    continue
                if delta == -1 and pos in deferred_unlock_positions:
                    release_pos = min(deferred_unlock_positions[pos], closing)
                    events.append((release_pos, -1, receiver))
                else:
                    events.append((pos, delta, receiver))
            events.sort(key=lambda item: (item[0], -item[1]))
            active: dict[str, int] = {}
            event_index = 0
            balance_reported = False
            for symbol, call_pos in sorted(scope_calls, key=lambda item: item[1]):
                while event_index < len(events) and events[event_index][0] <= call_pos:
                    _, delta, receiver = events[event_index]
                    active[receiver] = active.get(receiver, 0) + delta
                    if active[receiver] < 0 and not balance_reported:
                        balance_reported = True
                        self.fail(
                            rel,
                            symbol,
                            f"line {line_number(masked, events[event_index][0])}: "
                            f"unbalanced lock/unlock in {label}",
                        )
                    event_index += 1
                active_receivers = [
                    receiver for receiver, count in active.items() if count > 0
                ]
                family = self.family_of(symbol)
                expected_receiver = None
                if family == "phrase":
                    expected_receiver = "bridgeLock"
                elif family in ("plist", "runtime", "session"):
                    expected_receiver = "lock"
                if not active_receivers:
                    self.fail(
                        rel,
                        symbol,
                        f"line {line_number(masked, call_pos)}: "
                        f"call to {symbol} outside its lock region in {label}",
                    )
                elif expected_receiver is not None and not any(
                    receiver.split(".")[-1] == expected_receiver
                    for receiver in active_receivers
                ):
                    self.fail(
                        rel,
                        symbol,
                        f"line {line_number(masked, call_pos)}: "
                        f"{symbol} is not protected by the expected "
                        f"'{expected_receiver}' lock in {label}",
                    )
            while event_index < len(events):
                _, delta, receiver = events[event_index]
                active[receiver] = active.get(receiver, 0) + delta
                if active[receiver] < 0 and not balance_reported:
                    balance_reported = True
                    self.fail(
                        rel,
                        label.replace(" ", "-"),
                        f"line {line_number(masked, events[event_index][0])}: "
                        f"unbalanced lock/unlock in {label}",
                    )
                event_index += 1
            if not balance_reported and any(count != 0 for count in active.values()):
                self.fail(
                    rel,
                    label.replace(" ", "-"),
                    f"line {line_number(masked, opening)}: unbalanced lock/unlock "
                    f"in {label}",
                )

    @staticmethod
    def _find_swift_body_brace(masked: str, start: int) -> int:
        depth = 1  # Starting just after the declaration's opening '('.
        i = start
        n = len(masked)
        while i < n:
            ch = masked[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "{" and depth <= 0:
                return i
            i += 1
        return -1

    # ------------------------------------------------------------------
    def run(self) -> int:
        header_text = self.read(HEADER_PATH)
        ffi_text = self.read(FFI_PATH)
        docs_text = self.read(DOCS_PATH)
        property_text = self.read(PROPERTY_PATH)

        header_symbols: set[str] = set()
        if header_text is not None:
            header_symbols = self.audit_header(header_text)
        if ffi_text is not None:
            self.audit_exports(ffi_text, header_symbols)
        if docs_text is not None:
            self.audit_docs(docs_text, header_symbols)
        if property_text is not None:
            self.audit_property_table(property_text, header_symbols)
        self.audit_family_coverage()
        self.audit_swift_lock_file(SWIFT_WRAPPER_PATH)
        self.audit_swift_lock_file(SWIFT_DECODER_PATH)

        if self.failures:
            for message in self.failures:
                print(message, file=sys.stderr)
            print(
                f"[FAIL] FFI contract verification failed ({len(self.failures)} issue(s))",
                file=sys.stderr,
            )
            return 1
        print("[PASS] FFI contract verified (61 symbols, lock audit ok)")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Static KeyKeyMac FFI contract/parity/panic-containment/docs/"
            "test-coverage/Swift-lock audit (stdlib only, offline)."
        )
    )
    parser.add_argument(
        "--repo-root",
        default=".",
        help="Repository root containing include/, EngineRust/, MacOS/, Tools/, docs/ (default: cwd)",
    )
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root).resolve()
    if not repo_root.is_dir():
        print(f"[ERROR] Repository root not found: {repo_root}", file=sys.stderr)
        return 1
    return Audit(repo_root).run()


if __name__ == "__main__":
    raise SystemExit(main())
