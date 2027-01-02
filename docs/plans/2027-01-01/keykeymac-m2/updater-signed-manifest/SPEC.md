# Spec: Signed Update Authenticity and Honest Unsigned Mode

- **Date**: 2027-01-01
- **Feature**: Signed Update Authenticity and Honest Unsigned Mode
- **Batch**: keykeymac-m2 (group 1 of 7)

## Goal
Make the manual in-app updater accept a release only after verifying a project-signed authenticity statement against a public key trusted by the installed app, fail closed on any doubt, stay truthful about unsigned builds/releases, and give maintainers offline key-management and signing tooling.

## Scope

### In Scope
- Replacing the inactive `KeyKeyIntegrityHook` detached-signature placeholder with a real, mandatory project-authenticity check in `KeyKeyPreferences.app`'s updater flow, using only system frameworks (for example Apple CryptoKit, already linked only into Preferences).
- Build-time pinning of the trusted project public key (and any key identifier/fingerprint metadata) alongside the existing build-time release channel configuration; the private signing key is never stored in the repository, CI, app bundle, logs, or release artifacts.
- A published detached authenticity statement for a release that cryptographically binds the release channel identity, tag/version, selected installer asset name, and the exact bytes of the checksum manifest and/or installer digests, fetched and verified before any installer is staged.
- Fail-closed handling of missing, malformed, invalid, wrong-key, wrong-release, replayed, or channel-mismatched authenticity statements, with localized plain-language failure guidance and no partial installation.
- An explicit, honest unsigned mode for builds without a configured trusted key and for releases without a valid signed authenticity statement: the app states that authenticity cannot be verified, refuses to stage/open an unverified update, and directs the user to manual independent verification or a source build.
- Offline maintainer tooling to generate a signing key pair, produce/verify a release authenticity statement, and check key fingerprints, plus written key-custody and rotation guidance; zero network access and no new third-party runtime or build dependencies.
- Updating the user-facing trust model (READMEs, ReleaseNotes, updater UI text) so signed project-key authenticity is described accurately and unsigned behavior is never presented as verified or Apple-validated.

### Out of Scope
- Purchasing an Apple Developer Program membership or providing Developer ID/notarization credentials; Apple signing/notarization remains separately gated and externally blocked.
- Automatic/background update checks, silent self-update, runtime-selectable update channels, or a hosted update service.
- Adding any networking capability, updater source file, or CryptoKit use to `KeyKey.app` (the IME stays strictly zero-network).
- Delivering the private signing key through CI secrets, embedding private keys in the repo/build, or storing keys in app preferences.
- Changing the strict `SHA256SUMS.txt` grammar, GitHub host/redirect allowlist, size caps, or the explicit "Open Installer" user confirmation flow established in Milestone 1.
- Revoking or re-signing already-published artifacts, or shipping a real signed public release in this milestone.

## Functional Behaviors (BDD)

### Requirement 1: Release authenticity is verified against the app-trusted key before staging
**GIVEN** a release build of `KeyKeyPreferences.app` with a pinned trusted project public key and the configured build-time release channel
**AND** the user explicitly checks for updates and chooses Download & Verify for a newer release candidate
**WHEN** the updater downloads the release's checksum manifest, authenticity statement, and installer
**THEN** it fetches the detached authenticity statement from the same allowlisted configured release channel under a bounded size cap, verifies the cryptographic signature against the app's pinned trusted public key, and requires the signed statement to bind the configured owner/repository/tag, selected installer asset name, installer version, and manifest/installer digests exactly as downloaded
**AND** only after both the authenticity statement and the SHA-256 checksum/API-digest checks succeed does it atomically stage the verified installer, reporting the verified asset name, SHA-256, and signature/key provenance without opening the installer until an explicit "Open Installer" action

**Uncertainty Level**: Known

### Requirement 2: Any missing, invalid, or mismatched signature fails closed with honest localized guidance
**GIVEN** a release candidate in a signed-verification build
**WHEN** the authenticity statement is missing, empty, oversized, malformed, not valid for the trusted key, signed by an unknown/wrong key, signed over different bytes, replayed from another tag/asset/channel, uses an unsupported algorithm/encoding, or cites a version/tag/asset that does not match the candidate
**THEN** the updater refuses the update before creating any staging directory or installer file, opens nothing, leaves no partial artifact, and returns a failure status whose localized zh-HK/zh-CN/en message clearly distinguishes unverified authenticity from checksum/network failures and tells the user not to install and how to verify manually or build from source
**AND** no failure path labels the release as verified, signed, trusted, or safe, and technical details never include secret material

