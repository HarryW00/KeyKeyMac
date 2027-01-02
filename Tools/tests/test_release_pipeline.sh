#!/usr/bin/env bash
# Fixture tests for the release signing-mode gates and verify-signed-artifacts.sh.
#
# Uses PATH stub tools only; no real Apple credentials or network are touched.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
BUILD_SCRIPT="$ROOT_DIR/Tools/build-macos.sh"
VERIFY_HELPER="$ROOT_DIR/Tools/release/verify-signed-artifacts.sh"

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/kk-release-pipeline.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

FAILURES=0
pass() { echo "[PASS] $1"; }
fail() {
  echo "[FAIL] $1" >&2
  FAILURES=$((FAILURES + 1))
}

# ---------------------------------------------------------------------------
# 1. Build script partial signing configuration validation (fails pre-build)
# ---------------------------------------------------------------------------
run_build_partial_case() {
  local label="$1"
  shift
  local out rc=0
  out="$(env -u APPLE_DEV_ID_APP -u APPLE_DEV_ID_INSTALLER -u APPLE_NOTARY_PROFILE \
    -u APPLE_NOTARY_KEYCHAIN CARGO_BIN=/bin/false "$@" bash "$BUILD_SCRIPT" 2>&1)" || rc=$?
  if [[ "$rc" -eq 0 ]]; then
    fail "build env validation: $label unexpectedly succeeded"
    return
  fi
  if ! grep -q "Partial signing configuration" <<<"$out"; then
    printf '%s\n' "$out" >&2
    fail "build env validation: $label missing partial-config error"
    return
  fi
  if grep -q "SUPER_SECRET_SENTINEL" <<<"$out"; then
    fail "build env validation: $label echoed a secret value"
    return
  fi
  pass "build env validation: $label fails closed"
}

run_build_partial_case "app identity only" APPLE_DEV_ID_APP=SUPER_SECRET_SENTINEL
run_build_partial_case "app+installer only" APPLE_DEV_ID_APP=a APPLE_DEV_ID_INSTALLER=b
run_build_partial_case "notary keychain only" APPLE_NOTARY_KEYCHAIN=some-keychain
run_build_partial_case "installer+profile only" APPLE_DEV_ID_INSTALLER=b APPLE_NOTARY_PROFILE=p

# ---------------------------------------------------------------------------
# 2. verify-signed-artifacts.sh stub-tool tests
# ---------------------------------------------------------------------------
STUB_BIN="$TMP_DIR/stub-bin"
mkdir -p "$STUB_BIN"
STUB_LOG="$TMP_DIR/stub.log"

cat > "$STUB_BIN/codesign" <<'EOF'
#!/usr/bin/env bash
if [[ -n "${STUB_LOG:-}" ]]; then printf 'codesign %s\n' "$*" >> "$STUB_LOG"; fi
if [[ "${1:-}" == "-dv" ]]; then
  if [[ "${STUB_CODESIGN_NO_RUNTIME:-0}" == "1" ]]; then
    echo "CodeDirectory v=20400 flags=0x0(none) hashes=1+3"
  else
    echo "CodeDirectory v=20400 flags=0x10000(runtime) hashes=1+3"
  fi
  exit "${STUB_CODESIGN_RC:-0}"
fi
exit "${STUB_CODESIGN_RC:-0}"
EOF

cat > "$STUB_BIN/pkgutil" <<'EOF'
#!/usr/bin/env bash
if [[ -n "${STUB_LOG:-}" ]]; then printf 'pkgutil %s\n' "$*" >> "$STUB_LOG"; fi
if [[ "${STUB_PKGUTIL_NO_IDENTITY:-0}" == "1" ]]; then
  echo "Status: signed package; signer: Ad-hoc Test"
else
  echo "Status: signed package; signer: Developer ID Installer: Test (TEAM)"
fi
exit "${STUB_PKGUTIL_RC:-0}"
EOF

cat > "$STUB_BIN/xcrun" <<'EOF'
#!/usr/bin/env bash
if [[ -n "${STUB_LOG:-}" ]]; then printf 'xcrun %s\n' "$*" >> "$STUB_LOG"; fi
if [[ "${1:-}" == "stapler" ]]; then
  exit "${STUB_STAPLER_RC:-0}"
fi
if [[ "${1:-}" == "notarytool" ]]; then
  case "${2:-}" in
    submit)
      if [[ "${STUB_NOTARY_SUBMIT_RC:-0}" != "0" ]]; then
        echo "notarytool submit failed" >&2
        exit "${STUB_NOTARY_SUBMIT_RC}"
      fi
      if [[ "${STUB_NOTARY_STATUS:-Accepted}" == "Accepted" ]]; then
        echo '{"status":"Accepted","id":"sub-123"}'
      else
        echo '{"status":"Invalid","id":"sub-123"}'
      fi
      exit 0
      ;;
    log)
      echo '{"issues":[]}'
      exit "${STUB_NOTARY_LOG_RC:-0}"
      ;;
  esac
fi
exit 0
EOF

cat > "$STUB_BIN/productsign" <<'EOF'
#!/usr/bin/env bash
if [[ -n "${STUB_LOG:-}" ]]; then printf 'productsign %s\n' "$*" >> "$STUB_LOG"; fi
if [[ "${STUB_PRODUCTSIGN_RC:-0}" != "0" ]]; then exit "${STUB_PRODUCTSIGN_RC}"; fi
out="${@: -1}"
in="${@: -2:1}"
cp "$in" "$out"
exit 0
EOF

cat > "$STUB_BIN/spctl" <<'EOF'
#!/usr/bin/env bash
if [[ -n "${STUB_LOG:-}" ]]; then printf 'spctl %s\n' "$*" >> "$STUB_LOG"; fi
exit "${STUB_SPCTL_RC:-0}"
EOF

