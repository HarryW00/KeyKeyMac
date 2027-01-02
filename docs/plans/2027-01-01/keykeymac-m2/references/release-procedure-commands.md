# Reference: Release Procedure Commands, Release-Doc Checks, and Delivery Boundary

- **Verified**: 2027-01-01 locally (`gh` 2.89.0, `python3` 3.13.0, git repo on `feature/keykeymac-m2-hardening`, version `1.1.3` in `EngineRust/Cargo.toml` / `Localization.swift` / Info.plists / `Distribution.xml` / READMEs / `ReleaseNotes.md`).

## Existing Release/Verification Commands (must exist in procedure)

| Command | Purpose / Evidence |
|---|---|
| `cargo test --manifest-path EngineRust/Cargo.toml --lib` | 126 Rust unit tests (baseline count) |
| `./Tools/run-c-abi-tests.sh` | C ABI smoke + property harness against header/staticlib; `--asan` mode |
| `./Tools/run-sanitizer-tests.sh asan` / `tsan` / `swift` / `scheduled` | Pinned nightly sanitizer gates (`Tools/ci-toolchains.env`: `RUST_NIGHTLY=nightly-2026-12-30`, `RUST_NIGHTLY_VERIFIED_VERSION=1.103.0-nightly`, `SANITIZER_RUNNER_LABEL=macos-15`) |
| `./Tools/build-macos.sh` | Unsigned/signed build, Rust/Golden tests, offline IME firewall (`nm -u` no `URLSession\|CFNetwork`), binary path hygiene (`/Users/`), packaging when `--package` |
| `./Tools/build-macos.sh --package` | `.pkg`/`.dmg`/`SHA256SUMS.txt`/`SIGNING_MODE`; calls `Tools/release/verify-signed-artifacts.sh`, version consistency, privacy/license audit |
| `python3 Tools/check-version-consistency.py --repo-root .` | Canonical version from `EngineRust/Cargo.toml` vs build script, `Localization.swift`, Info.plists, `Distribution.xml`, Welcome HTML, README badges/download URLs, `ReleaseNotes.md` |
| `python3 Tools/audit-privacy-license.py --repo-root . --source-only` | IME compile-unit separation, forbidden network tokens/URLs, CryptoKit only Preferences, legal files |
| `python3 Tools/audit-privacy-license.py --repo-root . --upstream-mode` | Rejects fork-only tokens (`HarryW00`, fork secret names, `ci-release-fork`) outside allowlist |
| `python3 Tools/audit-privacy-license.py --repo-root . --artifacts-only --stage-dir build/stage --dist-dir dist` | License/notices/privacy checks in bundles/pkg/dmg |
| `python3 Tools/verify-sync-guards.py --repo-root .` | Post-sync guards + header/exports parity + required fork artifacts |
| `python3 Tools/test-inventory.py --check-docs` (new) | Source-derived test counts vs documented claims |
| `python3 Tools/test-surface-inventory.py` (new) | Surface coverage / manual-only rationale / smoke coverage |
| `bash Tools/run-fixture-tests.sh` (new) | All Python/shell fixture suites with per-suite timeouts + inventory checks |
| `swift build` | SwiftPM shared core build |
| `python3 Tools/BuildDatabase.py --cooker build/universal/KeyKeyDbCooker --repo-root . --output ... --from-source-only` | Offline database build |
| `(cd dist && shasum -a 256 -c SHA256SUMS.txt)` | Artifact checksum verification |
| `python3 Tools/release/render-release-notes.py --release-notes ReleaseNotes.md --version <v> --tag <tag> --signing-mode <mode> --update-auth-mode <signed\|unsigned> [--update-auth-key-fingerprint <hex>] --owner <owner> --repo <repo> --output release-notes.md` | Curated notes + generated bilingual status notice + optional compare footer (new update-auth notice flags) |
| `Tools/release/keykey-update-auth.swift` (`keygen` / `fingerprint` / `sign` / `verify`) | Offline Ed25519 key pair, fingerprint, statement signing/verification (CryptoKit; no network) |

## Maintainer Release Procedure Outline (`docs/RELEASE_PROCEDURE.md`, new)

