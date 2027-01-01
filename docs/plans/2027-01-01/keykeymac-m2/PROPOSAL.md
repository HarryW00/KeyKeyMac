# Proposal: KeyKeyMac Milestone 2 — Offline Trust, Data Privacy, and Delivery Hardening

- **Date**: 2027-01-01
- **Source**: Produced by the `discuss` skill through structured conversation

---

## 1. Scope

### In Scope

- **Signed-update trust**: Strengthen update verification so a release is accepted only when it carries a valid signed authenticity statement checked against a public key trusted by the app itself, with a clearly honest unsigned mode when no signature is present and offline tooling to produce the signatures.
- **Local data protection**: Ensure the app's stored user data (phrase database, settings/preferences files, configuration) is readable and writable only by the user, with a safe migration that preserves existing data.
- **CI supply chain**: Reduce build-pipeline supply-chain risk by pinning third-party automation to immutable versions, limiting pipeline permissions to the minimum needed, and adding build provenance where the platform supports it.
- **Engine boundary hardening**: Make the boundary between the app and its sound engine resilient against malformed, hostile, or extreme inputs, with a documented and enforced threading contract and stronger edge-case, concurrency, and property/fuzz coverage.
- **Test infrastructure and coverage**: Make the test harness reliable (timeouts, isolation) and close the known test-coverage gaps so that documentation, test counts, and actual coverage are truthful.
- **Platform-compatibility and installer hardening**: Guard the macOS-specific integration so it degrades gracefully if an underlying system behavior is unavailable or changes (including future macOS versions), and make installation/update-placement behavior safe and honest about unsigned versus signed artifacts.
- **Release readiness and public record**: Prepare the documentation, release notes, and release procedure so the owner can cut a public fork release after review and merge, while stating honestly what remains externally blocked.

### Out of Scope (Explicitly Excluded)

- Submitting pull requests upstream to `keithligh/KeyKeyMac` (deferred; not part of this milestone).
- Purchasing an Apple Developer Program account or obtaining real Developer ID/notarization credentials; real signed/notarized public releases remain pending those credentials.
- New input-method typing features or candidate-generation features.
- Cloud or network features, telemetry, or any non-local dictionary/translation service.
- Changing the MIT license or relicensing the project.
- Rewriting the engine, user interface, or installer from scratch.
- Creating a git tag or public release before this milestone's pull request is reviewed and merged.

---

## 2. User Scenarios

### Target Users

- Hong Kong Cantonese users of macOS who value privacy and offline operation, and who need confidence that updates and local data are handled safely.
- Open-source contributors and security reviewers who need an auditable, reproducible, and honestly documented project.
- Harry as the maintainer and daily user, who needs a reliable, reviewable foundation for cutting a fork release and demonstrating engineering quality.

### Typical Flow

1. A user installs and uses the input method entirely offline; stored phrases and settings stay private to their macOS account and survive upgrades without loss.
2. When the user explicitly chooses to check for updates, the app accepts a new release only after its authenticity has been verified against the key trusted by the app; if the release is unsigned it is handled truthfully under the documented unsigned policy rather than silently trusted.
3. When downloading an installer or release artifact, the user can recognize a signed artifact from an unsigned one, and quarantine-clearing/installing behavior is safe and described accurately rather than overpromising.
4. A contributor or reviewer reads the project documentation, runs the documented checks locally, and sees the same results in the pipeline; tests are deterministic, isolated, and time-bounded, and the documented test coverage and counts match reality.
5. On a future macOS release where a relied-upon system capability is unavailable, the app falls back safely instead of breaking, and the risk and fallback behavior are documented.
6. After the milestone is reviewed and merged, the maintainer follows the documented release procedure to cut a public release, with the remaining prerequisites (Apple credentials, upstream contribution) stated plainly.

### Success Criteria

- All items 2–9 are implemented with regression tests, and all existing tests and safeguards continue to pass.
- Full verification gates pass: engine tests, C ABI tests with sanitizers, fixture suites, privacy/license audit, upstream-sync verifier, version consistency, and continuous integration including blocking sanitizer checks.
- Updates lacking valid signature verification fail closed with a clear, honest message; unsigned-mode behavior is documented truthfully.
- Local user data is protected to owner-only permissions with a safe migration path, and documentation reflects the actual protection.
- The engine boundary handles malformed, empty, oversized, and concurrent inputs without memory-safety issues or silent data corruption, and its threading contract is documented and tested.
- macOS-specific integration guards have tests covering unavailable/future system behavior and documented fallback.
- Installer placement and quarantine-clearing behavior is validated and tested for unsigned and signed artifacts.
- Release-readiness documentation, notes, and procedure are complete and state remaining external prerequisites honestly.
- One draft pull request against `main` is opened for owner review (not merged).

