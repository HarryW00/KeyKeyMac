# Reference: Apple Signing, Notarization, Stapling & Gatekeeper Verification

- **Verified**: 2026-12-31
- **Official docs**:
  - https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution
  - https://developer.apple.com/documentation/security/customizing-the-notarization-workflow
- **Local tool help verified on macOS 27.4**: `xcrun notarytool --help`, `xcrun notarytool submit --help`, `xcrun notarytool store-credentials --help`, `xcrun stapler --help`, `codesign --help`, `man spctl`, `man pkgutil`.

## Prerequisites (Apple documented)

- Code-sign all distributed executables with valid signatures.
- Use **Developer ID Application** certificate for app bundles/binaries and **Developer ID Installer** certificate for flat installer packages; do not use ad-hoc/Mac Distribution/Apple Development certificates for signed distribution.
- Enable **Hardened Runtime** (`codesign --options runtime`) and include a **secure timestamp** (`--timestamp`).
- Do not include `com.apple.security.get-task-allow = true`.
- Notarize `.pkg` and `.dmg` with `notarytool` (Xcode 14+; `altool` no longer accepted since 2023-11-01).
- Notary service limits: **75 notarizations/day**; most submissions complete within 5 minutes and 98% within 15 minutes, but can take longer. `notarytool` uses S3 Transfer Acceleration by default and `stapler` requires CloudKit network access.

## External Commands / Methods

### 1. Sign bundles (inside-out)

```sh
codesign --force --options runtime --timestamp --sign "$APPLE_DEV_ID_APP" "$PREFS_BUNDLE"
codesign --force --options runtime --timestamp --sign "$APPLE_DEV_ID_APP" "$APP_BUNDLE"
codesign --verify --deep --strict --verbose=2 "$PREFS_BUNDLE"
codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"
```

- `--deep` is deprecated for **signing** on macOS 13+, so sign inside-out (embedded prefs then outer IME bundle) and use `--deep` only for verification.
- Required env vars in design: `APPLE_DEV_ID_APP`, `APPLE_DEV_ID_INSTALLER`, `APPLE_NOTARY_PROFILE` (all-or-nothing); optional `APPLE_NOTARY_KEYCHAIN`.

### 2. Sign installer package

```sh
productsign --timestamp --sign "$APPLE_DEV_ID_INSTALLER" "$PKG_UNSIGNED" "$PKG_OUT"
pkgutil --check-signature "$PKG_OUT"
```

- `pkgutil --check-signature` verifies signature validity/trust on the signed flat package; must report a signed package with Developer ID Installer identity.

### 3. Notarize and staple (both `.pkg` and `.dmg`)

```sh
xcrun notarytool submit "$ARTIFACT" \
  --keychain-profile "$APPLE_NOTARY_PROFILE" \
  [--keychain "$APPLE_NOTARY_KEYCHAIN"] \
  --wait --timeout 1h --output-format json

xcrun stapler staple "$ARTIFACT"
xcrun stapler validate "$ARTIFACT"
```

- `stapler` supported formats: UDIF disk images (`.dmg`), code-signed executable bundles (`.app`), signed flat installer packages (`.pkg`).
- `notarytool submit` flags (from local help): `-p/--keychain-profile <profile>`, `--keychain <path>`, `--wait/--no-wait`, `--timeout <duration>`, `-f/--output-format normal|json|plist`, `--webhook`, `--force`.
- `notarytool store-credentials <profile> --apple-id ... --team-id ... --password ... [--keychain <path>] [--validate]`.
- On rejection/failure, fetch log with `xcrun notarytool log <submission-id> --keychain-profile "$APPLE_NOTARY_PROFILE" [--keychain ...] <out.json>` and exit nonzero. Always check log even when status Accepted (Apple docs warn warnings may exist).

### 4. Gatekeeper assessment

```sh
spctl --assess --type install --verbose=4 "$PKG_OUT"
spctl --assess --type open --verbose=4 "$DMG_OUT"
```

- `spctl(8)` documented assessment types: `execute` (default), `install` (installer package), `open` (opening documents). Use `install` for `.pkg` and `open` for `.dmg`; confirm exact `spctl` behavior on the pinned CI runner during implementation.
- Also verify `.dmg` signature with `codesign --verify --verbose=2 "$DMG_OUT"` and ticket with `xcrun stapler validate "$DMG_OUT"`.

### 5. Ephemeral keychain in CI (fork-only secret wiring)

```sh
KEYCHAIN="$RUNNER_TEMP/keykey-signing.keychain-db"
KEYCHAIN_PASSWORD="$(openssl rand -base64 32)"
security create-keychain -p "$KEYCHAIN_PASSWORD" "$KEYCHAIN"
security set-keychain-settings -lut 21600 "$KEYCHAIN"
security unlock-keychain -p "$KEYCHAIN_PASSWORD" "$KEYCHAIN"
security import "$APP_CERT_P12" -k "$KEYCHAIN" -P "$APP_CERT_PASSWORD" -T /usr/bin/codesign
security import "$INSTALLER_CERT_P12" -k "$KEYCHAIN" -P "$INSTALLER_CERT_PASSWORD" -T /usr/bin/productsign
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$KEYCHAIN_PASSWORD" "$KEYCHAIN" >/dev/null
# store notary profile in the ephemeral keychain:
xcrun notarytool store-credentials "$APPLE_NOTARY_PROFILE" \
  --apple-id "$APPLE_NOTARY_APPLE_ID" --team-id "$APPLE_NOTARY_TEAM_ID" \
  --password "$APPLE_NOTARY_PASSWORD" --keychain "$KEYCHAIN"
# cleanup in always(): security delete-keychain "$KEYCHAIN"; rm -f cert files
```

- Secrets only in fork release job on trusted tag/main; PR jobs receive none. Never echo secrets; base64 decode cert secrets to `$RUNNER_TEMP` with `chmod 600`.

## Design obligations

- Signed mode requires the complete consistent env set; partial or missing values fail before build/codesign.
- Both final `.pkg` and `.dmg` must pass signature, notarization status `Accepted`, stapling validation, and Gatekeeper assessment before upload.
- Unsigned mode skips signing/notarization/Gatekeeper checks but emits a clear unsigned/unnotarized notice; build must never silently degrade from signed to unsigned.
- CI helper scripts should be testable with fake `codesign`/`productsign`/`notarytool`/`stapler`/`spctl` PATH stubs for success/failure/partial-config cases.
