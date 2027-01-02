#!/usr/bin/env python3
"""Preflight check for GitHub build-provenance attestation support.

Determines repository visibility using an explicit `--visibility` flag, the
offline test override `KEYKEY_REPO_VISIBILITY`, or the GitHub API via the `gh`
CLI (`gh api repos/<owner>/<repo> --jq .private`), then reports whether
artifact attestations are supported for this repository/account.

Behavior:
  - Public repository: prints an `[OK]` line, writes `supported=true` to the
    GitHub output file when available, and exits 0.
  - Private/internal repository: prints a visible `[NOTICE]` explaining that
    build provenance attestation is unsupported on the current plan, that
    attestation is skipped, and that no provenance claim is published while
    checksums/signing/authenticity gates remain mandatory. Writes
    `supported=false` and exits 0.
  - Missing `gh`, missing authentication, timeouts, or API failures print a
    visible `[FAIL]` message to stderr and exit nonzero (fail closed).

Python 3 standard library only. Never prints tokens or secrets.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

GH_API_TIMEOUT_SECONDS = 30
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

UNSUPPORTED_NOTICE = (
    "[NOTICE] Build provenance attestation unsupported for private/internal repository "
    "on current plan; skipping attestation and publishing no provenance claim; "
    "checksums/signing/authenticity gates remain mandatory."
)


def validate_repository(value: str) -> bool:
    if not value or not REPOSITORY_RE.match(value):
        return False
    owner, repo = value.split("/", 1)
    if owner in (".", "..") or repo in (".", ".."):
        return False
    if ".." in owner or ".." in repo:
        return False
    if owner.startswith("-") or repo.startswith("-"):
        return False
    return True


def write_github_output(path: str | None, supported: bool) -> bool:
    if not path:
        return True
    value = "true" if supported else "false"
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"supported={value}\n")
    except OSError as exc:
        print(f"[FAIL] Cannot write GitHub output file '{path}': {exc}", file=sys.stderr)
        return False
    return True


def resolve_visibility(repository: str, explicit: str | None) -> str:
    if explicit is not None:
        return explicit
    env_visibility = os.environ.get("KEYKEY_REPO_VISIBILITY", "").strip()
    if env_visibility:
        if env_visibility not in ("public", "private"):
            raise ValueError(
                "Invalid KEYKEY_REPO_VISIBILITY value: expected public or private"
            )
        return env_visibility

    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{repository}", "--jq", ".private"],
            capture_output=True,
            text=True,
            timeout=GH_API_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("`gh` CLI not found; cannot determine repository visibility") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("timed out querying repository visibility via gh api") from exc
    except OSError as exc:
        raise RuntimeError(f"failed to run gh api: {exc}") from exc

    if result.returncode != 0:
        detail_lines = [line for line in (result.stderr or result.stdout or "").splitlines() if line.strip()]
        detail = detail_lines[-1].strip() if detail_lines else f"exit code {result.returncode}"
        raise RuntimeError(f"gh api failed: {detail}")

    value = result.stdout.strip().lower()
    if value == "false":
        return "public"
    if value == "true":
        return "private"
    raise RuntimeError(
        f"unexpected gh api visibility value: {result.stdout.strip()!r}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Report whether GitHub build-provenance attestation is supported."
    )
    parser.add_argument(
        "--repository",
        required=True,
        help="Repository in owner/repo form (e.g. example/KeyKeyMac).",
    )
    parser.add_argument(
        "--visibility",
        default=None,
        help="Explicit repository visibility override: public or private (offline use).",
    )
    parser.add_argument(
        "--github-output",
        default=None,
        help="GitHub output file path (defaults to the GITHUB_OUTPUT environment value).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    repository = args.repository.strip()
    if not validate_repository(repository):
        print(
            f"[FAIL] Invalid repository '{args.repository}': expected owner/repo",
            file=sys.stderr,
        )
        return 2

    if args.visibility is not None and args.visibility not in ("public", "private"):
        print(
            f"[FAIL] Invalid visibility '{args.visibility}': expected public or private",
            file=sys.stderr,
        )
        return 2

    try:
        visibility = resolve_visibility(repository, args.visibility)
    except (ValueError, RuntimeError) as exc:
        print(
            f"[FAIL] Unable to determine repository visibility for '{repository}': {exc}",
            file=sys.stderr,
        )
        return 1

    output_path = args.github_output if args.github_output is not None else os.environ.get("GITHUB_OUTPUT")

    if visibility == "public":
        print(f"[OK] Artifact attestation supported (public repository {repository})")
        if not write_github_output(output_path, True):
            return 1
        return 0

    print(UNSUPPORTED_NOTICE)
    if not write_github_output(output_path, False):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
