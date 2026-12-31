# Proposal: KeyKeyMac Distribution Hardening & QA Foundation

- **Date**: 2026-12-31
- **Source**: Produced by the `discuss` skill through structured conversation

---

## 1. Scope

### In Scope

- Fork-based hardening on `HarryW00/KeyKeyMac`, with suitable changes contributed back to `keithligh/KeyKeyMac` as upstream pull requests.
- Distribution/security hardening for the first milestone: strengthen the in-app updater's verification of downloaded releases, and keep the Apple signing/notarization path ready in the build setup and CI for future use when credentials are available.
- QA foundation for the first milestone: add smoke-level tests around the Rust engine's C ABI boundary, run sanitizer checks in CI, fix the identified string-slicing boundary issue, and keep existing engine/UI/package checks green.
- Small UX polish where it directly supports the hardening work (for example, clearer error or installation guidance).
- Clear user-facing documentation covering independent SHA-256 verification and how to handle Gatekeeper warnings for unsigned/unnotarized releases.
- Explicitly document the trust model of the unsigned release and the future signed-release path.

### Out of Scope (Explicitly Excluded)

- Purchasing an Apple Developer Program account or obtaining Developer ID/notarization credentials during this milestone.
- Adding new input-method typing features, candidate-generation features, or other major functionality.
- Introducing cloud/network features into the input method itself, telemetry, or a non-local English-to-Cantonese dictionary.
- Replacing or relicensing the project outside the existing MIT license.
- Reworking the entire engine/UI or rewriting the installer architecture from scratch.

---

## 2. User Scenarios

### Target Users

- Hong Kong general Cantonese users on macOS, especially people who do not use Cangjie or Sucheng and who value privacy and offline operation.
- Secondarily, open-source contributors and reviewers who need a clear, verifiable project to audit or build from source.
- Harry as daily user and portfolio owner, demonstrating both practical use and engineering quality.

### Typical Flow

1. A user who wants to try KeyKeyMac finds the GitHub fork/release, reads the installation notes, and understands that the current releases are unsigned/unnotarized and will show a Gatekeeper warning.
2. The user follows the documented SHA-256 verification steps independently before proceeding with installation, or chooses to build from source using the documented build command.
3. During use, the input method remains local and offline: no telemetry, no network access, and no cloud translation or candidate services.
4. When the user explicitly chooses "Check for Updates", the app contacts the update source, and only accepts the release after the strengthened verification steps pass; any mismatch or missing verification information is rejected with a clear error.
5. For contributors, CI runs the existing engine/UI/package checks plus the new C ABI boundary tests and sanitizer checks; a contributor can run the same checks locally before proposing an upstream PR.

### Success Criteria

- CI is green for the first milestone, covering the new C ABI smoke tests, sanitizer checks, and the existing engine/UI/package test suites.
- The updater rejects downloads that fail its strengthened verification checks and gives the user a clear error message.
- The build setup keeps a working signing/notarization path that can be enabled once Apple Developer credentials exist; the current release path is honest about remaining unsigned/unnotarized and its Gatekeeper consequence in README and release notes.
- At least one suitable upstream PR to `keithligh/KeyKeyMac` has been submitted and received review, merge, or positive maintainer response.
- A public release/README/portfolio-ready record exists that clearly explains what was hardened, how to verify artifacts, and how to build from source.
- Bonus: Harry can use the built app daily for four continuous weeks without stability regressions.

### Error Handling

- If a downloaded update fails hash/signature verification, the app refuses to install it and tells the user the reason in plain language, with no partial install.
- If signing/notarization credentials are not available, release builds continue to work in the documented unsigned/unnotarized mode rather than failing the build; the release notes clearly explain the limitation.
- If Gatekeeper blocks installation, the documentation tells the user how to verify the artifact and how to proceed consciously, without presenting disabling protections as the default solution.
- If a test or sanitizer check fails in CI, the failure is visible and blocks the pull request from being considered complete.

---

## 3. Constraints

- **Timeline**: Aim to deliver the first milestone within 2–4 weeks.
- **Budget**: No paid Apple Developer Program account for this milestone (US$99/year not budgeted now). Apple signing/notarization credentials are therefore unavailable for public releases; the signing/notarization path should remain supported by the build/CI setup so it can be enabled later.
- **Region / Language**: Primary audience is Hong Kong Cantonese users; documentation and UX should support the existing bilingual/Traditional Chinese-friendly context where applicable.
- **Security / Privacy**: Hard constraint: keep the MIT license; the input method itself must remain zero-network and zero-telemetry; English-to-Cantonese dictionary stays local; the updater is the only network-facing feature.
- **Platform**: macOS only, consistent with the project's macOS 13+ target; the work should avoid new platform dependencies that undermine the offline local design.
- **Repository / Contribution**: Work happens on `HarryW00/KeyKeyMac` fork; appropriate changes are offered upstream to `keithligh/KeyKeyMac` per milestone. The fork has the usual GitHub admin rights for CI/secrets configuration.
- **Release honesty**: Because public artifacts remain unsigned/unnotarized under this milestone's budget constraint, documentation must explicitly state the Gatekeeper warning and the trust anchor (repository plus independently verified SHA-256), rather than implying Apple-validated distribution.

---

## 4. Business Value

### Problem Statement

KeyKeyMac already has a strong privacy-first, offline Cantonese input-method design, but its distribution trust path (unsigned/unnotarized releases and a checksum-only updater) and its weakest technical boundary (C ABI/FFI testing) limit user confidence, security assurance, and the project's ability to serve as a credible public/open-source reference.

---

## 5. Requirement Summary

- **Fork and upstream contribution workflow**: Work from the `HarryW00/KeyKeyMac` fork and submit suitable milestone results as pull requests to the original `keithligh/KeyKeyMac` repository.
- **First-milestone hardening scope**: Strengthen updater verification and preserve the signing/notarization path, add C ABI boundary smoke tests with sanitizer checks in CI, and fix the identified string-slicing boundary issue.
- **QA and release quality**: Keep existing engine, UI, and packaging tests green while adding the new safety checks, with clear failure handling for verification and test failures.
- **Honest distribution and documentation**: Public releases remain unsigned/unnotarized for now, with clear instructions for independent SHA-256 verification, Gatekeeper handling, and source builds.
- **Privacy and licensing guardrails**: Preserve MIT licensing, zero-network/zero-telemetry input-method behavior, and a fully local English-to-Cantonese dictionary.
- **Audience and portfolio outcome**: Serve Hong Kong general Cantonese users first, while producing a public, verifiable record (green CI, upstream PR engagement, documented release) suitable for portfolio demonstration.

---

## 6. Open Questions

None — all scope, scenario, constraint, and success-criteria questions were confirmed in the discussion; technical implementation details will be handled by the `spec` phase.
