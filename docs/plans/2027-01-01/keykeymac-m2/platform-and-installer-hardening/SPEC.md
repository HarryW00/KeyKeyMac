# Spec: macOS Platform Compatibility Guards and Safe, Honest Installer/Update Placement

- **Date**: 2027-01-01
- **Feature**: macOS Platform Compatibility Guards and Safe, Honest Installer/Update Placement
- **Batch**: keykeymac-m2 (group 6 of 7)

## Goal
Make macOS-specific integrations degrade gracefully with tested fallbacks when an underlying system behavior is unavailable or changes (including future macOS versions), and make installer/update-placement behavior validate before modifying targets, fail non-destructively, and describe unsigned versus signed artifacts honestly.

## Scope

### In Scope
- Identifying and guarding every macOS-specific integration relied on by the app/installer: Carbon HIToolbox private-symbol lookups (`_TSMCopySelectableInputSourcesInUIOrder`, `_InvalidateAllEnabledInputSourceState`), TIS input-source discovery/registration/enable/select/unregister, `com.apple.inputsources` and `com.apple.HIToolbox` preference domains, HIToolbox pasteboard caches, per-container `IntlDataCache.le*` cache flushing, `lsregister`, `dlopen/dlsym`, `#available(macOS 14, *)` menu badges/UI, `NSWorkspace` opening Preferences/installer, `NSSound.beep`, panel `.statusBar` behavior, and installer/deployer tools (`dscl -plist`/`plutil`/`/usr/bin/perl` privilege drop/`SYS_renameatx_np`/`xattr`/`tar`).
- Defined fallback behavior when a capability is unavailable, returns an error, or changes shape: typing and preferences remain usable, no hard crash/force-cast on unexpected CFType/preference data, existing pasteboard/input-source state is preserved when private hooks are missing, degradation is logged/reported clearly, and the user is guided rather than silently broken.
- Capability-probing and future-macOS resilience: prefer dynamic symbol/availability/status checks over brittle version checks, treat unknown/future OS behavior as "probe and fall back" rather than hard fail, and document the fallback matrix and residual risk in `docs/SYSTEM_KNOWLEDGE.md`/README.
- Installer and update placement safety: validate staging input (archive/bundle existence, integrity, type, required executable/Info.plist, identity/version, symlink/traversal rejection, expected signature class) before creating/modifying target directories or swapping bundles; any validation/deploy failure leaves the existing installation untouched with a clear error; cleanup staging artifacts on success/failure.
- Honest signed-versus-unsigned artifact handling: installer/update/release paths derive and disclose the actual signing mode, never label an ad-hoc/unsigned artifact as signed/notarized, do not globally disable Gatekeeper or instruct users to do so, and only clear quarantine in the documented, scoped internal staging path after verification—not as a way to bypass Gatekeeper for an unverified download.
- Regression tests covering unavailable/future system behavior and installer placement failure modes (including poisoned/corrupt archives, symlinks, missing executable, unwritable/locked targets, spaced/CJK homes, invalid preferences, missing private symbols), plus documentation updates.

### Out of Scope
- Rewriting the input-method architecture, replacing `InputMethodKit`/Carbon APIs with a new framework, or building a new installer package format.
- Supporting non-macOS platforms or declaring support for unreleased macOS versions that cannot be tested; the scope is graceful guarded behavior and documented fallbacks, not certifying future OS releases.
- Purchasing Apple credentials, producing a real signed/notarized release, or changing Developer ID/notarization workflow semantics from Milestone 1.
- Weakening the `docs/SYSTEM_KNOWLEDGE.md` safety rules (no killing ExtensionKit agents, no staging-binary execution, no `/usr/bin/sudo` in postinstall, user-domain install, atomic swap, 0700 root-dir repair, etc.).
- Changing default input method ordering (`SmartCantonese`/`NewYale` default, `Jyutping` last) or adding typing features.
- Data-permission policy or updater authenticity verification internals covered by sibling specs (this spec consumes their observable results for signed/unsigned honesty and placement).

## Functional Behaviors (BDD)

