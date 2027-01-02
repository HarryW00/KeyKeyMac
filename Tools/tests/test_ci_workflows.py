#!/usr/bin/env python3
"""Static and fixture checks for GitHub Actions CI supply-chain hardening.

Covers action pinning (+ Tools/ci-actions.conf), pinned Rust toolchains/targets
and runner labels (+ Tools/ci-toolchains.env), least-privilege permissions,
signing-secret isolation, `persist-credentials: false`, `if: always()` cleanup,
fork build/attest/publish job split, untrusted workflow-input interpolation,
build-provenance attestation configuration, capability preflight fixtures,
supply-chain documentation tokens/links, and fixture-runner wiring.

Python 3 standard library only; runs fully offline without secrets or network.
"""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

WORKFLOW_DIR = ".github/workflows"
GENERIC_RELEASE_WF = f"{WORKFLOW_DIR}/ci-release.yml"
FORK_RELEASE_WF = f"{WORKFLOW_DIR}/ci-release-" + "fork.yml"
SANITIZERS_WF = f"{WORKFLOW_DIR}/ci-sanitizers.yml"
GUARD_WF = f"{WORKFLOW_DIR}/upstream-core-guard.yml"
EXPECTED_WORKFLOW_FILES = (
    GENERIC_RELEASE_WF,
    FORK_RELEASE_WF,
    SANITIZERS_WF,
    GUARD_WF,
)
ACTIONS_CONF_REL = "Tools/ci-actions.conf"
TOOLCHAINS_ENV_REL = "Tools/ci-toolchains.env"
ATTEST_SCRIPT_REL = "Tools/ci-attestation-support.py"
FIXTURE_RUNNER_REL = "Tools/run-fixture-tests.sh"
SANITIZER_SCRIPT_REL = "Tools/run-sanitizer-tests.sh"
SUPPLY_CHAIN_DOC_REL = "docs/SUPPLY_CHAIN.md"
RELEASE_PROCEDURE_DOC_REL = "docs/RELEASE_PROCEDURE.md"
SYSTEM_KNOWLEDGE_DOC_REL = "docs/SYSTEM_KNOWLEDGE.md"
LINK_DOC_FILES = ("README.md", "README.en.md", "CONTRIBUTING.md", "CONTRIBUTING.en.md")
PROCEDURE_LINK_DOC_FILES = (*LINK_DOC_FILES, SYSTEM_KNOWLEDGE_DOC_REL)
DOC_COMMAND_FILES = (*LINK_DOC_FILES, RELEASE_PROCEDURE_DOC_REL)
REQUIRED_DOC_COMMANDS = (
    "bash Tools/run-fixture-tests.sh",
    "python3 Tools/verify-sync-guards.py --repo-root .",
    "python3 Tools/check-ffi-contract.py --repo-root .",
    "python3 Tools/test-inventory.py --check-docs",
    "python3 Tools/test-surface-inventory.py --repo-root .",
)
CI_DOC_COMMAND_PARITY = (
    (GENERIC_RELEASE_WF, "bash Tools/run-fixture-tests.sh"),
    (FORK_RELEASE_WF, "bash Tools/run-fixture-tests.sh"),
    (GENERIC_RELEASE_WF, "./Tools/run-sanitizer-tests.sh asan"),
    (SANITIZERS_WF, "./Tools/run-sanitizer-tests.sh tsan"),
    (SANITIZERS_WF, "./Tools/run-sanitizer-tests.sh swift"),
    (GENERIC_RELEASE_WF, "python3 Tools/audit-privacy-license.py --repo-root . --source-only"),
    (GENERIC_RELEASE_WF, "python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode"),
    (GENERIC_RELEASE_WF, "python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only"),
    (GENERIC_RELEASE_WF, "./Tools/build-macos.sh --package"),
    (FORK_RELEASE_WF, "./Tools/build-macos.sh --package"),
    (GENERIC_RELEASE_WF, "bash Tools/release/verify-release-assets.sh"),
    (FORK_RELEASE_WF, "bash Tools/release/verify-release-assets.sh"),
    (GENERIC_RELEASE_WF, "python3 Tools/release/render-release-notes.py"),
    (FORK_RELEASE_WF, "python3 Tools/release/render-release-notes.py"),
)

ALLOWED_RUNNER_LABELS = {"macos-15", "ubuntu-latest"}
FORK_SECRET_COUNT = 7
GITHUB_TOKEN_SECRET = "GITHUB_TOKEN"
ATTEST_ACTION = "actions/attest-build-provenance"
ATTEST_JOB_PERMISSIONS = {
    "contents": "read",
    "id-token": "write",
    "attestations": "write",
}
PUBLISH_JOB_PERMISSIONS = {"contents": "write"}
COMMENT_JOB_PERMISSIONS = {"pull-requests": "write"}
ATTEST_SUBJECT_PATH = "dist/attest-subjects/*"

MIRROR_FILES = (
    GENERIC_RELEASE_WF,
    FORK_RELEASE_WF,
    SANITIZERS_WF,
    GUARD_WF,
    ACTIONS_CONF_REL,
    TOOLCHAINS_ENV_REL,
    ATTEST_SCRIPT_REL,
    FIXTURE_RUNNER_REL,
    SANITIZER_SCRIPT_REL,
    SUPPLY_CHAIN_DOC_REL,
    RELEASE_PROCEDURE_DOC_REL,
    SYSTEM_KNOWLEDGE_DOC_REL,
    *LINK_DOC_FILES,
)


# ---------------------------------------------------------------------------
# Minimal YAML-subset parsing for workflow files (stdlib only)
# ---------------------------------------------------------------------------


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _strip_scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _parse_flow_map(value: str) -> dict[str, str]:
    inner = value.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1]
    result: dict[str, str] = {}
    if not inner.strip():
        return result
    for part in inner.split(","):
        if ":" not in part:
            continue
        key, val = part.split(":", 1)
        result[_strip_scalar(key)] = _strip_scalar(val)
    return result


def _parse_list_value(value: str) -> list[str]:
    inner = value.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    items: list[str] = []
    if not inner.strip():
        return items
    if "," in inner:
        items = [_strip_scalar(p) for p in inner.split(",") if p.strip()]
    else:
        items = [_strip_scalar(inner)]
    return items


def _split_uses(rest: str) -> tuple[str, str]:
    raw = rest.strip()
    match = re.match(r"^([^\s#]+)(?:\s+#\s*(.*))?$", raw)
    if not match:
        return raw, ""
    return match.group(1), (match.group(2) or "").strip()


def _collect_entries(
    lines: list[str], start: int, end: int, required_indent: int
) -> list[tuple[int, str, str]]:
    entries: list[tuple[int, str, str]] = []
    for idx in range(start, min(end, len(lines))):
        line = lines[idx]
        match = re.match(r"^(\s+)([A-Za-z0-9_-]+):(.*)$", line)
        if match and len(match.group(1)) == required_indent:
            entries.append(
                (idx, match.group(2), _strip_scalar(match.group(3).strip()))
            )
    return entries


def _parse_triggers(
    lines: list[str], idx: int, next_idx: int, rest: str
) -> set[str]:
    if rest:
        if rest.startswith("[") or "," in rest:
            return set(_parse_list_value(rest))
        return {_strip_scalar(rest)}
    triggers: set[str] = set()
    for ln in range(idx + 1, next_idx):
        line = lines[ln]
        if _indent(line) == 2:
            match = re.match(r"^  ([A-Za-z0-9_-]+):", line)
            if match:
                triggers.add(match.group(1))
    return triggers


def _parse_steps(
    block: list[str], job_start: int, start: int, end: int
) -> list[dict]:
    steps: list[dict] = []
    i = start
    while i < end:
        line = block[i]
        if _indent(line) == 6 and line.lstrip().startswith("- "):
            j = i + 1
            while j < end:
                nxt = block[j]
                if not nxt.strip():
                    j += 1
                    continue
                ind = _indent(nxt)
                if ind == 6 and nxt.lstrip().startswith("- "):
                    break
                if ind <= 4:
                    break
                j += 1
            steps.append(_parse_step(block, job_start, i, j))
            i = j
        else:
            i += 1
    return steps


def _parse_step(block: list[str], job_start: int, start: int, end: int) -> dict:
    raw_lines = block[start:end]
    norm = list(raw_lines)
    prefix = "      - "
    first = norm[0]
    if first.startswith(prefix):
        norm[0] = "        " + first[len(prefix) :]
    else:
        stripped = first.lstrip()
        if stripped.startswith("- "):
            norm[0] = "        " + stripped[2:]
    lines_offset = job_start + start
    step: dict = {
        "name": "",
        "id": "",
        "uses": "",
        "uses_raw": "",
        "uses_comment": "",
        "uses_lineno": None,
        "if": "",
        "run": "",
        "env": {},
        "env_lines": [],
        "with": {},
        "raw": "\n".join(raw_lines),
        "continue_on_error": None,
        "start": lines_offset,
        "end": lines_offset + len(raw_lines),
    }
    direct: list[tuple[int, str, str]] = []
    for idx, line in enumerate(norm):
        if _indent(line) == 8:
            match = re.match(r"^        ([A-Za-z0-9_-]+):(.*)$", line)
            if match:
                direct.append((idx, match.group(1), match.group(2).strip()))
    for pos, (idx, key, rest) in enumerate(direct):
        next_idx = direct[pos + 1][0] if pos + 1 < len(direct) else len(norm)
        abs_line = lines_offset + idx
        region = norm[idx + 1 : next_idx]
        if key == "name":
            step["name"] = _strip_scalar(rest)
        elif key == "id":
            step["id"] = _strip_scalar(rest)
        elif key == "if":
            step["if"] = _strip_scalar(rest)
        elif key == "continue-on-error":
            step["continue_on_error"] = _strip_scalar(rest)
        elif key == "uses":
            step["uses_raw"] = rest
            step["uses_lineno"] = abs_line
            ref, comment = _split_uses(rest)
            step["uses"] = ref
            step["uses_comment"] = comment
        elif key == "run":
            if rest.startswith("|") or rest.startswith(">"):
                step["run"] = textwrap.dedent("\n".join(region)).strip("\n")
            else:
                step["run"] = _strip_scalar(rest)
        elif key == "env":
            entries = _collect_entries(norm, idx + 1, next_idx, 10)
            step["env"] = {k: v for _, k, v in entries}
            step["env_lines"] = [
                (lines_offset + ln, k, v) for ln, k, v in entries
            ]
        elif key == "with":
            entries = _collect_entries(norm, idx + 1, next_idx, 10)
            step["with"] = {k: v for _, k, v in entries}
    return step


