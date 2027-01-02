# Spec: Release Readiness, Honest Public Record, and Post-Merge Procedure

- **Date**: 2027-01-01
- **Feature**: Release Readiness, Honest Public Record, and Post-Merge Procedure
- **Batch**: keykeymac-m2 (group 7 of 7)

## Goal
Prepare the documentation, release notes/materials, verification record, and maintainer release procedure so the owner can cut a public fork release safely after review and merge, while stating honestly what remains externally blocked and delivering the milestone as one draft pull request only.

## Scope

### In Scope
- A complete, actionable maintainer release procedure (documentation in `docs/` and linked from contributor/release docs) covering prerequisites, version-consistency expectations, local and CI verification gates, draft-PR review/merge, tag creation and fork release workflow dispatch/execution, unsigned-versus-signed mode decision, artifact/checksum/authenticity-signature/provenance verification, release-notes rendering, clobber/re-release policy, rollback/hotfix handling, and post-release verification/announcement.
- Milestone-2 release-readiness documentation and draft/curated release materials that accurately describe the new protections (signed update authenticity/unsigned mode, owner-only local data, CI supply-chain/provenance, engine-boundary hardening, test infrastructure, platform/installer hardening), remove stale or overclaiming statements, and preserve the existing honest unsigned Gatekeeper/SHA-256 trust guidance until Apple credentials exist.
- Explicit public record of remaining external prerequisites and exclusions: Apple Developer Program/Developer ID/notarization credentials for real signed public artifacts, offline signing-key custody/rotation and its rollout state, the deliberately excluded upstream PR to `keithligh/KeyKeyMac` (and any shared-core upstream work), and maintainer-only release/tag steps not performed by the contributor.
- Delivery-boundary compliance: one draft pull request against `main` from `feature/keykeymac-m2-hardening` only (not merged), no version bumps, no tags, no GitHub Release creation, no ReleaseNotes release-time edits beyond the explicitly scoped release-readiness documentation, no fork-only secrets/URLs in upstream-ready files, and no unverified claims.
- Documentation consistency automation (`Tools/tests/test_release_docs.py` and related checks) extended to validate the release procedure links/commands, prerequisite/blocker statements, bilingual consistency, branch/PR/tag constraints, test counts/coverage claims, and stale-language regressions, wired into local and CI checks.

### Out of Scope
- Actually merging the draft pull request, creating a git tag, publishing a GitHub Release, or cutting any public release in this milestone.
- Purchasing Apple Developer credentials, obtaining real Developer ID certificates, notarizing artifacts, or executing the real signed public release.
- Submitting pull requests upstream to `keithligh/KeyKeyMac` (explicitly deferred/excluded) or `keithligh/KeyKeyWin` in this milestone.
- Bumping the application version or editing release-time version metadata (`EngineRust/Cargo.toml`, `Localization.appVersion`, `Info.plist`, `Distribution.xml`, build `VERSION`) as part of contributor work; maintainer handles versioning at release time.
- Writing a new marketing website, portfolio page, or non-repository release announcement channels; repository docs/release procedure/notes are the public record.
- Implementing the technical features of sibling specs (their requirements are referenced, not reimplemented here).

## Functional Behaviors (BDD)

### Requirement 1: Maintainer release procedure is complete, accurate, and executable
**GIVEN** the merged milestone on the fork's `main` branch and a maintainer preparing a public release
**WHEN** the maintainer follows the documented release procedure
**THEN** the procedure lists concrete prerequisites and exact commands that exist in the repository for verification (engine/ABI/Unicode tests, sanitizers, full unsigned package build, privacy/license/artifact audits, version consistency, fixture suites, sync-guard verifier, signing-mode selection), review/merge confirmation, tag creation, fork release workflow trigger/input/tag validation, pre-upload artifact/checksum/signature/provenance verification, curated release-notes rendering, and post-release verification
**AND** it explains failure/rollback/clobber handling (including the explicit signing-mode-change approval), states which steps are maintainer-only and must not be performed by contributors before merge, and documentation tests verify referenced scripts/paths/commands exist and stay aligned with CI workflows

**Uncertainty Level**: Known

