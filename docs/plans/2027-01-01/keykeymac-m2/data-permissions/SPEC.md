# Spec: Owner-Only Local Data Protection and Safe Permission Migration

- **Date**: 2027-01-01
- **Feature**: Owner-Only Local Data Protection and Safe Permission Migration
- **Batch**: keykeymac-m2 (group 2 of 7)

## Goal
Protect all user phrases, settings, preferences, custom tables, and related local application data so only the owning macOS account can read or write them, and safely migrate existing permissive installations without losing or corrupting any user data.

## Scope

### In Scope
- Enforcing owner-only permissions (0700 directories, 0600 files) for the user data root `~/Library/Application Support/KeyKey` and every app-managed descendant: preference `.plist` files, `UserCannedMessages.plist`, `CustomAssociatedPhrases.txt`, `CustomEnglishTranslation.txt`, `.keykey_reload_gen`, installed custom `.cin` tables under `DataTables/Generic/`, the `OVIMMandarinPackage/` directory, the phrase database `SmartMandarinUserData.db`, and its SQLite sidecars (`-wal`, `-shm`, `-journal`, epoch `.epoch` sidecar).
- Restrictive creation for new data: directory creation uses 0700 and new file/atomic-write creation uses 0600 from the first instant, with no group/other exposure window; replacing an existing file never widens a private mode and tightens a previously permissive mode.
- Safe, idempotent migration of existing app-owned user data at startup/preferences initialization: tighten directories and regular files to 0700/0600 while preserving contents byte-for-byte and keeping SQLite/plist/.cin data usable after migration.
- Explicit handling of migration edge cases: symlinks and non-regular entries are never followed or chmodded, paths outside the app-owned user data root are never modified, read-only/immutable/root-owned/unwritable entries do not cause destructive deletion or data loss, and failures are reported clearly and non-fatally where safe.
- Documentation updates so privacy/security statements and installer/uninstaller behavior accurately describe the actual owner-only protection and migration rather than overpromising or silently broadening permissions.

### Out of Scope
- Changing macOS file-system encryption, full-disk encryption, sandboxing, Keychain storage, or user account security.
- Encrypting local data at rest or adding password/key management for user phrases.
- Modifying files explicitly chosen by the user through open/save panels for import/export (their ownership/permissions follow normal user-selected file semantics), or modifying shared system/application bundle data under `/Library/Application Support/KeyKeyMac` and `/Library/Input Methods`.
- Editing `EngineRust/`, `DataTables/`, or `Tools/BuildDatabase.py` directly in this macOS repository (shared-engine changes must go through `keithligh/KeyKeyWin` and/or idempotent sync guards); any macOS-side enforcement lives in macOS-owned paths.
- Changing the SQLite WAL schema/data-format compatibility with KeyKeyWin, or rewriting user data formats.
- Purchasing Apple credentials or changing packaging/signing mode behavior covered by sibling specs.

## Functional Behaviors (BDD)

### Requirement 1: Newly created app-managed user data is owner-only from creation
**GIVEN** a user with a fresh or existing account runs KeyKey or KeyKeyPreferences and creates or updates app-managed data (preferences save, user phrase add/edit/import, custom `.cin` install, custom associated-phrase or English-translation save, canned messages, reload marker, phrase database creation/WAL writes)
**WHEN** the app creates the user data root, subdirectories, and files (including atomic temporary files and SQLite sidecar files)
**THEN** every app-owned directory is mode 0700 and every app-owned regular file is mode 0600 while owned by the user, with no group/other read, write, or execute bits at any point during creation or replacement
**AND** atomic writes replace data durably without leaving permissive temporary files behind, and existing private modes are never widened (any previously broader mode is tightened to owner-only)

**Uncertainty Level**: Known

### Requirement 2: Existing permissive user data migrates safely and idempotently
**GIVEN** an existing installation whose app-owned `~/Library/Application Support/KeyKey` tree contains readable-by-others directories/files (for example legacy 0755/0644 plists, phrase database with WAL/epoch sidecars, custom `.cin` tables, and custom phrase/English files)
**WHEN** the app starts or Preferences initializes and runs the permission migration
**THEN** it tightens the app-owned root and all regular descendant directories/files to 0700/0600, preserves all data content and file names, and the migrated preferences, phrases, custom tables, and database remain fully readable/writable by the app with existing golden behaviors intact
**AND** running migration again is a no-op with no data rewrite, no error, and no re-broadened permissions, and the migration completes within a bounded time without blocking typing startup unreasonably

