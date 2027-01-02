#!/usr/bin/env python3
"""Fixture tests for Tools/release/keykey-update-auth.swift and docs/KEY_CUSTODY.md.

Compiles the offline Swift tool once into a temporary directory, then exercises
keygen / fingerprint / sign / verify using ephemeral runtime keys in temp dirs
(no network, no committed key material). Exits nonzero with [FAIL] diagnostics
on any failure and [PASS] on success.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = TOOLS_DIR.parent
TOOL = TOOLS_DIR / "release" / "keykey-update-auth.swift"
CUSTODY_DOC = REPO_ROOT / "docs" / "KEY_CUSTODY.md"

OWNER = "example-org"
REPO = "ExampleRepo"
VERSION = "1.2.3"
TAG = "v1.2.3"
ASSET = "KeyKeyMac-1.2.3.pkg"

STATEMENT_KEYS = [
    "algorithm",
    "channel",
    "installer_asset",
    "installer_sha256",
    "key_fingerprint",
    "manifest_asset",
    "manifest_sha256",
    "signature",
    "tag",
    "version",
]

failures: list[str] = []
checks = 0

_UNSET = object()


def check(condition: bool, message: str) -> bool:
    global checks
    checks += 1
    if not condition:
        failures.append(message)
    return bool(condition)


def finish() -> int:
    if failures:
        print(
            f"[FAIL] Update authenticity tooling ({len(failures)} issue(s), {checks} checks):",
            file=sys.stderr,
        )
        for failure in failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1
    print(f"[PASS] Update authenticity tooling ({checks} checks)")
    return 0


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def run_tool(binary: Path, *args, cwd=None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [str(binary), *[str(a) for a in args]],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
            timeout=30,
            cwd=str(cwd) if cwd is not None else None,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess([str(binary), *map(str, args)], 124, "", "[ERROR] timed out\n")


def compile_tool(tmp_root: Path) -> Path | None:
    binary = tmp_root / "keykey-update-auth-bin"
    try:
        proc = subprocess.run(
            [
                "swiftc",
                "-O",
                "-framework",
                "Foundation",
                "-framework",
                "CryptoKit",
                str(TOOL),
                "-o",
                str(binary),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError:
        failures.append("swiftc not found; cannot compile keykey-update-auth.swift")
        return None
    except subprocess.TimeoutExpired:
        failures.append("swiftc timed out compiling keykey-update-auth.swift")
        return None
    if proc.returncode != 0:
        failures.append(f"swiftc failed: {proc.stderr.strip()[:400]}")
        return None
    return binary


def parse_keygen_output(stdout: str) -> tuple[str | None, str | None]:
    pub = re.search(r"^public_key_base64=([A-Za-z0-9+/=]+)$", stdout, re.MULTILINE)
    fp = re.search(r"^key_fingerprint=([0-9a-f]{64})$", stdout, re.MULTILINE)
    return (pub.group(1) if pub else None, fp.group(1) if fp else None)


def secret_forms(private_bytes: bytes) -> list[bytes]:
    return [
        private_bytes,
        private_bytes.hex().encode("ascii"),
        private_bytes.hex().upper().encode("ascii"),
        base64.b64encode(private_bytes),
    ]


def output_leaks_private(result: subprocess.CompletedProcess, private_bytes: bytes) -> bool:
    blob = (result.stdout + result.stderr).encode("utf-8", errors="surrogateescape")
    return any(form in blob for form in secret_forms(private_bytes))


def dir_snapshot(path: Path) -> list[str]:
    return sorted(p.name for p in path.iterdir())


class Ctx:
    def __init__(self, tmp_root: Path, binary: Path) -> None:
        self.tmp_root = tmp_root
        self.binary = binary
        self.home = tmp_root / "home"
        self.fixtures = tmp_root / "fixtures"
        self.outputs = tmp_root / "outputs"
        self.variants = tmp_root / "variants"
        self.sign_fail_dir = tmp_root / "sign-fail"
        for directory in (
            self.home,
            self.fixtures,
            self.outputs,
            self.variants,
            self.sign_fail_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self.key_path = self.home / "update-auth.key"
        self.priv_bytes = b""
        self.pub_b64 = ""
        self.fingerprint = ""
        self.asset = ASSET
        self.installer_path = self.fixtures / ASSET
        self.sums_path = self.fixtures / "SHA256SUMS.txt"
        self.statement_path = self.fixtures / "KeyKeyMac-UpdateAuth.json"
        self.statement_bytes = b""

    def run(self, *args, cwd=None) -> subprocess.CompletedProcess:
        return run_tool(self.binary, *args, cwd=cwd)

    def verify_args(
        self,
        statement,
        *,
        pub_b64=_UNSET,
        pub_file=_UNSET,
        manifest=_UNSET,
        installer=_UNSET,
        owner=OWNER,
        repo=REPO,
        tag=TAG,
        version=VERSION,
    ) -> list:
        args: list = ["verify", "--statement", str(statement)]
        if pub_b64 is _UNSET and pub_file is _UNSET:
            args += ["--public-key-base64", self.pub_b64]
        else:
            if pub_b64 is not _UNSET:
                args += ["--public-key-base64", str(pub_b64)]
            if pub_file is not _UNSET:
                args += ["--public-key-file", str(pub_file)]
        args += [
            "--manifest",
            str(self.sums_path if manifest is _UNSET else manifest),
            "--installer",
            str(self.installer_path if installer is _UNSET else installer),
            "--owner",
            owner,
            "--repo",
            repo,
            "--tag",
            tag,
            "--version",
            version,
        ]
        return args

    def verify(self, statement, **kwargs) -> subprocess.CompletedProcess:
        return self.run(*self.verify_args(statement, **kwargs))


def sign_args(
    ctx: Ctx,
    output,
    *,
    key=_UNSET,
    sums=_UNSET,
    installer_file=_UNSET,
    asset=_UNSET,
    owner=OWNER,
    repo=REPO,
    tag=TAG,
    version=VERSION,
    extra=(),
) -> list:
    args: list = [
        "sign",
        "--key",
        str(ctx.key_path if key is _UNSET else key),
        "--owner",
        owner,
        "--repo",
        repo,
        "--tag",
        tag,
        "--version",
        version,
        "--installer-asset",
        ctx.asset if asset is _UNSET else asset,
        "--sums",
        str(ctx.sums_path if sums is _UNSET else sums),
        "--output",
        str(output),
    ]
    if installer_file is _UNSET:
        args += ["--installer-file", str(ctx.installer_path)]
    elif installer_file is not None:
        args += ["--installer-file", str(installer_file)]
    args += list(extra)
    return args


def expect_failure(
    ctx: Ctx | None,
    result: subprocess.CompletedProcess,
    label: str,
    *,
    check_error_marker: bool = True,
) -> None:
    check(
        result.returncode != 0,
        f"{label}: expected nonzero exit, got 0 (stdout={result.stdout.strip()[:140]!r})",
    )
    if check_error_marker:
        check(
            "[ERROR]" in result.stderr,
            f"{label}: expected [ERROR] diagnostic on stderr, got {result.stderr.strip()[:140]!r}",
        )
    check("[OK]" not in result.stdout, f"{label}: failure path must not print [OK]")
    if ctx is not None and ctx.priv_bytes:
        check(
            not output_leaks_private(result, ctx.priv_bytes),
            f"{label}: output leaked private key material",
        )


def canonical_from_fields(fields: dict, order=None) -> bytes:
    keys = order if order is not None else STATEMENT_KEYS
    body = "{" + ",".join(f'"{k}":"{fields[k]}"' for k in keys) + "}"
    return (body + "\n").encode("utf-8")


def write_valid_release_fixture(ctx: Ctx, installer_bytes: bytes = b"keykey-installer-bytes") -> None:
    ctx.installer_path.write_bytes(installer_bytes)
    extra_digest = sha256_hex(b"extra-dmg-bytes")
    installer_digest = sha256_hex(installer_bytes)
    ctx.sums_path.write_text(
        f"{extra_digest}  KeyKeyMac-1.2.3-Universal.dmg\n"
        f"{installer_digest}  {ASSET}\n",
        encoding="utf-8",
    )


def run_keygen_tests(ctx: Ctx) -> bool:
    key_path = ctx.key_path
    result = ctx.run("keygen", "--key", key_path)
    pub_b64, fp = parse_keygen_output(result.stdout)
    if not check(
        result.returncode == 0 and key_path.is_file() and pub_b64 is not None and fp is not None,
        f"keygen setup failed: rc={result.returncode} stderr={result.stderr.strip()[:200]!r}",
    ):
        return False
    ctx.pub_b64 = pub_b64
    ctx.fingerprint = fp
    ctx.priv_bytes = key_path.read_bytes()
    raw_priv = ctx.priv_bytes
    raw_pub = base64.b64decode(pub_b64, validate=True)

    check(len(raw_priv) == 32, f"keygen: private key file must be 32 bytes, got {len(raw_priv)}")
    check(len(raw_pub) == 32, f"keygen: public key must decode to 32 bytes, got {len(raw_pub)}")
    mode = stat.S_IMODE(key_path.stat().st_mode)
    check(mode == 0o600, f"keygen: key file mode must be 0600, got {oct(mode)}")
    check(re.fullmatch(r"[0-9a-f]{64}", fp) is not None, "keygen: fingerprint must be 64 lowercase hex")
    check(fp == sha256_hex(raw_pub), "keygen: fingerprint must equal SHA-256 of the raw public key")
    check(
        not output_leaks_private(result, raw_priv),
        "keygen: stdout/stderr leaked private key bytes",
    )
    check(
        "private_key" not in result.stdout and "PRIVATE" not in result.stdout,
        "keygen: stdout must not mention or print private key material",
    )

    # Refuse overwriting an existing key file; bytes must remain unchanged.
    original_bytes = key_path.read_bytes()
    again = ctx.run("keygen", "--key", key_path)
    expect_failure(ctx, again, "keygen existing file")
    check(key_path.read_bytes() == original_bytes, "keygen existing file: original key bytes were modified")

    # Repo/dist/build guards (no files may be created).
    guarded_paths = [
        (REPO_ROOT / "kk-t1.3-should-not-exist.key", "repo root direct"),
        (REPO_ROOT / "dist" / "kk-t1.3-should-not-exist.key", "repo dist"),
        (REPO_ROOT / "build" / "kk-t1.3-should-not-exist.key", "repo build"),
        (ctx.tmp_root / "dist" / "kk-should-not-exist.key", "temp dist"),
        (ctx.tmp_root / "build" / "kk-should-not-exist.key", "temp build"),
    ]
    for path, label in guarded_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        res = ctx.run("keygen", "--key", path)
        expect_failure(ctx, res, f"keygen refuses {label} path")
        if path.exists():
            failures.append(f"keygen {label} path: tool created forbidden file {path}")
            path.unlink()
    # Relative path from repo root must also be refused.
    rel_repo_key = REPO_ROOT / "kk-t1.3-should-not-exist-rel.key"
    if rel_repo_key.exists():
        rel_repo_key.unlink()
    res = ctx.run("keygen", "--key", "kk-t1.3-should-not-exist-rel.key", cwd=REPO_ROOT)
    expect_failure(ctx, res, "keygen refuses relative repo-root path")
    if rel_repo_key.exists():
        failures.append("keygen relative repo-root path: tool created forbidden file")
        rel_repo_key.unlink()
    # Relative traversal into a dist directory from a sibling cwd.
    traversal_dir = ctx.tmp_root / "dist"
    traversal_dir.mkdir(parents=True, exist_ok=True)
    traversal_target = traversal_dir / "traversal.key"
    res = ctx.run("keygen", "--key", "../dist/traversal.key", cwd=ctx.home)
    expect_failure(ctx, res, "keygen refuses relative ../dist traversal")
    if traversal_target.exists():
        failures.append("keygen ../dist traversal: tool created forbidden file")
        traversal_target.unlink()

    # Missing parent directory fails clearly and creates nothing.
    missing_parent_key = ctx.tmp_root / "missing-dir" / "key.bin"
    res = ctx.run("keygen", "--key", missing_parent_key)
    expect_failure(ctx, res, "keygen missing parent directory")
    check(not missing_parent_key.exists(), "keygen missing parent: must not create parent or key file")

    # Path with spaces and CJK characters is supported outside repo/dist/build.
    spaced_dir = ctx.tmp_root / "密鑰 key dir"
    spaced_dir.mkdir(parents=True, exist_ok=True)
    spaced_key = spaced_dir / "signing key 密鑰.key"
    res = ctx.run("keygen", "--key", spaced_key)
    check(res.returncode == 0, f"keygen spaces/CJK path failed: {res.stderr.strip()[:160]!r}")
    if res.returncode == 0:
        check(spaced_key.is_file(), "keygen spaces/CJK path: key file missing")
        check(spaced_key.stat().st_size == 32, "keygen spaces/CJK path: key file must be 32 bytes")
        check(
            stat.S_IMODE(spaced_key.stat().st_mode) == 0o600,
            "keygen spaces/CJK path: key file mode must be 0600",
        )
        sp_pub, sp_fp = parse_keygen_output(res.stdout)
        check(sp_pub is not None and sp_fp == sha256_hex(base64.b64decode(sp_pub)), "keygen spaces/CJK output invalid")
        check(not output_leaks_private(res, spaced_key.read_bytes()), "keygen spaces/CJK leaked private bytes")
    return True


def run_fingerprint_tests(ctx: Ctx) -> None:
    # Stable lowercase 64-hex, identical to keygen output and independent derivation.
    first = ctx.run("fingerprint", "--key", ctx.key_path)
    check(first.returncode == 0, f"fingerprint --key failed: {first.stderr.strip()[:160]!r}")
    fp = first.stdout.strip()
    check(re.fullmatch(r"[0-9a-f]{64}", fp) is not None, f"fingerprint must be 64 lowercase hex, got {fp!r}")
    check(fp == ctx.fingerprint, "fingerprint --key must match keygen printed fingerprint")
    second = ctx.run("fingerprint", "--key", ctx.key_path)
    check(second.returncode == 0 and second.stdout.strip() == fp, "fingerprint must be stable across runs")

    from_b64 = ctx.run("fingerprint", "--public-key-base64", ctx.pub_b64)
    check(
        from_b64.returncode == 0 and from_b64.stdout.strip() == fp,
        "fingerprint --public-key-base64 must match key-file fingerprint",
    )

    raw_pub = base64.b64decode(ctx.pub_b64)
    raw_pub_file = ctx.home / "update-auth.pub"
    raw_pub_file.write_bytes(raw_pub)
    from_raw_file = ctx.run("fingerprint", "--public-key-file", raw_pub_file)
    check(
        from_raw_file.returncode == 0 and from_raw_file.stdout.strip() == fp,
        "fingerprint --public-key-file must match raw public key fingerprint",
    )
    b64_pub_file = ctx.home / "update-auth.pub.b64"
    b64_pub_file.write_text(ctx.pub_b64 + "\n", encoding="utf-8")
    from_b64_file = ctx.run("fingerprint", "--public-key-file", b64_pub_file)
    check(
        from_b64_file.returncode == 0 and from_b64_file.stdout.strip() == fp,
        "fingerprint --public-key-file must accept base64 text",
    )

    # Negative cases.
    short_key = ctx.home / "short.key"
    short_key.write_bytes(b"x" * 31)
    long_key = ctx.home / "long.key"
    long_key.write_bytes(b"x" * 33)
    expect_failure(ctx, ctx.run("fingerprint", "--key", short_key), "fingerprint 31-byte key file")
    expect_failure(ctx, ctx.run("fingerprint", "--key", long_key), "fingerprint 33-byte key file")
    expect_failure(ctx, ctx.run("fingerprint", "--key", ctx.home / "missing.key"), "fingerprint missing key file")
    expect_failure(ctx, ctx.run("fingerprint", "--public-key-base64", "not-base64!!!"), "fingerprint non-base64")
    expect_failure(ctx, ctx.run("fingerprint", "--public-key-base64", "AAAA"), "fingerprint wrong base64 length")
    expect_failure(ctx, ctx.run("fingerprint", "--public-key-base64", ctx.pub_b64.rstrip("=")), "fingerprint missing padding")
    expect_failure(
        ctx,
        ctx.run("fingerprint", "--public-key-base64", ctx.pub_b64[:8] + " " + ctx.pub_b64[8:]),
        "fingerprint whitespace in base64",
    )
    url_safe = base64.urlsafe_b64encode(bytes([0xFB, 0xFF]) * 16).decode("ascii")
    check("-" in url_safe or "_" in url_safe, "test setup: expected URL-safe chars in sample key")
    expect_failure(ctx, ctx.run("fingerprint", "--public-key-base64", url_safe), "fingerprint URL-safe base64")
    expect_failure(
        ctx,
        ctx.run("fingerprint", "--key", ctx.key_path, "--public-key-base64", ctx.pub_b64),
        "fingerprint both --key and --public-key-base64",
    )
    expect_failure(ctx, ctx.run("fingerprint"), "fingerprint no inputs")
    # Private key path inside repo is refused even for read-only fingerprint.
    expect_failure(
        ctx,
        ctx.run("fingerprint", "--key", REPO_ROOT / "kk-t1.3-no-key.key"),
        "fingerprint repo-root key path",
    )


def run_sign_tests(ctx: Ctx) -> None:
    write_valid_release_fixture(ctx)
    installer_bytes = ctx.installer_path.read_bytes()
    installer_digest = sha256_hex(installer_bytes)
    manifest_bytes = ctx.sums_path.read_bytes()
    manifest_digest = sha256_hex(manifest_bytes)

    result = ctx.run(*sign_args(ctx, ctx.statement_path))
    check(result.returncode == 0, f"sign valid failed: {result.stderr.strip()[:200]!r}")
    check(ctx.statement_path.is_file(), "sign valid: output statement file missing")
    if not ctx.statement_path.is_file():
        return
    check(not output_leaks_private(result, ctx.priv_bytes), "sign valid: output leaked private key material")
    check(f"key_fingerprint={ctx.fingerprint}" in result.stdout, "sign valid: summary missing fingerprint")
    check(f"tag={TAG}" in result.stdout and f"version={VERSION}" in result.stdout, "sign valid: summary missing tag/version")
    check(f"installer_asset={ASSET}" in result.stdout, "sign valid: summary missing installer_asset")

    raw = ctx.statement_path.read_bytes()
    ctx.statement_bytes = raw
    check(len(raw) <= 16384, "sign valid: statement exceeds 16 KiB")
    check(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), "sign valid: statement must end with exactly one LF")
    check(b"\r" not in raw, "sign valid: statement must not contain CR")
    check(b" " not in raw and b"\t" not in raw, "sign valid: statement must be compact with no whitespace")
    check(not raw.startswith(b"\xef\xbb\xbf"), "sign valid: statement must not contain a BOM")
    try:
        text = raw.decode("utf-8")
        parsed = json.loads(text)
    except Exception as exc:  # noqa: BLE001
        check(False, f"sign valid: statement is not valid UTF-8 JSON: {exc!r}")
        return

    check(list(parsed.keys()) == STATEMENT_KEYS, f"sign valid: keys/order mismatch: {list(parsed.keys())}")
    canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":")) + "\n"
    check(text == canonical, "sign valid: statement bytes are not canonical compact sorted JSON + LF")
    check(parsed.get("algorithm") == "ed25519", "sign valid: algorithm must be ed25519")
    check(parsed.get("channel") == f"{OWNER}/{REPO}", "sign valid: channel mismatch")
    check(parsed.get("installer_asset") == ASSET, "sign valid: installer_asset mismatch")
    check(parsed.get("installer_sha256") == installer_digest, "sign valid: installer_sha256 mismatch")
    check(parsed.get("manifest_asset") == "SHA256SUMS.txt", "sign valid: manifest_asset mismatch")
    check(parsed.get("manifest_sha256") == manifest_digest, "sign valid: manifest_sha256 mismatch")
    check(parsed.get("key_fingerprint") == ctx.fingerprint, "sign valid: key_fingerprint mismatch")
    check(parsed.get("tag") == TAG and parsed.get("version") == VERSION, "sign valid: tag/version mismatch")
    sig_text = parsed.get("signature", "")
    check(
        len(sig_text) == 88 and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", sig_text) is not None,
        f"sign valid: signature must be 88-char standard base64, got {sig_text!r}",
    )
    try:
        sig_bytes = base64.b64decode(sig_text, validate=True)
    except Exception:  # noqa: BLE001
        sig_bytes = b""
    check(len(sig_bytes) == 64, "sign valid: signature must decode to 64 bytes")
    check(b64(sig_bytes) == sig_text, "sign valid: signature base64 must be canonical padded standard form")

    # Valid verify round trip (base64 and raw public key file).
    verify_ok = ctx.verify(ctx.statement_path)
    check(verify_ok.returncode == 0, f"verify valid failed: {verify_ok.stderr.strip()[:200]!r}")
    check("[OK] Update authenticity statement verified" in verify_ok.stdout, "verify valid: missing OK line")
    check(f"key_fingerprint={ctx.fingerprint}" in verify_ok.stdout, "verify valid: missing fingerprint detail")
    check(
        f"tag={TAG}" in verify_ok.stdout
        and f"version={VERSION}" in verify_ok.stdout
        and f"installer_asset={ASSET}" in verify_ok.stdout,
        "verify valid: missing deterministic tag/version/asset details",
    )
    check(not output_leaks_private(verify_ok, ctx.priv_bytes), "verify valid: output leaked private key material")

    raw_pub = base64.b64decode(ctx.pub_b64)
    raw_pub_file = ctx.home / "trusted.pub"
    raw_pub_file.write_bytes(raw_pub)
    verify_pub_file = ctx.verify(ctx.statement_path, pub_b64=_UNSET, pub_file=raw_pub_file)
    check(verify_pub_file.returncode == 0, f"verify with --public-key-file failed: {verify_pub_file.stderr.strip()[:160]!r}")

    # Sign without --installer-file (digest comes from manifest only).
    no_installer_out = ctx.outputs / "no-installer-file.json"
    res = ctx.run(*sign_args(ctx, no_installer_out, installer_file=None))
    check(res.returncode == 0 and no_installer_out.is_file(), "sign without --installer-file must succeed")

    # Tag equal to plain version is allowed by the contract (tag == version or v<version>).
    plain_tag_out = ctx.outputs / "plain-tag.json"
    res = ctx.run(*sign_args(ctx, plain_tag_out, tag=VERSION))
    check(res.returncode == 0, f"sign with tag==version failed: {res.stderr.strip()[:160]!r}")
    if res.returncode == 0:
        res = ctx.verify(plain_tag_out, tag=VERSION)
        check(res.returncode == 0, f"verify with tag==version failed: {res.stderr.strip()[:160]!r}")

    # Uppercase V tag prefix is accepted consistently with release discovery.
    upper_tag = "V" + VERSION
    upper_tag_out = ctx.outputs / "upper-tag.json"
    res = ctx.run(*sign_args(ctx, upper_tag_out, tag=upper_tag))
    check(res.returncode == 0, f"sign with uppercase V tag failed: {res.stderr.strip()[:160]!r}")
    if res.returncode == 0:
        res = ctx.verify(upper_tag_out, tag=upper_tag)
        check(res.returncode == 0, f"verify with uppercase V tag failed: {res.stderr.strip()[:160]!r}")

    # --- Sign failure matrix: output directory must stay free of outputs/temp files ---
    def expect_sign_failure(label: str, args: list) -> None:
        before = dir_snapshot(ctx.sign_fail_dir)
        res = ctx.run(*args)
        expect_failure(ctx, res, f"sign {label}")
        check(
            dir_snapshot(ctx.sign_fail_dir) == before,
            f"sign {label}: left output or temporary file behind",
        )

    out = ctx.sign_fail_dir / "out.json"

    # Optional installer-file mismatch and missing installer file.
    bad_installer = ctx.variants / "bad-installer.pkgs"
    bad_installer.write_bytes(installer_bytes + b"tamper")
    expect_sign_failure("installer-file mismatch", sign_args(ctx, out, installer_file=bad_installer))
    expect_sign_failure("missing installer-file", sign_args(ctx, out, installer_file=ctx.fixtures / "missing.pkg"))
    expect_sign_failure("missing sums file", sign_args(ctx, out, sums=ctx.fixtures / "missing-sums.txt"))
    expect_sign_failure("output parent missing", sign_args(ctx, ctx.tmp_root / "no-such-out" / "out.json"))
    existing_dir = ctx.variants / "output-is-dir"
    existing_dir.mkdir(parents=True, exist_ok=True)
    expect_sign_failure("output path is directory", sign_args(ctx, existing_dir))

    # Malformed manifests (strict grammar).
    other = "KeyKeyMac-1.2.3-Universal.dmg"
    valid_line_asset = f"{installer_digest}  {ASSET}"
    valid_line_other = f"{sha256_hex(b'other')}  {other}"
    valid_text = valid_line_other + "\n" + valid_line_asset + "\n"
    manifest_cases = {
        "empty": b"",
        "blank-line": ("\n" + valid_text).encode(),
        "interior-blank": (valid_line_other + "\n\n" + valid_line_asset + "\n").encode(),
        "crlf": valid_text.replace("\n", "\r\n").encode(),
        "duplicate-asset": (valid_text + valid_line_asset + "\n").encode(),
        "uppercase-digest": (valid_text.replace(installer_digest, installer_digest.upper())).encode(),
        "one-space-separator": (valid_line_other + "\n" + f"{installer_digest} {ASSET}" + "\n").encode(),
        "three-space-separator": (valid_line_other + "\n" + f"{installer_digest}   {ASSET}" + "\n").encode(),
        "short-digest": (valid_line_other + "\n" + f"{installer_digest[:63]}  {ASSET}" + "\n").encode(),
        "long-digest": (valid_line_other + "\n" + f"{installer_digest}0  {ASSET}" + "\n").encode(),
        "unsafe-name-slash": (valid_line_other + "\n" + f"{installer_digest}  ../{ASSET}" + "\n").encode(),
        "unsafe-name-space": (valid_line_other + "\n" + f"{installer_digest}  bad name.pkg" + "\n").encode(),
        "missing-asset-line": (valid_line_other + "\n").encode(),
        "bom": b"\xef\xbb\xbf" + valid_text.encode(),
        "extra-trailing-newline": (valid_text + "\n").encode(),
        "no-digest": ("  " + ASSET + "\n").encode(),
        "leading-space": (" " + valid_line_asset + "\n").encode(),
    }
    for name, content in manifest_cases.items():
        path = ctx.variants / f"manifest-{name}.txt"
        path.write_bytes(content)
        expect_sign_failure(f"malformed manifest {name}", sign_args(ctx, out, sums=path))

    # Tag/version validation and relation.
    expect_sign_failure("tag/version mismatch", sign_args(ctx, out, tag="v1.2.4"))
    expect_sign_failure("version/tag mismatch", sign_args(ctx, out, version="1.2.4"))
    for bad_version in ("1.2", "v1.2.3", "abc", "1.2.3+", "1.2.3-"):
        expect_sign_failure(f"invalid version {bad_version!r}", sign_args(ctx, out, version=bad_version))
    for bad_tag in (".", "..", "bad tag", "bad/tag", "v1.2.3..x"):
        expect_sign_failure(f"invalid tag {bad_tag!r}", sign_args(ctx, out, tag=bad_tag))

    # Owner/repo validation.
    for bad_owner in ("bad owner", "bad/owner", ".hidden", "-bad", "..", "a..b", ""):
        expect_sign_failure(f"invalid owner {bad_owner!r}", sign_args(ctx, out, owner=bad_owner))
    for bad_repo in ("Example/Repo", "bad repo", ".hidden", "-bad", "..", "a..b", ""):
        expect_sign_failure(f"invalid repo {bad_repo!r}", sign_args(ctx, out, repo=bad_repo))

    # Installer asset name validation.
    for bad_asset in ("", ".", "..", "a..b", "bad/name", "bad name", "KeyKeyMac.pkg;", "KeyKeyMac.pkg\\x"):
        expect_sign_failure(f"invalid installer asset {bad_asset!r}", sign_args(ctx, out, asset=bad_asset))

    # Malformed key paths (wrong length, missing, inside repo/dist/build).
    expect_sign_failure("missing key file", sign_args(ctx, out, key=ctx.home / "missing.key"))
    bad_key = ctx.home / "bad-length.key"
    bad_key.write_bytes(b"x" * 31)
    expect_sign_failure("wrong-length key file", sign_args(ctx, out, key=bad_key))
    expect_sign_failure("repo-root key path", sign_args(ctx, out, key=REPO_ROOT / "kk-t1.3-no-key.key"))
    expect_sign_failure("repo dist key path", sign_args(ctx, out, key=REPO_ROOT / "dist" / "kk-t1.3-no-key.key"))
    expect_sign_failure("repo build key path", sign_args(ctx, out, key=REPO_ROOT / "build" / "kk-t1.3-no-key.key"))
    dist_key_dir = ctx.tmp_root / "dist"
    dist_key_dir.mkdir(parents=True, exist_ok=True)
    expect_sign_failure("temp dist key path", sign_args(ctx, out, key=dist_key_dir / "kk.key"))

    # Missing/unknown/duplicate options.
    expect_sign_failure(
        "missing sums option",
        ["sign", "--key", str(ctx.key_path), "--owner", OWNER, "--repo", REPO, "--tag", TAG,
         "--version", VERSION, "--installer-asset", ASSET, "--output", str(out)],
    )
    expect_sign_failure("unknown option", sign_args(ctx, out, extra=["--bogus", "1"]))
    expect_sign_failure(
        "duplicate option",
        sign_args(ctx, out, extra=["--tag", TAG]),
    )


def verify_variant_fails(ctx: Ctx, name: str, data: bytes, *, label: str | None = None, **kwargs) -> subprocess.CompletedProcess:
    path = ctx.variants / name
    path.write_bytes(data)
    result = ctx.verify(path, **kwargs)
    expect_failure(ctx, result, label or f"verify variant {name}")
    return result


def run_verify_tests(ctx: Ctx) -> None:
    base = ctx.statement_bytes
    parsed = json.loads(base.decode("utf-8"))

    def changed(field: str, value: str) -> bytes:
        obj = dict(parsed)
        obj[field] = value
        return canonical_from_fields(obj)

    # --- Signature tampering ---
    sig_bytes = bytearray(base64.b64decode(parsed["signature"]))
    sig_bytes[0] ^= 0x01
    flipped = dict(parsed)
    flipped["signature"] = b64(bytes(sig_bytes))
    reason = verify_variant_fails(
        ctx, "sig-bit-flip.json", canonical_from_fields(flipped), label="verify signature bit flip"
    )
    check("signature" in reason.stderr.lower(), "verify signature bit flip: error should mention signature")

    for name, bad_sig in [
        ("sig-truncated", parsed["signature"][:40]),
        ("sig-no-padding", parsed["signature"].rstrip("=")),
        ("sig-extra-padding", parsed["signature"] + "="),
        ("sig-urlsafe", "-" + parsed["signature"][1:]),
        ("sig-urlsafe2", "_" + parsed["signature"][1:]),
        ("sig-wrong-length", b64(b"\x00" * 63)),
        ("sig-empty", ""),
        ("sig-invalid-chars", "!" * 88),
    ]:
        obj = dict(parsed)
        obj["signature"] = bad_sig
        verify_variant_fails(ctx, f"{name}.json", canonical_from_fields(obj), label=f"verify {name}")

    # --- Wrong key / fingerprint ---
    other_key = ctx.home / "other-auth.key"
    other_gen = ctx.run("keygen", "--key", other_key)
    other_pub, other_fp = parse_keygen_output(other_gen.stdout)
    if check(other_gen.returncode == 0 and other_pub is not None and other_fp != ctx.fingerprint, "verify setup: second ephemeral keygen failed"):
        wrong_key_res = ctx.verify(ctx.statement_path, pub_b64=other_pub)
        expect_failure(ctx, wrong_key_res, "verify with wrong public key")
        other_raw_pub = ctx.home / "other-auth.pub"
        other_raw_pub.write_bytes(base64.b64decode(other_pub))
        expect_failure(
            ctx,
            ctx.verify(ctx.statement_path, pub_b64=_UNSET, pub_file=other_raw_pub),
            "verify with wrong public key file",
        )
    verify_variant_fails(
        ctx,
        "wrong-fingerprint.json",
        changed("key_fingerprint", "0" * 64),
        label="verify wrong key_fingerprint",
    )

    # --- Field tampering (canonical statements; signature no longer matches or binding mismatches) ---
    field_cases = [
        ("algorithm", "rsa"),
        ("algorithm", "ED25519"),
        ("channel", "other-org/ExampleRepo"),
        ("channel", "bad channel"),
        ("channel", f"{OWNER}/{REPO}/extra"),
        ("tag", "v1.2.4"),
        ("tag", "bad tag"),
        ("version", "1.2.4"),
        ("version", "1.2"),
        ("installer_asset", "Other.pkg"),
        ("installer_asset", "bad/name"),
        ("manifest_asset", "OTHERSUMS.txt"),
        ("manifest_sha256", "0" * 64),
        ("manifest_sha256", parsed["manifest_sha256"].upper()),
        ("installer_sha256", "0" * 64),
        ("installer_sha256", "abc"),
        ("key_fingerprint", "abc"),
        ("key_fingerprint", ctx.fingerprint.upper()),
    ]
    for index, (field, value) in enumerate(field_cases):
        verify_variant_fails(
            ctx,
            f"field-{index}-{field}.json",
            changed(field, value),
            label=f"verify changed {field}={value!r}",
        )
    # Tag == version relation valid but binding differs from the requested tag.
    obj = dict(parsed)
    obj["tag"] = VERSION
    obj["version"] = VERSION
    verify_variant_fails(ctx, "tag-bare-version.json", canonical_from_fields(obj), label="verify bare-version tag binding mismatch")

    # --- Non-canonical / malformed statement encodings ---
    base_text = base.decode("utf-8")
    reordered = canonical_from_fields(parsed, order=["channel", "algorithm"] + [k for k in STATEMENT_KEYS if k not in ("algorithm", "channel")])
    variants: list[tuple[str, bytes, str]] = [
        ("pretty-comma-space.json", base.replace(b'","', b'", "'), "whitespace after comma"),
        ("pretty-colon-space.json", base.replace(b'":"', b'": "'), "whitespace after colon"),
        ("trailing-space-before-newline.json", base[:-1] + b" \n", "trailing space before newline"),
        ("leading-space.json", b" " + base, "leading space"),
        ("missing-newline.json", base[:-1], "missing trailing newline"),
        ("extra-newline.json", base + b"\n", "extra trailing newline"),
        ("crlf.json", base[:-1] + b"\r\n", "CRLF line ending"),
        ("bom.json", b"\xef\xbb\xbf" + base, "UTF-8 BOM"),
        ("trailing-json-garbage.json", base[:-1] + b"{}\n", "trailing JSON garbage"),
        ("trailing-text-garbage.json", base + b"junk\n", "trailing text garbage"),
        ("duplicate-key.json", b'{"algorithm":"ed25519",' + base[1:], "duplicate key"),
        ("reordered-keys.json", reordered, "reordered keys"),
        ("empty.json", b"", "empty file"),
        ("only-newline.json", b"\n", "newline-only file"),
        ("non-utf8.json", base.replace(b'"ed25519"', b'"ed25519\xff"'), "non-UTF8 bytes"),
        ("wrong-type.json", base.replace(f'"version":"{VERSION}"'.encode(), b'"version":123'), "non-string value"),
        ("json-escape.json", base.replace(b'"ed25519"', b'"\\u0065d25519"'), "JSON escape sequence"),
        ("json-array.json", b'["ed25519"]\n', "JSON array root"),
        ("oversize.json", base[:-1] + b" " * 17000 + b"\n", "oversize >16 KiB"),
        ("extra-field.json", base_text.replace(",\"version\":", ",\"extra\":\"x\",\"version\":").encode(), "extra field"),
        ("missing-field.json", base_text.replace(f",\"version\":\"{VERSION}\"", "").encode(), "missing field"),
        ("trailing-comma.json", base[:-2] + b",}\n", "trailing comma"),
    ]
    for name, data, label in variants:
        verify_variant_fails(ctx, name, data, label=f"verify malformed statement: {label}")

    # Oversize error should mention the size cap.
    oversize_res = verify_variant_fails(
        ctx,
        "oversize-again.json",
        base[:-1] + b" " * 17000 + b"\n",
        label="verify oversize message",
    )
    check("16384" in oversize_res.stderr or "maximum size" in oversize_res.stderr.lower(), "verify oversize: error should mention size cap")

    # --- Manifest / installer / file binding tampering ---
    bad_manifest = ctx.variants / "manifest-changed.txt"
    bad_manifest.write_bytes(ctx.sums_path.read_bytes() + f"{sha256_hex(b'more')}  extra.bin\n".encode())
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, manifest=bad_manifest),
        "verify manifest bytes changed",
    )
    bad_manifest2 = ctx.variants / "manifest-digest-changed.txt"
    bad_manifest2.write_text(
        f"{sha256_hex(b'other')}  {ASSET}\n",
        encoding="utf-8",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, manifest=bad_manifest2),
        "verify manifest entry digest changed",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, manifest=ctx.fixtures / "missing-sums.txt"),
        "verify missing manifest",
    )
    bad_manifest_grammar = ctx.variants / "manifest-malformed.txt"
    bad_manifest_grammar.write_text("not a manifest\n", encoding="utf-8")
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, manifest=bad_manifest_grammar),
        "verify malformed manifest",
    )

    bad_installer = ctx.variants / "installer-changed.pkg"
    bad_installer.write_bytes(ctx.installer_path.read_bytes() + b"tamper")
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, installer=bad_installer),
        "verify installer bytes changed",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, installer=ctx.fixtures / "missing-installer.pkg"),
        "verify missing installer",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, installer=ctx.fixtures),
        "verify installer path is directory",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.variants / "missing-statement.json"),
        "verify missing statement",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.variants),
        "verify statement path is directory",
    )

    # --- Wrong CLI bindings / arguments ---
    expect_failure(ctx, ctx.verify(ctx.statement_path, owner="other-org"), "verify wrong owner")
    expect_failure(ctx, ctx.verify(ctx.statement_path, repo="OtherRepo"), "verify wrong repo")
    expect_failure(ctx, ctx.verify(ctx.statement_path, tag="v1.2.4"), "verify wrong tag")
    expect_failure(ctx, ctx.verify(ctx.statement_path, version="1.2.4"), "verify wrong version")
    expect_failure(ctx, ctx.verify(ctx.statement_path, tag=VERSION), "verify bare tag binding mismatch")
    expect_failure(ctx, ctx.verify(ctx.statement_path, owner="bad owner"), "verify invalid owner arg")
    expect_failure(ctx, ctx.verify(ctx.statement_path, repo="bad/repo"), "verify invalid repo arg")
    expect_failure(ctx, ctx.verify(ctx.statement_path, tag=".."), "verify invalid tag arg")
    expect_failure(ctx, ctx.verify(ctx.statement_path, version="1.2"), "verify invalid version arg")

    # Public key argument errors.
    expect_failure(
        ctx,
        ctx.run(*ctx.verify_args(ctx.statement_path, pub_b64=ctx.pub_b64, pub_file=ctx.home / "trusted.pub")),
        "verify both public key options",
    )
    both_missing_args = ["verify", "--statement", str(ctx.statement_path), "--manifest", str(ctx.sums_path),
                         "--installer", str(ctx.installer_path), "--owner", OWNER, "--repo", REPO,
                         "--tag", TAG, "--version", VERSION]
    expect_failure(ctx, ctx.run(*both_missing_args), "verify no public key option")
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, pub_b64="not-base64!!!"),
        "verify invalid public key base64",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, pub_b64="AAAA"),
        "verify wrong-length public key base64",
    )
    expect_failure(
        ctx,
        ctx.verify(ctx.statement_path, pub_b64=_UNSET, pub_file=ctx.home / "missing.pub"),
        "verify missing public key file",
    )
    expect_failure(
        ctx,
        ctx.run(*ctx.verify_args(ctx.statement_path), "--bogus", "1"),
        "verify unknown option",
    )
    expect_failure(
        ctx,
        ctx.run(
            "verify", "--statement", str(ctx.statement_path), "--statement", str(ctx.statement_path),
            "--public-key-base64", ctx.pub_b64, "--manifest", str(ctx.sums_path),
            "--installer", str(ctx.installer_path), "--owner", OWNER, "--repo", REPO,
            "--tag", TAG, "--version", VERSION,
        ),
        "verify duplicate option",
    )
    expect_failure(
        ctx,
        ctx.run("verify", "--public-key-base64", ctx.pub_b64),
        "verify missing required options",
    )


def run_static_and_hygiene_tests(ctx: Ctx) -> None:
    if not check(TOOL.is_file(), f"tool source missing: {TOOL}"):
        return
    tool_text = TOOL.read_text(encoding="utf-8")
    check("import CryptoKit" in tool_text, "tool source: must import CryptoKit")
    check("Curve25519.Signing" in tool_text, "tool source: must use Curve25519.Signing")
    check("SHA256" in tool_text, "tool source: must use SHA256")

    # Construct forbidden tokens dynamically so this test file itself never
    # contains the literal forbidden markers (static grep checks stay clean).
    fork_marker = "Harry" + "W00"
    forbidden_tool_tokens = [
        ("URL" + "Session", "session API"),
        ("CF" + "Net" + "work", "cf API"),
        ("NW" + "Connection", "NW API"),
        ("import " + "Net" + "work", "net import"),
        ("open" + "ssl", "system crypto CLI"),
        ("http" + "://", "plain URL"),
        ("https" + "://", "secure URL"),
        ("BEGIN " + "PRIVATE KEY", "private key armor"),
        (fork_marker, "fork token"),
        ("ci-release-" + "fork", "fork workflow token"),
    ]
    for token, label in forbidden_tool_tokens:
        check(token not in tool_text, f"tool source contains forbidden {label}")

    test_text = Path(__file__).read_text(encoding="utf-8")
    check(fork_marker not in test_text, "test source contains fork-only token")
    check(("open" + "ssl") not in test_text, "test source contains forbidden CLI token")
    check(("http" + "://") not in test_text and ("https" + "://") not in test_text, "test source contains a URL")

    # Custody documentation tokens and honesty requirements.
    if check(CUSTODY_DOC.is_file(), f"custody doc missing: {CUSTODY_DOC}"):
        docs_text = CUSTODY_DOC.read_text(encoding="utf-8")
        docs_lower = docs_text.lower()
        for token in (
            "keygen",
            "verify",
            "update_public_keys",
            "0600",
            "backup",
            "unsigned-unkeyed",
            "unsigned",
        ):
            check(token in docs_lower, f"docs/KEY_CUSTODY.md: missing required token {token!r}")
        check("rotation" in docs_lower or "rotate" in docs_lower, "docs/KEY_CUSTODY.md: missing rotation guidance token")
        check("revocation" in docs_lower or "revoke" in docs_lower, "docs/KEY_CUSTODY.md: missing revocation guidance token")
        check("never" in docs_lower or "not" in docs_lower, "docs/KEY_CUSTODY.md: missing never/not custody wording")
        check("ci" in docs_lower and ("repo" in docs_lower or "repository" in docs_lower), "docs/KEY_CUSTODY.md: missing CI/repository custody wording")
        check("private key" in docs_lower, "docs/KEY_CUSTODY.md: missing explicit private key custody wording")
        check(fork_marker not in docs_text, "docs/KEY_CUSTODY.md: contains fork-only token")
        check(("open" + "ssl") not in docs_text, "docs/KEY_CUSTODY.md: mentions forbidden CLI")
        check(("http" + "://") not in docs_text and ("https" + "://") not in docs_text, "docs/KEY_CUSTODY.md: contains a URL")

    # Tool must not embed URLs/forbidden tokens; docs and tests also clean.
    for path in (TOOL, Path(__file__), CUSTODY_DOC):
        blob = path.read_bytes()
        for form in secret_forms(ctx.priv_bytes):
            check(form not in blob, f"{path}: contains ephemeral private key material")

    # No committed private key files in tool/doc/test directories.
    check(list((TOOLS_DIR / "release").glob("*.key")) == [], "Tools/release must not contain committed .key files")
    check(list((TOOLS_DIR / "tests").glob("*.key")) == [], "Tools/tests must not contain committed .key files")

    # Temp outputs (statement, summaries, variant files) must not contain private material.
    forms = secret_forms(ctx.priv_bytes)
    for directory in (ctx.outputs, ctx.fixtures, ctx.variants, ctx.sign_fail_dir):
        for path in directory.iterdir():
            if not path.is_file():
                continue
            data = path.read_bytes()
            for form in forms:
                check(form not in data, f"temp output {path} leaked private key material")

    # Interpreter invocation (swift <script> --help) must also work.
    swift_bin = shutil.which("swift")
    if check(swift_bin is not None, "swift interpreter not found on PATH"):
        try:
            proc = subprocess.run(
                [swift_bin, str(TOOL), "--help"],
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            proc = subprocess.CompletedProcess([swift_bin], 124, "", "[ERROR] timeout")
        check(proc.returncode == 0, f"swift interpreter --help failed: {proc.stderr.strip()[:160]!r}")
        for command in ("keygen", "fingerprint", "sign", "verify"):
            check(command in proc.stdout, f"--help output must list {command!r}")


def main() -> int:
    tmp_root = Path(tempfile.mkdtemp(prefix="kk-update-auth-test-"))
    try:
        binary = compile_tool(tmp_root)
        if binary is None:
            return finish()
        ctx = Ctx(tmp_root, binary)
        if not run_keygen_tests(ctx):
            return finish()
        run_fingerprint_tests(ctx)
        run_sign_tests(ctx)
        if ctx.statement_bytes:
            run_verify_tests(ctx)
        else:
            check(False, "verify tests skipped: no valid statement was produced by sign")
        run_static_and_hygiene_tests(ctx)
    except Exception as exc:  # noqa: BLE001
        failures.append(f"unexpected exception: {exc!r}")
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
        if tmp_root.exists():
            failures.append(f"temporary directory was not removed: {tmp_root}")
    return finish()


if __name__ == "__main__":
    sys.exit(main())