### Error Handling

- If an update's authenticity cannot be verified, the update is refused with a plain-language reason and no partial installation occurs.
- If a user's existing data needs permission tightening during migration, data is preserved and the migration is safe rather than destructive; failure is reported clearly.
- If the engine receives invalid, empty, or oversized input across the app boundary, it returns a well-defined error instead of crashing, leaking memory, or silently substituting incorrect content.
- If a macOS system capability relied upon is missing or changes in a future OS version, the app falls back safely and logs/reports the degradation rather than failing hard.
- If an installer stage or deploy target fails validation, the operation stops before modifying the target, with a clear message.
- If a pipeline or test check fails, the failure is visible and blocks completion; test timeouts prevent hangs from stalling the pipeline.

---

## 3. Constraints

- **Timeline**: No hard deadline; aim for a sound, reviewable implementation in one milestone.
- **Budget**: No paid Apple Developer Program account; real signed/notarized public distribution remains unavailable, so signing paths stay prepared and documented as pending credentials.
- **Region / Language**: Primary audience is Hong Kong Cantonese users; documentation should remain consistent with the existing bilingual/Traditional-Chinese-friendly context.
- **Security / Privacy**: Hard constraints carried forward from Milestone 1 — keep the MIT license; the input method stays zero-network and zero-telemetry; the English-to-Cantonese dictionary stays local; the updater remains the only network-facing feature; the app stays strictly offline.
- **Technical guardrails**: The Rust engine remains free of third-party crates; no new third-party runtime dependencies; the macOS project reads shared engine/data from read-only downstream directories synced from upstream and must not be edited there; keep `SmartCantonese` (NewYale) as default input method with `Jyutping` last.
- **Repository / Contribution**: Work stays on the `HarryW00/KeyKeyMac` fork, on branch `feature/keykeymac-m2-hardening`, delivered as one draft pull request against `main` for owner review; no version bumps, release notes edits, tags, or releases by contributors before maintainer release time, except the milestone's explicitly scoped release-readiness documentation.
- **Delivery authorization**: The owner authorized proceeding through the full discuss → spec → design → plan → implement pipeline without further clarification rounds, using the recorded recommended choices.

---

## 4. Business Value

### Problem Statement

After Milestone 1's distribution and QA foundation, KeyKeyMac still relies on checksum-only update trust, leaves user data readable by other accounts, has pipeline and boundary-hardening gaps, and lacks the platform-compatibility and release-readiness rigor needed for users and reviewers to trust it as a serious privacy-first, offline open-source product.

---

## 5. Requirement Summary

- **Authentic software updates**: The app verifies that an update genuinely comes from the project's trusted key before accepting it, fails closed on any doubt, stays honest about unsigned releases, and provides maintainers offline signing and key-management guidance.
- **Private local data**: User phrases, settings, and configuration are protected so only the user's own account can access them, with a safe migration that does not lose existing data.
- **Trustworthy build pipeline**: The automated build pipeline uses immutable, least-privilege configuration and offers verifiable build provenance where supported.
- **Robust engine boundary**: The interface between the app and the engine safely rejects malformed or extreme input, follows a documented threading contract, and is covered by edge-case, concurrency, and property/fuzz tests.
- **Reliable tests and honest coverage**: Tests run with timeouts and isolation, known coverage gaps are filled, dead or untested surfaces are resolved, and documented test counts and coverage are accurate.
- **Platform resilience and safe installation**: macOS-specific dependencies are guarded with tested fallbacks and documented risk, and installer/quarantine behavior is safe, validated, and honest for unsigned versus signed artifacts.
- **Release readiness and public record**: Documentation, release notes, and a release procedure are prepared so the maintainer can cut a fork release after merge, with remaining external prerequisites (Apple credentials, excluded upstream contribution) clearly stated.

---

## 6. Open Questions

None remain. All scope, scenario, constraint, and success-criteria questions were resolved with the owner's confirmed answers and explicit authorization to proceed through the full discuss → spec → design → plan → implement pipeline using the recorded recommended choices; technical implementation details will be handled by the `spec` and `design` phases.
