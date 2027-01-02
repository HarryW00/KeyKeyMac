# KeyKeyMac Maintainer Release Procedure

This document is the executable checklist for cutting a public release of
KeyKeyMac after the Milestone 2 changes have been reviewed and merged. It is
**maintainer-only**: contributors and agents must not bump the application
version, edit `ReleaseNotes.md` release sections, create tags, dispatch release
workflows, or publish/modify GitHub Releases.

Repository-agnostic placeholders are used throughout:

- `<owner>/<repo>` — the release repository that owns the release channel
  (configured at build time in `Tools/release-channel.conf`).
- `<v>` — the release version, for example the current canonical `1.1.4`.
- `<tag>` — the release tag, `v<v>`.
- `<fork-release-workflow>` — the fork-only release workflow file present only
  in fork repositories (see `docs/SUPPLY_CHAIN.md`).

No step in this procedure has been run for Milestone 2 at the time of writing:
Milestone 2 is delivered as **one draft pull request**, is **not merged**, has
**no version bump**, **no git tag**, and **no GitHub Release**, and its public
artifacts (if a maintainer later cuts an unsigned release) remain
**unsigned/unnotarized** until Apple credentials exist.

## 1. Prerequisites and Authorization

### 1.1 Maintainer versus contributor boundary

**Maintainer-only steps** (require repository write access plus release
credentials/keys where applicable):

- Finalizing the application version bump and curated `ReleaseNotes.md` content
  at release time.
- Creating and pushing annotated release tags.
- Dispatching the generic or fork-only release workflow.
- Running `gh release create`, `gh release upload`, and `gh release edit`.
- Apple Developer ID signing, notarization, and stapling.
- Generating, backing up, and using the offline project update-signing key;
  configuring `update_public_keys`; signing `KeyKeyMac-UpdateAuth.json`; and
  publishing local offline-signed releases.
- Post-release verification, rollback/hotfix decisions, and public announcements.

**Contributors and agents must not**:

- Bump application versions or edit version metadata
  (`EngineRust/Cargo.toml`, `MacOS/Shared/Localization.swift`,
  `MacOS/IME/Info.plist`, `MacOS/Preferences/Info.plist`,
  `Packaging/macOS/Distribution.xml`, README download URLs/badges).
- Edit `ReleaseNotes.md` release-time version sections or headings.
- Create git tags, GitHub Releases, or release artifacts.
- Merge pull requests (including auto-merge) or open the milestone PR as
  ready-for-review.
- Push private keys, certificates, credentials, secrets, or generated build/key
  artifacts.
- Submit the milestone upstream to `keithligh/KeyKeyMac` or shared-core changes
  to `keithligh/KeyKeyWin` (explicitly excluded from this milestone).

### 1.2 Continuous delivery boundary for Milestone 2

- Exactly **one draft pull request** from `feature/keykeymac-m2-hardening`
  against `main` is opened only after all verification gates pass.
- The draft PR is never auto-merged; the repository owner reviews and merges it
  manually.
- No merge, tag, or release happens before that review. The PR body template is
  `docs/PR_M2_DRAFT.md`.

### 1.3 Remaining external prerequisites and exclusions

These items are **not available or not rolled out** and must be stated honestly
in every release record:

1. **Apple Developer credentials and notarization — not available.**
   Apple Developer Program membership, Developer ID Application and Developer ID
   Installer certificates, and notary credentials are not available in this
   milestone. Real signed/notarized public artifacts remain externally blocked.
   The default fork release path stays runnable and honest in unsigned/ad-hoc
   mode (expected Gatekeeper warning, SHA-256 verification first).
2. **Offline project update-signing key custody and rotation — not rolled out
   by default.** `Tools/release-channel.conf` ships no `update_public_keys`, so
   the default build is explicit `unsigned-unkeyed` mode: the in-app updater
   refuses to check, download, stage, or open unverified updates and directs
   users to manual SHA-256 verification or building from source. Before enabling
   project-signed authenticity, the maintainer must generate the key offline
   with `keykey-update-auth.swift keygen`, store it outside the repository with
   backups, and configure 1–2 public keys in `update_public_keys` (staged
   rotation; see `docs/KEY_CUSTODY.md`). Old installed builds keep trusting
   their old pinned key until updated; there is no remote revocation service.