**Uncertainty Level**: Known

### Requirement 3: Migration fails safely for hostile, unexpected, or unwritable entries
**GIVEN** an app-owned user data tree containing symlinks, hard links outside the tree, non-regular entries, paths with CJK/emojis/spaces, a read-only directory or immutable file, or a partially unreadable/corrupt entry
**WHEN** migration encounters those entries or cannot tighten a path
**THEN** it never follows symlinks, never chmods paths outside the app-owned user data root, never deletes, truncates, or moves user data to make chmod succeed, and leaves unaffected files/entries correctly tightened
**AND** it reports which migration step/path failed with a clear, non-destructive user-visible warning or diagnostic (without secrets), continues safely where possible, and does not prevent the app from preserving usable existing data or starting up

**Uncertainty Level**: Known

### Requirement 4: Permission behavior is verified by isolated tests and documented truthfully
**GIVEN** the repository source, tests, packaging scripts, and user documentation
**WHEN** the build/CI test suites and documentation checks run
**THEN** automated tests in unique temporary directories assert fresh-creation modes, migration modes and content preservation, idempotence, symlink/unwritable/corrupt edge cases, SQLite WAL/sidecar behavior, and that app code never writes outside the test root or follows symlinks
**AND** `README.md`/`README.en.md`, `ReleaseNotes.md`, installer text, and `docs/SYSTEM_KNOWLEDGE.md` accurately describe the owner-only data protection and safe migration, the uninstaller still preserves user data by default and purges it only on explicit request, and the installer's user-directory repair keeps 0700 directory privacy

**Uncertainty Level**: Known

## Error and Edge Cases

- **Authorization boundaries**: only the owning uid may read/write app-managed data; migration runs in the user's own session as the user and never escalates privileges or uses root to chmod user files; installer root-side repair of legacy root-owned `~/Library/Input Methods`/`~/Library/Caches` keeps 0700 semantics and never follows symlinks; tests use temporary directories and never touch the real home directory or another account's data.
- **Data boundaries**: migration applies to the entire app-managed user data tree including hidden files, subdirectories, installed `.cin` files, plist documents, phrase DB and `-wal`/`-shm`/`-journal`/epoch sidecars, custom text files, and reload marker; it must not change parent directories (`~/Library`, `~/Library/Application Support`) or unrelated files; empty files/directories, very long/CJK/emoji paths, Unicode filenames, files already 0600/0700, files with setuid/setgid/sticky bits (never leave group/other access or unsafe special bits), and SQLite files held open by another process must be handled deterministically; hard links to files outside the root must not be used to chmod external content.
- **External dependency anomalies**: macOS file-system permission/ACL behavior differences (ACLs granting other users access even when POSIX mode is 0600), `UF_IMMUTABLE`/`schg` flags, read-only directories, TCC-protected paths, sandboxed containers, network/external home volumes, disk-full during atomic write, and SQLite creating sidecars through the engine before a Swift chmod path runs must all leave data intact or report a clear failure; a migration that cannot fully enforce owner-only permissions must state the residual limitation honestly rather than claiming protection.
- **Abuse and invalid state transitions**: a pre-existing symlink at an app-managed filename pointing to a victim file; a directory replaced by a symlink between check and chmod; a malicious file with mode 000/0777; running two app processes concurrently during migration; upgrading from a version that wrote 0644 files and WAL sidecars; downgrading/re-upgrading; uninstalling without purge then reinstall; and a user intentionally setting custom file modes or saving to a user-selected path must be handled without data loss, unintended chmod outside the root, or silent permission widening.
- **Failure handling**: chmod/open/fsync/rename failures must be reported clearly (log/diagnostic and/or UI warning), must not delete or truncate user data, must not leave temporary files with broader permissions, and must not abort typing; migration must complete or report non-zero test failures in CI; permission tests must fail loudly if a file/directory is group/other-accessible; documentation must be updated whenever file layout or protection behavior changes.

