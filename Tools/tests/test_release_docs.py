#!/usr/bin/env python3
"""Release documentation consistency checks (unsigned trust model + signing path).

Verifies that README.md, README.en.md, ReleaseNotes.md, and the installer
Welcome/Conclusion screens honestly describe the unsigned/unnotarized release,
give actionable independent SHA-256 / Gatekeeper / source-build guidance, and
document the future signed/notarized enablement path, and that the curated
release-notes renderer produces matching signed/unsigned notices.

Python 3 stdlib only; exits nonzero on any failed check.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = TOOLS_DIR.parent
RENDERER = TOOLS_DIR / "release" / "render-release-notes.py"
CHANNEL_CONFIG = TOOLS_DIR / "release-channel.conf"
CARGO_TOML = REPO_ROOT / "EngineRust" / "Cargo.toml"

FORBIDDEN_GLOBAL_DISABLE = (
    "spctl --master-disable",
    "spctl --global-disable",
)

errors: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def read_text(rel: str) -> str | None:
    path = REPO_ROOT / rel
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"{rel}: cannot read file: {exc}")
        return None


def require_all(rel: str, text: str, needles: list[str], label: str) -> None:
    for needle in needles:
        check(needle in text, f"{rel}: missing {label} token {needle!r}")


def check_forbidden_global_disable(rel: str, text: str) -> None:
    for needle in FORBIDDEN_GLOBAL_DISABLE:
        check(
            needle not in text,
            f"{rel}: must not recommend global Gatekeeper disable ({needle!r})",
        )
    check(
        "--master-disable" not in text and "--global-disable" not in text,
        f"{rel}: must not mention global Gatekeeper disable flags",
    )


def check_readme_common(rel: str, text: str, *, zh: bool) -> None:
    # Shared factual anchors across both README languages.
    require_all(
        rel,
        text,
        [
            "Gatekeeper",
            "SHA256SUMS.txt",
            "shasum -a 256 -c",
            'REPO="HarryW00/KeyKeyMac"',
            "keithligh/KeyKeyMac",
            "./Tools/build-macos.sh --package",
            "./Tools/build-macos.sh --install-user",
            "APPLE_DEV_ID_APP",
            "APPLE_DEV_ID_INSTALLER",
            "APPLE_NOTARY_PROFILE",
            "APPLE_DEV_ID_APP_CERT_P12_BASE64",
            "APPLE_NOTARY_PASSWORD",
            "KEYKEY_EXTERNAL_RELEASE_WORKFLOW",
            "./Tools/run-c-abi-tests.sh",
            "./Tools/run-sanitizer-tests.sh asan",
            "Tools/audit-privacy-license.py --repo-root . --source-only",
            "Tools/audit-privacy-license.py --repo-root . --artifacts-only",
            "12 ABI + 5 Unicode",
            "ReleaseNotes.md",
            "LICENSE.txt",
            "THIRD_PARTY_NOTICES.md",
        ],
        "trust/build",
    )

    if zh:
        require_all(
            rel,
            text,
            [
                "未簽署",
                "未公證",
                "ad-hoc",
                "開啟安裝程式",
                "Open Installer",
                "絕不自動開啟",
                "同一發佈通道",
                "`.pkg` 與 `.dmg`",
                "兩者",
                "Rust 測試 (126 單元 + 12 ABI + 5 Unicode)",
            ],
            "Traditional Chinese trust",
        )
        check(
            "Rust 單元測試 (107)" not in text and "(107)" not in text and "(114)" not in text,
            f"{rel}: stale Rust unit test count still present",
        )
    else:
        lower = text.lower()
        require_all(
            rel,
            text,
            [
                "unsigned",
                "ad-hoc",
                "Open Installer",
                "never auto-opens",
                "same GitHub release channel",
                "`.pkg` and `.dmg` must pass",
                "Rust tests (126 unit + 12 ABI + 5 Unicode)",
            ],
            "English trust",
        )
        check(
            "unsigned and not notarized" in lower,
            f"{rel}: missing 'unsigned and not notarized' statement",
        )
        check(
            "unit tests (107)" not in text and "(107)" not in text and "(114)" not in text,
            f"{rel}: stale Rust unit test count still present",
        )

    check(
        "shasum -a 256 ~/Downloads/KeyKeyMac-${VERSION}.pkg" in text,
        f"{rel}: missing manual shasum alternative",
    )
    check(
        "releases/download/v${VERSION}/SHA256SUMS.txt" in text,
        f"{rel}: missing copy-pasteable SHA256SUMS.txt download command",
    )
    check(
        "nightly-2026-12-30" in text and "rust-src" in text,
        f"{rel}: missing pinned sanitizer toolchain instructions",
    )
    check_forbidden_global_disable(rel, text)


def check_readmes() -> None:
    zh_text = read_text("README.md")
    if zh_text is not None:
        check_readme_common("README.md", zh_text, zh=True)
    en_text = read_text("README.en.md")
    if en_text is not None:
        check_readme_common("README.en.md", en_text, zh=False)


def canonical_version() -> str | None:
    text = read_text("EngineRust/Cargo.toml")
    if text is None:
        return None
    match = re.search(r'^version = "([^"]+)"', text, re.MULTILINE)
    if not match:
        errors.append("EngineRust/Cargo.toml: no package version found")
        return None
    return match.group(1).strip()


def check_release_notes() -> None:
    rel = "ReleaseNotes.md"
    text = read_text(rel)
    if text is None:
        return
    version = canonical_version()
    if version:
        check(
            f"## KeyKey for macOS v{version}" in text,
            f"{rel}: missing heading '## KeyKey for macOS v{version}'",
        )
    require_all(
        rel,
        text,
        [
            "未簽署",
            "未公證",
            "ad-hoc",
            "UNSIGNED",
            "Gatekeeper",
            "SHA256SUMS.txt",
            "shasum -a 256 -c SHA256SUMS.txt",
            "信任錨點",
            "trust anchor",
            "UNSIGNED`",
            "SIGNED",
            "Apple Developer ID",
            "dist/SIGNING_MODE",
            "### 下載與校驗 / Downloads & Checksums",
            "KeyKeyMac-1.1.3.pkg",
            "KeyKeyMac-1.1.3-Universal.dmg",
            "**Full Changelog**",
        ],
        "release notes",
    )
    check(
        "不符即不要安裝" in text and "do not install" in text.lower(),
        f"{rel}: missing mismatch = do not install guidance in both languages",
    )
    check(
        "README.md" in text and "README.en.md" in text,
        f"{rel}: missing links to README trust model / Gatekeeper guidance",
    )
    check_forbidden_global_disable(rel, text)


HTML_LOCALES = {
    "en": {
        "unsigned": ["unsigned", "not notarized", "ad-hoc"],
        "disable": ["gatekeeper globally"],
    },
    "zh-Hans": {
        "unsigned": ["未签名", "未公证", "ad-hoc"],
        "disable": ["全局停用"],
    },
    "zh-Hant": {
        "unsigned": ["未簽署", "未公證", "ad-hoc"],
        "disable": ["全域停用"],
    },
}


def check_installer_html() -> None:
    for locale, expectations in HTML_LOCALES.items():
        for name in ("Welcome.html", "Conclusion.html"):
            rel = f"Packaging/macOS/Resources/{locale}.lproj/{name}"
            text = read_text(rel)
            if text is None:
                continue
            for needle in expectations["unsigned"]:
                found = (
                    needle in text.lower()
                    if locale == "en"
                    else needle in text
                )
                check(
                    found,
                    f"{rel}: missing localized unsigned/notarized wording {needle!r}",
                )
            require_all(rel, text, ["Gatekeeper", "SHA256SUMS.txt", "shasum -a 256 -c"], "installer trust")
            check(
                "SHA-256" in text or "SHA256SUMS" in text,
                f"{rel}: missing SHA-256 / SHA256SUMS reference",
            )
            check(
                any(token in text.lower() for token in expectations["disable"]),
                f"{rel}: missing no-global-disable statement",
            )
            check_forbidden_global_disable(rel, text)
            # Version heading must remain present (also enforced by version checker).
            if name == "Welcome.html":
                version = canonical_version()
                if version:
                    check(
                        f"(v{version})" in text or f"（v{version}）" in text,
                        f"{rel}: missing version (v{version}) in heading",
                    )


def run_renderer(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(RENDERER), *args],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
    )


def check_renderer() -> None:
    if not RENDERER.is_file():
        errors.append(f"missing release notes renderer: {RENDERER}")
        return
    version = canonical_version()
    if not version:
        return
    tag = f"v{version}"
    notes_text = read_text("ReleaseNotes.md")
    if notes_text is None:
        return
    curated_heading = f"## KeyKey for macOS v{tag[1:]}"

    with tempfile.TemporaryDirectory(prefix="kk-release-docs-") as tmp:
        tmp_dir = Path(tmp)
        unsigned_out = tmp_dir / "unsigned-notes.md"
        signed_out = tmp_dir / "signed-notes.md"

        common_args = [
            "--release-notes",
            str(REPO_ROOT / "ReleaseNotes.md"),
            "--version",
            version,
            "--tag",
            tag,
            "--owner",
            "HarryW00",
            "--repo",
            "KeyKeyMac",
        ]

        result = run_renderer(
            [
                *common_args,
                "--signing-mode",
                "unsigned-unnotarized",
                "--update-auth-mode",
                "unsigned",
                "--previous-tag",
                "v1.1.2",
                "--output",
                str(unsigned_out),
            ]
        )
        check(
            result.returncode == 0,
            f"renderer failed (unsigned): {result.stderr.strip()}",
        )
        if unsigned_out.is_file():
            rendered = unsigned_out.read_text(encoding="utf-8")
            check(
                "UNSIGNED" in rendered,
                "unsigned rendered notes: missing UNSIGNED notice",
            )
            check(
                "未簽署" in rendered,
                "unsigned rendered notes: missing 未簽署 notice",
            )
            check(
                curated_heading in rendered,
                f"unsigned rendered notes: missing curated heading {curated_heading!r}",
            )
            check(
                "### 下載與校驗 / Downloads & Checksums" in rendered,
                "unsigned rendered notes: curated download/checksum section lost",
            )
            footer = f"compare/v1.1.2...{tag}"
            footer_count = rendered.count(footer)
            check(
                footer_count == 1,
                f"unsigned rendered notes: expected compare footer once, found {footer_count}",
            )
            check(
                rendered.index("UNSIGNED") < rendered.index(curated_heading),
                "unsigned rendered notes: status notice must precede curated notes",
            )

        result = run_renderer(
            [
                *common_args,
                "--signing-mode",
                "signed-notarized",
                "--update-auth-mode",
                "signed",
                "--update-auth-key-fingerprint",
                "0123456789abcdef" * 4,
                "--output",
                str(signed_out),
            ]
        )
        check(
            result.returncode == 0,
            f"renderer failed (signed): {result.stderr.strip()}",
        )
        if signed_out.is_file():
            rendered = signed_out.read_text(encoding="utf-8")
            notice_part = rendered.split(curated_heading, 1)[0]
            check("SIGNED" in notice_part, "signed rendered notes: missing SIGNED notice")
            check(
                "已使用 Apple Developer ID" in notice_part,
                "signed rendered notes: missing Apple Developer ID notice",
            )
            check(
                "UNSIGNED" not in notice_part and "未簽署" not in notice_part,
                "signed rendered notes: generated notice must not carry stale unsigned warning",
            )
            check(
                "`.pkg`" in notice_part and "`.dmg`" in notice_part,
                "signed rendered notes: notice must mention both .pkg and .dmg",
            )
            check(
                curated_heading in rendered,
                "signed rendered notes: curated heading lost",
            )

        # Footer must be appended exactly once when curated notes lack one.
        fixture_notes = tmp_dir / "CuratedReleaseNotes.md"
        fixture_notes.write_text(
            f"{curated_heading}\n\nCurated body without compare footer.\n",
            encoding="utf-8",
        )
        fixture_out = tmp_dir / "fixture-notes.md"
        result = run_renderer(
            [
                "--release-notes",
                str(fixture_notes),
                "--version",
                version,
                "--tag",
                tag,
                "--signing-mode",
                "unsigned-unnotarized",
                "--update-auth-mode",
                "unsigned",
                "--owner",
                "HarryW00",
                "--repo",
                "KeyKeyMac",
                "--previous-tag",
                "v1.1.2",
                "--output",
                str(fixture_out),
            ]
        )
        check(
            result.returncode == 0,
            f"renderer failed (fixture footer): {result.stderr.strip()}",
        )
        if fixture_out.is_file():
            rendered = fixture_out.read_text(encoding="utf-8")
            expected_footer = (
                f"**Full Changelog**: https://github.com/HarryW00/KeyKeyMac/compare/v1.1.2...{tag}"
            )
            check(
                rendered.count(expected_footer) == 1,
                "rendered notes: previous-tag footer must appear exactly once",
            )


def check_release_channel() -> None:
    rel = "Tools/release-channel.conf"
    text = read_text(rel)
    if text is None:
        return
    pairs: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            errors.append(f"{rel}: malformed line {raw!r}")
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        pairs[key] = value
    check("owner" in pairs and bool(pairs["owner"]), f"{rel}: missing owner key")
    check("repo" in pairs and bool(pairs["repo"]), f"{rel}: missing repo key")
    check(
        pairs.get("owner") == "HarryW00" and pairs.get("repo") == "KeyKeyMac",
        f"{rel}: fork branch channel must be HarryW00/KeyKeyMac, got "
        f"{pairs.get('owner')}/{pairs.get('repo')}",
    )
    check(
        "keithligh" in text and "KeyKeyMac" in text and "reset" in text.lower(),
        f"{rel}: missing comment noting upstream export resets to keithligh/KeyKeyMac",
    )


def main() -> int:
    check_readmes()
    check_release_notes()
    check_installer_html()
    check_renderer()
    check_release_channel()

    if errors:
        print(
            f"[FAIL] Release docs consistency ({len(errors)} issue(s)):",
            file=sys.stderr,
        )
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print("[PASS] Release docs consistency")
    return 0


if __name__ == "__main__":
    sys.exit(main())