### Requirement 1: macOS-specific integrations have guarded, tested fallbacks
**GIVEN** an app/installer build running on macOS 13 or later, including a hypothetical future macOS where a private symbol, preference domain shape, pasteboard/cache behavior, status-bar panel behavior, menu-badge API, or system tool is missing, renamed, rejected, or returns unexpected status/data
**WHEN** the app launches, registers/enables/selects an input source, opens Preferences/update UI, displays menu items/panels, flushes caches, or installer scripts inspect/enable the input source
**THEN** each integration probes availability/validates return statuses and data types, does not force-unwrap/crash on unexpected values, falls back to the documented safe behavior (for example preserving existing pasteboards, continuing without the optional badge/helper, reporting a clear diagnostic/instruction), and logs/reports the degradation without blocking typing or existing user data
**AND** automated tests inject/simulate each unavailable/changed capability (missing `dlsym`/failed `dlopen`, malformed or empty preference plists, TIS status errors, failed pasteboard/cache/tool operations, future/unknown OS version behavior) and verify the fallback outcome rather than only asserting source text

**Uncertainty Level**: Known

### Requirement 2: Installer/update placement validates before modifying the target and fails non-destructively
**GIVEN** a staged app bundle/archive/installer and an existing or fresh target installation path (`KeyKeyBundleDeployer.deployBundleAtomically`, `Tools/build-macos.sh --install-user`, `Packaging/macOS/scripts/preinstall`/`postinstall`, and updater staging)
**WHEN** a placement operation begins, including when the staged archive/bundle is missing, corrupt, not a valid bundle, symlinked/traversal-shaped, lacks `Contents/MacOS/KeyKey`/valid `Info.plist`, fails signature-class validation, or the target/parent is unwritable, immutable, read-only, or on another volume
**THEN** the operation validates the staged input and target before creating/modifying/swapping the target, stops with a clear non-zero/error message on any validation or deploy failure, preserves any previous installed bundle/data untouched, and cleans up app-owned staging artifacts
**AND** on valid input it performs the documented atomic same-volume deployment/swap with rollback behavior and verifies the deployed executable/expected identity, without executing ad-hoc staging binaries or escalating through sudo

**Uncertainty Level**: Known

### Requirement 3: Signed versus unsigned artifacts and quarantine handling are safe and honest
**GIVEN** an unsigned/ad-hoc or signed/notarized artifact produced by the build/release pipeline, and the installer/update user flows
**WHEN** artifacts are labeled, installed, updated, or documented
**THEN** the actual signing mode (`SIGNING_MODE`/verification result) is surfaced consistently in installer/release/update text and artifact labeling: unsigned artifacts are described as unsigned/unnotarized/ad-hoc with expected Gatekeeper warnings, signed artifacts are only labeled signed/notarized after their required signature/ticket/stapling checks pass, and no path claims Apple validation when credentials were absent
**AND** quarantine clearing is limited to documented app-internal staging/installation handling after validation, documentation never recommends globally disabling Gatekeeper, users are instructed to verify SHA-256 before right-click/Open Anyway/open-quarantine steps, and tests assert that unsigned artifacts/strings cannot be mislabeled signed and that signed builds fail closed when verification is incomplete

**Uncertainty Level**: Known

### Requirement 4: Platform fallback matrix and installer placement contracts are documented and regression-tested
**GIVEN** the source tree, tests, and documentation
**WHEN** the build/CI suites and documentation checks run or a contributor changes a macOS integration/installer path
**THEN** `docs/SYSTEM_KNOWLEDGE.md` (and user-facing README/install notes where relevant) documents each macOS dependency, its guarded fallback/degradation behavior, the known future-OS risk, and the installer placement validation/failure guarantees, consistent with the actual code and existing safety rules
**AND** automated tests in isolated temp fixtures cover the fallback and placement failure matrix (including symlink/corrupt/missing-executable/unwritable/locked/spaced-CJK and future-capability simulations), static checks reject reintroduction of unguarded force-unwraps/private-symbol assumptions or unsafe deploy patterns, and CI/build commands remain free of real signing credentials for default tests

**Uncertainty Level**: Exploratory

## Error and Edge Cases