def _parse_job(name: str, lines: list[str], start: int, end: int) -> dict:
    block = lines[start:end]
    job: dict = {
        "name": name,
        "start": start,
        "end": end,
        "raw": "\n".join(block),
        "runs_on": None,
        "timeout_minutes": None,
        "needs": [],
        "if": "",
        "permissions": None,
        "env": {},
        "env_lines": [],
        "steps": [],
    }
    direct: list[tuple[int, str, str]] = []
    for idx, line in enumerate(block):
        if _indent(line) == 4:
            match = re.match(r"^    ([A-Za-z0-9_-]+):(.*)$", line)
            if match:
                direct.append((idx, match.group(1), match.group(2).strip()))
    for pos, (idx, key, rest) in enumerate(direct):
        next_idx = direct[pos + 1][0] if pos + 1 < len(direct) else len(block)
        if key == "steps":
            job["steps"] = _parse_steps(block, start, idx + 1, next_idx)
        elif key == "permissions":
            if rest.startswith("{"):
                job["permissions"] = _parse_flow_map(rest)
            elif rest:
                job["permissions"] = {"__scalar__": rest}
            else:
                entries = _collect_entries(block, idx + 1, next_idx, 6)
                job["permissions"] = {k: v for _, k, v in entries}
        elif key == "env":
            entries = _collect_entries(block, idx + 1, next_idx, 6)
            job["env"] = {k: v for _, k, v in entries}
            job["env_lines"] = [(start + ln, k, v) for ln, k, v in entries]
        elif key == "needs":
            if rest:
                job["needs"] = _parse_list_value(rest)
            else:
                vals = []
                for ln in range(idx + 1, next_idx):
                    match = re.match(r"^\s+-\s*(.+)$", block[ln])
                    if match:
                        vals.append(_strip_scalar(match.group(1)))
                job["needs"] = vals
        elif key == "runs-on":
            job["runs_on"] = _strip_scalar(rest)
        elif key == "timeout-minutes":
            job["timeout_minutes"] = _strip_scalar(rest)
        elif key == "if":
            job["if"] = _strip_scalar(rest)
    return job


def parse_workflow(text: str, rel: str = "") -> dict:
    lines = text.splitlines()
    wf: dict = {
        "rel": rel,
        "text": text,
        "lines": lines,
        "triggers": set(),
        "top_permissions": None,
        "workflow_env": {},
        "jobs": {},
    }
    top_keys: list[tuple[int, str, str]] = []
    for idx, line in enumerate(lines):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if _indent(line) == 0:
            match = re.match(r"^([A-Za-z0-9_-]+):(.*)$", line)
            if match:
                top_keys.append((idx, match.group(1), match.group(2).strip()))
    for pos, (idx, key, rest) in enumerate(top_keys):
        next_idx = top_keys[pos + 1][0] if pos + 1 < len(top_keys) else len(lines)
        if key == "on":
            wf["triggers"] = _parse_triggers(lines, idx, next_idx, rest)
        elif key == "permissions":
            if rest.startswith("{"):
                wf["top_permissions"] = _parse_flow_map(rest)
            elif rest:
                wf["top_permissions"] = {"__scalar__": rest}
            else:
                entries = _collect_entries(lines, idx + 1, next_idx, 2)
                wf["top_permissions"] = {k: v for _, k, v in entries}
        elif key == "env":
            entries = _collect_entries(lines, idx + 1, next_idx, 2)
            wf["workflow_env"] = {k: v for _, k, v in entries}
        elif key == "jobs":
            headers: list[tuple[int, str]] = []
            for ln in range(idx + 1, next_idx):
                line = lines[ln]
                if _indent(line) == 2:
                    match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
                    if match:
                        headers.append((ln, match.group(1)))
            for hpos, (hln, name) in enumerate(headers):
                block_end = (
                    headers[hpos + 1][0]
                    if hpos + 1 < len(headers)
                    else next_idx
                )
                wf["jobs"][name] = _parse_job(name, lines, hln + 1, block_end)
    return wf


def _job_at(wf: dict, lineno: int) -> dict | None:
    for job in wf["jobs"].values():
        if job["start"] <= lineno < job["end"]:
            return job
    return None


def _step_at(job: dict | None, lineno: int) -> dict | None:
    if not job:
        return None
    for step in job["steps"]:
        if step["start"] <= lineno < step["end"]:
            return step
    return None


# ---------------------------------------------------------------------------
# Evaluation view
# ---------------------------------------------------------------------------


class RepoView:
    def __init__(self, root: Path):
        self.root = root
        self.failures: list[str] = []
        self.workflows: dict[str, dict] = {}
        self.workflow_files: list[str] = []

    def fail(self, rel: str, message: str) -> None:
        self.failures.append(f"{rel}: {message}")

    def read(self, rel: str) -> str:
        path = self.root / rel
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            self.fail(rel, f"missing or unreadable file ({exc})")
            return ""


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------


def _fork_tokens() -> tuple[str, ...]:
    pairs = (
        ("Harry", "W00"),
        ("ci-release-", "fork"),
        ("KEYKEY_", "FORK_RELEASE"),
        ("APPLE_DEV_ID_APP_CERT_P12_", "BASE64"),
        ("APPLE_DEV_ID_APP_CERT_", "PASSWORD"),
        ("APPLE_DEV_ID_INSTALLER_CERT_P12_", "BASE64"),
        ("APPLE_DEV_ID_INSTALLER_CERT_", "PASSWORD"),
        ("APPLE_NOTARY_APPLE_", "ID"),
        ("APPLE_NOTARY_TEAM_", "ID"),
        ("APPLE_NOTARY_", "PASSWORD"),
    )
    return tuple("".join(parts) for parts in pairs)