3. **Upstream contribution — explicitly excluded/deferred.** Submitting a pull
   request to `keithligh/KeyKeyMac` and shared-core upstream work to
   `keithligh/KeyKeyWin` are out of scope for this milestone. The read-only
   `EngineRust/`, `DataTables/`, and `Tools/BuildDatabase.py` mirror is not
   edited here.
4. **Maintainer release execution — pending review/merge.** Version bump, tag
   creation, workflow dispatch, provenance/authenticity verification, and
   publication are maintainer-only steps performed after owner review and merge.

> **剩餘外部前提與排除項目：** Apple Developer Program 會員資格、Developer ID
> Application／Installer 憑證與公證憑證目前**不可用**，因此真正已簽署並公證的
> 公開發佈產物仍受外部阻塞；預設路徑維持誠實的未簽署／ad-hoc 模式。專案層級的
> 離線更新簽署金鑰保管與輪換**預設尚未啟用**（`unsigned-unkeyed`，應用程式內更新
> 程式會拒絕未驗證的更新；請以 SHA-256 手動核對或由原始碼建置）。對
> `keithligh/KeyKeyMac` 的上游 Pull Request 及 `keithligh/KeyKeyWin` 共用核心上游
> 工作**明確排除／延後**。版本升級、標籤建立、發佈流程觸發與正式發佈均為維護者
> 在審查與合併後才執行的步驟；本里程碑僅以一份 **draft pull request** 交付，
> 尚未合併、未建立標籤、未發佈，且未升級版本。

### 1.4 Environment and tool prerequisites

- Workstation: macOS 13+ (CI runner label `macos-15`).
- Xcode Command Line Tools with `swiftc`, `codesign`, `pkgutil`, `spctl`,
  `xcrun notarytool`, `xcrun stapler`, `plutil`, `ditto`, `xattr`, `chflags`,
  `shasum`, `tar`, and `/usr/bin/perl`.
- Rust toolchains pinned in `Tools/ci-toolchains.env`:
  - stable `1.98.1` with targets `aarch64-apple-darwin` and `x86_64-apple-darwin`.
  - sanitizer nightly `nightly-2026-12-30` (`1.103.0-nightly`) with `rust-src`
    and the same targets.
- Python 3 (standard library only) and `gh` 2.89+.
- A clean checkout of the branch being released with `gh auth status` valid and
  write access to `<owner>/<repo>`.

Check repository and authentication state:

```sh
git status --porcelain
git branch --show-current
gh auth status
```

## 2. Pre-Release Verification (Local and CI)

All default verification commands run offline and without Apple credentials or
secrets. Record exact command output, commit hash, and artifact SHA-256 digests
in the PR description (`docs/PR_M2_DRAFT.md`) or release record.

### 2.1 Static and fixture gates

```sh
python3 Tools/check-version-consistency.py --repo-root .
python3 Tools/audit-privacy-license.py --repo-root . --source-only
python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode
python3 Tools/verify-sync-guards.py --repo-root .
python3 Tools/check-ffi-contract.py --repo-root .
python3 Tools/test-inventory.py --check-docs
python3 Tools/test-surface-inventory.py --repo-root .
bash Tools/run-fixture-tests.sh
```

Notes:

- `bash Tools/run-fixture-tests.sh` runs every Python/shell fixture suite under
  `Tools/tests/` under bounded timeouts plus `Tools/verify-sync-guards.py` (and
  the inventory/surface/contract checks wired by the runner), completely offline
  without secrets.
- `python3 Tools/test-inventory.py --check-docs` is the source-derived source of
  truth for documented test counts (current baseline: 129 Rust unit tests, 12
  ABI smoke tests, 5 Unicode boundary tests). Do not copy stale counts into
  release notes.
- Any failure is blocking: fix, re-run, and record the new output. Never report a
  command as passing when it failed or was skipped.

