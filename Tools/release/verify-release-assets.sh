#!/usr/bin/env bash
# Offline release-asset authenticity and checksum gate.
#
# Usage:
#   Tools/release/verify-release-assets.sh \
#     --release-channel Tools/release-channel.conf \
#     --dist-dir dist \
#     --version 1.1.3 \
#     --tag v1.1.3 \
#     [--installer-asset KeyKeyMac-1.1.3.pkg]
#
# Behavior:
#   - Validates arguments and parses the release-channel config with the same
#     strict rules as Tools/generate-release-config.py.
#   - Requires a non-empty strict SHA256SUMS.txt manifest, verifies every asset
#     listed in it exists in the dist dir as a regular non-symlink file and
#     matches its SHA-256 digest, and requires the installer asset to be listed
#     and present.
#   - Unsigned-unkeyed mode (no update_public_keys configured): succeeds with an
#     honest unsigned notice only when no update authenticity statement asset is
#     present in dist. A statement asset in this mode fails closed because an
#     unsigned release must not publish a signed authenticity claim.
#   - Project-signed mode (update_public_keys configured): requires exactly one
#     non-empty regular non-symlink KeyKeyMac-UpdateAuth.json statement, selects
#     the configured key whose derived fingerprint matches the statement
#     key_fingerprint, and runs the offline Swift verification tool against the
#     manifest, installer, owner/repo, tag, and version bindings. Missing,
#     duplicate, unknown-key, malformed, or mismatched statements fail closed.
#   - Because CI cannot hold the offline private signing key, a project-signed
#     release must be signed and verified locally by the maintainer; unsigned
#     CI builds use the unsigned-unkeyed path (no keys configured).
#
# Runs completely offline (no network, no gh), never writes to the repository
# or dist directory, and never prints private key material.
set -euo pipefail
# Never write __pycache__ artifacts into the repository while loading the
# release-channel config parser.
export PYTHONDONTWRITEBYTECODE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

RELEASE_CHANNEL=""
DIST_DIR=""
VERSION=""
TAG=""
INSTALLER_ASSET=""
HAS_INSTALLER_ASSET=0

usage() {
  echo "usage: $0 --release-channel <path> --dist-dir <path> --version <x.y.z> --tag <vX.Y.Z|X.Y.Z> [--installer-asset <safe-name>]"
}

