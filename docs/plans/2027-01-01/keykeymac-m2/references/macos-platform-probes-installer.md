# Reference: macOS Platform Capability Probes, Safe Accessors, and Installer Placement

- **Verified**: 2027-01-01 by inspecting `MacOS/IME/AppDelegate.swift`, `MacOS/IME/KeyKeyInputController.swift`, `MacOS/IME/main.swift`, `MacOS/Shared/PlistStore.swift` (`KeyKeyBundleDeployer`), `MacOS/Preferences/UpdateChecker.swift`, `Packaging/macOS/scripts/{preinstall,postinstall}`, `Packaging/macOS/Uninstall KeyKeyMac.command`, `Tools/build-macos.sh`, `docs/SYSTEM_KNOWLEDGE.md`, `MacOS/Tests/KeyKeyMacTests.swift`; local macOS 28.0 (arm64).

## Platform Integration Inventory (code-evidenced)

| Integration | Location (baseline) | Current Guarding / Gap | Target Fallback Contract |
|---|---|---|---|
| `dlopen`/`dlsym` HIToolbox private symbols `_TSMCopySelectableInputSourcesInUIOrder`, `_InvalidateAllEnabledInputSourceState` | `AppDelegate.swift:190-235` | `dlopen`/`dlsym` guarded; logs `[KeyKeyMac] HIToolbox dlopen failed; keeping existing input source pasteboards`; missing symbols skip pasteboard rebuild | Extract into `KeyKeyPlatformGuards` probe struct (injectable resolver for tests); missing `dlopen`/sym → no pasteboard mutation, log degradation, return `.unavailable`; never crash |
| TIS property accessors (`TISGetInputSourceProperty` → CFString/CFBoolean/CFURL) | `AppDelegate.swift:16-30` | Direct `Unmanaged<CFString/CFBoolean/CFURL>.fromOpaque(...).takeUnretainedValue()` force-cast assumptions | Check `CFGetTypeID(raw)` matches expected (`CFStringGetTypeID`, `CFBooleanGetTypeID`, `CFURLGetTypeID`) before bridging; unexpected type → nil/false fallback; never force-cast |
| TIS preferences domains (`com.apple.inputsources` `AppleEnabledThirdPartyInputSources`; `com.apple.HIToolbox` `AppleEnabledInputSources`) | `AppDelegate.swift:32-53` | `raw as? [[String: Any]]` only; dict/nil/other shapes return false (no crash but no diagnostic) | Pure parser `KeyKeyTISPreferencesParser.enabledEntryFound(rawAny:)` tolerant of nil/array/dict/string/non-dict entries; returns typed `.enabled/.disabled/.malformed`; malformed reported diagnostic, treated as not-enabled safety; tests inject malformed plists |
| TIS register/enable/select/unregister statuses | `AppDelegate.swift:277-330, 346` | `TISSelectInputSource` checks `== noErr`; register/enable status ignored/silent | Typed `KeyKeyTISStatus` wrapper methods returning enum/result; non-zero status logged with diagnostic; callers surface guidance, keep typing functional; injectable `KeyKeyTISBackend` for tests |
| `TISCreateInputSourceList` / primary source discovery | `AppDelegate.swift:56-111` | `as? [TISInputSource]` optional; returns [] fallback | Keep optional fallback; filter unexpected null/empty entries; probe returns [] + diagnostic when list unavailable |
| HIToolbox pasteboard caches (`AppleInputSourcesInUIOrderPasteboard`, `AppleEnabledInputSourcesPasteboard`) | `AppDelegate.swift:150-275` | Clear/rebuild only when private sym resolves; missing symbol preserves pasteboards | Probe private symbols before mutating; preserve existing pasteboard if unavailable; log degradation; tests inject missing resolver and assert no clear/rebuild calls |
| `com.apple.IntlDataCache.le*` cache flush | `build-macos.sh:283-290`, `postinstall` ~480-503, Uninstall command | Script guards `/var/folders/*` prefix; ignores failures | Keep guarded wildcard only under `DARWIN_USER_CACHE_DIR` `/var/folders/*|/private/var/folders/*`; missing/odd path → skip with diagnostic, no broad deletion |
| `lsregister` | `build-macos.sh`, `postinstall`, Uninstall command | checks `-x` before use; failures ignored | Probe executable existence; absent → log notice, continue install/registration fallback; never fail install solely on lsregister |
| `#available(macOS 14.0, *)` menu badge (`NSMenuItem.badge`) | `AppDelegate.swift:569-570`, `KeyKeyInputController.swift:583-584` | compile-time availability guard only | Keep compile guard; add runtime `KeyKeyMenuBadgeSupport` probe (`NSMenuItem.instancesRespond(to:)`/class availability) + pure decision helper tested with injected availability; unsupported → omit badge, keep menu item functional |
| `NSWorkspace.openApplication` / opening Preferences/installer | `AppDelegate.swift:727-742`, `UpdateCoordinator.swift` (opener closure) | `NSWorkspace.shared.open` returns Bool; AppDelegate ignores result; update coordinator handles false → launchFailed | Typed helper `KeyKeyWorkspaceOpener.open(url:configuration:) -> Result<Void, Error>` wrapping `NSWorkspace.open` with error handler/result; callers log/report failure and show guidance; injectable opener closure in tests (fake failing opener) |
| `NSSound.beep()` | `KeyKeyInputController.swift:439` | unconditional call | Guard via injectable `KeyKeySoundBeeping` protocol/closure (production wraps `NSSound.beep`); missing/failing beep never affects key handling; test asserts typing outcome unchanged with failing beep |
| Panel `.statusBar` ordering (`isFloatingPanel` before `level = .statusBar`) | `FloatingBarPanel.swift` (see SYSTEM_KNOWLEDGE §4) | existing ordering; tests cover `panelLevel` | Preserve ordering + source/behavior regression test; invalid/unavailable panel level falls back to `.floating` with diagnostic |
| Installer/deployer tools: `dscl -plist` + `plutil`, `/usr/bin/perl` privilege drop, `SYS_renameatx_np` (`RENAME_SWAP`), `xattr`, `tar`, `chflags`, `codesign`/`pkgutil`/`spctl` | `Packaging/macOS/scripts/postinstall`, `PlistStore.swift:948-1065` | `dscl` piped to `plutil` with fallback Perl `getpwnam` and `/Users/$user`; `PERL_DEPLOY_BUNDLE` handles `EXDEV`/`ENOTSUP`/`EINVAL`/`EPERM`/`EACCES` with ditto+rename/backup rollback; `postinstall` validates only existence/`KeyKey.app` dir + post-deploy executable; unconditional quarantine strip at lines 308/326; `KeyKeyBundleDeployer` validates only staged existence and creates parent before deeper checks | Add typed validation/failure reasons; validate staged input/archive/bundle before target mutation; preserve fallback chain; missing tool (`plutil`, `ditto`, `codesign`) → clear non-destructive error; tests with fake PATH tools/missing tools |