### 2.2 Engine, ABI, sanitizer, and Swift checks

```sh
cargo test --manifest-path EngineRust/Cargo.toml
./Tools/run-c-abi-tests.sh
./Tools/run-c-abi-tests.sh --asan
./Tools/run-sanitizer-tests.sh asan
./Tools/run-sanitizer-tests.sh tsan
swift build
```

Sanitizer and concurrency semantics:

- **Blocking PR gates:** `./Tools/run-sanitizer-tests.sh asan` (Rust engine tests
  and C ABI smoke/property harness under ASan) and
  `./Tools/run-c-abi-tests.sh --asan`.
- **Scheduled/visible triage gates:** `./Tools/run-sanitizer-tests.sh tsan`
  (ThreadSanitizer over Rust boundary tests and the C property/concurrency
  harness) and `./Tools/run-sanitizer-tests.sh swift` (Swift/Clang ASan/UBSan
  smoke), also run together by `./Tools/run-sanitizer-tests.sh scheduled`.
  Failures are triaged visibly; FFI concurrency is additionally verified locally
  and in CI where supported.
- Do not enable AddressSanitizer leak detection; it is unsupported on this Darwin
  runtime and aborts.

### 2.3 Universal package build and artifact checks

```sh
./Tools/build-macos.sh --package
cat dist/SIGNING_MODE
(cd dist && shasum -a 256 -c SHA256SUMS.txt)
python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only \
  --stage-dir build/stage --dist-dir dist
```

What this runs and what to expect in default unsigned mode:

- `./Tools/build-macos.sh --package` runs version consistency, generates
  `KeyKeyBuildConfig.swift` from `Tools/release-channel.conf`, performs the IME
  offline/network firewall check, binary path hygiene check, Rust unit tests,
  Golden/Swift tests, C ABI harness, packaging (`.pkg`, `.dmg`,
  `SHA256SUMS.txt`), signing-mode artifact verification, and artifact privacy
  audit.
- Without Apple credentials, `dist/SIGNING_MODE` must be
  `unsigned-unnotarized`, the packaged payload marker
  `expected-signing-class.txt` must be `adhoc`, and
  `Tools/release/verify-signed-artifacts.sh` runs in unsigned mode with an
  explicit `[UNSIGNED]` notice only (it never labels ad-hoc artifacts as signed
  or notarized).
- `(cd dist && shasum -a 256 -c SHA256SUMS.txt)` must report every artifact `OK`.
- `python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only ...`
  must pass license/notices/privacy checks on the staged bundles, `.pkg`, and
  `.dmg`.

### 2.4 CI gates

Before review/merge and before tagging, confirm on the exact commit that:

- CI jobs for pins/permissions/attestation configuration, blocking ASan,
  privacy/upstream audit, fixture suites, and the full packaging build are green.
- No `continue-on-error`, unpinned action, floating runner/toolchain, or
  over-broad permission was introduced (enforced by
  `Tools/tests/test_ci_workflows.py`).
- Working tree is clean of generated build artifacts, keys, and `dist/`/`build/`
  output: `git status --porcelain` is empty.

## 3. Draft PR Preparation and Merge

### 3.1 Commit hygiene

- Commit documentation and implementation in reviewable commits (for example a
  separate `docs:` commit); never commit `build/`, `dist/`, generated config,
  private keys, temporary keychains, or secrets.
- Confirm no version bump, no new release-notes version section, no tag, and no
  release exists as part of the milestone branch.
- Confirm `git status --porcelain` is clean and `git diff --check` has no
  whitespace errors.

### 3.2 Open one draft PR

Fill the template in `docs/PR_M2_DRAFT.md` with real command outputs and SHA-256
digests, then:

```sh
gh pr create \
  --base main \
  --head feature/keykeymac-m2-hardening \
  --draft \
  --title "KeyKeyMac Milestone 2: offline trust, data privacy, and delivery hardening" \
  --body-file docs/PR_M2_DRAFT.md
```

