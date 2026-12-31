# Reference: GitHub REST API — Releases & Assets

- **Verified**: 2026-12-31
- **Official docs**:
  - https://docs.github.com/en/rest/releases/releases
  - https://docs.github.com/en/rest/releases/assets
  - https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
  - https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases

## External API: Get latest release

- **Name**: `GET /repos/{owner}/{repo}/releases/latest`
- **Purpose**: Fetch latest published release metadata and asset list for the configured release channel.
- **URL**: `https://api.github.com/repos/{owner}/{repo}/releases/latest`
- **Required headers**:
  - `Accept: application/vnd.github+json`
  - `User-Agent: KeyKeyMac/<appVersion>` (project convention; GitHub requires a User-Agent)
  - `X-GitHub-Api-Version` optional (API version 2022-11-28 compatible); not required by current design
- **Authentication**: None (public repository). No token is stored or sent by the Preferences updater.
- **Request payload**: None (GET).
- **Response payload structure (fields used)**:
  ```json
  {
    "tag_name": "v1.1.3",
    "html_url": "https://github.com/OWNER/REPO/releases/tag/v1.1.3",
    "assets": [
      {
        "name": "KeyKeyMac-1.1.3.pkg",
        "browser_download_url": "https://github.com/OWNER/REPO/releases/download/v1.1.3/KeyKeyMac-1.1.3.pkg",
        "size": 25000000,
        "digest": "sha256:64-hex-or-null"
      }
    ]
  }
  ```
  `digest` is a nullable string per GitHub OpenAPI `release-asset` schema; when present for an uploaded asset its documented example format is `sha256:<64 hex>`.
- **Rate limits**: Unauthenticated primary limit **60 requests/hour** per IP; secondary rate limits may return 403/429 with retry guidance. The updater performs at most one API request per user-initiated check and handles 403/429/5xx as typed failure.
- **Size/pagination**: Single latest-release object (no pagination); project caps response at 1 MiB (`maxJsonBytes`).

## External API: Download release assets

- **Name**: `GET {browser_download_url}` (for `SHA256SUMS.txt` and selected installer asset)
- **Purpose**: Download checksum manifest and `.pkg`/`.dmg` bytes.
- **URL shape required by design**: `https://github.com/{owner}/{repo}/releases/download/{tag}/{assetName}`
- **Authentication**: None.
- **Rate limits**: Governed by GitHub release download/CDN behavior; project timeouts: request 20s, resource 180s; max installer 128 MiB; max manifest 1 MiB.
- **Redirect behavior**: GitHub release downloads may redirect to GitHub-owned CDN hosts. Project allowlist:
  - `api.github.com`
  - `github.com`
  - `objects.githubusercontent.com`
  - `release-assets.githubusercontent.com`
  - `github-releases.githubusercontent.com`
  - any host ending in `.githubusercontent.com`
- **Non-negotiable handling**:
  - HTTPS only.
  - Redirect count capped at 5 **per transfer** (not shared across manifest + installer).
  - Every redirect target must be allowlisted; off-host/plain-HTTP/custom-scheme fails closed.
  - Final response URL host must also be allowlisted.
  - Manifest download/parse/URL/provenance validation completes before installer download begins.

## Project-side expectations (from SPEC / DESIGN)

- Release channel owner/repo/tag must match the build-time compiled channel and selected release tag.
- Asset selection prefers `KeyKeyMac-<version>.pkg`, then `KeyKeyMac-<version>-Universal.dmg`; requires exact `SHA256SUMS.txt` companion.
- Asset name must have no path separators/query/path traversal and must match release version.
- `SHA256SUMS.txt` must be UTF-8 (no BOM), LF-separated, no empty/whitespace-only lines, no `*` prefix, exactly one matching entry `<64 hex><two spaces><filename>`, no duplicate filenames.
- If selected asset provides `digest`, it must parse as `sha256:<64 hex>` and equal the manifest digest; mismatch/malformed rejects. If `digest` is absent/null, manifest digest remains mandatory and the same-channel limitation is documented.
- API failure classes map to localized UI messages: network/HTTP, invalid metadata, missing/malformed checksum, checksum mismatch, untrusted/mismatched source, size limit, disk/write failure, cancellation.
