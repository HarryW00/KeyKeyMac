#!/usr/bin/env python3
"""Fixture and static-contract tests for the macOS installer scripts.

All tests are offline and hermetic: they use temporary directories and stub
system tools via the documented KEYKEY_* test seams, never touch real
/Library or ~/Library paths, and never require Apple credentials.
"""
import contextlib
import os
import pathlib
import plistlib
import pwd
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
POSTINSTALL = ROOT / "Packaging" / "macOS" / "scripts" / "postinstall"
PREINSTALL = ROOT / "Packaging" / "macOS" / "scripts" / "preinstall"
UNINSTALL = ROOT / "Packaging" / "macOS" / "Uninstall KeyKeyMac.command"

PASS_COUNT = 0
FAILURES = []


def expect(condition, label, detail=""):
    if not condition:
        message = label
        if detail:
            message += f" ({detail})"
        raise AssertionError(message)


def expect_in(needle, haystack, label):
    expect(needle in haystack, label, f"missing {needle!r}")


def current_user():
    return pwd.getpwuid(os.getuid()).pw_name


def write_exec(path, content):
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def make_tar_stub(path, log_path):
    qlog = shlex.quote(str(log_path))
    write_exec(
        path,
        f"""#!/bin/bash
printf 'tar %s\\n' "$*" >> {qlog}
exec /usr/bin/tar "$@"
""",
    )


def make_plutil_stub(path, log_path):
    qlog = shlex.quote(str(log_path))
    write_exec(
        path,
        f"""#!/bin/bash
printf 'plutil %s\\n' "$*" >> {qlog}
exec /usr/bin/plutil "$@"
""",
    )


def make_xattr_stub(path, log_path, rc=0):
    qlog = shlex.quote(str(log_path))
    write_exec(
        path,
        f"""#!/bin/bash
printf 'xattr %s\\n' "$*" >> {qlog}
exit {rc}
""",
    )


def make_codesign_stub(path, log_path, verify_rc=0, dv_rc=0, dv_output="", req_rc=0):
    qlog = shlex.quote(str(log_path))
    if dv_output and not dv_output.endswith("\n"):
        dv_output += "\n"
    write_exec(
        path,
        f"""#!/bin/bash
printf 'codesign %s\\n' "$*" >> {qlog}
if [ "${{1:-}}" = "--verify" ]; then
  case " $* " in
    *" --test-requirement="*) exit {req_rc} ;;
  esac
  exit {verify_rc}
fi
if [ "${{1:-}}" = "-dv" ] || [ "${{1:-}}" = "--display" ]; then
  cat <<'KEYKEY_DV_EOF'
{dv_output}KEYKEY_DV_EOF
  exit {dv_rc}
fi
exit 0
""",
    )


CODESIGN_MODES = {
    "adhoc_ok": dict(verify_rc=0, dv_rc=0, dv_output="Signature=adhoc\nIdentifier=com.keithli.inputmethod.KeyKey\n"),
    "verify_fail": dict(verify_rc=1, dv_rc=0, dv_output=""),
    "developer_id_ok": dict(
        verify_rc=0,
        dv_rc=0,
        dv_output=(
            "Identifier=com.keithli.inputmethod.KeyKey\n"
            "CodeDirectory v=20500 size=1234 flags=0x10000(runtime) hashes=1+3\n"
            "Authority=Developer ID Application: Test Developer (TEAM123456)\n"
            "Authority=Developer ID Certification Authority\n"
            "TeamIdentifier=TEAM123456\n"
        ),
    ),
    "dv_adhoc": dict(verify_rc=0, dv_rc=0, dv_output="Signature=adhoc\nIdentifier=com.keithli.inputmethod.KeyKey\n"),
    "dv_no_authority": dict(
        verify_rc=0,
        dv_rc=0,
        dv_output="CodeDirectory v=20500 flags=0x10000(runtime) hashes=1+3\nTeamIdentifier=TEAM123456\n",
    ),
    "dv_no_runtime": dict(
        verify_rc=0,
        dv_rc=0,
        dv_output=(
            "CodeDirectory v=20500 flags=0x2(adhoc) hashes=1+3\n"
            "Authority=Developer ID Application: Test Developer (TEAM123456)\n"
            "TeamIdentifier=TEAM123456\n"
        ),
    ),
    "dv_wrong_authority": dict(
        verify_rc=0,
        dv_rc=0,
        dv_output=(
            "CodeDirectory v=20500 flags=0x10000(runtime) hashes=1+3\n"
            "Authority=Apple Development: Test Developer (TEAM123456)\n"
            "TeamIdentifier=TEAM123456\n"
        ),
    ),
    "dv_no_team": dict(
        verify_rc=0,
        dv_rc=0,
        dv_output=(
            "CodeDirectory v=20500 flags=0x10000(runtime) hashes=1+3\n"
            "Authority=Developer ID Application: Test Developer (TEAM123456)\n"
        ),
    ),
    "dv_fail": dict(verify_rc=0, dv_rc=1, dv_output=""),
    "dv_empty": dict(verify_rc=0, dv_rc=0, dv_output=""),
    "dv_adhoc_with_fake_authority": dict(
        verify_rc=0,
        dv_rc=0,
        dv_output=(
            "Signature=adhoc\n"
            "Authority=Developer ID Application: Test Developer (TEAM123456)\n"
            "CodeDirectory v=20500 flags=0x10000(runtime) hashes=1+3\n"
            "TeamIdentifier=TEAM123456\n"
        ),
    ),
    "dv_requirement_fail": dict(
        verify_rc=0,
        req_rc=1,
        dv_rc=0,
        dv_output=(
            "Identifier=com.keithli.inputmethod.KeyKey\n"
            "CodeDirectory v=20500 size=1234 flags=0x10000(runtime) hashes=1+3\n"
            "Authority=Developer ID Application: Test Developer (TEAM123456)\n"
            "Authority=Developer ID Certification Authority\n"
            "TeamIdentifier=TEAM123456\n"
        ),
    ),
}


