# Spec: Updater Verification Hardening

- **Date**: 2026-12-31
- **Feature**: Updater Verification Hardening
- **Batch**: keykeymac-hardening (group 1 of 4)

## Goal
Make the manual in-app update check trustworthy enough for an unsigned open-source distribution by rejecting unverifiable or tampered releases, matching the update channel to the installed build, and explaining every rejection in plain language without ever partially installing a failed download.

## Scope

### In Scope
- Strengthening release metadata, asset provenance, `SHA256SUMS.txt` parsing, and installer download verification in `KeyKeyUpdateChecker` and its Preferences UI callers.
- Unsigned-channel trust anchor = defense-in-depth now: strict manifest parsing, expected owner/repository/tag path validation, mandatory equality with the GitHub API's `sha256` asset digest when GitHub supplies it, and a user-visible verified digest; no separate project signing key is introduced in this milestone, but a documented design hook is left for a future detached signature, and the remaining same-channel limitation is stated honestly in the trust-model documentation.
- Binding each build to a single build-time configured release channel per repository: fork builds target `HarryW00/KeyKeyMac`, upstream builds target `keithligh/KeyKeyMac`, and metadata/assets must match that configured owner/repository/tag; there is no runtime user-selectable channel.
- Localized, actionable failure messages and a clear verified-state summary: show the verified SHA-256 and asset name first and require an explicit "Open Installer" user action, with no automatic opening.
- Retaining the existing security limits (HTTPS-only GitHub host allowlist, redirect cap, JSON/manifest size cap, installer size cap, metadata-only update check).

### Out of Scope
- Buying an Apple Developer Program membership or obtaining Developer ID/notarization credentials.
- Implementing or custodying a project-held signing key (Ed25519/minisign) or detached signature verification in this milestone; only the documented future hook and honest trust-model limitation are in scope.
- Making the update channel runtime user-selectable or auto-discovered from an untrusted source.
- Automatic background update checks, silent self-update, automatic opening of the installer, or replacing the installer package format.
- Adding any network capability to `KeyKey.app` (the IME). Only the separate `KeyKeyPreferences.app` may perform user-initiated update checks.
- Introducing a hosted update service or third-party app-casting framework beyond the existing GitHub Releases channel.

## Functional Behaviors (BDD)

### Requirement 1: Strict, unambiguous checksum manifest acceptance
**GIVEN** the user has a verified release candidate and chooses to download and verify its installer
**AND** the app fetches the release's `SHA256SUMS.txt`
**WHEN** the app looks up the expected digest for the selected asset filename
**THEN** it accepts only a manifest that is UTF-8, within the manifest size cap, and contains exactly one unambiguous entry for the exact selected asset filename whose digest is exactly 64 hexadecimal characters
**AND** it rejects a manifest with a missing entry, malformed or non-hex digest, duplicate or conflicting entries for the same filename, path-like asset names, oversized content, or invalid encoding, returning a verification failure before any installer bytes are downloaded or opened

**Uncertainty Level**: Known

### Requirement 2: Release metadata and asset provenance validation
**GIVEN** the app queries the configured release channel
**WHEN** the release metadata and its assets are evaluated
**THEN** the app requires the release to belong to the configured owner/repository, selects a deterministic installer asset for the newer release version (preferring the `.pkg` over the `.dmg` when both exist, with the exact `SHA256SUMS.txt` companion), and requires every download URL to be HTTPS on an allowlisted GitHub release/asset host and under the expected owner/repository/tag path
**AND** if the release exposes a GitHub asset digest (`sha256:...`), the app requires it to equal the accepted `SHA256SUMS.txt` digest, and it rejects missing checksum assets, mismatched version/filename/tag data, off-host redirects, or redirect chains that exceed the hop cap, with no partial file created

**Uncertainty Level**: Known

### Requirement 3: Verified installer staging and fail-closed download handling
**GIVEN** valid release metadata and an accepted checksum entry
**WHEN** the app downloads the installer bytes
**THEN** it enforces a non-empty payload within the installer size cap, computes the SHA-256 digest, and requires an exact match with the accepted manifest digest (and with the GitHub API digest when present)
**AND** on success it writes the installer atomically into a unique staging location with restrictive permissions and reports the verified SHA-256 and asset name without opening the installer, requiring a separate explicit "Open Installer" user action; on any mismatch, empty/oversized payload, HTTP error, cancellation, or write error it leaves no installer in staging, opens nothing, and reports failure