**Uncertainty Level**: Known

### Requirement 3: Unsigned builds and unsigned releases are handled truthfully
**GIVEN** an app build produced without a pinned trusted public key (explicit unsigned/unkeyed build mode), or a release that publishes no valid signed authenticity statement
**WHEN** the user checks for updates or attempts Download & Verify
**THEN** the app clearly and honestly reports that update authenticity cannot be verified in this mode (naming the unsigned/unkeyed status), refuses to stage or open the installer, does not silently fall back to checksum-only trust, and directs the user to independently verify a manually downloaded artifact from the official release page or build from source
**AND** documentation explains the unsigned-mode policy honestly, the UI strings exist in all three locales, and release materials/notes never claim project-key authenticity for an unsigned artifact

**Uncertainty Level**: Exploratory

### Requirement 4: Offline signing, verification, and key-management workflow is usable and safe
**GIVEN** a maintainer on an offline macOS workstation preparing a release with no Apple credentials required
**WHEN** the maintainer follows the documented offline key-management and signing procedure using the repository tooling
**THEN** the tooling generates a signing key pair without network access, derives/prints a stable public-key fingerprint, signs the exact release manifest/authenticity statement for a given tag and installer asset, verifies a produced statement against a public key, and exits non-zero with clear diagnostics on malformed inputs/key mismatch/missing files
**AND** the tooling never writes private key material to the repository or build outputs, documents secure custody/backup and staged rotation/revocation behavior so a rotated key does not silently invalidate all existing installs, and fixture tests cover valid signatures, tampered payloads, wrong keys, wrong version/tag/asset binding, and malformed signatures

**Uncertainty Level**: Known

### Requirement 5: Release pipeline and documentation reflect signed versus unsigned authenticity honestly
**GIVEN** a release prepared from this branch with or without project signing
**WHEN** the release workflow/publish steps and user documentation are inspected
**THEN** the production release path requires the signed authenticity statement and trusted public key to be present and valid when signed project authenticity is configured, blocks publication when the statement is missing/invalid, and records the actual authentication mode so unsigned artifacts are never published with signed claims
**AND** `README.md`, `README.en.md`, `ReleaseNotes.md`, installer-facing text, and updater UI accurately describe project-key signed authenticity, the remaining unsigned mode/policy, independent SHA-256 verification, and the still-pending Apple Developer ID/notarization prerequisites, with consistency tests preventing stale "future hook inactive" or overclaiming language

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: the private signing key exists only on the maintainer's offline controlled storage and never in git history, CI secrets, build products, app bundles, test fixtures, logs, or error messages; CI/release workflows can verify signatures with the public key but cannot sign; the updater remains only in `KeyKeyPreferences.app` and still performs network access only after explicit user action; no startup/background/periodic checks; only the configured release channel may supply the authenticity statement.
- **Data boundaries**: authenticity statement size is strictly bounded (for example at most a few KiB within the existing manifest cap); encoding/algorithm identifiers are strictly allowlisted and canonical (no whitespace ambiguity, duplicate JSON/armor fields, trailing garbage, or non-UTF-8); public key length/fingerprint format is validated at build configuration time; signed subject bytes and tag/version/asset binding are exact; missing signature asset, duplicate signature assets, empty signature, truncated base64/hex, oversized signature, unknown key id, wrong version/tag/asset, or a manifest over the existing 1 MiB cap must all fail closed before staging.
- **External dependency anomalies**: GitHub API/CDN outage, 404 for the signature asset, rate limiting, truncated download, redirect to allowlisted CDN, offline machine, or release published before the signing key was configured must surface as a clear failure with no staging; key rotation/unknown newer key id must fail closed with guidance instead of trusting a fallback key; clock/time availability must not be required for signature validity beyond existing version comparison; no external key server, transparency log, or network lookup is introduced.
- **Abuse and invalid state transitions**: reusing a valid signature from another release/asset/channel; swapping the manifest or installer under a valid signature; replacing the signature asset with an unsigned release's bytes; replaying an older signed release; tampering with the pinned public key or channel config; a build reporting "verified" without a configured trusted key; a release publishing checksum-only assets claiming project signature; duplicate candidate assets; cancelling/superseding while verification is in progress; and provider-side asset replacement after metadata fetch must be rejected or safely superseded with no stale staged file.
- **Failure handling**: invalid/missing signature, key mismatch, tampered manifest/installer, staging/write failure, open failure, or verification-tool failure must exit non-zero / return a failed status, leave no staged installer or temporary signature file, never auto-open, and present actionable localized guidance in zh-HK, zh-CN, and en; release publication must stop before upload/publish when signed authenticity is configured but missing or invalid; documentation or tooling changes that alter the trust model must update consistency tests, trust-model docs, and release notes in the same change.

