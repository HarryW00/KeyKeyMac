# KeyKeyMac Milestone 2 — Maintainer Release Materials Draft

> **Maintainer draft.** This file is a source of truth for the maintainer when
> finalizing release notes after review and merge. It is **not** a release
> announcement, does **not** create or imply a tag, GitHub Release, merge, or
> version bump, and adds **no new version heading**. Milestone 2 is delivered as
> one **draft pull request** against `main` from
> `feature/keykeymac-m2-hardening` and is **not merged**. The canonical version
> remains `1.1.4` until the maintainer performs a release-time version bump.

## 1. Draft status and use

- **Draft state:** maintainer-draft material only; no public release, tag, or
  merge has been created for Milestone 2.
- **How to use at release time:** after owner review and merge, the maintainer
  copies/curates the relevant sections into `ReleaseNotes.md` for the new
  version, fills in the verification evidence placeholders, renders release
  notes with `Tools/release/render-release-notes.py` (which adds the honest
  bilingual Apple-signing and update-authenticity notices), and follows
  `docs/RELEASE_PROCEDURE.md`.
- **Scope rule:** no version bump, no new version section, no release creation,
  no tag, no merge, and no fork-only secret names or tokens belong in this draft
  or in the contributor PR.

## 2. Milestone 2 summary (truthful protections)

Milestone 2 hardens offline trust, local data privacy, delivery, and the engine
boundary without adding third-party dependencies or network access beyond the
user-initiated updater in `KeyKeyPreferences.app`.

### 2.1 Signed update authenticity and honest unsigned refusal

- Releases can carry a detached Ed25519 authenticity statement
  (`KeyKeyMac-UpdateAuth.json`) signed offline by a maintainer-held project key
  using Apple CryptoKit (`Curve25519.Signing`; no third-party crates or
  libraries). The statement canonically binds channel (`<owner>/<repo>`), tag,
  version, installer asset name, manifest digest, installer digest, and the
  pinned key fingerprint.
- The app trusts only the public key(s) pinned at build time in the generated
  configuration from `update_public_keys` in `Tools/release-channel.conf` (1–2
  keys support a staged rotation window). Unknown/wrong keys, missing or
  duplicate statements, malformed/non-canonical bytes, oversized input, and
  binding mismatches fail closed.
- **Default mode is explicit `unsigned-unkeyed`.** Because the default
  configuration ships no pinned public key, the in-app updater refuses to check,
  download, stage, or open updates with honest localized guidance rather than
  falling back to checksum-only trust. Manual SHA-256 verification of downloaded
  artifacts or building from source remains the documented path.
- When `update_public_keys` is configured, the release authenticity gate
  (`Tools/release/verify-release-assets.sh`) requires a valid statement matching
  the build artifacts and repository channel; missing/invalid statements block
  publication. CI cannot hold the offline private key, so project-signed
  releases are built, signed, verified, and published locally by the maintainer,
  and are explicitly **not CI-attested** provenance.
- Offline keygen/fingerprint/sign/verify tooling and key custody/rotation rules
  are documented in `docs/KEY_CUSTODY.md`; no private key material is committed
  or stored in CI.

### 2.2 Owner-only local data permissions and safe migration

- App-owned user data under the resolved user data root (default
  `~/Library/Application Support/KeyKey`, plus explicit override/configuration
  directories) is restricted to owner-only access: directories `0700`, regular
  files `0600`.
- Covered files include preference `.plist` files, canned messages, custom
  associated/English phrase text, custom `.cin` tables, the reload marker, and
  the phrase SQLite database plus its sidecars (`-wal`, `-shm`, `-journal`,
  `.epoch`). New writes use `0600` from creation and replacement always results
  in `0600` (broad existing modes are tightened, never widened; special bits are
  stripped).
- Startup/Preferences migration is bounded, iterative, and non-destructive: it
  skips symlinks, hard-linked files, non-regular entries, and entries owned by
  another user; it never deletes, truncates, moves, renames, or clears flags to
  force a permission change. Failures and residuals are reported non-fatally
  (concise `NSLog` summary and localized non-modal Preferences warning), never
  blocking app startup or typing.
- Residual limitations are documented honestly: explicit extended ACLs are
  reported as residual protections rather than stripped; unwritable/immutable or
  root-owned legacy entries are left untouched with diagnostics; shared-engine
  SQLite sidecar creation has a documented millisecond-scale create-then-tighten
  window that is mitigated by the parent `0700` directory and locked wrapper
  tightening after engine calls (the shared Rust code is a read-only downstream
  mirror and is not edited here).
- The installer's legacy `uid 0` repair is preserved only for
  `~/Library`, `~/Library/Input Methods`, and `~/Library/Caches` (`0700`), never
  touching the user data root. The uninstaller preserves user data by default
  and purges it only on explicit `--purge-user-data` request.

### 2.3 CI supply chain, least privilege, and provenance