## Clarification Questions

None open. The owner pre-authorized the recommended safe choices, recorded below and folded into Scope, BDD, and Error/Edge cases.

### Resolved: Scope of Strict Permissions and Override Directories
- **Background**: User data primarily lives under `~/Library/Application Support/KeyKey`, but `KeyKeyPlistStore.resolveUserConfigDir` also accepts explicit/env override directories used by tests and advanced setups, while `resolveDataDir` points at read-only bundled application resources.
- **Impact**: Determines whether migration may chmod environment-provided directories, and how test fixtures avoid touching the real home.
- **Recommendation**: Enforce 0700/0600 for the app-managed user data tree and for app-created override directories, but never chmod bundled/read-only data directories or paths outside the app-owned user data root; tests use explicit temporary override directories and verify no host-data access.
- **Owner-Accepted Decision**: Protect the app-managed user data root and app-created descendants (including explicit override dirs created by the app) while leaving read-only bundle/data directories, user-selected import/export files, and unrelated parents untouched.
- **Status**: Resolved — folded into Scope (In/Out), Requirement 1–3, and Error/Edge authorization/data boundaries; no open question.

### Resolved: Handling of SQLite Sidecars Created by the Shared Rust Engine
- **Background**: `EngineRust/src/user_db.rs` opens/initializes `SmartMandarinUserData.db` via SQLite WAL and creates `-wal`/`-shm`/`-journal`/epoch sidecars, while `AGENTS.md`/`CONTRIBUTING.en.md` mark `EngineRust/` as a read-only downstream mirror overwritten from `keithligh/KeyKeyWin`.
- **Impact**: Directly editing Rust would conflict with the repository contribution boundary and future syncs; failing to cover sidecars would leak phrase data at 0644.
- **Recommendation**: Specify the observable security requirement across all app-managed data including sidecars, enforce it primarily in macOS-owned Swift/plist/DB-wrapper code (for example restrictive directory/file pre-creation, per-write tightening, and migration) supported by idempotent sync guards where shared-engine behavior is touched, and route any genuinely shared Rust change upstream to `keithligh/KeyKeyWin` rather than editing read-only paths unguarded.
- **Owner-Accepted Decision**: Enforce owner-only permissions at the macOS layer with migration covering DB sidecars; any shared-engine change is upstreamed/sync-guarded and never silently edited in read-only downstream paths.
- **Status**: Resolved — folded into Scope (In/Out), Requirements 1–4, and Error/Edge external/abuse handling; no open question.

### Resolved: Migration Failure Ergonomics
- **Background**: Some existing entries may be immutable, root-owned, on a read-only volume, or otherwise not chmoddable by the user; making migration fatal could block the app, while ignoring failures silently would overclaim privacy.
- **Impact**: Affects startup flow, diagnostics, and honest documentation.
- **Recommendation**: Migrate non-destructively and idempotently, tighten everything possible, keep the app usable, surface a clear localized warning/diagnostic listing un-tightened paths, and document that residual un-tightened entries remain a user-actionable limitation rather than pretending they are protected.
- **Owner-Accepted Decision**: Non-destructive best-effort migration with explicit user-visible/recorded warnings and no data deletion; tests cover partial failure.
- **Status**: Resolved — folded into Scope, Requirement 3, and Error/Edge failure handling; no open question.

## References

