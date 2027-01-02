#!/usr/bin/env python3
"""Unit tests for Tools/audit-privacy-license.py using temp fixtures."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock


def _load_audit_module():
    script_path = Path(__file__).resolve().parent.parent / "audit-privacy-license.py"
    spec = importlib.util.spec_from_file_location("audit_privacy_license", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


audit = _load_audit_module()


class AuditFixtureBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="kk-audit-test-")
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, content: str) -> Path:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def write_build_script(
        self,
        shared: list[str] | None = None,
        ime: list[str] | None = None,
        prefs: list[str] | None = None,
        ime_block_extra: str = "",
    ) -> None:
        if shared is None:
            shared = ["MacOS/Shared/Shared.swift"]
        if ime is None:
            ime = ["MacOS/IME/Main.swift"]
        if prefs is None:
            prefs = ["MacOS/Preferences/UpdateChecker.swift"]
        lines = [
            "#!/usr/bin/env bash",
            'ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"',
            "SHARED_SRCS=(",
        ]
        lines.extend(f'  "$ROOT_DIR/{entry}"' for entry in shared)
        lines.append(")")
        lines.append("IME_SRCS=(")
        lines.extend(f'  "$ROOT_DIR/{entry}"' for entry in ime)
        lines.append(")")
        lines.append("PREFS_SRCS=(")
        lines.extend(f'  "$ROOT_DIR/{entry}"' for entry in prefs)
        lines.append(")")
        lines.append('echo "Compiling IME"')
        lines.append("swiftc -O \\")
        extra = f" {ime_block_extra}" if ime_block_extra else ""
        lines.append(f'  "${{SHARED_SRCS[@]}}" "${{IME_SRCS[@]}}"{extra} \\')
        lines.append('  -o "$ROOT_DIR/build/KeyKey"')
        lines.append("if nm -u \"$APP/KeyKey\" | grep -iE 'URLSession|CFNetwork' >/dev/null; then exit 1; fi")
        lines.append("if strings \"$APP/KeyKey\" | grep -E '/Users/' >/dev/null; then exit 1; fi")
        lines.append("")
        self.write("Tools/build-macos.sh", "\n".join(lines))

    def make_valid_repo(self) -> None:
        self.write("LICENSE.txt", "MIT License\n\nCopyright (c) 2026 KeyKeyWin Contributors\n")
        self.write("THIRD_PARTY_NOTICES.md", "# Third Party Notices\n\nAll datasets listed here.\n")
        self.write("MacOS/Shared/Shared.swift", "import Foundation\n\nlet sharedValue = 1\n")
        self.write("MacOS/IME/Main.swift", "import Foundation\n\nfunc main() {}\n")
        self.write(
            "MacOS/Preferences/UpdateChecker.swift",
            "\n".join(
                [
                    "import Foundation",
                    "import CryptoKit",
                    "",
                    "final class UpdateChecker {",
                    '    let latest = "https://api.github.com/repos/keithligh/KeyKeyMac/releases/latest"',
                    "    func makeSession() -> URLSession {",
                    "        let config = URLSessionConfiguration.ephemeral",
                    "        return URLSession(configuration: config)",
                    "    }",
                    "}",
                    "",
                ]
            ),
        )
        self.write("EngineRust/src/lib.rs", "pub fn add(a: i32, b: i32) -> i32 { a + b }\n")
        self.write(
            "Package.swift",
            "\n".join(
                [
                    "// swift-tools-version: 5.9",
                    "import PackageDescription",
                    "",
                    "let package = Package(",
                    '    name: "KeyKeyMac",',
                    "    targets: [",
                    "        .target(",
                    '            name: "KeyKeyShared",',
                    '            path: "MacOS/Shared",',
                    "            linkerSettings: [",
                    '                .linkedFramework("CoreFoundation"),',
                    '                .linkedFramework("AppKit")',
                    "            ]",
                    "        )",
                    "    ]",
                    ")",
                    "",
                ]
            ),
        )
        self.write_build_script()


class SourceModeTests(AuditFixtureBase):
    def test_source_mode_passes_minimal_valid_fixture(self) -> None:
        self.make_valid_repo()
        self.assertEqual(audit.audit_source(self.repo), [])

    def test_ime_array_containing_update_checker_or_preferences_fails(self) -> None:
        self.make_valid_repo()
        self.write_build_script(
            ime=[
                "MacOS/IME/Main.swift",
                "MacOS/Preferences/UpdateChecker.swift",
            ]
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("IME compile set" in reason for _, reason in violations), violations
        )

        self.write_build_script(
            ime=[
                "MacOS/IME/Main.swift",
                "MacOS/Preferences/PreferencesStore.swift",
            ]
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any(
                "MacOS/Preferences/PreferencesStore.swift" in reason
                for _, reason in violations
            ),
            violations,
        )

    def test_shared_active_urlsession_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Shared/Shared.swift",
            'import Foundation\nlet session = URLSession.shared\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("URLSession" in reason for _, reason in violations), violations
        )

    def test_non_updatechecker_preferences_urlsession_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Preferences/PreferencesStore.swift",
            'import Foundation\nlet session = URLSession.shared\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("URLSession" in reason for _, reason in violations), violations
        )

    def test_shared_active_url_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Shared/Shared.swift",
            'let endpoint = "https://example.com/api"\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("https://example.com/api" in reason for _, reason in violations),
            violations,
        )

    def test_ime_import_network_fails(self) -> None:
        self.make_valid_repo()
        self.write("MacOS/IME/Main.swift", "import Network\n\nfunc main() {}\n")
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("import Network" in reason for _, reason in violations), violations
        )

    def test_updatechecker_non_github_url_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Preferences/UpdateChecker.swift",
            'import Foundation\nlet bad = "https://evil.example/release"\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("https://evil.example/release" in reason for _, reason in violations),
            violations,
        )

    def test_package_swift_links_network_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "Package.swift",
            "\n".join(
                [
                    "// swift-tools-version: 5.9",
                    "import PackageDescription",
                    "let package = Package(",
                    '    name: "KeyKeyMac",',
                    "    targets: [",
                    "        .target(",
                    '            name: "KeyKeyShared",',
                    "            linkerSettings: [",
                    '                .linkedFramework("Network")',
                    "            ]",
                    "        )",
                    "    ]",
                    ")",
                    "",
                ]
            ),
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("Package.swift" in loc for loc, _ in violations), violations
        )

    def test_url_only_in_comments_does_not_fail(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Shared/Shared.swift",
            "\n".join(
                [
                    "// https://example.com/in-comment",
                    "/* https://evil.example/block-comment",
                    "   still commented */",
                    "let value = 1",
                    "",
                ]
            ),
        )
        self.assertEqual(audit.audit_source(self.repo), [])

    def test_swift_multiline_raw_string_url_is_active(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Shared/Shared.swift",
            '\n'.join(
                [
                    'let literal = #"""',
                    '"# // https://hidden.example/raw-multiline',
                    '"""#',
                    "let value = 1",
                    "",
                ]
            ),
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("https://hidden.example/raw-multiline" in reason for _, reason in violations),
            violations,
        )

    def test_swift_raw_string_hash_interpolation_is_scanned(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Shared/Shared.swift",
            'let text = #"\\#("# //")' + '"#; let session = URLSession.shared\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("URLSession" in reason for _, reason in violations), violations
        )

    def test_swift_string_interpolation_nested_line_and_block_comments_are_scanned(self) -> None:
        for source in (
            'let text = "\\("//")"; let session = URLSession.shared\n',
            'let text = "\\("/*")"; let session = URLSession.shared\n',
            'let text = "\\(/* comment */ "x")"; let session = URLSession.shared\n',
        ):
            self.make_valid_repo()
            self.write("MacOS/Shared/Shared.swift", source)
            violations = audit.audit_source(self.repo)
            self.assertTrue(
                any("URLSession" in reason for _, reason in violations),
                (source, violations),
            )

    def test_dynamic_build_discovery_populates_compile_sets(self) -> None:
        self.make_valid_repo()
        self.write(
            "Tools/build-macos.sh",
            "\n".join(
                [
                    "#!/usr/bin/env bash",
                    'ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"',
                    "SHARED_SRCS=()",
                    "while IFS= read -r source_file; do",
                    '  SHARED_SRCS+=("$source_file")',
                    'done < <(find "$ROOT_DIR/MacOS/Shared" -maxdepth 1 -type f -name \'*.swift\' | LC_ALL=C sort)',
                    "IME_SRCS=()",
                    "while IFS= read -r source_file; do",
                    '  IME_SRCS+=("$source_file")',
                    'done < <(find "$ROOT_DIR/MacOS/IME" -maxdepth 1 -type f -name \'*.swift\' | LC_ALL=C sort)',
                    'PREFS_SRCS=("$ROOT_DIR/MacOS/Preferences/UpdateChecker.swift")',
                    "while IFS= read -r source_file; do",
                    '  if [[ "$source_file" != "$ROOT_DIR/MacOS/Preferences/UpdateChecker.swift" ]]; then',
                    '    PREFS_SRCS+=("$source_file")',
                    "  fi",
                    'done < <(find "$ROOT_DIR/MacOS/Preferences" -maxdepth 1 -type f -name \'*.swift\' | LC_ALL=C sort)',
                    'echo "Compiling IME"',
                    "swiftc -O \\",
                    '  "${SHARED_SRCS[@]}" "${IME_SRCS[@]}" \\',
                    '  -o "$ROOT_DIR/build/KeyKey"',
                    "if nm -u \"$APP/KeyKey\" | grep -iE 'URLSession|CFNetwork' >/dev/null; then exit 1; fi",
                    "if strings \"$APP/KeyKey\" | grep -E '/Users/' >/dev/null; then exit 1; fi",
                    "",
                ]
            ),
        )
        self.assertEqual(audit.audit_source(self.repo), [])
        self.write("MacOS/Shared/UpdateStrings.swift", 'let ok = "value"\n')
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any(
                "UpdateStrings.swift" in reason and "forbidden updater/network source" in reason
                for _, reason in violations
            ),
            violations,
        )

    def test_updatechecker_url_in_comment_does_not_fail(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Preferences/UpdateChecker.swift",
            "\n".join(
                [
                    "// https://evil.example/not-active",
                    'import Foundation',
                    'let ok = "https://github.com/keithligh/KeyKeyMac"',
                    "",
                ]
            ),
        )
        self.assertEqual(audit.audit_source(self.repo), [])

    def test_prefs_non_updater_stray_url_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Preferences/PreferencesStore.swift",
            'import Foundation\nlet bad = "https://evil.example/collect"\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("unexpected URL in Preferences file" in reason for _, reason in violations),
            violations,
        )
        self.write(
            "MacOS/Preferences/PreferencesStore.swift",
            "import Foundation\n"
            'let linkedin = "https://www.linkedin.com/in/keithlihk/"\n'
            'let site = "https://keithli.com/"\n',
        )
        self.assertEqual(audit.audit_source(self.repo), [])

    def test_updater_url_wildcard_subdomain_and_allowed_cdn(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Preferences/UpdateChecker.swift",
            "import Foundation\n"
            'let cdn = "https://objects.githubusercontent.com/asset"\n',
        )
        self.assertEqual(audit.audit_source(self.repo), [])
        self.write(
            "MacOS/Preferences/UpdateChecker.swift",
            "import Foundation\n"
            'let bad = "https://foo.githubusercontent.com/asset"\n',
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("updater URL host not allowlisted" in reason for _, reason in violations),
            violations,
        )

    def test_prefs_missing_updatechecker_fails(self) -> None:
        self.make_valid_repo()
        self.write_build_script(prefs=["MacOS/Preferences/PreferencesStore.swift"])
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("PREFS_SRCS" in reason and "UpdateChecker.swift" in reason for _, reason in violations),
            violations,
        )

    def test_ime_compile_block_referencing_prefs_tokens_fails(self) -> None:
        self.make_valid_repo()
        self.write_build_script(ime_block_extra='"${PREFS_SRCS[@]}"')
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("IME compile block" in reason for _, reason in violations), violations
        )

        self.write_build_script(ime_block_extra='"$ROOT_DIR/build/generated/KeyKeyBuildConfig.swift"')
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("KeyKeyBuildConfig" in reason for _, reason in violations), violations
        )

    def test_missing_mit_text_or_notices_fails(self) -> None:
        self.make_valid_repo()
        self.write("LICENSE.txt", "Copyright (c) 2026 Someone\n")
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("MIT License" in reason for _, reason in violations), violations
        )
        self.assertFalse(
            any("THIRD_PARTY_NOTICES.md" in loc for loc, _ in violations), violations
        )

        self.make_valid_repo()
        (self.repo / "THIRD_PARTY_NOTICES.md").unlink()
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("THIRD_PARTY_NOTICES.md" in loc for loc, _ in violations), violations
        )

    def test_cryptokit_outside_preferences_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "MacOS/Shared/Shared.swift",
            "import Foundation\nimport CryptoKit\nlet value = 1\n",
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("CryptoKit" in reason for _, reason in violations), violations
        )

    def test_cli_source_mode_pass_and_fail_messages(self) -> None:
        self.make_valid_repo()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--repo-root", str(self.repo), "--source-only"])
        self.assertEqual(code, 0)
        self.assertIn("[PASS] privacy/license audit (source)", out.getvalue())

        self.write(
            "MacOS/Shared/Shared.swift",
            'let endpoint = "https://example.com/api"\n',
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--repo-root", str(self.repo), "--source-only"])
        self.assertEqual(code, 1)
        text = out.getvalue()
        self.assertIn("[FAIL] source:", text)
        self.assertIn("MacOS/Shared/Shared.swift", text)
        self.assertIn("https://example.com/api", text)


class RustCfgTestModuleTests(AuditFixtureBase):
    def test_rust_url_and_networking_token_only_in_cfg_test_module_pass(self) -> None:
        self.make_valid_repo()
        self.write(
            "EngineRust/src/lib.rs",
            "\n".join(
                [
                    "pub fn add(a: i32, b: i32) -> i32 { a + b }",
                    "",
                    "#[cfg(test)]",
                    "mod tests {",
                    "    use super::*;",
                    "",
                    "    #[test]",
                    "    fn test_urls_and_session() {",
                    '        let endpoint = "https://example.com/api";',
                    '        let xml = r#"<plist "http://www.apple.com/DTDs/PropertyList-1.0.dtd">"#;',
                    "        let _ = endpoint;",
                    "        let _ = xml;",
                    "        let _ = URLSession.shared;",
                    "    }",
                    "}",
                    "",
                ]
            ),
        )
        self.assertEqual(audit.audit_source(self.repo), [])

    def test_rust_url_in_production_above_test_module_still_fails(self) -> None:
        self.make_valid_repo()
        self.write(
            "EngineRust/src/lib.rs",
            "\n".join(
                [
                    "pub fn endpoint() -> &'static str {",
                    '    "https://example.com/prod"',
                    "}",
                    "",
                    "#[cfg(test)]",
                    "mod tests {",
                    "    #[test]",
                    "    fn t() {",
                    '        let _ = "https://example.com/test";',
                    "    }",
                    "}",
                    "",
                ]
            ),
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any(
                loc == "EngineRust/src/lib.rs:2"
                and "https://example.com/prod" in reason
                for loc, reason in violations
            ),
            violations,
        )
        self.assertFalse(
            any("https://example.com/test" in reason for _, reason in violations),
            violations,
        )

    def test_rust_nested_braces_inside_test_module_stripped_and_code_after_scanned(
        self,
    ) -> None:
        self.make_valid_repo()
        self.write(
            "EngineRust/src/lib.rs",
            "\n".join(
                [
                    "pub fn prod() -> i32 { 1 }",
                    "",
                    "#[cfg(test)]",
                    "mod tests {",
                    "    use super::*;",
                    "",
                    "    #[test]",
                    "    fn nested() {",
                    "        let mut total = 0;",
                    "        for i in 0..3 {",
                    "            if i > 0 {",
                    '                let msg = format!("value {{}} https://test.example/nested", i);',
                    "                total += msg.len();",
                    "            } else {",
                    "                total += 1;",
                    "            }",
                    "        }",
                    '        let raw = r#"{ not a brace } https://test.example/raw"#;',
                    "        assert!(total > 0);",
                    "    }",
                    "}",
                    "",
                    "pub fn after() -> &'static str {",
                    '    "https://post.example/after-module"',
                    "}",
                    "",
                ]
            ),
        )
        violations = audit.audit_source(self.repo)
        self.assertEqual(len(violations), 1, violations)
        loc, reason = violations[0]
        self.assertEqual(loc, "EngineRust/src/lib.rs:24")
        self.assertIn("https://post.example/after-module", reason)
        self.assertFalse(
            any("test.example" in reason for _, reason in violations), violations
        )

    def test_rust_cfg_test_unbalanced_braces_fails_loudly(self) -> None:
        self.make_valid_repo()
        self.write(
            "EngineRust/src/lib.rs",
            "\n".join(
                [
                    "pub fn prod() -> i32 { 1 }",
                    "",
                    "#[cfg(test)]",
                    "mod tests {",
                    "    #[test]",
                    "    fn broken() {",
                    '        let _ = "https://example.com/hidden";',
                    "    }",
                    "",
                ]
            ),
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any("unbalanced braces" in reason for _, reason in violations),
            violations,
        )

    def test_rust_cfg_test_on_non_module_item_is_not_stripped(self) -> None:
        self.make_valid_repo()
        self.write(
            "EngineRust/src/lib.rs",
            "\n".join(
                [
                    "#[cfg(test)]",
                    "pub fn helper() -> &'static str {",
                    '    "https://example.com/not-a-module"',
                    "}",
                    "",
                ]
            ),
        )
        violations = audit.audit_source(self.repo)
        self.assertTrue(
            any(
                "https://example.com/not-a-module" in reason
                for _, reason in violations
            ),
            violations,
        )

    def test_strip_rust_cfg_test_modules_preserves_line_numbers(self) -> None:
        source = (
            "let a = 1;\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    fn t() {}\n"
            "}\n"
            "let b = 2;\n"
        )
        stripped = audit.strip_rust_cfg_test_modules(source)
        self.assertEqual(len(stripped.splitlines()), len(source.splitlines()))
        self.assertIn("let a = 1;", stripped)
        self.assertIn("let b = 2;", stripped)
        self.assertNotIn("mod tests", stripped)
        self.assertNotIn("fn t", stripped)


class UpstreamModeTests(AuditFixtureBase):
    def make_upstream_repo(self) -> None:
        self.write("Tools/build-macos.sh", "#!/usr/bin/env bash\necho build\n")
        self.write(
            ".github/workflows/ci-release.yml",
            "name: CI\non: [push]\njobs:\n  build:\n    runs-on: macos-15\n",
        )
        self.write("EngineRust/src/lib.rs", "pub fn add(a: i32, b: i32) -> i32 { a + b }\n")
        self.write("MacOS/Shared/Shared.swift", "let value = 1\n")

    def test_upstream_mode_passes_clean_repo(self) -> None:
        self.make_upstream_repo()
        self.assertEqual(audit.audit_upstream(self.repo), [])

    def test_generic_build_script_with_harryw00_fails(self) -> None:
        self.make_upstream_repo()
        self.write(
            "Tools/build-macos.sh",
            "#!/usr/bin/env bash\n# fork: https://github.com/HarryW00/KeyKeyMac\necho build\n",
        )
        violations = audit.audit_upstream(self.repo)
        self.assertTrue(
            any(
                loc.startswith("Tools/build-macos.sh:") and "HarryW00" in reason
                for loc, reason in violations
            ),
            violations,
        )

    def test_generic_workflow_with_fork_secret_fails(self) -> None:
        self.make_upstream_repo()
        self.write(
            ".github/workflows/ci-release.yml",
            "env:\n  APPLE_NOTARY_PASSWORD: ${{ secrets.APPLE_NOTARY_PASSWORD }}\n",
        )
        violations = audit.audit_upstream(self.repo)
        self.assertTrue(
            any(
                loc.startswith(".github/workflows/ci-release.yml:")
                and "APPLE_NOTARY_PASSWORD" in reason
                for loc, reason in violations
            ),
            violations,
        )

    def test_fork_only_and_parameterized_files_are_skipped(self) -> None:
        self.make_upstream_repo()
        self.write(
            "Tools/release-channel.conf",
            "\n".join(
                [
                    "repo_owner=HarryW00",
                    "KEYKEY_FORK_RELEASE=1",
                    "APPLE_NOTARY_PASSWORD=secret",
                ]
            ),
        )
        self.write(
            ".github/workflows/ci-release-fork.yml",
            "name: Fork Release\n# HarryW00 ci-release-fork\n"
            "env:\n  APPLE_DEV_ID_APP_CERT_P12_BASE64: x\n"
            "  APPLE_DEV_ID_INSTALLER_CERT_P12_BASE64: y\n"
            "  APPLE_NOTARY_APPLE_ID: z\n  APPLE_NOTARY_TEAM_ID: t\n",
        )
        self.write("README.md", "Fork maintained by HarryW00\n")
        self.write("README.en.md", "Fork maintained by HarryW00\n")
        self.write("ReleaseNotes.md", "Fork release KEYKEY_FORK_RELEASE\n")
        self.write(
            "Packaging/macOS/Resources/en.lproj/Welcome.html",
            "<p>HarryW00 fork release</p>\n",
        )
        self.write(
            "Packaging/macOS/Resources/en.lproj/Conclusion.html",
            "<p>HarryW00 fork release</p>\n",
        )
        self.assertEqual(audit.audit_upstream(self.repo), [])

    def test_excluded_directories_are_not_scanned(self) -> None:
        self.make_upstream_repo()
        self.write("docs/plan.md", "HarryW00\n")
        self.write("build/generated.sh", "HarryW00\n")
        self.write("dist/release.yml", "KEYKEY_FORK_RELEASE\n")
        self.write("EngineRust/target/foo.rs", "HarryW00\n")
        self.write("architecture_diff/model.md", "HarryW00\n")
        self.assertEqual(audit.audit_upstream(self.repo), [])

    def test_generic_parameterized_vars_are_allowed(self) -> None:
        self.make_upstream_repo()
        self.write(
            ".github/workflows/ci-release.yml",
            "\n".join(
                [
                    "name: CI",
                    "on: workflow_dispatch",
                    "jobs:",
                    "  release:",
                    "    if: vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW != ''",
                    "    env:",
                    "      APPLE_DEV_ID_APP: ${{ secrets.APPLE_DEV_ID_APP }}",
                    "      APPLE_DEV_ID_INSTALLER: ${{ secrets.APPLE_DEV_ID_INSTALLER }}",
                    "      APPLE_NOTARY_PROFILE: ${{ secrets.APPLE_NOTARY_PROFILE }}",
                    "      APPLE_NOTARY_KEYCHAIN: ${{ secrets.APPLE_NOTARY_KEYCHAIN }}",
                    "      KEYKEY_EXTERNAL_RELEASE_WORKFLOW: ${{ vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW }}",
                    "",
                ]
            ),
        )
        self.assertEqual(audit.audit_upstream(self.repo), [])

    def test_fork_token_in_generic_source_file_fails(self) -> None:
        self.make_upstream_repo()
        self.write(
            "EngineRust/src/lib.rs",
            '// upstream should stay clean\nconst OWNER: &str = "HarryW00";\n',
        )
        violations = audit.audit_upstream(self.repo)
        self.assertTrue(
            any(
                loc.startswith("EngineRust/src/lib.rs:") and "HarryW00" in reason
                for loc, reason in violations
            ),
            violations,
        )

    def test_cli_upstream_mode_pass_and_fail(self) -> None:
        self.make_upstream_repo()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--repo-root", str(self.repo), "--upstream-mode"])
        self.assertEqual(code, 0)
        self.assertIn("[PASS] privacy/license audit (upstream)", out.getvalue())

        self.write("Tools/build-macos.sh", "#!/usr/bin/env bash\n# HarryW00\necho hi\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--repo-root", str(self.repo), "--upstream-mode"])
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] upstream:", out.getvalue())
        self.assertIn("Tools/build-macos.sh", out.getvalue())
        self.assertIn("HarryW00", out.getvalue())