- The body must summarize the milestone, paste verification evidence/commands,
  list new/changed docs and links, name the remaining external blockers, and
  confirm no secrets/private keys/fork-only tokens are present in upstream-ready
  files.
- Open the PR as **draft** only. Never mark it ready-for-review or enable
  auto-merge as a contributor/agent; the owner reviews and merges manually.

### 3.3 Review, checks, and merge

- Watch CI checks; if any gate fails, stop, fix, re-run, and record honestly.
- Address review comments and re-run affected gates.
- The owner merges manually. Do not merge or auto-merge from a contributor or
  agent session.
- If an external API/CI outage, rate limit, or authentication failure blocks PR
  inspection, stop and resume later from the failed step (see Section 8.3); do
  not take alternate release actions.

## 4. Maintainer Version Bump (After Merge, Maintainer Only)

Perform this only after the milestone PR is reviewed and merged, and only as the
maintainer.

1. Choose the next version according to Semantic Versioning and update it
   consistently:
   - `EngineRust/Cargo.toml` (canonical version source; `Tools/build-macos.sh`
     derives the version from it).
   - `MacOS/Shared/Localization.swift` (`appVersion`).
   - `MacOS/IME/Info.plist` and `MacOS/Preferences/Info.plist`.
   - `Packaging/macOS/Distribution.xml`.
   - Versioned installer Welcome/Conclusion HTML under
     `Packaging/macOS/Resources/` when they display the version.
   - `README.md` and `README.en.md` download URLs, artifact names, and badges.
   - `ReleaseNotes.md` heading, artifact names, and `SHA256SUMS.txt` links.
   - Hardcoded version references in tests/fixtures reported by
     `python3 Tools/check-version-consistency.py --repo-root .`.
2. Finalize curated release notes in `ReleaseNotes.md` for the new version,
   using `docs/RELEASE_MATERIALS_M2.md` as the maintainer draft source of truth.
   Keep the rendered status notices honest and remove stale counts/claims.
3. Verify version consistency before building:

```sh
python3 Tools/check-version-consistency.py --repo-root .
```

## 5. Signing and Authenticity Mode Decision

Apple signing status and project update authenticity are **separate** decisions.
Never claim Apple validation or signed artifacts without the corresponding
checks passing.

### 5.1 Apple signing and notarization

- **Default (credentials unavailable):** unsigned/ad-hoc build. Expected output:
  `dist/SIGNING_MODE = unsigned-unnotarized`, marker
  `expected-signing-class.txt = adhoc`, user-visible honest Gatekeeper warning.
- **Local signed build:** export the complete consistent set
  `APPLE_DEV_ID_APP`, `APPLE_DEV_ID_INSTALLER`, and `APPLE_NOTARY_PROFILE`
  (optional `APPLE_NOTARY_KEYCHAIN`). Partial configuration fails before the
  build; any signing, notarization, stapling, or assessment failure aborts
  instead of silently degrading:

```sh
APPLE_DEV_ID_APP="Developer ID Application: <name> (<TEAMID>)" \
APPLE_DEV_ID_INSTALLER="Developer ID Installer: <name> (<TEAMID>)" \
APPLE_NOTARY_PROFILE="<notary-profile>" \
  ./Tools/build-macos.sh --package
```

  In signed mode both `.pkg` and `.dmg` must pass Developer ID checks,
  notarization status `Accepted`, `xcrun stapler validate`, and Gatekeeper
  assessment before `dist/SIGNING_MODE` is written as `signed-notarized`.
- **Fork CI signed workflow:** alternatively configure all seven fork-only Apple
  signing/notary repository secrets consumed by the fork-only release workflow's
  dedicated ephemeral-keychain step (names and wiring live only in the fork-only
  workflow and fork documentation; never copy them into upstream-ready files).
  Partial secret sets fail closed. The ephemeral keychain and `.p12` files are
  deleted in an `if: always()` cleanup step.
- **Notarization helper behavior:** `Tools/release/notarize-and-staple.sh`
  requires `notarytool` JSON status `Accepted`, then staples and validates;
  `Tools/release/sign-installer.sh` wraps `productsign` fail-closed.
