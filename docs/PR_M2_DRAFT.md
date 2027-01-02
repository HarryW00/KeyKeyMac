# Draft PR Body Template — KeyKeyMac Milestone 2

> **Template only.** This file is the body template for **one draft pull
> request** against `main` from `feature/keykeymac-m2-hardening`. The file itself
> is not a claim that the PR exists. The draft PR is **not merged**, contains no
> version bump, no tag, no GitHub Release, and no release-time `ReleaseNotes.md`
> version section. Fill every evidence section with real command output from the
> exact commit being reviewed; do not fabricate results.

- **Base branch:** `main`
- **Head branch:** `feature/keykeymac-m2-hardening`
- **Title:** `KeyKeyMac Milestone 2: offline trust, data privacy, and delivery hardening`
- **Draft state:** draft only — never auto-merged; the repository owner reviews
  and merges manually after all checks pass.

## 1. Milestone summary

Milestone 2 hardens offline trust, local data privacy, delivery, and the engine
boundary without new third-party dependencies or network access beyond the
user-initiated updater in `KeyKeyPreferences.app`:

- **Signed update authenticity with honest unsigned refusal:** detached Ed25519
  `KeyKeyMac-UpdateAuth.json` statement verified against pinned project public
  key(s); default builds are explicit `unsigned-unkeyed` and refuse unverified
  updates rather than trusting checksum-only downloads.
- **Owner-only local data:** `0700` directories / `0600` files for app-owned user
  data including SQLite sidecars, with bounded non-destructive migration and
  honest residual reporting.
- **CI supply chain:** immutable action/toolchain pins, least-privilege
  permissions, isolated fork secrets, and artifact build provenance attestations
  where supported (public fail-closed; unsupported private emits honest notice
  and no provenance claim).
- **Engine boundary hardening:** frozen C ABI contract, threading/ownership
  classes, panic containment, Swift lock discipline, and deterministic
  property/mutation/concurrency coverage.
- **Reliable tests and truthful counts:** timeout-bounded hermetic test runner,
  source-derived test/surface inventories, and corrected documented counts.
- **Platform and installer hardening:** guarded macOS capability fallbacks,
  validate-before-modify installer placement, expected-signing-class marker,
  scoped post-validation quarantine removal, and honest unsigned labeling.
- **Release readiness:** maintainer release procedure, release-materials draft,
  and this draft PR template with remaining external blockers stated plainly.

## 2. Verification evidence (fill with real outputs)

Paste command output/exit status for each item below; record the commit hash.

| Gate | Command | Result / evidence |
|---|---|---|
| Commit hash | `git rev-parse HEAD` | `<paste hash>` |
| Fixture runner | `bash Tools/run-fixture-tests.sh` | `<paste summary/output>` |
| Version consistency | `python3 Tools/check-version-consistency.py --repo-root .` | `<paste output>` |
| Privacy/license source audit | `python3 Tools/audit-privacy-license.py --repo-root . --source-only` | `<paste output>` |
| Upstream token audit | `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode` | `<paste output>` |
| Sync guards | `python3 Tools/verify-sync-guards.py --repo-root .` | `<paste output>` |
| FFI contract checker | `python3 Tools/check-ffi-contract.py --repo-root .` | `<paste output>` |
| Test inventory | `python3 Tools/test-inventory.py --check-docs` | `<paste output>` |
| Surface inventory | `python3 Tools/test-surface-inventory.py --repo-root .` | `<paste output>` |
| Rust tests | `cargo test --manifest-path EngineRust/Cargo.toml` | `<paste counts/output>` |
| C ABI normal | `./Tools/run-c-abi-tests.sh` | `<paste output>` |
| C ABI ASan | `./Tools/run-c-abi-tests.sh --asan` | `<paste output>` |
| Sanitizer ASan | `./Tools/run-sanitizer-tests.sh asan` | `<paste output>` |
| Sanitizer TSan | `./Tools/run-sanitizer-tests.sh tsan` | `<paste output/triage notes>` |
| SwiftPM build | `swift build` | `<paste output>` |
| Full package build | `./Tools/build-macos.sh --package` | `<paste key output>` |
| Signing mode | `cat dist/SIGNING_MODE` | `<unsigned-unnotarized \| signed-notarized>` |
| Artifact checksums | `(cd dist && shasum -a 256 -c SHA256SUMS.txt)` | `<paste OK lines>` |
| Artifact audit | `python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist` | `<paste output>` |
| CI job results | `<link/paste job conclusions for the commit>` | `<all green / details>` |