chmod +x "$STUB_BIN/codesign" "$STUB_BIN/pkgutil" "$STUB_BIN/xcrun" "$STUB_BIN/spctl" "$STUB_BIN/productsign"

ART_DIR="$TMP_DIR/artifacts"
mkdir -p "$ART_DIR/KeyKey.app" "$ART_DIR/KeyKeyPreferences.app"
PKG="$ART_DIR/KeyKeyMac-1.1.3.pkg"
DMG="$ART_DIR/KeyKeyMac-1.1.3-Universal.dmg"
printf 'dummy-pkg-bytes' > "$PKG"
printf 'dummy-dmg-bytes' > "$DMG"

run_verify() {
  local log_file="$1"
  local mode="$2"
  shift 2
  : > "$log_file"
  local rc=0
  env STUB_LOG="$log_file" PATH="$STUB_BIN:$PATH" "$@" \
    "$VERIFY_HELPER" --mode "$mode" \
      --pkg "$PKG" \
      --dmg "$DMG" \
      --app-bundle "$ART_DIR/KeyKey.app" \
      --prefs-bundle "$ART_DIR/KeyKeyPreferences.app" \
      > "$TMP_DIR/verify.out" 2>&1 || rc=$?
  return "$rc"
}

# Signed success.
LOG="$TMP_DIR/signed-success.log"
if run_verify "$LOG" signed; then
  if grep -q "codesign --verify --deep --strict --verbose=2 $ART_DIR/KeyKeyPreferences.app" "$LOG" &&
     grep -q "codesign --verify --deep --strict --verbose=2 $ART_DIR/KeyKey.app" "$LOG" &&
     grep -q "codesign -dv --verbose=4 $ART_DIR/KeyKeyPreferences.app" "$LOG" &&
     grep -q "codesign -dv --verbose=4 $ART_DIR/KeyKey.app" "$LOG" &&
     grep -q "pkgutil --check-signature $PKG" "$LOG" &&
     grep -q "xcrun stapler validate $PKG" "$LOG" &&
     grep -q "xcrun stapler validate $DMG" "$LOG" &&
     grep -q "spctl --assess --type install --verbose=4 $PKG" "$LOG" &&
     grep -q "spctl --assess --type open --context context:primary-signature --verbose=4 $DMG" "$LOG" &&
     grep -q "codesign --verify --verbose=2 $DMG" "$LOG" &&
     grep -q "\[PASS\] Signed artifact verification passed (pkg + dmg)" "$TMP_DIR/verify.out"; then
    pass "signed success runs bundle/pkg/dmg verification commands"
  else
    cat "$LOG" >&2
    cat "$TMP_DIR/verify.out" >&2
    fail "signed success missing expected verification command"
  fi
else
  cat "$TMP_DIR/verify.out" >&2
  fail "signed success returned nonzero"
fi

assert_signed_failure() {
  local label="$1"
  shift
  local log="$TMP_DIR/fail-${label}.log"
  if run_verify "$log" signed "$@"; then
    fail "signed failure '$label' unexpectedly succeeded"
    return
  fi
  if ! grep -q "\[FAIL\] Signed artifact verification failed" "$TMP_DIR/verify.out"; then
    cat "$TMP_DIR/verify.out" >&2
    fail "signed failure '$label' missing [FAIL] message"
    return
  fi
  pass "signed failure '$label' fails closed"
}

assert_signed_failure "pkgutil-rc1" STUB_PKGUTIL_RC=1
assert_signed_failure "pkgutil-adhoc" STUB_PKGUTIL_NO_IDENTITY=1
assert_signed_failure "stapler-rc1" STUB_STAPLER_RC=1
assert_signed_failure "spctl-rc1" STUB_SPCTL_RC=1
assert_signed_failure "codesign-rc1" STUB_CODESIGN_RC=1
assert_signed_failure "codesign-no-runtime" STUB_CODESIGN_NO_RUNTIME=1

# Unsigned skips all signing tools even when every stub would fail.
LOG="$TMP_DIR/unsigned.log"
: > "$LOG"
set +e
STUB_LOG="$LOG" PATH="$STUB_BIN:$PATH" \
  STUB_CODESIGN_RC=1 STUB_PKGUTIL_RC=1 STUB_STAPLER_RC=1 STUB_SPCTL_RC=1 \
  "$VERIFY_HELPER" --mode unsigned --pkg "$PKG" --dmg "$DMG" \
  --app-bundle "$ART_DIR/KeyKey.app" --prefs-bundle "$ART_DIR/KeyKeyPreferences.app" \
  > "$TMP_DIR/verify-unsigned.out" 2>&1
rc=$?
set -e
if [[ "$rc" -eq 0 ]] &&
   grep -q "\[UNSIGNED\] Skipping signature/notarization/stapling/Gatekeeper checks" "$TMP_DIR/verify-unsigned.out" &&
   [[ ! -s "$LOG" ]]; then
  pass "unsigned mode skips all signing tools and emits notice"
else
  cat "$TMP_DIR/verify-unsigned.out" >&2
  cat "$LOG" >&2
  fail "unsigned mode did not skip signing tools cleanly (rc=$rc)"
fi

# Invalid mode / missing artifact validation.
if "$VERIFY_HELPER" --mode bogus --pkg "$PKG" --dmg "$DMG" >/dev/null 2>&1; then
  fail "invalid --mode unexpectedly succeeded"
else
  pass "invalid --mode fails closed"
fi
if "$VERIFY_HELPER" --mode unsigned --pkg "$ART_DIR/missing.pkg" --dmg "$DMG" >/dev/null 2>&1; then
  fail "missing pkg unexpectedly succeeded"