- **Honest labeling:** unsigned/ad-hoc artifacts are never labeled signed or
  notarized, and Apple has not validated them. Published artifacts are always
  verified first with SHA-256; Gatekeeper guidance is right-click **Open** or
  **System Settings → Privacy & Security → Open Anyway**, or build from source.
  Never disable Gatekeeper globally.

### 5.2 Project update authenticity (`KeyKeyMac-UpdateAuth.json`)

- **Default mode:** no `update_public_keys` in `Tools/release-channel.conf` means
  explicit `unsigned-unkeyed` mode. The in-app updater refuses to check,
  download, stage, or open updates with honest guidance; manual SHA-256
  verification or building from source is the documented path. No
  signed-authenticity claim may be published.
- **Enabling project-signed mode (maintainer):** follow `docs/KEY_CUSTODY.md`.
  Generate the Ed25519 key offline with `keykey-update-auth.swift keygen`
  outside the repository/`dist/`/`build/` (mode 0600), store at least two
  offline backups, keep the private key out of CI/repo/logs/artifacts, and put
  1–2 public keys into `update_public_keys` (staged rotation window). Rebuild so
  the generated app configuration trusts the pinned key(s).
- **Signing a local authenticated release:** CI cannot hold the offline private
  key, so CI-built artifacts cannot carry a valid offline signature. Build
  locally on the maintainer's machine, then sign and verify:

```sh
swift Tools/release/keykey-update-auth.swift sign \
  --key <offline-key-path> \
  --owner "<owner>" \
  --repo "<repo>" \
  --tag "<tag>" \
  --version "<v>" \
  --installer-asset "KeyKeyMac-<v>.pkg" \
  --sums dist/SHA256SUMS.txt \
  --installer-file "dist/KeyKeyMac-<v>.pkg" \
  --output dist/KeyKeyMac-UpdateAuth.json

swift Tools/release/keykey-update-auth.swift verify \
  --statement dist/KeyKeyMac-UpdateAuth.json \
  --public-key-base64 "<base64-public-key>" \
  --manifest dist/SHA256SUMS.txt \
  --installer "dist/KeyKeyMac-<v>.pkg" \
  --owner "<owner>" \
  --repo "<repo>" \
  --tag "<tag>" \
  --version "<v>"
```

- Run the release authenticity gate before publishing:

```sh
bash Tools/release/verify-release-assets.sh \
  --release-channel Tools/release-channel.conf \
  --dist-dir dist \
  --version "<v>" \
  --tag "<tag>" \
  --installer-asset "KeyKeyMac-<v>.pkg"
```

  - When `update_public_keys` is configured, a valid
    `dist/KeyKeyMac-UpdateAuth.json` matching channel, tag, version, installer
    asset, manifest digest, installer digest, and a configured key is required;
    missing/invalid/mismatched/duplicate statements fail closed.
  - When no key is configured (`unsigned-unkeyed`), the gate succeeds only with
    an honest unsigned notice and fails if a stray statement asset is present.
- Publish authenticated releases locally with `gh release create`/`gh release
  upload` after signing and verification. Record the honest limitation that a
  local offline-signed release is **not CI-attested** cryptographic provenance.

### 5.3 Render curated release notes

`Tools/release/render-release-notes.py` prepends the generated bilingual status
notice to the curated `ReleaseNotes.md` and optionally appends one comparison
footer. Curated body text is preserved verbatim.

```sh
python3 Tools/release/render-release-notes.py \
  --release-notes ReleaseNotes.md \
  --version "<v>" \
  --tag "<tag>" \
  --signing-mode "$(tr -d '[:space:]' < dist/SIGNING_MODE)" \
  --update-auth-mode unsigned \
  --owner "<owner>" \
  --repo "<repo>" \
  --output release-notes.md
```

- `--signing-mode` is mandatory and must be `unsigned-unnotarized` or
  `signed-notarized` (read from `dist/SIGNING_MODE`; `--signing-mode-file
  dist/SIGNING_MODE` is also supported).
