# Reference: GitHub Actions Secrets, Runners & Fork Signing Workflow

- **Verified**: 2026-12-31
- **Official docs**:
  - https://docs.github.com/en/actions/security-guides/using-secrets-in-github-actions
  - https://docs.github.com/en/actions/reference/security/secrets
  - https://github.com/actions/runner-images

## Secrets behavior (official docs)

- Secrets are referenced through the `secrets` context (`${{ secrets.NAME }}`); if unset the value is an empty string.
- Secrets **cannot be directly referenced in `if:` conditionals**; set them as job/step env vars and check env vars in shell/steps instead.
- Secrets are **not passed to workflows triggered from fork pull requests** (when triggered from a fork, secrets are not given to the runner).
- **Secret size limit: 48 KB**. Larger data requires encrypted-file workaround; do not use for cert/key blobs unless under limit.
- Base64 binary blobs can be stored as secrets and decoded on runner (`base64 --decode`), e.g. certificates. Note base64 is not encryption.
- Avoid passing secrets on command lines where possible; use env/stdin. Be careful with `::add-mask::` for non-secret sensitive values; GitHub does not redact values inside large-secret workaround files.
- `GITHUB_TOKEN` permissions are least-privilege via workflow `permissions:`; project keeps top-level `contents: read`, grants `contents: write` only to publish job.

## Runner labels (actions/runner-images README, observed 2026-12-31)

| OS image | Arch | YAML labels |
|---|---|---|
| macOS 26 | x64 | `macos-latest-large`, `macos-26-intel`, `macos-26-large` |
| macOS 26 Arm64 | arm64 | `macos-latest`, `macos-26`, `macos-26-xlarge` |
| macOS 15 | x64 | `macos-15-large`, `macos-15-intel` |
| macOS 15 Arm64 | arm64 | `macos-15`, `macos-15-xlarge` |

- `-latest` labels migrate gradually; design pins explicit `macos-15` (arm64) for build/test/ASan jobs to avoid migration drift. Publish job remains `ubuntu-latest` (existing) or macOS if signing assets needed on publish job.
- `macos-latest` currently maps to macOS 26 arm64 (research date); do not rely on floating label for pinned toolchains.

## Ephemeral keychain pattern (fork workflow only)

- Create temp keychain under `$RUNNER_TEMP`:
  `security create-keychain -p <random> "$KEYCHAIN"`; `set-keychain-settings`; `unlock-keychain`.
- Import base64-decoded Developer ID Application p12 and Developer ID Installer p12:
  `security import <p12> -k "$KEYCHAIN" -P <password> -T /usr/bin/codesign` (installer cert `-T /usr/bin/productsign`).
- Allow non-interactive codesign: `security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k <password> "$KEYCHAIN"`.
- Store notary profile into temp keychain:
  `xcrun notarytool store-credentials "$APPLE_NOTARY_PROFILE" --apple-id ... --team-id ... --password ... --keychain "$KEYCHAIN"`.
- Export optional `APPLE_NOTARY_KEYCHAIN="$KEYCHAIN"` and pass `--keychain` to `notarytool submit/log`.
- Cleanup in `if: always()`: `security delete-keychain "$KEYCHAIN"`; remove decoded p12/temp files; no secrets echoed (`set +x` around secret steps).

## Design ownership

- **Fork workflow** (`.github/workflows/ci-release-fork.yml` or fork-only step in fork branch): owns certificate/secret import, ephemeral keychain, fork publish-channel wiring, and fork-only secret names.
- **Upstream PR**: carries only repository-agnostic helper scripts/build-script signed-mode validation and verification; no fork secret names, no fork channel wiring; unsigned fallback when credentials absent; passes CI without secrets.
- Secret detection in workflow should use env values, e.g. map secrets to job env then `if [ -n "$APPLE_DEV_ID_APP" ] && ...`; never `if: secrets.X` directly. Signed mode is all-or-nothing on `APPLE_DEV_ID_APP`, `APPLE_DEV_ID_INSTALLER`, `APPLE_NOTARY_PROFILE` (+ optional `APPLE_NOTARY_KEYCHAIN`).
