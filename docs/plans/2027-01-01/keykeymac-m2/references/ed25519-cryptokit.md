# Reference: Ed25519 Signing and Verification with Apple CryptoKit

- **Verified**: 2027-01-01 locally on macOS 28.0 (arm64) with Swift 6.2 / CryptoKit compile+run probe and `/usr/bin/openssl version` (`LibreSSL 3.3.6`).

## Why CryptoKit (and not system `openssl`)

- macOS ships **LibreSSL 3.3.6** at `/usr/bin/openssl`; it is not a reliable Ed25519 CLI surface (no generic `pkeyutl` Ed25519 sign/verify guarantees and not a stable release-tooling dependency).
- Python 3 stdlib has no Ed25519 primitive. Perl system install has no Ed25519 module. No new third-party runtime/build dependency is allowed.
- **Decision**: All app-side verification and offline maintainer tooling use **Apple CryptoKit `Curve25519.Signing`** (system framework, macOS 10.15+, already linked only into `KeyKeyPreferences` per `Tools/build-macos.sh`; offline tool is compiled by `swiftc` on the maintainer's macOS machine). `EngineRust` stays zero-crate and never gains signature code.

## Verified Local Probe Result

Compiled and executed `swiftc -O -framework Foundation -framework CryptoKit`:

```swift
import Foundation
import CryptoKit
let sk = Curve25519.Signing.PrivateKey()          // 32-byte raw seed
let pk = sk.publicKey.rawRepresentation           // 32 bytes
let sig = try sk.signature(for: Data("hello".utf8)) // 64 bytes (Ed25519 deterministic signature)
let pub = try Curve25519.Signing.PublicKey(rawRepresentation: pk)
print(pk.count, sig.count, pub.isValidSignature(sig, for: Data("hello".utf8)))
// 32 64 true
```

Observed: public key **32 bytes**, signature **64 bytes**, verification `true`; `SHA256.hash(data: pk)` gives a stable 64-hex fingerprint. Compile time ~1.3s cold, `swift <script>` interpretation ~0.4s warm.

## CryptoKit API Facts

| Symbol | Signature / Facts | Source |
|---|---|---|
| `Curve25519.Signing.PrivateKey` | Generates a random Ed25519 private key; `rawRepresentation: Data` (32 bytes); `init(rawRepresentation:) throws`; `publicKey: Curve25519.Signing.PublicKey` | https://developer.apple.com/documentation/cryptokit/curve25519/signing |
| `signature(for data: Data) throws -> Data` | Deterministic RFC 8032 Ed25519 signature over exact message bytes; output 64 bytes | https://developer.apple.com/documentation/cryptokit/curve25519/signing/privatekey |
| `Curve25519.Signing.PublicKey(rawRepresentation:) throws` | Rejects wrong-length/curve points; `isValidSignature(_:for:) -> Bool` | https://developer.apple.com/documentation/cryptokit/curve25519/signing/publickey |
| `SHA256.hash(data:)` | 32-byte digest used for key fingerprint (`SHA256(rawPublicKey)` hex) | https://developer.apple.com/documentation/cryptokit/sha256 |
| Ed25519 | RFC 8032: deterministic signatures, 32-byte key, 64-byte signature, no streaming/non-deterministic nonce | https://www.rfc-editor.org/rfc/rfc8032 |

**Version assumption**: macOS 13+ deployment target (`MIN_MACOS=13.0`); CryptoKit available since macOS 10.15; `swiftc` from Command Line Tools / Xcode required by every existing macOS build and test command.

## Statement Canonicalization Contract (design-owned)

Detached authenticity statement asset name: **`KeyKeyMac-UpdateAuth.json`** (fixed safe name; exactly one such release asset allowed).

Exact canonical bytes (UTF-8, no BOM, no whitespace, single trailing `\n`; all field values restricted to ASCII `[A-Za-z0-9._:/-]` so no JSON escaping ambiguity):

```text
{"algorithm":"ed25519","channel":"<owner>/<repo>","installer_asset":"<asset>","installer_sha256":"<64hex>","key_fingerprint":"<64hex>","manifest_asset":"SHA256SUMS.txt","manifest_sha256":"<64hex>","signature":"<base64:88 chars>","tag":"<tag>","version":"<x.y.z>"}
```

- The verifier parses the JSON, rejects non-canonical/duplicate/extra/missing keys, and reconstructs the canonical bytes to require byte-for-byte equality with the downloaded file.
- **Signed payload bytes** = canonical JSON object containing exactly the 9 non-signature fields in fixed member order:
  `algorithm`, `channel`, `installer_asset`, `installer_sha256`, `key_fingerprint`, `manifest_asset`, `manifest_sha256`, `tag`, `version` (compact JSON, no trailing newline; keys sorted alphabetically in both file and payload for consistency).
- `signature` = `sk.signature(for: payloadBytes)` base64 standard with `=` padding (`Data(signature).base64EncodedString()`), 64 decoded bytes, exactly 88 base64 characters.
- `key_fingerprint` = lowercase hex SHA-256 of the 32-byte raw public key.
- `algorithm` must equal `"ed25519"`.
- Statement byte cap: **16 KiB** (far below the existing 1 MiB manifest cap); reject empty/oversized/non-UTF-8/trailing garbage.
- Binding checks in the app verifier before/after signature check:
  1. `key_fingerprint` must match the pinned trusted key entry (unknown/wrong fingerprint fails closed; no fallback key).
  2. `channel` must equal `KeyKeyBuildConfig.updateChannelSlug`.
  3. `tag` and `version` must equal candidate `rawTag` and version.
  4. `manifest_asset` = `SHA256SUMS.txt`; `manifest_sha256` = SHA-256 of the exact downloaded manifest bytes.
  5. `installer_asset` = candidate installer asset name; `installer_sha256` = manifest digest for that asset AND SHA-256 of downloaded installer bytes (checked before staging).
- Key pinning config in `Tools/release-channel.conf` (optional; absence = explicit unsigned/unkeyed mode):
  - `update_public_keys=<base64-32-byte-key>[,<base64-32-byte-key>]` (1–2 keys for staged rotation).
  - Generator validates exact base64 alphabet/padding and decoded 32-byte length, derives `updateSigningKeyFingerprints` (comma-separated hex) and emits `updateAuthenticityMode = "project-signed"` or `"unsigned-unkeyed"`; emitted only into generated `KeyKeyBuildConfig.swift` compiled into Preferences/tests (never IME).

## Limits and Failure Modes

| Category | Fact | Coding Obligation |
|---|---|---|
| Size / encoding | Statement is JSON over a few hundred bytes; signature fixed 64 bytes | Cap fetch at 16 KiB before/after download; reject non-UTF-8/BOM/CR/whitespace/trailing bytes; base64 strict (no URL-safe, no whitespace, exact 64 decoded bytes) |
| Wrong key / rotation | App trusts build-time pinned key(s) only; no network key lookup/transparency log | Unknown `key_fingerprint` fails closed with localized guidance to verify manually/build from source; config supports 2 keys for staged rotation |
| Replay / substitution | Signature binds channel+tag+version+asset names+manifest digest+installer digest | Check all bindings before staging; missing/duplicate statement assets fail closed |
| Tooling key custody | Private key file is maintainer-custodied, mode 0600, outside repo/dist/build | Tool refuses `--key` paths inside repo root/`dist/`/`build/`, refuses to print private key bytes; generated key file created with `O_CREAT|O_EXCL` 0600 |
| Test fixtures | Private signing key must never be committed in fixtures | Tests generate ephemeral keys in a temp directory at runtime and delete them; Swift tests construct a policy with a runtime-generated public key |

## Integration Anchors (`EXT-ED-###`)

| ID | Surface | Non-Negotiable Handling | Prohibited Assumptions |
|---|---|---|---|
| `EXT-ED-001` | `Curve25519.Signing.PublicKey(rawRepresentation:).isValidSignature(_:for:)` | Validate key length/parse failure at config load; fail closed on `false` | Do not assume CryptoKit accepts arbitrary key lengths or legacy keys silently |
| `EXT-ED-002` | `Curve25519.Signing.PrivateKey().rawRepresentation` / `signature(for:)` | Offline tool only; write private key 0600 outside repo; never log/echo | Do not use `openssl` CLI, Python stdlib hand-rolled Ed25519, or a third-party package |
| `EXT-ED-003` | `SHA256.hash(data:)` | Key fingerprint and manifest/installer digest hex lowercase | Do not rely on GitHub API digest presence; treat it as optional cross-check only |