class ArtifactsModeTests(AuditFixtureBase):
    def make_legal_files(self) -> None:
        self.write("LICENSE.txt", "MIT License\n")
        self.write("THIRD_PARTY_NOTICES.md", "# Notices\n")

    def make_stage(self) -> Path:
        stage = self.repo / "build" / "stage"
        for rel in [
            "KeyKey.app/Contents/Resources/LICENSE.txt",
            "KeyKey.app/Contents/Resources/THIRD_PARTY_NOTICES.md",
            "KeyKey.app/Contents/SharedSupport/KeyKeyPreferences.app/Contents/Resources/LICENSE.txt",
            "KeyKey.app/Contents/SharedSupport/KeyKeyPreferences.app/Contents/Resources/THIRD_PARTY_NOTICES.md",
        ]:
            path = stage / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("content\n", encoding="utf-8")
        return stage

    def make_fake_dist(self, pkg_names=None, dmg_names=None) -> Path:
        dist = self.repo / "dist"
        dist.mkdir(parents=True, exist_ok=True)
        if pkg_names is None:
            pkg_names = ["KeyKeyMac-1.0.pkg"]
        if dmg_names is None:
            dmg_names = ["KeyKeyMac-1.0-Universal.dmg"]
        for name in pkg_names:
            (dist / name).write_text("pkg", encoding="utf-8")
        for name in dmg_names:
            (dist / name).write_text("dmg", encoding="utf-8")
        return dist

    def test_stage_bundle_checks_pass_and_fail_with_exact_path(self) -> None:
        self.make_legal_files()
        stage = self.make_stage()
        self.assertEqual(audit.audit_stage_bundles(stage), [])

        missing = (
            stage
            / "KeyKey.app"
            / "Contents"
            / "SharedSupport"
            / "KeyKeyPreferences.app"
            / "Contents"
            / "Resources"
            / "LICENSE.txt"
        )
        missing.unlink()
        violations = audit.audit_stage_bundles(stage)
        self.assertTrue(
            any(str(missing) in loc for loc, _ in violations), violations
        )

        missing.write_text("", encoding="utf-8")
        violations = audit.audit_stage_bundles(stage)
        self.assertTrue(
            any(str(missing) in loc for loc, _ in violations), violations
        )

    def test_artifacts_requires_repo_legal_files(self) -> None:
        self.make_legal_files()
        stage = self.make_stage()
        dist = self.make_fake_dist()
        (self.repo / "LICENSE.txt").unlink()
        (self.repo / "THIRD_PARTY_NOTICES.md").write_text("", encoding="utf-8")
        with mock.patch.object(audit, "audit_pkg", return_value=[]), mock.patch.object(
            audit, "audit_dmg", return_value=[]
        ):
            violations = audit.audit_artifacts(self.repo, stage, dist)
        self.assertTrue(any(loc == "LICENSE.txt" for loc, _ in violations), violations)
        self.assertTrue(
            any(loc == "THIRD_PARTY_NOTICES.md" for loc, _ in violations), violations
        )

    def test_artifacts_requires_exactly_one_pkg_and_dmg(self) -> None:
        self.make_legal_files()
        stage = self.make_stage()
        dist = self.repo / "dist"
        dist.mkdir()
        with mock.patch.object(audit, "audit_pkg", return_value=[]), mock.patch.object(
            audit, "audit_dmg", return_value=[]
        ):
            violations = audit.audit_artifacts(self.repo, stage, dist)
        self.assertTrue(any("missing installer package" in reason for _, reason in violations))
        self.assertTrue(any("missing universal disk image" in reason for _, reason in violations))

        self.make_fake_dist(
            pkg_names=["KeyKeyMac-1.0.pkg", "KeyKeyMac-2.0.pkg"],
            dmg_names=["KeyKeyMac-1.0-Universal.dmg", "KeyKeyMac-2.0-Universal.dmg"],
        )
        with mock.patch.object(audit, "audit_pkg", return_value=[]), mock.patch.object(
            audit, "audit_dmg", return_value=[]
        ):
            violations = audit.audit_artifacts(self.repo, stage, dist)
        self.assertTrue(any("multiple installer package" in reason for _, reason in violations))
        self.assertTrue(any("multiple universal disk image" in reason for _, reason in violations))

    def write_expanded_legal_layout(
        self, outdir: Path, *, omit: tuple[str, ...] = ()
    ) -> None:
        for rel_dir in audit.PKG_BUNDLE_RESOURCE_DIRS:
            target = outdir / rel_dir
            target.mkdir(parents=True, exist_ok=True)
            for filename in audit.REQUIRED_LEGAL_FILES:
                rel = f"{rel_dir.as_posix()}/{filename}"
                if rel in omit:
                    continue
                content = "MIT License\n" if filename == "LICENSE.txt" else "# Notices\n"
                (target / filename).write_text(content, encoding="utf-8")

    def test_pkg_expand_full_passes_and_missing_notice_fails(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"

        def fake_run(cmd):
            outdir = Path(cmd[-1])
            # pkgutil rejects a pre-existing expansion target (Error 17).
            self.assertFalse(outdir.exists(), f"expand dir pre-created: {outdir}")
            self.write_expanded_legal_layout(outdir)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            self.assertEqual(audit.audit_pkg(pkg), [])

        def fake_missing_notice(cmd):
            outdir = Path(cmd[-1])
            self.assertFalse(outdir.exists(), f"expand dir pre-created: {outdir}")
            outdir.mkdir(parents=True, exist_ok=True)
            self.write_expanded_legal_layout(
                outdir,
                omit=("KeyKey.app/Contents/Resources/THIRD_PARTY_NOTICES.md",),
            )
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(
            audit, "_run_command", side_effect=fake_missing_notice
        ):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(any(str(pkg) in loc for loc, _ in violations), violations)
        self.assertTrue(
            any("THIRD_PARTY_NOTICES.md" in reason for _, reason in violations),
            violations,
        )

    def test_pkg_direct_layout_requires_legal_files_per_bundle(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"
        prefs_dir = audit.PKG_BUNDLE_RESOURCE_DIRS[1].as_posix()

        def fake_outer_only(cmd):
            outdir = Path(cmd[-1])
            outdir.mkdir(parents=True, exist_ok=True)
            self.write_expanded_legal_layout(
                outdir,
                omit=(
                    f"{prefs_dir}/LICENSE.txt",
                    f"{prefs_dir}/THIRD_PARTY_NOTICES.md",
                ),
            )
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(audit, "_run_command", side_effect=fake_outer_only):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(
            any("LICENSE.txt" in reason and prefs_dir in reason for _, reason in violations),
            violations,
        )
        self.assertTrue(
            any(
                "THIRD_PARTY_NOTICES.md" in reason and prefs_dir in reason
                for _, reason in violations
            ),
            violations,
        )

        def fake_unrelated_layout(cmd):
            outdir = Path(cmd[-1])
            outdir.mkdir(parents=True, exist_ok=True)
            (outdir / "LICENSE.txt").write_text("MIT\n", encoding="utf-8")
            (outdir / "THIRD_PARTY_NOTICES.md").write_text("Notices\n", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(audit, "_run_command", side_effect=fake_unrelated_layout):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(
            any("does not contain a KeyKey.app payload root" in reason for _, reason in violations),
            violations,
        )

    def make_payload_tgz(
        self, tgz_path: Path, *, omit: tuple[str, ...] = (), empty: tuple[str, ...] = ()
    ) -> None:
        tgz_path.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tgz_path, "w:gz") as archive:
            for rel_dir in audit.PKG_BUNDLE_RESOURCE_DIRS:
                for filename in audit.REQUIRED_LEGAL_FILES:
                    rel = f"{rel_dir.as_posix()}/{filename}"
                    if rel in omit:
                        continue
                    data = b"" if rel in empty else b"legal content\n"
                    info = tarfile.TarInfo(rel)
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))

    def test_pkg_unrelated_archive_cannot_satisfy_payload_legal_files(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"
        prefs_dir = audit.PKG_BUNDLE_RESOURCE_DIRS[1].as_posix()

        def fake_run(cmd):
            if cmd[0] == "pkgutil":
                outdir = Path(cmd[-1])
                outdir.mkdir(parents=True, exist_ok=True)
                payload = outdir / "KeyKeyMac-component.pkg" / "Payload"
                self.make_payload_tgz(
                    payload / "KeyKey.app.tgz",
                    omit=(
                        f"{prefs_dir}/LICENSE.txt",
                        f"{prefs_dir}/THIRD_PARTY_NOTICES.md",
                    ),
                )
                self.make_payload_tgz(payload / "extra.tgz")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[0] == "tar":
                return subprocess.run(cmd, capture_output=True, text=True)
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(
            any("LICENSE.txt" in reason and prefs_dir in reason for _, reason in violations),
            violations,
        )
        self.assertTrue(
            any(
                "THIRD_PARTY_NOTICES.md" in reason and prefs_dir in reason
                for _, reason in violations
            ),
            violations,
        )

    def test_pkg_inspects_payload_tgz_for_both_bundles(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"
        tar_cmds = []

        def fake_run(cmd):
            if cmd[0] == "pkgutil":
                outdir = Path(cmd[-1])
                self.assertFalse(outdir.exists(), f"expand dir pre-created: {outdir}")
                self.assertEqual(cmd[1], "--expand-full")
                self.make_payload_tgz(
                    outdir
                    / "KeyKeyMac-component.pkg"
                    / "Payload"
                    / "KeyKey.app.tgz"
                )
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[0] == "tar":
                tar_cmds.append(cmd)
                return subprocess.run(cmd, capture_output=True, text=True)
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            self.assertEqual(audit.audit_pkg(pkg), [])
        self.assertEqual(len(tar_cmds), 1)
        self.assertEqual(tar_cmds[0][:3], ["tar", "-xzf", tar_cmds[0][2]])
        self.assertIn("-C", tar_cmds[0])
        self.assertTrue(tar_cmds[0][2].endswith("KeyKey.app.tgz"))

    def test_pkg_payload_missing_or_empty_notice_fails_with_exact_path(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"
        prefs_dir = audit.PKG_BUNDLE_RESOURCE_DIRS[1].as_posix()

        def make_run(**kwargs):
            def fake_run(cmd):
                if cmd[0] == "pkgutil":
                    self.make_payload_tgz(
                        Path(cmd[-1])
                        / "KeyKeyMac-component.pkg"
                        / "Payload"
                        / "KeyKey.app.tgz",
                        **kwargs,
                    )
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                if cmd[0] == "tar":
                    return subprocess.run(cmd, capture_output=True, text=True)
                return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

            return fake_run

        with mock.patch.object(
            audit, "_run_command", side_effect=make_run(omit=(f"{prefs_dir}/LICENSE.txt",))
        ):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(all(loc == str(pkg) for loc, _ in violations), violations)
        self.assertTrue(
            any(
                "LICENSE.txt" in reason and prefs_dir in reason
                for _, reason in violations
            ),
            violations,
        )

        with mock.patch.object(
            audit,
            "_run_command",
            side_effect=make_run(empty=("KeyKey.app/Contents/Resources/THIRD_PARTY_NOTICES.md",)),
        ):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(all(loc == str(pkg) for loc, _ in violations), violations)
        self.assertTrue(
            any("THIRD_PARTY_NOTICES.md" in reason for _, reason in violations),
            violations,
        )

    def test_pkg_payload_tar_failure_reports_exact_artifact_path(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"

        def fake_run(cmd):
            if cmd[0] == "pkgutil":
                self.make_payload_tgz(
                    Path(cmd[-1])
                    / "KeyKeyMac-component.pkg"
                    / "Payload"
                    / "KeyKey.app.tgz"
                )
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[0] == "tar":
                return subprocess.CompletedProcess(cmd, 2, "", "bad archive")
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(all(loc == str(pkg) for loc, _ in violations), violations)
        self.assertTrue(
            any("payload extraction failed" in reason for _, reason in violations),
            violations,
        )
        self.assertTrue(any("bad archive" in reason for _, reason in violations), violations)

    def test_pkg_falls_back_to_expand_when_expand_full_unavailable(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"
        calls = []

        def fake_run(cmd):
            calls.append(cmd)
            outdir = Path(cmd[-1])
            self.assertFalse(outdir.exists(), f"expand dir pre-created: {outdir}")
            if "--expand-full" in cmd:
                # Simulate pkgutil leaving a partial directory behind on failure.
                outdir.mkdir(parents=True, exist_ok=True)
                return subprocess.CompletedProcess(
                    cmd, 1, "", "unrecognized option: --expand-full"
                )
            if "--expand" in cmd:
                outdir.mkdir(parents=True, exist_ok=True)
                self.write_expanded_legal_layout(outdir)
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            self.assertEqual(audit.audit_pkg(pkg), [])
        self.assertEqual(len(calls), 2)
        self.assertIn("--expand-full", calls[0])
        self.assertIn("--expand", calls[1])
        self.assertNotIn("--expand-full", calls[1])

    def test_pkg_expansion_failure_reports_exact_artifact_path(self) -> None:
        dist = self.make_fake_dist()
        pkg = dist / "KeyKeyMac-1.0.pkg"

        def fake_run(cmd):
            return subprocess.CompletedProcess(cmd, 1, "", "corrupt package")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            violations = audit.audit_pkg(pkg)
        self.assertTrue(violations)
        self.assertTrue(all(loc == str(pkg) for loc, _ in violations), violations)
        self.assertTrue(
            any("pkgutil expansion failed" in reason for _, reason in violations)
        )

    def test_dmg_mount_checks_and_always_detaches(self) -> None:
        dist = self.make_fake_dist()
        dmg = dist / "KeyKeyMac-1.0-Universal.dmg"
        calls = []

        def fake_run(cmd):
            calls.append(cmd)
            if cmd[:2] == ["hdiutil", "attach"]:
                mnt = Path(cmd[cmd.index("-mountpoint") + 1])
                (mnt / "LICENSE.txt").write_text("MIT\n", encoding="utf-8")
                (mnt / "THIRD_PARTY_NOTICES.md").write_text(
                    "Notices\n", encoding="utf-8"
                )
                (mnt / "KeyKeyMac-1.0.pkg").write_text("pkg\n", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[:2] == ["hdiutil", "detach"]:
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            self.assertEqual(audit.audit_dmg(dmg), [])
        self.assertTrue(any(cmd[:2] == ["hdiutil", "detach"] for cmd in calls))
        attach_cmd = next(cmd for cmd in calls if cmd[:2] == ["hdiutil", "attach"])
        self.assertIn("-nobrowse", attach_cmd)
        self.assertIn("-readonly", attach_cmd)

        # Missing .pkg inside mount fails but still detaches.
        calls.clear()

        def fake_run_missing_pkg(cmd):
            calls.append(cmd)
            if cmd[:2] == ["hdiutil", "attach"]:
                mnt = Path(cmd[cmd.index("-mountpoint") + 1])
                (mnt / "LICENSE.txt").write_text("MIT\n", encoding="utf-8")
                (mnt / "THIRD_PARTY_NOTICES.md").write_text(
                    "Notices\n", encoding="utf-8"
                )
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[:2] == ["hdiutil", "detach"]:
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return subprocess.CompletedProcess(cmd, 1, "", "unexpected")

        with mock.patch.object(
            audit, "_run_command", side_effect=fake_run_missing_pkg
        ):
            violations = audit.audit_dmg(dmg)
        self.assertTrue(any("no .pkg" in reason for _, reason in violations), violations)
        self.assertTrue(any(cmd[:2] == ["hdiutil", "detach"] for cmd in calls))

    def test_dmg_attach_failure_reports_exact_path_and_skips_detach(self) -> None:
        dist = self.make_fake_dist()
        dmg = dist / "KeyKeyMac-1.0-Universal.dmg"
        calls = []

        def fake_run(cmd):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, "", "no such file")

        with mock.patch.object(audit, "_run_command", side_effect=fake_run):
            violations = audit.audit_dmg(dmg)
        self.assertTrue(violations)
        self.assertTrue(all(loc == str(dmg) for loc, _ in violations), violations)
        self.assertTrue(
            any("hdiutil attach failed" in reason for _, reason in violations)
        )
        self.assertFalse(any(cmd[:2] == ["hdiutil", "detach"] for cmd in calls))

    def test_cli_artifacts_mode_messages(self) -> None:
        self.make_legal_files()
        stage = self.make_stage()
        dist = self.make_fake_dist()
        with mock.patch.object(audit, "audit_pkg", return_value=[]), mock.patch.object(
            audit, "audit_dmg", return_value=[]
        ):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = audit.main(
                    [
                        "--repo-root",
                        str(self.repo),
                        "--stage-dir",
                        str(stage),
                        "--dist-dir",
                        str(dist),
                        "--artifacts-only",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("[PASS] privacy/license audit (artifacts)", out.getvalue())

            missing = stage / "KeyKey.app" / "Contents" / "Resources" / "LICENSE.txt"
            missing.unlink()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = audit.main(
                    [
                        "--repo-root",
                        str(self.repo),
                        "--stage-dir",
                        str(stage),
                        "--dist-dir",
                        str(dist),
                        "--artifacts-only",
                    ]
                )
            self.assertEqual(code, 1)
            self.assertIn("[FAIL] artifacts:", out.getvalue())
            self.assertIn("LICENSE.txt", out.getvalue())


class CliModeSelectionTests(AuditFixtureBase):
    def test_default_modes_run_source_and_upstream(self) -> None:
        self.make_valid_repo()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--repo-root", str(self.repo)])
        self.assertEqual(code, 0)
        self.assertIn("[PASS] privacy/license audit (source+upstream)", out.getvalue())

    def test_additive_modes(self) -> None:
        self.make_valid_repo()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(
                [
                    "--repo-root",
                    str(self.repo),
                    "--source-only",
                    "--upstream-mode",
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("[PASS] privacy/license audit (source+upstream)", out.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
