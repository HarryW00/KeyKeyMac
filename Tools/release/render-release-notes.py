#!/usr/bin/env python3
"""Render curated ReleaseNotes.md with a generated signing-status notice.

The curated ReleaseNotes.md content is always preserved verbatim; only a
generated bilingual signing-status notice is prepended, and an optional
automatic comparison footer is appended when the curated notes do not
already contain a GitHub compare link.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile

ALLOWED_SIGNING_MODES = ("unsigned-unnotarized", "signed-notarized")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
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
    owner: str,
    repo: str,
    tag: str,
    previous_tag: str | None,
) -> str:
    notice = SIGNED_NOTICE if signing_mode == "signed-notarized" else UNSIGNED_NOTICE
    body = curated
    if not body.endswith("\n"):
        body += "\n"
    rendered = notice + "\n" + body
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
        description="Render curated release notes with a generated signing-status notice."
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
        curated = read_curated_notes(args.release_notes, version)
        rendered = render_notes(curated, signing_mode, owner, repo, tag, previous_tag)
        atomic_write(args.output, rendered)
    except NotesError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[PASS] rendered release notes: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
