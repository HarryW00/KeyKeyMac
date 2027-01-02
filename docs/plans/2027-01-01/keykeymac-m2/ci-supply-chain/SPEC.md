# Spec: CI Supply-Chain Hardening and Build Provenance

- **Date**: 2027-01-01
- **Feature**: CI Supply-Chain Hardening and Build Provenance
- **Batch**: keykeymac-m2 (group 3 of 7)

## Goal
Reduce build-pipeline supply-chain risk by pinning all third-party automation to immutable versions, minimizing workflow permissions and secret exposure, generating verifiable build provenance where the platform supports it, and preventing workflow regressions through automated static checks.

## Scope

### In Scope
- Pinning every third-party GitHub Action used by repository workflows (checkout, Rust toolchain setup, artifact upload/download, `github-script`, build-provenance attestation, and any new action) to a full 40-character commit SHA with a human-readable version comment; removing mutable tag/branch references such as `@v4` and `@stable`.
- Pinning the CI Rust toolchain/targets to concrete verified versions (in addition to the existing pinned sanitizer nightly) rather than a floating stable channel, and keeping the pinned versions documented in one tracked source of truth.
- Least-privilege workflow permissions: top-level `contents: read` default, explicit minimal per-job permissions, write permission restricted to the smallest publish/attestation job, no unnecessary token persistence, and job separation so build/test jobs cannot publish or access signing secrets.
- Strict secret isolation: Apple signing/notary secrets remain scoped only to the fork release keychain step and never available to pull-request jobs, build/test steps, or job-level environments; fork release workflow remains non-PR-triggered.
- Build provenance for release artifacts where GitHub/platform support exists, using the official attestation mechanism pinned by SHA and a dedicated OIDC/permission scope; provenance generation must not weaken offline/unsigned fallback or expose secrets, and must fail closed when attestation is configured/expected but fails.
- Automated static supply-chain checks in `Tools/tests/test_ci_workflows.py` (and related fixture tests) that reject mutable action refs, over-broad permissions, secret leakage, unsafe workflow triggers, `continue-on-error`, and missing provenance/toolchain pinning; wired into CI and local documented commands.
- Documentation of the supply-chain policy: how pins are updated, how provenance is generated/verified, what happens where attestation is unsupported, and which parts remain fork-only versus upstream-ready.

### Out of Scope
- Purchasing paid GitHub/Apple plans, enabling GitHub Enterprise-only features, or requiring paid third-party services.
- Introducing external build systems, new runtime dependencies, or a full SBOM/signing framework beyond GitHub's supported provenance mechanism and existing checksums/project-updater signature work.
- Storing Apple Developer ID/notary credentials in repository files or printing them in logs; real signed releases remain externally blocked.
- Removing the existing scheduled sanitizer workflow, CI test coverage, privacy/license audits, or fork signed-release workflow behavior from Milestone 1.
- Changing repository visibility, branch protection, organization settings, or release publishing outside workflow files.

## Functional Behaviors (BDD)

### Requirement 1: Third-party automation and toolchains are pinned to immutable versions
**GIVEN** every GitHub Actions workflow file in `.github/workflows/`
**WHEN** the workflows are inspected or the supply-chain static test runs
**THEN** each external `uses:` reference resolves to a full 40-hex commit SHA (with an explanatory version comment) and no workflow references a mutable tag/branch such as `@v4`, `@stable`, `@main`, or a short SHA
**AND** CI Rust toolchain installation uses explicit pinned stable/nightly versions and targets recorded in `Tools/ci-toolchains.env` (no floating `stable` toolchain selection), and the static test fails non-zero naming any unpinned action/toolchain

**Uncertainty Level**: Known

### Requirement 2: Workflow permissions and signing secrets follow least privilege and isolation
**GIVEN** pull-request, push, tag, schedule, and dispatched workflow runs across all workflows
**WHEN** repository permissions and secret usage are evaluated for each job
**THEN** workflows declare top-level `permissions: contents: read` and every job requests only the minimum scopes it needs (for example publish alone gets `contents: write`, attestation alone gets `id-token`/`attestations`, PR jobs only read), and no job grants broad write scopes to build, test, sanitizer, or notice jobs
**AND** Apple signing/notary secrets are mapped only to the dedicated keychain preparation step of the non-PR fork release workflow, never at job/workflow level or in pull-request-triggered workflows, checkout jobs default to `persist-credentials: false` where write/publish credentials could be exposed, and the ephemeral signing keychain is always deleted in an `if: always()` cleanup step with no secret values echoed to logs

