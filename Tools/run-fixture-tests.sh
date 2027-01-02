#!/usr/bin/env bash
# Run all Python/shell fixture suites plus global sync/contract/inventory checks
# under bounded timeouts.
#
# Usage:
#   Tools/run-fixture-tests.sh [SUITE_NAME ...]
#
# With no arguments every sorted Tools/tests/test_*.py and
# Tools/tests/test_*.sh suite is executed, followed by
# Tools/verify-sync-guards.py, Tools/check-ffi-contract.py,
# Tools/test-inventory.py --check-docs, and Tools/test-surface-inventory.py.
# Optional arguments restrict the fixture suites to matching names (basename or
# repo-relative/full path); global checks still run; an unknown name is an error.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
set -a
# shellcheck source=Tools/test-timeouts.env
source "$ROOT_DIR/Tools/test-timeouts.env"
set +a

WRAPPER="$ROOT_DIR/Tools/run-with-timeout.py"
TESTS_DIR="$ROOT_DIR/Tools/tests"

usage() {
  echo "usage: $0 [SUITE_NAME ...]" >&2
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

# Hermetic per-run root: unique temp/user/data/staging dirs + sanitized env.
RUN_ROOT=""
cleanup_run_root() {
  local rc=$?
  trap - EXIT INT TERM
  if [[ -n "${RUN_ROOT:-}" && -d "$RUN_ROOT" ]]; then
    if [[ "${KEYKEY_KEEP_TEST_TMP:-}" == "1" ]]; then
      printf '[INFO] Kept test root: %s\n' "$RUN_ROOT"
    else
      rm -rf -- "$RUN_ROOT" 2>/dev/null || true
    fi
  fi
  RUN_ROOT=""
  return "$rc"
}
trap cleanup_run_root EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

HOST_TMPDIR="${TMPDIR:-/tmp}"
RUN_ROOT="$(mktemp -d "$HOST_TMPDIR/kk-test-run.XXXXXX")"
mkdir -p "$RUN_ROOT/tmp" "$RUN_ROOT/user" "$RUN_ROOT/data" "$RUN_ROOT/staging"
chmod 700 "$RUN_ROOT" "$RUN_ROOT/tmp" "$RUN_ROOT/user" "$RUN_ROOT/data" "$RUN_ROOT/staging"
export KEYKEY_TEST_ROOT="$RUN_ROOT"
export TMPDIR="$RUN_ROOT/tmp"
export KEYKEY_USER_DIR="$RUN_ROOT/user"
export KEYKEY_DATA_DIR="$RUN_ROOT/data"
export KEYKEY_UPDATE_STAGING_ROOT="$RUN_ROOT/staging"
export TZ=UTC
export LC_ALL=en_US.UTF-8
export LANG=en_US.UTF-8
unset KEYKEYWIN_USER_DIR KEYKEYWIN_DATA_DIR || true
while IFS= read -r key; do
  case "$key" in
    KEYKEY_TEST_ROOT|KEYKEY_USER_DIR|KEYKEY_DATA_DIR|KEYKEY_UPDATE_STAGING_ROOT|KEYKEY_KEEP_TEST_TMP|KEYKEY_TIMEOUT_*|KEYKEY_TEST_TIMEOUT_SECONDS|KEYKEY_BUILD_TIMEOUT_SECONDS) ;;
    *) unset "$key" ;;
  esac
done < <(compgen -e | grep '^KEYKEY' || true)

SUITES=()
while IFS= read -r suite; do
  [[ -n "$suite" ]] || continue
  SUITES+=("$suite")
done < <(find "$TESTS_DIR" -maxdepth 1 -type f \
  \( -name 'test_*.py' -o -name 'test_*.sh' \) | LC_ALL=C sort)

SELECTED=()
if [[ $# -eq 0 ]]; then
  SELECTED=("${SUITES[@]}")
else
  for requested in "$@"; do
    matched=0
    for suite in "${SUITES[@]}"; do
      base="$(basename "$suite")"
      rel="${suite#"$ROOT_DIR"/}"
      if [[ "$requested" == "$base" || "$requested" == "$rel" || "$requested" == "$suite" ]]; then
        # Avoid running the same suite twice if it was requested twice.
        already=0
        for existing in ${SELECTED[@]+"${SELECTED[@]}"}; do
          if [[ "$existing" == "$suite" ]]; then
            already=1
            break
          fi
        done
        if [[ "$already" -eq 0 ]]; then
          SELECTED+=("$suite")
        fi
        matched=1
      fi
    done
    if [[ "$matched" -eq 0 ]]; then
      echo "[ERROR] Unknown fixture suite: $requested" >&2
      exit 2
    fi
  done
fi

FAILED=()
RUN_COUNT=0
TOTAL_COUNT=0

for suite in ${SELECTED[@]+"${SELECTED[@]}"}; do
  base="$(basename "$suite")"
  TOTAL_COUNT=$((TOTAL_COUNT + 1))
  rc=0
  case "$suite" in
    *.py)
      python3 "$WRAPPER" --label "fixture:$base" --phase test \
        --tier python-fixtures -- python3 "$suite" || rc=$?
      ;;
    *.sh)
      python3 "$WRAPPER" --label "fixture:$base" --phase test \
        --tier shell-fixtures -- bash "$suite" || rc=$?
      ;;
    *)
      echo "[FAIL] Unsupported fixture suite type: $base" >&2
      rc=1
      ;;
  esac
  if [[ "$rc" -eq 0 ]]; then
    RUN_COUNT=$((RUN_COUNT + 1))
  else
    FAILED+=("$base")
  fi
done

run_global_check() {
  local label="$1"
  shift
  TOTAL_COUNT=$((TOTAL_COUNT + 1))
  local rc=0
  python3 "$WRAPPER" --label "$label" --phase test \
    --tier python-fixtures -- "$@" || rc=$?
  if [[ "$rc" -eq 0 ]]; then
    RUN_COUNT=$((RUN_COUNT + 1))
  else
    FAILED+=("$label")
  fi
}

run_global_check verify-sync-guards \
  python3 "$ROOT_DIR/Tools/verify-sync-guards.py" --repo-root "$ROOT_DIR"
run_global_check check-ffi-contract \
  python3 "$ROOT_DIR/Tools/check-ffi-contract.py" --repo-root "$ROOT_DIR"
run_global_check test-inventory \
  python3 "$ROOT_DIR/Tools/test-inventory.py" --repo-root "$ROOT_DIR" --check-docs
run_global_check test-surface-inventory \
  python3 "$ROOT_DIR/Tools/test-surface-inventory.py" --repo-root "$ROOT_DIR"

if [[ "${#FAILED[@]}" -gt 0 ]]; then
  echo "[FAIL] Fixture suites failed: ${FAILED[*]}" >&2
  exit 1
fi

echo "[PASS] All fixture suites passed ($RUN_COUNT suites and global checks)"