- **Authorization boundaries**: installer `postinstall`/`preinstall` run as package root only for system staging/cleanup and drop to the console/owning user via SSV `/usr/bin/perl` for all user-domain operations (no `/usr/bin/sudo`, no executing staging binaries, no killing ExtensionKit/TextInput agents); `--install-user` and `KeyKeyBundleDeployer` act only on the current user's paths; tests never touch real `/Library`, `~/Library/Input Methods`, or real preferences and use temp fixtures; update placement operates only in app-owned temp staging; no secret/credential handling is added.
- **Data boundaries**: staged app validation must check existence/regular directory/no symlink, required `Contents/MacOS/KeyKey`, valid `Info.plist`/bundle identifier/version/executable bit, safe archive paths (no absolute/`..` traversal/symlink escape), expected signing class when applicable, and bounded archive/bundle layout; deployment paths must handle spaces/CJK/emoji, relative/absolute `..`, symlinked parent/target, `UF_IMMUTABLE`/`schg`, legacy root-owned `Library` dirs, cross-volume staging (`EXDEV`), and cache paths only under `DARWIN_USER_CACHE_DIR` `/var/folders` wildcard guard; clearing quarantine only touches app-owned staging/target after validation and never arbitrary user files.
- **External dependency anomalies**: future/missing `HIToolbox` private symbols, `dlopen` failure, changed TIS preference domain/key schema or CFType (dictionary instead of array, nil/empty), `TISRegisterInputSource`/`TISEnableInputSource`/`TISSelectInputSource` non-zero status, pasteboard API/format changes, `lsregister` absent, `getconf DARWIN_USER_CACHE_DIR` unexpected/missing, `dscl`/`plutil` failure/malformed output, `ditto`/`tar`/`xattr`/`chflags` failure, disk full, read-only volume, `RENAME_SWAP` unsupported (`ENOTSUP`/`EINVAL`/`EPERM`/`EACCES`), and `codesign`/`pkgutil`/`spctl` output changes must be handled with documented fallback/fail-closed diagnostics and no partial target modification.
- **Abuse and invalid state transitions**: malicious/corrupt archive containing path traversal, symlinks, device nodes, or a fake `KeyKey.app`; a staged bundle symlinked to another location; a target replaced by a symlink between validation and swap; poisoned executable inside staging that must never be run; running installer while old KeyKey/Preferences processes are active; multiple local users with KeyKey enabled and unknown eligibility; re-installing same version or downgrading; concurrent installer/update placement; and manually running `--deploy-bundle` with wrong arguments must be rejected safely without launching untrusted code or removing a previous working install.
- **Failure handling**: unavailable system capabilities must log/report degradation and keep typing/preferences usable where possible, never hard-crash; installer/deploy validation or swap failures must stop before target mutation, exit non-zero with a clear actionable message (no secret/internal path leakage beyond safe diagnostics), leave previous bundle/data intact, and clean staging; tests must fail loudly for regressions in fallback/placement contracts and must not require Apple credentials or live OS mutations; documentation must be updated in the same change whenever platform guards, installer behavior, quarantine policy, or signing-mode labeling changes.

## Clarification Questions

None open. The owner pre-authorized the recommended safe choices, recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: Future-macOS Behavior and Version Gating Strategy
- **Background**: Existing code and `docs/SYSTEM_KNOWLEDGE.md` already reveal macOS 13–27 hidden behaviors (HIToolbox private symbols, TIS domains, pasteboard caches, `NSMenuItem.badge` on 14+, panel levels, `IntlDataCache` locations). The proposal asks for graceful degradation if a capability is unavailable or changes "including future macOS versions", but unreleased OS versions cannot be certified.
- **Impact**: Determines whether to add hard OS-version allowlists/denylists (risking breaking future releases) or rely on capability probing and safe fallbacks with explicit diagnostics.
- **Recommendation**: Prefer dynamic availability/status/data-type probing with documented non-destructive fallbacks and visible diagnostics over hard version cuts; keep existing `#available` compile guards, allow unknown future versions to run with guarded degradation, and codify the fallback matrix plus a manual compatibility checklist rather than claiming untested support.
- **Owner-Accepted Decision**: Capability-probe and fall back safely on unavailable/changed system behavior, log/report degradation, keep current version guards, and document residual risk/manual future-OS validation; no hard fail on future macOS version.
- **Status**: Resolved — folded into Scope, Requirements 1 and 4, and Error/Edge external/failure handling; no open question.