else
  pass "missing pkg fails validation"
fi
: > "$ART_DIR/empty.pkg"
if "$VERIFY_HELPER" --mode unsigned --pkg "$ART_DIR/empty.pkg" --dmg "$DMG" >/dev/null 2>&1; then
  fail "empty pkg unexpectedly succeeded"
else
  pass "empty pkg fails validation"
fi

# Expected signing class marker consistency (P-SIGN-01 honest mode labels).
MARKER_ADHOC="$TMP_DIR/expected-adhoc.txt"
MARKER_DEV="$TMP_DIR/expected-developer-id.txt"
printf 'adhoc\n' > "$MARKER_ADHOC"
printf 'developer-id\n' > "$MARKER_DEV"

LOG="$TMP_DIR/marker-unsigned.log"
: > "$LOG"
set +e
STUB_LOG="$LOG" PATH="$STUB_BIN:$PATH" STUB_CODESIGN_RC=1 STUB_PKGUTIL_RC=1 STUB_STAPLER_RC=1 STUB_SPCTL_RC=1 \
  "$VERIFY_HELPER" --mode unsigned --pkg "$PKG" --dmg "$DMG" \
  --expected-signing-class-file "$MARKER_ADHOC" \
  > "$TMP_DIR/marker-unsigned.out" 2>&1
rc=$?
set -e
if [[ "$rc" -eq 0 ]] &&
   grep -q "expected-signing-class marker matches mode (adhoc)" "$TMP_DIR/marker-unsigned.out" &&
   grep -q "\[UNSIGNED\] Skipping signature/notarization/stapling/Gatekeeper checks" "$TMP_DIR/marker-unsigned.out" &&
   [[ ! -s "$LOG" ]]; then
  pass "unsigned mode + adhoc marker passes honestly without signing tools"
else
  cat "$TMP_DIR/marker-unsigned.out" >&2
  cat "$LOG" >&2
  fail "unsigned mode + adhoc marker check (rc=$rc)"
fi

LOG="$TMP_DIR/marker-signed.log"
: > "$LOG"
if env STUB_LOG="$LOG" PATH="$STUB_BIN:$PATH" "$VERIFY_HELPER" --mode signed \
     --pkg "$PKG" --dmg "$DMG" \
     --app-bundle "$ART_DIR/KeyKey.app" --prefs-bundle "$ART_DIR/KeyKeyPreferences.app" \
     --expected-signing-class-file "$MARKER_DEV" \
     > "$TMP_DIR/marker-signed.out" 2>&1 &&
   grep -q "expected-signing-class marker matches mode (developer-id)" "$TMP_DIR/marker-signed.out" &&
   grep -q "\[PASS\] Signed artifact verification passed (pkg + dmg)" "$TMP_DIR/marker-signed.out"; then
  pass "signed mode + developer-id marker passes after full verification"
else
  cat "$TMP_DIR/marker-signed.out" >&2
  cat "$LOG" >&2
  fail "signed mode + developer-id marker check"
fi

assert_marker_failure() {
  local label="$1"
  local mode="$2"
  local marker="$3"
  local out="$TMP_DIR/marker-fail-${label}.out"
  if env STUB_LOG="$TMP_DIR/marker-fail-${label}.log" PATH="$STUB_BIN:$PATH" "$VERIFY_HELPER" --mode "$mode" \
       --pkg "$PKG" --dmg "$DMG" \
       --app-bundle "$ART_DIR/KeyKey.app" --prefs-bundle "$ART_DIR/KeyKeyPreferences.app" \
       --expected-signing-class-file "$marker" > "$out" 2>&1; then
    fail "marker failure '$label' unexpectedly succeeded"
    return
  fi
  if ! grep -q "\[FAIL\] Expected signing class marker" "$out"; then
    cat "$out" >&2
    fail "marker failure '$label' missing fail-closed diagnostic"
    return
  fi
  if [[ "$mode" == "unsigned" ]] && grep -q "\[UNSIGNED\]" "$out"; then
    cat "$out" >&2
    fail "marker failure '$label' emitted unsigned notice despite mismatch"
    return
  fi
  if [[ "$mode" == "signed" ]] && grep -q "\[PASS\] Signed artifact verification passed" "$out"; then
    cat "$out" >&2
    fail "marker failure '$label' claimed signed pass despite mismatch"
    return
  fi
  pass "marker failure '$label' fails closed"
}

assert_marker_failure "signed-with-adhoc-marker" signed "$MARKER_ADHOC"
assert_marker_failure "unsigned-with-developer-id-marker" unsigned "$MARKER_DEV"
assert_marker_failure "signed-missing-marker" signed "$TMP_DIR/missing-marker.txt"
assert_marker_failure "unsigned-missing-marker" unsigned "$TMP_DIR/missing-marker.txt"

mkdir -p "$TMP_DIR/marker-dir"
printf 'developer-id\n' > "$TMP_DIR/marker-dir/real.txt"
ln -s "$TMP_DIR/marker-dir/real.txt" "$TMP_DIR/marker-symlink.txt"
assert_marker_failure "signed-symlink-marker" signed "$TMP_DIR/marker-symlink.txt"

# Static honesty check: build script derives pkg marker from SIGNED_MODE.
if grep -q 'EXPECTED_MARKER_CLASS="developer-id"' "$BUILD_SCRIPT" &&
   grep -q 'EXPECTED_MARKER_CLASS="adhoc"' "$BUILD_SCRIPT" &&
   grep -q 'expected-signing-class.txt' "$BUILD_SCRIPT" &&
   grep -q -- '--expected-signing-class-file' "$BUILD_SCRIPT"; then
  pass "build-macos.sh derives and verifies expected-signing-class marker from SIGNED_MODE"