class InstallerFixture:
    def __init__(self, tmp_base, *, marker_mode="adhoc", codesign_mode="adhoc_ok", xattr_rc=0):
        self.root = pathlib.Path(tempfile.mkdtemp(dir=str(tmp_base), prefix="case-"))
        self.staging_dir = self.root / "app_support"
        self.staging_dir.mkdir()
        self.home = self.root / "Studio SSD 陳大文" / "User Home"
        self.home.mkdir(parents=True)
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.calls_log = self.root / "calls.log"
        self.poison_marker = self.root / "poison-ran"
        self.marker_path = self.staging_dir / "expected-signing-class.txt"
        self.archive = self.staging_dir / "KeyKey.app.tgz"

        self.tar_stub = self.bin_dir / "tar"
        self.plutil_stub = self.bin_dir / "plutil"
        self.xattr_stub = self.bin_dir / "xattr"
        self.codesign_stub = self.bin_dir / "codesign"
        make_tar_stub(self.tar_stub, self.calls_log)
        make_plutil_stub(self.plutil_stub, self.calls_log)
        self.set_xattr_rc(xattr_rc)
        self.set_codesign(codesign_mode)
        self.set_marker(marker_mode)

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def set_marker(self, mode):
        p = self.marker_path
        if p.exists() or p.is_symlink():
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            else:
                p.unlink()
        if mode == "missing":
            return
        if mode == "adhoc":
            p.write_text("adhoc\n", encoding="utf-8")
        elif mode == "developer-id":
            p.write_text("developer-id\n", encoding="utf-8")
        elif mode == "adhoc_whitespace":
            p.write_text("  adhoc  \n", encoding="utf-8")
        elif mode == "invalid":
            p.write_text("signed\n", encoding="utf-8")
        elif mode == "empty":
            p.write_text("", encoding="utf-8")
        elif mode == "symlink":
            target = self.root / "marker-target.txt"
            target.write_text("adhoc\n", encoding="utf-8")
            p.symlink_to(target)
        elif mode == "directory":
            p.mkdir()
        else:
            raise ValueError(f"unknown marker mode {mode}")

    def set_xattr_rc(self, rc):
        make_xattr_stub(self.xattr_stub, self.calls_log, rc=rc)

    def set_codesign(self, mode):
        if mode not in CODESIGN_MODES:
            raise ValueError(f"unknown codesign mode {mode}")
        cfg = CODESIGN_MODES[mode]
        make_codesign_stub(
            self.codesign_stub,
            self.calls_log,
            verify_rc=cfg["verify_rc"],
            dv_rc=cfg["dv_rc"],
            dv_output=cfg["dv_output"],
            req_rc=cfg.get("req_rc", 0),
        )

    def reset_calls(self):
        self.calls_log.write_text("", encoding="utf-8")

    def calls(self):
        if not self.calls_log.exists():
            return []
        return [line for line in self.calls_log.read_text(encoding="utf-8").splitlines() if line]

    def env(self, overrides=None):
        env = os.environ.copy()
        env.update(
            {
                "KEYKEY_STAGING_DIR": str(self.staging_dir),
                "KEYKEY_EXPECTED_SIGNING_CLASS_FILE": str(self.marker_path),
                "KEYKEY_TAR_BIN": str(self.tar_stub),
                "KEYKEY_PLUTIL_BIN": str(self.plutil_stub),
                "KEYKEY_CODESIGN_BIN": str(self.codesign_stub),
                "KEYKEY_XATTR_BIN": str(self.xattr_stub),
            }
        )
        if overrides:
            for key, value in overrides.items():
                if value is None:
                    env.pop(key, None)
                else:
                    env[key] = value
        return env

    def create_bundle(
        self,
        *,
        name="bundle",
        include_executable=True,
        exe_mode=0o755,
        executable_name="KeyKey",
        include_plist=True,
        plist_raw=None,
        plist_overrides=None,
        include_prefs=True,
        prefs_exe_mode=0o755,
        marker_text="v_new",
        poison=True,
    ):
        parent = self.root / name
        app = parent / "KeyKey.app"
        macos = app / "Contents" / "MacOS"
        macos.mkdir(parents=True, exist_ok=True)
        if include_executable:
            exe = macos / executable_name
            if poison:
                exe.write_text(
                    f"#!/bin/sh\nprintf ran > {shlex.quote(str(self.poison_marker))}\nexit 99\n",
                    encoding="utf-8",
                )
            else:
                exe.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            exe.chmod(exe_mode)
        if include_plist:
            plist_path = app / "Contents" / "Info.plist"
            if plist_raw is not None:
                plist_path.write_bytes(plist_raw)
            else:
                data = {
                    "CFBundleIdentifier": "com.keithli.inputmethod.KeyKey",
                    "CFBundleExecutable": "KeyKey",
                    "CFBundleShortVersionString": "1.1.3",
                }
                if plist_overrides:
                    data.update(plist_overrides)
                with open(plist_path, "wb") as handle:
                    plistlib.dump(data, handle)
        if include_prefs:
            prefs_macos = app / "Contents" / "SharedSupport" / "KeyKeyPreferences.app" / "Contents" / "MacOS"
            prefs_macos.mkdir(parents=True, exist_ok=True)
            pexe = prefs_macos / "KeyKeyPreferences"
            pexe.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            pexe.chmod(prefs_exe_mode)
        (app / "Contents" / "marker.txt").write_text(marker_text, encoding="utf-8")
        return parent, app

    def build_archive(self, bundle_parent, archive=None):
        archive = archive or self.archive
        archive.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["/usr/bin/tar", "-czf", str(archive), "-C", str(bundle_parent), "KeyKey.app"],
            capture_output=True,
            text=True,
            env={**os.environ, "COPYFILE_DISABLE": "1"},
            timeout=20,
        )
        expect(result.returncode == 0, "fixture tar creation failed", result.stderr)
        return archive

    def prepare_target(self, marker="previous-install"):
        target = self.home / "Library" / "Input Methods" / "KeyKey.app"
        target.mkdir(parents=True, exist_ok=True)
        contents = target / "Contents"
        contents.mkdir(exist_ok=True)
        (contents / "marker.txt").write_text(marker, encoding="utf-8")
        (contents / "Info.plist").write_bytes(b"previous-plist-sentinel")
        return target

    def target_marker(self):
        target = self.home / "Library" / "Input Methods" / "KeyKey.app"
        marker = target / "Contents" / "marker.txt"
        if not marker.exists():
            return None
        return marker.read_text(encoding="utf-8")

    def stage_leftovers(self):
        caches = self.home / "Library" / "Caches"
        if not caches.exists():
            return []
        return sorted(caches.glob("com.keithli.KeyKey.stage.*"))

    def invoke(self, archive=None, *, mode="strict", env_overrides=None, timeout=25):
        archive = archive or self.archive
        script = (
            'KEYKEY_POSTINSTALL_SOURCE_ONLY=1 source "$1" && '
            f'deploy_user_bundle "$2" "$3" "$4" {mode}'
        )
        result = subprocess.run(
            [
                "bash",
                "-c",
                script,
                "installer-test",
                str(POSTINSTALL),
                current_user(),
                str(self.home),
                str(archive),
            ],
            env=self.env(env_overrides),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.returncode, result.stdout + result.stderr


@contextlib.contextmanager
def fixture(tmp_base, **kwargs):
    fx = InstallerFixture(tmp_base, **kwargs)
    try:
        yield fx
    finally:
        fx.cleanup()


def assert_no_extraction(fx):
    calls = fx.calls()
    expect(
        not any(line.startswith("tar ") and "-xzf" in line for line in calls),
        "archive extraction must not run before validation passes",
        str(calls),
    )


def assert_no_xattr(fx):
    calls = fx.calls()
    expect(not any(line.startswith("xattr ") for line in calls), "xattr must not run on failure paths", str(calls))


def assert_no_codesign(fx):
    calls = fx.calls()
    expect(not any(line.startswith("codesign ") for line in calls), "codesign must not run", str(calls))


def assert_no_poison(fx):
    expect(not fx.poison_marker.exists(), "poisoned staging binary must never be executed")


def assert_previous_install_untouched(fx):
    expect(fx.target_marker() == "previous-install", "previous installation marker must remain untouched")
    target_plist = fx.home / "Library" / "Input Methods" / "KeyKey.app" / "Contents" / "Info.plist"
    expect(
        target_plist.read_bytes() == b"previous-plist-sentinel",
        "previous installation Info.plist must remain untouched",
    )


def make_special_archive(fx, kind, entry_name=None):
    _, app = fx.create_bundle(name=f"bundle_{kind}")
    archive = fx.staging_dir / "KeyKey.app.tgz"
    if archive.exists() or archive.is_symlink():
        archive.unlink()
    if entry_name is None:
        entry_name = {
            "traversal": "KeyKey.app/../escape.txt",
            "absolute": "/abs/escape.txt",
            "dotprefix": "./KeyKey.app/extra.txt",
            "top_level": "Other.app/payload.txt",
            "long": "KeyKey.app/" + ("a" * 5000),
        }.get(kind, "KeyKey.app/injected")
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(str(app), arcname="KeyKey.app")
        ti = tarfile.TarInfo(entry_name)
        fileobj = None
        if kind == "symlink":
            ti.type = tarfile.SYMTYPE
            ti.linkname = "../../outside"
        elif kind == "hardlink":
            ti.type = tarfile.LNKTYPE
            ti.linkname = "KeyKey.app/Contents/marker.txt"
        elif kind == "fifo":
            ti.type = tarfile.FIFOTYPE
        elif kind == "char":
            ti.type = tarfile.CHRTYPE
            ti.devmajor = 1
            ti.devminor = 3
        elif kind == "block":
            ti.type = tarfile.BLKTYPE
            ti.devmajor = 8
            ti.devminor = 0
        else:
            ti.type = tarfile.REGTYPE
            data = b"x"
            ti.size = len(data)
            fileobj = tempfile.SpooledTemporaryFile()
            fileobj.write(data)
            fileobj.seek(0)
        tf.addfile(ti, fileobj=fileobj)
        if fileobj is not None:
            fileobj.close()
    return archive, app


# ---------------------------------------------------------------------------
# Static contract tests
# ---------------------------------------------------------------------------
def check_static_script_contracts(tmp_base):
    post = POSTINSTALL.read_text(encoding="utf-8")
    pre = PREINSTALL.read_text(encoding="utf-8")
    uninstall = UNINSTALL.read_text(encoding="utf-8")

    for token in [
        "validate_staged_archive",
        "PERL_VALIDATE_ARCHIVE",
        "KeyKey.app",
        "rejected traversal path component",
        "rejected absolute archive path",
        "rejected archive entry type",
        "rejected unexpected top-level archive entry",
        "validate_extracted_bundle",
        "PERL_VALIDATE_BUNDLE",
        "validate_info_plist",
        "CFBundleIdentifier",
        "CFBundleExecutable",
        "CFBundleShortVersionString",
        "expected-signing-class.txt",
        "PERL_VALIDATE_SIGNING_MARKER",
        "developer-id",
        "adhoc",
        "--verify --deep --strict",
        "--test-requirement=",
        "Developer ID Application",
        "ROLLBACK_FAILED",
        "runtime",
        "clear_quarantine_scoped",
        "PERL_HEAL_ROOT_DIRS",
        "O_NOFOLLOW | O_DIRECTORY",
        "PERL_DEPLOY_BUNDLE",
        "syscall(488",
        "EXDEV",
        "backup",
        "restore",
        "syscall(123",
        "syscall(124",
        "| 0700",
        "lsregister not available",
        "dscl -plist",
        "dsAttrTypeStandard:NFSHomeDirectory.0",
        "getpwnam",
        "/Users/$user",
        "O_NOFOLLOW",
        "O_DIRECTORY",
        "deploy_user_bundle \"$CONSOLE_USER\" \"$CONSOLE_HOME\" \"$STAGING_TGZ\" strict",
        "deploy_user_bundle \"$other_user\" \"$other_home\" \"$STAGING_TGZ\" strict",
        '/usr/bin/codesign',
        '/usr/bin/xattr',
        '/usr/bin/plutil',
        '/usr/bin/tar',
    ]:
        expect_in(token, post, f"postinstall static token {token!r}")

    expect("$XATTR_BIN\" -d com.apple.quarantine \"$archive\"" in post, "scoped archive xattr call present")
    expect("$XATTR_BIN\" -dr com.apple.quarantine \"$staged_app\"" in post, "scoped bundle xattr call present")
    for forbidden in [
        "sudo",
        "master-disable",
        "global-disable",
        "KeyboardSettings",
        "TextInputMenuAgent",
        "TextInputSwitcher",
        "$stage/KeyKey.app/Contents/MacOS/KeyKey",
        "xattr -d com.apple.quarantine \"$STAGING_TGZ\"",
        "xattr -dr com.apple.quarantine \"$stage/KeyKey.app\"",
        "rm -rf \"$USER_APP\"",
        "chown",
    ]:
        expect(forbidden not in post, f"postinstall must not contain forbidden token {forbidden!r}")

    expect("validate_staged_archive" in post and post.index("validate_staged_archive") < post.index("clear_quarantine_scoped"),
           "archive validation function precedes scoped quarantine helper")
    expect("killall KeyKeyPreferences" in pre and "killall KeyKey" in pre, "preinstall stops KeyKey processes")
    for forbidden in ["sudo", "master-disable", "global-disable", "KeyboardSettings", "TextInputMenuAgent", "TextInputSwitcher"]:
        expect(forbidden not in pre, f"preinstall must not contain forbidden token {forbidden!r}")

    expect("PURGE_USER_DATA" in uninstall, "uninstaller exposes explicit purge toggle")
    expect("--purge-user-data" in uninstall, "uninstaller documents --purge-user-data")
    expect("Preserved user data at" in uninstall, "uninstaller preserves user data by default")
    expect("--self-test" in uninstall, "uninstaller has self-test fixture mode")
    expect("master-disable" not in uninstall and "global-disable" not in uninstall, "uninstaller has no Gatekeeper disable flags")

    env_tokens = [
        "KEYKEY_STAGING_DIR",
        "KEYKEY_EXPECTED_SIGNING_CLASS_FILE",
        "KEYKEY_CODESIGN_BIN",
        "KEYKEY_XATTR_BIN",
        "KEYKEY_PLUTIL_BIN",
        "KEYKEY_TAR_BIN",
    ]
    for token in env_tokens:
        expect_in(token, post, f"postinstall test seam {token!r}")

    for script in [POSTINSTALL, PREINSTALL]:
        result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, timeout=15)
        expect(result.returncode == 0, f"bash -n {script.name}", result.stderr)
    result = subprocess.run(["bash", "-n", str(UNINSTALL)], capture_output=True, text=True, timeout=15)
    expect(result.returncode == 0, "bash -n Uninstall", result.stderr)


