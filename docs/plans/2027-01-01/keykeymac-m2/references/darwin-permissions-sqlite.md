# Reference: Darwin Owner-Only Permissions, Safe Migration, and SQLite Sidecars

- **Verified**: 2027-01-01 by inspecting `MacOS/Shared/PlistStore.swift`, `MacOS/Preferences/PreferencesStore.swift`, `MacOS/Shared/CinHelper.swift`, `MacOS/Shared/KeyKeyEngineWrapper.swift`, `EngineRust/src/user_db.rs` (read-only context), `Packaging/macOS/scripts/postinstall`, and Darwin APIs in SDK headers.

## Current Behavior (Baseline Evidence)

| Location | Current behavior | Gap |
|---|---|---|
| `KeyKeyPlistStore.resolveUserConfigDir` (`PlistStore.swift:159-176`) | `fm.createDirectory(atPath:withIntermediateDirectories:true)` with default attributes (0755 under default umask); override/`KEYKEY_USER_DIR` dirs created the same way | No 0700 guarantee; existing dir modes never tightened |
| `KeyKeyPlistStore.writeDataAtomic` (`PlistStore.swift:301-406`) | New files use `newFileMode ?? 0o644`; existing target mode read via `lstat`, temp created 0600 then `fchmod` back to the existing mode (can preserve 0644/0666); existing special bits preserved by `& 0o777` mask handling | New files 0644; broad existing modes preserved/widened; no special-bit stripping; `createDirectory` for parents has default mode |
| `PreferencesStore.saveAll` (`PreferencesStore.swift:737-900`) | Writes module `.plist`s, canned categories, custom associated/English files via `saveAtomic`/`writeTextAtomic` SSOT | Inherits 0644 default |
| `CinHelper.installCinHeadless` (`CinHelper.swift:451-487`) | Writes `.cin` under `<userDir>/DataTables/Generic/` and plists via SSOT | Inherits 0644/default dirs |
| `KeyKeyPlistStore.signalConfigReload` (`PlistStore.swift:931-947`) | Writes `.keykey_reload_gen` via `writeTextAtomic` | Inherits 0644 |
| `KeyKeyRuntime`/`KeyKeyPhraseBridge` (`KeyKeyEngineWrapper.swift:163-230`, `55-160`) | Rust engine opens/creates `OVIMMandarinPackage/SmartMandarinUserData.db` and SQLite WAL/SHM/journal/epoch sidecars using process umask; Swift wrapper does not tighten modes | DB and sidecars may be 0644; wrapper does not lock phrase bridge |
| `EngineRust/src/user_db.rs` (read-only downstream) | `open_or_init_user_phrase_db` creates parent dirs + DB; WAL enabled; epoch sidecar written; `PERSIST_WAL=1`, `-wal` can be 0 bytes | Must not edit directly; enforced at macOS layer + sync guards if ever required |
| `Packaging/macOS/scripts/postinstall` (`PERL_HEAL_ROOT_DIRS`, lines 72-118) | Repairs legacy `uid 0` `~/Library/Input Methods`/`Caches` using `O_RDONLY|O_NOFOLLOW|O_DIRECTORY` fd + `fchown`/`fchmod(..., mode | 0700)` | Already preserves 0700; must not be weakened or widened to user data root |

## Darwin API Facts Used by the Design

| API | Fact | Obligation |
|---|---|---|
| `lstat(2)` | Does not follow symlinks; returns `st_mode` type bits, `st_nlink`, `st_uid` | Use to classify entries (`S_IFDIR`, `S_IFREG`, `S_IFLNK`, others), detect hard links (`st_nlink > 1`) and non-user owners |
| `open(2)` with `O_RDONLY|O_NOFOLLOW|O_DIRECTORY` | Fails with `ELOOP`/`ENOTDIR` if path is symlink/non-directory; fd pinned to inode (TOCTOU-safe against path replacement) | Open dirs for traversal/chmod; use `fchmod` on pinned fd; skip symlinks before descending |
| `fstat(2)` + `fchmod(2)` | Operate on fd, cannot follow a symlink swap; `fchmod` strips setuid/setgid/sticky when mode lacks them (use explicit `0700`/`0600`) | Tighten dirs to `0700`, files to `0600`; read `st_mode` before chmod to avoid redundant writes (idempotence) |
| `open(2)` with `O_CREAT|O_EXCL`, mode `0600` + `umask` | New file descriptor created with requested mode filtered by umask; `0600 & ~umask` never adds group/other bits | `writeDataAtomic` opens temp with `0600`, then `fchmod(fd, 0o600)` before write/fsync/rename (no exposure window) |
| `rename(2)` + parent dir `fsync` | Existing atomic replace pattern (`buildAtomicSiblingTempPath` + `rename` + parent fsync) | Keep; final file mode is 0600; never chmod sibling temp after rename |
| Hard links (`st_nlink > 1`) | `chmod` changes inode mode affecting every link, including a hard link outside the app tree | Detect `st_nlink > 1` regular files: do not chmod; report as residual untightened with clear reason |
| ACLs (`acl_get_file`, `ACL_TYPE_EXTENDED`) | POSIX mode `0600` does not necessarily override an explicit extended ACL granting another user access on macOS | Probe for non-trivial extended ACL; if present, do not claim full protection: report path as residual/untightened diagnostic (do not strip ACLs non-destructively) |
| `UF_IMMUTABLE` / `schg` flags | `chmod`/`open` may fail with `EPERM` on immutable files or read-only dirs | Never clear flags, delete, move, or truncate to force chmod; record failure `(path, errno)` and continue non-fatally; report warning |
| Root-owned entries | A legacy root-owned file under user data root cannot be chmodded by user | Leave untouched with diagnostic; installer `PERL_HEAL_ROOT_DIRS` only repairs `Library`/`Input Methods`/`Caches`, never user data root |
| `FileManager.createDirectory(attributes:)` | `withIntermediateDirectories: true` with `.posixPermissions` may not uniformly guarantee mode on every created level across OS versions | Create app-owned dirs explicitly then verify/tighten with `fchmod` on an `O_NOFOLLOW|O_DIRECTORY` fd |

