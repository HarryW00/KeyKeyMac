# Reference: GitHub Actions Pins, Least Privilege, and Artifact Attestation

- **Verified**: 2027-01-01 via local `gh` 2.89.0 (`gh attestation verify --help`, `gh api`) against public upstream repositories; repository visibility checked: `HarryW00/KeyKeyMac` is a **public fork**.

## Verified Action Pin Candidates

Resolved via `gh api repos/<owner>/<repo>/git/matching-refs/tags/...` and `.../tags` on 2027-01-01. Full 40-hex lowercase commit SHAs; use one consistent version per action across all workflows and record in `Tools/ci-actions.conf` + docs table.

| Action | Version tag | Commit SHA (40-hex) | Notes |
|---|---|---|---|
| `actions/checkout` | `v4.4.0` | `11d5960a326750d5838078e36cf38b85af677262` | Current `@v4` resolution at verification time |
| `actions/upload-artifact` | `v4.6.2` | `ea165f8d65b6e75b540449e92b4886f43607fa02` | Current v4 line |
| `actions/download-artifact` | `v4.3.0` | `d3f86a106a0bac45b974a628896c90dbdf5c8093` | Current v4 line |
| `actions/github-script` | `v7.0.1` | `60a0d83039c74a4aee543508d2ffcb1c3799cdea` | Already pinned in `.github/workflows/upstream-core-guard.yml` |
| `actions/attest-build-provenance` | `v4.2.2` | `4d101475d8b20a2381f78447822ac1eab6504dd8` | Composite action; internally references `actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6 # v4.2.2` |
| `dtolnay/rust-toolchain` | `v1` / `master` | `d915a31d3cb64096b97269d1c7dd6373c82e7d31` | Action has no release tags other than `v1`; its `action.yml` requires a `toolchain` input (`stable`/`nightly`/explicit version). Pin SHA and pass explicit `toolchain: 1.98.1` (or `${{ env... }}`) with `targets`. |

**Important `dtolnay/rust-toolchain` fact**: `inputs.toolchain` is `required: true` and the action parses the literal `toolchain` input; `@stable` branch ref only selects the action code, while the `toolchain` input selects the actual Rust version. Pinning the action SHA alone does **not** pin Rust; workflows must pass an explicit version and `Tools/ci-toolchains.env` must record it (`RUST_STABLE="1.98.1"`, local `rustc 1.98.1` verified).

## `actions/attest-build-provenance` Inputs & Permissions

From `action.yml` fetched 2027-01-01:

| Input | Fact |
|---|---|
| `subject-path` | Path/glob list to artifacts that become attestation subjects (total subjects ≤ 1024) |
| `subject-digest` / `subject-name` | Alternative to `subject-path`; `subject-digest` must be `sha256:<hex>`; `subject-name` required with digest |
| `subject-checksums` | Path to checksum file with digest+name lines |
| `predicate-type` / `predicate` / `predicate-path` | Custom predicate; default is SLSA provenance v1 |
| `github-token` | Defaults to `${{ github.token }}` |
| Outputs | `bundle-path`, `attestation-id`, `attestation-url`, `storage-record-ids` |

Required workflow permissions (from README/usage): `id-token: write` (OIDC), `attestations: write`, `contents: read`. `attestations: write` is not a valid job permission on all older runners? It is a documented GITHUB_TOKEN permission scope for attestations; `actions/attest` uses the GitHub attestations API.

## Attestation Availability (platform support & honest fallback)

Official README note fetched 2027-01-01:

> "Artifact attestations are available in public repositories for all current GitHub plans. They are not available on legacy plans, such as Bronze, Silver, or Gold. If you are on a GitHub Free, GitHub Pro, or GitHub Team plan, artifact attestations are only available for public repositories. To use artifact attestations in private or internal repositories, you must be on a GitHub Enterprise Cloud plan."

Consequences for this design:
- Fork `HarryW00/KeyKeyMac` is **public** → attestation is supported and must run + fail closed on errors.
- Upstream-ready generic workflow must not assume private-repository support: capability preflight checks `private` via GitHub API/metadata; if private, emit visible `[NOTICE]` that provenance attestation is unsupported/skipped and publish no provenance claim (checksums/signing gates remain mandatory). If public, attest (failing job fails publication).
- Attestation runs only in trusted release contexts (tag `v*` or manual fork release dispatch). Never on `pull_request`.

## `gh attestation verify` CLI Facts (local, v2.89.0)