1. **Prerequisites & authorization**:
   - Maintainer-only (write access to fork), branch merged to `main`, clean worktree, `gh auth status` valid.
   - Required tools: macOS 13+, Xcode CLT (`swiftc`, `codesign`, `pkgutil`, `spctl`, `xcrun notarytool/stapler`), Rust toolchain with `aarch64-apple-darwin` + `x86_64-apple-darwin` targets, Python 3, `gh`.
   - **Remaining external prerequisites (explicit, prominent)**:
     - Apple Developer Program membership, Developer ID Application/Installer certificates, notary credentials — **not available**; real signed/notarized public artifacts remain blocked until supplied. Unsigned/ad-hoc fork release path remains runnable and honest.
     - Offline project signing key custody/rotation — **not rolled out** until maintainer generates key offline with `keygen`, stores private key outside repo, and configures `update_public_keys` in `Tools/release-channel.conf` (default is explicit unsigned/unkeyed mode: in-app updater refuses to stage/open updates with honest guidance; manual SHA-256 verification is the documented path).
     - Upstream PR to `keithligh/KeyKeyMac` and shared-core upstream work to `keithligh/KeyKeyWin` — **explicitly excluded/deferred** from this milestone.
   - No version bump/tag/release by contributors before maintainer release time; M2 delivered as one draft PR against `main`.
2. **Pre-release verification (local + CI)**:
   - Run `bash Tools/run-fixture-tests.sh`, `./Tools/build-macos.sh --package`, `cargo test ...`, `./Tools/run-c-abi-tests.sh`, `./Tools/run-sanitizer-tests.sh asan`; all must pass and be recorded in PR/release record.
   - Check `git status --porcelain` clean of build artifacts, generated config/keys, `dist/`, `build/`.
3. **Draft PR & merge**:
   - `gh pr create --base main --head feature/keykeymac-m2-hardening --draft --title ... --body-file ...` (body: milestone summary, verification commands/evidence, new/changed docs, remaining external blockers, no secrets/fork tokens in upstream-ready files).
   - Review; never auto-merge; owner merges manually. Stop on any failing gate; fix and re-run; record honestly.
4. **Version bump (maintainer only, at release time)**:
   - Update version consistently across `EngineRust/Cargo.toml`, `Tools/build-macos.sh` (derived), `MacOS/Shared/Localization.swift`, `MacOS/IME/Info.plist`, `MacOS/Preferences/Info.plist`, `Packaging/macOS/Distribution.xml`, Welcome/Conclusion HTML if versioned, `README.md`, `README.en.md` download URLs/artifacts/badges, `ReleaseNotes.md` heading/artifacts, tests hardcoded `1.1.3`; run `python3 Tools/check-version-consistency.py --repo-root .`.
   - Add curated release notes for the new version in `ReleaseNotes.md` (maintainer finalizes; M2 draft materials prepared under `docs/`).
5. **Signing / authenticity mode decision**:
   - Apple signing: if credentials present, set `APPLE_DEV_ID_APP`, `APPLE_DEV_ID_INSTALLER`, `APPLE_NOTARY_PROFILE` (+ optional `APPLE_NOTARY_KEYCHAIN`) or configure the 7 fork secrets for the fork workflow; else unsigned/ad-hoc (honest notice).
   - Project update authenticity: if `update_public_keys` configured in `Tools/release-channel.conf`, maintainer builds locally (`./Tools/build-macos.sh --package`), signs `dist/KeyKeyMac-<version>.pkg` (preferred) and manifest with `keykey-update-auth.swift sign --key <offline-key> --owner ... --repo ... --tag vX --version X --installer-asset KeyKeyMac-X.pkg --sums dist/SHA256SUMS.txt --output dist/KeyKeyMac-UpdateAuth.json`, verifies with `verify`, and publishes locally (`gh release create/upload`) because CI cannot hold the private key and CI-built artifacts cannot match an offline signature. Fork workflow publish is blocked fail-closed when a pinned key is configured but no valid statement matches the built artifacts; unsigned mode (no key) remains runnable.
6. **Tag & publish**:
   - `git tag -a vX -m "KeyKey for macOS vX"` + `git push origin vX` (or `gh workflow run ci-release-fork.yml -f tag=vX` for fork Apple-signing workflow; workflow validates tag exists, `dist/SIGNING_MODE`, clobber policy `allow_signing_mode_change`; attestation job runs for public repo).
   - Publish commands: `gh release create "$TAG" <assets...> --title "KeyKey for macOS ${TAG}" --notes-file release-notes.md --verify-tag` (new) or `gh release upload "$TAG" <assets...> --clobber` only with explicit `allow_signing_mode_change` approval + `gh release edit "$TAG" --notes-file release-notes.md`. Include `KeyKeyMac-UpdateAuth.json` when signed-authenticity release; never publish signed claims on unsigned artifacts.
7. **Post-release verification**:
   - `gh release view "$TAG"`, download assets into temp and `shasum -a 256 -c SHA256SUMS.txt`, verify statement via `Tools/release/keykey-update-auth.swift verify` if present, verify provenance via `gh attestation verify ... --repo ... --signer-workflow ... --source-ref refs/tags/$TAG --deny-self-hosted-runners` (if attestation supported; otherwise release record notes honest limitation), confirm rendered notes include correct signing/authenticity mode and blockers notice.
   - Rollback/hotfix: never rewrite/force-push published tags; for bad release, publish a new patch tag with fixed artifacts (clobber only under documented `allow_signing_mode_change` policy if truly required and recorded); rollback local installs via last known good `.pkg`; if an external call fails (GitHub outage/rate limit/auth), stop, do not create alternate release actions, resume from the failed step and record state honestly.