- **Key code file paths** (affected by this spec):
  - `MacOS/Shared/PlistStore.swift` — `resolveUserConfigDir` (lines 159–176, creates `~/Library/Application Support/KeyKey` with default `createDirectory` permissions), `resolveDataDir` (179–216, read-only bundle/data resources), `resolveUserPhraseDbPath` (228–231), `pathForModule` (233–240), `pathForUserCannedMessages` (243–245), atomic SSOT `buildAtomicSiblingTempPath` (285–300) and `writeDataAtomic` (301–406; currently creates new files with `newFileMode ?? 0o644` and preserves existing modes), `writeTextAtomic` (408–414), `saveAtomic` (416–426), canned categories save (450–465), custom associated/English saves (661–678, 873–890), reload marker `signalConfigReload` (931–947), `KeyKeyBundleDeployer` (948–1065).
  - `MacOS/Preferences/PreferencesStore.swift` — `userDir`/`userPhraseDbPath` initialization (lines 201–206), `loadAll` (348–540), `saveAll` (737–900) writing module `.plist`s, canned categories, custom associated/English files.
  - `MacOS/Shared/CinHelper.swift` — custom `.cin` install writing under `<userDir>/DataTables/Generic/` (lines 451–487), removal of installed table/plist (493–504).
  - `MacOS/Shared/KeyKeyEngineWrapper.swift` — Swift FFI facade that opens the phrase DB and runtime with user dir (`KeyKeyRuntime.init`/`initializeLocked` lines 163–230; `KeyKeyPhraseBridge` path APIs 55–160).
  - `EngineRust/src/user_db.rs` — `open_or_init_user_phrase_db` (392–470) creates parent dirs/SQLite DB and WAL via `enable_wal_or_fallback`, epoch sidecar path/write (519–625), `commit_user_db_tx`; `EngineRust/src/macos_ffi.rs` — `SqliteDb` open/WAL/busy handling (103–390); `EngineRust/src/atomic_io.rs` — shared atomic write helper.
  - `Packaging/macOS/scripts/postinstall` — `PERL_HEAL_ROOT_DIRS` preserves 0700 repairs (lines 72–118), `deploy_user_bundle` permissions/chflags (295–343); `Packaging/macOS/Uninstall KeyKeyMac.command` — preserve user data by default, purge only on request (lines 95–125).
  - `Tools/build-macos.sh` — install-user staging/copy and cache paths (lines 273–299).
  - `MacOS/Tests/KeyKeyMacTests.swift` — existing atomic-write/permission contracts (e.g., lines ~5059–5074 for 0600 preservation, Section 12/14 filesystem tests), `Tools/audit-privacy-license.py` — artifact/source audits.
- **Exploration findings (direct inspection; CodeGraph index not initialized in this clean worktree)**:
  - Current `KeyKeyPlistStore.writeDataAtomic` starts new files at `0o644` and preserves an existing target's mode; `resolveUserConfigDir` calls `createDirectory` without attributes, so fresh installs currently produce 0755 dirs and 0644 plists.
  - `PreferencesStore.saveAll` writes multiple `com.keykeywin.KeyKey*.plist` files, canned categories, and custom text files; `CinHelper.installCinHeadless` writes custom `.cin` files through the same SSOT, so tightening the SSOT covers most Swift writes, but SQLite-side files created by the Rust engine and directory modes require explicit handling.
  - The phrase DB lives at `<userDir>/OVIMMandarinPackage/SmartMandarinUserData.db` and SQLite produces WAL/SHM/journal/epoch sidecars; `MacOS/Shared/KeyKeyEngineWrapper.swift` serializes runtime access with `NSRecursiveLock`, so a macOS-owned migration/tightening hook is feasible without changing the SQLite schema.
  - Existing `postinstall` deliberately preserves 0700 on repaired root-owned user dirs, and the uninstaller preserves `~/Library/Application Support/KeyKey` by default.
- **Official docs**:
  - Apple File System Programming Guide — POSIX permissions/ACLs: https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/FileSystemOverview/FileSystemOverview.html
  - Apple `FileManager` attributes and `posixPermissions`: https://developer.apple.com/documentation/foundation/filemanager
  - SQLite WAL and sidecar files: https://www.sqlite.org/wal.html
  - Darwin `chmod(2)` / `lchmod(2)` / `fchmod(2)`: https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/chmod.2.html
- **Related project context files**:
  - `docs/plans/2027-01-01/keykeymac-m2/PROPOSAL.md` — local data protection scope, error handling, success criteria, constraints.
  - `docs/SYSTEM_KNOWLEDGE.md` — sections 3, 7, 10 on user-domain install, root-dir healing, and SQLite WAL/immutable-read contracts.
  - `docs/plans/2026-12-31/keykeymac-hardening/privacy-and-upstream/SPEC.md` — privacy/offline/upstream-sync guardrails.
  - `README.md`, `README.en.md`, `ReleaseNotes.md` — privacy/data-storage claims that must match actual protection.
  - `AGENTS.md`, `CONTRIBUTING.en.md` — read-only downstream `EngineRust/` boundary and contributor constraints.