def check_preinstall_uninstaller_fixture(tmp_base):
    self_test_dir = pathlib.Path(tempfile.mkdtemp(dir=str(tmp_base), prefix="selftest-"))
    result = subprocess.run(
        ["bash", str(UNINSTALL), "--self-test", str(self_test_dir)],
        capture_output=True,
        text=True,
        timeout=25,
    )
    output = result.stdout + result.stderr
    expect(result.returncode == 0, "uninstaller --self-test exits 0", output)
    expect("[PASS]" in output, "uninstaller --self-test reports PASS", output)
    expect("preserve & purge" in output, "uninstaller self-test exercised preserve and purge paths", output)


# ---------------------------------------------------------------------------
# Archive validation fixtures
# ---------------------------------------------------------------------------
def check_archive_entry_rejections(tmp_base):
    cases = {
        "traversal": "rejected traversal path component",
        "absolute": "rejected absolute archive path",
        "symlink": "rejected archive entry type (l)",
        "hardlink": "rejected archive entry type (h)",
        "fifo": "rejected archive entry type (p)",
        "char": "rejected archive entry type (c)",
        "block": "rejected archive entry type (b)",
        "top_level": "rejected unexpected top-level archive entry",
        "dotprefix": "rejected traversal path component",
        "long": "invalid archive entry name",
    }
    with fixture(tmp_base) as fx:
        fx.prepare_target()
        for kind, expected in cases.items():
            archive, _ = make_special_archive(fx, kind)
            fx.reset_calls()
            rc, out = fx.invoke(archive, mode="strict")
            expect(rc != 0, f"archive {kind} must be rejected", out)
            expect(expected in out, f"archive {kind} rejection reason {expected!r}", out)
            assert_previous_install_untouched(fx)
            assert_no_extraction(fx)
            assert_no_xattr(fx)
            assert_no_codesign(fx)
            assert_no_poison(fx)
            expect(not fx.stage_leftovers(), f"no stage leftovers after {kind} rejection")


