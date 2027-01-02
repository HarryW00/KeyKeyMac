#!/usr/bin/env python3
"""Tests for generate-release-config.py and check-version-consistency.py."""

from __future__ import annotations

import base64
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
GENERATOR = TOOLS_DIR / "generate-release-config.py"
CHECKER = TOOLS_DIR / "check-version-consistency.py"

VALID_CONFIG = "owner=example-org\nrepo=ExampleRepo\n"

KEY1_BYTES = bytes(range(32))
KEY1_B64 = base64.b64encode(KEY1_BYTES).decode("ascii")
KEY1_FP = hashlib.sha256(KEY1_BYTES).hexdigest()
KEY2_BYTES = bytes([0xFB]) * 32
KEY2_B64 = base64.b64encode(KEY2_BYTES).decode("ascii")
KEY2_FP = hashlib.sha256(KEY2_BYTES).hexdigest()
KEY3_BYTES = bytes((i * 7 + 3) % 256 for i in range(32))
KEY3_B64 = base64.b64encode(KEY3_BYTES).decode("ascii")


def read_repo_channel_config() -> dict[str, str]:
    """Parse active key=value pairs from the repo release-channel.conf."""
    config_path = TOOLS_DIR / "release-channel.conf"
    values: dict[str, str] = {}
    for raw in config_path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise AssertionError(f"malformed release-channel.conf line: {raw!r}")
        values[key.strip()] = value.strip()
    return values


