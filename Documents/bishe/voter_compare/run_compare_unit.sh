#!/usr/bin/env bash
set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
COMPARE_DIR="$ROOT_DIR/Documents/bishe/voter_compare"
FULL_DIR="$COMPARE_DIR/raw_logs/full"
SEG_DIR="$COMPARE_DIR/raw_logs/segmented"

mkdir -p "$FULL_DIR" "$SEG_DIR"

run_cmd() {
    local label="$1"
    local logfile="$2"
    local command="$3"
    local rc=0

    echo "[RUN ] $label"
    set +e
    bash -lc "cd '$ROOT_DIR' && $command" >"$logfile" 2>&1
    rc=$?
    set -e
    printf '%s\n' "$rc" > "${logfile}.exitcode"
    printf '\nEXIT_CODE=%s\n' "$rc" >> "$logfile"
    if [ "$rc" -eq 0 ]; then
        echo "[PASS] $label"
    else
        echo "[FAIL] $label (exit=$rc)"
    fi
}

run_cmd \
    "full existing ALU ATMR unit" \
    "$FULL_DIR/alu_atmr_existing_unit.log" \
    "iverilog -g2012 -IModules -o /tmp/voter_compare_full_existing_unit.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v && vvp /tmp/voter_compare_full_existing_unit.vvp"

run_cmd \
    "segmented existing ALU ATMR unit" \
    "$SEG_DIR/alu_atmr_existing_unit.log" \
    "iverilog -g2012 -DUSE_SEGMENTED_ET_VOTER -IModules -o /tmp/voter_compare_seg_existing_unit.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v && vvp /tmp/voter_compare_seg_existing_unit.vvp"

run_cmd \
    "full standalone exact-outlier fix tb" \
    "$FULL_DIR/exact_outlier_fix_unit.log" \
    "iverilog -g2012 -IModules -o /tmp/voter_compare_full_outlier.vvp Modules/atmr_majority_voter_exact_outlier_tb.v && vvp /tmp/voter_compare_full_outlier.vvp"

run_cmd \
    "segmented standalone core tb" \
    "$SEG_DIR/segmented_core_unit.log" \
    "iverilog -g2012 -IModules -o /tmp/voter_compare_seg_core.vvp Modules/segmented_error_tolerant_voter_tb.v && vvp /tmp/voter_compare_seg_core.vvp"

run_cmd \
    "full compare unit tb" \
    "$FULL_DIR/unit_compare.log" \
    "iverilog -g2012 -IModules -o /tmp/voter_compare_full_unit.vvp Modules/Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench.v && vvp /tmp/voter_compare_full_unit.vvp"

run_cmd \
    "segmented compare unit tb" \
    "$SEG_DIR/unit_compare.log" \
    "iverilog -g2012 -DUSE_SEGMENTED_ET_VOTER -IModules -o /tmp/voter_compare_seg_unit.vvp Modules/Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench.v && vvp /tmp/voter_compare_seg_unit.vvp"

echo "Unit comparison logs written under $COMPARE_DIR/raw_logs"
exit 0