- `--update-auth-mode` is mandatory:
  - `unsigned`: omit `--update-auth-key-fingerprint`; the notice states that the
    in-app updater refuses unverified updates and manual verification is
    required, and never claims signed authenticity.
  - `signed`: `--update-auth-key-fingerprint <64 lowercase hex>` is required
    (the pinned project key fingerprint from `keykey-update-auth.swift
    fingerprint`); the update-auth notice is emitted separately from the Apple
    signing notice.
- Add `--previous-tag "<previous-tag>"` only when a previous release tag exists
  to generate the comparison footer. Inspect `release-notes.md` to confirm the
  notice modes match the actual artifacts, the curated body is preserved, and the
  footer appears once. Never publish signed claims on unsigned artifacts.

## 6. Tag and Publish

Perform only after merge, green gates, and the intended signing/authenticity
mode is verified.

### 6.1 Create and push the tag

```sh
git tag -a "<tag>" -m "KeyKey for macOS <tag>"
git push origin "<tag>"
```

- Never force-push, move, or rewrite a published tag.
- The generic workflow `.github/workflows/ci-release.yml` triggers on `v*` tag
  pushes to build, test, audit, attest (when supported), and publish unsigned
  artifacts unless the repository delegates publishing to its fork-only workflow.
- For the fork-only Apple-signing/notarization workflow, dispatch it for the
  existing tag after pushing:

```sh
gh workflow run "<fork-release-workflow>" \
  -f tag="<tag>" \
  -f allow_signing_mode_change=false
```

  The workflow validates that the tag exists, checks `dist/SIGNING_MODE`, runs
  `Tools/release/verify-release-assets.sh`, renders notes, and applies the
  clobber guard. Publishing fails closed when a pinned update key is configured
  but no valid statement matches the built artifacts.

### 6.2 Publish artifacts

Only these final artifacts belong in the release asset list:

- `dist/KeyKeyMac-<v>.pkg`
- `dist/KeyKeyMac-<v>-Universal.dmg`
- `dist/SHA256SUMS.txt`
- `dist/KeyKeyMac-UpdateAuth.json` (only when the statement was signed and
  verified for this release)

```sh
gh release create "<tag>" \
  "dist/KeyKeyMac-<v>.pkg" \
  "dist/KeyKeyMac-<v>-Universal.dmg" \
  "dist/SHA256SUMS.txt" \
  --title "KeyKey for macOS <tag>" \
  --notes-file release-notes.md \
  --verify-tag
```

- Add `dist/KeyKeyMac-UpdateAuth.json` to the asset list only for a
  project-signed release. The default unsigned-unkeyed release must not include
  a statement asset.
- Never upload private keys, temporary keychains, `SIGNING_MODE`,
  `expected-signing-class.txt`, logs, or build caches as release assets.
- Never use `--generate-notes` alone; publish the curated rendered notes file
  from Section 5.3.

### 6.3 Re-release and clobber policy

- Prefer never clobbering: a published immutable release should be superseded by
  a new patch tag instead.
- If replacement is truly required, `gh release upload "<tag>" <assets...>
  --clobber` and `gh release edit "<tag>" --notes-file release-notes.md` are
  allowed **only** when the signing-mode change is explicitly approved:
  - The workflows refuse to clobber when the existing release signing mode
    differs from the new build unless the workflow input
    `allow_signing_mode_change=true` (or the local environment approval
    `ALLOW_SIGNING_MODE_CHANGE=true`) is supplied. Preserve the fail-closed
    `Refusing --clobber replacement` behavior.
  - Record the approval reason, actor, old/new mode, old/new SHA-256 digests, and
    evidence in the release record.
- Never publish signed/notarized or signed-authenticity claims over unsigned
  artifacts, and never rewrite tags to hide a replacement.

### 6.4 Build provenance attestation

On public repositories the CI release workflows attest final artifacts with the
pinned `actions/attest-build-provenance` action and fail closed on attestation
errors. On private/unsupported repositories the capability preflight emits an
honest `[NOTICE]`, skips attestation, and publishes no provenance claim while
checksum, signing, and authenticity gates remain mandatory. Absent attestations
are never treated as provenance.