def _load_actions_conf(view: RepoView) -> dict[str, dict]:
    text = view.read(ACTIONS_CONF_REL)
    pins: dict[str, dict] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(
            r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@([^\s#]+)(?:\s+#\s*(.+))?$",
            line,
        )
        if not match:
            view.fail(
                ACTIONS_CONF_REL,
                f"line {lineno}: malformed pin entry {line!r} (expected owner/repo@40hex # version)",
            )
            continue
        action, ref, version = match.group(1), match.group(2), (match.group(3) or "").strip()
        if not re.fullmatch(r"[0-9a-f]{40}", ref):
            view.fail(
                ACTIONS_CONF_REL,
                f"line {lineno}: action '{action}' pin '{ref}' is not a full 40-hex lowercase commit SHA",
            )
        if not version:
            view.fail(
                ACTIONS_CONF_REL,
                f"line {lineno}: action '{action}' pin is missing a version comment",
            )
        if action in pins:
            view.fail(
                ACTIONS_CONF_REL,
                f"line {lineno}: duplicate pin entry for action '{action}'",
            )
        pins[action] = {"sha": ref, "version": version, "line": lineno}
    if not pins:
        view.fail(ACTIONS_CONF_REL, "pin table is empty")
    return pins


def check_pins(view: RepoView, pins: dict[str, dict]) -> None:
    used: set[str] = set()
    for rel, wf in view.workflows.items():
        for job in wf["jobs"].values():
            for step in job["steps"]:
                ref_value = step["uses"]
                if not ref_value:
                    continue
                if ref_value.startswith("./"):
                    continue
                where = (
                    f"job '{job['name']}' step "
                    f"'{step['name'] or step['id'] or ref_value}'"
                )
                match = re.match(r"^([^@]+)@(.+)$", ref_value)
                if not match:
                    view.fail(
                        rel,
                        f"{where}: uses '{ref_value}' is not pinned to action@40-hex-sha",
                    )
                    continue
                action_path, sha = match.group(1), match.group(2)
                parts = action_path.split("/")
                action = "/".join(parts[:2]) if len(parts) >= 2 else action_path
                if action in pins:
                    used.add(action)
                if not re.fullmatch(r"[0-9a-f]{40}", sha):
                    view.fail(
                        rel,
                        f"{where}: action '{action}' uses mutable or short ref "
                        f"'@{sha}' (must be a full 40-hex lowercase commit SHA)",
                    )
                if not step["uses_comment"]:
                    view.fail(
                        rel,
                        f"{where}: action '{action}' pin is missing the explanatory "
                        f"version comment '# vX.Y.Z'",
                    )
                if action not in pins:
                    view.fail(
                        rel,
                        f"{where}: action '{action}' is not listed in {ACTIONS_CONF_REL}",
                    )
                    continue
                pin = pins[action]
                if sha != pin["sha"]:
                    view.fail(
                        rel,
                        f"{where}: action '{action}' SHA '{sha}' does not match "
                        f"{ACTIONS_CONF_REL} pin '{pin['sha']}'",
                    )
                if step["uses_comment"] and step["uses_comment"] != pin["version"]:
                    view.fail(
                        rel,
                        f"{where}: action '{action}' version comment "
                        f"'{step['uses_comment']}' does not match "
                        f"{ACTIONS_CONF_REL} version '{pin['version']}'",
                    )
    for action, pin in pins.items():
        if action not in used:
            view.fail(
                ACTIONS_CONF_REL,
                f"line {pin['line']}: unused action pin '{action}' (not used by any workflow)",
            )


def check_toolchains(view: RepoView) -> None:
    text = view.read(TOOLCHAINS_ENV_REL)
    values: dict[str, str] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r'^([A-Z0-9_]+)="([^"]*)"$', line)
        if not match:
            view.fail(
                TOOLCHAINS_ENV_REL,
                f"line {lineno}: malformed toolchain env entry {line!r}",
            )
            continue
        values[match.group(1)] = match.group(2)

    required = {
        "RUST_NIGHTLY": "nightly-2026-12-30",
        "RUST_NIGHTLY_VERIFIED_VERSION": "1.103.0-nightly",
        "RUST_STABLE": "1.98.1",
        "RUST_STABLE_TARGETS": "aarch64-apple-darwin,x86_64-apple-darwin",
        "SANITIZER_RUNNER_LABEL": "macos-15",
    }
    for key, expected in required.items():
        actual = values.get(key)
        if actual != expected:
            view.fail(
                TOOLCHAINS_ENV_REL,
                f"expected {key}=\"{expected}\" (got {actual!r})",
            )

    stable = required["RUST_STABLE"]
    stable_targets = required["RUST_STABLE_TARGETS"]
    for rel, wf in view.workflows.items():
        for job in wf["jobs"].values():
            for step in job["steps"]:
                if not step["uses"].startswith("dtolnay/rust-toolchain@"):
                    continue
                where = f"job '{job['name']}' step '{step['name']}'"
                toolchain = step["with"].get("toolchain", "").strip()
                targets = step["with"].get("targets", "").strip()
                if not toolchain:
                    view.fail(
                        rel,
                        f"{where}: dtolnay/rust-toolchain must pass an explicit pinned "
                        f"toolchain: {stable} input",
                    )
                elif toolchain != stable and toolchain != "${{ env.RUST_STABLE }}":
                    view.fail(
                        rel,
                        f"{where}: dtolnay/rust-toolchain toolchain '{toolchain}' is not "
                        f"the pinned RUST_STABLE '{stable}'",
                    )
                if targets != stable_targets:
                    view.fail(
                        rel,
                        f"{where}: dtolnay/rust-toolchain targets '{targets}' do not "
                        f"match RUST_STABLE_TARGETS '{stable_targets}'",
                    )

    for rel, wf in view.workflows.items():
        for job in wf["jobs"].values():
            label = job["runs_on"]
            if not label:
                view.fail(rel, f"job '{job['name']}': missing runs-on runner label")
                continue
            if "macos-latest" in label or (
                label.startswith("macos") and label.endswith("-latest")
            ):
                view.fail(
                    rel,
                    f"job '{job['name']}': forbidden floating runner label '{label}' "
                    f"(use macos-15)",
                )
            elif label not in ALLOWED_RUNNER_LABELS:
                view.fail(
                    rel,
                    f"job '{job['name']}': unsupported runner label '{label}' "
                    f"(allowed: macos-15, ubuntu-latest)",
                )
        if "macos-latest" in wf["text"]:
            # Already reported via runs-on when present; also catch stray mentions.
            if not any(
                "macos-latest" in (j["runs_on"] or "")
                for j in wf["jobs"].values()
            ):
                view.fail(rel, "forbidden runner label 'macos-latest' appears in workflow")


def _job_kind(rel: str, name: str) -> str:
    low = name.lower()
    if "publish" in low or "release" in low:
        return "publish"
    if "attest" in low:
        return "attest"
    if "notice" in low or "comment" in low or rel == GUARD_WF:
        return "comment"
    return "read"


def check_permissions_and_secrets(view: RepoView) -> None:
    for rel, wf in view.workflows.items():
        top = wf["top_permissions"]
        if top is None:
            view.fail(rel, "missing top-level 'permissions: contents: read'")
        elif top != {"contents": "read"}:
            view.fail(
                rel,
                f"top-level permissions must be exactly contents: read (got {top})",
            )

        for job in wf["jobs"].values():
            kind = _job_kind(rel, job["name"])
            perms = job["permissions"]
            if kind == "publish":
                if perms != PUBLISH_JOB_PERMISSIONS:
                    view.fail(
                        rel,
                        f"job '{job['name']}': publish job permissions must be exactly "
                        f"contents: write only (got {perms})",
                    )
            elif kind == "attest":
                if perms != ATTEST_JOB_PERMISSIONS:
                    view.fail(
                        rel,
                        f"job '{job['name']}': attestation job permissions must be exactly "
                        f"contents: read, id-token: write, attestations: write (got {perms})",
                    )
            elif kind == "comment":
                if perms != COMMENT_JOB_PERMISSIONS:
                    view.fail(
                        rel,
                        f"job '{job['name']}': comment/notice job permissions must be "
                        f"exactly pull-requests: write only (got {perms})",
                    )
            else:
                if perms is None or perms == {} or perms == {"contents": "read"}:
                    pass
                else:
                    view.fail(
                        rel,
                        f"job '{job['name']}': read-only job must not request extra "
                        f"permissions (contents: read only; got {perms})",
                    )

            if job["timeout_minutes"] is None:
                view.fail(rel, f"job '{job['name']}': missing timeout-minutes")
            elif not re.fullmatch(r"[0-9]+", str(job["timeout_minutes"])):
                view.fail(
                    rel,
                    f"job '{job['name']}': invalid timeout-minutes "
                    f"'{job['timeout_minutes']}'",
                )

            for step in job["steps"]:
                action = step["uses"].split("@", 1)[0] if step["uses"] else ""
                if action == "actions/checkout":
                    persist = step["with"].get("persist-credentials", "").strip().lower()
                    if persist != "false":
                        view.fail(
                            rel,
                            f"job '{job['name']}' step "
                            f"'{step['name'] or step['id']}': checkout must set "
                            f"persist-credentials: false",
                        )

            if "continue-on-error" in job["raw"]:
                view.fail(
                    rel,
                    f"job '{job['name']}': forbidden 'continue-on-error'",
                )
            if "--generate-notes" in job["raw"]:
                view.fail(
                    rel,
                    f"job '{job['name']}': forbidden '--generate-notes'",
                )

            for step in job["steps"]:
                if step["uses"] and step["uses"].startswith("actions/attest"):
                    pass
                run_text = step["run"]
                for match in re.finditer(
                    r"\$\{\{\s*(?:inputs|github)\.[^}]*\}\}", run_text
                ):
                    view.fail(
                        rel,
                        f"job '{job['name']}' step '{step['name'] or step['id']}': "
                        f"untrusted '{match.group(0)}' interpolation directly inside "
                        f"a run block (pass through env: and quote)",
                    )

        # Workflow-level secret references.
        lines = wf["lines"]
        secret_pattern = re.compile(r"secrets\.([A-Za-z0-9_]+)")
        for lineno, line in enumerate(lines):
            for match in secret_pattern.finditer(line):
                secret = match.group(1)
                job = _job_at(wf, lineno)
                step = _step_at(job, lineno)
                job_name = job["name"] if job else "<workflow>"
                if rel == FORK_RELEASE_WF:
                    if secret == GITHUB_TOKEN_SECRET:
                        continue
                    allowed_step = (
                        job is not None
                        and job["name"] == "build"
                        and step is not None
                        and step["id"] == "signing"
                    )
                    in_step_env = bool(
                        step
                        and any(abs_ln == lineno for abs_ln, _, _ in step["env_lines"])
                    )
                    if not (allowed_step and in_step_env):
                        location = (
                            "job-level or workflow-level env"
                            if step is None
                            else f"step '{step['name'] or step['id']}'"
                        )
                        view.fail(
                            rel,
                            f"job '{job_name}': secret '{secret}' referenced outside "
                            f"the dedicated keychain-preparation step env ({location}, "
                            f"line {lineno + 1})",
                        )
                    if not re.fullmatch(r"APPLE_[A-Z0-9_]+", secret):
                        view.fail(
                            rel,
                            f"job '{job_name}': unexpected non-Apple secret '{secret}' "
                            f"referenced in fork release workflow",
                        )
                else:
                    if secret != GITHUB_TOKEN_SECRET:
                        view.fail(
                            rel,
                            f"job '{job_name}': secret '{secret}' referenced in "
                            f"upstream-ready workflow (only {GITHUB_TOKEN_SECRET} is allowed)",
                        )

        if rel == FORK_RELEASE_WF:
            build_job = wf["jobs"].get("build")
            if build_job:
                signing_steps = [
                    step for step in build_job["steps"] if step["id"] == "signing"
                ]
                if not signing_steps:
                    view.fail(
                        rel,
                        "job 'build': missing dedicated keychain-preparation step with id: signing",
                    )
                else:
                    signing = signing_steps[0]
                    secret_names = set()
                    for value in signing["env"].values():
                        for match in secret_pattern.finditer(value):
                            secret_names.add(match.group(1))
                    if len(secret_names) != FORK_SECRET_COUNT:
                        view.fail(
                            rel,
                            f"job 'build' step 'signing': dedicated keychain step must "
                            f"map exactly {FORK_SECRET_COUNT} Apple secrets "
                            f"(found {len(secret_names)})",
                        )
                    for secret in sorted(secret_names):
                        if not re.fullmatch(r"APPLE_[A-Z0-9_]+", secret):
                            view.fail(
                                rel,
                                f"job 'build' step 'signing': unexpected secret "
                                f"'{secret}' in keychain step env",
                            )

        # Fork keychain cleanup requirement.
        if rel == FORK_RELEASE_WF:
            build_job = wf["jobs"].get("build")
            if build_job:
                cleanup = [
                    step
                    for step in build_job["steps"]
                    if step["if"].replace(" ", "") == "always()"
                    and "security delete-keychain" in step["run"]
                ]
                if not cleanup:
                    view.fail(
                        rel,
                        "job 'build': missing if: always() cleanup step that runs "
                        "'security delete-keychain'",
                    )
                else:
                    cleanup_run = cleanup[0]["run"]
                    if "rm -f" not in cleanup_run or ".p12" not in cleanup_run:
                        view.fail(
                            rel,
                            "job 'build': if: always() cleanup step must also remove "
                            "temporary certificate (p12) files",
                        )
            if re.search(r"(?m)^\s*set\s+-x\b", wf["text"]):
                view.fail(rel, "forbidden shell tracing 'set -x' in workflow (may leak secrets)")

        # Fork job split and isolation.
        if rel == FORK_RELEASE_WF:
            jobs = wf["jobs"]
            for required_job in ("build", "attest", "publish"):
                if required_job not in jobs:
                    view.fail(
                        rel,
                        f"missing required split job '{required_job}' "
                        f"(build/attest/publish)",
                    )
            if "pull_request" in wf["triggers"] or "pull_request_target" in wf["triggers"]:
                view.fail(
                    rel,
                    "fork release workflow must not be triggered by pull requests",
                )
            if all(name in jobs for name in ("build", "attest", "publish")):
                build_job = jobs["build"]
                attest_job = jobs["attest"]
                publish_job = jobs["publish"]
                if "build" not in attest_job["needs"]:
                    view.fail(
                        rel,
                        "job 'attest': must declare needs: build",
                    )
                for dep in ("build", "attest"):
                    if dep not in publish_job["needs"]:
                        view.fail(
                            rel,
                            f"job 'publish': must declare needs including '{dep}'",
                        )
                if "gh release" in build_job["raw"]:
                    view.fail(
                        rel,
                        "job 'build': build/test job must not publish releases (gh release)",
                    )
                if build_job["permissions"] and build_job["permissions"].get("contents") == "write":
                    view.fail(
                        rel,
                        "job 'build': build/test job must not have contents: write",
                    )


def check_provenance(view: RepoView, pins: dict[str, dict]) -> None:
    script_text = view.read(ATTEST_SCRIPT_REL)
    if script_text:
        for needle in [
            "[OK] Artifact attestation supported",
            "[NOTICE] Build provenance attestation unsupported",
            "no provenance claim",
            "checksums/signing/authenticity gates remain mandatory",
            "--visibility",
            "KEYKEY_REPO_VISIBILITY",
            "repos/",
            "supported=",
        ]:
            if needle not in script_text:
                view.fail(
                    ATTEST_SCRIPT_REL,
                    f"missing capability-script token {needle!r}",
                )

    for rel, attest_job_name, publish_job_name, expected_needs in (
        (
            GENERIC_RELEASE_WF,
            "attest-provenance",
            "publish-release",
            {
                "build-and-test",
                "asan-c-abi",
                "privacy-license-audit",
                "attest-provenance",
            },
        ),
        (
            FORK_RELEASE_WF,
            "attest",
            "publish",
            {"build", "attest"},
        ),
    ):
        if rel not in view.workflows:
            view.fail(rel, "missing required release workflow file")
            continue
        wf = view.workflows[rel]
        jobs = wf["jobs"]
        attest_job = jobs.get(attest_job_name)
        if not attest_job:
            view.fail(
                rel,
                f"missing required build-provenance attestation job '{attest_job_name}'",
            )
            continue
        if attest_job["permissions"] != ATTEST_JOB_PERMISSIONS:
            view.fail(
                rel,
                f"job '{attest_job_name}': attestation job permissions must be exactly "
                f"contents: read, id-token: write, attestations: write",
            )
        if rel == GENERIC_RELEASE_WF:
            condition = attest_job["if"]
            if (
                not condition
                or "refs/tags/v" not in condition
                or "vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW" not in condition
                or "pull_request" in condition
            ):
                view.fail(
                    rel,
                    f"job '{attest_job_name}': attestation job must be gated to trusted "
                    f"tag release contexts with an if: condition",
                )
            missing_needs = {"build-and-test", "asan-c-abi", "privacy-license-audit"} - set(
                attest_job["needs"]
            )
            if missing_needs:
                view.fail(
                    rel,
                    f"job '{attest_job_name}': attestation job must need "
                    f"{sorted(missing_needs)}",
                )
        else:
            if "pull_request" in wf["triggers"] or "pull_request_target" in wf["triggers"]:
                view.fail(
                    rel,
                    "attestation must never run on pull_request triggers",
                )

        steps = attest_job["steps"]
        capability_steps = [
            step
            for step in steps
            if "Tools/ci-attestation-support.py" in step["run"]
        ]
        if not capability_steps:
            view.fail(
                rel,
                f"job '{attest_job_name}': missing capability preflight step running "
                f"Tools/ci-attestation-support.py",
            )
        else:
            cap = capability_steps[0]
            where = f"job '{attest_job_name}' step '{cap['name'] or cap['id']}'"
            if cap["id"] != "capability":
                view.fail(
                    rel,
                    f"{where}: capability preflight step must set id: capability",
                )
            if "--repository" not in cap["run"]:
                view.fail(
                    rel,
                    f"{where}: capability preflight must pass --repository",
                )
            if not any(
                key in cap["env"] for key in ("GH_TOKEN", "GITHUB_TOKEN")
            ):
                view.fail(
                    rel,
                    f"{where}: capability preflight step must pass GH_TOKEN via env",
                )

        attest_steps = [
            step
            for step in steps
            if step["uses"].startswith(ATTEST_ACTION + "@")
        ]
        if not attest_steps:
            view.fail(
                rel,
                f"job '{attest_job_name}': missing pinned {ATTEST_ACTION} step",
            )
        else:
            attest_step = attest_steps[0]
            where = (
                f"job '{attest_job_name}' step "
                f"'{attest_step['name'] or attest_step['id']}'"
            )
            pin = pins.get(ATTEST_ACTION)
            if pin:
                sha = attest_step["uses"].split("@", 1)[1]
                if sha != pin["sha"]:
                    view.fail(
                        rel,
                        f"{where}: {ATTEST_ACTION} SHA does not match "
                        f"{ACTIONS_CONF_REL}",
                    )
                if attest_step["uses_comment"] != pin["version"]:
                    view.fail(
                        rel,
                        f"{where}: {ATTEST_ACTION} version comment must be "
                        f"'{pin['version']}'",
                    )
            if "steps.capability.outputs.supported == 'true'" not in attest_step["if"]:
                view.fail(
                    rel,
                    f"{where}: attestation step must be conditional on "
                    f"steps.capability.outputs.supported == 'true'",
                )
            if attest_step["continue_on_error"] not in (None, "false"):
                view.fail(
                    rel,
                    f"{where}: attestation step must fail closed (no continue-on-error)",
                )
            subject = attest_step["with"].get("subject-path", "").strip()
            if subject != ATTEST_SUBJECT_PATH:
                view.fail(
                    rel,
                    f"{where}: subject-path must be '{ATTEST_SUBJECT_PATH}' "
                    f"(final release artifacts only; got {subject!r})",
                )

        stage_steps = [
            step
            for step in steps
            if "attest-subjects" in step["run"] and "mkdir" in step["run"]
        ]
        if not stage_steps:
            view.fail(
                rel,
                f"job '{attest_job_name}': missing subject staging step for final "
                f"release artifacts",
            )
        else:
            stage = stage_steps[0]
            where = f"job '{attest_job_name}' step '{stage['name'] or stage['id']}'"
            stage_run = stage["run"]
            for needed in [
                "dist/KeyKeyMac-*.pkg",
                "dist/KeyKeyMac-*-Universal.dmg",
                "dist/SHA256SUMS.txt",
                "dist/KeyKeyMac-UpdateAuth.json",
                "if [ -f dist/KeyKeyMac-UpdateAuth.json ]",
            ]:
                if needed not in stage_run:
                    view.fail(
                        rel,
                        f"{where}: subject staging missing {needed!r}",
                    )
            for forbidden in [
                ".p12",
                "keychain",
                "build/",
                "RUNNER_TEMP",
                "secrets.",
                "private key",
                "logs/",
                "staging/",
            ]:
                if forbidden in stage_run:
                    view.fail(
                        rel,
                        f"{where}: forbidden non-final artifact subject pattern "
                        f"{forbidden!r}",
                    )

        publish_job = jobs.get(publish_job_name)
        if not publish_job:
            view.fail(rel, f"missing required publish job '{publish_job_name}'")
            continue
        missing_publish_needs = expected_needs - set(publish_job["needs"])
        if missing_publish_needs:
            view.fail(
                rel,
                f"job '{publish_job_name}': publish job must need "
                f"{sorted(missing_publish_needs)} (attestation failure must block publish)",
            )
        for step in publish_job["steps"]:
            combined = f"{step['name']}\n{step['run']}".lower()
            for claim in ("provenance", "attestation", "attested build"):
                if claim in combined:
                    view.fail(
                        rel,
                        f"job '{publish_job_name}' step "
                        f"'{step['name'] or step['id']}': publish must not claim "
                        f"provenance in unsupported mode ({claim!r})",
                    )


def check_workflow_features(view: RepoView) -> None:
    # Generic release workflow.
    generic = view.workflows.get(GENERIC_RELEASE_WF)
    if generic is None:
        view.fail(GENERIC_RELEASE_WF, "missing required workflow file")
    else:
        text = generic["text"]
        rel = GENERIC_RELEASE_WF
        for needle in [
            "runs-on: macos-15",
            "swift build",
            "BuildDatabase.py",
            "--from-source-only",
            "asan-c-abi",
            "./Tools/run-sanitizer-tests.sh asan",
            "privacy-license-audit",
            "--source-only",
            "--upstream-mode",
            "publish-release",
            "--notes-file",
            "render-release-notes.py",
            "vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW",
            "dist/SIGNING_MODE",
            "permissions:\n  contents: read",
            "--update-auth-mode unsigned",
            "Tools/release/verify-release-assets.sh",
            "attest-provenance",
            "Tools/ci-attestation-support.py",
            "bash Tools/run-fixture-tests.sh",
            "allow_signing_mode_change",
            "ALLOW_SIGNING_MODE_CHANGE",
            "Refusing --clobber replacement",
            "timeout-minutes:",
            "persist-credentials: false",
            "dist/SHA256SUMS.txt",
            "KeyKeyMac-*.pkg",
            "KeyKeyMac-*-Universal.dmg",
            "KeyKeyMac-UpdateAuth.json",
        ]:
            if needle not in text:
                view.fail(rel, f"missing required token {needle!r}")
        for forbidden in ["--generate-notes", "continue-on-error", "macos-latest", "for t in"]:
            if forbidden in text:
                view.fail(rel, f"forbidden token {forbidden!r}")
        publish = generic["jobs"].get("publish-release")
        if publish is None:
            view.fail(rel, "missing publish-release job")
        else:
            for needle in [
                "Tools/release/verify-release-assets.sh",
                "--release-channel Tools/release-channel.conf",
                "--update-auth-mode unsigned",
                "Refusing --clobber replacement",
                "--notes-file",
                "--verify-tag",
            ]:
                if needle not in publish["raw"]:
                    view.fail(rel, f"job 'publish-release': missing {needle!r}")
        build = generic["jobs"].get("build-and-test")
        if build is None:
            view.fail(rel, "missing build-and-test job")
        else:
            if "bash Tools/run-fixture-tests.sh" not in build["raw"]:
                view.fail(
                    rel,
                    "job 'build-and-test': must invoke bash Tools/run-fixture-tests.sh",
                )

    # Fork-only release workflow.
    fork_wf = view.workflows.get(FORK_RELEASE_WF)
    if fork_wf is None:
        view.fail(FORK_RELEASE_WF, "missing required workflow file")
    else:
        text = fork_wf["text"]
        rel = FORK_RELEASE_WF
        for needle in [
            "runs-on: macos-15",
            "security create-keychain",
            "security list-keychains -d user -s",
            "security import",
            "security set-key-partition-list",
            "notarytool store-credentials",
            "security delete-keychain",
            "if: always()",
            "dist/SIGNING_MODE",
            "shasum -a 256 -c SHA256SUMS.txt",
            "inputs.tag || github.ref",
            "allow_signing_mode_change",
            "ALLOW_SIGNING_MODE_CHANGE",
            "Refusing --clobber replacement",
            "persist-credentials: false",
            "timeout-minutes:",
            "concurrency:",
            "render-release-notes.py",
            "--notes-file",
            "--verify-tag",
            "bash Tools/run-fixture-tests.sh",
            "--update-auth-mode unsigned",
            "Tools/release/verify-release-assets.sh",
            "Tools/ci-attestation-support.py",
            "attest",
            "needs: [ build, attest ]",
            "dist/SHA256SUMS.txt",
            "KeyKeyMac-*.pkg",
            "KeyKeyMac-*-Universal.dmg",
            "KeyKeyMac-UpdateAuth.json",
        ]:
            if needle not in text:
                view.fail(rel, f"missing required token {needle!r}")
        for forbidden in ["--generate-notes", "continue-on-error", "macos-latest", "for t in"]:
            if forbidden in text:
                view.fail(rel, f"forbidden token {forbidden!r}")
        build = fork_wf["jobs"].get("build")
        if build is None:
            view.fail(rel, "missing build job")
        else:
            if "bash Tools/run-fixture-tests.sh" not in build["raw"]:
                view.fail(
                    rel,
                    "job 'build': must invoke bash Tools/run-fixture-tests.sh",
                )
        publish = fork_wf["jobs"].get("publish")
        if publish is not None:
            for needle in [
                "Tools/release/verify-release-assets.sh",
                "--release-channel Tools/release-channel.conf",
                "--update-auth-mode unsigned",
                "Refusing --clobber replacement",
                "--notes-file",
                "gh release upload",
                "gh release create",
            ]:
                if needle not in publish["raw"]:
                    view.fail(rel, f"job 'publish': missing {needle!r}")

    # Sanitizer workflow.
    sanitizers = view.workflows.get(SANITIZERS_WF)
    if sanitizers is None:
        view.fail(SANITIZERS_WF, "missing required workflow file")
    else:
        text = sanitizers["text"]
        rel = SANITIZERS_WF
        for needle in [
            "schedule",
            "workflow_dispatch",
            "macos-15",
            "./Tools/run-sanitizer-tests.sh tsan",
            "./Tools/run-sanitizer-tests.sh swift",
            "timeout-minutes: 90",
            "persist-credentials: false",
            "actions/checkout@",
        ]:
            if needle not in text:
                view.fail(rel, f"missing required token {needle!r}")
        for forbidden in ["secrets.", "continue-on-error", "macos-latest"]:
            if forbidden in text:
                view.fail(rel, f"forbidden token {forbidden!r}")

    # Upstream notice workflow.
    guard = view.workflows.get(GUARD_WF)
    if guard is None:
        view.fail(GUARD_WF, "missing required workflow file")
    else:
        text = guard["text"]
        rel = GUARD_WF
        for needle in [
            "pull_request_target",
            "permissions:\n  contents: read",
            "pull-requests: write",
            "actions/github-script@60a0d83039c74a4aee543508d2ffcb1c3799cdea # v7.0.1",
            "timeout-minutes:",
        ]:
            if needle not in text:
                view.fail(rel, f"missing required token {needle!r}")
        for forbidden in ["secrets.", "continue-on-error", "macos-latest"]:
            if forbidden in text:
                view.fail(rel, f"forbidden token {forbidden!r}")
        for job in guard["jobs"].values():
            for step in job["steps"]:
                if step["uses"].startswith("actions/checkout@"):
                    view.fail(
                        rel,
                        f"job '{job['name']}': pull_request_target must not check out "
                        f"pull-request head code",
                    )


def check_docs_and_links(view: RepoView) -> None:
    doc_text = view.read(SUPPLY_CHAIN_DOC_REL)
    if doc_text:
        required_tokens = [
            "Tools/ci-actions.conf",
            "40-hex",
            "version comment",
            "Tools/ci-toolchains.env",
            'RUST_STABLE="1.98.1"',
            'RUST_STABLE_TARGETS="aarch64-apple-darwin,x86_64-apple-darwin"',
            'RUST_NIGHTLY="nightly-2026-12-30"',
            'SANITIZER_RUNNER_LABEL="macos-15"',
            "macos-latest",
            "ubuntu-latest",
            "contents: read",
            "contents: write",
            "id-token: write",
            "attestations: write",
            "pull-requests: write",
            "persist-credentials: false",
            "if: always()",
            "security delete-keychain",
            "actions/attest-build-provenance",
            "gh attestation verify",
            "--repo",
            "--signer-workflow",
            "--source-ref",
            "--deny-self-hosted-runners",
            "no provenance claim",
            "unsupported",
            "KeyKeyMac-UpdateAuth.json",
            "SHA256SUMS.txt",
            "Tools/release/verify-release-assets.sh",
            "Tools/ci-attestation-support.py",
            "audit-privacy-license.py --repo-root . --upstream-mode",
            "bash Tools/run-fixture-tests.sh",
            "python3 Tools/tests/test_ci_workflows.py",
            "upstream-ready",
            "fork-only",
            "old/new",
            "not CI-attested",
        ]
        for needle in required_tokens:
            if needle not in doc_text:
                view.fail(
                    SUPPLY_CHAIN_DOC_REL,
                    f"missing required supply-chain token {needle!r}",
                )

    for rel in LINK_DOC_FILES:
        text = view.read(rel)
        if text and "docs/SUPPLY_CHAIN.md" not in text:
            view.fail(rel, "missing link to docs/SUPPLY_CHAIN.md")

    upstream_ready_files = [
        GENERIC_RELEASE_WF,
        SANITIZERS_WF,
        GUARD_WF,
        ACTIONS_CONF_REL,
        TOOLCHAINS_ENV_REL,
        ATTEST_SCRIPT_REL,
        SUPPLY_CHAIN_DOC_REL,
    ]
    for rel in upstream_ready_files:
        text = view.read(rel)
        if not text:
            continue
        for token in _fork_tokens():
            if token in text:
                view.fail(rel, "contains forbidden fork-only token")


def _extract_repo_path(span: str) -> tuple[str, bool] | None:
    """Return (repo-relative path, direct-execution) from a backticked span."""
    prefixes = (
        "Tools/",
        "docs/",
        "Packaging/",
        "MacOS/",
        "EngineRust/",
        "include/",
        ".github/",
    )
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
            if candidate.startswith(prefixes):
                return candidate, True
        elif cleaned.startswith(prefixes):
            return cleaned, False
    return None


def check_runner_and_tests(view: RepoView) -> None:
    runner_text = view.read(FIXTURE_RUNNER_REL)
    if runner_text:
        for needle in [
            "set -euo pipefail",
            "-name 'test_*.py'",
            "-name 'test_*.sh'",
            "verify-sync-guards.py",
            "check-ffi-contract.py",
            "test-inventory.py",
            "--check-docs",
            "test-surface-inventory.py",
            "run-with-timeout.py",
            "python-fixtures",
            "shell-fixtures",
            "Unknown fixture suite",
            'python3 "$suite"',
            'bash "$suite"',
            'python3 "$WRAPPER" --label "fixture:$base"',
            "run_global_check verify-sync-guards",
            "run_global_check check-ffi-contract",
            "run_global_check test-inventory",
            "run_global_check test-surface-inventory",
        ]:
            if needle not in runner_text:
                view.fail(
                    FIXTURE_RUNNER_REL,
                    f"missing fixture-runner token {needle!r}",
                )

        # Every Tools/tests/test_*.py|.sh suite must be auto-discovered by the
        # runner's find patterns (no unlisted/undiscovered fixture suite).
        patterns = re.findall(r"-name '([^']+)'", runner_text)
        tests_dir = view.root / "Tools" / "tests"
        if tests_dir.is_dir():
            for path in sorted(tests_dir.iterdir()):
                if not path.is_file():
                    continue
                if not path.name.startswith("test_") or path.suffix not in (".py", ".sh"):
                    continue
                if not any(fnmatch.fnmatch(path.name, pat) for pat in patterns):
                    rel = path.relative_to(view.root).as_posix()
                    view.fail(
                        FIXTURE_RUNNER_REL,
                        f"fixture suite {rel} is not discovered by runner patterns "
                        f"{patterns!r}",
                    )
        else:
            view.fail(FIXTURE_RUNNER_REL, "missing Tools/tests fixture directory")

        # Runner must not hardcode a suite allowlist instead of discovery.
        for suite_match in re.finditer(
            r"Tools/tests/test_[A-Za-z0-9_]+\.(?:py|sh)", runner_text
        ):
            view.fail(
                FIXTURE_RUNNER_REL,
                f"hardcoded fixture suite {suite_match.group(0)!r} instead of discovery",
            )

    for rel, job_name in (
        (GENERIC_RELEASE_WF, "build-and-test"),
        (FORK_RELEASE_WF, "build"),
    ):
        wf = view.workflows.get(rel)
        if not wf:
            continue
        job = wf["jobs"].get(job_name)
        if not job:
            continue
        if not any(
            "bash Tools/run-fixture-tests.sh" in step["run"]
            or "./Tools/run-fixture-tests.sh" in step["run"]
            for step in job["steps"]
        ):
            view.fail(
                rel,
                f"job '{job_name}': must invoke Tools/run-fixture-tests.sh instead of "
                f"hardcoded suite loops",
            )
        if "Tools/tests/test_" in wf["text"] or re.search(
            r"for\s+\w+\s+in\s+[^\n]*test_", wf["text"]
        ):
            view.fail(
                rel,
                "must not hardcode fixture suite lists; invoke the single fixture runner",
            )


def check_doc_command_parity(view: RepoView) -> None:
    procedure_text = view.read(RELEASE_PROCEDURE_DOC_REL)

    # Release procedure links from contributor/readme/system docs.
    for rel in PROCEDURE_LINK_DOC_FILES:
        text = view.read(rel)
        if text and "docs/RELEASE_PROCEDURE.md" not in text:
            view.fail(rel, "missing link to docs/RELEASE_PROCEDURE.md")

    # Local test commands documented identically in README/CONTRIBUTING/RELEASE_PROCEDURE.
    for rel in DOC_COMMAND_FILES:
        text = view.read(rel)
        if not text:
            continue
        for command in REQUIRED_DOC_COMMANDS:
            if command not in text:
                view.fail(rel, f"missing documented local test command {command!r}")

    # Every command/script referenced in the release procedure must exist and
    # be executable where invoked directly.
    if procedure_text:
        for span in re.findall(r"`([^`\n]+)`", procedure_text):
            extracted = _extract_repo_path(span.strip())
            if extracted is None:
                continue
            path, direct = extracted
            if any(ch in path for ch in ("*", "<", ">", "$", "|", "{", "}", "...")):
                continue
            if path.startswith(("dist/", "build/", "release-notes.md")):
                continue
            path = path.rstrip(".,;)")
            if not path:
                continue
            target = view.root / path
            is_dir_ref = path.endswith("/") or (target.is_dir() and not target.suffix)
            exists = target.is_dir() if is_dir_ref else target.is_file()
            if not exists:
                view.fail(
                    RELEASE_PROCEDURE_DOC_REL,
                    f"referenced path/command does not exist: {path!r} (in `{span.strip()}`)",
                )
                continue
            if direct and not is_dir_ref and not os.access(target, os.X_OK):
                view.fail(
                    RELEASE_PROCEDURE_DOC_REL,
                    f"referenced command is not executable: {path!r} (in `{span.strip()}`)",
                )

        # Every fixture suite explicitly named in docs must exist.
        for doc_rel in (RELEASE_PROCEDURE_DOC_REL, SYSTEM_KNOWLEDGE_DOC_REL):
            doc_text = view.read(doc_rel)
            if not doc_text:
                continue
            for suite in sorted(
                set(re.findall(r"Tools/tests/test_[A-Za-z0-9_]+\.(?:py|sh)", doc_text))
            ):
                if not (view.root / suite).is_file():
                    view.fail(doc_rel, f"references missing fixture suite {suite!r}")

    # CI workflows must keep invoking the documented commands (docs/CI parity).
    for workflow_rel, command in CI_DOC_COMMAND_PARITY:
        workflow_text = view.read(workflow_rel)
        if not workflow_text:
            continue
        if command not in workflow_text:
            view.fail(
                workflow_rel,
                f"missing documented CI command {command!r} "
                f"(must match {RELEASE_PROCEDURE_DOC_REL})",
            )
        if procedure_text and command not in procedure_text:
            view.fail(
                RELEASE_PROCEDURE_DOC_REL,
                f"missing CI command {command!r} documented for workflow {workflow_rel}",
            )


def check_sanitizer_script(view: RepoView) -> None:
    text = view.read(SANITIZER_SCRIPT_REL)
    if not text:
        return
    for needle in [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "-Zsanitizer=address",
        "-Zsanitizer=thread",
        "-Zbuild-std",
        'Tools/run-c-abi-tests.sh" --asan',
        "rustup component add rust-src",
        "timeout=120",
    ]:
        if needle not in text:
            view.fail(
                SANITIZER_SCRIPT_REL,
                f"missing required token {needle!r}",
            )
    if "ASAN_OPTIONS=detect_leaks=1" in text:
        view.fail(SANITIZER_SCRIPT_REL, "forbidden ASAN_OPTIONS=detect_leaks=1")


def evaluate(root: Path) -> list[str]:
    view = RepoView(root)
    workflow_dir = root / WORKFLOW_DIR
    candidates = sorted(
        list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))
    ) if workflow_dir.is_dir() else []
    if not candidates:
        view.fail(WORKFLOW_DIR, "no workflow files found")
    for path in candidates:
        rel = path.relative_to(root).as_posix()
        text = view.read(rel)
        if text:
            view.workflows[rel] = parse_workflow(text, rel)
            view.workflow_files.append(rel)

    for rel in EXPECTED_WORKFLOW_FILES:
        if rel not in view.workflows:
            view.fail(rel, "missing required workflow file")

    pins = _load_actions_conf(view)
    check_pins(view, pins)
    check_toolchains(view)
    check_permissions_and_secrets(view)
    check_provenance(view, pins)
    check_workflow_features(view)
    check_docs_and_links(view)
    check_runner_and_tests(view)
    check_doc_command_parity(view)
    check_sanitizer_script(view)
    return view.failures