def run_generator(config: Path, version: str, output: Path):
    return subprocess.run(
        [
            sys.executable,
            str(GENERATOR),
            "--config",
            str(config),
            "--version",
            version,
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
    )


class GenerateReleaseConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "release-channel.conf"

    def tearDown(self):
        self.tmp.cleanup()

    def write_config(self, content: str) -> Path:
        self.config.write_text(content, encoding="utf-8")
        return self.config

    def assert_config_rejected(self, content: str, *needles: str):
        self.write_config(content)
        output = self.dir / "out.swift"
        if output.exists():
            output.unlink()
        result = run_generator(self.config, "1.0.0", output)
        self.assertNotEqual(result.returncode, 0, f"accepted config: {content!r}")
        self.assertIn("[ERROR]", result.stderr)
        for needle in needles:
            self.assertIn(needle, result.stderr)
        self.assertFalse(output.exists(), "rejected config must not write output")
        return result

    def test_valid_config_generates_expected_swift(self):
        self.write_config(
            "# comment line\n\n"
            "owner=example-org\n"
            "repo=ExampleRepo # inline comment\n"
        )
        output = self.dir / "nested" / "KeyKeyBuildConfig.swift"
        result = run_generator(self.config, "2.3.4", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        swift = output.read_text(encoding="utf-8")
        self.assertIn("public enum KeyKeyBuildConfig", swift)
        self.assertIn('public static let appVersion = "2.3.4"', swift)
        self.assertIn('public static let updateChannelOwner = "example-org"', swift)
        self.assertIn('public static let updateChannelRepo = "ExampleRepo"', swift)
        self.assertIn(
            'public static let updateChannelSlug = "example-org/ExampleRepo"', swift
        )
        self.assertIn(
            'public static let updateChannelAPIURL = "https://api.github.com/repos/example-org/ExampleRepo/releases/latest"',
            swift,
        )
        self.assertIn(
            'public static let updateChannelPageURL = "https://github.com/example-org/ExampleRepo/releases"',
            swift,
        )
        self.assertIn(
            'public static let updateChannelDownloadBaseURL = "https://github.com/example-org/ExampleRepo/releases/download"',
            swift,
        )
        self.assertIn('public static let updateAuthenticityMode = "unsigned-unkeyed"', swift)
        self.assertIn("public static let updatePublicKeysBase64: [String] = []", swift)
        self.assertIn("public static let updateSigningKeyFingerprints: [String] = []", swift)
        self.assertIn(
            'public static let updateAuthStatementAssetName = "KeyKeyMac-UpdateAuth.json"',
            swift,
        )
        # Ensure atomic write left no temp siblings
        self.assertEqual([p.name for p in output.parent.iterdir()], ["KeyKeyBuildConfig.swift"])

    def test_repo_default_config_is_unsigned_unkeyed(self):
        repo_config = TOOLS_DIR / "release-channel.conf"
        parsed = read_repo_channel_config()
        self.assertNotIn("update_public_keys", parsed)
        expected_owner = parsed["owner"]
        expected_repo = parsed["repo"]
        self.assertTrue(expected_owner)
        self.assertTrue(expected_repo)

        output = self.dir / "out.swift"
        result = run_generator(repo_config, "1.1.4", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        swift = output.read_text(encoding="utf-8")
        self.assertIn('public static let updateAuthenticityMode = "unsigned-unkeyed"', swift)
        self.assertIn("public static let updatePublicKeysBase64: [String] = []", swift)
        self.assertIn("public static let updateSigningKeyFingerprints: [String] = []", swift)
        self.assertIn(
            'public static let updateAuthStatementAssetName = "KeyKeyMac-UpdateAuth.json"',
            swift,
        )
        self.assertIn(
            f'public static let updateChannelOwner = "{expected_owner}"', swift
        )
        self.assertIn(f'public static let updateChannelRepo = "{expected_repo}"', swift)
        self.assertIn(
            f'public static let updateChannelSlug = "{expected_owner}/{expected_repo}"',
            swift,
        )
        self.assertIn('public static let appVersion = "1.1.4"', swift)
        self.assertIn("unsigned-unkeyed", result.stdout)

    def test_one_public_key_generates_project_signed_mode(self):
        self.write_config(VALID_CONFIG + f"update_public_keys={KEY1_B64}\n")
        output = self.dir / "out.swift"
        result = run_generator(self.config, "1.2.3", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        swift = output.read_text(encoding="utf-8")
        self.assertIn('public static let appVersion = "1.2.3"', swift)
        self.assertIn('public static let updateChannelOwner = "example-org"', swift)
        self.assertIn('public static let updateChannelRepo = "ExampleRepo"', swift)
        self.assertIn('public static let updateAuthenticityMode = "project-signed"', swift)
        self.assertIn(
            f'public static let updatePublicKeysBase64: [String] = ["{KEY1_B64}"]', swift
        )
        self.assertIn(
            f'public static let updateSigningKeyFingerprints: [String] = ["{KEY1_FP}"]',
            swift,
        )
        self.assertIn(
            'public static let updateAuthStatementAssetName = "KeyKeyMac-UpdateAuth.json"',
            swift,
        )
        self.assertEqual(len(KEY1_FP), 64)
        self.assertEqual(KEY1_FP, KEY1_FP.lower())
        self.assertIn("project-signed", result.stdout)
        self.assertIn(KEY1_FP, result.stdout)

    def test_two_public_keys_generate_in_config_order(self):
        for first, second in ((KEY1_B64, KEY2_B64), (KEY2_B64, KEY1_B64)):
            first_fp = hashlib.sha256(base64.b64decode(first)).hexdigest()
            second_fp = hashlib.sha256(base64.b64decode(second)).hexdigest()
            with self.subTest(first=first):
                self.write_config(VALID_CONFIG + f"update_public_keys={first},{second}\n")
                output = self.dir / "out.swift"
                result = run_generator(self.config, "1.2.3", output)
                self.assertEqual(result.returncode, 0, result.stderr)
                swift = output.read_text(encoding="utf-8")
                self.assertIn('public static let updateAuthenticityMode = "project-signed"', swift)
                self.assertIn(
                    f'public static let updatePublicKeysBase64: [String] = ["{first}", "{second}"]',
                    swift,
                )
                self.assertIn(
                    "public static let updateSigningKeyFingerprints: [String] = "
                    f'["{first_fp}", "{second_fp}"]',
                    swift,
                )
                self.assertNotEqual(first_fp, second_fp)

    def test_comments_and_blank_lines_around_public_keys(self):
        self.write_config(
            "# header comment\n\n"
            "owner=example-org\n"
            "repo=ExampleRepo\n"
            "  # comment mentioning update_public_keys=ignored\n\n"
            f"update_public_keys = {KEY1_B64}  # one pinned key\n"
        )
        output = self.dir / "out.swift"
        result = run_generator(self.config, "1.2.3", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        swift = output.read_text(encoding="utf-8")
        self.assertIn(f'updateSigningKeyFingerprints: [String] = ["{KEY1_FP}"]', swift)

    def test_generated_swift_isolated_from_ime_tokens(self):
        # Use a generic temp config so the assertion stays valid in any fork.
        self.write_config(VALID_CONFIG + f"update_public_keys={KEY1_B64}\n")
        output = self.dir / "out.swift"
        result = run_generator(self.config, "1.2.3", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        swift = output.read_text(encoding="utf-8")
        self.assertNotIn("import ", swift)
        self.assertNotIn("CryptoKit", swift)
        # The repo's configured owner (fork or upstream) must not leak in.
        repo_owner = read_repo_channel_config()["owner"]
        self.assertTrue(repo_owner)
        if repo_owner.lower() != "example-org":
            self.assertNotIn(repo_owner, swift)
        self.assertNotIn("private", swift.lower())
        # Only the three pre-existing channel URL constants mention network hosts.
        self.assertEqual(swift.count("https://"), 3)
        self.assertTrue(str(output).startswith(str(self.dir)))

    def test_valid_prerelease_version(self):
        self.write_config(VALID_CONFIG)
        output = self.dir / "out.swift"
        result = run_generator(self.config, "1.2.3-beta.1", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('appVersion = "1.2.3-beta.1"', output.read_text(encoding="utf-8"))

    def test_rejects_missing_config_file(self):
        output = self.dir / "out.swift"
        result = run_generator(self.dir / "nope.conf", "1.0.0", output)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(output.exists())

    def test_rejects_missing_owner(self):
        self.write_config("repo=ExampleRepo\n")
        result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("owner", result.stderr)

    def test_rejects_missing_repo(self):
        self.write_config("owner=example-org\n")
        result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("repo", result.stderr)

    def test_rejects_bad_characters(self):
        for value in ("bad owner", "bad/owner", "bad$owner", "bad;owner", "bad@owner"):
            with self.subTest(value=value):
                self.write_config(f"owner={value.strip()}\nrepo=ExampleRepo\n")
                result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
                self.assertNotEqual(result.returncode, 0, f"accepted {value!r}")
                self.assertIn("[ERROR]", result.stderr)

    def test_rejects_slash_and_dotdot(self):
        cases = [
            "owner=example/org\nrepo=ExampleRepo\n",
            "owner=example-org\nrepo=Example/Repo\n",
            "owner=..\nrepo=ExampleRepo\n",
            "owner=example..org\nrepo=ExampleRepo\n",
            "owner=.hidden\nrepo=ExampleRepo\n",
            "owner=-bad\nrepo=ExampleRepo\n",
        ]
        for content in cases:
            with self.subTest(content=content):
                self.write_config(content)
                result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
                self.assertNotEqual(result.returncode, 0, f"accepted {content!r}")
                self.assertIn("[ERROR]", result.stderr)

    def test_rejects_duplicate_keys(self):
        self.write_config("owner=example-org\nowner=other-org\nrepo=ExampleRepo\n")
        result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate", result.stderr.lower())

    def test_rejects_unknown_key(self):
        self.write_config("owner=example-org\nrepo=ExampleRepo\nextra=value\n")
        result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown", result.stderr.lower())

    def test_rejects_malformed_line(self):
        self.write_config("owner=example-org\nnot-a-key-value\nrepo=ExampleRepo\n")
        result = run_generator(self.config, "1.0.0", self.dir / "out.swift")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_rejects_bad_version(self):
        for version in ("1.0", "v1.0.0", "1.0.0+", "abc", ""):
            with self.subTest(version=version):
                self.write_config(VALID_CONFIG)
                result = run_generator(self.config, version, self.dir / "out.swift")
                self.assertNotEqual(result.returncode, 0, f"accepted version {version!r}")
                self.assertIn("[ERROR]", result.stderr)

    def test_rejects_malformed_public_key_base64(self):
        self.assertEqual(KEY1_B64[-1], "=")
        cases = [
            (KEY1_B64.rstrip("="), "padding/length"),
            (KEY1_B64 + "=", "padding/length"),
            (KEY1_B64[:10] + " " + KEY1_B64[10:], "whitespace"),
            (KEY1_B64[:5] + "*" + KEY1_B64[6:], "standard base64"),
            (KEY2_B64.replace("/", "_"), "standard base64"),
            (KEY2_B64.replace("+", "-"), "standard base64"),
            (KEY1_B64[:-2] + "9=", "not canonical"),
        ]
        for key, needle in cases:
            with self.subTest(key=key):
                self.assert_config_rejected(
                    VALID_CONFIG + f"update_public_keys={key}\n",
                    "update_public_keys",
                    "line 3",
                    needle,
                )

    def test_rejects_whitespace_around_comma(self):
        self.assert_config_rejected(
            VALID_CONFIG + f"update_public_keys={KEY1_B64}, {KEY2_B64}\n",
            "update_public_keys",
            "line 3",
            "whitespace",
        )

    def test_rejects_wrong_public_key_length(self):
        for raw, expected_len in ((KEY1_BYTES[:31], 31), (KEY1_BYTES + b"\x20", 33)):
            encoded = base64.b64encode(raw).decode("ascii")
            with self.subTest(length=expected_len):
                self.assert_config_rejected(
                    VALID_CONFIG + f"update_public_keys={encoded}\n",
                    "update_public_keys",
                    "line 3",
                    f"must decode to 32 bytes, got {expected_len}",
                )

    def test_rejects_empty_public_key_value_and_items(self):
        cases = [
            (f"{KEY1_B64},", "empty public key at position 2"),
            (f",{KEY1_B64}", "empty public key at position 1"),
            (f"{KEY1_B64},,{KEY2_B64}", "empty public key at position 2"),
            ("", "value must not be empty"),
            ("   # deliberately empty", "value must not be empty"),
        ]
        for value, needle in cases:
            with self.subTest(value=value):
                self.assert_config_rejected(
                    VALID_CONFIG + f"update_public_keys={value}\n",
                    "update_public_keys",
                    "line 3",
                    needle,
                )

    def test_rejects_duplicate_public_keys(self):
        self.assert_config_rejected(
            VALID_CONFIG + f"update_public_keys={KEY1_B64},{KEY1_B64}\n",
            "update_public_keys",
            "line 3",
            "duplicate public key at position 2",
        )

    def test_rejects_more_than_two_public_keys(self):
        self.assert_config_rejected(
            VALID_CONFIG + f"update_public_keys={KEY1_B64},{KEY2_B64},{KEY3_B64}\n",
            "update_public_keys",
            "line 3",
            "got 3",
        )

    def test_rejects_unknown_public_keys_variant_key(self):
        self.assert_config_rejected(
            VALID_CONFIG + f"update_public_keys_extra={KEY1_B64}\n",
            "unknown key",
            "update_public_keys_extra",
            "line 3",
        )

    def test_rejected_config_leaves_existing_output_unchanged(self):
        self.write_config(VALID_CONFIG + f"update_public_keys={KEY1_B64}\n")
        output = self.dir / "out.swift"
        result = run_generator(self.config, "1.2.3", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = output.read_bytes()
        self.write_config(VALID_CONFIG + "update_public_keys=not-base64!\n")
        result = run_generator(self.config, "1.2.3", output)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertIn("update_public_keys", result.stderr)
        self.assertEqual(output.read_bytes(), before)
        self.assertEqual(
            [
                p.name
                for p in self.dir.iterdir()
                if p.name.startswith(".KeyKeyBuildConfig.")
            ],
            [],
        )


class CheckVersionConsistencyTests(unittest.TestCase):
    VERSION = "3.4.5"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._populate()

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def _populate(self):
        v = self.VERSION
        self._write("EngineRust/Cargo.toml", f'[package]\nname = "x"\nversion = "{v}"\n')
        self._write(
            "MacOS/Shared/Localization.swift",
            f'public enum KeyKeyLocalization {{\n    public static let appVersion = "{v}"\n}}\n',
        )
        for rel in ("MacOS/IME/Info.plist", "MacOS/Preferences/Info.plist"):
            self._write(
                rel,
                f"<?xml version=\"1.0\"?>\n<plist><dict>\n"
                f"    <key>CFBundleShortVersionString</key>\n    <string>{v}</string>\n"
                f"</dict></plist>\n",
            )
        self._write(
            "Tools/build-macos.sh",
            '#!/usr/bin/env bash\nVERSION="$(sed -n \'s/^version = "\\([^"]*\\)".*/\\1/p\' config | head -n 1)"\n',
        )
        self._write(
            "Packaging/macOS/Distribution.xml",
            f"<installer-gui-script>\n"
            f"  <title>KeyKey for macOS {v}</title>\n"
            f'  <choice id="c" title="KeyKey for macOS {v}" description="d">\n'
            f'    <pkg-ref id="p"/>\n'
            f"  </choice>\n"
            f'  <pkg-ref id="p" version="{v}" auth="root">x.pkg</pkg-ref>\n'
            f"</installer-gui-script>\n",
        )
        self._write(
            "Packaging/macOS/Resources/en.lproj/Welcome.html",
            f"<html><body><h1>Welcome to KeyKey for macOS (v{v})</h1></body></html>\n",
        )
        self._write(
            "Packaging/macOS/Resources/zh-Hans.lproj/Welcome.html",
            f"<html><body><h1>欢迎安装 KeyKey for macOS（v{v}）</h1></body></html>\n",
        )
        self._write(
            "Packaging/macOS/Resources/zh-Hant.lproj/Welcome.html",
            f"<html><body><h1>歡迎安裝 KeyKey for macOS（v{v}）</h1></body></html>\n",
        )
        for rel in ("README.md", "README.en.md"):
            self._write(
                rel,
                f"# Title\n"
                f'<img src="docs/assets/badge-release.svg" alt="Release v{v}" />\n'
                f"| [KeyKeyMac-{v}.pkg](https://github.com/example-org/ExampleRepo/releases/download/v{v}/KeyKeyMac-{v}.pkg) | pkg |\n"
                f"| [KeyKeyMac-{v}-Universal.dmg](https://github.com/example-org/ExampleRepo/releases/download/v{v}/KeyKeyMac-{v}-Universal.dmg) | dmg |\n"
                f"Legacy prose mentions v0.9.0 are fine.\n",
            )
        self._write(
            "ReleaseNotes.md",
            f"## KeyKey for macOS v{v}\n"
            f"- `KeyKeyMac-{v}.pkg` and `KeyKeyMac-{v}-Universal.dmg`\n"
            f"**Full Changelog**: https://github.com/example-org/ExampleRepo/compare/v0.9.0...v{v}\n",
        )
        self._write("Tools/release-channel.conf", VALID_CONFIG)

    def run_checker(self):
        return subprocess.run(
            [sys.executable, str(CHECKER), "--repo-root", str(self.root)],
            capture_output=True,
            text=True,
        )

    def assertFailsWith(self, offender: str):
        result = self.run_checker()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(offender, result.stderr)

    def test_positive_case_passes(self):
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"[PASS] Version consistency: {self.VERSION}", result.stdout)

    def test_info_plist_mismatch_fails(self):
        self._write(
            "MacOS/IME/Info.plist",
            "<plist><dict><key>CFBundleShortVersionString</key><string>9.9.9</string></dict></plist>",
        )
        self.assertFailsWith("MacOS/IME/Info.plist")

    def test_preferences_info_plist_mismatch_fails(self):
        self._write(
            "MacOS/Preferences/Info.plist",
            "<plist><dict><key>CFBundleShortVersionString</key><string>9.9.9</string></dict></plist>",
        )
        self.assertFailsWith("MacOS/Preferences/Info.plist")

    def test_localization_mismatch_fails(self):
        self._write(
            "MacOS/Shared/Localization.swift",
            'public static let appVersion = "9.9.9"\n',
        )
        self.assertFailsWith("Localization.swift")

    def test_build_script_hardcoded_mismatch_fails(self):
        self._write("Tools/build-macos.sh", '#!/usr/bin/env bash\nVERSION="9.9.9"\n')
        self.assertFailsWith("Tools/build-macos.sh")

    def test_distribution_mismatch_fails(self):
        text = (self.root / "Packaging/macOS/Distribution.xml").read_text(encoding="utf-8")
        self._write(
            "Packaging/macOS/Distribution.xml",
            text.replace(f"KeyKey for macOS {self.VERSION}", "KeyKey for macOS 9.9.9", 1),
        )
        self.assertFailsWith("Distribution.xml")

    def test_distribution_pkgref_mismatch_fails(self):
        text = (self.root / "Packaging/macOS/Distribution.xml").read_text(encoding="utf-8")
        self._write(
            "Packaging/macOS/Distribution.xml",
            text.replace(f'version="{self.VERSION}"', 'version="9.9.9"'),
        )
        self.assertFailsWith("Distribution.xml")

    def test_welcome_mismatch_fails(self):
        self._write(
            "Packaging/macOS/Resources/en.lproj/Welcome.html",
            "<html><body><h1>Welcome to KeyKey for macOS (v9.9.9)</h1></body></html>",
        )
        self.assertFailsWith("Welcome.html")

    def test_readme_artifact_mismatch_fails(self):
        self._write(
            "README.md",
            "KeyKeyMac-9.9.9.pkg\nhttps://github.com/example-org/ExampleRepo/releases/download/v9.9.9/KeyKeyMac-9.9.9.pkg\n",
        )
        self.assertFailsWith("README.md")

    def test_readme_badge_mismatch_fails(self):
        text = (self.root / "README.en.md").read_text(encoding="utf-8")
        self._write(
            "README.en.md",
            text.replace(f'alt="Release v{self.VERSION}"', 'alt="Release v9.9.9"'),
        )
        self.assertFailsWith("README.en.md")

    def test_release_notes_heading_mismatch_fails(self):
        self._write(
            "ReleaseNotes.md",
            "## KeyKey for macOS v9.9.9\nKeyKeyMac-9.9.9.pkg\n",
        )
        self.assertFailsWith("ReleaseNotes.md")

    def test_release_notes_artifact_mismatch_fails(self):
        text = (self.root / "ReleaseNotes.md").read_text(encoding="utf-8")
        self._write(
            "ReleaseNotes.md",
            text.replace(f"KeyKeyMac-{self.VERSION}.pkg", "KeyKeyMac-9.9.9.pkg"),
        )
        self.assertFailsWith("ReleaseNotes.md")

    def test_malformed_channel_config_fails(self):
        self._write("Tools/release-channel.conf", "owner=example-org\nrepo=Bad/Repo\n")
        self.assertFailsWith("Tools/release-channel.conf")

    def test_missing_channel_config_fails(self):
        (self.root / "Tools/release-channel.conf").unlink()
        self.assertFailsWith("Tools/release-channel.conf")

    def test_missing_cargo_version_fails(self):
        self._write("EngineRust/Cargo.toml", '[package]\nname = "x"\n')
        self.assertFailsWith("EngineRust/Cargo.toml")


class ReleaseBoundaryAndHygieneTests(unittest.TestCase):
    """Version-boundary, draft-material, gitignore, and git-hygiene checks."""

    REPO_ROOT = TOOLS_DIR.parent
    CANONICAL_VERSION = "1.1.4"

    def run_repo_checker(self):
        return subprocess.run(
            [sys.executable, str(CHECKER), "--repo-root", str(self.REPO_ROOT)],
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_repository_canonical_version_remains_1_1_4_and_is_consistent(self):
        cargo = (self.REPO_ROOT / "EngineRust" / "Cargo.toml").read_text(encoding="utf-8")
        match = re.search(r'^version = "([^"]+)"', cargo, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1).strip(), self.CANONICAL_VERSION)
        result = self.run_repo_checker()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"[PASS] Version consistency: {self.CANONICAL_VERSION}", result.stdout)

    def test_release_notes_single_unchanged_version_heading(self):
        notes = (self.REPO_ROOT / "ReleaseNotes.md").read_text(encoding="utf-8")
        headings = re.findall(
            r"^##\s+KeyKey for macOS v([^\s]+)\s*$", notes, re.MULTILINE
        )
        self.assertEqual(headings, [self.CANONICAL_VERSION])
        other_docs = (
            "README.md",
            "README.en.md",
            "CONTRIBUTING.md",
            "CONTRIBUTING.en.md",
            "docs/SYSTEM_KNOWLEDGE.md",
            "docs/RELEASE_PROCEDURE.md",
            "docs/RELEASE_MATERIALS_M2.md",
        )
        for rel in other_docs:
            text = (self.REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIsNone(
                re.search(r"^##\s+KeyKey for macOS v", text, re.MULTILINE),
                f"{rel}: must not add a new '## KeyKey for macOS v' heading",
            )

    def test_release_materials_m2_is_clearly_labeled_draft_without_version_section(self):
        path = self.REPO_ROOT / "docs" / "RELEASE_MATERIALS_M2.md"
        self.assertTrue(path.is_file(), "docs/RELEASE_MATERIALS_M2.md must exist")
        text = path.read_text(encoding="utf-8")
        self.assertGreater(len(text.strip()), 0)
        normalized = re.sub(
            r"\s+", " ", re.sub(r"(?m)^\s*>\s?", "", text)
        )
        for token in (
            "Maintainer draft",
            "release announcement",
            "no new version heading",
            "version bump",
            "draft pull request",
            "not merged",
            "feature/keykeymac-m2-hardening",
            "canonical version remains `1.1.4`",
            "Apple Developer Program",
            "not available",
            "unsigned-unkeyed",
            "update_public_keys",
            "explicitly excluded",
            "Maintainer-only",
        ):
            self.assertIn(token, normalized, f"missing maintainer-draft token {token!r}")
        self.assertIsNone(
            re.search(r"^##\s+KeyKey for macOS v", text, re.MULTILINE),
            "draft materials must not add a version heading",
        )
        self.assertIsNone(
            re.search(r"^##\s+v?\d+\.\d+\.\d+\b", text, re.MULTILINE),
            "draft materials must not add a version section",
        )

    def test_gitignore_covers_build_dist_generated_and_private_key_artifacts(self):
        gitignore = (self.REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        entries = [line.strip() for line in gitignore.splitlines() if line.strip() and not line.strip().startswith("#")]
        for pattern in ("/build/", "/dist/", "/EngineRust/target/", "*.key", "*.p12", "*.pem"):
            self.assertIn(pattern, entries, f".gitignore missing {pattern!r}")
        # Generated release config lives under ignored build/generated/.
        self.assertIn("/build/", entries)

    def test_no_generated_artifacts_or_private_key_material_tracked(self):
        try:
            probe = subprocess.run(
                ["git", "rev-parse", "--is-inside-work-tree"],
                cwd=str(self.REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=10,
            )
        except OSError as exc:
            self.skipTest(f"git unavailable: {exc}")
        if probe.returncode != 0 or probe.stdout.strip() != "true":
            self.skipTest("not running inside a git work tree")
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=str(self.REPO_ROOT),
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        tracked = [p for p in result.stdout.decode("utf-8").split("\0") if p]
        forbidden_exact = {
            "build/generated/KeyKeyBuildConfig.swift",
            "KeyKeyBuildConfig.swift",
            "dist/KeyKeyMac-UpdateAuth.json",
            "KeyKeyMac-UpdateAuth.json",
        }
        forbidden_suffixes = (".key", ".p12", ".pem", ".cer", ".der")
        offenders = []
        for path in tracked:
            if path in forbidden_exact:
                offenders.append(path)
            elif path.startswith("build/") or path.startswith("dist/"):
                offenders.append(path)
            elif path.endswith(forbidden_suffixes):
                offenders.append(path)
        self.assertEqual(offenders, [], f"tracked generated/private-key artifacts: {offenders}")

    def test_repo_key_config_mode_and_fingerprint_consistency(self):
        repo_config = TOOLS_DIR / "release-channel.conf"
        parsed = read_repo_channel_config()
        with tempfile.TemporaryDirectory(prefix="kk-config-boundary-") as tmp:
            output = Path(tmp) / "KeyKeyBuildConfig.swift"
            result = run_generator(repo_config, self.CANONICAL_VERSION, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            swift = output.read_text(encoding="utf-8")
            configured_keys = parsed.get("update_public_keys")
            if not configured_keys:
                self.assertIn('updateAuthenticityMode = "unsigned-unkeyed"', swift)
                self.assertIn("updatePublicKeysBase64: [String] = []", swift)
                self.assertIn("updateSigningKeyFingerprints: [String] = []", swift)
            else:
                keys = [item.strip() for item in configured_keys.split(",")]
                self.assertIn('updateAuthenticityMode = "project-signed"', swift)
                fingerprints = [
                    hashlib.sha256(base64.b64decode(key)).hexdigest() for key in keys
                ]
                for fingerprint in fingerprints:
                    self.assertRegex(fingerprint, r"^[0-9a-f]{64}$")
                    self.assertIn(fingerprint, swift)

            # Temp fixture: 2-key rotation order and fingerprints match the
            # generated KeyKeyBuildConfig constants exactly.
            config = Path(tmp) / "release-channel.conf"
            config.write_text(
                "owner=example-org\nrepo=ExampleRepo\n"
                f"update_public_keys={KEY1_B64},{KEY2_B64}\n",
                encoding="utf-8",
            )
            fixture_out = Path(tmp) / "FixtureBuildConfig.swift"
            result = run_generator(config, "1.2.3", fixture_out)
            self.assertEqual(result.returncode, 0, result.stderr)
            fixture_swift = fixture_out.read_text(encoding="utf-8")
            self.assertIn('appVersion = "1.2.3"', fixture_swift)
            self.assertIn('updateAuthenticityMode = "project-signed"', fixture_swift)
            self.assertIn(
                f'updatePublicKeysBase64: [String] = ["{KEY1_B64}", "{KEY2_B64}"]',
                fixture_swift,
            )
            self.assertIn(
                f'updateSigningKeyFingerprints: [String] = ["{KEY1_FP}", "{KEY2_FP}"]',
                fixture_swift,
            )
            self.assertEqual(len(KEY1_FP), 64)
            self.assertRegex(KEY1_FP, r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main(verbosity=2)
