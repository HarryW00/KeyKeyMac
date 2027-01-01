# Reference: Gatekeeper Warnings & Independent SHA-256 Verification (User Guidance)

- **Verified**: 2026-12-31
- **Official Apple Support**: https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unidentified-developer-mh40616/mac
- **Official Apple notarization**: https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution

## Apple-documented user flow (Gateway warnings)

Apple Support says if an app is not registered with Apple by a known developer, macOS shows a warning dialog and recommends not overriding security settings unless the user trusts the source. If the user chooses to proceed, documented flow:

1. Open Apple menu → **System Settings** → **Privacy & Security**.
2. Scroll to **Security**, click **Open** (available about one hour after trying to open the app).
3. Click **Open Anyway**, enter login password, click **OK**; app is saved as an exception and can be opened later by double-clicking.
4. Finder alternative commonly documented: Control-click/right-click the downloaded `.pkg` → **Open**.

**Important**: Documentation must not present disabling Gatekeeper globally (e.g., `spctl --master-disable`) as the default or recommended solution. Recommend verifying SHA-256 first, then consciously choosing right-click Open / System Settings Open Anyway / clearing quarantine only after verification and source trust.

## Independent SHA-256 verification guidance to include in both READMEs

Given the release tag/version `<VERSION>` and downloaded files into `~/Downloads`:

```bash
# Option A: verify against the published checksum manifest
cd ~/Downloads
curl -fsSLO "https://github.com/<owner>/<repo>/releases/download/v<VERSION>/SHA256SUMS.txt"
shasum -a 256 -c SHA256SUMS.txt
```

- Success means each listed artifact's computed file digest equals the manifest line; **do not install on mismatch**. Re-download from the official repository release and re-verify.
- Alternative manual comparison:
  ```bash
  shasum -a 256 ~/Downloads/KeyKeyMac-<VERSION>.pkg
  # compare printed digest character-for-character with the SHA256SUMS.txt line
  ```
- Trust-model caveats to state:
  - Current unsigned/unnotarized release has no Apple Developer identity validation; Gatekeeper will warn.
  - Trust anchor is the official source repository + independently verified SHA-256; updater also verifies against release `SHA256SUMS.txt` and, when GitHub supplies it, the GitHub API `sha256` asset digest; both manifest and installer come from the same GitHub release channel, so this is defense-in-depth rather than independent project-key authenticity.
  - Signed/notarized builds (when future credentials exist) add Apple Developer ID + Hardened Runtime + notary/stapling validation; documentation must distinguish signed vs unsigned accurately.
- Quarantine removal alternative only after verification:
  ```bash
  xattr -dr com.apple.quarantine ~/Downloads/KeyKeyMac-<VERSION>*
  ```
- Source-build alternative (both READMEs):
  ```bash
  rustup target add aarch64-apple-darwin x86_64-apple-darwin
  ./Tools/build-macos.sh --package
  ./Tools/build-macos.sh --install-user --package
  ```
  Prerequisites: macOS 13+ with Xcode Command Line Tools + Rust targets. Mention build does not require signing credentials (documented unsigned/ad-hoc mode).
