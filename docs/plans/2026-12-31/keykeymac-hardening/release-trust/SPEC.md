# Spec: Release Trust, Honest Unsigned Distribution, and Ready Signing Path

- **Date**: 2026-12-31
- **Feature**: Release Trust and Signing/Notarization Readiness
- **Batch**: keykeymac-hardening (group 2 of 4)

## Goal
Make every release artifact honest about its unsigned/unnotarized status while keeping a verified, ready-to-enable Apple signing and notarization path in local builds and CI, and give users actionable independent SHA-256, Gatekeeper, source-build, and trust-model guidance.

## Scope

### In Scope
- Secure, documented local build behavior for both the default unsigned/ad-hoc mode and the future signed/notarized mode (Developer ID Application, Developer ID Installer, notarytool profile, stapling and verification).
- In signed mode, both `.pkg` and `.dmg` must pass signature, notarization-ticket, stapling, and Gatekeeper assessment checks before upload; in unsigned mode those signing checks are skipped while the artifacts carry an honest unsigned/unnotarized notice.
- CI release pipeline support for secret-gated signed/notarized builds, required verification gates, and a clear unsigned fallback that never silently claims authenticity; the fork workflow owns certificate/secret import and fork publish-channel wiring, while repository-agnostic signing/verification improvements remain upstream-PR ready and no-op without credentials.
- Publishing curated `ReleaseNotes.md` with a generated signing-status/unsigned notice prepended and an optional auto-generated comparison footer.
- Honest README, release-notes, installer-facing, and release-artifact labeling of unsigned/unnotarized status and the Gatekeeper consequence.
- User-facing independent SHA-256 verification instructions, Gatekeeper handling guidance, source-build alternative, and an explicit trust-model statement for the current unsigned release and the future signed path.
- Version/artifact consistency and pre-publication verification for `.pkg`, `.dmg`, and `SHA256SUMS.txt`.

### Out of Scope
- Purchasing an Apple Developer Program membership or provisioning real Developer ID/notarization credentials in this milestone.
- Publishing a notarized public release now.
- Putting fork-specific secret import, fork secret names, or fork publish-channel wiring into an upstream PR to `keithligh/KeyKeyMac`; those stay fork-only or parameterized.
- Replacing the `.pkg`/`.dmg` packaging architecture or adding auto-update/background network behavior.
- Changing the MIT license, project ownership, or distribution channels outside GitHub Releases and source builds.
- Reworking the installer deployment mechanics documented in `docs/SYSTEM_KNOWLEDGE.md`.

## Functional Behaviors (BDD)

### Requirement 1: Build supports honest unsigned default and fail-closed signed/notarized mode
**GIVEN** a clean repository checkout and the documented macOS/Rust prerequisites
**WHEN** `./Tools/build-macos.sh --package` runs with no Apple signing variables
**THEN** it completes successfully in the documented unsigned/ad-hoc mode, produces `.pkg`, `.dmg`, and `SHA256SUMS.txt` whose digests verify, and emits a visible notice that the artifacts are unsigned/unnotarized
**AND** when the complete consistent set of signing and notarization variables is supplied, the build performs the full inside-out hardened-runtime signing of both bundles, installer signing, notarization, stapling, and post-staple verification of both the `.pkg` and `.dmg` (signature verification, notarization-ticket/stapler validation, and Gatekeeper assessment), and fails non-zero on any partial/inconsistent configuration, invalid or expired certificate, notarization rejection, unreachable service, missing staple, failed Gatekeeper assessment, or failed verification instead of silently degrading to unsigned output

**Uncertainty Level**: Known

### Requirement 2: CI release pipeline gates signed mode on secrets and verifies before publishing
**GIVEN** the repository CI workflow runs on pull requests, main pushes, and version tags
**WHEN** the release build and publish jobs execute
**THEN** test jobs run without access to signing secrets and block release publication on any failing existing or new QA check; the fork workflow owns certificate/secret import inside an ephemeral job environment and fork publish-channel wiring, detects whether signing secrets are configured, verifies signatures, notarization tickets, stapling, and checksums of both `.pkg` and `.dmg` before upload in signed mode (skipping signing checks in unsigned mode), and publishes no artifact when any verification fails
**AND** if signing secrets are absent it still produces and publishes unsigned/unnotarized artifacts with a clear unsigned release notice, without failing for lack of credentials and without printing, persisting, or leaking any secret material, while repository-agnostic signing/verification helpers remain upstream-ready and no-op without credentials

**Uncertainty Level**: Known