### Resolved: Quarantine-Clearing and Signed/Unsigned Installer Honesty
- **Background**: `postinstall` currently removes `com.apple.quarantine` from its root-staged archive and extracted staged bundle before deploying, and `build-macos.sh --install-user` installs a locally built app directly; users also receive Gatekeeper guidance for unsigned downloads. The proposal asks for safe quarantine-clearing/installing behavior described accurately rather than overpromising.
- **Impact**: Determines what quarantine removal is permitted, where signing-mode validation sits, and how installer/README text describes unsigned versus signed artifacts.
- **Recommendation**: Keep quarantine removal strictly scoped to the app-owned internal staging archive/bundle after validation so the system-installed verified payload does not retain transfer quarantine, never instruct or perform global Gatekeeper disabling or pre-verification quarantine clearing on user downloads, validate signature class when signed mode is expected (fail closed if missing/invalid), label unsigned artifacts honestly everywhere, and document that users should verify SHA-256 before consciously opening unsigned downloads.
- **Owner-Accepted Decision**: Scoped internal quarantine handling only after validation, no global Gatekeeper bypass or pre-verification quarantine stripping, fail-closed signed-artifact validation, honest unsigned labeling, and documentation that matches these behaviors.
- **Status**: Resolved — folded into Scope, Requirement 3, and Error/Edge authorization/data/failure handling; no open question.