- All third-party GitHub Actions are pinned to full 40-hex commit SHAs with
  version comments in `Tools/ci-actions.conf`; Rust stable/sanitizer toolchains
  and targets are pinned in `Tools/ci-toolchains.env`; allowed runner labels are
  fixed (`macos-15` / `ubuntu-latest`). Mutable refs, floating toolchains,
  `continue-on-error`, and over-broad permissions are rejected by static checks.
- Workflows declare least-privilege permissions per job, set
  `persist-credentials: false`, keep fork-only Apple signing secrets isolated to
  the fork-only workflow's dedicated ephemeral-keychain step with `if: always()`
  cleanup, and split build/attest/publish jobs so build steps cannot publish.
- Artifact build provenance is attested with the pinned
  `actions/attest-build-provenance` action for final artifacts in trusted release
  contexts. **Public repositories** run attestation fail-closed; **private or
  unsupported repositories** emit an honest notice, skip attestation, publish no
  provenance claim, and still enforce checksum/signing/authenticity gates.
- Fork-only and upstream-ready boundaries are enforced by
  `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode`; fork
  values live in `Tools/release-channel.conf` and the fork-only workflow.

### 2.4 Engine boundary hardening

- The frozen C ABI (61 exported `kk_*` symbols across five families) has a
  documented threading/ownership/error contract in `docs/FFI_CONTRACT.md`:
  independent helpers, caller-serialized runtime/session handles, per-handle
  plist serialization, caller-owned `KkBytes` freed with `kk_bytes_free`, and
  per-export panic containment.
- Swift wrappers enforce lock discipline (`NSRecursiveLock` for runtime/session,
  phrase bridge, and plist handles), and static audit checks reject unlocked FFI
  call sites.
- Deterministic property/mutation/concurrency tests exercise every header symbol
  (valid, malformed, extreme lengths/UTF-8/Unicode/embedded NUL, ownership and
  concurrency cases) through `Tools/tests/kk_abi_property.c`,
  `EngineRust/tests/ffi_abi_smoke.rs`, `EngineRust/tests/text_boundary_unicode.rs`,
  and `MacOS/Tests/KeyKeyM2BoundaryFuzzTests.swift`; ASan/TSan gates cover the
  boundary and concurrency cases.

### 2.5 Reliable tests and truthful counts

- Test execution is bounded and hermetic: `Tools/run-with-timeout.py`,
  shared timeout defaults in `Tools/test-timeouts.env`, isolated temp roots and
  environment overrides, and a single fixture runner
  (`bash Tools/run-fixture-tests.sh`) that executes every `Tools/tests/test_*`
  suite plus sync/contract/inventory/surface checks.
- Test counts are derived from source by `Tools/test-inventory.py --check-docs`
  and must match documented claims (current baseline: 129 Rust unit tests, 12
  ABI smoke tests, 5 Unicode boundary tests, plus the M2 Swift/property/fixture
  suites). Do not reintroduce stale or unverified counts.
- Surface coverage and manual-only rationale are checked by
  `Tools/test-surface-inventory.py --repo-root .`.

### 2.6 Platform capability guards, installer placement, and quarantine honesty

- macOS integrations are guarded by capability probes and typed fallbacks with
  diagnostics (`MacOS/Shared/KeyKeyPlatformGuards.swift`): HIToolbox private
  symbols via `dlopen`/`dlsym`, CFType-checked TIS property accessors, tolerant
  TIS preference-domain parsing, typed TIS action statuses, input-source list
  discovery, HIToolbox pasteboard rebuild guards, guarded `IntlDataCache.le*`
  cache flush, executable-probed `lsregister`, runtime menu-badge support,
  `NSWorkspace` result handling, guarded beep, and panel `.statusBar` fallback.
  Missing capabilities degrade safely and log diagnostics rather than crashing.
- Installer placement is validate-before-modify: `KeyKeyBundleValidator` checks
  the staged bundle (real directory, bounded no-symlink walk, required
  executable/Info.plist identity/version, nested Preferences bundle, expected
  signing class) before `KeyKeyBundleDeployer` creates parents or mutates the
  target; the installer `postinstall` validates the staged archive entry
  whitelist before extraction, then the extracted bundle/Info.plist/signature
  class from the root-owned `expected-signing-class.txt` marker (`adhoc` or
  `developer-id`, fail closed) before any deployment. Atomic same-volume swap
  with rollback/EXDEV fallback preserves any previous installation; staging is
  cleaned on success and failure.
- Quarantine removal is limited to validated app-internal staging paths
  immediately before deployment; it is never applied to user downloads or
  arbitrary/global paths. Updater staging validates the installer name/type/
  size/digests/statement before creating a `0700` staging directory and `0600`
  file, and never mutates the installed bundle.