fail_usage() {
  echo "[ERROR] $1" >&2
  usage >&2
  exit 2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --release-channel)
      [[ $# -ge 2 ]] || fail_usage "Missing value for --release-channel"
      [[ -n "$RELEASE_CHANNEL" ]] && fail_usage "Duplicate argument --release-channel"
      RELEASE_CHANNEL="$2"
      shift 2
      ;;
    --dist-dir)
      [[ $# -ge 2 ]] || fail_usage "Missing value for --dist-dir"
      [[ -n "$DIST_DIR" ]] && fail_usage "Duplicate argument --dist-dir"
      DIST_DIR="$2"
      shift 2
      ;;
    --version)
      [[ $# -ge 2 ]] || fail_usage "Missing value for --version"
      [[ -n "$VERSION" ]] && fail_usage "Duplicate argument --version"
      VERSION="$2"
      shift 2
      ;;
    --tag)
      [[ $# -ge 2 ]] || fail_usage "Missing value for --tag"
      [[ -n "$TAG" ]] && fail_usage "Duplicate argument --tag"
      TAG="$2"
      shift 2
      ;;
    --installer-asset)
      [[ $# -ge 2 ]] || fail_usage "Missing value for --installer-asset"
      [[ "$HAS_INSTALLER_ASSET" -eq 1 ]] && fail_usage "Duplicate argument --installer-asset"
      INSTALLER_ASSET="$2"
      HAS_INSTALLER_ASSET=1
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      fail_usage "Unknown argument: $1"
      ;;
  esac
done

if [[ -z "$RELEASE_CHANNEL" ]]; then
  fail_usage "Missing required argument --release-channel"
fi
if [[ -z "$DIST_DIR" ]]; then
  fail_usage "Missing required argument --dist-dir"
fi
if [[ -z "$VERSION" ]]; then
  fail_usage "Missing required argument --version"
fi
if [[ -z "$TAG" ]]; then
  fail_usage "Missing required argument --tag"
fi

VERSION_RE='^[0-9]+\.[0-9]+\.[0-9]+$'
if [[ ! "$VERSION" =~ $VERSION_RE ]]; then
  fail_usage "Invalid --version '$VERSION': expected x.y.z like 1.1.3"
fi

TAG_RE='^[A-Za-z0-9_.-]+$'
if [[ ! "$TAG" =~ $TAG_RE || "$TAG" == "." || "$TAG" == ".." || "$TAG" == *..* ]]; then
  fail_usage "Invalid --tag '$TAG'"
fi
if [[ "$TAG" != "$VERSION" && "$TAG" != "v$VERSION" ]]; then
  fail_usage "Invalid --tag '$TAG': must equal '$VERSION' or 'v$VERSION'"
fi

if [[ "$HAS_INSTALLER_ASSET" -eq 0 ]]; then
  INSTALLER_ASSET="KeyKeyMac-${VERSION}.pkg"
fi
ASSET_RE='^[A-Za-z0-9_.+-]+$'
if [[ ! "$INSTALLER_ASSET" =~ $ASSET_RE || "$INSTALLER_ASSET" == "." || "$INSTALLER_ASSET" == ".." || "$INSTALLER_ASSET" == *..* ]]; then
  fail_usage "Invalid --installer-asset '$INSTALLER_ASSET': expected a safe filename"
fi

if [[ ! -f "$RELEASE_CHANNEL" ]]; then
  echo "[FAIL] Release config not found or not a regular file: $RELEASE_CHANNEL" >&2
  exit 1
fi
if [[ ! -d "$DIST_DIR" ]]; then
  echo "[FAIL] Dist directory not found: $DIST_DIR" >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "[FAIL] python3 is required for offline release asset verification" >&2
  exit 1
fi
if [[ ! -f "$ROOT_DIR/Tools/generate-release-config.py" ]]; then
  echo "[FAIL] Release config parser not found: Tools/generate-release-config.py" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Strict release-channel config parsing (same parser as the generator).
# ---------------------------------------------------------------------------
CONFIG_INFO=""
if ! CONFIG_INFO="$(python3 - "$ROOT_DIR" "$RELEASE_CHANNEL" <<'PY'
import importlib.util
import os
import sys

sys.dont_write_bytecode = True

root_dir, config_path = sys.argv[1], sys.argv[2]
generator_path = os.path.join(root_dir, "Tools", "generate-release-config.py")
try:
    spec = importlib.util.spec_from_file_location(
        "keykey_generate_release_config", generator_path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load parser from {generator_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = module.parse_config(config_path)
    mode, keys, fingerprints = module.resolve_update_auth(config)
except Exception as exc:  # fail closed on any config/parser problem
    print(f"[FAIL] Invalid release config '{config_path}': {exc}", file=sys.stderr)
    sys.exit(1)

print(f"OWNER\t{config['owner']}")
print(f"REPO\t{config['repo']}")
print(f"MODE\t{mode}")
for key, fingerprint in zip(keys, fingerprints):
    print(f"KEY\t{fingerprint}\t{key}")
PY
)"; then
  exit 1
fi

OWNER=""
REPO=""
UPDATE_AUTH_MODE=""
KEY_FPS=()
KEY_B64S=()
while IFS=$'\t' read -r kind field1 field2; do
  case "$kind" in
    OWNER)
      OWNER="$field1"
      ;;
    REPO)
      REPO="$field1"
      ;;
    MODE)
      UPDATE_AUTH_MODE="$field1"
      ;;
    KEY)
      if [[ -z "$field1" || -z "$field2" ]]; then
        echo "[FAIL] Invalid release config: empty update public key entry" >&2
        exit 1
      fi
      KEY_FPS+=("$field1")
      KEY_B64S+=("$field2")
      ;;
    "")
      ;;
    *)
      echo "[FAIL] Internal error: unexpected config parser output '$kind'" >&2
      exit 1
      ;;
  esac
done <<< "$CONFIG_INFO"

if [[ -z "$OWNER" || -z "$REPO" || -z "$UPDATE_AUTH_MODE" ]]; then
  echo "[FAIL] Invalid release config: missing owner, repo, or update authenticity mode" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Strict SHA-256 manifest and artifact checks.
# ---------------------------------------------------------------------------
MANIFEST_PATH="$DIST_DIR/SHA256SUMS.txt"
INSTALLER_PATH="$DIST_DIR/$INSTALLER_ASSET"

if ! python3 - "$DIST_DIR" "$INSTALLER_ASSET" <<'PY'
import hashlib
import os
import re
import stat
import sys

dist_dir, installer_asset = sys.argv[1], sys.argv[2]
MAX_MANIFEST_BYTES = 1_048_576
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
SAFE_ASSET_RE = re.compile(r"^[A-Za-z0-9_.+-]+$")


def fail(message):
    print(f"[FAIL] Release asset checksum verification failed: {message}", file=sys.stderr)
    sys.exit(1)


def is_safe_asset_name(name):
    if not name or name in (".", ".."):
        return False
    if ".." in name or "/" in name or "\\" in name:
        return False
    return bool(SAFE_ASSET_RE.match(name))


manifest_path = os.path.join(dist_dir, "SHA256SUMS.txt")
try:
    manifest_stat = os.lstat(manifest_path)
except FileNotFoundError:
    fail("missing required manifest asset 'SHA256SUMS.txt' in dist")
except OSError as exc:
    fail(f"cannot inspect manifest asset 'SHA256SUMS.txt': {exc}")
if stat.S_ISLNK(manifest_stat.st_mode):
    fail("manifest asset 'SHA256SUMS.txt' must be a regular non-symlink file")
if not stat.S_ISREG(manifest_stat.st_mode):
    fail("manifest asset 'SHA256SUMS.txt' must be a regular file")
if manifest_stat.st_size == 0:
    fail("manifest asset 'SHA256SUMS.txt' is empty")
if manifest_stat.st_size > MAX_MANIFEST_BYTES:
    fail(f"manifest asset 'SHA256SUMS.txt' exceeds {MAX_MANIFEST_BYTES} bytes")
try:
    with open(manifest_path, "rb") as handle:
        manifest_data = handle.read()
except OSError as exc:
    fail(f"cannot read manifest asset 'SHA256SUMS.txt': {exc}")
if len(manifest_data) > MAX_MANIFEST_BYTES:
    fail(f"manifest asset 'SHA256SUMS.txt' exceeds {MAX_MANIFEST_BYTES} bytes")
if manifest_data.startswith(b"\xef\xbb\xbf"):
    fail("manifest asset 'SHA256SUMS.txt' must not contain a UTF-8 BOM")
if b"\r" in manifest_data:
    fail("manifest asset 'SHA256SUMS.txt' must use LF line endings")
try:
    manifest_data.decode("utf-8")
except UnicodeDecodeError:
    fail("manifest asset 'SHA256SUMS.txt' is not valid UTF-8")

lines = manifest_data.split(b"\n")
if lines and lines[-1] == b"":
    lines.pop()
if not lines:
    fail("manifest asset 'SHA256SUMS.txt' is empty")

entries = {}
for lineno, raw_line in enumerate(lines, start=1):
    if not raw_line or not raw_line.strip():
        fail(f"manifest asset 'SHA256SUMS.txt' contains an empty or whitespace-only line (line {lineno})")
    if len(raw_line) <= 66:
        fail(f"manifest asset 'SHA256SUMS.txt' contains a malformed entry (line {lineno})")
    try:
        digest = raw_line[:64].decode("ascii")
    except UnicodeDecodeError:
        fail(f"manifest asset 'SHA256SUMS.txt' contains a malformed digest (line {lineno})")
    if not DIGEST_RE.match(digest):
        fail(
            f"manifest asset 'SHA256SUMS.txt' contains a malformed digest "
            f"(expected 64 lowercase hex characters, line {lineno})"
        )
    if raw_line[64:66] != b"  ":
        fail(
            f"manifest asset 'SHA256SUMS.txt' entries must use exactly two spaces "
            f"as separator (line {lineno})"
        )
    try:
        name = raw_line[66:].decode("ascii")
    except UnicodeDecodeError:
        fail(f"manifest asset 'SHA256SUMS.txt' contains an unsafe filename (line {lineno})")
    if not is_safe_asset_name(name):
        fail(f"manifest asset 'SHA256SUMS.txt' contains an unsafe filename (line {lineno})")
    if name in entries:
        fail(f"manifest asset 'SHA256SUMS.txt' contains duplicate entries for '{name}'")
    entries[name] = digest

if installer_asset not in entries:
    fail(
        f"manifest asset 'SHA256SUMS.txt' does not list required installer asset "
        f"'{installer_asset}'"
    )

for name, expected_digest in entries.items():
    asset_path = os.path.join(dist_dir, name)
    try:
        asset_stat = os.lstat(asset_path)
    except FileNotFoundError:
        fail(f"missing release asset '{name}' listed in SHA256SUMS.txt")
    except OSError as exc:
        fail(f"cannot inspect release asset '{name}': {exc}")
    if stat.S_ISLNK(asset_stat.st_mode):
        fail(f"release asset '{name}' must be a regular non-symlink file")
    if not stat.S_ISREG(asset_stat.st_mode):
        fail(f"release asset '{name}' must be a regular file")
    hasher = hashlib.sha256()
    try:
        with open(asset_path, "rb") as handle:
            while True:
                chunk = handle.read(1_048_576)
                if not chunk:
                    break
                hasher.update(chunk)
    except OSError as exc:
        fail(f"cannot read release asset '{name}': {exc}")
    actual_digest = hasher.hexdigest()
    if actual_digest != expected_digest:
        fail(
            f"checksum mismatch for release asset '{name}': "
            f"expected {expected_digest}, got {actual_digest}"
        )

print(f"[OK] Release asset checksums verified ({len(entries)} asset(s))")
PY
then
  exit 1
fi

# ---------------------------------------------------------------------------
# Update authenticity mode gate.
# ---------------------------------------------------------------------------
STATEMENT_NAME="KeyKeyMac-UpdateAuth.json"
STATEMENT_PATH="$DIST_DIR/$STATEMENT_NAME"

shopt -s nullglob
AUTH_STATEMENTS=("$DIST_DIR"/KeyKeyMac-UpdateAuth*.json)
shopt -u nullglob

if [[ "$UPDATE_AUTH_MODE" == "unsigned-unkeyed" ]]; then
  if [[ -e "$STATEMENT_PATH" || -L "$STATEMENT_PATH" || "${#AUTH_STATEMENTS[@]}" -gt 0 ]]; then
    echo "[FAIL] Update authenticity verification failed: unsigned-unkeyed config must not publish a statement asset, found ${AUTH_STATEMENTS[*]:-$STATEMENT_PATH}" >&2
    exit 1
  fi
  echo "[NOTICE] Update authenticity mode: unsigned-unkeyed (no update_public_keys configured); in-app updater refuses unverified updates; publish with honest unsigned claims only."
  exit 0
fi

if [[ "$UPDATE_AUTH_MODE" != "project-signed" ]]; then
  echo "[FAIL] Update authenticity verification failed: unknown configured update authenticity mode '$UPDATE_AUTH_MODE'" >&2
  exit 1
fi

if [[ "${#KEY_FPS[@]}" -eq 0 || "${#KEY_FPS[@]}" -ne "${#KEY_B64S[@]}" ]]; then
  echo "[FAIL] Update authenticity verification failed: project-signed mode requires configured update_public_keys entries" >&2
  exit 1
fi

if [[ "${#AUTH_STATEMENTS[@]}" -eq 0 ]]; then
  echo "[FAIL] Update authenticity verification failed: missing required statement asset '$STATEMENT_NAME' in $DIST_DIR" >&2
  exit 1
fi
if [[ "${#AUTH_STATEMENTS[@]}" -ne 1 || "${AUTH_STATEMENTS[0]}" != "$STATEMENT_PATH" ]]; then
  echo "[FAIL] Update authenticity verification failed: expected exactly one statement asset '$STATEMENT_NAME' in $DIST_DIR, found: ${AUTH_STATEMENTS[*]}" >&2
  exit 1
fi
if [[ -L "$STATEMENT_PATH" || ! -f "$STATEMENT_PATH" ]]; then
  echo "[FAIL] Update authenticity verification failed: statement asset '$STATEMENT_NAME' must be a regular non-symlink file" >&2
  exit 1
fi
if [[ ! -s "$STATEMENT_PATH" ]]; then
  echo "[FAIL] Update authenticity verification failed: statement asset '$STATEMENT_NAME' is empty" >&2
  exit 1
fi

# Extract the statement key_fingerprint only to select the configured trusted
# key; the Swift verifier still re-validates canonical form, signature, and all
# bindings fail-closed.
STATEMENT_FINGERPRINT=""
if ! STATEMENT_FINGERPRINT="$(python3 - "$STATEMENT_PATH" <<'PY'
import json
import os
import re
import stat
import sys

path = sys.argv[1]
MAX_STATEMENT_BYTES = 16_384


def fail(message):
    print(f"[FAIL] Update authenticity verification failed: {message}", file=sys.stderr)
    sys.exit(1)


try:
    statement_stat = os.lstat(path)
except OSError as exc:
    fail(f"cannot inspect statement asset 'KeyKeyMac-UpdateAuth.json': {exc}")
if stat.S_ISLNK(statement_stat.st_mode) or not stat.S_ISREG(statement_stat.st_mode):
    fail("statement asset 'KeyKeyMac-UpdateAuth.json' must be a regular non-symlink file")
if statement_stat.st_size <= 0:
    fail("statement asset 'KeyKeyMac-UpdateAuth.json' is empty")
if statement_stat.st_size > MAX_STATEMENT_BYTES:
    fail(f"statement asset 'KeyKeyMac-UpdateAuth.json' exceeds {MAX_STATEMENT_BYTES} bytes")
try:
    with open(path, "rb") as handle:
        raw = handle.read()
except OSError as exc:
    fail(f"cannot read statement asset 'KeyKeyMac-UpdateAuth.json': {exc}")
try:
    parsed = json.loads(raw.decode("utf-8"))
except (UnicodeDecodeError, json.JSONDecodeError):
    fail("statement asset 'KeyKeyMac-UpdateAuth.json' is not valid JSON")
if not isinstance(parsed, dict):
    fail("statement asset 'KeyKeyMac-UpdateAuth.json' must be a JSON object")
fingerprint = parsed.get("key_fingerprint")
if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
    fail("statement asset 'KeyKeyMac-UpdateAuth.json' has an invalid or missing key_fingerprint")
print(fingerprint)
PY
)"; then
  exit 1