**Uncertainty Level**: Known

### Requirement 3: Build provenance is generated and verifiable for release artifacts where supported
**GIVEN** a release build (tag push or maintainer-dispatched fork release) on a repository/account that supports GitHub artifact attestations
**WHEN** release artifacts are built and before they are published
**THEN** the workflow generates build-provenance attestations for the final `.pkg`, `.dmg`, `SHA256SUMS.txt`, and release authenticity statement/signature assets (as applicable) using the official pin-SHA attestation action with only the required OIDC/attestation permissions, and the documented `gh attestation verify` procedure succeeds for the expected repository/workflow/commit/artifact digests
**AND** attestation runs only in trusted release contexts (never untrusted pull requests), fails closed and blocks publication if the attestation step is configured but fails, and where the platform/account cannot support attestations the workflow emits a visible honest notice and publishes no false provenance claim while still enforcing checksums/signing gates

**Uncertainty Level**: Exploratory

### Requirement 4: Supply-chain policy is continuously checked and documented while preserving fork/upstream boundaries
**GIVEN** a contributor or automated agent edits workflows, toolchain pins, or release scripts
**WHEN** the documented local checks and CI fixture suites run (`Tools/tests/test_ci_workflows.py`, release-pipeline fixture tests, privacy/upstream audit)
**THEN** tests reject mutable action references, unexpected permission escalation, secrets in PR-triggered workflows or logs, missing `if: always()` keychain cleanup, unsafe use of untrusted workflow inputs, `continue-on-error`, floating runner/toolchain versions, and missing provenance configuration, exiting non-zero with the offending file/job/action named
**AND** `README.md`/`README.en.md`/`CONTRIBUTING`/release documentation explain pinned-action updates, provenance verification commands, unsupported-platform behavior, and fork-only secret/channel boundaries without introducing fork-only tokens into upstream-ready files

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: pull requests (including fork PRs) never receive signing secrets or write tokens; `pull_request_target` workflows never check out untrusted PR head code and retain only the minimal comment permission they need; `GITHUB_TOKEN` defaults to read-only with job-level escalation only where publishing/attestation requires it; OIDC `id-token` and `attestations` write scopes are limited to the attestation job; no secret is passed through job/workflow env or `set -x` traces; workflow triggers are restricted to expected branches/tags/schedules and explicit guarded dispatch inputs.
- **Data boundaries**: pinned SHAs are full 40 lowercase hex characters; version comments are informational only and never consulted as the ref; toolchain versions/targets/runner labels are explicit and validated; attestation subject paths match only the intended final artifacts (`.pkg`, `.dmg`, `SHA256SUMS.txt`, signature/authenticity assets) and never include private keys, temporary keychains, logs, staging directories, or unrelated build caches; artifact names and tag inputs are validated/quoted before shell use.
- **External dependency anomalies**: action/commit unavailable, upstream GitHub repository renamed/deleted, GitHub Actions outage, OIDC/attestation service outage or rate limit, attestation backend unsupported for private/internal repos, runner image (`macos-15`) unavailable or changed behavior, Rust toolchain download failure or checksum mismatch, and artifact upload/download failures must fail visible non-zero checks where required; attestation unsupported may only degrade with an explicit documented honest notice and never silently claim provenance.
- **Abuse and invalid state transitions**: re-pointing a formerly trusted mutable action tag; supply-chain compromise of a third-party action; untrusted workflow input such as a tag string injected into shell/expressions; pull request attempting to modify workflows to gain write permissions or secrets; publishing artifacts without required attestation/checksum/signature verification; replacing a signed artifact with unsigned via `--clobber` without explicit signing-mode-change approval; leaking keychain/certificate material in logs or uploaded artifacts; removing the keychain cleanup `if: always()` step.
- **Failure handling**: static supply-chain test failures, pin mismatches, over-broad permissions, secret exposure, attestation failures, missing cleanup, and workflow syntax errors must exit non-zero and block PR/merge/release visibly; any workflow update must update the node/pin table, static tests, and documentation in the same change; a deliberate pin update must be reviewable and name the old/new SHA/version in the change; CI/local commands must work without secrets or live network corpus access in default PR mode.