### Requirement 3: Public release materials state unsigned status honestly
**GIVEN** a public release produced without Apple Developer credentials
**WHEN** a user reads `README.md`, `README.en.md`, `ReleaseNotes.md`, the GitHub Release page, or installer-facing text
**THEN** each states that the artifacts are unsigned/unnotarized (ad-hoc signed), that macOS Gatekeeper will warn, and that the trust anchor is the source repository plus an independently verified SHA-256, without implying Apple validation or notarization
**AND** published release notes come from curated `ReleaseNotes.md` with a generated signing-status/unsigned notice prepended and an optional auto-generated comparison footer, without losing the curated bilingual download/checksum content
**AND** when a future signed/notarized build is published, the release materials distinguish it accurately from unsigned builds and do not carry stale unsigned warnings for signed artifacts

**Uncertainty Level**: Known

### Requirement 4: Independent verification, Gatekeeper, and source-build instructions are complete and bilingual
**GIVEN** a user has downloaded a release from GitHub Releases
**WHEN** the user follows the documented installation guidance
**THEN** the documentation gives copy-pasteable commands to obtain `SHA256SUMS.txt`, verify the downloaded file with `shasum -a 256` (including `shasum -a 256 -c SHA256SUMS.txt`), explains what a match and a mismatch mean, tells the user not to install on mismatch, and explains Gatekeeper warning handling (right-click Open, System Settings Open Anyway, or clearing quarantine only after verifying the checksum) without recommending disabling Gatekeeper globally
**AND** it documents the prerequisites and exact build/install-from-source commands (`./Tools/build-macos.sh --package`, `--install-user`) as an alternative, with equivalent content in both README languages

**Uncertainty Level**: Known

### Requirement 5: Trust model and signed-release enablement path are explicit
**GIVEN** a contributor, auditor, or maintainer reading the project documentation
**WHEN** they look for the project's trust model and how to enable signed releases later
**THEN** the documentation explains the current unsigned trust model and its limits (no Apple identity, Gatekeeper warning expected, checksum and updater same-channel caveat, how to verify independently), describes what Developer ID signing and notarization would add, lists the required local build variables and CI secrets plus the expected signature/notarization/stapling/Gatekeeper verification outcomes for both `.pkg` and `.dmg`, clarifies that the fork workflow owns secret import and fork publish-channel wiring while upstream PRs carry only repository-agnostic helpers, and keeps these statements consistent across READMEs, release notes, and CI output

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: signing certificates, private keys, notary credentials, and API tokens come only from local environment or CI secrets, never from repo files, build logs, artifacts, or release notes; pull requests, including fork PRs, must not receive signing secrets; only trusted tag/main workflows may publish; workflow permissions stay least-privilege except the publish job; ephemeral keychains must be deleted after the job.
- **Data boundaries**: version/tag consistency across `EngineRust/Cargo.toml`, `Tools/build-macos.sh` `VERSION`, `MacOS/IME/Info.plist`, `MacOS/Preferences/Info.plist`, `MacOS/Shared/Localization.appVersion`, release filenames, `SHA256SUMS.txt`, and release notes must be validated before publishing; stale `dist/` artifacts must be removed before packaging; `SHA256SUMS.txt` must cover exactly the final `.pkg` and `.dmg`; DMG contents must include the `.pkg`, uninstaller, READMEs, license, and third-party notices; nonexistent or extra artifacts and checksum lines must fail the release gate.
- **External dependency anomalies**: Apple notary service timeouts/outage/rejection, invalid or expired Developer ID certificates, team-ID mismatch, locked or missing keychain profile, unavailable `xcrun`/`notarytool`/`stapler`/`productsign`, `hdiutil` failures, GitHub API outages or rate limits during release creation, and partial secret configuration (for example installer certificate without application certificate or notary profile without certificates) must fail signed mode loudly and visibly; unsigned mode must still build offline from source inputs without contacting external corpora when `--from-source-only` is used.
- **Abuse and invalid state transitions**: an unsigned artifact must never be labeled signed or notarized; a signed build missing a stapled ticket or failing signature/notarization verification must not be uploaded; a credential leak in logs must be treated as a release blocker; publishing a tag whose version does not match artifacts must fail; re-uploading with `--clobber` must not silently replace an already-published signed artifact with an unsigned one or vice versa without a clear status notice; release builds from untrusted pull requests must not publish; builds must not degrade to ad-hoc signing when signing was requested.
- **Failure handling**: every signing/notarization/verification/checksum failure exits non-zero and stops packaging/publishing with an actionable message that contains no secret values; failed jobs leave no partial artifacts in `dist/` or on the GitHub Release; signed mode requires both the final `.pkg` and final `.dmg` to pass signature, notarization-ticket, stapling and Gatekeeper assessment checks, and any missing/failing check for either artifact blocks upload (never only staging folders); unsigned mode skips signing checks but still verifies structure and checksums and publishes the unsigned notice; release notes left uncurated, missing the generated signing-status notice, or inconsistently labeled fail the release check; documentation must be updated in the same change whenever behavior or credential setup changes.

