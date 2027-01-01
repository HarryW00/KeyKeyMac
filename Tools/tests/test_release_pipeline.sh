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


# ---------------------------------------------------------------------------
# 3. sign-installer.sh and notarize-and-staple.sh fail-closed helper tests
# ---------------------------------------------------------------------------
SIGN_HELPER="$ROOT_DIR/Tools/release/sign-installer.sh"
NOTARY_HELPER="$ROOT_DIR/Tools/release/notarize-and-staple.sh"

# Static wiring checks: build-macos.sh uses the helpers and cleans stale dist artifacts.
if grep -q 'Tools/release/sign-installer.sh' "$BUILD_SCRIPT" &&
   grep -q 'Tools/release/notarize-and-staple.sh' "$BUILD_SCRIPT" &&
   grep -q 'rm -f "$DIST_DIR"/KeyKeyMac-\*.pkg' "$BUILD_SCRIPT"; then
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

if [[ "$FAILURES" -gt 0 ]]; then
  echo "[FAIL] release pipeline tests: $FAILURES failure(s)" >&2
  exit 1
fi
echo "[PASS] release pipeline tests passed"