### Resolved: Placement Validation Boundaries Across Deployer, Installer, and Updater
- **Background**: `KeyKeyBundleDeployer.deployBundleAtomically` currently validates staged existence and handles swap/rollback, `postinstall` validates archive presence and extracted `KeyKey.app` directory/executable after extraction, and `build-macos.sh --install-user` stages a copy in user caches; there is no single shared pre-modification validation contract and the updater staging directory permissions are not explicitly minimized.
- **Impact**: Determines whether placement validation is centralized or each caller validates consistently, and how much existing working installer behavior is preserved.
- **Recommendation**: Require equivalent pre-modification validation at every placement boundary (deployer, `--install-user`, preinstall/postinstall, updater staging), share/consolidate helper logic where practical without rewriting the `.pkg` architecture, reject symlinks/traversal/missing executable/invalid Info.plist/expected-signature mismatch before touching targets, retain existing atomic swap/rollback and SYSTEM_KNOWLEDGE safety rules, and test the full failure matrix in temp fixtures.
- **Owner-Accepted Decision**: Apply consistent validate-before-modify placement contracts at all four boundaries, preserve existing atomic user-domain deployment and safety rules, and cover failure cases with temp-fixture tests.
- **Status**: Resolved — folded into Scope, Requirement 2, and Error/Edge abuse/failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `MacOS/IME/AppDelegate.swift` — `KeyKeyTISInputSources` discovery/prefs/pasteboard/session sync (lines 11–326), `dlopen`/`dlsym` private HIToolbox lookups with logging fallback (201–235), `#available(macOS 14.0, *)` `NSMenuItem.badge` (569–570), launch/notification/panel handling (`applicationDidFinishLaunching` 337–426, `NSWorkspace.openApplication` 727–742).
  - `MacOS/IME/KeyKeyInputController.swift` — `#available(macOS 14.0, *)` badge (583–584), client/panel/menu lifecycle and `NSSound.beep()` (line 439).
  - `MacOS/IME/main.swift` — installer CLI hooks (`--deploy-bundle` 76–91, `--register-input-source`/`--select` 92–94, `--select-running` 95–97, `--unregister-input-source` 98–100).
  - `MacOS/Shared/PlistStore.swift` — `KeyKeyBundleDeployer.deployBundleAtomically` (lines 948–1065: staged existence check, immutable flag clearing, same-volume sibling copy, `RENAME_SWAP` fallback/rollback, EXDEV handling, error reporting).
  - `Packaging/macOS/scripts/preinstall` — stops running KeyKey apps before replacement (lines 1–10).
  - `Packaging/macOS/scripts/postinstall` — SSV Perl privilege drop (`PERL_EXEC_AS_USER` lines 18–70), root-dir repair `PERL_HEAL_ROOT_DIRS` (72–120), atomic rollback deployer `PERL_DEPLOY_BUNDLE` (122–220), `deploy_user_bundle` extraction/chmod/xattr/quarantine/staging (295–343), legacy bundle migration/user-enablement inspection (357–475), cache flush/register/select (480–503); currently strips quarantine at lines 308/326 and checks only existence/`KeyKey.app` dir/executable after deploy.
  - `Tools/build-macos.sh` — `--install-user` staging copy in `~/Library/Caches` and `--deploy-bundle` call (lines 273–299), cache flush/lsregister, packaging/signing-mode `SIGNING_MODE` and `verify-signed-artifacts.sh` checks (394–409).
  - `Packaging/macOS/Uninstall KeyKeyMac.command` — safe path handling, preserve/purge user data, cache flush, self-test (lines 1–190).
  - `MacOS/Preferences/UpdateChecker.swift` — updater staging directory creation/atomic 0600 file write/cleanup (lines 600–687); `MacOS/Preferences/UpdateCoordinator.swift` — explicit `NSWorkspace` opener and staging cleanup (lines 10–137).
  - `Tools/release/verify-signed-artifacts.sh` — signed/unsigned mode validation and honest `[UNSIGNED]` notice (lines 1–141); `Tools/release/render-release-notes.py` — signing-mode notices.
  - `docs/SYSTEM_KNOWLEDGE.md` — platform hidden truths sections 1–11 (macOS TIS/prefs domains, postinstall safety, user-domain install, panel ordering, atomic swap/pasteboard healing, postinstall macOS 27 traps, etc.).
  - `MacOS/Tests/KeyKeyMacTests.swift` — existing Section 12 postinstall/deployer/Info.plist/source contracts (e.g., lines ~1809–2280), updater/UI tests; `Tools/tests/test_release_pipeline.sh`, `Tools/tests/test_release_docs.py`, `Tools/tests/test_ci_workflows.py`.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - `KeyKeyTISInputSources.rebuildUIOrderPasteboardInProcess` already guards `dlopen`/`dlsym` and logs fallback, and `NSMenuItem.badge` uses `#available(macOS 14, *)`, but TIS property accessors force-unwrap CFString/CFBoolean/CFURL from opaque pointers and preference parsing assumes array-of-dictionaries; most TIS/Tool return statuses are not surfaced or tested by injected failure fakes.
  - `KeyKeyBundleDeployer` validates only that `stagedPath` exists, creates the parent directory before deeper validation, and does not verify bundle type/executable/Info.plist/symlink/signature-class before touching the target; `postinstall` extracts `KeyKey.app.tgz` and only checks `-d "$stage/KeyKey.app"` plus post-deploy executable existence; `build-macos.sh --install-user` copies and calls the app binary directly as deployer.
  - `postinstall` unconditionally removes `com.apple.quarantine` from the root-staged archive (line 308) and extracted staged bundle (line 326); `docs/SYSTEM_KNOWLEDGE.md` mandates zero sudo/staging-binary execution and atomic user-domain swap, and tests already exercise locked/unwritable/spaced-CJK deploy paths.
  - Updater staging creates the temp staging directory with default directory permissions before atomically writing the installer with `newFileMode: 0o600`; signed/unsigned labeling already flows from `dist/SIGNING_MODE` through `verify-signed-artifacts.sh`/notes renderer, but installer placement does not validate expected signature class.
- **Official docs**:
  - Apple InputMethodKit / TIS (Text Input Sources) APIs: https://developer.apple.com/documentation/inputmethodkit and https://developer.apple.com/documentation/carbon/text_input_sources
  - Apple `renamex_np`/`RENAME_SWAP`: `man 2 renamex_np`; https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/rename.2.html
  - Apple Gatekeeper / notarization and quarantine (`xattr`): https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac and https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
  - Apple `#available`/availability checking: https://developer.apple.com/documentation/swift/availability-and-api-levels
  - Apple `NSWorkspace` / `NSPanel` / `NSMenuItem`: https://developer.apple.com/documentation/appkit
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — platform-compatibility and installer hardening scope, error handling, success criteria, constraints.
  - `docs/plans/2026-12-31/keykeymac-hardening/release-trust/SPEC.md` — honest unsigned/signed release materials, signing gates, Gatekeeper guidance.
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md` — offline firewall and privacy/license guardrails.
  - `docs/SYSTEM_KNOWLEDGE.md` — authoritative macOS platform hidden truths and prohibited installer behaviors that must not be regressed.
  - `AGENTS.md`, `CONTRIBUTING.en.md` — contributor scope/constraints and build/test quickstart.