Notes:

- Default verification must be credential-free and offline. TSan/Swift
  sanitizer results are recorded truthfully with triage status where a failure
  is observed; blocking PR gates are ASan and the fixture/audit gates above.
- `python3 Tools/test-inventory.py --check-docs` is the source of truth for
  counts; do not paste stale counts.
- Record the exact `dist/SIGNING_MODE` and update-auth mode.

## 3. Docs changed and links

- `docs/RELEASE_PROCEDURE.md` — complete maintainer-only post-merge release
  procedure, prerequisites, blockers, signing/authenticity modes, tag/publish,
  provenance, rollback/clobber/hotfix, stop/resume, and automated checks.
- `docs/RELEASE_MATERIALS_M2.md` — maintainer draft of Milestone 2 release
  materials (no version heading, not a release announcement).
- `docs/PR_M2_DRAFT.md` — this draft PR body template.
- `docs/SYSTEM_KNOWLEDGE.md` — platform capability/fallback matrix, installer
  placement/quarantine guarantees, owner-only data permissions/migration truth,
  and M2 doc index (existing safety sections preserved).
- `docs/FFI_CONTRACT.md` — frozen C ABI threading/ownership/error contract.
- `docs/SUPPLY_CHAIN.md` — pinned automation, least privilege, provenance, and
  fork/upstream boundary.
- `docs/KEY_CUSTODY.md` — offline Ed25519 update-signing key custody, rotation,
  and unsigned-unkeyed refusal policy.
- Public record docs updated truthfully within the existing version (no new
  release version section): `README.md`, `README.en.md`, `ReleaseNotes.md`,
  `CONTRIBUTING.md`, `CONTRIBUTING.en.md`, installer Welcome/Conclusion HTML.

## 4. Remaining external blockers and exclusions

- **Apple Developer credentials unavailable:** Apple Developer Program
  membership, Developer ID Application/Installer certificates, and notary
  credentials are not available. Real signed/notarized public artifacts remain
  externally blocked; the default unsigned/ad-hoc path stays runnable and honest
  (expected Gatekeeper warning; SHA-256 verification first; build from source
  alternative; never disable Gatekeeper globally).
- **Offline project update-signing key custody/rotation not rolled out by
  default:** `Tools/release-channel.conf` ships no `update_public_keys`, so
  builds are `unsigned-unkeyed` and the in-app updater refuses unverified
  updates. Enabling project-signed mode requires offline key generation, secure
  backups, pinned public keys, and staged rotation.
- **Upstream PR excluded/deferred:** no pull request is submitted upstream to
  `keithligh/KeyKeyMac`, and no shared-core work is submitted to
  `keithligh/KeyKeyWin` in this milestone. `EngineRust/`, `DataTables/`, and
  `Tools/BuildDatabase.py` remain read-only downstream mirrors.
- **Maintainer-only release execution pending:** version bump, tag creation,
  release workflow dispatch, publication, and announcements happen only after
  owner review and merge. This draft PR is not merged, tagged, or released and
  contains no version bump.

## 5. Review checklist

- [ ] Exactly **one draft PR** against `main` from
      `feature/keykeymac-m2-hardening`; not marked ready-for-review; auto-merge
      disabled; not merged.
- [ ] No application version bump and no new release-notes version section; the
      canonical version remains unchanged in this PR.
- [ ] No git tag, GitHub Release, or uploaded release artifact created by this
      PR.
- [ ] No secrets, credentials, private keys, tokens, or generated key material
      in the repository or PR description.
- [ ] No fork-only tokens, owner values, or secret names in upstream-ready
      files; `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode`
      passes.
- [ ] `python3 Tools/audit-privacy-license.py --repo-root . --source-only` and
      `--artifacts-only` pass.
- [ ] Offline input method preserved (zero network in `KeyKey.app`/engine
      boundary except the user-initiated updater in `KeyKeyPreferences.app`);
      zero telemetry.
- [ ] MIT license and third-party notices preserved; `EngineRust` remains
      zero-crate; no new third-party runtime/build dependencies.
- [ ] Honest unsigned/ad-hoc labeling and Gatekeeper/SHA-256 guidance preserved;
      no global Gatekeeper disable recommended.
- [ ] Verification evidence above is filled with real, current outputs from the
      reviewed commit; any failure is disclosed honestly.
