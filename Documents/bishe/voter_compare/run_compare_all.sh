#!/usr/bin/env bash
set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
COMPARE_DIR="$ROOT_DIR/Documents/bishe/voter_compare"
COMMON_DIR="$COMPARE_DIR/raw_logs/common"

mkdir -p "$COMMON_DIR"

run_step() {
    local label="$1"
    shift
    echo "[STEP] $label"
    "$@"
}

run_step "unit comparison" bash "$COMPARE_DIR/run_compare_unit.sh"
run_step "fault comparison" bash "$COMPARE_DIR/run_compare_fault.sh"
run_step "regression comparison" bash "$COMPARE_DIR/run_compare_regression.sh"
run_step "synthesis comparison" bash "$COMPARE_DIR/run_compare_synth.sh"

echo "[STEP] host-side workload model"
set +e
(
    cd "$ROOT_DIR" && \
    python3 Documents/bishe/voter_compare/evaluate_voter_models.py
) > "$COMMON_DIR/workload_model.log" 2>&1
RC=$?
set -e
printf '%s\n' "$RC" > "$COMMON_DIR/workload_model.log.exitcode"
printf '\nEXIT_CODE=%s\n' "$RC" >> "$COMMON_DIR/workload_model.log"
if [ "$RC" -eq 0 ]; then
    echo "[PASS] host-side workload model"
else
    echo "[FAIL] host-side workload model (exit=$RC)"
fi

run_step "parse comparison results" python3 "$COMPARE_DIR/parse_voter_compare_results.py"

echo "Comparison summary generated at $COMPARE_DIR/voter_compare_summary.md"
exit 0
