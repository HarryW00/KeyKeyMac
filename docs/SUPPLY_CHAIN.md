# Supply-Chain Security, Pinned Automation, and Build Provenance

This document describes the CI supply-chain policy for KeyKeyMac: immutable action
pinning, pinned Rust toolchains/targets, least-privilege workflow permissions,
signing-secret isolation, build-provenance attestation, the release authenticity
gate, and the fork-only versus upstream-ready boundary.

## 1. Pinned GitHub Actions and Toolchains

### Action pins

Every third-party GitHub Action used by a workflow under `.github/workflows/`
must be referenced by a full 40-hex lowercase commit SHA plus an explanatory
version comment. Mutable tags/branches (`@v4`, `@stable`, `@main`) and short
SHAs are forbidden.

`Tools/ci-actions.conf` is the single tracked pin table. Each line has the form
`owner/repo@<40-hex> # <version>`:

- `actions/checkout` — v4.4.0
- `actions/upload-artifact` — v4.6.2
- `actions/download-artifact` — v4.3.0
- `actions/github-script` — v7.0.1
- `actions/attest-build-provenance` — v4.2.2
- `dtolnay/rust-toolchain` — v1

Static checks in `Tools/tests/test_ci_workflows.py` parse every workflow `uses:`
and reject any unpinned, unlisted, mismatched, or comment-less action, naming the
offending file, job, and action. Every entry in `Tools/ci-actions.conf` must be
used by at least one workflow.

### Pin update procedure

1. Verify the upstream release tag and resolve its full 40-hex commit SHA.
2. Update `Tools/ci-actions.conf` and every workflow that uses the action in the
   same change, including the version comment.
3. Record old/new SHA/version evidence in the change description.
4. Update docs and static tests in the same change, then run
   `python3 Tools/tests/test_ci_workflows.py` and `bash Tools/run-fixture-tests.sh`.

### Toolchains, targets, and runner labels

`Tools/ci-toolchains.env` is the single source of truth for CI toolchain pins:

- `RUST_STABLE="1.98.1"`
- `RUST_STABLE_TARGETS="aarch64-apple-darwin,x86_64-apple-darwin"`
- `RUST_NIGHTLY="nightly-2026-12-30"`
- `RUST_NIGHTLY_VERIFIED_VERSION="1.103.0-nightly"`
- `SANITIZER_RUNNER_LABEL="macos-15"`

Workflows install Rust with the pinned `dtolnay/rust-toolchain` action SHA and
must pass explicit `toolchain: 1.98.1` and `targets: aarch64-apple-darwin,x86_64-apple-darwin`
inputs; floating `stable`/`nightly` toolchain selection is forbidden. Sanitizer
workflows and `Tools/run-sanitizer-tests.sh` use the pinned `RUST_NIGHTLY`.

Allowed runner labels are `macos-15` and `ubuntu-latest`. `macos-latest` and any
other floating `*-latest` macOS runner label are forbidden.

## 2. Least-Privilege Permissions and Secret Isolation

Every workflow declares top-level `permissions: contents: read`. Every job
requests only the minimum scopes it needs; any write scope on a build, test,
sanitizer, or audit job fails the static checks.

| Workflow / job | Effective permissions |
|---|---|
| `ci-release.yml` `build-and-test` | `contents: read` (inherited) |
| `ci-release.yml` `asan-c-abi` | `contents: read` (inherited) |
| `ci-release.yml` `privacy-license-audit` | `contents: read` (inherited) |
| `ci-release.yml` `attest-provenance` | `contents: read`, `id-token: write`, `attestations: write` |
| `ci-release.yml` `publish-release` | `contents: write` only |
| fork-only release workflow `build` | `contents: read` (inherited) |
| fork-only release workflow `attest` | `contents: read`, `id-token: write`, `attestations: write` |
| fork-only release workflow `publish` | `contents: write` only |
| `ci-sanitizers.yml` jobs | `contents: read` (inherited) |
| `upstream-core-guard.yml` `upstream-core-notice` | `pull-requests: write` only |

Additional isolation rules:

- Every checkout sets `persist-credentials: false`.
- The upstream notice workflow uses `pull_request_target` only to comment with
  `pull-requests: write`; it never checks out pull-request head code and uses no
  secrets.
- Fork-only Apple signing/notary repository secrets are mapped only in the
  dedicated keychain-preparation step `env:` of the non-PR fork `build` job. They
  are never available at job/workflow level, in build/test steps, in the attest
  or publish jobs, or in pull-request-triggered workflows. Secret values are
  never echoed or logged; sign/notary tooling runs with `set +x`.
- The ephemeral signing keychain and temporary certificate files are always
  deleted in an `if: always()` cleanup step that runs `security delete-keychain`
  and removes the temporary `.p12` files.
- Fork release jobs are split into `build` (`contents: read`), `attest`
  (OIDC/attestation scopes), and `publish` (`contents: write`), chained with
  `needs:` so build/test jobs cannot publish or hold write tokens.

## 3. Build Provenance Attestation

Build provenance is generated with the official pinned
`actions/attest-build-provenance` action (v4.2.2) in a dedicated attestation job
that runs only in trusted release contexts (tag `v*` push or guarded fork
release dispatch, never in untrusted pull requests).

### Capability preflight and honest fallback

`Tools/ci-attestation-support.py` determines repository visibility before
attestation:

- **Public repository:** prints `[OK] Artifact attestation supported` and writes
  `supported=true`; the attestation step then runs and fails closed. An
  attestation error fails the attestation job, and `publish`/`publish-release`
  declares `needs:` on it so publication is blocked.
- **Private/internal or otherwise unsupported repository:** prints a visible
  `[NOTICE] Build provenance attestation unsupported ... skipping attestation and
  publishing no provenance claim; checksums/signing/authenticity gates remain
  mandatory.`, writes `supported=false`, exits 0, and the attestation step is
  skipped. The publish job still runs the mandatory checksum/signing/authenticity
  gates and publishes no provenance claim.
- **Preflight failure:** missing `gh`, missing authentication, API failure, or a
  timeout prints `[FAIL]` and exits nonzero, blocking publication (fail closed).

### Attestation subjects

Only final release artifacts are attested, staged into `dist/attest-subjects/`:

- `dist/KeyKeyMac-*.pkg`
- `dist/KeyKeyMac-*-Universal.dmg`
- `dist/SHA256SUMS.txt`
- `dist/KeyKeyMac-UpdateAuth.json` (when present)

Private keys, temporary keychains, logs, staging directories, and unrelated build
caches are never attestation subjects.

### Verifying provenance

After downloading the release assets, verify each final artifact (repeat for the
`.pkg`, `.dmg`, and `SHA256SUMS.txt`, and for `KeyKeyMac-UpdateAuth.json` when
present):

```sh
gh attestation verify dist/KeyKeyMac-<version>.pkg \
  --repo <owner>/<repo> \
  --signer-workflow <owner>/<repo>/.github/workflows/ci-release.yml \
  --source-ref refs/tags/v<version> \
  --deny-self-hosted-runners
```

Machine-checkable output and offline bundle verification are also available:

```sh
gh attestation verify dist/SHA256SUMS.txt \
  --repo <owner>/<repo> \
  --signer-workflow <owner>/<repo>/.github/workflows/ci-release.yml \
  --source-ref refs/tags/v<version> \
  --deny-self-hosted-runners \
  --format json

gh attestation verify dist/SHA256SUMS.txt \
  --repo <owner>/<repo> \
  --signer-workflow <owner>/<repo>/.github/workflows/ci-release.yml \
  --source-ref refs/tags/v<version> \
  --deny-self-hosted-runners \
  --bundle <path-to-downloaded-bundle>
```

Replace `<owner>/<repo>` with the actual repository and use the workflow path
that built the artifacts. `--signer-workflow` is optional only when you inspect
the signer identity manually; it is recommended for release verification.

### Limitations

- Artifact attestations are available for public repositories on current GitHub
  plans and require GitHub Enterprise Cloud for private/internal repositories.