fi

MATCHED_FINGERPRINT=""
MATCHED_KEY_B64=""
for idx in "${!KEY_FPS[@]}"; do
  if [[ "${KEY_FPS[$idx]}" == "$STATEMENT_FINGERPRINT" ]]; then
    MATCHED_FINGERPRINT="${KEY_FPS[$idx]}"
    MATCHED_KEY_B64="${KEY_B64S[$idx]}"
    break
  fi
done
if [[ -z "$MATCHED_KEY_B64" ]]; then
  echo "[FAIL] Update authenticity verification failed: statement key_fingerprint '$STATEMENT_FINGERPRINT' is not a configured update_public_keys entry (asset $STATEMENT_NAME)" >&2
  exit 1
fi

SWIFT_TOOL="$ROOT_DIR/Tools/release/keykey-update-auth.swift"
if [[ ! -f "$SWIFT_TOOL" ]]; then
  echo "[FAIL] Update authenticity verification failed: verifier tool not found: Tools/release/keykey-update-auth.swift (asset $STATEMENT_NAME)" >&2
  exit 1
fi
SWIFT_BIN="${SWIFT_BIN:-swift}"
if ! command -v "$SWIFT_BIN" >/dev/null 2>&1; then
  echo "[FAIL] Update authenticity verification failed: Swift toolchain ('$SWIFT_BIN') not found; cannot verify project-signed statement (asset $STATEMENT_NAME)" >&2
  exit 1