## Contract Details

### Platform guards module (macOS-owned, Shared)

- New `MacOS/Shared/KeyKeyPlatformGuards.swift` (Foundation + Darwin + Security only; no networking; audited as Shared). It holds:
  - `KeyKeySymbolLookup` protocol/struct with production `dlopen`/`dlsym` resolver (caller must `dlclose` via `defer`) and injectable fake for tests.
  - `KeyKeyTISPreferencesParser` pure functions for raw preference values (`Any?`/plist data) → typed status; no force casts.
  - `KeyKeyPlatformDiagnostics` log sink (closure/`NSLog` production; test captures) for degradation notices.
  - `KeyKeyTISStatus` enum (`ok`, `notFound`, `notEnableCapable`, `notSelectCapable`, `osStatus(Int32)`, `unavailable`), mapped from `OSStatus`.
  - `KeyKeyMenuBadgeSupport` pure decision (availability flag + selector/class responds probe) for IME/UI callers.
  - `KeyKeyWorkspaceOpening` protocol + production wrapper around `NSWorkspace` returning `Result<Void, Error>`; `KeyKeySoundBeeping` protocol with production `NSSound.beep()`.
  - `KeyKeyBundleSigningClass` enum: `.unsigned`, `.adHoc`, `.developerID(identifier: String?, teamID: String?)`, `.invalid(reason)` using `Security` framework `SecStaticCodeCreateWithPath`, `SecCodeCopySigningInformation` (`kSecCSSigningInformation`, `kSecCodeInfoIdentifier`, `kSecCodeInfoFlags` with `kSecCodeSignatureAdhoc`, `kSecCodeInfoTeamIdentifier`, `kSecCodeInfoCertificates`), and **`SecStaticCodeCheckValidity`** with `kSecCSCheckAllArchitectures | kSecCSStrictValidate` (verified locally 2027-01-01: `swiftc -framework Foundation -framework Security` probe on `/bin/ls` returned `create=0`, info keys incl. `flags`/`identifier`/`certificates`, `valid=0`; note `SecCodeCheckValidity` takes `SecCode`, `SecStaticCodeCheckValidity` is the static-code API); link `-framework Security` into IME and Preferences compile commands and add `Security` to `Package.swift` linkedFramework (system framework; privacy audit allowlist needs only network framework check, but update test fixtures/docs).
  - Note: `KeyKeyTISInputSources`/`KeyKeyWorkspaceOpener` remain in IME/Shared as appropriate; pure parsing/probes moved to Shared for testability; IME compile units may use IME-specific AppKit wrappers.