else
  fail "build-macos.sh missing expected-signing-class marker wiring"
fi


# ---------------------------------------------------------------------------
# 3. sign-installer.sh and notarize-and-staple.sh fail-closed helper tests
# ---------------------------------------------------------------------------
SIGN_HELPER="$ROOT_DIR/Tools/release/sign-installer.sh"
NOTARY_HELPER="$ROOT_DIR/Tools/release/notarize-and-staple.sh"

# Static wiring checks: build-macos.sh uses the helpers and cleans stale dist artifacts.
if grep -q 'Tools/release/sign-installer.sh' "$BUILD_SCRIPT" &&
   grep -q 'Tools/release/notarize-and-staple.sh' "$BUILD_SCRIPT" &&
   grep -q 'rm -f "$DIST_DIR"/KeyKeyMac-\*.pkg' "$BUILD_SCRIPT" &&
   grep -q 'KeyKeyMac-UpdateAuth.json' "$BUILD_SCRIPT"; then
  pass "build-macos.sh wires signing helpers and pre-package dist cleanup"
else
  fail "build-macos.sh missing helper wiring or stale dist cleanup"
fi

HELPER_IN="$TMP_DIR/helper-unsigned.pkg"
HELPER_OUT="$TMP_DIR/helper-signed.pkg"
HELPER_WORK="$TMP_DIR/notary-work"
printf 'unsigned-pkg-bytes' > "$HELPER_IN"
rm -f "$HELPER_OUT"
LOG="$TMP_DIR/productsign-success.log"
if STUB_LOG="$LOG" PATH="$STUB_BIN:$PATH" bash "$SIGN_HELPER" \
     --identity "Developer ID Installer: Test (TEAM)" \
     --input "$HELPER_IN" --output "$HELPER_OUT" > "$TMP_DIR/sign.out" 2>&1 &&
   [[ -s "$HELPER_OUT" ]] &&
   cmp -s "$HELPER_IN" "$HELPER_OUT" &&
   grep -q "productsign --timestamp --sign Developer ID Installer: Test (TEAM) $HELPER_IN $HELPER_OUT" "$LOG"; then
  pass "sign-installer signs package and preserves payload"
else
  cat "$TMP_DIR/sign.out" >&2
  fail "sign-installer success path"
fi

rm -f "$HELPER_OUT"
if STUB_PRODUCTSIGN_RC=1 PATH="$STUB_BIN:$PATH" bash "$SIGN_HELPER" \
     --identity "Developer ID Installer: Test (TEAM)" \
     --input "$HELPER_IN" --output "$HELPER_OUT" >/dev/null 2>&1 || [[ -e "$HELPER_OUT" ]]; then
  fail "sign-installer productsign failure did not fail closed"
else
  pass "sign-installer productsign failure fails closed with no output"
fi

if PATH="$STUB_BIN:$PATH" bash "$SIGN_HELPER" \
     --identity "Developer ID Installer: Test (TEAM)" \
     --input "$TMP_DIR/missing.pkg" --output "$TMP_DIR/never.pkg" >/dev/null 2>&1; then
  fail "sign-installer missing input unexpectedly succeeded"
else
  pass "sign-installer missing input fails closed"
fi

HELPER_ALIAS="$TMP_DIR/helper-alias.pkg"
ln -f "$HELPER_IN" "$HELPER_ALIAS"
if PATH="$STUB_BIN:$PATH" bash "$SIGN_HELPER" \
     --identity "Developer ID Installer: Test (TEAM)" \
     --input "$HELPER_IN" --output "$HELPER_ALIAS" >/dev/null 2>&1; then
  fail "sign-installer aliased output unexpectedly succeeded"
elif ! cmp -s "$HELPER_IN" "$HELPER_ALIAS"; then
  fail "sign-installer aliased output modified input"
else
  pass "sign-installer rejects aliased input/output without deleting input"
fi

NOTARY_ART="$TMP_DIR/notary-artifact.pkg"
printf 'artifact-bytes' > "$NOTARY_ART"

run_notary() {
  local out="$1"
  shift
  env PATH="$STUB_BIN:$PATH" "$@" bash "$NOTARY_HELPER" \
    --artifact "$NOTARY_ART" --profile "test-profile" --work-dir "$HELPER_WORK" \
    > "$out" 2>&1
}

LOG="$TMP_DIR/notary-success.log"
: > "$LOG"
if STUB_LOG="$LOG" run_notary "$TMP_DIR/notary-ok.out" && \
   grep -q "xcrun notarytool submit $NOTARY_ART --keychain-profile test-profile --wait --timeout 1h --output-format json" "$LOG" && \
   grep -q "xcrun stapler staple $NOTARY_ART" "$LOG" && \
   grep -q "xcrun stapler validate $NOTARY_ART" "$LOG" && \
   grep -q "\[PASS\] Notarization stapled and validated" "$TMP_DIR/notary-ok.out"; then
  pass "notarize-and-staple accepted path submits, staples, and validates"
else
  cat "$TMP_DIR/notary-ok.out" >&2
  cat "$LOG" >&2
  fail "notarize-and-staple accepted path"
fi

LOG="$TMP_DIR/notary-keychain.log"
: > "$LOG"
if STUB_LOG="$LOG" PATH="$STUB_BIN:$PATH" bash "$NOTARY_HELPER" \
     --artifact "$NOTARY_ART" --profile "test-profile" --work-dir "$HELPER_WORK" \
     --keychain "/tmp/test-keychain-db" > "$TMP_DIR/notary-kc.out" 2>&1 &&
   grep -q -- "--keychain /tmp/test-keychain-db" "$LOG"; then
  pass "notarize-and-staple forwards optional --keychain"