# ---------------------------------------------------------------------------
# Offline fixture helpers for negative and capability-script tests
# ---------------------------------------------------------------------------

_BASE_TEXTS: dict[str, str] = {}


def _base_text(rel: str) -> str:
    if rel not in _BASE_TEXTS:
        _BASE_TEXTS[rel] = (ROOT / rel).read_text(encoding="utf-8")
    return _BASE_TEXTS[rel]


def _seed_fixture_paths(
    root: Path, skipped: set[str]
) -> None:
    """Seed lightweight repo surfaces so existence/executable checks work."""
    def write_stub(rel: str, mode: int = 0o644) -> None:
        if rel in skipped:
            return
        target = root / rel
        if target.exists():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        target.chmod(mode)

    for base_rel in ("Tools", "MacOS", "include"):
        base = ROOT / base_rel
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            write_stub(rel, 0o755 if os.access(path, os.X_OK) else 0o644)
    for path in sorted((ROOT / "docs").glob("*.md")):
        write_stub(path.relative_to(ROOT).as_posix())
    packaging = ROOT / "Packaging" / "macOS"
    if packaging.is_dir():
        for path in sorted(packaging.rglob("*")):
            if path.is_file():
                write_stub(
                    path.relative_to(ROOT).as_posix(),
                    0o755 if os.access(path, os.X_OK) else 0o644,
                )
    cargo = ROOT / "EngineRust" / "Cargo.toml"
    if cargo.is_file() and "EngineRust/Cargo.toml" not in skipped:
        target = root / "EngineRust" / "Cargo.toml"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_text(cargo.read_text(encoding="utf-8"), encoding="utf-8")