def check_archive_file_path_rejections(tmp_base):
    with fixture(tmp_base) as fx:
        fx.prepare_target()
        bundle_parent, _ = fx.create_bundle(name="valid_bundle")
        fx.build_archive(bundle_parent)
        valid_bytes = fx.archive.read_bytes()

        # Missing archive.
        fx.archive.unlink()
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc != 0 and "missing" in out.lower(), "missing archive fails closed", out)
        assert_previous_install_untouched(fx)
        assert_no_extraction(fx)
        assert_no_xattr(fx)

        # Symlinked archive path.
        real_archive = fx.root / "real-archive.tgz"
        real_archive.write_bytes(valid_bytes)
        fx.archive.symlink_to(real_archive)
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc != 0 and "symlink" in out.lower(), "symlink archive fails closed", out)
        assert_previous_install_untouched(fx)
        assert_no_extraction(fx)
        assert_no_xattr(fx)
        fx.archive.unlink()

        # Archive path is a directory.
        fx.archive.mkdir()
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc != 0 and "regular file" in out.lower(), "directory archive path fails closed", out)
        assert_previous_install_untouched(fx)
        assert_no_extraction(fx)
        assert_no_xattr(fx)
        fx.archive.rmdir()

        # Corrupt archive bytes.
        fx.archive.write_bytes(b"not-a-gzip-archive")
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc != 0, "corrupt archive fails closed", out)
        expect("tar" in out.lower() or "archive" in out.lower(), "corrupt archive diagnostic", out)
        assert_previous_install_untouched(fx)
        assert_no_extraction(fx)
        assert_no_xattr(fx)
        assert_no_codesign(fx)

        # Archive located outside the app staging directory in strict mode.
        outside = fx.root / "outside-archive.tgz"
        outside.write_bytes(valid_bytes)
        fx.reset_calls()
        rc, out = fx.invoke(outside, mode="strict")
        expect(rc != 0 and "outside" in out.lower(), "archive outside staging directory fails closed", out)
        assert_previous_install_untouched(fx)
        assert_no_extraction(fx)
        assert_no_xattr(fx)