**Uncertainty Level**: Known

### Requirement 4: Plain-language, localized verification results and failure guidance
**GIVEN** an update check or download-and-verify operation completes in any supported UI language (zh-HK, zh-CN, en)
**WHEN** the Preferences UI renders its status
**THEN** success shows that SHA-256 verification passed with the verified digest and asset name, and every failure shows a localized message that names the failure class (network/HTTP, missing or malformed checksum, checksum mismatch, untrusted or mismatched source, size limit, disk/write failure) plus an actionable next step such as retrying, opening the release page to verify manually, or building from source
**AND** technical detail may be shown only as secondary detail, a failed or cancelled operation never displays a success state and never opens the installer, a verified result shows the SHA-256 and asset name first and requires an explicit "Open Installer" click (never auto-open), and cancelling returns the UI to an idle state with staged artifacts removed

**Uncertainty Level**: Known

### Requirement 5: Update channel matches the installed build's provenance
**GIVEN** a build is produced for the fork (`HarryW00/KeyKeyMac`) or for upstream (`keithligh/KeyKeyMac`)
**WHEN** the build is configured and the user triggers an update check in that build
**THEN** the update channel is a build-time configuration with a safe default per repository (`HarryW00/KeyKeyMac` for fork builds, `keithligh/KeyKeyMac` for upstream builds), and the build rejects missing or malformed channel configuration rather than falling back to a different repository
**AND** the build queries only its configured owner/repository/tag channel and rejects release metadata or asset URLs that belong to a different owner/repository/tag; a fork build never silently accepts an upstream release as its update, an upstream-ready build continues to target upstream, there is no runtime user-selectable channel, and the effective channel is visible in build/release documentation

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: update networking remains exclusively in `KeyKeyPreferences.app` and never in the IME target; no startup, background, or periodic checks; an update check must be user-initiated; download URLs and every redirect hop must be HTTPS on the allowlisted GitHub hosts and expected owner/repo/tag; off-host, plain-HTTP, `file:`, or custom-scheme URLs fail closed. The unsigned-channel trust anchor is defense-in-depth on the GitHub release channel (strict manifest + owner/repository/tag validation + API digest equality when supplied), not independent project-key authenticity; documentation must state the remaining same-channel limitation and the future detached-signature hook, and the app must not claim Apple-validated or project-key-authenticated status.
- **Data boundaries**: build-time channel configuration must provide exactly one valid GitHub owner/repository (and expected release tag pattern/version relationship), rejecting missing, empty, malformed, or mismatched values; `SHA256SUMS.txt` over 1 MiB, non-UTF-8 bytes, BOM/CRLF/star-prefixed entries, whitespace-only lines, 63/65-character digests, non-hex characters, duplicate filenames with the same or different hashes, and filenames containing `/`, `\`, `..`, or query-like characters must be rejected; release JSON over 1 MiB, missing `tag_name`, non-array `assets`, missing `SHA256SUMS.txt`, release with only `.dmg` or only `.pkg`, and asset names not matching the release version must be handled deterministically; installer payloads that are empty, truncated, over 128 MiB, or change between metadata fetch and download must fail; staging filenames must be path-safe.
- **External dependency anomalies**: GitHub API 401/403/429 rate limiting, 404, 5xx, TLS/DNS failure, timeout at request/resource limits, offline machine, truncated response body, redirect loop or more than the allowed hops (including hop accounting reset per transfer), missing GitHub API digest on older releases, API digest disagreeing with the manifest, and notarization/CDN object replacement must all surface as clear failures with no partial install.
- **Abuse and invalid state transitions**: repeated clicks on Check for Updates or Download & Verify; starting a new check while a download is in progress; cancelling mid-metadata or mid-download; stale release metadata reused with a different release's URLs; replaying a valid checksum for a different asset filename; equal or lower version tags; malformed tags such as `v../../1.0`; and a release whose checksum file matches a different version must all be rejected or safely superseded with deterministic UI state.
- **Failure handling**: disk-full or permission errors during atomic staging write, temporary-directory leftovers, failed `NSWorkspace` open after explicit user action, cancellation races, and app quit during download must leave no partial installer, no success indicator, and no retained staging artifacts; a verified result must not auto-open and must remain actionable until the user either clicks "Open Installer" or cancels; error messages must not leak credentials or session tokens and must remain actionable in all three locales.

## Clarification Questions

None open. All previously raised questions were reviewed by the owner and accepted on 2026-12-31; the accepted decisions are recorded here for traceability and folded into the Scope, BDD and Error cases above.

### Resolved: Verification Trust Anchor for an Unsigned Release Channel
- **Owner-Accepted Decision**: Defense-in-depth on the unsigned channel now — strict `SHA256SUMS.txt` parsing, expected owner/repository/tag path validation, mandatory equality with the GitHub API `sha256` asset digest when supplied, and a user-visible verified digest; no separate project signing key in this milestone, but leave a documented hook for a future detached signature and state the remaining same-channel limitation honestly in trust-model documentation.
- **Status**: Resolved — folded into Scope (In/Out of Scope), Requirement 1/2/3, and Error/Edge authorization boundaries; no open question.

### Resolved: Update Channel Identity for Fork Builds
- **Owner-Accepted Decision**: Update channel is build-time configured per repository: fork builds target `HarryW00/KeyKeyMac`, upstream builds target `keithligh/KeyKeyMac`; metadata/assets must match the configured owner/repository/tag; no runtime user-selectable channel.
- **Status**: Resolved — folded into Scope, Requirement 2 and Requirement 5, and Error/Edge data boundaries; no open question.

### Resolved: User Confirmation Before Opening a Verified Installer
- **Owner-Accepted Decision**: Show the verified SHA-256 and asset name first and require an explicit "Open Installer" action; never auto-open the installer.
- **Status**: Resolved — folded into Scope, Requirement 3 and Requirement 4, and Error/Edge failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `MacOS/Preferences/UpdateChecker.swift` — `KeyKeyUpdateChecker`, `GitHubRedirectGuard`, `checkLatestRelease()`, `downloadAndVerifyInstaller()`, status enum, size caps, host allowlist, SHA-256 verification and staging.
  - `MacOS/Preferences/PreferencesStore.swift` — `triggerManualUpdateCheck()`, `downloadAndInstallVerifiedUpdate()`, `cancelUpdateOperation()`, `updateStatus` state, current auto-open behavior.
  - `MacOS/Preferences/PreferencesTabsExtra.swift` — `updateStatusView`, update/check/download/cancel controls and localized strings.
  - `MacOS/Shared/Localization.swift` — hardcoded `githubReleasesPageURL` / `githubReleasesApiURL` and trilingual localization helpers.
  - `Tools/build-macos.sh` — `PREFS_SRCS` list separating updater sources from the IME target and existing packaging/checksum generation.
  - `docs/plans/2026-12-31/keykeymac-hardening/PROPOSAL.md` — confirmed scope, error handling and trust constraints.
  - `docs/plans/2026-12-31/keykeymac-hardening/updater-hardening/SPEC.md` — this spec; owner-accepted clarifications are folded into Scope, BDD and Error cases on 2026-12-31.
- **CodeGraph exploration findings**:
  - 49 indexed files, 2,155 nodes, 14,376 edges; `KeyKeyUpdateChecker` spans `MacOS/Preferences/UpdateChecker.swift:54-204`; `downloadAndVerifyInstaller` is called only from `PreferencesStore::downloadAndInstallVerifiedUpdate` (`MacOS/Preferences/PreferencesStore.swift:1264-1280`).
  - CodeGraph confirms no updater symbols exist outside Preferences, consistent with the offline-IME firewall constraint.
- **Official docs**:
  - GitHub REST API release assets and asset `digest` field: https://docs.github.com/en/rest/releases/assets
  - GitHub Releases download URL and HTTPS asset delivery behavior: https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases
- **Related project context files**:
  - `docs/SYSTEM_KNOWLEDGE.md` — platform constraints, offline firewall and release packaging contracts.
  - `README.md`, `README.en.md`, `ReleaseNotes.md` — current update and verification claims that must stay consistent with behavior.