### `KeyKeyBundleValidator` (Shared, used by `KeyKeyBundleDeployer` + tests)

`validateStagedBundle(at stagedPath: String, expectedSigningClass: KeyKeyExpectedSigningClass) -> Result<KeyKeyValidatedBundle, KeyKeyBundleValidationError>`

Steps (all before any target mutation/parent creation):
1. `lstat` staged path: exists, is real directory, not symlink (reject `S_IFLNK`).
2. Bounded recursive walk with `lstat`/`openat`-style no-follow checks (use `FileManager` only after `lstat`; for each entry reject symlinks, sockets/FIFOs/devices, path names containing `/` already impossible, reject absolute/`..` not possible in FS walk; cap entries e.g. 50,000 and depth 64).
3. Required structure: `Contents/MacOS/KeyKey` regular file + owner-executable bit (`S_IXUSR`); `Contents/Info.plist` regular file, parse via `PropertyListSerialization` (reject non-dict), require `CFBundleIdentifier == "com.keithli.inputmethod.KeyKey"`, `CFBundleExecutable == "KeyKey"`, `CFBundleShortVersionString` matching semver pattern `^[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9.-]+)?$`; optional expected version/identity parameter matches if provided.
4. Reject `Contents/MacOS/KeyKey` pointing to symlink; reject nested `KeyKeyPreferences.app` invalid? validate presence of nested prefs bundle's `Contents/MacOS/KeyKeyPreferences` executable if present (required in package layout).
5. Signature class check (when `expectedSigningClass != .any`):
   - `.adHocOrUnsigned`: accept `.adHoc` or `.unsigned`; must not claim signed.
   - `.developerID`: accept only `.developerID` with valid signature (`SecCodeCheckValidity`/`codesign --verify`-equivalent), reject `.adHoc`/`.unsigned`/`.invalid`.
   - `.anyValid`: accept `.adHoc` or `.developerID`; reject `.invalid`/completely unsigned? Local `--deploy-bundle` in unsigned build stages ad-hoc signed build (build script signs ad-hoc), so `.adHoc` accepted; unsigned plain directory could be rejected.
6. Errors typed: `.missing`, `.notDirectory`, `.symlinkRejected`, `.unsafeEntry(path)`, `.missingExecutable`, `.notExecutable`, `.missingInfoPlist`, `.invalidInfoPlist(reason)`, `.identityMismatch(expected, actual)`, `.versionMismatch(...)`, `.signatureClassMismatch(expected, actual)`, `.tooLarge`, `.unreadable(path, errno)`.

Deployer changes (`KeyKeyBundleDeployer.deployBundleAtomically`):
- Validate staged bundle BEFORE creating parent directory or clearing target immutable flag; validate target parent: if exists must be real directory not symlink; target if exists must be real directory not symlink/not device; reject parent/target on different volume only for swap? existing EXDEV copy handling preserved.
- Then perform existing same-volume sibling copy (`ditto`) + `RENAME_SWAP`/rollback with `EXDEV` fallback; verify deployed `Contents/MacOS/KeyKey` exists executable; on any failure restore previous bundle and leave no staging leftovers.
- Preserve existing behavior: never executes staged binary, no sudo, never deletes user data.
- CLI `--deploy-bundle <staged> <target>` accepts optional `--expect-signing <adhoc|developer-id|any>` (or env `KEYKEY_EXPECT_SIGNING_CLASS` set by build script); `build-macos.sh --install-user` passes expected class based on `SIGNED_MODE` (`.adHocOrUnsigned` when unsigned, `.developerID` when signed).

### Installer `preinstall`/`postinstall` validation & quarantine