fi

VERIFY_RC=0
VERIFY_OUTPUT="$("$SWIFT_BIN" "$SWIFT_TOOL" verify \
  --statement "$STATEMENT_PATH" \
  --public-key-base64 "$MATCHED_KEY_B64" \
  --manifest "$MANIFEST_PATH" \
  --installer "$INSTALLER_PATH" \
  --owner "$OWNER" \
  --repo "$REPO" \
  --tag "$TAG" \
  --version "$VERSION" 2>&1)" || VERIFY_RC=$?
if [[ "$VERIFY_RC" -ne 0 ]]; then
  REASON="$(printf '%s\n' "$VERIFY_OUTPUT" | grep -v '^[[:space:]]*$' | tail -n 1 || true)"
  if [[ -z "$REASON" ]]; then
    REASON="verification tool exited with status $VERIFY_RC"
  fi
  echo "[FAIL] Update authenticity verification failed: $REASON (asset $STATEMENT_NAME)" >&2
  exit 1
fi
if ! grep -q '^\[OK\] Update authenticity statement verified' <<<"$VERIFY_OUTPUT"; then
  echo "[FAIL] Update authenticity verification failed: verification tool returned success without a verification confirmation (asset $STATEMENT_NAME)" >&2
  exit 1
fi

echo "[OK] Update authenticity mode: project-signed (key_fingerprint=$MATCHED_FINGERPRINT, tag=$TAG, installer_asset=$INSTALLER_ASSET)"
exit 0