def _evaluate_overrides(
    overrides: dict[str, str] | None = None,
    removed: set[str] | None = None,
) -> list[str]:
    overrides = overrides or {}
    removed = removed or set()
    with tempfile.TemporaryDirectory(prefix="kk-ci-wf-fixture-") as tmp:
        root = Path(tmp)
        _seed_fixture_paths(root, set(MIRROR_FILES) | set(removed))
        for rel in MIRROR_FILES:
            if rel in removed:
                continue
            text = overrides.get(rel)
            if text is None:
                if not (ROOT / rel).is_file():
                    continue
                text = _base_text(rel)
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        for rel, text in overrides.items():
            if rel in MIRROR_FILES:
                continue
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        for rel in removed:
            target = root / rel
            if target.exists():
                target.unlink()
        return evaluate(root)


def _mutated(rel: str, old: str, new: str) -> str:
    text = _base_text(rel)
    if old not in text:
        raise AssertionError(f"fixture setup: needle not found in {rel}: {old!r}")
    return text.replace(old, new, 1)


def _expect_failure(
    label: str,
    overrides: dict[str, str] | None = None,
    removed: set[str] | None = None,
    expect: list[str] | None = None,
) -> None:
    failures = _evaluate_overrides(overrides=overrides, removed=removed)
    if not failures:
        raise AssertionError(f"{label}: expected static check failure but check passed")
    if expect:
        matched = [
            failure
            for failure in failures
            if all(substring in failure for substring in expect)
        ]
        if not matched:
            joined = "\n".join(failures[:20])
            raise AssertionError(
                f"{label}: no failure named {expect}; got:\n{joined}"
            )