## Owner-Only Permission Contract (design-owned)

- **App-owned user data root**: default `~/Library/Application Support/KeyKey`; explicit override directories supplied via API/`KEYKEY_USER_DIR`/`KEYKEYWIN_USER_DIR` are treated as app-managed user roots. `resolveDataDir` (bundled read-only resources) and user-selected import/export files are never modified.
- **Directories**: mode `0700` (owner rwx only; no group/other bits, no setuid/setgid/sticky).
- **Regular files**: mode `0600` (owner rw only). Includes preference `.plist`s, `UserCannedMessages.plist`, `CustomAssociatedPhrases.txt`, `CustomEnglishTranslation.txt`, `.keykey_reload_gen`, installed custom `.cin` tables, and `SmartMandarinUserData.db` plus `-wal`, `-shm`, `-journal`, and `.epoch` sidecars.
- **Creation**: new directories created `0700`; new files opened `0600` at creation; replacing an existing file always results in `0600` (broad modes tightened; never broadened).
- **Migration**: iterative, non-recursive-following walk from resolved user data root:
  - Only `lstat`-identified real directories (open `O_NOFOLLOW|O_DIRECTORY`, `fchmod(fd, 0700)`) and regular files (`open(O_RDONLY|O_NOFOLLOW)` where possible + `fchmod(fd, 0600)`) are tightened.
  - Skip symlinks, sockets/FIFOs/devices, and regular files with `st_nlink > 1` (report each as residual/skipped).
  - Never chmod parents above root; never touch `resolveDataDir`; never delete/truncate/move/rename user data.
  - Idempotent: entries already at target mode are not chmod'd (no data rewrite); second run produces an empty changed set and no error.
  - Bounded: iterative traversal with configurable entry/time cap (`KEYKEY_PERMISSION_MIGRATION_MAX_ENTRIES` default e.g. 20000, wall clock cap e.g. 2 s for IME startup); on cap, stop and report `incomplete: true` with remaining/unprocessed disclosure.
  - Returns structured report: `root`, `changedPaths`, `skippedSymlinks`, `skippedHardlinks`, `skippedNonRegular`, `failures[(path, errno, step)]`, `residualACLPaths`, `incomplete`, `durationSeconds`. Never includes file contents or secrets.
  - Diagnostics: logged via `NSLog` with non-sensitive paths (user-relative basenames or redacted home), surfaced in Preferences as localized non-modal warning listing counts/representative failed paths; never blocks app start or typing.
- **SQLite sidecars**: because the shared Rust engine creates sidecars after opening SQLite, macOS layer:
  1. Creates/tightens `OVIMMandarinPackage` directory to `0700` before engine open (directory execute block prevents other users traversing/reading files even inside a tiny create→chmod window).
  2. Calls `tightenSQLiteArtifacts(dbPath:)` (db + sidecars + parent dir) under the Swift runtime/bridge lock immediately after `kk_runtime_create`, after reload/save operations that may touch DB, and after mutating phrase-bridge calls; startup migration covers pre-existing files.
  3. Documents residual race honestly: sidecars are created by shared Rust code with process umask, so a ms-scale `0644` atime before wrapper chmod may exist on disk, but the parent `0700` directory prevents other local accounts from opening/listing them; future upstream `user_db.rs` change may set modes natively (route to `keithligh/KeyKeyWin`, not edited here).
- **Existing tests**: update `KeyKeyMacTests` permission assertions: fresh `writeTextAtomic` 0600; permissive existing file (0644/0666) tightened to 0600; existing 0600 preserved; temp files zero leftovers; migration content byte-for-byte preservation; symlink/hardlink/unwritable edge cases; `uninstaller` preserves user data unless explicit purge.

## SQLite WAL Facts (context)

- `-wal`, `-shm`, `-journal` are created by SQLite in the DB directory; `PERSIST_WAL=1` in Apple `libsqlite3.dylib` truncates `-wal` to 0 bytes on last close instead of unlinking (see `docs/SYSTEM_KNOWLEDGE.md` §10).
- `user_db.rs` also writes an epoch sidecar (`*.epoch`) and temp atomic files; migration must cover hidden/leftover app-owned files and symlinks safely.
- Tests can create SQLite DB/WAL via the engine in a temp user root and verify modes of all sidecars after wrapper tightening.

## Documentation URLs

- Apple File System Programming Guide — POSIX permissions/ACLs: https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/FileSystemOverview/FileSystemOverview.html
- Apple `FileManager` attributes/`posixPermissions`: https://developer.apple.com/documentation/foundation/filemanager
- SQLite WAL and sidecar files: https://www.sqlite.org/wal.html
- Darwin `chmod(2)`/`lchmod(2)`/`fchmod(2)` and `open(2)` (`O_NOFOLLOW`/`O_DIRECTORY`): local `man 2 chmod`, `man 2 open`, https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/chmod.2.html