- Absent attestations are never treated as provenance.
- Local offline-signed releases built and published by the maintainer with
  `gh release` are **not CI-attested**; provenance verification applies only to
  releases produced by the CI release workflows.

## 4. Release Authenticity Gate

Both publish jobs run `Tools/release/verify-release-assets.sh` before rendering
release notes or uploading assets:

```sh
bash Tools/release/verify-release-assets.sh \
  --release-channel Tools/release-channel.conf \
  --dist-dir dist \
  --version <version> \
  --tag v<version>
```

- When `Tools/release-channel.conf` configures `update_public_keys`
  (project-signed mode), the gate requires a valid project-signed
  `KeyKeyMac-UpdateAuth.json` authenticity statement matching the release
  channel, tag, version, installer asset, checksum manifest digest, and
  configured key. Missing, malformed, unknown-key, or mismatched statements fail
  closed and block publication.
- When no update public key is configured (unsigned-unkeyed mode), the gate
  succeeds only with an honest unsigned notice and rejects any stray statement
  asset. Release notes are rendered with `--update-auth-mode unsigned`, and no
  signed-authenticity claim is published.
- The offline project signing private key is never in CI, the repository, or
  release artifacts. Authenticated project-signed releases use the documented
  local build + offline signing + local publish procedure; CI cannot hold the
  private key, so CI-built artifacts cannot carry an offline signature.

## 5. Fork-Only vs Upstream-Ready Boundary

- **Fork-only:** the fork-only release workflow file, `Tools/release-channel.conf`,
  and fork-specific release documentation hold signing-secret names, Apple
  credentials wiring, and fork channel values. They are excluded or
  parameterized during upstream export and must not leak into upstream-ready
  files.
- **Upstream-ready:** `ci-release.yml`, `ci-sanitizers.yml`,
  `upstream-core-guard.yml`, `Tools/ci-actions.conf`, `Tools/ci-toolchains.env`,
  `Tools/ci-attestation-support.py`, `Tools/tests/test_ci_workflows.py`, and this
  document stay repository-agnostic. They contain no fork secret names, fork
  owner values, or fork channel wiring. The generic release workflow uses only
  the parameterized `vars.KEYKEY_EXTERNAL_RELEASE_WORKFLOW` toggle so a fork can
  delegate publishing to its fork-only workflow.
- Enforce the boundary with:

```sh
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/audit-privacy-license.py --repo-root . --source-only
```

## 6. Local Checks and Commands

Run these offline without secrets or network access:

```sh
python3 Tools/tests/test_ci_workflows.py
bash Tools/run-fixture-tests.sh
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/ci-attestation-support.py --repository <owner>/<repo> --visibility public
python3 Tools/ci-attestation-support.py --repository <owner>/<repo> --visibility private
./Tools/build-macos.sh --package
```

`Tools/tests/test_ci_workflows.py` runs positive and negative fixture checks
covering action pins/version comments, pinned toolchains/targets/runner labels,
top-level and per-job permissions, secret isolation, `persist-credentials: false`,
`if: always()` cleanup, fork build/attest/publish job split, untrusted workflow
input interpolation in `run:` blocks, `continue-on-error`, `macos-latest`,
attestation job gating/permissions/subject paths, publish dependencies, the
capability preflight fixture, and documentation tokens/links. Failures name the
offending file, job, and action.

`Tools/run-fixture-tests.sh` is the single fixture runner; CI jobs invoke
`bash Tools/run-fixture-tests.sh` instead of hardcoded suite loops, and the
runner auto-discovers every `Tools/tests/test_*.py` and `Tools/tests/test_*.sh`
suite plus `Tools/verify-sync-guards.py`.

## References

- GitHub Actions security hardening: https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions
- Workflow permissions syntax: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions
- Artifact attestations: https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations
- `actions/attest-build-provenance`: https://github.com/actions/attest-build-provenance
- `gh attestation verify`: https://cli.github.com/manual/gh_attestation_verify
- OIDC permission scope: https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/about-security-hardening-with-openid-connect