- **Honest unsigned labeling:** unsigned/ad-hoc builds are labeled
  `unsigned-unnotarized` with expected Gatekeeper warnings; signed/notarized is
  claimed only after all Developer ID, notarization `Accepted`, stapler, and
  Gatekeeper checks pass. Users are told to verify SHA-256 first and then use
  right-click **Open** or **System Settings → Privacy & Security → Open Anyway**,
  or build from source. Instructions never recommend disabling Gatekeeper
  globally.
- The detailed fallback matrix, placement guarantees, permission/migration
  facts, and M2 doc index live in `docs/SYSTEM_KNOWLEDGE.md`.

### 2.7 Preserved project constraints

- MIT license remains unchanged; `LICENSE.txt` and `THIRD_PARTY_NOTICES.md` are
  shipped in the app bundles/installer.
- The input method remains strictly offline with zero telemetry; only the
  user-initiated updater in `KeyKeyPreferences.app` makes network requests.
- `EngineRust` remains free of third-party crates; no new third-party runtime or
  build dependencies were added.
- `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` remain read-only
  downstream mirrors; `SmartCantonese` (NewYale) stays the default input method
  with `Jyutping` last.

## 3. Verification evidence to fill at release time

Run these commands on the exact release commit and paste real outputs and
digests into the release record/PR (do not fabricate evidence):

```sh
python3 Tools/check-version-consistency.py --repo-root .
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/verify-sync-guards.py --repo-root .
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root .
bash Tools/run-fixture-tests.sh
cargo test --manifest-path EngineRust/Cargo.toml
./Tools/run-c-abi-tests.sh
./Tools/run-c-abi-tests.sh --asan
./Tools/run-sanitizer-tests.sh asan
./Tools/run-sanitizer-tests.sh tsan
swift build
./Tools/build-macos.sh --package
cat dist/SIGNING_MODE
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only \
  --stage-dir build/stage --dist-dir dist
```

Placeholders to record:

- Commit hash / tag: `<fill at release time>`
- Rust unit + ABI + Unicode counts from `python3 Tools/test-inventory.py --check-docs`:
  `<fill at release time>`
- `dist/SIGNING_MODE`: `<unsigned-unnotarized | signed-notarized>`
- Update authenticity mode: `<unsigned-unkeyed | project-signed>` (and public key
  fingerprint when project-signed)
- Artifact SHA-256 digests (`.pkg`, `.dmg`, `SHA256SUMS.txt`,
  `KeyKeyMac-UpdateAuth.json` if present): `<fill at release time>`
- CI job results / provenance verification (`gh attestation verify`) or honest
  limitation statement: `<fill at release time>`

## 4. Signing and attestation mode note

- **Expected default:** unsigned/ad-hoc artifacts with an honest Gatekeeper
  warning because Apple Developer credentials are unavailable. Apple has not
  validated these artifacts.
- **Update authenticity is separate from Apple signing:** a project-signed
  `KeyKeyMac-UpdateAuth.json` statement proves possession of the pinned project
  key and binds the release metadata/digests; it does not imply Apple Developer
  ID signing or notarization. Payment/credential availability is tracked
  independently.
- **No false claims:** release notes and records must use the actual mode
  recorded in `dist/SIGNING_MODE` and the release-channel configuration, and
  must never describe unsigned artifacts as signed/notarized.

## 5. Remaining external blockers and exclusions

1. **Apple Developer Program membership, Developer ID Application/Installer
   certificates, and notary credentials are not available.** Real signed and
   notarized public artifacts remain externally blocked; the default unsigned
   path stays runnable and honest.
2. **Offline project update-signing key custody and rotation are not rolled out
   by default.** The repository ships no `update_public_keys`, so builds are
   `unsigned-unkeyed` and the in-app updater refuses unverified updates.
   Enabling project-signed authenticity requires offline key generation, secure
   backups, pinned public key configuration, and staged rotation as documented
   in `docs/KEY_CUSTODY.md`.
3. **Upstream contribution is explicitly excluded/deferred.** No pull request is
   submitted to `keithligh/KeyKeyMac`, and no shared-core work is sent to
   `keithligh/KeyKeyWin` in this milestone.
4. **Maintainer-only release execution remains pending.** Version bump, tag
   creation, release workflow dispatch, and publication happen only after owner
   review and merge; Milestone 2 is delivered as one draft PR and is not merged,
   tagged, or released.

> **剩餘外部阻塞與排除項目：** Apple Developer Program 會員資格、Developer ID
> 憑證與公證憑證目前不可用，已簽署並公證的公開產物仍受外部阻塞；離線專案更新
> 簽署金鑰的保管與輪換預設尚未推行（`unsigned-unkeyed`，應用程式內更新會拒絕
> 未驗證的更新，請以 SHA-256 手動核對或由原始碼建置）；對
> `keithligh/KeyKeyMac` 的上游 PR 與 `keithligh/KeyKeyWin` 共用核心工作已明確
> 排除；版本升級、標籤、發佈與公告均為維護者在審查與合併後執行。本里程碑僅以
> 一份 draft PR 交付，尚未合併、未建立標籤、未發佈、未升級版本。
