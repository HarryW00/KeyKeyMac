#!/usr/bin/env bash
# Run all Python/shell fixture suites under bounded timeouts.
#
# Usage:
#   Tools/run-fixture-tests.sh [SUITE_NAME ...]
#
# With no arguments every sorted Tools/tests/test_*.py and
# Tools/tests/test_*.sh suite is executed, followed by
# Tools/verify-sync-guards.py.  Optional arguments restrict the run to matching
# suites (basename or repo-relative/full path); an unknown name is an error.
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

TOTAL_COUNT=$((TOTAL_COUNT + 1))
rc=0
python3 "$WRAPPER" --label verify-sync-guards --phase test \
  --tier python-fixtures -- python3 "$ROOT_DIR/Tools/verify-sync-guards.py" \
  --repo-root "$ROOT_DIR" || rc=$?
if [[ "$rc" -eq 0 ]]; then
  RUN_COUNT=$((RUN_COUNT + 1))
else
  FAILED+=("verify-sync-guards")
fi

if [[ "${#FAILED[@]}" -gt 0 ]]; then
  echo "[FAIL] Fixture suites failed: ${FAILED[*]}" >&2
  exit 1
fi

echo "[PASS] All fixture suites passed ($RUN_COUNT suites)"