else
  cat "$TMP_DIR/notary-kc.out" >&2
  fail "notarize-and-staple --keychain forwarding"
fi

if STUB_NOTARY_STATUS=Invalid run_notary "$TMP_DIR/notary-reject.out"; then
  fail "notarize-and-staple Invalid status unexpectedly succeeded"
elif grep -q "Notarization not accepted" "$TMP_DIR/notary-reject.out"; then
  pass "notarize-and-staple rejects non-Accepted status"
else
  cat "$TMP_DIR/notary-reject.out" >&2
  fail "notarize-and-staple rejection missing diagnostic"
fi

if STUB_NOTARY_SUBMIT_RC=7 run_notary "$TMP_DIR/notary-submit-rc.out"; then
  fail "notarize-and-staple submit rc failure unexpectedly succeeded"
elif grep -q "notarytool submit failed" "$TMP_DIR/notary-submit-rc.out"; then
  pass "notarize-and-staple fails on notarytool submit exit error"
else
  cat "$TMP_DIR/notary-submit-rc.out" >&2
  fail "notarize-and-staple submit failure missing diagnostic"
fi

if STUB_STAPLER_RC=1 run_notary "$TMP_DIR/notary-staple.out"; then
  fail "notarize-and-staple missing staple unexpectedly succeeded"
else
  pass "notarize-and-staple fails closed when stapling/validation fails"
fi

if STUB_NOTARY_LOG_RC=1 run_notary "$TMP_DIR/notary-log-warn.out" &&
   grep -q "Could not fetch notarization log" "$TMP_DIR/notary-log-warn.out"; then
  pass "notarize-and-staple log retrieval failure warns without blocking accepted staple"
else
  cat "$TMP_DIR/notary-log-warn.out" >&2
  fail "notarize-and-staple log warning path"
fi

if PATH="$STUB_BIN:$PATH" bash "$NOTARY_HELPER" \
     --artifact "$TMP_DIR/missing-artifact.pkg" --profile p --work-dir "$HELPER_WORK" >/dev/null 2>&1; then
  fail "notarize-and-staple missing artifact unexpectedly succeeded"
else
  pass "notarize-and-staple missing artifact fails closed"
fi

# ---------------------------------------------------------------------------
# 4. verify-release-assets.sh offline release-asset authenticity gate
# ---------------------------------------------------------------------------
GATE="$ROOT_DIR/Tools/release/verify-release-assets.sh"
AUTH_TOOL="$ROOT_DIR/Tools/release/keykey-update-auth.swift"
GATE_OWNER="example-org"
GATE_REPO="ExampleRepo"
GATE_VERSION="1.2.3"
GATE_TAG="v1.2.3"
GATE_INSTALLER="KeyKeyMac-1.2.3.pkg"
GATE_DMG="KeyKeyMac-1.2.3-Universal.dmg"

write_channel_config() {
  local path="$1"
  local owner="$2"
  local repo="$3"
  local keys="${4:-}"
  {
    printf '# release channel fixture\n'
    printf 'owner=%s\n' "$owner"
    printf 'repo=%s\n' "$repo"
    if [[ -n "$keys" ]]; then
      printf 'update_public_keys=%s\n' "$keys"
    fi
  } > "$path"
}

make_dist_case() {
  local dir="$1"
  local version="$2"
  mkdir -p "$dir"
  printf 'installer-bytes-%s\n' "$version" > "$dir/KeyKeyMac-${version}.pkg"
  printf 'dmg-bytes-%s\n' "$version" > "$dir/KeyKeyMac-${version}-Universal.dmg"
  (
    cd "$dir"
    shasum -a 256 "KeyKeyMac-${version}.pkg" "KeyKeyMac-${version}-Universal.dmg" > SHA256SUMS.txt
  )
}

run_gate() {
  local out="$1"
  shift
  local rc=0
  "$GATE" "$@" > "$out" 2>&1 || rc=$?
  return "$rc"
}

assert_gate_fails_with() {
  local label="$1"
  local pattern="$2"
  shift 2
  local out="$TMP_DIR/gate-fail-${label}.out"
  if run_gate "$out" "$@"; then
    cat "$out" >&2
    fail "gate failure '$label' unexpectedly succeeded"
    return
  fi
  if ! grep -qF -- "$pattern" "$out"; then
    cat "$out" >&2
    fail "gate failure '$label' missing diagnostic '$pattern'"
    return
  fi
  pass "gate failure '$label' fails closed"
}

BASE_SIGNED="$TMP_DIR/gate-signed"
copy_signed_case() {
  local dst="$1"
  rm -rf "$dst"
  cp -R "$BASE_SIGNED" "$dst"
  rm -f "$dst/out.txt" "$dst/sign.out"
}

sign_case_statement() {
  local case_dir="$1"
  local statement_out="$2"
  local sign_key="$3"
  local sign_owner="$4"
  local sign_repo="$5"
  local sign_tag="$6"
  local sign_version="$7"
  swift "$AUTH_TOOL" sign \
    --key "$sign_key" \
    --owner "$sign_owner" \
    --repo "$sign_repo" \
    --tag "$sign_tag" \
    --version "$sign_version" \
    --installer-asset "$GATE_INSTALLER" \
    --sums "$case_dir/dist/SHA256SUMS.txt" \
    --installer-file "$case_dir/dist/$GATE_INSTALLER" \
    --output "$statement_out"
}

if [[ ! -x "$GATE" ]]; then
  fail "verify-release-assets.sh missing or not executable"
fi