8. **Post-release record/announcement**: update README/ReleaseNotes pointers only at maintainer release time; record verification outputs in release notes/PR.

## Release-Doc Consistency Automation Extensions (`Tools/tests/test_release_docs.py`, `test_config_version.py`, `test_render_notes.py`, `test_ci_workflows.py`)

Add stdlib-only checks failing nonzero with offending file/claim:
1. `docs/RELEASE_PROCEDURE.md` exists, linked from `README.md`, `README.en.md`, `CONTRIBUTING.md`, `CONTRIBUTING.en.md`, `docs/SYSTEM_KNOWLEDGE.md`.
2. Parse backticked commands/paths in procedure (e.g. `./Tools/...`, `python3 Tools/...`, `bash Tools/...`, `docs/...`) and assert referenced files/scripts exist and are executable where invoked; parse known command names (`build-macos.sh --package`, `run-c-abi-tests.sh`, `run-sanitizer-tests.sh asan`, `run-fixture-tests.sh`, `test-inventory.py`, `audit-privacy-license.py`, `check-version-consistency.py`, `verify-sync-guards.py`, `render-release-notes.py`, `keykey-update-auth.swift`) exists and matches CI workflow invocations.
3. Required blocker/prerequisite statements present in `docs/RELEASE_PROCEDURE.md` and README trust sections: Apple Developer Program/Developer ID/notarization credentials remaining; offline signing key custody/rotation pending; upstream PR excluded/deferred; maintainer-only tag/release; no public signed release/tag/merge claim yet.
4. Bilingual READMEs (`README.md`/`README.en.md`) agree on required trust/verification instruction tokens: owner-only local data permissions/migration, signed-update authenticity/unsigned refusal policy, CI supply-chain/pinned provenance, engine boundary/threading, test timeouts/inventory counts, platform fallback matrix, installer placement honesty, Gatekeeper/SHA-256 guidance, release procedure link. Missing token in either language fails naming file+token.
5. Stale-claim rejection: forbidden tokens/language in current docs: `"114 Rust"`, `"114 項"`, `"(114)"`, `"107)"`, `"hook"` described as inactive/unimplemented (`"inactive"` near detached signature, `"not implemented in this milestone"` for signing), `"no separate project signing key"` contradictory after M2 (must be replaced by truthful unsigned-mode + signed-verification-build description), global Gatekeeper disable flags (`spctl --master-disable`, `--global-disable`), implying signed/notarized/released/tagged/merged outcomes.
6. Boundary checks: no version bump introduced by M2 contributor changes (canonical version still matches all files and no new `## KeyKey for macOS v` version section added beyond existing; `ReleaseNotes.md` version heading unchanged; no tag/release created — git state is outside test, docs/procedure statements enforced); M2 draft release notes file exists (`docs/RELEASE_MATERIALS_M2.md` or section) clearly marked maintainer-draft/no version bump.
7. Renderer tests extended: `--update-auth-mode signed|unsigned` (and fingerprint for signed) produce honest bilingual notice; signed mode requires non-empty fingerprint and never omits Apple signing mode notice; unsigned mode states in-app updater refuses unverified updates and manual verification required; missing/invalid keys/mode fail nonzero; `--signing-mode` remains mandatory (`unsigned-unnotarized` or `signed-notarized`); never emit Apple signature claim in unsigned mode.
8. CI doc parity: `test_ci_workflows.py` asserts every suite name in `Tools/run-fixture-tests.sh`/docs exists, every `Tools/tests/test_*` file is executed by the runner and CI invokes the runner, and documented local commands (README/CONTRIBUTING/RELEASE_PROCEDURE) contain required command tokens.
9. `test_config_version.py` extended for optional `update_public_keys` parsing: rejects malformed base64/wrong length/empty/duplicate keys, generates 0/1/2 key Swift constants + fingerprint + mode; rejects key material in IME compile list via existing audit; checks `Tools/ci-actions.conf` pins match workflow `uses:` SHAs and comments.
10. `test_release_docs.py` run in default unsigned PR CI without secrets/network; all fixture commands offline.

## Documentation URLs

- Draft pull requests: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests
- Releases & `gh release` CLI: https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository · https://cli.github.com/manual/gh_release
- `gh attestation verify`: https://cli.github.com/manual/gh_attestation_verify
- Apple notarization prerequisites: https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
- Semantic Versioning 2.0.0: https://semver.org/