```
gh attestation verify [<file-path> | oci://<image-uri>] [--owner | --repo] [flags]
```

| Flag | Fact |
|---|---|
| `--repo <owner>/<repo>` / `--owner <org>` | Required identity scope; fetches attestations from GitHub API by default |
| `--signer-workflow [host/]<owner>/<repo>/<path>/<workflow>` | Enforce exact signing workflow identity |
| `--source-ref <ref>` / `--source-digest <sha>` | Enforce source git ref/commit digest |
| `--cert-identity` / `--cert-identity-regex` | Enforce certificate SAN |
| `--deny-self-hosted-runners` | Fail if attestation came from self-hosted runner |
| `--predicate-type` | Default `https://slsa.dev/provenance/v1` |
| `--format json` / `--jq` | Machine-checkable verification result |
| `--bundle <path>` | Offline verification from downloaded bundle; `--custom-trusted-root` offline root |
| `--limit` | Max attestations fetched (default 30) |

Default verification enforces actor identity (repository/owner + signer workflow via certificate `SourceRepository`, `SourceRepositoryOwner`, SAN) and predicate type. Only `signature.certificate` and `verifiedTimestamps` are not workflow-controlled; `statement.predicate` is workflow-controlled metadata.

Documented verification command (release procedure):

```sh
gh attestation verify dist/KeyKeyMac-1.1.3.pkg \
  --repo HarryW00/KeyKeyMac \
  --signer-workflow HarryW00/KeyKeyMac/.github/workflows/ci-release-fork.yml \
  --source-ref refs/tags/v1.1.3 \
  --deny-self-hosted-runners
# repeat for dist/KeyKeyMac-1.1.3-Universal.dmg, dist/SHA256SUMS.txt,
# and dist/KeyKeyMac-UpdateAuth.json when present
```

## Least-Privilege / Isolation Rules (design contract)

- Top-level `permissions: contents: read` in every workflow.
- Per-job minimal permission sets:
  - build/test jobs: `contents: read` only (inherited).
  - attestation job: `contents: read`, `id-token: write`, `attestations: write`.
  - publish job: `contents: write` only (no `id-token`, no secrets besides `GITHUB_TOKEN`).
  - PR-comment/notice job (`upstream-core-guard.yml`): `pull-requests: write` only, `pull_request_target` without checkout of PR head.
- Fork Apple secrets appear only inside the dedicated keychain-preparation step `env:` of the non-PR fork build job; never job/workflow-level, never in PR-triggered workflows, never echoed; ephemeral keychain deleted in `if: always()` cleanup step.
- Checkouts that could expose write/publish credentials set `persist-credentials: false`; all workflows set it as defense-in-depth except where publish checkout requires read tags (`fetch-depth: 0` with `persist-credentials: false` still works with public repo read).
- Split fork release into `build` (contents: read, secrets only keychain step), `attest` (attestations/id-token), `publish` (contents: write) jobs so build/test steps cannot publish or use write tokens.
- Signed/unsigned authenticity gate in publish jobs: when `Tools/release-channel.conf` configures `update_public_keys`, publish verifies `dist/KeyKeyMac-UpdateAuth.json` against the pinned key/channel/tag/version/asset/manifest digests before upload; missing/invalid blocks publication. CI-built artifacts cannot be offline-signed; authenticated releases use the documented local offline sign + publish procedure (`docs/RELEASE_PROCEDURE.md`). When no key is configured, publish proceeds only with honest unsigned mode notice; never claims signed authenticity.
- Static checks in `Tools/tests/test_ci_workflows.py` (stdlib-only, text/line parser) reject: non-40-hex `uses:` refs, missing pin version comments, unlisted pin SHAs vs `Tools/ci-actions.conf`, over-broad permissions, secret references outside allowlisted keychain step/fork workflow, `continue-on-error`, `macos-latest`, floating `@stable` toolchain refs, `$ {{ inputs.* }}`/`github.*` interpolation inside `run:` shell blocks, missing `if: always()` cleanup, missing attestation job/subject paths/permissions, PR-triggered write/secrets, and missing provenance/toolchain pins.

## Documentation URLs

- GitHub Actions security hardening (pin full SHA, least privilege): https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions
- Workflow permissions syntax: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions
- Artifact attestations: https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations
- `actions/attest-build-provenance`: https://github.com/actions/attest-build-provenance
- `gh attestation verify`: https://cli.github.com/manual/gh_attestation_verify
- OIDC permission scope: https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/about-security-hardening-with-openid-connect
