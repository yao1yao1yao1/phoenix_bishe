#!/usr/bin/env bash
set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
COMPARE_DIR="$ROOT_DIR/Documents/bishe/voter_compare"
FULL_DIR="$COMPARE_DIR/raw_logs/full"
SEG_DIR="$COMPARE_DIR/raw_logs/segmented"
COMMON_DIR="$COMPARE_DIR/raw_logs/common"

mkdir -p "$FULL_DIR" "$SEG_DIR" "$COMMON_DIR"

run_regression() {
    local label="$1"
    local log_root="$2"
    shift 2
    local run_log="${log_root}/run.log"
    local rc=0

    mkdir -p "$log_root"
    echo "[RUN ] $label"
    set +e
    (
        cd "$ROOT_DIR" && \
        bash run_all_tests.sh "$@" --log-dir "$log_root" --skip-dhrystone
    ) >"$run_log" 2>&1
    rc=$?
    set -e
    printf '%s\n' "$rc" > "${run_log}.exitcode"
    printf '\nEXIT_CODE=%s\n' "$rc" >> "$run_log"
    if [ "$rc" -eq 0 ]; then
        echo "[PASS] $label"
    else
        echo "[FAIL] $label (exit=$rc)"
    fi
}

run_regression \
    "exact baseline regression" \
    "$COMMON_DIR/regression_exact_baseline" \
    --mode exact

run_regression \
    "full voter conservative regression" \
    "$FULL_DIR/regression_conservative" \
    --mode exact \
    --alucsr 0x00040605

run_regression \
    "full voter hybrid regression" \
    "$FULL_DIR/regression_hybrid" \
    --mode exact \
    --alucsr 0xFF080725

run_regression \
    "segmented voter conservative regression" \
    "$SEG_DIR/regression_conservative" \
    --mode exact \
    --alucsr 0x00040605 \
    --verilog-define USE_SEGMENTED_ET_VOTER

run_regression \
    "segmented voter hybrid regression" \
    "$SEG_DIR/regression_hybrid" \
    --mode exact \
    --alucsr 0xFF080725 \
    --verilog-define USE_SEGMENTED_ET_VOTER

echo "Regression logs written under $COMPARE_DIR/raw_logs"
exit 0