Verify provenance for each final artifact (repeat for the `.dmg`,
`SHA256SUMS.txt`, and `KeyKeyMac-UpdateAuth.json` when present), using the
workflow that built the artifacts (for the generic workflow,
`.github/workflows/ci-release.yml`; for a fork build, its fork-only workflow
path and `<owner>/<repo>`):

```sh
gh attestation verify "dist/KeyKeyMac-<v>.pkg" \
  --repo "<owner>/<repo>" \
  --signer-workflow "<owner>/<repo>/.github/workflows/ci-release.yml" \
  --source-ref "refs/tags/<tag>" \
  --deny-self-hosted-runners
```

- Locally built, offline project-signed releases published manually with
  `gh release` are **not CI-attested**; state that limitation honestly in the
  release record and notes. See `docs/SUPPLY_CHAIN.md` for capability limits and
  offline verification options.

## 7. Post-Release Verification

After publication (or after downloading a published release for verification):

```sh
gh release view "<tag>"
TMP_DIR="$(mktemp -d)"
gh release download "<tag>" --dir "$TMP_DIR"
(cd "$TMP_DIR" && shasum -a 256 -c SHA256SUMS.txt)
```

Then confirm:

1. All expected assets are present and no unexpected asset is attached.
2. `SHA256SUMS.txt` verifies every downloaded artifact (`OK` for all lines).
3. If `KeyKeyMac-UpdateAuth.json` is present, verify it with
   `swift Tools/release/keykey-update-auth.swift verify ...` against the pinned
   public key and downloaded manifest/installer, and run
   `bash Tools/release/verify-release-assets.sh --release-channel
   Tools/release-channel.conf --dist-dir "$TMP_DIR" --version "<v>" --tag
   "<tag>"`.
4. Verify provenance with `gh attestation verify` for CI-built releases when
   attestations are supported; otherwise record the honest limitation
   (local offline-signed or unsupported private repository).
5. Confirm the rendered release notes show the actual Apple signing mode
   (`unsigned-unnotarized` or `signed-notarized`) and actual update-auth mode
   (`unsigned` or `signed` with fingerprint), plus the remaining blockers notice.
6. Confirm documented install/update behavior matches the mode: unsigned builds
   show the expected Gatekeeper warning and require manual SHA-256 verification;
   `unsigned-unkeyed` builds refuse in-app updates rather than trusting
   unverified downloads; `project-signed` builds require a valid statement.
7. Record the commit hash, tag, artifact SHA-256 digests, verification output,
   and any honest limitations in the release record/PR.

### 7.1 Rollback, bad release, and hotfix

- **Never** delete, move, or force-push a published tag, and never silently
  replace published assets.
- For a bad release, publish a new patch tag with fixed artifacts through the
  normal procedure. A clobber is permitted only under the explicit
  signing-mode-change approval policy in Section 6.3 and must be recorded.
- For local users, rollback means reinstalling the last known-good `.pkg` from
  the official release page and verifying its SHA-256 first.
- If a signed release is found to contain a bad artifact, state the issue
  honestly and publish a corrected release; do not claim the old artifacts
  passed verification.

### 7.2 Post-release record and announcement

- Update `README.md`/`README.en.md` download links, badges, and `ReleaseNotes.md`
  pointers only at maintainer release time (never in a contributor PR).
- Record verification outputs and limitations plainly: unsigned mode if Apple
  credentials are unavailable, update-signing key rotation status, the offline
  key custody state, and the excluded upstream PR to `keithligh/KeyKeyMac` /
  shared-core `keithligh/KeyKeyWin`.
- Announcements must not claim Apple validation for unsigned artifacts and must
  keep SHA-256-first verification and the source-build alternative visible.

## 8. Failure Handling and Stop/Resume

### 8.1 Failing local or CI gate

Stop the release path visibly. Fix the underlying issue, re-run the affected
checks (and any dependents), and record the new output. Do not proceed to tagging
or publication while any gate is failing.

### 8.2 Signing, notarization, or authenticity failure