### Requirement 2: Public documentation and release material tell the truth about M2 and remaining blockers
**GIVEN** `README.md`, `README.en.md`, `ReleaseNotes.md`, `CONTRIBUTING*`, `docs/SYSTEM_KNOWLEDGE.md`, and the prepared release-readiness/materials documentation
**WHEN** a user, contributor, reviewer, or maintainer reads the project record
**THEN** the documentation accurately describes the milestone's protections and behavior (signed update authenticity vs honest unsigned refusal, owner-only local data/migration, pinned CI/least privilege/provenance where supported, hardened engine boundary/threading, reliable tests/timeouts/truthful counts, guarded platform fallbacks and safe installer placement), removes stale/contradictory claims (for example ReleaseNotes stating 114 Rust tests instead of the actual 126+12+5, or describing the signed-update hook as inactive if it is now implemented), and preserves accurate unsigned Gatekeeper/SHA-256 verification instructions without claiming Apple validation
**AND** it plainly lists remaining external prerequisites/exclusions (Apple Developer Program and Developer ID/notarization credentials for signed public artifacts, offline signing-key custody/rotation, excluded upstream PR, maintainer release execution) and does not imply that a public signed release, tag, or merge has already happened

**Uncertainty Level**: Known

### Requirement 3: Delivery is one reviewable draft PR with clean boundaries and no premature release actions
**GIVEN** the completed milestone changes in the worktree on branch `feature/keykeymac-m2-hardening`
**WHEN** the draft pull request against `main` is prepared and checked
**THEN** exactly one draft PR exists/opens against `main` (not merged), its description summarizes the milestone, lists verification evidence/commands run, names new/changed docs and remaining external blockers, and contains no secrets, credentials, or fork-only tokens in upstream-ready files
**AND** no application version bump, git tag, GitHub Release, or contributor release-notes version change is included beyond the explicitly scoped release-readiness documentation; existing version-consistency, privacy/license, upstream-sync, and CI gates pass, and the branch contains no uncommitted release artifacts or generated build/private-key material

**Uncertainty Level**: Known

### Requirement 4: Release-readiness checks are automated and block drift
**GIVEN** future edits to documentation, release workflow/scripts, version metadata, trust-model claims, or blocker/prerequisite statements
**WHEN** the documented local checks and CI fixture suites run (including extended `Tools/tests/test_release_docs.py`, `test_config_version.py`, `test_render_notes.py`, `test_ci_workflows.py`, release-pipeline and sync-guard tests)
**THEN** the checks fail non-zero with the offending file/claim named if the release procedure references missing commands/files, documentation omits required remaining-prerequisite/blocker statements, bilingual READMEs disagree on required trust/verification instructions, stale test-count/trust-model language reappears, version metadata drifts, global Gatekeeper disabling is recommended, or the draft-PR/no-tag/no-version-bump boundary is violated
**AND** checks run in default unsigned PR CI without live network or secrets and are listed in the same local command documentation they verify

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: release/tag/publish operations are maintainer-only and require repository write permissions; contributor PRs and pull-request workflows never get release secrets or publish rights; signing private keys/Apple credentials never appear in docs, PR descriptions, logs, or artifacts; fork-only secret names/URLs stay out of upstream-ready files; the draft PR is opened by the authorized fork maintainer path only and is never auto-merged.
- **Data boundaries**: documentation claims must match exact versions/artifact names/checksums/test counts and not contain stale version download URLs or changed counts; release procedure commands must use safe quoting/allowlisted inputs and not expose host paths; release notes artifacts must be rendered from curated `ReleaseNotes.md` with mode notice; generated build/dist/temp files and generated config/key files must not be committed; external links/anchors must be valid in both README languages.
- **External dependency anomalies**: GitHub API/CLI outage or rate limits during PR/tag/release inspection, missing `gh` authentication, workflow dispatch rejection/missing tag, attestation/signing platform unavailable, Apple credentials still missing, or upstream repository unavailable when discussing pending upstream contributions must not corrupt readiness docs or cause premature alternate release actions; procedure must say how to stop and resume safely; documentation must not claim an action completed if the external call failed.
- **Abuse and invalid state transitions**: accidentally bumping version or editing release-time metadata in the contributor PR; creating a tag/release before merge; pushing generated keys/secrets/build artifacts; drafting conflicting signed claims for unsigned artifacts; opening the PR as ready-for-review/non-draft or merging it; publishing release notes without curated content/mode notice; force-pushing/rewriting tags; or having documentation/tests claim a test suite runs when it was removed from CI must be prevented or caught by review/checks.
- **Failure handling**: any failing verification gate, documentation-consistency test, version mismatch, missing prerequisite/blocker disclosure, missing procedure command, expired/missing credentials warning, or release-workflow failure must stop the release path visibly and be recorded honestly in the PR/release record; procedure must include recovery steps without leaving partial public releases; documentation/tests must be updated in the same change whenever behavior, commands, counts, signing/trust mode, or remaining blockers change.

