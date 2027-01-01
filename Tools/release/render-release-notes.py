#!/usr/bin/env python3
"""Render curated ReleaseNotes.md with generated signing and authenticity notices.

The curated ReleaseNotes.md content is always preserved verbatim; generated
bilingual notices for Apple signing status and project update authenticity
mode are prepended, and an optional automatic comparison footer is appended
when the curated notes do not already contain a GitHub compare link.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile

ALLOWED_SIGNING_MODES = ("unsigned-unnotarized", "signed-notarized")
ALLOWED_UPDATE_AUTH_MODES = ("signed", "unsigned")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
FINGERPRINT_RE = re.compile(r"^[0-9a-f]{64}$")
VALUE_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
# Git tags are slightly more permissive than owner/repo components (e.g. rc.1),
# but still restricted to a safe, whitespace/URL-free character set.
TAG_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

UNSIGNED_NOTICE = (
    "> **Release status: UNSIGNED / UNNOTARIZED (ad-hoc signed).** No Apple Developer ID "
    "signature or notarization; macOS Gatekeeper will warn. Verify `SHA256SUMS.txt` "
    "independently before installing and see the README trust model and Gatekeeper guidance.\n"
    ">\n"
    "> **發佈狀態：未簽署／未公證（ad-hoc 簽署）。** 此版本沒有 Apple Developer ID "
    "簽名或公證，macOS Gatekeeper 會顯示警告。安裝前請獨立核對 `SHA256SUMS.txt`，"
    "並參閱 README 的信任模型與 Gatekeeper 指引。\n"
)

SIGNED_NOTICE = (
    "> **Release status: SIGNED & NOTARIZED with Apple Developer ID.** Signatures, "
    "notarization tickets, stapling, and Gatekeeper assessment were verified for both "
    "`.pkg` and `.dmg`.\n"
    ">\n"
    "> **發佈狀態：已使用 Apple Developer ID 簽署並公證。** `.pkg` 與 `.dmg` 的簽名、"
    "公證票據、裝訂與 Gatekeeper 評估均已驗證。\n"
)

# Project update authenticity notice: signed project-key mode. It never claims
# Apple validation; the Apple signing notice remains a separate notice.
UPDATE_AUTH_SIGNED_NOTICE_TEMPLATE = (
    "> **Update authenticity: project-signed (Ed25519).** This release publishes a "
    "project-signed `KeyKeyMac-UpdateAuth.json` authenticity statement, verified "
    "against the app's pinned project public key with fingerprint `{fingerprint}`. "
    "The statement binds the release channel, tag, version, installer asset name, "
    "and the SHA-256 digests of the checksum manifest and installer. Still verify "
    "`SHA256SUMS.txt` independently before installing.\n"
    ">\n"
    "> **更新真實性：專案金鑰簽署（Ed25519）。** 此版本發佈專案金鑰簽署的 "
    "`KeyKeyMac-UpdateAuth.json` 真實性聲明，並以應用程式固定的專案公開金鑰"
    "（指紋 `{fingerprint}`）驗證。此聲明綁定發佈通道、標籤、版本、安裝檔名稱，"
    "以及校驗清單與安裝檔的 SHA-256 摘要。安裝前仍請獨立核對 `SHA256SUMS.txt`。\n"
)

# Project update authenticity notice: honest unsigned/unkeyed mode. Never uses
# positive signed/verified/trusted claims or promises signature verification by
# the in-app updater.
UPDATE_AUTH_UNSIGNED_NOTICE = (
    "> **Update authenticity: unsigned / unkeyed (no pinned project public key).** "
    "This release publishes no signed `KeyKeyMac-UpdateAuth.json` authenticity "
    "statement. The in-app updater refuses to stage or open unverified updates in "
    "this mode. Verify `SHA256SUMS.txt` independently from the official release page "
    "or build from source.\n"
    ">\n"
    "> **更新真實性：未簽署／無金鑰（未固定專案公開金鑰）。** 此版本不發佈已簽署的 "
    "`KeyKeyMac-UpdateAuth.json` 真實性聲明。應用程式內建更新器在此模式下會拒絕"
    "暫存或開啟未經驗證的更新。請從官方發佈頁面獨立核對 `SHA256SUMS.txt`，"
    "或自行從原始碼建置。\n"
)


class NotesError(Exception):
    """Raised when renderer inputs are missing or invalid."""


def validate_component(name: str, value: str) -> str:
    if not value:
        raise NotesError(f"missing value for --{name}")
    if value in (".", ".."):
        raise NotesError(f"invalid --{name} value '{value}'")
    if value.startswith((".", "-")):
        raise NotesError(f"invalid --{name} value '{value}': must not start with '.' or '-'")
    if ".." in value or "/" in value or any(ch.isspace() for ch in value):
        raise NotesError(f"invalid --{name} value '{value}': must not contain '/' or whitespace")
    if not VALUE_RE.match(value):
        raise NotesError(
            f"invalid --{name} value '{value}': allowed characters are A-Z a-z 0-9 _ . -"
        )
    return value


def validate_version(version: str) -> str:
    if not VERSION_RE.match(version):
        raise NotesError(f"invalid --version '{version}': expected x.y.z like 1.2.3")
    return version


def validate_tag(tag: str, version: str) -> str:
    if not TAG_RE.match(tag) or tag in (".", "..") or ".." in tag:
        raise NotesError(f"invalid --tag '{tag}'")
    if tag not in (version, f"v{version}"):
        raise NotesError(
            f"invalid --tag '{tag}': must equal 'v{version}' or '{version}' to match --version"
        )
    return tag


def validate_previous_tag(tag: str) -> str:
    if not TAG_RE.match(tag) or tag in (".", "..") or ".." in tag:
        raise NotesError(f"invalid --previous-tag '{tag}'")
    return tag


def resolve_signing_mode(args: argparse.Namespace) -> str:
    if args.signing_mode is not None:
        mode = args.signing_mode.strip()
    else:
        path = args.signing_mode_file
        if not os.path.isfile(path):
            raise NotesError(f"signing mode file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                mode = handle.read().strip()
        except (OSError, UnicodeDecodeError) as exc:
            raise NotesError(f"cannot read signing mode file {path}: {exc}") from exc
    if mode not in ALLOWED_SIGNING_MODES:
        allowed = ", ".join(ALLOWED_SIGNING_MODES)
        raise NotesError(f"invalid signing mode '{mode}': expected one of {allowed}")
    return mode


def resolve_update_auth_mode(args: argparse.Namespace) -> tuple[str, str | None]:
    raw_mode = args.update_auth_mode
    mode = raw_mode.strip() if isinstance(raw_mode, str) else ""
    if mode not in ALLOWED_UPDATE_AUTH_MODES:
        allowed = ", ".join(ALLOWED_UPDATE_AUTH_MODES)
        raise NotesError(
            f"invalid --update-auth-mode '{raw_mode}': expected one of {allowed}"
        )
    raw_fingerprint = args.update_auth_key_fingerprint
    fingerprint = raw_fingerprint.strip() if isinstance(raw_fingerprint, str) else ""
    if mode == "signed":
        if not fingerprint:
            raise NotesError(
                "missing --update-auth-key-fingerprint: required when "
                "--update-auth-mode is signed"
            )
        if not FINGERPRINT_RE.match(fingerprint):
            raise NotesError(
                f"invalid --update-auth-key-fingerprint '{raw_fingerprint}': "
                "expected 64 lowercase hex characters"
            )
        return mode, fingerprint
    if fingerprint:
        raise NotesError(
            "unexpected --update-auth-key-fingerprint: must be omitted when "
            "--update-auth-mode is unsigned"
        )
    return mode, None


def render_update_auth_notice(mode: str, fingerprint: str | None) -> str:
    if mode == "signed":
        if not fingerprint:
            raise NotesError(
                "missing --update-auth-key-fingerprint: required when "
                "--update-auth-mode is signed"
            )
        return UPDATE_AUTH_SIGNED_NOTICE_TEMPLATE.format(fingerprint=fingerprint)
    if mode == "unsigned":
        return UPDATE_AUTH_UNSIGNED_NOTICE
    raise NotesError(f"invalid --update-auth-mode '{mode}'")


def read_curated_notes(path: str, version: str) -> str:
    if not os.path.isfile(path):
        raise NotesError(f"release notes file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise NotesError(f"cannot read release notes {path}: {exc}") from exc
    if not content.strip():
        raise NotesError(f"release notes file is empty: {path}")
    heading = f"KeyKey for macOS v{version}"
    if heading not in content:
        raise NotesError(
            f"release notes {path} missing expected heading substring '{heading}'"
        )
    return content


def render_notes(
    curated: str,
    signing_mode: str,
    update_auth_mode: str,
    update_auth_fingerprint: str | None,
    owner: str,
    repo: str,
    tag: str,
    previous_tag: str | None,
) -> str:
    signing_notice = (
        SIGNED_NOTICE if signing_mode == "signed-notarized" else UNSIGNED_NOTICE
    )
    update_auth_notice = render_update_auth_notice(
        update_auth_mode, update_auth_fingerprint
    )
    body = curated
    if not body.endswith("\n"):
        body += "\n"
    rendered = signing_notice + "\n" + update_auth_notice + "\n" + body
    if previous_tag and "compare/" not in curated:
        footer = (
            f"**Full Changelog**: https://github.com/{owner}/{repo}/compare/"
            f"{previous_tag}...{tag}\n"
        )
        if not rendered.endswith("\n\n"):
            rendered += "\n"
        rendered += footer
    return rendered


def atomic_write(path: str, content: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(parent, exist_ok=True)
    except OSError as exc:
        raise NotesError(f"cannot create output directory {parent}: {exc}") from exc
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=parent,
            prefix=".render-notes-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    except OSError as exc:
        raise NotesError(f"cannot write rendered release notes {path}: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Render curated release notes with generated signing-status and "
            "update-authenticity notices."
        )
    )
    parser.add_argument(
        "--release-notes",
        default="ReleaseNotes.md",
        help="Path to curated ReleaseNotes.md (default: ReleaseNotes.md)",
    )
    parser.add_argument("--version", required=True, help="Release version, e.g. 1.2.3")
    parser.add_argument("--tag", required=True, help="Release tag, e.g. v1.2.3")
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--signing-mode",
        default=None,
        help="Build signing mode: unsigned-unnotarized or signed-notarized",
    )
    mode_group.add_argument(
        "--signing-mode-file",
        default=None,
        help="File containing the build signing mode (e.g. dist/SIGNING_MODE)",
    )
    parser.add_argument(
        "--update-auth-mode",
        required=True,
        help="Project update authenticity mode: signed or unsigned",
    )
    parser.add_argument(
        "--update-auth-key-fingerprint",
        default=None,
        help=(
            "Pinned project public key SHA-256 fingerprint (64 lowercase hex); "
            "required with --update-auth-mode signed"
        ),
    )
    parser.add_argument("--owner", required=True, help="GitHub owner/org")
    parser.add_argument("--repo", required=True, help="GitHub repository name")
    parser.add_argument(
        "--previous-tag",
        default=None,
        help="Optional previous tag for the comparison footer",
    )
    parser.add_argument("--output", required=True, help="Rendered notes output path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        version = validate_version(args.version)
        tag = validate_tag(args.tag, version)
        owner = validate_component("owner", args.owner)
        repo = validate_component("repo", args.repo)
        previous_tag = (
            validate_previous_tag(args.previous_tag) if args.previous_tag else None
        )
        signing_mode = resolve_signing_mode(args)
        update_auth_mode, update_auth_fingerprint = resolve_update_auth_mode(args)
        curated = read_curated_notes(args.release_notes, version)
        rendered = render_notes(
            curated,
            signing_mode,
            update_auth_mode,
            update_auth_fingerprint,
            owner,
            repo,
            tag,
            previous_tag,
        )
        atomic_write(args.output, rendered)
    except NotesError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[PASS] rendered release notes: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
