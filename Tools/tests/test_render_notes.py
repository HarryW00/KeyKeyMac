#!/usr/bin/env python3
"""Unit tests for Tools/release/render-release-notes.py using temp fixtures."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
RENDERER = TOOLS_DIR / "release" / "render-release-notes.py"
REPO_ROOT = TOOLS_DIR.parent

FINGERPRINT = "0123456789abcdef" * 4

CURATED_BODY = """## KeyKey for macOS v1.2.3

本版本以繁體中文與英文雙語發佈版本說明。
Curated curated content with Unicode: 鍵盤 & `code` and **markdown**.

### 下載與校驗 / Downloads & Checksums

- Installer: `KeyKeyMac-1.2.3.pkg`
- Checksums: `SHA256SUMS.txt`
"""


def run_renderer(args: list[str]):
    return subprocess.run(
        [sys.executable, str(RENDERER), *args],
        capture_output=True,
        text=True,
    )


class RenderReleaseNotesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="kk-notes-test-")
        self.dir = Path(self._tmp.name)
        self.notes = self.dir / "ReleaseNotes.md"
        self.notes.write_text(CURATED_BODY, encoding="utf-8")
        self.output = self.dir / "out" / "release-notes.md"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def base_args(
        self,
        mode: str = "unsigned-unnotarized",
        update_auth_mode: str = "unsigned",
        fingerprint: str | None = None,
    ) -> list[str]:
        args = [
            "--release-notes",
            str(self.notes),
            "--version",
            "1.2.3",
            "--tag",
            "v1.2.3",
            "--signing-mode",
            mode,
            "--update-auth-mode",
            update_auth_mode,
            "--owner",
            "example-org",
            "--repo",
            "ExampleRepo",
            "--output",
            str(self.output),
        ]
        if fingerprint is not None:
            args.extend(["--update-auth-key-fingerprint", fingerprint])
        return args

    def test_unsigned_notice_bilingual_and_curated_preserved(self):
        result = run_renderer(self.base_args("unsigned-unnotarized"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[PASS]", result.stdout)
        rendered = self.output.read_text(encoding="utf-8")
        for token in (
            "UNSIGNED",
            "UNNOTARIZED",
            "未簽署",
            "未公證",
            "Gatekeeper",
            "SHA256SUMS.txt",
            "Apple Developer ID",
        ):
            self.assertIn(token, rendered)
        # Notices come first (Apple signing status, then update authenticity),
        # and curated content follows verbatim.
        self.assertTrue(rendered.startswith("> **Release status: UNSIGNED"))
        self.assertIn(CURATED_BODY, rendered)
        self.assertLess(rendered.index("Release status"), rendered.index("## KeyKey for macOS v1.2.3"))
        blocks = rendered.split("\n\n")
        self.assertTrue(blocks[0].startswith("> **Release status"))
        self.assertTrue(blocks[1].startswith("> **Update authenticity"))
        self.assertTrue(blocks[2].startswith("## KeyKey for macOS v1.2.3"))
        # No previous tag -> no auto footer.
        self.assertNotIn("Full Changelog", rendered)

    def test_unsigned_apple_and_unsigned_update_auth_are_honest(self):
        result = run_renderer(self.base_args("unsigned-unnotarized", "unsigned"))
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        for token in (
            "UNSIGNED / UNNOTARIZED",
            "未簽署／未公證",
            "Update authenticity: unsigned / unkeyed",
            "更新真實性：未簽署／無金鑰",
            "refuses to stage or open unverified updates",
            "拒絕暫存或開啟未經驗證的更新",
            "official release page",
            "官方發佈頁面",
            "build from source",
            "從原始碼建置",
            "KeyKeyMac-UpdateAuth.json",
            "SHA256SUMS.txt",
        ):
            self.assertIn(token, rendered)
        for forbidden in (
            "project-signed",
            "已使用 Apple Developer ID 簽署並公證",
            "SIGNED & NOTARIZED",
            "verified against",
            "trusted",
            "safe and verified",
        ):
            self.assertNotIn(forbidden, rendered)
        self.assertIsNone(re.search(r"\bverified\b", rendered, re.IGNORECASE))
        self.assertIn(CURATED_BODY, rendered)

    def test_signed_notice_differs_and_mentions_both_artifacts(self):
        result = run_renderer(self.base_args("signed-notarized", "signed", FINGERPRINT))
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        for token in (
            "SIGNED & NOTARIZED",
            "Apple Developer ID",
            "已使用 Apple Developer ID 簽署並公證",
            "`.pkg` 與 `.dmg`",
            "`.pkg` and `.dmg`",
            "Update authenticity: project-signed (Ed25519)",
            "更新真實性：專案金鑰簽署（Ed25519）",
            "authenticity statement",
            "KeyKeyMac-UpdateAuth.json",
            FINGERPRINT,
        ):
            self.assertIn(token, rendered)
        self.assertEqual(rendered.count(FINGERPRINT), 2)
        for stale in ("UNSIGNED", "UNNOTARIZED", "未簽署", "未公證", "unsigned / unkeyed"):
            self.assertNotIn(stale, rendered)
        self.assertIn(CURATED_BODY, rendered)

    def test_unsigned_apple_with_signed_update_auth_is_honest_mixed(self):
        result = run_renderer(self.base_args("unsigned-unnotarized", "signed", FINGERPRINT))
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        for token in (
            "UNSIGNED / UNNOTARIZED",
            "未簽署／未公證",
            "Update authenticity: project-signed (Ed25519)",
            "更新真實性：專案金鑰簽署（Ed25519）",
            FINGERPRINT,
        ):
            self.assertIn(token, rendered)
        self.assertNotIn("SIGNED & NOTARIZED", rendered)
        self.assertNotIn("已使用 Apple Developer ID 簽署並公證", rendered)
        self.assertIn(CURATED_BODY, rendered)

    def test_signed_apple_with_unsigned_update_auth_is_honest_mixed(self):
        result = run_renderer(self.base_args("signed-notarized", "unsigned"))
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        for token in (
            "SIGNED & NOTARIZED",
            "已使用 Apple Developer ID 簽署並公證",
            "Update authenticity: unsigned / unkeyed",
            "更新真實性：未簽署／無金鑰",
        ):
            self.assertIn(token, rendered)
        self.assertNotIn("project-signed", rendered)
        self.assertNotIn(FINGERPRINT, rendered)
        self.assertIn(CURATED_BODY, rendered)

    def test_notice_order_single_occurrence_and_footer(self):
        args = self.base_args("signed-notarized", "signed", FINGERPRINT) + [
            "--previous-tag",
            "v1.2.2",
        ]
        result = run_renderer(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        apple_idx = rendered.index("Release status: SIGNED & NOTARIZED")
        update_idx = rendered.index("Update authenticity: project-signed")
        curated_idx = rendered.index("## KeyKey for macOS v1.2.3")
        footer_idx = rendered.index("**Full Changelog**")
        self.assertLess(apple_idx, update_idx)
        self.assertLess(update_idx, curated_idx)
        self.assertLess(curated_idx, footer_idx)
        self.assertEqual(rendered.count("Release status:"), 1)
        self.assertEqual(rendered.count("Update authenticity:"), 1)
        self.assertEqual(rendered.count("**Full Changelog**"), 1)
        self.assertEqual(rendered.count(FINGERPRINT), 2)
        self.assertIn(CURATED_BODY, rendered)

    def test_signed_update_auth_requires_fingerprint(self):
        args = self.base_args("unsigned-unnotarized", "signed")
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertIn("fingerprint", result.stderr)
        self.assertFalse(self.output.exists())

    def test_invalid_update_auth_fingerprint_fails(self):
        for bad in ("A" * 64, "a" * 63, "a" * 65, "g" * 64, "0123456789abcdef" * 3, ""):
            args = self.base_args("unsigned-unnotarized", "signed", bad)
            result = run_renderer(args)
            self.assertNotEqual(result.returncode, 0, f"fingerprint={bad!r}")
            self.assertIn("[ERROR]", result.stderr)
            self.assertFalse(self.output.exists())

    def test_invalid_update_auth_mode_fails(self):
        result = run_renderer(self.base_args("unsigned-unnotarized", "bogus"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertIn("update-auth-mode", result.stderr)
        self.assertFalse(self.output.exists())

    def test_unsigned_update_auth_rejects_fingerprint(self):
        args = self.base_args("unsigned-unnotarized", "unsigned", FINGERPRINT)
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertIn("fingerprint", result.stderr)
        self.assertFalse(self.output.exists())

    def test_missing_update_auth_mode_fails(self):
        args = self.base_args()
        idx = args.index("--update-auth-mode")
        del args[idx : idx + 2]
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--update-auth-mode", result.stderr)
        self.assertFalse(self.output.exists())

    def test_previous_tag_footer_appended(self):
        args = self.base_args() + ["--previous-tag", "v1.2.2"]
        result = run_renderer(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        expected = (
            "**Full Changelog**: "
            "https://github.com/example-org/ExampleRepo/compare/v1.2.2...v1.2.3"
        )
        self.assertIn(expected, rendered)
        self.assertTrue(rendered.rstrip().endswith("compare/v1.2.2...v1.2.3"))
        self.assertIn(CURATED_BODY, rendered)

    def test_existing_compare_footer_not_duplicated(self):
        notes = CURATED_BODY + (
            "\n**Full Changelog**: "
            "https://github.com/example-org/ExampleRepo/compare/v1.2.2...v1.2.3\n"
        )
        self.notes.write_text(notes, encoding="utf-8")
        args = self.base_args() + ["--previous-tag", "v1.2.2"]
        result = run_renderer(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        self.assertEqual(rendered.count("**Full Changelog**"), 1)

    def test_signing_mode_file_is_used(self):
        mode_file = self.dir / "SIGNING_MODE"
        mode_file.write_text("signed-notarized\n", encoding="utf-8")
        args = [
            "--release-notes",
            str(self.notes),
            "--version",
            "1.2.3",
            "--tag",
            "1.2.3",
            "--signing-mode-file",
            str(mode_file),
            "--update-auth-mode",
            "unsigned",
            "--owner",
            "example-org",
            "--repo",
            "ExampleRepo",
            "--output",
            str(self.output),
        ]
        result = run_renderer(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SIGNED & NOTARIZED", self.output.read_text(encoding="utf-8"))

    def test_invalid_signing_mode_file_fails(self):
        mode_file = self.dir / "SIGNING_MODE"
        mode_file.write_text("bogus\n", encoding="utf-8")
        args = [
            "--release-notes",
            str(self.notes),
            "--version",
            "1.2.3",
            "--tag",
            "v1.2.3",
            "--signing-mode-file",
            str(mode_file),
            "--update-auth-mode",
            "unsigned",
            "--owner",
            "example-org",
            "--repo",
            "ExampleRepo",
            "--output",
            str(self.output),
        ]
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_missing_release_notes_fails(self):
        self.notes.unlink()
        result = run_renderer(self.base_args())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_empty_release_notes_fails(self):
        self.notes.write_text("  \n\t\n", encoding="utf-8")
        result = run_renderer(self.base_args())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_version_heading_mismatch_fails(self):
        self.notes.write_text(
            CURATED_BODY.replace("v1.2.3", "v9.9.9"), encoding="utf-8"
        )
        result = run_renderer(self.base_args())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_invalid_signing_mode_fails(self):
        args = self.base_args("unsigned")
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_invalid_version_fails(self):
        args = self.base_args()
        idx = args.index("--version")
        args[idx + 1] = "1.2"
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_tag_version_mismatch_fails(self):
        args = self.base_args()
        idx = args.index("--tag")
        args[idx + 1] = "v1.2.4"
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_invalid_owner_and_repo_fail(self):
        for bad in ("bad/owner", "..", ".", "bad owner", "bad$owner"):
            args = self.base_args()
            idx = args.index("--owner")
            args[idx + 1] = bad
            result = run_renderer(args)
            self.assertNotEqual(result.returncode, 0, f"owner={bad}")
            self.assertIn("[ERROR]", result.stderr)
            self.assertFalse(self.output.exists())

        args = self.base_args()
        idx = args.index("--repo")
        args[idx + 1] = "bad/repo"
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertFalse(self.output.exists())

    def test_output_written_atomically_without_temp_siblings(self):
        result = run_renderer(self.base_args())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.output.is_file())
        siblings = sorted(p.name for p in self.output.parent.iterdir())
        self.assertEqual(siblings, ["release-notes.md"])

    def test_honesty_matrix_all_apple_and_update_auth_combinations(self):
        cases = (
            ("unsigned-unnotarized", "unsigned", None),
            ("unsigned-unnotarized", "signed", FINGERPRINT),
            ("signed-notarized", "unsigned", None),
            ("signed-notarized", "signed", FINGERPRINT),
        )
        for apple_mode, auth_mode, fingerprint in cases:
            with self.subTest(apple=apple_mode, auth=auth_mode):
                if self.output.exists():
                    self.output.unlink()
                args = self.base_args(apple_mode, auth_mode, fingerprint) + [
                    "--previous-tag",
                    "v1.2.2",
                ]
                result = run_renderer(args)
                self.assertEqual(result.returncode, 0, result.stderr)
                rendered = self.output.read_text(encoding="utf-8")
                # Curated body and single comparison footer are preserved once.
                self.assertEqual(rendered.count(CURATED_BODY), 1)
                self.assertEqual(rendered.count("**Full Changelog**"), 1)
                self.assertEqual(rendered.count("Release status:"), 1)
                self.assertEqual(rendered.count("Update authenticity:"), 1)
                apple_notice = rendered.split("Update authenticity:", 1)[0]
                auth_notice = rendered[len(apple_notice):].split(
                    "## KeyKey for macOS v1.2.3", 1
                )[0]
                if apple_mode == "unsigned-unnotarized":
                    self.assertIn("UNSIGNED / UNNOTARIZED", apple_notice)
                    self.assertIn("未簽署／未公證", apple_notice)
                    self.assertNotIn("SIGNED & NOTARIZED", rendered)
                    self.assertNotIn("已使用 Apple Developer ID 簽署並公證", rendered)
                    self.assertNotIn("Release status: SIGNED", rendered)
                else:
                    self.assertIn("SIGNED & NOTARIZED", apple_notice)
                    self.assertIn("已使用 Apple Developer ID 簽署並公證", apple_notice)
                    self.assertNotIn("UNSIGNED / UNNOTARIZED", rendered)
                    self.assertNotIn("未簽署／未公證", rendered)
                if auth_mode == "unsigned":
                    self.assertIn("Update authenticity: unsigned / unkeyed", auth_notice)
                    self.assertIn("更新真實性：未簽署／無金鑰", auth_notice)
                    self.assertIn("refuses to stage or open unverified updates", auth_notice)
                    self.assertIn("拒絕暫存或開啟未經驗證的更新", auth_notice)
                    self.assertNotIn("project-signed", rendered)
                    self.assertNotIn(FINGERPRINT, rendered)
                else:
                    self.assertIn("Update authenticity: project-signed (Ed25519)", auth_notice)
                    self.assertIn("更新真實性：專案金鑰簽署（Ed25519）", auth_notice)
                    self.assertIn(FINGERPRINT, auth_notice)
                    self.assertNotIn("unsigned / unkeyed", rendered)
                    self.assertNotIn("未簽署／無金鑰", rendered)

    def test_signing_mode_file_with_signed_update_auth_and_fingerprint(self):
        mode_file = self.dir / "SIGNING_MODE"
        mode_file.write_text("signed-notarized\n", encoding="utf-8")
        args = [
            "--release-notes",
            str(self.notes),
            "--version",
            "1.2.3",
            "--tag",
            "v1.2.3",
            "--signing-mode-file",
            str(mode_file),
            "--update-auth-mode",
            "signed",
            "--update-auth-key-fingerprint",
            FINGERPRINT,
            "--owner",
            "example-org",
            "--repo",
            "ExampleRepo",
            "--output",
            str(self.output),
        ]
        result = run_renderer(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        self.assertIn("SIGNED & NOTARIZED", rendered)
        self.assertIn("Update authenticity: project-signed (Ed25519)", rendered)
        self.assertEqual(rendered.count(FINGERPRINT), 2)
        self.assertIn(CURATED_BODY, rendered)

    def test_signing_mode_file_signed_update_auth_requires_fingerprint(self):
        mode_file = self.dir / "SIGNING_MODE"
        mode_file.write_text("signed-notarized\n", encoding="utf-8")
        args = [
            "--release-notes",
            str(self.notes),
            "--version",
            "1.2.3",
            "--tag",
            "v1.2.3",
            "--signing-mode-file",
            str(mode_file),
            "--update-auth-mode",
            "signed",
            "--owner",
            "example-org",
            "--repo",
            "ExampleRepo",
            "--output",
            str(self.output),
        ]
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)
        self.assertIn("fingerprint", result.stderr)
        self.assertFalse(self.output.exists())

    def test_malformed_update_auth_fingerprint_variants_fail(self):
        for bad in (
            "A" * 64,
            "0x" + FINGERPRINT[2:],
            FINGERPRINT[:-1] + "g",
            FINGERPRINT + "f",
        ):
            with self.subTest(fingerprint=repr(bad)):
                if self.output.exists():
                    self.output.unlink()
                args = self.base_args("signed-notarized", "signed", bad)
                result = run_renderer(args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("[ERROR]", result.stderr)
                self.assertIn("fingerprint", result.stderr)
                self.assertFalse(self.output.exists())

    def test_missing_signing_mode_fails(self):
        args = self.base_args()
        idx = args.index("--signing-mode")
        del args[idx : idx + 2]
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--signing-mode", result.stderr)
        self.assertFalse(self.output.exists())

    def test_invalid_update_auth_mode_variants_fail(self):
        for bad in ("", "Signed", "UNSIGNED", "signed-notarized", "project-signed"):
            with self.subTest(mode=repr(bad)):
                result = run_renderer(self.base_args("unsigned-unnotarized", bad))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("[ERROR]", result.stderr)
                self.assertFalse(self.output.exists())

    def test_repo_release_notes_render_for_current_version(self):
        # Manual smoke path from the verification plan, using the real curated notes.
        actual_notes = REPO_ROOT / "ReleaseNotes.md"
        if not actual_notes.is_file():
            self.skipTest("ReleaseNotes.md not present")
        version = "1.1.3"
        output = self.dir / "curated-rendered.md"
        result = run_renderer(
            [
                "--release-notes",
                str(actual_notes),
                "--version",
                version,
                "--tag",
                f"v{version}",
                "--signing-mode",
                "unsigned-unnotarized",
                "--update-auth-mode",
                "unsigned",
                "--owner",
                "example-org",
                "--repo",
                "ExampleRepo",
                "--previous-tag",
                "v1.1.2",
                "--output",
                str(output),
            ]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = output.read_text(encoding="utf-8")
        self.assertIn(f"KeyKey for macOS v{version}", rendered)
        self.assertIn("UNSIGNED", rendered)
        self.assertIn("未簽署", rendered)
        self.assertIn(actual_notes.read_text(encoding="utf-8"), rendered)


if __name__ == "__main__":
    unittest.main()
