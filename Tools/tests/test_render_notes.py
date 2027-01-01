#!/usr/bin/env python3
"""Unit tests for Tools/release/render-release-notes.py using temp fixtures."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
RENDERER = TOOLS_DIR / "release" / "render-release-notes.py"
REPO_ROOT = TOOLS_DIR.parent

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

    def base_args(self, mode: str = "unsigned-unnotarized") -> list[str]:
        return [
            "--release-notes",
            str(self.notes),
            "--version",
            "1.2.3",
            "--tag",
            "v1.2.3",
            "--signing-mode",
            mode,
            "--owner",
            "example-org",
            "--repo",
            "ExampleRepo",
            "--output",
            str(self.output),
        ]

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
        # Notice comes first, curated content follows verbatim.
        self.assertTrue(rendered.startswith("> **Release status: UNSIGNED"))
        self.assertIn(CURATED_BODY, rendered)
        self.assertLess(rendered.index("Release status"), rendered.index("## KeyKey for macOS v1.2.3"))
        notice, rest = rendered.split("\n\n", 1)
        self.assertTrue(notice.startswith("> **Release status"))
        self.assertTrue(rest.startswith("## KeyKey for macOS v1.2.3"))
        # No previous tag -> no auto footer.
        self.assertNotIn("Full Changelog", rendered)

    def test_signed_notice_differs_and_mentions_both_artifacts(self):
        result = run_renderer(self.base_args("signed-notarized"))
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = self.output.read_text(encoding="utf-8")
        for token in (
            "SIGNED & NOTARIZED",
            "Apple Developer ID",
            "已使用 Apple Developer ID 簽署並公證",
            "`.pkg` 與 `.dmg`",
            "`.pkg` and `.dmg`",
        ):
            self.assertIn(token, rendered)
        self.assertNotIn("UNSIGNED", rendered)
        self.assertNotIn("未簽署", rendered)
        self.assertIn(CURATED_BODY, rendered)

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

    def test_empty_release_notes_fails(self):
        self.notes.write_text("  \n\t\n", encoding="utf-8")
        result = run_renderer(self.base_args())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_version_heading_mismatch_fails(self):
        self.notes.write_text(
            CURATED_BODY.replace("v1.2.3", "v9.9.9"), encoding="utf-8"
        )
        result = run_renderer(self.base_args())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_invalid_signing_mode_fails(self):
        args = self.base_args("unsigned")
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_invalid_version_fails(self):
        args = self.base_args()
        idx = args.index("--version")
        args[idx + 1] = "1.2"
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_tag_version_mismatch_fails(self):
        args = self.base_args()
        idx = args.index("--tag")
        args[idx + 1] = "v1.2.4"
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_invalid_owner_and_repo_fail(self):
        for bad in ("bad/owner", "..", ".", "bad owner", "bad$owner"):
            args = self.base_args()
            idx = args.index("--owner")
            args[idx + 1] = bad
            result = run_renderer(args)
            self.assertNotEqual(result.returncode, 0, f"owner={bad}")
            self.assertIn("[ERROR]", result.stderr)

        args = self.base_args()
        idx = args.index("--repo")
        args[idx + 1] = "bad/repo"
        result = run_renderer(args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR]", result.stderr)

    def test_output_written_atomically_without_temp_siblings(self):
        result = run_renderer(self.base_args())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.output.is_file())
        siblings = sorted(p.name for p in self.output.parent.iterdir())
        self.assertEqual(siblings, ["release-notes.md"])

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