# ---------------------------------------------------------------------------
# Extracted bundle validation fixtures
# ---------------------------------------------------------------------------
def check_bundle_validation_rejections(tmp_base):
    cases = [
        ("missing_executable", dict(include_executable=False), "missing keykey executable"),
        ("non_executable", dict(exe_mode=0o644), "keykey executable is not executable"),
        ("missing_plist", dict(include_plist=False), "missing info.plist"),
        ("invalid_plist", dict(plist_raw=b"not a plist at all"), "plutil"),
        ("wrong_identity", dict(plist_overrides={"CFBundleIdentifier": "com.example.Other"}), "unexpected cfBundleIdentifier".lower()),
        ("wrong_executable", dict(plist_overrides={"CFBundleExecutable": "Other"}), "unexpected cfBundleExecutable".lower()),
        ("bad_version", dict(plist_overrides={"CFBundleShortVersionString": "1.2"}), "invalid cfBundleShortVersionString".lower()),
        ("missing_prefs", dict(include_prefs=False), "missing keykeypreferences"),
        ("non_exec_prefs", dict(prefs_exe_mode=0o644), "keykeypreferences executable is not executable"),
    ]
    with fixture(tmp_base) as fx:
        fx.prepare_target()
        for name, kwargs, expected in cases:
            parent, _ = fx.create_bundle(name=f"bundle_{name}", **kwargs)
            archive = fx.build_archive(parent, archive=fx.staging_dir / "KeyKey.app.tgz")
            fx.reset_calls()
            rc, out = fx.invoke(archive, mode="strict")
            expect(rc != 0, f"bundle {name} must be rejected", out)
            expect(expected in out.lower(), f"bundle {name} rejection reason {expected!r}", out)
            assert_previous_install_untouched(fx)
            assert_no_xattr(fx)
            assert_no_codesign(fx)
            assert_no_poison(fx)
            expect(not fx.stage_leftovers(), f"no stage leftovers after {name}")
            fx.archive.unlink()

    # Defense-in-depth: direct extracted bundle validator catches symlinks/type issues.
    with fixture(tmp_base) as fx:
        parent, app = fx.create_bundle(name="symlink_bundle")
        exe = app / "Contents" / "MacOS" / "KeyKey"
        exe.unlink()
        exe.symlink_to("/bin/sh")
        result = subprocess.run(
            [
                "bash",
                "-c",
                'KEYKEY_POSTINSTALL_SOURCE_ONLY=1 source "$1" && validate_extracted_bundle "$2" 1',
                "installer-test",
                str(POSTINSTALL),
                str(app),
            ],
            env=fx.env(),
            capture_output=True,
            text=True,
            timeout=25,
        )
        expect(result.returncode != 0, "direct bundle validator rejects symlink executable", result.stdout + result.stderr)
        expect("symlink" in (result.stdout + result.stderr).lower(), "direct validator reports symlink", result.stdout + result.stderr)

        nested_parent, nested_app = fx.create_bundle(name="nested_symlink_bundle")
        (nested_app / "Contents" / "nested_link").symlink_to("/etc/passwd")
        result = subprocess.run(
            [
                "bash",
                "-c",
                'KEYKEY_POSTINSTALL_SOURCE_ONLY=1 source "$1" && validate_extracted_bundle "$2" 1',
                "installer-test",
                str(POSTINSTALL),
                str(nested_app),
            ],
            env=fx.env(),
            capture_output=True,
            text=True,
            timeout=25,
        )
        expect(result.returncode != 0, "direct bundle validator rejects nested symlink", result.stdout + result.stderr)
        expect("symlink" in (result.stdout + result.stderr).lower(), "direct validator reports nested symlink", result.stdout + result.stderr)


