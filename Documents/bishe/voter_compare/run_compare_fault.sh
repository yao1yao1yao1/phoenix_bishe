#!/usr/bin/env bash
set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
COMPARE_DIR="$ROOT_DIR/Documents/bishe/voter_compare"
FULL_DIR="$COMPARE_DIR/raw_logs/full"
SEG_DIR="$COMPARE_DIR/raw_logs/segmented"
COMMON_DIR="$COMPARE_DIR/raw_logs/common"

mkdir -p "$FULL_DIR" "$SEG_DIR" "$COMMON_DIR"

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
    "full existing ALU fault injection tb" \
    "$FULL_DIR/alu_atmr_existing_fault.log" \
    "iverilog -g2012 -IModules -o /tmp/voter_compare_full_existing_fault.vvp Modules/Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v && vvp /tmp/voter_compare_full_existing_fault.vvp"

run_cmd \
    "segmented existing ALU fault injection tb" \
    "$SEG_DIR/alu_atmr_existing_fault.log" \
    "iverilog -g2012 -DUSE_SEGMENTED_ET_VOTER -IModules -o /tmp/voter_compare_seg_existing_fault.vvp Modules/Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v && vvp /tmp/voter_compare_seg_existing_fault.vvp"

run_cmd \
    "paired voter fault compare tb" \
    "$COMMON_DIR/fault_compare.log" \
    "iverilog -g2012 -IModules -o /tmp/voter_compare_fault_pair.vvp Modules/Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_TB.v && vvp /tmp/voter_compare_fault_pair.vvp"

echo "Fault comparison logs written under $COMPARE_DIR/raw_logs"
exit 0