## Clarification Questions

None open. The owner pre-authorized proceeding with the recommended safe choices; the decisions are recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: Signature Algorithm, Key Pinning, and Offline Rollout
- **Background**: Milestone 1 left `KeyKeyIntegrityHook.detachedSignatureVerifier` as an inactive placeholder and used checksum-only defense-in-depth because no project signing key existed. The proposal now requires a signed authenticity statement checked against an app-trusted public key plus offline tooling, while maintaining zero new Rust crates, system-framework-only Swift, and no paid Apple credentials.
- **Impact**: Choice of algorithm/key format determines build configuration, Swift verification dependencies, offline tooling, and release-asset layout; key rollout determines what existing unsigned builds/releases do.
- **Recommendation**: Use a single modern signature scheme supported by system CryptoKit for the Swift verifier and deterministic offline tooling with no third-party dependency, pin the public key/fingerprint at build time alongside the release channel config, keep private keys strictly offline/maintainer-custodied, and require a valid statement in signed-verification release builds while explicitly refusing unverified updates in unsigned builds/releases.
- **Owner-Accepted Decision**: Proceed with the system-framework-only Ed25519-style detached authenticity statement bound to channel/tag/version/asset/manifest, build-time pinned public key, offline signing/verification tooling with key-custody/rotation guidance, fail-closed signed-verification releases, and an honest refusing unsigned mode; document the remaining Apple signing/notarization prerequisite.
- **Status**: Resolved — folded into Scope, Requirements 1–5, and Error/Edge authorization/data/failure handling; no open question.

### Resolved: Unsigned-Mode User Policy
- **Background**: The proposal requires honest handling when a signature is absent without silently trusting an unsigned channel, but does not prescribe whether unsigned builds may still stage a checksum-verified installer.
- **Impact**: Determines UI states, failure categories, and whether older unsigned builds can update before a maintainer key exists.
- **Recommendation**: Fail closed and refuse to stage/open an update when authenticity cannot be verified; present a clear unsigned/unkeyed explanation, independent manual SHA-256 verification instructions, and the source-build alternative rather than enabling a silent checksum-only install path.
- **Owner-Accepted Decision**: Unsigned/unkeyed builds and releases refuse in-app installation with honest localized guidance; manual verified installation from the official release page remains available and documented.
- **Status**: Resolved — folded into Scope, Requirement 3, Error/Edge failure handling, and References; no open question.