# ---------------------------------------------------------------------------
# Expected signing class / marker fixtures
# ---------------------------------------------------------------------------
def check_marker_rejections(tmp_base):
    for mode, expected in [
        ("missing", "expected-signing-class marker is missing"),
        ("invalid", "must be exactly adhoc or developer-id"),
        ("empty", "must be exactly adhoc or developer-id"),
        ("symlink", "must not be a symlink"),
        ("directory", "not a regular file"),
    ]:
        with fixture(tmp_base, marker_mode=mode) as fx:
            fx.prepare_target()
            parent, _ = fx.create_bundle(name="valid_bundle")
            fx.build_archive(parent)
            fx.reset_calls()
            rc, out = fx.invoke(mode="strict")
            expect(rc != 0, f"marker {mode} must fail closed", out)
            expect(expected in out.lower(), f"marker {mode} diagnostic {expected!r}", out)
            assert_previous_install_untouched(fx)
            assert_no_extraction(fx)
            assert_no_xattr(fx)
            assert_no_codesign(fx)
            assert_no_poison(fx)


def check_adhoc_signing_class(tmp_base):
    with fixture(tmp_base, marker_mode="adhoc", codesign_mode="adhoc_ok") as fx:
        fx.prepare_target()
        parent, app = fx.create_bundle(name="valid_bundle")
        fx.build_archive(parent)
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc == 0, "valid adhoc install succeeds", out)
        expect(fx.target_marker() == "v_new", "deployed bundle marker updated")
        assert_no_poison(fx)
        expect(not fx.stage_leftovers(), "staging cleaned after success")
        calls = fx.calls()
        tar_extract = [i for i, line in enumerate(calls) if line.startswith("tar ") and "-xzf" in line]
        codesign_idx = [i for i, line in enumerate(calls) if line.startswith("codesign --verify")]
        xattr_idx = [i for i, line in enumerate(calls) if line.startswith("xattr ")]
        expect(tar_extract, "archive extraction ran", str(calls))
        expect(codesign_idx, "codesign verify ran for adhoc", str(calls))
        expect(len(xattr_idx) == 2, "xattr called only for archive and staged bundle", str(calls))
        expect(tar_extract[0] < codesign_idx[0], "codesign verification after extraction of validated archive", str(calls))
        expect(codesign_idx[0] < xattr_idx[0], "xattr quarantine clearing strictly after signature verification", str(calls))
        expect(calls[xattr_idx[0]].startswith(f"xattr -d com.apple.quarantine {fx.archive}"),
               "first xattr call targets validated app staging archive", str(calls))
        expect(calls[xattr_idx[1]].startswith("xattr -dr com.apple.quarantine "),
               "second xattr call targets validated staged bundle", str(calls))
        expect("/Library/Input Methods" not in calls[xattr_idx[0]] and "/Library/Input Methods" not in calls[xattr_idx[1]],
               "xattr never called on target/user paths", str(calls))
        expect("developer id signed" not in out.lower() and "notarized" not in out.lower(),
               "adhoc install never labels bundle as signed/notarized", out)

    # Trimmed marker content is accepted.
    with fixture(tmp_base, marker_mode="adhoc_whitespace", codesign_mode="adhoc_ok") as fx:
        fx.prepare_target()
        parent, _ = fx.create_bundle(name="valid_bundle")
        fx.build_archive(parent)
        rc, out = fx.invoke(mode="strict")
        expect(rc == 0, "trimmed adhoc marker accepted", out)

    # Verify failure leaves previous installation untouched and never clears quarantine.
    with fixture(tmp_base, marker_mode="adhoc", codesign_mode="verify_fail") as fx:
        fx.prepare_target()
        parent, _ = fx.create_bundle(name="valid_bundle")
        fx.build_archive(parent)
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc != 0 and "codesign verification failed" in out, "adhoc codesign failure fails closed", out)
        assert_previous_install_untouched(fx)
        assert_no_xattr(fx)
        assert_no_poison(fx)
        expect(not fx.stage_leftovers(), "staging cleaned after signature failure")

    # xattr failure logs diagnostic but continues safe install.
    with fixture(tmp_base, marker_mode="adhoc", codesign_mode="adhoc_ok", xattr_rc=1) as fx:
        fx.prepare_target()
        parent, _ = fx.create_bundle(name="valid_bundle")
        fx.build_archive(parent)
        rc, out = fx.invoke(mode="strict")
        expect(rc == 0, "xattr failure does not fail install", out)
        expect("quarantine" in out.lower(), "xattr failure logs quarantine diagnostic", out)
        expect(fx.target_marker() == "v_new", "install completed despite xattr failure")