# 4.1 Unsigned-unkeyed config with valid checksums and no statement succeeds.
UNSIGNED_CASE="$TMP_DIR/gate-unsigned"
mkdir -p "$UNSIGNED_CASE"
write_channel_config "$UNSIGNED_CASE/release-channel.conf" "$GATE_OWNER" "$GATE_REPO"
make_dist_case "$UNSIGNED_CASE/dist" "$GATE_VERSION"
if run_gate "$UNSIGNED_CASE/out.txt" \
    --release-channel "$UNSIGNED_CASE/release-channel.conf" \
    --dist-dir "$UNSIGNED_CASE/dist" \
    --version "$GATE_VERSION" \
    --tag "$GATE_TAG"; then
  if grep -qF "[NOTICE] Update authenticity mode: unsigned-unkeyed (no update_public_keys configured); in-app updater refuses unverified updates; publish with honest unsigned claims only." "$UNSIGNED_CASE/out.txt" &&
     ! grep -q "project-signed" "$UNSIGNED_CASE/out.txt" &&
     grep -qF "[OK] Release asset checksums verified (2 asset(s))" "$UNSIGNED_CASE/out.txt"; then
    pass "gate: unsigned config with valid checksums and no statement succeeds with honest notice"
  else
    cat "$UNSIGNED_CASE/out.txt" >&2
    fail "gate: unsigned success output missing expected honest notice"
  fi
else
  cat "$UNSIGNED_CASE/out.txt" >&2
  fail "gate: unsigned config with valid artifacts unexpectedly failed"
fi

# 4.2 Unsigned-unkeyed config with an unexpected statement asset fails closed.
UNSIGNED_STATEMENT_CASE="$TMP_DIR/gate-unsigned-statement"
mkdir -p "$UNSIGNED_STATEMENT_CASE"
write_channel_config "$UNSIGNED_STATEMENT_CASE/release-channel.conf" "$GATE_OWNER" "$GATE_REPO"
make_dist_case "$UNSIGNED_STATEMENT_CASE/dist" "$GATE_VERSION"
printf '{}\n' > "$UNSIGNED_STATEMENT_CASE/dist/KeyKeyMac-UpdateAuth.json"
assert_gate_fails_with "unsigned-unexpected-statement" \
  "unsigned-unkeyed config must not publish a statement asset" \
  --release-channel "$UNSIGNED_STATEMENT_CASE/release-channel.conf" \
  --dist-dir "$UNSIGNED_STATEMENT_CASE/dist" \
  --version "$GATE_VERSION" \
  --tag "$GATE_TAG"

# 4.3 Malformed config / missing config / missing dist / malformed arguments.
MALFORMED_CONFIG_CASE="$TMP_DIR/gate-malformed-config"
mkdir -p "$MALFORMED_CONFIG_CASE"
write_channel_config "$MALFORMED_CONFIG_CASE/release-channel.conf" "$GATE_OWNER" "$GATE_REPO" "not-base64!"
make_dist_case "$MALFORMED_CONFIG_CASE/dist" "$GATE_VERSION"
assert_gate_fails_with "malformed-config" "Invalid release config" \
  --release-channel "$MALFORMED_CONFIG_CASE/release-channel.conf" \
  --dist-dir "$MALFORMED_CONFIG_CASE/dist" \
  --version "$GATE_VERSION" \
  --tag "$GATE_TAG"

assert_gate_fails_with "missing-config" "Release config not found" \
  --release-channel "$TMP_DIR/gate-no-such.conf" \
  --dist-dir "$UNSIGNED_CASE/dist" \
  --version "$GATE_VERSION" \
  --tag "$GATE_TAG"

assert_gate_fails_with "missing-dist" "Dist directory not found" \
  --release-channel "$UNSIGNED_CASE/release-channel.conf" \
  --dist-dir "$TMP_DIR/gate-no-such-dir" \
  --version "$GATE_VERSION" \
  --tag "$GATE_TAG"

assert_gate_fails_with "missing-version-arg" "Missing required argument --version" \
  --release-channel "$UNSIGNED_CASE/release-channel.conf" \
  --dist-dir "$UNSIGNED_CASE/dist" \
  --tag "$GATE_TAG"

assert_gate_fails_with "unknown-arg" "Unknown argument: --bogus" \
  --release-channel "$UNSIGNED_CASE/release-channel.conf" \
  --dist-dir "$UNSIGNED_CASE/dist" \
  --version "$GATE_VERSION" \
  --tag "$GATE_TAG" \
  --bogus value

assert_gate_fails_with "invalid-version" "Invalid --version" \
  --release-channel "$UNSIGNED_CASE/release-channel.conf" \
  --dist-dir "$UNSIGNED_CASE/dist" \
  --version "1.2" \
  --tag "v1.2"

assert_gate_fails_with "tag-mismatch" "Invalid --tag" \
  --release-channel "$UNSIGNED_CASE/release-channel.conf" \
  --dist-dir "$UNSIGNED_CASE/dist" \
  --version "$GATE_VERSION" \
  --tag "v9.9.9"

assert_gate_fails_with "unsafe-installer-asset" "Invalid --installer-asset" \
  --release-channel "$UNSIGNED_CASE/release-channel.conf" \
  --dist-dir "$UNSIGNED_CASE/dist" \
  --version "$GATE_VERSION" \
  --tag "$GATE_TAG" \
  --installer-asset "../evil.pkg"