### Resolved: Release-Notes and Trust-Model Scope for Signing
- **Background**: Contributors must not bump versions or cut releases before maintainer release time, while the milestone's release-readiness scope allows preparing honest documentation/release materials.
- **Impact**: Determines whether signing trust-model statements land in README/ReleaseNotes now or only at release time.
- **Recommendation**: Update documentation and release-notes trust-model content as scoped release-readiness documentation without bumping the version, creating tags, or publishing; keep consistency tests enforcing truthful signed/unsigned claims.
- **Owner-Accepted Decision**: Prepare documentation/release-note trust-model updates in the milestone without version bumps, tags, or releases; the maintainer publishes after review and merge.
- **Status**: Resolved — folded into Scope, Requirement 5, and Error/Edge failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `MacOS/Preferences/UpdateModels.swift` — `KeyKeyUpdateFailureCategory` / `KeyKeyUpdateFailure` (lines 17–84), `KeyKeyUpdateValidation` (87–125), `KeyKeyUpdateChannel` (128–266), `KeyKeyReleaseAsset` / `KeyKeyReleaseCandidate` (269–303), `KeyKeyChecksumManifest` (305–381), `KeyKeyRedirectPolicy` (399–465), and the inactive `KeyKeyDetachedSignatureVerifying` / `KeyKeyIntegrityHook` placeholder (470–484).
  - `MacOS/Preferences/UpdateChecker.swift` — metadata/provenance checks (`checkLatestRelease`, lines 262–412), installer download/verify flow (`downloadAndVerifyInstaller`, lines 466–642), optional hook call at lines 592–600, bounded transport (30–204), atomic staging with `newFileMode: 0o600` (606–624), staging cleanup (645–687).
  - `MacOS/Preferences/UpdateStrings.swift` — localized failure/verified/available text (`KeyKeyUpdateStrings.failureText` lines 18–145, `verifiedText` 147–165).
  - `MacOS/Preferences/UpdateCoordinator.swift` — explicit user-initiated check/download/open/cancel lifecycle and fail-closed staging cleanup (lines 10–137).
  - `MacOS/Preferences/PreferencesStore.swift` — update UI entry points (`triggerManualUpdateCheck`, `downloadAndVerifyUpdate`, `openVerifiedInstaller`, `cancelUpdateOperation`, lines 1247–1272).
  - `MacOS/Preferences/PreferencesTabsExtra.swift` — update status UI and user confirmation button (lines 600–760).
  - `Tools/release-channel.conf` — build-time release channel source (`owner=HarryW00`, `repo=KeyKeyMac`, upstream export comment).
  - `Tools/generate-release-config.py` — validated config generator for `KeyKeyBuildConfig.swift` (ALLOWED_KEYS/parser/render at lines ~20–120), the natural place to extend pinned public-key metadata.
  - `Tools/build-macos.sh` — `PREFS_SRCS`/`IME_SRCS` separation (lines ~101–143), generated config compile into Preferences only (~36–40, 172–176), signing-mode gates and artifact verification (~49–63, 394–409).
  - `Tools/release/render-release-notes.py`, `ReleaseNotes.md`, `README.md`, `README.en.md`, `Packaging/macOS/Resources/*/lproj/{Welcome,Conclusion}.html` — trust-model/release-status statements that must stay truthful.
  - `Tools/tests/test_release_docs.py`, `Tools/tests/test_config_version.py`, `MacOS/Tests/KeyKeyUpdaterTests.swift` — existing doc/config/updater regression suites to extend.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - `KeyKeyIntegrityHook.detachedSignatureVerifier` is `nil` and the verifying protocol only receives installer/manifest data plus asset name; no key, channel, tag/version binding, signature asset, or failure category exists yet.
  - `downloadAndVerifyInstaller` already enforces channel/tag/asset URL provenance, strict `SHA256SUMS.txt`, optional GitHub API digest equality, bounded downloads, and atomic 0600 staging, but stages the installer after SHA-256 alone when the hook is nil.
  - `Tools/generate-release-config.py` currently allowlists only `owner` and `repo` and emits `KeyKeyBuildConfig` compiled exclusively into `KeyKeyPreferences`/tests, so a pinned public key can follow the same build-time path without touching the offline IME compile units (the privacy/license audit enforces `KeyKeyBuildConfig` absence from IME blocks).
  - `Tools/audit-privacy-license.py` forbids `CryptoKit` outside `MacOS/Preferences/` and allows updater hosts only in `Update*` files, so the verifier and signature asset fetch must remain inside Preferences updater code.
- **Official docs**:
  - Apple CryptoKit signature APIs: https://developer.apple.com/documentation/cryptokit
  - Apple CryptoKit Curve25519 signing: https://developer.apple.com/documentation/cryptokit/curve25519/signing
  - GitHub REST release assets and release `digest` field: https://docs.github.com/en/rest/releases/assets
  - GitHub release asset download URLs: https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases
  - Ed25519 / RFC 8032: https://www.rfc-editor.org/rfc/rfc8032
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — signed-update trust scope, constraints, error handling, success criteria.
  - `docs/plans/2026-12-31/keykeymac-hardening/updater-hardening/SPEC.md` — prior checksum/channel/staging contracts to preserve.
  - `docs/plans/2026-12-31/keykeymac-hardening/release-trust/SPEC.md` — honest unsigned materials and Apple signing path boundary.
  - `docs/SYSTEM_KNOWLEDGE.md` — offline IME/privacy firewall, packaging and sync-guard constraints.
  - `CONTRIBUTING.en.md`, `AGENTS.md` — contributor boundary: no version bumps, release notes edits, tags, or releases before maintainer release time.