def check_developer_id_signing_class(tmp_base):
    with fixture(tmp_base, marker_mode="developer-id", codesign_mode="developer_id_ok") as fx:
        fx.prepare_target()
        parent, _ = fx.create_bundle(name="valid_bundle")
        fx.build_archive(parent)
        fx.reset_calls()
        rc, out = fx.invoke(mode="strict")
        expect(rc == 0, "valid developer-id install succeeds", out)
        expect(fx.target_marker() == "v_new", "developer-id deployed marker updated")
        calls = fx.calls()
        verify_idx = [i for i, line in enumerate(calls) if line.startswith("codesign --verify")]
        dv_idx = [i for i, line in enumerate(calls) if line.startswith("codesign -dv")]
        xattr_idx = [i for i, line in enumerate(calls) if line.startswith("xattr ")]
        expect(verify_idx and dv_idx and len(xattr_idx) == 2, "developer-id runs verify+dv then scoped xattr", str(calls))
        expect(verify_idx[0] < dv_idx[0], "codesign verify runs before identity inspection", str(calls))
        expect(
            any("--test-requirement==anchor apple generic" in line for line in calls),
            "developer-id verification enforces Apple Developer ID certificate chain",
            str(calls),
        )
        expect(dv_idx[0] < xattr_idx[0], "signing identity verification precedes quarantine clearing", str(calls))
        expect("Developer ID signed with hardened runtime" in out, "developer-id validation logged", out)
        assert_no_poison(fx)

    for mode, expected_token in [
        ("verify_fail", "codesign verification failed"),
        ("dv_adhoc", "ad-hoc signature"),
        ("dv_no_authority", "developer id application authority"),
        ("dv_no_runtime", "hardened runtime"),
        ("dv_wrong_authority", "developer id application authority"),
        ("dv_no_team", "teamidentifier"),
        ("dv_fail", "identity inspection failed"),
        ("dv_empty", "identity inspection failed"),
        ("dv_adhoc_with_fake_authority", "ad-hoc signature"),
        ("dv_requirement_fail", "certificate chain"),
    ]:
        with fixture(tmp_base, marker_mode="developer-id", codesign_mode=mode) as fx:
            fx.prepare_target()
            parent, _ = fx.create_bundle(name="valid_bundle")
            fx.build_archive(parent)
            fx.reset_calls()
            rc, out = fx.invoke(mode="strict")
            expect(rc != 0, f"developer-id {mode} must fail closed", out)
            expect(expected_token in out.lower(), f"developer-id {mode} diagnostic {expected_token!r}", out)
            assert_previous_install_untouched(fx)
            assert_no_xattr(fx)
            assert_no_poison(fx)
            expect(not fx.stage_leftovers(), f"staging cleaned after {mode}")


def check_missing_required_tools(tmp_base):
    missing = str(pathlib.Path(tempfile.gettempdir()) / "kk-definitely-missing-tool")
    for label, env_key, expected in [
        ("tar", "KEYKEY_TAR_BIN", "tar"),
        ("plutil", "KEYKEY_PLUTIL_BIN", "plutil"),
        ("codesign", "KEYKEY_CODESIGN_BIN", "codesign"),
    ]:
        with fixture(tmp_base, marker_mode="adhoc", codesign_mode="adhoc_ok") as fx:
            fx.prepare_target()
            parent, _ = fx.create_bundle(name="valid_bundle")
            fx.build_archive(parent)
            fx.reset_calls()
            rc, out = fx.invoke(mode="strict", env_overrides={env_key: missing})
            expect(rc != 0, f"missing {label} fails closed", out)
            expect(f"required tool {expected}" in out.lower() or f"not available at '{missing}'" in out.lower(),
                   f"missing {label} clear diagnostic", out)
            assert_previous_install_untouched(fx)
            assert_no_xattr(fx)
            assert_no_poison(fx)
            expect(not fx.stage_leftovers(), f"staging cleaned after missing {label}")