# 4.4 Configured-key (project-signed) fixtures using ephemeral temp keys.
KEY_DIR="$TMP_DIR/gate-keys"
mkdir -p "$KEY_DIR"
KEY_FILE="$KEY_DIR/update.key"
KEYGEN_RC=0
KEYGEN_OUT="$TMP_DIR/gate-keygen.out"
swift "$AUTH_TOOL" keygen --key "$KEY_FILE" > "$KEYGEN_OUT" 2>&1 || KEYGEN_RC=$?
PUBLIC_KEY_B64="$(sed -n 's/^public_key_base64=//p' "$KEYGEN_OUT" | head -n 1)"
KEY_FINGERPRINT="$(sed -n 's/^key_fingerprint=//p' "$KEYGEN_OUT" | head -n 1)"
if [[ "$KEYGEN_RC" -ne 0 || -z "$PUBLIC_KEY_B64" || -z "$KEY_FINGERPRINT" ]]; then
  cat "$KEYGEN_OUT" >&2
  fail "gate: keygen fixture setup failed (rc=$KEYGEN_RC)"
else
  mkdir -p "$BASE_SIGNED/dist"
  write_channel_config "$BASE_SIGNED/release-channel.conf" "$GATE_OWNER" "$GATE_REPO" "$PUBLIC_KEY_B64"
  make_dist_case "$BASE_SIGNED/dist" "$GATE_VERSION"
  SIGN_RC=0
  sign_case_statement "$BASE_SIGNED" "$BASE_SIGNED/dist/KeyKeyMac-UpdateAuth.json" \
    "$KEY_FILE" "$GATE_OWNER" "$GATE_REPO" "$GATE_TAG" "$GATE_VERSION" \
    > "$BASE_SIGNED/sign.out" 2>&1 || SIGN_RC=$?
  if [[ "$SIGN_RC" -ne 0 ]]; then
    cat "$BASE_SIGNED/sign.out" >&2
    fail "gate: fixture statement signing failed (rc=$SIGN_RC)"
  fi

  if [[ -s "$BASE_SIGNED/dist/KeyKeyMac-UpdateAuth.json" ]]; then
    # 4.4.1 Valid statement with configured key verifies project-signed mode.
    if run_gate "$BASE_SIGNED/out.txt" \
        --release-channel "$BASE_SIGNED/release-channel.conf" \
        --dist-dir "$BASE_SIGNED/dist" \
        --version "$GATE_VERSION" \
        --tag "$GATE_TAG" \
        --installer-asset "$GATE_INSTALLER"; then
      if grep -qF "[OK] Update authenticity mode: project-signed (key_fingerprint=$KEY_FINGERPRINT, tag=$GATE_TAG, installer_asset=$GATE_INSTALLER)" "$BASE_SIGNED/out.txt" &&
         grep -qF "[OK] Release asset checksums verified (2 asset(s))" "$BASE_SIGNED/out.txt"; then
        pass "gate: configured key with valid statement verifies project-signed release"
      else
        cat "$BASE_SIGNED/out.txt" >&2
        fail "gate: project-signed success output missing expected mode/fingerprint line"
      fi
    else
      cat "$BASE_SIGNED/out.txt" >&2
      fail "gate: configured key with valid statement unexpectedly failed"
    fi

    # 4.4.2 Missing statement.
    CASE="$TMP_DIR/gate-missing-statement"
    copy_signed_case "$CASE"
    rm -f "$CASE/dist/KeyKeyMac-UpdateAuth.json"
    assert_gate_fails_with "missing-statement" \
      "missing required statement asset 'KeyKeyMac-UpdateAuth.json'" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.3 Empty statement.
    CASE="$TMP_DIR/gate-empty-statement"
    copy_signed_case "$CASE"
    : > "$CASE/dist/KeyKeyMac-UpdateAuth.json"
    assert_gate_fails_with "empty-statement" \
      "statement asset 'KeyKeyMac-UpdateAuth.json' is empty" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.4 Symlinked statement asset.
    CASE="$TMP_DIR/gate-symlink-statement"
    copy_signed_case "$CASE"
    rm -f "$CASE/dist/KeyKeyMac-UpdateAuth.json"
    ln -s "$BASE_SIGNED/dist/KeyKeyMac-UpdateAuth.json" "$CASE/dist/KeyKeyMac-UpdateAuth.json"
    assert_gate_fails_with "symlink-statement" \
      "must be a regular non-symlink file" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.5 Extra/duplicate statement asset.
    CASE="$TMP_DIR/gate-duplicate-statement"
    copy_signed_case "$CASE"
    cp "$CASE/dist/KeyKeyMac-UpdateAuth.json" "$CASE/dist/KeyKeyMac-UpdateAuth-extra.json"
    assert_gate_fails_with "duplicate-statement" \
      "expected exactly one statement asset 'KeyKeyMac-UpdateAuth.json'" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.6 Tampered signature bytes (bit flip in canonical statement).
    CASE="$TMP_DIR/gate-tampered-signature"
    copy_signed_case "$CASE"
    python3 - "$CASE/dist/KeyKeyMac-UpdateAuth.json" <<'PY'
import sys

path = sys.argv[1]
with open(path, "rb") as handle:
    data = handle.read()
marker = b'"signature":"'
index = data.index(marker) + len(marker)
replacement = b"B" if data[index : index + 1] != b"B" else b"C"
with open(path, "wb") as handle:
    handle.write(data[:index] + replacement + data[index + 1 :])
PY
    assert_gate_fails_with "tampered-signature" \
      "Ed25519 signature verification failed" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.7 Tampered version field.
    CASE="$TMP_DIR/gate-tampered-version"
    copy_signed_case "$CASE"
    python3 - "$CASE/dist/KeyKeyMac-UpdateAuth.json" <<'PY'
import sys

path = sys.argv[1]
with open(path, "rb") as handle:
    data = handle.read()
old = b'"version":"1.2.3"'
new = b'"version":"1.2.4"'
if old not in data:
    raise SystemExit("expected version field not found")
with open(path, "wb") as handle:
    handle.write(data.replace(old, new, 1))