Apple signing/notarization is all-or-nothing and fails closed; do not degrade a
requested signed build to ad-hoc. Project update-authenticity verification fails
closed on missing, malformed, unknown-key, or mismatched statements; do not
bypass it or publish unsigned artifacts with signed claims. If credentials are
missing or expired, stop and record the blocker.

### 8.3 External outage/rate limit and stop/resume

If GitHub API/CLI calls fail (outage, rate limit, missing `gh` authentication),
workflow dispatch is rejected, the tag is missing, the attestation or signing
platform is unavailable, or the upstream repository is unavailable when
discussing pending upstream work:

- **Stop.** Do not create alternate release actions, tags, or releases.
- **Do not claim** an action completed if the external call failed.
- **Record** the exact failed step, command, timestamp, and output.
- **Resume** from the failed step once the external precondition is restored.
  If any input/artifact changed while paused, re-run the relevant verification
  gates before continuing.

## 9. Reference Link Table and Automated Checks

### 9.1 Related documents

| Document | Purpose |
|---|---|
| `docs/KEY_CUSTODY.md` | Offline Ed25519 update-signing key generation, custody, fingerprinting, signing/verification, staged rotation, and unsigned-unkeyed refusal policy |
| `docs/SUPPLY_CHAIN.md` | Pinned GitHub Actions/toolchains, least-privilege permissions, secret isolation, build provenance attestation and honest fallback, fork/upstream boundary |
| `docs/FFI_CONTRACT.md` | Frozen C ABI symbol inventory, threading/ownership classes, panic containment, Swift lock discipline, size caps, enforcement |
| `docs/RELEASE_MATERIALS_M2.md` | Maintainer draft of Milestone 2 release materials (not a release announcement; no version heading) |
| `docs/PR_M2_DRAFT.md` | Draft PR body template against `main` from `feature/keykeymac-m2-hardening` |
| `docs/SYSTEM_KNOWLEDGE.md` | macOS platform capability/fallback matrix, installer placement/quarantine guarantees, owner-only data permissions/migration truth, M2 doc index |
| `CONTRIBUTING.md` / `CONTRIBUTING.en.md` | Contributor boundaries (no version bumps, ReleaseNotes release edits, tags, releases, or merges) |
| `AGENTS.md` | Repository rules for coding agents, read-only downstream core, macOS-only scope |

### 9.2 Automated release-doc checks

These checks run offline without secrets/network in default unsigned PR CI and
must be green:

| Check | What it enforces |
|---|---|
| `Tools/tests/test_release_docs.py` | Documentation honesty and consistency: procedure links/required blockers/commands, bilingual README parity, release-notes honesty, stale-claim rejection, global-Gatekeeper-disable rejection, version boundary, draft materials markers |
| `Tools/tests/test_config_version.py` | Canonical version consistency, release-channel config and pinned-key mode/fingerprint generation, version-boundary checks |
| `Tools/tests/test_render_notes.py` | Renderer mode/fingerprint validation and honest bilingual notices for signed and unsigned modes |
| `Tools/tests/test_ci_workflows.py` | Action pin table parity, permissions, secret isolation, attestation wiring, fork/upstream boundary, documented-command/runner parity |
| `Tools/tests/test_ffi_contract.py` | C header/export/symbol coverage and Swift lock audit checks |
| `Tools/tests/test_sync_guards.py` | Post-sync guards and read-only downstream integrity |
| `Tools/tests/test_test_harness.py` | Timeout-bounded test harness, isolation, and runner/suite wiring |
| `Tools/tests/test_release_pipeline.sh` | End-to-end offline release pipeline fixtures |
| `python3 Tools/test-inventory.py --check-docs` | Source-derived test counts versus documented claims |
| `python3 Tools/test-surface-inventory.py --repo-root .` | Surface coverage/manual-only rationale/smoke coverage |
| `bash Tools/run-fixture-tests.sh` | Single offline fixture runner executing the suites above plus sync/contract/inventory/surface checks under bounded timeouts |

If any check fails, it exits nonzero naming the offending file/claim/command;
fix the docs or scripts in the same change rather than relaxing the check.