def run_negative_fixtures() -> None:
    fork_rel = FORK_RELEASE_WF
    generic_rel = GENERIC_RELEASE_WF
    sanitizers_rel = SANITIZERS_WF
    doc_rel = SUPPLY_CHAIN_DOC_REL

    # Pins: mutable @v4 / @stable / @main / short SHA / missing comment / unknown SHA.
    checkout_line = (
        "uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0"
    )
    toolchain_line = (
        "uses: dtolnay/rust-toolchain@d915a31d3cb64096b97269d1c7dd6373c82e7d31 # v1"
    )
    _expect_failure(
        "mutable @v4",
        {generic_rel: _mutated(generic_rel, checkout_line, "uses: actions/checkout@v4")},
        expect=[generic_rel, "build-and-test", "actions/checkout", "v4"],
    )
    _expect_failure(
        "mutable @stable toolchain",
        {generic_rel: _mutated(generic_rel, toolchain_line, "uses: dtolnay/rust-toolchain@stable")},
        expect=[generic_rel, "build-and-test", "dtolnay/rust-toolchain", "stable"],
    )
    _expect_failure(
        "mutable @main",
        {generic_rel: _mutated(generic_rel, checkout_line, "uses: actions/checkout@main")},
        expect=[generic_rel, "build-and-test", "actions/checkout", "main"],
    )
    _expect_failure(
        "short SHA",
        {
            generic_rel: _mutated(
                generic_rel,
                checkout_line,
                "uses: actions/checkout@11d5960a3267 # v4.4.0",
            )
        },
        expect=[generic_rel, "build-and-test", "actions/checkout", "40-hex"],
    )
    _expect_failure(
        "missing version comment",
        {
            generic_rel: _mutated(
                generic_rel,
                checkout_line,
                "uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
            )
        },
        expect=[generic_rel, "actions/checkout", "version comment"],
    )
    _expect_failure(
        "unknown SHA mismatch",
        {
            generic_rel: _mutated(
                generic_rel,
                checkout_line,
                "uses: actions/checkout@0000000000000000000000000000000000000000 # v4.4.0",
            )
        },
        expect=[generic_rel, "build-and-test", "actions/checkout", "does not match"],
    )
    _expect_failure(
        "unknown action not in pin table",
        {
            generic_rel: _mutated(
                generic_rel,
                checkout_line,
                "uses: some-unlisted/action@0000000000000000000000000000000000000000 # v1",
            )
        },
        expect=[generic_rel, "build-and-test", "some-unlisted/action", "not listed"],
    )
    conf_text = _base_text(ACTIONS_CONF_REL)
    gs_line = (
        "actions/github-script@60a0d83039c74a4aee543508d2ffcb1c3799cdea # v7.0.1\n"
    )
    if gs_line not in conf_text:
        raise AssertionError("fixture setup: github-script pin line missing")
    _expect_failure(
        "pin table entry removed",
        {ACTIONS_CONF_REL: conf_text.replace(gs_line, "", 1)},
        expect=[GUARD_WF, "actions/github-script", "not listed"],
    )

    # Toolchains / targets / runner labels.
    _expect_failure(
        "floating toolchain input",
        {generic_rel: _mutated(generic_rel, "toolchain: 1.98.1", "toolchain: stable")},
        expect=[generic_rel, "build-and-test", "dtolnay/rust-toolchain", "stable"],
    )
    _expect_failure(
        "toolchain env missing RUST_STABLE",
        {
            TOOLCHAINS_ENV_REL: _mutated(
                TOOLCHAINS_ENV_REL, 'RUST_STABLE="1.98.1"\n', ""
            )
        },
        expect=[TOOLCHAINS_ENV_REL, "RUST_STABLE"],
    )
    _expect_failure(
        "floating macos-latest runner",
        {
            sanitizers_rel: _mutated(
                sanitizers_rel,
                "  tsan:\n    name: ThreadSanitizer (Rust engine, scheduled)\n    runs-on: macos-15",
                "  tsan:\n    name: ThreadSanitizer (Rust engine, scheduled)\n    runs-on: macos-latest",
            )
        },
        expect=[sanitizers_rel, "tsan", "macos-latest"],
    )

    # Permissions / secrets / cleanup / job split.
    _expect_failure(
        "over-broad build permission",
        {
            generic_rel: _mutated(
                generic_rel,
                "  build-and-test:\n    runs-on: macos-15\n    timeout-minutes: 60\n",
                "  build-and-test:\n    runs-on: macos-15\n    timeout-minutes: 60\n"
                "    permissions:\n      contents: write\n",
            )
        },
        expect=[generic_rel, "build-and-test", "permissions"],
    )
    _expect_failure(
        "secret in generic PR-triggered workflow job env",
        {
            generic_rel: _mutated(
                generic_rel,
                "    env:\n      CARGO_TERM_COLOR: always\n",
                "    env:\n      CARGO_TERM_COLOR: always\n"
                "      LEAK_TOKEN: ${{ secrets.SOME_TEST_SECRET }}\n",
            )
        },
        expect=[generic_rel, "build-and-test", "SOME_TEST_SECRET"],
    )
    fork_text = _base_text(fork_rel)
    secret_match = re.search(r"secrets\.(APPLE_[A-Z0-9_]+)", fork_text)
    if not secret_match:
        raise AssertionError("fixture setup: no Apple secret ref in fork workflow")
    first_secret = secret_match.group(1)
    _expect_failure(
        "fork secret leaked into job-level env",
        {
            fork_rel: _mutated(
                fork_rel,
                "  build:\n    runs-on: macos-15\n    timeout-minutes: 60\n",
                "  build:\n    runs-on: macos-15\n    timeout-minutes: 60\n"
                "    env:\n"
                f"      LEAKED_SIGNING_VALUE: ${{{{ secrets.{first_secret} }}}}\n",
            )
        },
        expect=[fork_rel, "build", first_secret, "outside"],
    )
    _expect_failure(
        "missing persist-credentials",
        {
            generic_rel: _mutated(
                generic_rel,
                "        uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0\n        with:\n          persist-credentials: false\n",
                "        uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0\n",
            )
        },
        expect=[generic_rel, "build-and-test", "persist-credentials"],
    )
    _expect_failure(
        "missing if: always() cleanup",
        {
            fork_rel: _mutated(
                fork_rel,
                "      - name: Cleanup signing keychain\n        if: always()\n",
                "      - name: Cleanup signing keychain\n",
            )
        },
        expect=[fork_rel, "build", "if: always()"],
    )
    _expect_failure(
        "fork publish missing needs attests",
        {
            fork_rel: _mutated(
                fork_rel, "    needs: [ build, attest ]", "    needs: [ build ]"
            )
        },
        expect=[fork_rel, "publish", "attest"],
    )
    _expect_failure(
        "generic publish missing needs attest",
        {
            generic_rel: _mutated(
                generic_rel,
                "    needs: [ build-and-test, asan-c-abi, privacy-license-audit, attest-provenance ]",
                "    needs: [ build-and-test, asan-c-abi, privacy-license-audit ]",
            )
        },
        expect=[generic_rel, "publish-release", "attest-provenance"],
    )
    _expect_failure(
        "fork build job publishes",
        {
            fork_rel: _mutated(
                fork_rel,
                "      - name: Cleanup signing keychain\n        if: always()\n",
                "      - name: Illicit publish\n"
                "        run: gh release upload fake fake.pkg\n\n"
                "      - name: Cleanup signing keychain\n        if: always()\n",
            )
        },
        expect=[fork_rel, "build", "must not publish"],
    )
    _expect_failure(
        "unsafe inputs interpolation in run block",
        {
            fork_rel: _mutated(
                fork_rel,
                "      - name: Build package (all audits, C ABI, Golden tests, artifact verification)\n",
                "      - name: Illicit interpolation\n"
                '        run: echo "${{ inputs.tag }}"\n\n'
                "      - name: Build package (all audits, C ABI, Golden tests, artifact verification)\n",
            )
        },
        expect=[fork_rel, "build", "inputs.tag", "run block"],
    )
    _expect_failure(
        "continue-on-error forbidden",
        {
            generic_rel: _mutated(
                generic_rel,
                "        with:\n          persist-credentials: false\n",
                "        with:\n          persist-credentials: false\n"
                "        continue-on-error: true\n",
            )
        },
        expect=[generic_rel, "build-and-test", "continue-on-error"],
    )
    _expect_failure(
        "fork workflow triggered by pull_request",
        {
            fork_rel: _mutated(
                fork_rel,
                "on:\n  push:\n    tags: [ 'v*' ]\n",
                "on:\n  push:\n    tags: [ 'v*' ]\n  pull_request:\n",
            )
        },
        expect=[fork_rel, "pull request"],
    )

    # Provenance configuration.
    _expect_failure(
        "attest permissions missing scope",
        {
            generic_rel: _mutated(
                generic_rel,
                "    permissions:\n      contents: read\n      id-token: write\n      attestations: write\n",
                "    permissions:\n      contents: read\n      id-token: write\n",
            )
        },
        expect=[generic_rel, "attest-provenance", "permissions"],
    )
    _expect_failure(
        "attest step subject path broadened",
        {
            generic_rel: _mutated(
                generic_rel,
                "          subject-path: dist/attest-subjects/*",
                "          subject-path: dist/*",
            )
        },
        expect=[generic_rel, "attest-provenance", "subject-path"],
    )
    _expect_failure(
        "attest job missing tag gate",
        {
            generic_rel: _mutated(
                generic_rel,
                "  attest-provenance:\n    if: startsWith(github.ref, 'refs/tags/v') && vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW != 'true'\n",
                "  attest-provenance:\n",
            )
        },
        expect=[generic_rel, "attest-provenance", "trusted"],
    )
    _expect_failure(
        "attest step missing capability conditional",
        {
            fork_rel: _mutated(
                fork_rel,
                "        if: steps.capability.outputs.supported == 'true'\n",
                "",
            )
        },
        expect=[fork_rel, "attest", "supported == 'true'"],
    )
    _expect_failure(
        "subject staging includes forbidden path",
        {
            fork_rel: _mutated(
                fork_rel,
                "          cp dist/KeyKeyMac-*.pkg dist/KeyKeyMac-*-Universal.dmg dist/SHA256SUMS.txt dist/attest-subjects/\n",
                "          cp dist/KeyKeyMac-*.pkg dist/KeyKeyMac-*-Universal.dmg dist/SHA256SUMS.txt dist/attest-subjects/\n"
                "          cp build/tmp-signing.p12 dist/attest-subjects/\n",
            )
        },
        expect=[fork_rel, "attest", ".p12"],
    )

    # Docs / links / fixture runner.
    _expect_failure(
        "supply-chain doc missing",
        removed={doc_rel},
        expect=[doc_rel],
    )
    _expect_failure(
        "README link to supply-chain doc missing",
        {
            "README.en.md": _base_text("README.en.md").replace(
                "docs/SUPPLY_CHAIN.md", "docs/OTHER.md"
            )
        },
        expect=["README.en.md", "docs/SUPPLY_CHAIN.md"],
    )
    _expect_failure(
        "supply-chain doc missing verify command token",
        {
            doc_rel: _base_text(doc_rel).replace(
                "gh attestation verify", "gh attestation check"
            )
        },
        expect=[doc_rel, "gh attestation verify"],
    )
    first_fork_token = _fork_tokens()[0]
    _expect_failure(
        "supply-chain doc contains fork token",
        {
            doc_rel: _base_text(doc_rel)
            + f"\nLeaked token for fixture: {first_fork_token}\n"
        },
        expect=[doc_rel, "forbidden fork-only token"],
    )
    _expect_failure(
        "generic workflow missing fixture runner invocation",
        {
            generic_rel: _mutated(
                generic_rel,
                "        run: bash Tools/run-fixture-tests.sh\n",
                "        run: python3 Tools/verify-sync-guards.py --repo-root .\n",
            )
        },
        expect=[generic_rel, "build-and-test", "run-fixture-tests.sh"],
    )
    _expect_failure(
        "fork workflow missing fixture runner invocation",
        {
            fork_rel: _mutated(
                fork_rel,
                "          bash Tools/run-fixture-tests.sh\n",
                "          python3 Tools/verify-sync-guards.py --repo-root .\n",
            )
        },
        expect=[fork_rel, "build", "run-fixture-tests.sh"],
    )
    _expect_failure(
        "README missing documented fixture runner command",
        {
            "README.en.md": _base_text("README.en.md").replace(
                "bash Tools/run-fixture-tests.sh", "bash Tools/other-tests.sh"
            )
        },
        expect=["README.en.md", "bash Tools/run-fixture-tests.sh"],
    )
    _expect_failure(
        "CONTRIBUTING missing documented check-ffi-contract command",
        {
            "CONTRIBUTING.md": _base_text("CONTRIBUTING.md").replace(
                "python3 Tools/check-ffi-contract.py --repo-root .",
                "python3 Tools/other-contract.py --repo-root .",
            )
        },
        expect=["CONTRIBUTING.md", "python3 Tools/check-ffi-contract.py --repo-root ."],
    )
    procedure_rel = RELEASE_PROCEDURE_DOC_REL
    procedure_text = _base_text(procedure_rel)
    _expect_failure(
        "release procedure missing runner command",
        {
            procedure_rel: procedure_text.replace(
                "bash Tools/run-fixture-tests.sh", "bash Tools/run-other-tests.sh"
            )
        },
        expect=[procedure_rel, "bash Tools/run-fixture-tests.sh"],
    )
    _expect_failure(
        "release procedure references missing script",
        {
            procedure_rel: procedure_text
            + "\nFixture missing tool: `./Tools/missing-tool.sh --flag`.\n"
        },
        expect=[procedure_rel, "Tools/missing-tool.sh", "does not exist"],
    )
    _expect_failure(
        "release procedure references nonexistent fixture suite",
        {
            procedure_rel: procedure_text
            + "\nFixture missing suite: `Tools/tests/test_ghost_fixture.py`.\n"
        },
        expect=[procedure_rel, "test_ghost_fixture.py", "missing fixture suite"],
    )
    _expect_failure(
        "workflow missing documented audit command",
        {
            generic_rel: _mutated(
                generic_rel,
                "run: python3 Tools/audit-privacy-license.py --repo-root . --source-only\n",
                "run: python3 Tools/audit-privacy-license.py --repo-root . --source-code\n",
            )
        },
        expect=[generic_rel, "audit-privacy-license.py --repo-root . --source-only"],
    )
    _expect_failure(
        "runner missing check-ffi-contract invocation",
        {
            FIXTURE_RUNNER_REL: _base_text(FIXTURE_RUNNER_REL).replace(
                "check-ffi-contract.py", "other-contract.py"
            )
        },
        expect=[FIXTURE_RUNNER_REL, "check-ffi-contract.py"],
    )
    runner_text = _base_text(FIXTURE_RUNNER_REL)
    restrictive_runner = runner_text.replace(
        "\\( -name 'test_*.py' -o -name 'test_*.sh' \\)",
        "\\( -name 'test_release_docs.py' \\)",
    )
    if restrictive_runner == runner_text:
        raise AssertionError("fixture setup: runner discovery line not found")
    _expect_failure(
        "unlisted fixture file not discovered by runner",
        {
            FIXTURE_RUNNER_REL: restrictive_runner,
            "Tools/tests/test_unlisted_fixture.py": "#!/usr/bin/env python3\n",
        },
        expect=[
            FIXTURE_RUNNER_REL,
            "Tools/tests/test_unlisted_fixture.py",
            "not discovered",
        ],
    )