- `preinstall`: stops running KeyKey/KeyKeyPreferences processes (existing; preserve). No user data modification.
- `postinstall`:
  1. Validate root-staged archive `/Library/Application Support/KeyKeyMac/KeyKey.app.tgz`: exists, regular file, not symlink (`lstat`), app-owned path; list archive entries before extraction (`tar -tzf`/`tar -tvzf` as user) via a Perl/shell validator rejecting absolute paths, `..` components, symlink (`l`), hardlink (`h`), device/FIFO (`b`/`c`/`p`) entries, and unexpected top-level names (only `KeyKey.app/...`); reject dangerous count/size excess; fail before extraction/target change.
  2. Extract as user into `mktemp -d` under `~/Library/Caches` (0700).
  3. Validate extracted `KeyKey.app` (no symlinks; required executable regular+executable; `Info.plist` valid via `/usr/bin/plutil -lint` and `plutil -extract CFBundleIdentifier raw -o -` equals `com.keithli.inputmethod.KeyKey`; `CFBundleExecutable`; optional version check if marker provided).
  4. Expected signing class from root-owned payload marker `/Library/Application Support/KeyKeyMac/expected-signing-class.txt` (written by `build-macos.sh` package payload; values `adhoc` or `developer-id`): if `developer-id`, require `/usr/bin/codesign --verify --deep --strict` success and `codesign -dv --verbose=4` shows Developer ID Application authority + hardened runtime flag; if `adhoc`, require `codesign --verify --deep --strict` success (ad-hoc) and never label as signed; missing marker → default `adhoc`? Fail closed for signed pkg? Build writes marker for both modes; if missing, emit diagnostic and treat as `adhoc` only when package unsigned? Safer: if marker missing, fail validation with clear error (installed pkg always produced by build script). Tests cover both.
  5. **Quarantine**: remove `com.apple.quarantine` only from validated app-internal staging paths (`$STAGING_TGZ` after archive validation if needed, and `$stage/KeyKey.app` after bundle+signature validation), immediately before deploy; never `xattr -dr` on user downloads/arbitrary paths; if removal fails, continue (installer payload from signed/validated package is trusted) and log diagnostic; no global Gatekeeper disabling.
  6. Clear `UF_IMMUTABLE` on target before swap (existing) only after all validations; deploy via existing Perl `SYS_renameatx_np` with rollback; verify deployed executable; clean staging (`rm -rf "$stage"`) on success and failure.
- `KeyKeyBundleSigningClass` also allows updater placement honesty? Updater validates downloaded installer is a regular file with safe name, non-empty, bounded, digest+signature verified before staging; staging directory created 0700 (new: use `FileManager.createDirectory(withIntermediateDirectories:attributes:[.posixPermissions: 0o700])` + verify) and file atomic 0600; no target bundle mutation by updater itself (Installer.app later installs). Document that updater placement = staging only, and Open Installer explicit.

### Signed/unsigned labeling

- `dist/SIGNING_MODE` continues to record `unsigned-unnotarized` or `signed-notarized`, derived from actual build/signature checks; never label ad-hoc/unsigned as signed/notarized. Update authenticity statement/signing is separate project key mode (see `ed25519-cryptokit.md`).
- Postinstall `expected-signing-class.txt` is generated from `SIGNING_MODE`/`SIGNED_MODE` by `build-macos.sh`; packaged into pkg payload (root-owned). Release notes renderer receives `--signing-mode` (Apple) and `--update-auth-mode` (project authenticity: signed/unsigned) + optional fingerprint; notices are honest and never overclaim.
- Tests assert unsigned fixtures cannot be labeled signed, signed builds fail closed when verification incomplete, and postinstall rejects signed-mode bundle lacking Developer ID signature while leaving previous install untouched.

## Documentation URLs

- InputMethodKit / TIS: https://developer.apple.com/documentation/inputmethodkit · https://developer.apple.com/documentation/carbon/text_input_sources
- `renamex_np`/`RENAME_SWAP`: local `man 2 renamex_np`; https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/rename.2.html
- Security framework static code APIs: https://developer.apple.com/documentation/security/seccodestaticcode · https://developer.apple.com/documentation/security/seccodecopysigninginformation
- Gatekeeper / notarization / quarantine: https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac · https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
- Availability checking: https://developer.apple.com/documentation/swift/availability-and-api-levels
- AppKit `NSWorkspace`/`NSPanel`/`NSMenuItem`: https://developer.apple.com/documentation/appkit