## Clarification Questions

None open. The owner pre-authorized the recommended safe choices, recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: Scope and Fallback of Build Provenance Attestation
- **Background**: The proposal asks for "build provenance where the platform supports it". GitHub artifact attestations require public-repo/plan support and OIDC permissions, and the fork/upstream may differ in visibility or account features; adding an attestation action must not break the documented unsigned offline-friendly local build or leak fork secrets.
- **Impact**: Determines whether attestation is mandatory on all workflows or conditionally enabled with an honest fallback, and how release publishing behaves if the platform does not support it.
- **Recommendation**: Use the official GitHub build-provenance attestation action pinned to a full commit SHA, restricted to trusted release contexts (tag/dispatched fork release, not pull requests) with only `id-token: write`/`attestations: write`; fail closed if the attestation step is configured and errors, and emit a clear documented notice (without claiming provenance) if repository/account support is unavailable, keeping checksums and signing-mode gates mandatory.
- **Owner-Accepted Decision**: Generate verifiable attestations for final release artifacts where supported; fail closed on attestation errors; if unsupported by the repository/account, visibly note the limitation and continue with mandatory checksum/signing verification, documenting verification commands and the limitation.
- **Status**: Resolved — folded into Scope, Requirement 3, and Error/Edge external/failure handling; no open question.

### Resolved: Pinning Policy for Actions, Toolchains, and Runner Labels
- **Background**: Existing workflows use mutable references such as `actions/checkout@v4`, `dtolnay/rust-toolchain@stable`, and `actions/upload-artifact@v4`, while `Tools/ci-toolchains.env` already pins the sanitizer nightly and `macos-15` runner label. GitHub-hosted runner labels cannot be pinned to an arbitrary SHA.
- **Impact**: Determines how strict the static test is and what must change in all workflows and docs.
- **Recommendation**: Require full-SHA pins for every third-party action and explicit pinned Rust stable/nightly versions in `Tools/ci-toolchains.env`; keep only documented GitHub-managed runner labels (`macos-15`, `ubuntu-latest` as currently used) and forbid `*-latest` macOS labels; update pins deliberately with reviewable old/new evidence.
- **Owner-Accepted Decision**: Full-SHA action pins + explicit pinned toolchain versions in the single env source; documented runner labels allowed, mutable macOS `macos-latest` forbidden; static tests enforce both.
- **Status**: Resolved — folded into Scope, Requirements 1 and 4, and Error/Edge data/failure handling; no open question.

