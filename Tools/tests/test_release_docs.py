#!/usr/bin/env python3
"""Release documentation consistency checks (unsigned trust model + signing path).

Verifies that README.md, README.en.md, ReleaseNotes.md, CONTRIBUTING*.md,
docs/SYSTEM_KNOWLEDGE.md, docs/RELEASE_PROCEDURE.md,
docs/RELEASE_MATERIALS_M2.md, and the installer Welcome/Conclusion screens
honestly describe the unsigned/unnotarized release, give actionable independent
SHA-256 / Gatekeeper / source-build guidance, document the future
signed/notarized enablement path and remaining blockers, and that the curated
release-notes renderer produces matching signed/unsigned notices. Includes a
negative fixture matrix proving the checks fail naming the offending file/claim.

Python 3 stdlib only; exits nonzero on any failed check.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = TOOLS_DIR.parent
RENDERER = TOOLS_DIR / "release" / "render-release-notes.py"
FORK_RELEASE_WORKFLOW = f".github/workflows/ci-release-" + "fork.yml"
CHANNEL_CONFIG = TOOLS_DIR / "release-channel.conf"
CARGO_TOML = REPO_ROOT / "EngineRust" / "Cargo.toml"

CANONICAL_VERSION = "1.1.4"

FORBIDDEN_GLOBAL_DISABLE = (
    "spctl --master-disable",
    "spctl --global-disable",
)

FORBIDDEN_STALE_TOKENS = (
    "114 Rust",
    "114 項",
    "(114)",
    "(107)",
    "Rust 單元測試 (107)",
    "no separate project signing key",
    "no project signing key today",
    "not implemented in this milestone",
    "inactive detached signature",
    "detached signature hook is inactive",
    "spctl --master-disable",
    "spctl --global-disable",
    "--master-disable",
    "--global-disable",
)

FORBIDDEN_OVERCLAIM_PATTERNS = (
    (r"currently\s+signed\s+and\s+notarized", "current signed-and-notarized claim"),
    (r"this release is signed and notarized", "unsigned release claimed signed"),
    (r"本版本已簽署並公證", "unsigned release claimed signed in Chinese"),
    (r"milestone\s+2\s+(?:has\s+been|is)\s+(?:merged|released|tagged)", "M2 merged/released claim"),
    (r"里程碑\s*2\s*已(?:合併|發佈|建立標籤)", "M2 merged/released claim in Chinese"),
)

DOCS_WITH_STALE_CLAIM_RULES = (
    "README.md",
    "README.en.md",
    "ReleaseNotes.md",
    "CONTRIBUTING.md",
    "CONTRIBUTING.en.md",
    "docs/SYSTEM_KNOWLEDGE.md",
    "docs/RELEASE_PROCEDURE.md",
    "docs/RELEASE_MATERIALS_M2.md",
)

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

RELEASE_PROCEDURE_LINK_SOURCES = (
    "README.md",
    "README.en.md",
    "CONTRIBUTING.md",
    "CONTRIBUTING.en.md",
    "docs/SYSTEM_KNOWLEDGE.md",
)

# Repository-relative path prefixes that must exist when referenced in docs.
REPO_PATH_PREFIXES = (
    "Tools/",
    "docs/",
    "Packaging/",
    "MacOS/",
    "EngineRust/",
    "include/",
    ".github/",
)

WORKFLOW_PARITY_COMMANDS = (
    (".github/workflows/ci-release.yml", "bash Tools/run-fixture-tests.sh"),
    (FORK_RELEASE_WORKFLOW, "bash Tools/run-fixture-tests.sh"),
    (".github/workflows/ci-release.yml", "./Tools/run-sanitizer-tests.sh asan"),
    (".github/workflows/ci-release.yml", "python3 Tools/audit-privacy-license.py --repo-root . --source-only"),
    (".github/workflows/ci-release.yml", "python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode"),
    (".github/workflows/ci-release.yml", "./Tools/build-macos.sh --package"),
    (FORK_RELEASE_WORKFLOW, "./Tools/build-macos.sh --package"),
    (".github/workflows/ci-release.yml", "bash Tools/release/verify-release-assets.sh"),
    (FORK_RELEASE_WORKFLOW, "bash Tools/release/verify-release-assets.sh"),
    (".github/workflows/ci-release.yml", "python3 Tools/release/render-release-notes.py"),
    (FORK_RELEASE_WORKFLOW, "python3 Tools/release/render-release-notes.py"),
    (".github/workflows/ci-release.yml", "python3 Tools/ci-attestation-support.py"),
    (FORK_RELEASE_WORKFLOW, "python3 Tools/ci-attestation-support.py"),
    (".github/workflows/ci-sanitizers.yml", "./Tools/run-sanitizer-tests.sh tsan"),
    (".github/workflows/ci-sanitizers.yml", "./Tools/run-sanitizer-tests.sh swift"),
)

# Files copied verbatim into temporary negative-fixture roots.
FIXTURE_CONTENT_FILES = (
    "README.md",
    "README.en.md",
    "ReleaseNotes.md",
    "CONTRIBUTING.md",
    "CONTRIBUTING.en.md",
    "docs/SYSTEM_KNOWLEDGE.md",
    "docs/RELEASE_PROCEDURE.md",
    "docs/RELEASE_MATERIALS_M2.md",
    "docs/KEY_CUSTODY.md",
    "docs/SUPPLY_CHAIN.md",
    "docs/FFI_CONTRACT.md",
    "docs/PR_M2_DRAFT.md",
    "Tools/release-channel.conf",
    "Tools/ci-actions.conf",
    "Tools/ci-toolchains.env",
    "EngineRust/Cargo.toml",
    "Packaging/macOS/Resources/en.lproj/Welcome.html",
    "Packaging/macOS/Resources/en.lproj/Conclusion.html",
    "Packaging/macOS/Resources/zh-Hans.lproj/Welcome.html",
    "Packaging/macOS/Resources/zh-Hans.lproj/Conclusion.html",
    "Packaging/macOS/Resources/zh-Hant.lproj/Welcome.html",
    "Packaging/macOS/Resources/zh-Hant.lproj/Conclusion.html",
    ".github/workflows/ci-release.yml",
    FORK_RELEASE_WORKFLOW,
    ".github/workflows/ci-sanitizers.yml",
    ".github/workflows/upstream-core-guard.yml",
)


class Checker:
    def __init__(self, root: Path, *, include_renderer: bool = True):
        self.root = root
        self.include_renderer = include_renderer
        self.errors: list[str] = []

    def check(self, condition: bool, message: str) -> None:
        if not condition:
            self.errors.append(message)

    def read_text(self, rel: str) -> str | None:
        path = self.root / rel
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            self.errors.append(f"{rel}: cannot read file: {exc}")
            return None

    def require_all(self, rel: str, text: str, needles: list[str], label: str) -> None:
        for needle in needles:
            self.check(
                needle in text,
                f"{rel}: missing {label} token {needle!r}",
            )

    def check_forbidden_global_disable(self, rel: str, text: str) -> None:
        for needle in FORBIDDEN_GLOBAL_DISABLE:
            self.check(
                needle not in text,
                f"{rel}: must not recommend global Gatekeeper disable ({needle!r})",
            )
        self.check(
            "--master-disable" not in text and "--global-disable" not in text,
            f"{rel}: must not mention global Gatekeeper disable flags",
        )

    def check_stale_claims(self, rel: str, text: str) -> None:
        for needle in FORBIDDEN_STALE_TOKENS:
            self.check(
                needle not in text,
                f"{rel}: stale/forbidden claim token {needle!r}",
            )
        for pattern, label in FORBIDDEN_OVERCLAIM_PATTERNS:
            self.check(
                re.search(pattern, text, re.IGNORECASE) is None,
                f"{rel}: forbidden overclaim ({label})",
            )

    def check_readme_common(self, rel: str, text: str, *, zh: bool) -> None:
        # Shared factual anchors across both README languages.
        self.require_all(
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
            self.require_all(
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
                    "Rust 測試 (129 單元 + 12 ABI + 5 Unicode)",
                ],
                "Traditional Chinese trust",
            )
            self.check(
                "Rust 單元測試 (107)" not in text
                and "(107)" not in text
                and "(114)" not in text
                and "114 項" not in text,
                f"{rel}: stale Rust unit test count still present",
            )
        else:
            lower = text.lower()
            self.require_all(
                rel,
                text,
                [
                    "unsigned",
                    "ad-hoc",
                    "Open Installer",
                    "never auto-opens",
                    "same GitHub release channel",
                    "`.pkg` and `.dmg` must pass",
                    "Rust tests (129 unit + 12 ABI + 5 Unicode)",
                ],
                "English trust",
            )
            self.check(
                "unsigned and not notarized" in lower,
                f"{rel}: missing 'unsigned and not notarized' statement",
            )
            self.check(
                "unit tests (107)" not in text
                and "(107)" not in text
                and "(114)" not in text
                and "114 Rust" not in text,
                f"{rel}: stale Rust unit test count still present",
            )

        self.check(
            "shasum -a 256 ~/Downloads/KeyKeyMac-${VERSION}.pkg" in text,
            f"{rel}: missing manual shasum alternative",
        )
        self.check(
            "releases/download/v${VERSION}/SHA256SUMS.txt" in text,
            f"{rel}: missing copy-pasteable SHA256SUMS.txt download command",
        )
        self.check(
            "nightly-2026-12-30" in text and "rust-src" in text,
            f"{rel}: missing pinned sanitizer toolchain instructions",
        )
        self.check_forbidden_global_disable(rel, text)
        self.check_stale_claims(rel, text)

    def check_readme_m2_parity(self, rel: str, text: str, *, zh: bool) -> None:
        """Required M2 trust/protection tokens present in both README languages."""
        common = [
            "docs/KEY_CUSTODY.md",
            "docs/RELEASE_PROCEDURE.md",
            "docs/RELEASE_MATERIALS_M2.md",
            "docs/SYSTEM_KNOWLEDGE.md",
            "docs/SUPPLY_CHAIN.md",
            "docs/FFI_CONTRACT.md",
            "KeyKeyMac-UpdateAuth.json",
            "unsigned-unkeyed",
            "project-signed",
            "update_public_keys",
            "KeyKeyBuildConfig",
            "KeyKeyUserDataPermissions",
            "0700",
            "0600",
            "--purge-user-data",
            "Tools/ci-actions.conf",
            "40-hex",
            "Tools/ci-toolchains.env",
            "persist-credentials: false",
            "actions/attest-build-provenance",
            "gh attestation verify",
            "61",
            "kk_bytes_free",
            "NSRecursiveLock",
            "Tools/check-ffi-contract.py",
            "KeyKeyM2BoundaryFuzzTests",
            "Tools/run-with-timeout.py",
            "Tools/test-timeouts.env",
            "KEYKEY_TEST_ROOT",
            "KEYKEY_UPDATE_STAGING_ROOT",
            "KEYKEY_KEEP_TEST_TMP=1",
            "bash Tools/run-fixture-tests.sh",
            "python3 Tools/test-inventory.py --check-docs",
            "python3 Tools/test-surface-inventory.py --repo-root .",
            "Tools/test-surface-map.json",
            "Tools/ScreenshotGen.swift",
            "KeyKeyPlatformGuards.swift",
            "KeyKeyBundleValidator",
            "KeyKeyBundleDeployer",
            "expected-signing-class.txt",
            "Apple Developer Program",
            "keithligh/KeyKeyMac",
            "keithligh/KeyKeyWin",
            "feature/keykeymac-m2-hardening",
            "draft PR",
            "1.1.4",
        ]
        self.require_all(rel, text, common, "M2 parity")
        if zh:
            self.require_all(
                rel,
                text,
                [
                    "僅限擁有者",
                    "遷移",
                    "拒絕",
                    "未驗證",
                    "回退矩陣",
                    "已明確排除",
                    "維護者",
                    "尚未合併",
                    "未建立標籤",
                    "未升級版本",
                ],
                "Traditional Chinese M2",
            )
        else:
            self.require_all(
                rel,
                text,
                [
                    "Owner-only local user data",
                    "migration",
                    "refuses",
                    "unverified",
                    "fallback matrix",
                    "explicitly excluded",
                    "maintainer-only",
                    "not merged",
                    "no tag",
                    "no version bump",
                ],
                "English M2",
            )

    def check_readmes(self) -> None:
        zh_text = self.read_text("README.md")
        if zh_text is not None:
            self.check_readme_common("README.md", zh_text, zh=True)
            self.check_readme_m2_parity("README.md", zh_text, zh=True)
        en_text = self.read_text("README.en.md")
        if en_text is not None:
            self.check_readme_common("README.en.md", en_text, zh=False)
            self.check_readme_m2_parity("README.en.md", en_text, zh=False)

    def canonical_version(self) -> str | None:
        text = self.read_text("EngineRust/Cargo.toml")
        if text is None:
            return None
        match = re.search(r'^version = "([^"]+)"', text, re.MULTILINE)
        if not match:
            self.errors.append("EngineRust/Cargo.toml: no package version found")
            return None
        return match.group(1).strip()

    def check_release_notes(self) -> None:
        rel = "ReleaseNotes.md"
        text = self.read_text(rel)
        if text is None:
            return
        version = self.canonical_version()
        if version:
            self.check(
                f"## KeyKey for macOS v{version}" in text,
                f"{rel}: missing heading '## KeyKey for macOS v{version}'",
            )
        self.require_all(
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
                "KeyKeyMac-1.1.4.pkg",
                "KeyKeyMac-1.1.4-Universal.dmg",
                "**Full Changelog**",
            ],
            "release notes",
        )
        self.check(
            "不符即不要安裝" in text and "do not install" in text.lower(),
            f"{rel}: missing mismatch = do not install guidance in both languages",
        )
        self.check(
            "README.md" in text and "README.en.md" in text,
            f"{rel}: missing links to README trust model / Gatekeeper guidance",
        )
        self.check_forbidden_global_disable(rel, text)
        self.check_stale_claims(rel, text)

    def check_installer_html(self) -> None:
        for locale, expectations in HTML_LOCALES.items():
            for name in ("Welcome.html", "Conclusion.html"):
                rel = f"Packaging/macOS/Resources/{locale}.lproj/{name}"
                text = self.read_text(rel)
                if text is None:
                    continue
                for needle in expectations["unsigned"]:
                    found = (
                        needle in text.lower()
                        if locale == "en"
                        else needle in text
                    )
                    self.check(
                        found,
                        f"{rel}: missing localized unsigned/notarized wording {needle!r}",
                    )
                self.require_all(
                    rel,
                    text,
                    ["Gatekeeper", "SHA256SUMS.txt", "shasum -a 256 -c"],
                    "installer trust",
                )
                self.check(
                    "SHA-256" in text or "SHA256SUMS" in text,
                    f"{rel}: missing SHA-256 / SHA256SUMS reference",
                )
                self.check(
                    any(token in text.lower() for token in expectations["disable"]),
                    f"{rel}: missing no-global-disable statement",
                )
                self.check_forbidden_global_disable(rel, text)
                self.check_stale_claims(rel, text)
                # Version heading must remain present (also enforced by version checker).
                if name == "Welcome.html":
                    version = self.canonical_version()
                    if version:
                        self.check(
                            f"(v{version})" in text or f"（v{version}）" in text,
                            f"{rel}: missing version (v{version}) in heading",
                        )

    def run_renderer(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RENDERER), *args],
            capture_output=True,
            text=True,
            cwd=str(self.root),
        )

    def check_renderer(self) -> None:
        if not RENDERER.is_file():
            self.errors.append(f"missing release notes renderer: {RENDERER}")
            return
        version = self.canonical_version()
        if not version:
            return
        tag = f"v{version}"
        notes_text = self.read_text("ReleaseNotes.md")
        if notes_text is None:
            return
        curated_heading = f"## KeyKey for macOS v{version}"

        with tempfile.TemporaryDirectory(prefix="kk-release-docs-") as tmp:
            tmp_dir = Path(tmp)
            unsigned_out = tmp_dir / "unsigned-notes.md"
            signed_out = tmp_dir / "signed-notes.md"

            common_args = [
                "--release-notes",
                str(self.root / "ReleaseNotes.md"),
                "--version",
                version,
                "--tag",
                tag,
                "--owner",
                "HarryW00",
                "--repo",
                "KeyKeyMac",
            ]

            result = self.run_renderer(
                [
                    *common_args,
                    "--signing-mode",
                    "unsigned-unnotarized",
                    "--update-auth-mode",
                    "unsigned",
                    "--previous-tag",
                    "v1.1.3",
                    "--output",
                    str(unsigned_out),
                ]
            )
            self.check(
                result.returncode == 0,
                f"renderer failed (unsigned): {result.stderr.strip()}",
            )
            if unsigned_out.is_file():
                rendered = unsigned_out.read_text(encoding="utf-8")
                self.check(
                    "UNSIGNED" in rendered,
                    "unsigned rendered notes: missing UNSIGNED notice",
                )
                self.check(
                    "未簽署" in rendered,
                    "unsigned rendered notes: missing 未簽署 notice",
                )
                self.check(
                    "Update authenticity: unsigned / unkeyed" in rendered,
                    "unsigned rendered notes: missing unsigned/unkeyed authenticity notice",
                )
                self.check(
                    "refuses to stage or open unverified updates" in rendered,
                    "unsigned rendered notes: missing updater refusal notice",
                )
                self.check(
                    "拒絕暫存或開啟未經驗證的更新" in rendered,
                    "unsigned rendered notes: missing Chinese updater refusal notice",
                )
                self.check(
                    curated_heading in rendered,
                    f"unsigned rendered notes: missing curated heading {curated_heading!r}",
                )
                self.check(
                    "### 下載與校驗 / Downloads & Checksums" in rendered,
                    "unsigned rendered notes: curated download/checksum section lost",
                )
                footer = f"compare/v1.1.3...{tag}"
                footer_count = rendered.count(footer)
                self.check(
                    footer_count == 1,
                    f"unsigned rendered notes: expected compare footer once, found {footer_count}",
                )
                self.check(
                    rendered.index("UNSIGNED") < rendered.index(curated_heading),
                    "unsigned rendered notes: status notice must precede curated notes",
                )

            fingerprint = "0123456789abcdef" * 4
            result = self.run_renderer(
                [
                    *common_args,
                    "--signing-mode",
                    "signed-notarized",
                    "--update-auth-mode",
                    "signed",
                    "--update-auth-key-fingerprint",
                    fingerprint,
                    "--output",
                    str(signed_out),
                ]
            )
            self.check(
                result.returncode == 0,
                f"renderer failed (signed): {result.stderr.strip()}",
            )
            if signed_out.is_file():
                rendered = signed_out.read_text(encoding="utf-8")
                notice_part = rendered.split(curated_heading, 1)[0]
                self.check("SIGNED" in notice_part, "signed rendered notes: missing SIGNED notice")
                self.check(
                    "已使用 Apple Developer ID" in notice_part,
                    "signed rendered notes: missing Apple Developer ID notice",
                )
                self.check(
                    "Update authenticity: project-signed (Ed25519)" in notice_part,
                    "signed rendered notes: missing project-signed authenticity notice",
                )
                self.check(
                    fingerprint in notice_part,
                    "signed rendered notes: missing pinned key fingerprint",
                )
                self.check(
                    "UNSIGNED" not in notice_part and "未簽署" not in notice_part,
                    "signed rendered notes: generated notice must not carry stale unsigned warning",
                )
                self.check(
                    "`.pkg`" in notice_part and "`.dmg`" in notice_part,
                    "signed rendered notes: notice must mention both .pkg and .dmg",
                )
                self.check(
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
            result = self.run_renderer(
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
            self.check(
                result.returncode == 0,
                f"renderer failed (fixture footer): {result.stderr.strip()}",
            )
            if fixture_out.is_file():
                rendered = fixture_out.read_text(encoding="utf-8")
                expected_footer = (
                    f"**Full Changelog**: https://github.com/HarryW00/KeyKeyMac/compare/v1.1.2...{tag}"
                )
                self.check(
                    rendered.count(expected_footer) == 1,
                    "rendered notes: previous-tag footer must appear exactly once",
                )

    def check_release_channel(self) -> None:
        rel = "Tools/release-channel.conf"
        text = self.read_text(rel)
        if text is None:
            return
        pairs: dict[str, str] = {}
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if "=" not in line:
                self.errors.append(f"{rel}: malformed line {raw!r}")
                continue
            key, value = (part.strip() for part in line.split("=", 1))
            pairs[key] = value
        self.check("owner" in pairs and bool(pairs["owner"]), f"{rel}: missing owner key")
        self.check("repo" in pairs and bool(pairs["repo"]), f"{rel}: missing repo key")
        self.check(
            pairs.get("owner") == "HarryW00" and pairs.get("repo") == "KeyKeyMac",
            f"{rel}: fork branch channel must be HarryW00/KeyKeyMac, got "
            f"{pairs.get('owner')}/{pairs.get('repo')}",
        )
        self.check(
            "keithligh" in text and "KeyKeyMac" in text and "reset" in text.lower(),
            f"{rel}: missing comment noting upstream export resets to keithligh/KeyKeyMac",
        )

    def _extract_repo_path(self, span: str) -> tuple[str, bool] | None:
        """Return (repo-relative path, direct-execution) from a backticked span."""
        special_paths = ("Packaging/macOS/Uninstall KeyKeyMac.command",)
        for special in special_paths:
            for prefix in ("", "./"):
                if span.startswith(prefix + special):
                    path = prefix + special
                    return path[2:] if path.startswith("./") else path, bool(prefix)
        for token in span.split():
            cleaned = token.strip("\"'")
            if cleaned.startswith("./"):
                candidate = cleaned[2:]
                if candidate.startswith(REPO_PATH_PREFIXES):
                    return candidate, True
            elif cleaned.startswith(REPO_PATH_PREFIXES):
                return cleaned, False
        return None

    def _check_repo_path(self, rel: str, span: str, path: str, direct: bool) -> None:
        if any(ch in path for ch in ("*", "<", ">", "$", "|", "{", "}", "...")):
            return
        if path.startswith(("dist/", "build/", "release-notes.md")):
            return
        path = path.rstrip(".,;)")
        if not path:
            return
        target = self.root / path
        is_dir_ref = path.endswith("/") or (target.is_dir() and not target.suffix)
        exists = target.is_dir() if is_dir_ref else target.is_file()
        if not exists:
            self.errors.append(
                f"{rel}: referenced path/command does not exist: {path!r} (in `{span}`)"
            )
            return
        if direct and not is_dir_ref:
            self.check(
                os.access(target, os.X_OK),
                f"{rel}: referenced command is not executable: {path!r} (in `{span}`)",
            )

    def check_release_procedure(self) -> None:
        rel = "docs/RELEASE_PROCEDURE.md"
        text = self.read_text(rel)
        if text is None:
            return
        for source in RELEASE_PROCEDURE_LINK_SOURCES:
            other = self.read_text(source)
            if other is not None:
                self.check(
                    "docs/RELEASE_PROCEDURE.md" in other,
                    f"{source}: missing link to docs/RELEASE_PROCEDURE.md",
                )

        self.require_all(
            rel,
            text,
            [
                "# KeyKeyMac Maintainer Release Procedure",
                "## 1. Prerequisites and Authorization",
                "## 2. Pre-Release Verification (Local and CI)",
                "## 3. Draft PR Preparation and Merge",
                "## 4. Maintainer Version Bump (After Merge, Maintainer Only)",
                "## 5. Signing and Authenticity Mode Decision",
                "## 6. Tag and Publish",
                "## 7. Post-Release Verification",
                "## 8. Failure Handling and Stop/Resume",
                "## 9. Reference Link Table and Automated Checks",
                "Maintainer-only",
                "gh auth status",
                "cargo test --manifest-path EngineRust/Cargo.toml",
                "./Tools/run-c-abi-tests.sh",
                "./Tools/run-c-abi-tests.sh --asan",
                "./Tools/run-sanitizer-tests.sh asan",
                "./Tools/run-sanitizer-tests.sh tsan",
                "./Tools/run-sanitizer-tests.sh swift",
                "./Tools/run-sanitizer-tests.sh scheduled",
                "./Tools/build-macos.sh --package",
                "python3 Tools/check-version-consistency.py --repo-root .",
                "python3 Tools/audit-privacy-license.py --repo-root . --source-only",
                "python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode",
                "python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only",
                "python3 Tools/verify-sync-guards.py --repo-root .",
                "python3 Tools/check-ffi-contract.py --repo-root .",
                "python3 Tools/test-inventory.py --check-docs",
                "python3 Tools/test-surface-inventory.py --repo-root .",
                "bash Tools/run-fixture-tests.sh",
                "swift build",
                "python3 Tools/release/render-release-notes.py",
                "bash Tools/release/verify-release-assets.sh",
                "swift Tools/release/keykey-update-auth.swift",
                "--signing-mode",
                "--update-auth-mode",
                "--update-auth-key-fingerprint",
                "unsigned-unnotarized",
                "signed-notarized",
                "unsigned-unkeyed",
                "project-signed",
                "dist/SIGNING_MODE",
                "APPLE_DEV_ID_APP",
                "APPLE_DEV_ID_INSTALLER",
                "APPLE_NOTARY_PROFILE",
                "gh pr create",
                "git tag -a",
                "git push origin",
                "gh workflow run",
                "allow_signing_mode_change",
                "gh release create",
                "gh release upload",
                "gh release edit",
                "gh release view",
                "gh release download",
                "shasum -a 256 -c SHA256SUMS.txt",
                "gh attestation verify",
                "clobber",
                "rollback",
                "hotfix",
                "Stop.",
                "Resume",
                # Required blocker/prerequisite disclosures:
                "Apple Developer Program",
                "Developer ID",
                "notary credentials",
                "not available",
                "externally blocked",
                "update_public_keys",
                "not rolled out",
                "offline",
                "rotation",
                "docs/KEY_CUSTODY.md",
                "keygen",
                "explicitly excluded",
                "keithligh/KeyKeyMac",
                "keithligh/KeyKeyWin",
                "draft pull request",
                "not merged",
                "no version bump",
                "no git tag",
                "no GitHub Release",
                "unsigned/unnotarized",
            ],
            "release procedure",
        )

        # Parse backticked commands/paths and verify existence/executable.
        for span in re.findall(r"`([^`\n]+)`", text):
            extracted = self._extract_repo_path(span.strip())
            if extracted is None:
                continue
            path, direct = extracted
            self._check_repo_path(rel, span.strip(), path, direct)

        # Every explicit fixture suite named in procedure/SYSTEM_KNOWLEDGE exists.
        for doc_rel in ("docs/RELEASE_PROCEDURE.md", "docs/SYSTEM_KNOWLEDGE.md"):
            doc_text = self.read_text(doc_rel)
            if doc_text is None:
                continue
            for suite in sorted(set(re.findall(r"Tools/tests/test_[A-Za-z0-9_]+\.(?:py|sh)", doc_text))):
                self.check(
                    (self.root / suite).is_file(),
                    f"{doc_rel}: references missing fixture suite {suite!r}",
                )

        self.check_forbidden_global_disable(rel, text)
        self.check_stale_claims(rel, text)

    def check_release_materials(self) -> None:
        rel = "docs/RELEASE_MATERIALS_M2.md"
        text = self.read_text(rel)
        if text is None:
            return
        self.check(bool(text.strip()), f"{rel}: draft materials file is empty")
        normalized = re.sub(r"\s+", " ", re.sub(r"(?m)^\s*>\s?", "", text))
        self.require_all(
            rel,
            normalized,
            [
                "Maintainer draft",
                "release announcement",
                "no new version heading",
                "version bump",
                "draft pull request",
                "not merged",
                "feature/keykeymac-m2-hardening",
                "canonical version remains `1.1.4`",
                "docs/RELEASE_PROCEDURE.md",
                "docs/KEY_CUSTODY.md",
                "Remaining external blockers",
                "Apple Developer Program",
                "not available",
                "unsigned-unkeyed",
                "update_public_keys",
                "explicitly excluded",
                "Maintainer-only",
            ],
            "release materials draft",
        )
        self.check(
            re.search(r"^##\s+KeyKey for macOS v", text, re.MULTILINE) is None,
            f"{rel}: maintainer draft must not add a '## KeyKey for macOS v' version heading",
        )
        self.check_forbidden_global_disable(rel, text)
        self.check_stale_claims(rel, text)

    def check_version_boundary(self) -> None:
        version = self.canonical_version()
        self.check(
            version == CANONICAL_VERSION,
            f"EngineRust/Cargo.toml: canonical version must remain {CANONICAL_VERSION} "
            f"(no milestone version bump), got {version!r}",
        )
        notes = self.read_text("ReleaseNotes.md")
        if notes is not None:
            headings = re.findall(r"^##\s+KeyKey for macOS v([^\s]+)\s*$", notes, re.MULTILINE)
            self.check(
                headings == [CANONICAL_VERSION],
                f"ReleaseNotes.md: expected exactly one version heading "
                f"'## KeyKey for macOS v{CANONICAL_VERSION}', got {headings!r}",
            )
        for rel in ("README.md", "README.en.md"):
            text = self.read_text(rel)
            if text is None:
                continue
            self.check(
                f"v{CANONICAL_VERSION}" in text,
                f"{rel}: missing canonical version v{CANONICAL_VERSION}",
            )

    def check_ci_command_parity(self) -> None:
        for workflow_rel, command in WORKFLOW_PARITY_COMMANDS:
            workflow_text = self.read_text(workflow_rel)
            if workflow_text is None:
                continue
            self.check(
                command in workflow_text,
                f"{workflow_rel}: missing required CI command {command!r} "
                f"(must stay aligned with docs/RELEASE_PROCEDURE.md)",
            )

    def check_docs_suite_commands(self) -> None:
        procedure = self.read_text("docs/RELEASE_PROCEDURE.md")
        if procedure is not None:
            for suite in (
                "Tools/tests/test_release_docs.py",
                "Tools/tests/test_config_version.py",
                "Tools/tests/test_render_notes.py",
                "Tools/tests/test_ci_workflows.py",
                "Tools/tests/test_test_harness.py",
                "bash Tools/run-fixture-tests.sh",
                "python3 Tools/test-inventory.py --check-docs",
                "python3 Tools/test-surface-inventory.py --repo-root .",
            ):
                self.check(
                    suite in procedure,
                    f"docs/RELEASE_PROCEDURE.md: automated release-doc checks must list {suite!r}",
                )

    def check_all(self) -> list[str]:
        self.check_readmes()
        self.check_release_notes()
        self.check_installer_html()
        if self.include_renderer:
            self.check_renderer()
        self.check_release_channel()
        self.check_release_procedure()
        self.check_release_materials()
        self.check_version_boundary()
        self.check_ci_command_parity()
        self.check_docs_suite_commands()
        return self.errors


def _seed_fixture_root(root: Path) -> None:
    """Create a lightweight temp repository mirror for negative doc fixtures."""
    if (REPO_ROOT / "Tools").is_dir():
        for path in sorted((REPO_ROOT / "Tools").rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
            if os.access(path, os.X_OK):
                target.chmod(0o755)
    for subdir, pattern in (
        ("docs", "*.md"),
        ("Packaging/macOS", "*"),
        ("MacOS", "*"),
        ("include", "*"),
        (".github/workflows", "*.yml"),
    ):
        base = REPO_ROOT / subdir
        if not base.is_dir():
            continue
        for path in sorted(base.rglob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_text("\n", encoding="utf-8")
    for rel in FIXTURE_CONTENT_FILES:
        source = REPO_ROOT / rel
        if not source.is_file():
            continue
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    cargo = REPO_ROOT / "EngineRust" / "Cargo.toml"
    if cargo.is_file():
        target = root / "EngineRust" / "Cargo.toml"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(cargo.read_text(encoding="utf-8"), encoding="utf-8")


def _run_doc_fixture(
    overrides: dict[str, str] | None = None,
    removed: set[str] | None = None,
) -> list[str]:
    overrides = overrides or {}
    removed = removed or set()
    with tempfile.TemporaryDirectory(prefix="kk-release-docs-fixture-") as tmp:
        root = Path(tmp)
        _seed_fixture_root(root)
        for rel in removed:
            target = root / rel
            if target.exists():
                target.unlink()
        for rel, text in overrides.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return Checker(root, include_renderer=False).check_all()


def _base_text(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _expect_doc_failure(
    label: str,
    *,
    overrides: dict[str, str] | None = None,
    removed: set[str] | None = None,
    expect: list[str],
) -> None:
    failures = _run_doc_fixture(overrides=overrides, removed=removed)
    if not failures:
        raise AssertionError(f"{label}: expected release-doc check failure but passed")
    matched = [
        failure
        for failure in failures
        if all(substring in failure for substring in expect)
    ]
    if not matched:
        joined = "\n".join(failures[:20])
        raise AssertionError(f"{label}: no failure named {expect}; got:\n{joined}")


def run_negative_fixtures() -> None:
    readme_en = _base_text("README.en.md")
    readme_zh = _base_text("README.md")
    procedure = _base_text("docs/RELEASE_PROCEDURE.md")

    _expect_doc_failure(
        "stale 114 Rust count",
        overrides={"README.en.md": readme_en.replace(
            "129 unit + 12 ABI + 5 Unicode", "114 Rust unit + 12 ABI + 5 Unicode"
        )},
        expect=["README.en.md", "114 Rust"],
    )
    _expect_doc_failure(
        "stale 114 Chinese count",
        overrides={"README.md": readme_zh.replace(
            "129 單元 + 12 ABI + 5 Unicode", "114 項 + 12 ABI + 5 Unicode"
        )},
        expect=["README.md", "114 項"],
    )
    _expect_doc_failure(
        "stale (107) token",
        overrides={"ReleaseNotes.md": _base_text("ReleaseNotes.md") + "\n(107)\n"},
        expect=["ReleaseNotes.md", "(107)"],
    )
    _expect_doc_failure(
        "global Gatekeeper disable",
        overrides={"README.md": readme_zh + "\nRun `spctl --master-disable`.\n"},
        expect=["README.md", "spctl --master-disable"],
    )
    _expect_doc_failure(
        "signed/notarized overclaim",
        overrides={"README.en.md": readme_en + "\nThis release is signed and notarized.\n"},
        expect=["README.en.md", "overclaim"],
    )
    _expect_doc_failure(
        "README missing M2 blocker token",
        overrides={"README.en.md": readme_en.replace(
            "Apple Developer Program", "Apple account"
        )},
        expect=["README.en.md", "Apple Developer Program"],
    )
    _expect_doc_failure(
        "README missing release procedure link",
        overrides={"README.en.md": readme_en.replace(
            "docs/RELEASE_PROCEDURE.md", "docs/OTHER.md"
        )},
        expect=["README.en.md", "docs/RELEASE_PROCEDURE.md"],
    )
    _expect_doc_failure(
        "CONTRIBUTING missing release procedure link",
        overrides={"CONTRIBUTING.en.md": _base_text("CONTRIBUTING.en.md").replace(
            "docs/RELEASE_PROCEDURE.md", "docs/OTHER.md"
        )},
        expect=["CONTRIBUTING.en.md", "docs/RELEASE_PROCEDURE.md"],
    )
    _expect_doc_failure(
        "release procedure missing",
        removed={"docs/RELEASE_PROCEDURE.md"},
        expect=["docs/RELEASE_PROCEDURE.md", "cannot read file"],
    )
    _expect_doc_failure(
        "release procedure missing blocker",
        overrides={"docs/RELEASE_PROCEDURE.md": procedure.replace(
            "Apple Developer Program", "Apple account"
        )},
        expect=["docs/RELEASE_PROCEDURE.md", "Apple Developer Program"],
    )
    _expect_doc_failure(
        "release procedure missing runner command",
        overrides={"docs/RELEASE_PROCEDURE.md": procedure.replace(
            "bash Tools/run-fixture-tests.sh", "bash Tools/run-other-tests.sh"
        )},
        expect=["docs/RELEASE_PROCEDURE.md", "bash Tools/run-fixture-tests.sh"],
    )
    _expect_doc_failure(
        "release procedure references missing script",
        overrides={"docs/RELEASE_PROCEDURE.md": procedure
            + "\nFixture missing tool: `./Tools/missing-tool.sh --flag`.\n"},
        expect=["docs/RELEASE_PROCEDURE.md", "Tools/missing-tool.sh", "does not exist"],
    )
    _expect_doc_failure(
        "release procedure references nonexistent fixture suite",
        overrides={"docs/RELEASE_PROCEDURE.md": procedure
            + "\nFixture missing suite: `Tools/tests/test_ghost.py`.\n"},
        expect=["docs/RELEASE_PROCEDURE.md", "test_ghost.py"],
    )
    _expect_doc_failure(
        "release materials adds version heading",
        overrides={"docs/RELEASE_MATERIALS_M2.md": _base_text("docs/RELEASE_MATERIALS_M2.md")
            + "\n## KeyKey for macOS v1.2.0\n"},
        expect=["docs/RELEASE_MATERIALS_M2.md", "version heading"],
    )
    _expect_doc_failure(
        "canonical version bumped",
        overrides={"EngineRust/Cargo.toml": _base_text("EngineRust/Cargo.toml").replace(
            'version = "1.1.4"', 'version = "1.2.0"'
        )},
        expect=["EngineRust/Cargo.toml", "canonical version must remain 1.1.4"],
    )
    _expect_doc_failure(
        "installer HTML recommends global disable",
        overrides={
            "Packaging/macOS/Resources/en.lproj/Welcome.html": _base_text(
                "Packaging/macOS/Resources/en.lproj/Welcome.html"
            )
            + "\n<p>spctl --master-disable</p>\n"
        },
        expect=["Packaging/macOS/Resources/en.lproj/Welcome.html", "spctl --master-disable"],
    )
    _expect_doc_failure(
        "CI workflow missing fixture runner command",
        overrides={".github/workflows/ci-release.yml": _base_text(
            ".github/workflows/ci-release.yml"
        ).replace(
            "run: bash Tools/run-fixture-tests.sh",
            "run: python3 Tools/verify-sync-guards.py --repo-root .",
        )},
        expect=[".github/workflows/ci-release.yml", "bash Tools/run-fixture-tests.sh"],
    )


def main() -> int:
    errors = Checker(REPO_ROOT).check_all()
    try:
        run_negative_fixtures()
    except AssertionError as exc:
        errors.append(f"negative fixture failed: {exc}")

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