# ---------------------------------------------------------------------------
# Happy path / safety / tool fallback fixtures
# ---------------------------------------------------------------------------
def check_spaced_cjk_home_and_user_data_preservation(tmp_base):
    with fixture(tmp_base, marker_mode="adhoc", codesign_mode="adhoc_ok") as fx:
        target = fx.prepare_target()
        user_data = fx.home / "Library" / "Application Support" / "KeyKey"
        user_data.mkdir(parents=True)
        sentinel = user_data / "user-data.plist"
        sentinel.write_text("keep-me", encoding="utf-8")
        sentinel.chmod(0o600)
        parent, _ = fx.create_bundle(name="valid_bundle")
        fx.build_archive(parent)
        rc, out = fx.invoke(mode="strict")
        expect(rc == 0, "spaced/CJK home install succeeds", out)
        expect(fx.target_marker() == "v_new", "spaced/CJK home target deployed")
        exe = target / "Contents" / "MacOS" / "KeyKey"
        expect(exe.is_file() and not exe.is_symlink() and os.access(exe, os.X_OK), "deployed executable valid")
        with open(target / "Contents" / "Info.plist", "rb") as handle:
            deployed = plistlib.load(handle)
        expect(deployed.get("CFBundleIdentifier") == "com.keithli.inputmethod.KeyKey", "deployed identity verified")
        expect(sentinel.read_text(encoding="utf-8") == "keep-me", "user data root untouched by install")
        expect((sentinel.stat().st_mode & 0o777) == 0o600, "user data permissions untouched by install")
        assert_no_poison(fx)
        expect(not fx.stage_leftovers(), "no staging leftovers")
        expect(not (fx.home / "Library" / "Caches" / "com.keithli.KeyKey.stage.bad").exists(), "no stale fake stage")

    # Validation failure must also leave user data root and previous install untouched.
    with fixture(tmp_base, marker_mode="adhoc", codesign_mode="adhoc_ok") as fx:
        fx.prepare_target()
        user_data = fx.home / "Library" / "Application Support" / "KeyKey"
        user_data.mkdir(parents=True)
        sentinel = user_data / "user-data.plist"
        sentinel.write_text("keep-me", encoding="utf-8")
        sentinel.chmod(0o600)
        bad_archive = fx.staging_dir / "KeyKey.app.tgz"
        bad_archive.write_bytes(b"corrupt")
        rc, out = fx.invoke(bad_archive, mode="strict")
        expect(rc != 0, "corrupt archive rejected", out)
        expect(sentinel.read_text(encoding="utf-8") == "keep-me", "validation failure leaves user data root untouched")
        assert_previous_install_untouched(fx)

    # PERL_HEAL_ROOT_DIRS snippet runs cleanly and never touches Application Support/KeyKey.
    post = POSTINSTALL.read_text(encoding="utf-8")
    heal_match = post.split("PERL_HEAL_ROOT_DIRS='", 1)[1].split("'\n", 1)[0]
    expect("Application Support/KeyKey" not in heal_match, "0700 repair never touches user data root")
    expect("O_NOFOLLOW | O_DIRECTORY" in heal_match, "0700 repair keeps O_NOFOLLOW/O_DIRECTORY")
    expect("syscall(124, fileno($lfh), (($lst[2] & 0777) | 0700))" in heal_match, "0700 repair preserves 0700 repair mode")
    expect("0755" not in heal_match, "0700 repair never relaxes to 0755")
    heal_home = pathlib.Path(tempfile.mkdtemp(dir=str(tmp_base), prefix="heal-"))
    result = subprocess.run(
        [
            "bash",
            "-c",
            'KEYKEY_POSTINSTALL_SOURCE_ONLY=1 source "$1" && /usr/bin/perl -e "$PERL_HEAL_ROOT_DIRS" "$2" "$3" "$4"',
            "installer-test",
            str(POSTINSTALL),
            str(heal_home),
            str(os.getuid()),
            str(os.getgid()),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    expect(result.returncode == 0, "PERL_HEAL_ROOT_DIRS snippet executes cleanly", result.stderr)


def check_compat_source_only_minimal_bundle(tmp_base):
    with fixture(tmp_base, marker_mode="missing", codesign_mode="adhoc_ok") as fx:
        fx.prepare_target()
        parent, _ = fx.create_bundle(name="minimal_bundle", include_plist=False, include_prefs=False, marker_text="v_compat")
        fx.build_archive(parent)
        rc, out = fx.invoke(
            mode="compat",
            env_overrides={"KEYKEY_EXPECTED_SIGNING_CLASS_FILE": None},
        )
        expect(rc == 0, "source-only compatibility mode keeps legacy minimal fixture working", out)
        expect(fx.target_marker() == "v_compat", "compat mode deployed minimal bundle")
        assert_no_poison(fx)


TESTS = [
    ("static_script_contracts", check_static_script_contracts),
    ("preinstall_uninstaller_fixture", check_preinstall_uninstaller_fixture),
    ("archive_entry_rejections", check_archive_entry_rejections),
    ("archive_file_path_rejections", check_archive_file_path_rejections),
    ("bundle_validation_rejections", check_bundle_validation_rejections),
    ("marker_rejections", check_marker_rejections),
    ("adhoc_signing_class", check_adhoc_signing_class),
    ("developer_id_signing_class", check_developer_id_signing_class),
    ("missing_required_tools", check_missing_required_tools),
    ("spaced_cjk_home_and_user_data_preservation", check_spaced_cjk_home_and_user_data_preservation),
    ("compat_source_only_minimal_bundle", check_compat_source_only_minimal_bundle),
]


def main():
    global PASS_COUNT
    with tempfile.TemporaryDirectory(prefix="kk-installer-tests-") as tmp:
        tmp_base = pathlib.Path(tmp)
        for name, func in TESTS:
            try:
                func(tmp_base)
            except Exception as exc:  # noqa: BLE001 - report every failure and continue
                FAILURES.append((name, str(exc)))
                print(f"[FAIL] {name}: {exc}", file=sys.stderr)
            else:
                PASS_COUNT += 1
                print(f"[PASS] {name}")
    if FAILURES:
        print(f"[FAIL] {len(FAILURES)} case(s) failed, {PASS_COUNT} passed", file=sys.stderr)
        return 1
    print(f"[PASS] all {PASS_COUNT} installer fixture/static cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