### Resolved: Fork-Only Secrets and Upstream-Ready Workflow Split
- **Background**: Milestone 1 established that fork secret names, fork channel wiring, and signed release keychain import stay fork-only/parameterized while repository-agnostic helpers remain upstream-ready; the privacy/upstream audit rejects fork tokens in upstream-ready files.
- **Impact**: Determines where least-privilege refactoring and attestation changes may live without contaminating upstream contributions.
- **Recommendation**: Keep signing-secret keychain preparation and fork publish wiring in `.github/workflows/ci-release-fork.yml` (allowlisted fork-only), keep the generic workflow and static tests repository-agnostic with only parameterized checks/no fork tokens, and update `Tools/audit-privacy-license.py` allowlists/tests if new fork-only lines are needed.
- **Owner-Accepted Decision**: Preserve the fork-only vs upstream-ready split; refactor fork workflow permissions/jobs inside the fork-only workflow and keep generic workflow/tests free of fork secret names and channel wiring.
- **Status**: Resolved — folded into Scope, Requirement 4, and Error/Edge authorization/failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `.github/workflows/ci-release.yml` — top-level `permissions: contents: read` (lines 16–18), jobs `build-and-test` (`actions/checkout@v4`, `dtolnay/rust-toolchain@stable`, `actions/upload-artifact@v4` lines 22–87), blocking `asan-c-abi` (89–103), `privacy-license-audit` (105–116), `publish-release` (`permissions: contents: write`, `actions/download-artifact@v4`, lines 118–185).
  - `.github/workflows/ci-release-fork.yml` — fork-only tag/dispatch release workflow; top-level `permissions: contents: read` (24–25), job `fork-release` with `permissions: contents: write` (30–31), unpinned `actions/checkout@v4` / `dtolnay/rust-toolchain@stable` (36, 43), step-scoped Apple secret mapping and ephemeral keychain (46–118), `if: always()` keychain cleanup (189–198), `inputs.tag` checkout/ref handling (33–36).
  - `.github/workflows/ci-sanitizers.yml` — scheduled TSan/Swift sanitizer workflow (triggers 1–10, `permissions: contents: read` 8–9, unpinned `actions/checkout@v4` 19/33, timeouts 15/29).
  - `.github/workflows/upstream-core-guard.yml` — existing example of pinned action (`actions/github-script@60a0d83039c74a4aee543508d2ffcb1c966a # v7.0.1`, line 17) and minimal per-job permissions (`contents: read` top-level, `pull-requests: write` job), triggered by `pull_request_target` without checkout.
  - `Tools/ci-toolchains.env` — pinned sanitizer nightly (`RUST_NIGHTLY="nightly-2026-12-30"`, `RUST_NIGHTLY_VERIFIED_VERSION="1.103.0-nightly"`, `SANITIZER_RUNNER_LABEL="macos-15"`), natural single source for pinned stable toolchain/targets.
  - `Tools/tests/test_ci_workflows.py` — existing static checks requiring `macos-15`, `timeout-minutes`, permissions, no `continue-on-error`/`macos-latest`/fork tokens in generic workflow, fork secret-step scoping, toolchain/env strings, sanitizer runner args (lines 37–184).
  - `Tools/audit-privacy-license.py` — upstream-token scan and allowlist (`FORBIDDEN_UPSTREAM_TOKENS`, `UPSTREAM_ALLOWLIST_EXACT`, lines ~80–120), which must remain consistent with any new fork-only workflow additions.
  - `Tools/release/render-release-notes.py`, `Tools/release/verify-signed-artifacts.sh`, `Tools/build-macos.sh` — release gates/checksums/signing-mode outputs referenced by workflow provenance/publish steps.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - All third-party actions except `actions/github-script` are currently referenced by mutable tags (`actions/checkout@v4`, `dtolnay/rust-toolchain@stable`, `actions/upload-artifact@v4`, `actions/download-artifact@v4`), and `dtolnay/rust-toolchain@stable` also implies a floating Rust stable version.
  - The fork workflow currently runs build, signing, verification, and publish in one `contents: write` job; build/test/checkout steps share the write token and job runs with write permission even before publishing. Pull-request workflow has no secrets and uses `contents: read`, which must remain so.
  - Fork signing secrets are already mapped only to the keychain step rather than job-level env, and cleanup uses `if: always()`; `test_ci_workflows.py` already enforces those properties and forbids `continue-on-error`, `macos-latest`, `--generate-notes`, and fork tokens in generic workflow.
  - `upstream-core-guard.yml` demonstrates the project's existing pinned-SHA pattern and minimal permission split; there is no attestation action or provenance verification step yet.
- **Official docs**:
  - GitHub Actions security hardening (pinning to full commit SHA, least privilege, `GITHUB_TOKEN`): https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions
  - GitHub Actions `permissions` syntax: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions
  - GitHub artifact attestations / build provenance: https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations
  - `actions/attest-build-provenance`: https://github.com/actions/attest-build-provenance
  - `gh attestation verify` CLI: https://cli.github.com/manual/gh_attestation_verify
  - OIDC token permissions: https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/about-security-hardening-with-openid-connect
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — CI supply-chain scope, constraints, error handling, success criteria.
  - `docs/plans/2026-12-31/keykeymac-hardening/release-trust/SPEC.md` — signing-mode gates, secret isolation, fork-only vs upstream-ready workflow boundary.
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md` — offline/privacy/license and upstream-token guardrails.
  - `README.md`, `README.en.md`, `CONTRIBUTING.en.md`, `docs/SYSTEM_KNOWLEDGE.md` — documented CI/local commands and contributor constraints.