# ---------------------------------------------------------------------------
# Offline capability-script fixtures
# ---------------------------------------------------------------------------


def _run_support(
    args: list[str],
    env_extra: dict[str, str] | None = None,
    path_override: str | None = None,
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("KEYKEY_REPO_VISIBILITY", None)
    env.pop("GITHUB_OUTPUT", None)
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    if path_override is not None:
        env["PATH"] = path_override
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(ROOT / ATTEST_SCRIPT_REL), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )


def _stub_gh(directory: Path, body: str) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    stub = directory / "gh"
    stub.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    stub.chmod(0o755)
    return str(directory)


def run_attestation_script_fixtures() -> None:
    if not (ROOT / ATTEST_SCRIPT_REL).is_file():
        raise AssertionError(f"missing {ATTEST_SCRIPT_REL}")

    with tempfile.TemporaryDirectory(prefix="kk-attest-fixture-") as tmp:
        tmpdir = Path(tmp)

        out_public = tmpdir / "public-output.txt"
        res = _run_support(
            [
                "--repository",
                "example/KeyKeyMac",
                "--visibility",
                "public",
                "--github-output",
                str(out_public),
            ]
        )
        if res.returncode != 0:
            raise AssertionError(f"public capability fixture failed: {res.stderr}")
        if "[OK]" not in res.stdout or "supported" not in res.stdout:
            raise AssertionError(f"public capability output missing [OK]: {res.stdout!r}")
        if "supported=true" not in out_public.read_text(encoding="utf-8").splitlines():
            raise AssertionError("public capability fixture did not write supported=true")

        out_private = tmpdir / "private-output.txt"
        res = _run_support(
            [
                "--repository",
                "example/KeyKeyMac",
                "--visibility",
                "private",
                "--github-output",
                str(out_private),
            ]
        )
        if res.returncode != 0:
            raise AssertionError(f"private capability fixture failed: {res.stderr}")
        for token in [
            "[NOTICE]",
            "unsupported",
            "no provenance claim",
            "checksums/signing/authenticity gates remain mandatory",
        ]:
            if token not in res.stdout:
                raise AssertionError(
                    f"private capability output missing {token!r}: {res.stdout!r}"
                )
        if "supported=false" not in out_private.read_text(encoding="utf-8").splitlines():
            raise AssertionError("private capability fixture did not write supported=false")

        res = _run_support(
            ["--repository", "example/KeyKeyMac"],
            {"KEYKEY_REPO_VISIBILITY": "public"},
        )
        if res.returncode != 0 or "[OK]" not in res.stdout:
            raise AssertionError("KEYKEY_REPO_VISIBILITY=public fixture failed")
        res = _run_support(
            ["--repository", "example/KeyKeyMac"],
            {"KEYKEY_REPO_VISIBILITY": "private"},
        )
        if res.returncode != 0 or "[NOTICE]" not in res.stdout:
            raise AssertionError("KEYKEY_REPO_VISIBILITY=private fixture failed")

        res = _run_support(
            ["--repository", "example/KeyKeyMac", "--visibility", "internal"]
        )
        if res.returncode == 0:
            raise AssertionError("invalid visibility must fail nonzero")
        res = _run_support(["--repository", "not-a-repo", "--visibility", "public"])
        if res.returncode == 0:
            raise AssertionError("invalid repository must fail nonzero")

        # Offline gh stub: public response -> supported; private -> notice; API error -> fail closed.
        gh_public = _stub_gh(tmpdir / "gh-public", "echo false\n")
        res = _run_support(
            ["--repository", "example/KeyKeyMac"], path_override=gh_public
        )
        if res.returncode != 0 or "[OK]" not in res.stdout:
            raise AssertionError(
                f"gh stub public fixture failed: rc={res.returncode} out={res.stdout!r} err={res.stderr!r}"
            )
        gh_private = _stub_gh(tmpdir / "gh-private", "echo true\n")
        res = _run_support(
            ["--repository", "example/KeyKeyMac"], path_override=gh_private
        )
        if res.returncode != 0 or "[NOTICE]" not in res.stdout:
            raise AssertionError("gh stub private fixture failed")
        gh_fail = _stub_gh(
            tmpdir / "gh-fail", "echo 'stub gh api failure' >&2\nexit 1\n"
        )
        res = _run_support(
            ["--repository", "example/KeyKeyMac"], path_override=gh_fail
        )
        if res.returncode == 0 or "[FAIL]" not in res.stderr:
            raise AssertionError("gh API failure fixture must fail closed with [FAIL]")

        # Missing gh: empty PATH directory -> fail closed.
        empty_bin = tmpdir / "empty-bin"
        empty_bin.mkdir()
        res = _run_support(
            ["--repository", "example/KeyKeyMac"], path_override=str(empty_bin)
        )
        if res.returncode == 0 or "[FAIL]" not in res.stderr:
            raise AssertionError("missing gh fixture must fail closed with [FAIL]")


def main() -> int:
    failures = evaluate(ROOT)
    if failures:
        for failure in failures:
            print(f"[FAIL] {failure}", file=sys.stderr)
        return 1
    try:
        run_attestation_script_fixtures()
        run_negative_fixtures()
    except AssertionError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    print("[PASS] CI workflows static checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