## Clarification Questions

None open. The owner pre-authorized the recommended safe choices, recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: Preparing Release Notes Without Violating the No-Version-Bump / No-Release-Notes-Edit Rule
- **Background**: `CONTRIBUTING.en.md`/`AGENTS.md` forbid contributor version bumps and `ReleaseNotes.md` edits before maintainer release time, while this milestone explicitly scopes release-readiness documentation/release notes and the current notes contain stale claims (114 Rust tests, inactive signature hook language).
- **Impact**: Determines whether M2 changes `ReleaseNotes.md` now, only adds a draft/checklist, or leaves corrections to the maintainer.
- **Recommendation**: Treat truthful documentation/test-count/trust-model corrections and a maintainer-ready release-notes draft/checklist as scoped release-readiness documentation without bumping the version or creating release-time version sections/tags; keep final curated release-note publication and version bump for the maintainer at release time.
- **Owner-Accepted Decision**: Update documentation and release-readiness/release-notes draft materials truthfully as scoped work without version bumps, tags, or release publication; maintainer finalizes release notes/version at release time.
- **Status**: Resolved — folded into Scope (In/Out), Requirements 2 and 3, and Error/Edge failure handling; no open question.

### Resolved: Handling Externally Blocked Items in the Public Record
- **Background**: Real signed/notarized public distribution remains blocked on a paid Apple Developer account and credentials, and the proposal explicitly excludes upstream PR submission; the owner still wants a public record ready for a fork release after merge.
- **Impact**: Determines how strongly docs/PR description separate "implemented and ready" from "remaining external prerequisite".
- **Recommendation**: State both as explicit, prominent remaining external prerequisites/exclusions in the release procedure, release-readiness docs, README trust section, and draft PR description; do not imply signed/notarized artifacts, upstream contribution, or a released/tagged milestone have occurred; keep unsigned fork-release path runnable and honest.
- **Owner-Accepted Decision**: Clearly disclose Apple credentials/notarization, offline signing-key rollout/custody, and the excluded upstream PR as remaining external items; proceed with draft PR and documented unsigned-capable release procedure only.
- **Status**: Resolved — folded into Scope, Requirements 2 and 3, and Error/Edge external/failure handling; no open question.