## Clarification Questions

None open. All previously raised questions were reviewed by the owner and accepted on 2026-12-31; the accepted decisions are recorded here for traceability and folded into Scope, BDD and Error cases above.

### Resolved: Where the Future Signing/Notarization Path Is Wired
- **Owner-Accepted Decision**: The fork workflow owns certificate/secret import and fork publish-channel wiring; upstream PRs carry only repository-agnostic signing/verification improvements that no-op without credentials.
- **Status**: Resolved — folded into Scope (In/Out of Scope), Requirement 1, 2 and 5, and Error/Edge authorization boundaries; no open question.

### Resolved: Release-Notes Source and Publication Flow
- **Owner-Accepted Decision**: Publish curated `ReleaseNotes.md` for tagged releases with a generated signing-status/unsigned notice prepended from the actual build mode and an optional auto-generated comparison footer; auto-generated-only notes with a templated notice were rejected.
- **Status**: Resolved — folded into Scope, Requirement 3, and Error/Edge failure handling; no open question.

### Resolved: Signed/Notarized Release Verification Scope
- **Owner-Accepted Decision**: Both `.pkg` and `.dmg` must pass signature, notarization-ticket, stapling and Gatekeeper assessment checks before upload in signed mode; those signing checks are skipped in unsigned mode.
- **Status**: Resolved — folded into Scope, Requirement 1, 2 and 5, and Error/Edge external dependency/failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `Tools/build-macos.sh` — `VERSION` (line 8), `SHARED_SRCS`/`IME_SRCS`/`PREFS_SRCS` (lines 74-100), signing block (`APPLE_DEV_ID_APP` ad-hoc vs Developer ID, lines 182-190), `codesign --verify --deep --strict` (line 190), `APPLE_DEV_ID_INSTALLER`/`APPLE_NOTARY_PROFILE` productsign/notarytool/stapler flow (lines 298-335), `.pkg`/`.dmg` packaging and `SHA256SUMS.txt` (lines 255-341), offline firewall and path-hygiene checks (lines 193-204).
  - `.github/workflows/ci-release.yml` — 94-line workflow: triggers, `build-and-test` job, `publish-release` job, `gh release upload --clobber` / `--generate-notes` (lines 88-92), current absence of signing secret wiring and post-sign verification.
  - `README.md`, `README.en.md` — download table, Gatekeeper note, update/verification claims, signed-build command example.
  - `ReleaseNotes.md` — bilingual release notes and download/checksum section.
  - `Packaging/macOS/Resources/*/lproj/Welcome.html` / `Conclusion.html`, `Packaging/macOS/Distribution.xml` — installer-facing claims and package metadata.
  - `MacOS/Shared/Localization.swift` (`appVersion`, GitHub URLs), `MacOS/IME/Info.plist`, `MacOS/Preferences/Info.plist`, `EngineRust/Cargo.toml` — version sources that must remain aligned.
  - `docs/SYSTEM_KNOWLEDGE.md` — installer/package constraints and prohibited postinstall behaviors that must not be regressed by signing changes.
- **CodeGraph exploration findings**:
  - `KeyKeyLocalization.appVersion` is a hardcoded `1.1.3` constant in `MacOS/Shared/Localization.swift:6-11`, mirrored by `VERSION="1.1.3"` in `Tools/build-macos.sh`; CodeGraph shows no single shared version source between Swift and the shell build, which is a calibration constraint for release-consistency checks.
  - `MacOS/Tests/KeyKeyMacTests.swift` already asserts the hardcoded `appVersion == "1.1.3"` and audits packaging/uninstall contracts, so version-consistency changes must update those tests.
- **Official docs**:
  - Apple notarization and stapling: https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
  - Apple Gatekeeper user guidance: https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac
  - GitHub CLI release upload/notes: https://cli.github.com/manual/gh_release_create
- **Related project context files**:
  - `docs/plans/2026-12-31/keykeymac-hardening/PROPOSAL.md` — constraints, budget, release honesty and success criteria.
  - `docs/plans/2026-12-31/keykeymac-hardening/release-trust/SPEC.md` — this spec; owner-accepted clarifications are folded into Scope, BDD and Error cases on 2026-12-31.
  - `docs/SYSTEM_KNOWLEDGE.md` — packaging, postinstall, and offline firewall contracts.