PY
    assert_gate_fails_with "tampered-version" \
      "tag does not match statement version" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.8 Gate requested tag/version differs from the signed statement.
    assert_gate_fails_with "wrong-requested-version" \
      "tag mismatch" \
      --release-channel "$BASE_SIGNED/release-channel.conf" \
      --dist-dir "$BASE_SIGNED/dist" \
      --version "1.2.4" \
      --tag "v1.2.4" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.9 Statement signed by an unknown/wrong key fails closed.
    CASE="$TMP_DIR/gate-wrong-key"
    copy_signed_case "$CASE"
    WRONG_KEY_FILE="$KEY_DIR/wrong.key"
    WRONG_KEYGEN_RC=0
    swift "$AUTH_TOOL" keygen --key "$WRONG_KEY_FILE" \
      > "$TMP_DIR/gate-wrong-keygen.out" 2>&1 || WRONG_KEYGEN_RC=$?
    if [[ "$WRONG_KEYGEN_RC" -ne 0 || ! -s "$WRONG_KEY_FILE" ]]; then
      cat "$TMP_DIR/gate-wrong-keygen.out" >&2
      fail "gate: wrong-key fixture generation failed"
    else
      WRONG_SIGN_RC=0
      sign_case_statement "$CASE" "$CASE/dist/KeyKeyMac-UpdateAuth.json" \
        "$WRONG_KEY_FILE" "$GATE_OWNER" "$GATE_REPO" "$GATE_TAG" "$GATE_VERSION" \
        > "$TMP_DIR/gate-wrong-key-sign.out" 2>&1 || WRONG_SIGN_RC=$?
      if [[ "$WRONG_SIGN_RC" -ne 0 ]]; then
        cat "$TMP_DIR/gate-wrong-key-sign.out" >&2
        fail "gate: wrong-key fixture signing failed"
      else
        assert_gate_fails_with "wrong-key" \
          "not a configured update_public_keys entry" \
          --release-channel "$CASE/release-channel.conf" \
          --dist-dir "$CASE/dist" \
          --version "$GATE_VERSION" \
          --tag "$GATE_TAG" \
          --installer-asset "$GATE_INSTALLER"
      fi
    fi

    # 4.4.10 Statement signed for a different owner/repo channel.
    CASE="$TMP_DIR/gate-wrong-channel"
    copy_signed_case "$CASE"
    CHANNEL_SIGN_RC=0
    sign_case_statement "$CASE" "$CASE/dist/KeyKeyMac-UpdateAuth.json" \
      "$KEY_FILE" "other-org" "OtherRepo" "$GATE_TAG" "$GATE_VERSION" \
      > "$TMP_DIR/gate-wrong-channel-sign.out" 2>&1 || CHANNEL_SIGN_RC=$?
    if [[ "$CHANNEL_SIGN_RC" -ne 0 ]]; then
      cat "$TMP_DIR/gate-wrong-channel-sign.out" >&2
      fail "gate: wrong-channel fixture signing failed"
    else
      assert_gate_fails_with "wrong-channel" \
        "channel mismatch" \
        --release-channel "$CASE/release-channel.conf" \
        --dist-dir "$CASE/dist" \
        --version "$GATE_VERSION" \
        --tag "$GATE_TAG" \
        --installer-asset "$GATE_INSTALLER"
    fi

    # 4.4.11 Checksum mismatch between manifest and installer bytes.
    CASE="$TMP_DIR/gate-checksum-mismatch"
    copy_signed_case "$CASE"
    printf 'tampered-installer-bytes\n' >> "$CASE/dist/$GATE_INSTALLER"
    assert_gate_fails_with "checksum-mismatch" \
      "checksum mismatch for release asset '$GATE_INSTALLER'" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.12 Consistent manifest/installer tamper still mismatches statement digest.
    CASE="$TMP_DIR/gate-statement-digest-mismatch"
    copy_signed_case "$CASE"
    printf 'tampered-installer-bytes\n' > "$CASE/dist/$GATE_INSTALLER"
    (
      cd "$CASE/dist"
      shasum -a 256 "$GATE_INSTALLER" "$GATE_DMG" > SHA256SUMS.txt
    )
    assert_gate_fails_with "statement-digest-mismatch" \
      "digest mismatch" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.13 Missing installer asset listed in the manifest.
    CASE="$TMP_DIR/gate-missing-installer"
    copy_signed_case "$CASE"
    rm -f "$CASE/dist/$GATE_INSTALLER"
    assert_gate_fails_with "missing-installer" \
      "missing release asset '$GATE_INSTALLER' listed in SHA256SUMS.txt" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.14 Manifest does not list the installer asset.
    CASE="$TMP_DIR/gate-installer-unlisted"
    copy_signed_case "$CASE"
    (
      cd "$CASE/dist"
      shasum -a 256 "$GATE_DMG" > SHA256SUMS.txt
    )
    assert_gate_fails_with "installer-not-in-manifest" \
      "does not list required installer asset '$GATE_INSTALLER'" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"

    # 4.4.15 Malformed manifest line fails validation.
    CASE="$TMP_DIR/gate-malformed-manifest"
    copy_signed_case "$CASE"
    printf 'not-a-valid-manifest\n' > "$CASE/dist/SHA256SUMS.txt"
    assert_gate_fails_with "malformed-manifest" \
      "malformed entry" \
      --release-channel "$CASE/release-channel.conf" \
      --dist-dir "$CASE/dist" \
      --version "$GATE_VERSION" \
      --tag "$GATE_TAG" \
      --installer-asset "$GATE_INSTALLER"
  else
    fail "gate: signed fixture statement missing after signing"
  fi
fi


if [[ "$FAILURES" -gt 0 ]]; then
  echo "[FAIL] release pipeline tests: $FAILURES failure(s)" >&2
  exit 1
fi
echo "[PASS] release pipeline tests passed"