### Resolved: Publication Channel of the Release Procedure
- **Background**: The repo currently documents build/verification/release notes in `README.md`/`README.en.md` and `docs/SYSTEM_KNOWLEDGE.md`, with no dedicated release-procedure document identified in the exploration.
- **Impact**: Determines where maintainers and reviewers find the procedure and how tests verify links/commands.
- **Recommendation**: Add a dedicated repository document under `docs/` (for example `docs/RELEASE_PROCEDURE.md`) with concise bilingual-aware checklists/commands, link it from READMEs/CONTRIBUTING, and have `Tools/tests/test_release_docs.py` validate its links/commands and required prerequisite disclosures.
- **Owner-Accepted Decision**: Add a dedicated `docs/` release-procedure document linked from contributor/README docs, with automated link/command/blocker consistency checks.
- **Status**: Resolved — folded into Scope, Requirements 1 and 4, and References; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `README.md`, `README.en.md` — download/install/Gatekeeper/SHA-256 trust model, build/test commands, release trust section (lines ~100–145, 240–330), signed/unsigned status, upstream links.
  - `ReleaseNotes.md` — curated bilingual notes with current unsigned notice/commands (lines 1–55; stale 114-test claims at lines 29/39).
  - `CONTRIBUTING.md`, `CONTRIBUTING.en.md`, `AGENTS.md` — contributor boundaries (no version bumps, release notes edits, tags/releases; read-only downstream core; local build/test quickstart; attribution policy).
  - `docs/SYSTEM_KNOWLEDGE.md` — platform/installer/privacy/sync truths and reader references that release docs must remain consistent with (currently no dedicated release-procedure doc exists).
  - `.github/workflows/ci-release.yml` — generic unsigned CI/release pipeline (test jobs, blocking ASan, privacy/license audit, publish/render release notes flow lines 1–185).
  - `.github/workflows/ci-release-fork.yml` — fork-only signed release workflow (tag/dispatch triggers, inputs `tag`/`allow_signing_mode_change`, keychain preparation, build/verify, publish/clobber guard, cleanup, lines 1–198).
  - `Tools/build-macos.sh` — canonical local build/package/install commands, signing-mode gates, verification helper call, checksum/mode output (lines 1–422).
  - `Tools/release/render-release-notes.py`, `Tools/release/verify-signed-artifacts.sh`, `Tools/release/notarize-and-staple.sh`, `Tools/release/sign-installer.sh` — release-note rendering and signing/verification helpers referenced by the procedure.
  - `Tools/check-version-consistency.py` — canonical version checks across `EngineRust/Cargo.toml`, `Localization.swift`, Info.plists, `Distribution.xml`, README badges/download URLs/release notes/artifacts (~313 lines).
  - `Tools/tests/test_release_docs.py` — existing release-doc consistency checks (README/ReleaseNotes/installer HTML/renderer/release channel, lines 1–500), `Tools/tests/test_ci_workflows.py`, `Tools/tests/test_config_version.py`, `Tools/tests/test_render_notes.py`, `Tools/tests/test_release_pipeline.sh`, `Tools/verify-sync-guards.py`.
  - `Tools/audit-privacy-license.py` — privacy/license/upstream-token audit referenced by release procedure and CI.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - Repository docs provide detailed trust-model/verification sections and contributor rules, but no single release-procedure document covering post-merge maintainer steps, tag/workflow dispatch, provenance/signature verification, rollback, and external blockers; READMEs/CONTRIBUTING contain partial commands.
  - `ReleaseNotes.md` is currently aligned to v1.1.3 and still reports 114 Rust unit tests while the actual suite has 126 unit + 12 ABI + 5 Unicode tests; release notes also describe the earlier checksum-only/detached-signature-hook status, which will need truthful update once M2 signing lands.
  - Current branch is `feature/keykeymac-m2-hardening` with prior Milestone 1 merged via PR #1; the M2 plan/proposal lives under `docs/plans/2027-01-01/keykeymac-m2/`; version consistency spans `EngineRust/Cargo.toml`, `MacOS/Shared/Localization.swift` (`1.1.3`), both Info.plists, `Packaging/macOS/Distribution.xml`, README badges/download URLs, and release notes.
  - `Tools/tests/test_release_docs.py` already enforces honest Gatekeeper/SHA-256 instructions, README parity tokens, installer HTML consistency, renderer behavior, and fork channel config; it is a natural place to extend checks for the release procedure, blockers, and stale claims.
- **Official docs**:
  - GitHub draft pull requests: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests
  - GitHub Releases and `gh release` CLI: https://cli.github.com/manual/gh_release and https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository
  - GitHub artifact attestation verification (`gh attestation verify`): https://cli.github.com/manual/gh_attestation_verify
  - Apple notarization prerequisites (Developer ID credentials): https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
  - Semantic Versioning 2.0.0 (versioning expectations for maintainer release): https://semver.org/
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — release-readiness/public-record scope, success criteria, constraints, explicitly excluded items.
  - `docs/plans/2027-01-01/keykeymac-m2/{updater-signed-manifest,data-permissions,ci-supply-chain,ffi-contract,test-infrastructure,platform-and-installer-hardening}/SPEC.md` — sibling M2 behaviors whose truthful documentation/release evidence this spec coordinates.
  - `docs/plans/2026-12-31/keykeymac-hardening/release-trust/SPEC.md` — prior honest unsigned release trust contract and signing enablement path.
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md` — fork/upstream documentation and token-boundary rules.
  - `AGENTS.md`, `CONTRIBUTING.en.md`, `docs/SYSTEM_KNOWLEDGE.md` — contributor restrictions, attribution, and release-relevant platform facts.
