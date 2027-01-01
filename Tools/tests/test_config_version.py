#!/usr/bin/env python3
"""Tests for generate-release-config.py and check-version-consistency.py."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
GENERATOR = TOOLS_DIR / "generate-release-config.py"
CHECKER = TOOLS_DIR / "check-version-consistency.py"

VALID_CONFIG = "owner=example-org\nrepo=ExampleRepo\n"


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
        # Ensure atomic write left no temp siblings
        self.assertEqual([p.name for p in output.parent.iterdir()], ["KeyKeyBuildConfig.swift"])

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
