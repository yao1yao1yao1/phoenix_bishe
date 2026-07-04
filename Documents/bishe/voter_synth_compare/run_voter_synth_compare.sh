#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
COMPARE_DIR="$ROOT_DIR/Documents/bishe/voter_synth_compare"
RAW_DIR="$COMPARE_DIR/voter_synth_raw"
TMP_DIR="$COMPARE_DIR/tmp"

mkdir -p "$RAW_DIR" "$TMP_DIR"

find_candidate_libs() {
    find \
        "$ROOT_DIR/Synthesis" \
        "$ROOT_DIR/Documents" \
        "$ROOT_DIR" \
        /usr/share \
        -type f \( -name '*.lib' -o -name '*.liberty' \) 2>/dev/null | sort -u
}

is_usable_liberty() {
    local lib="$1"
    grep -q "area[[:space:]]*:" "$lib" || return 1
    grep -Eq "cell\\((AND|OR|XOR|XNOR|NAND|NOR|NOT|BUF|INV|MUX)" "$lib" || return 1
}

YOSYS_VERSION="$(yosys -V)"
YOSYS_ABC_PATH="$(command -v yosys-abc || true)"
IVERILOG_VERSION="$(iverilog -V 2>/dev/null | head -n 1 || true)"

mapfile -t LIB_CANDIDATES < <(find_candidate_libs)
LIBERTY_FILE=""
LIBERTY_STATUS="not_found"

for candidate in "${LIB_CANDIDATES[@]}"; do
    if is_usable_liberty "$candidate"; then
        LIBERTY_FILE="$candidate"
        LIBERTY_STATUS="found_usable"
        break
    fi
done

if [[ -z "$LIBERTY_FILE" && "${#LIB_CANDIDATES[@]}" -gt 0 ]]; then
    LIBERTY_STATUS="found_unusable"
fi

{
    printf 'YOSYS_VERSION=%s\n' "$YOSYS_VERSION"
    printf 'YOSYS_ABC=%s\n' "${YOSYS_ABC_PATH:-not_found}"
    printf 'IVERILOG_VERSION=%s\n' "${IVERILOG_VERSION:-unknown}"
    printf 'LIBERTY_STATUS=%s\n' "$LIBERTY_STATUS"
    printf 'LIBERTY_FILE=%s\n' "$LIBERTY_FILE"
    if [[ "${#LIB_CANDIDATES[@]}" -gt 0 ]]; then
        printf 'LIBERTY_CANDIDATES=%s\n' "$(printf '%s;' "${LIB_CANDIDATES[@]}")"
    else
        printf 'LIBERTY_CANDIDATES=\n'
    fi
} > "$RAW_DIR/environment.txt"

render_yosys_script() {
    local template="$1"
    local output="$2"
    local highlevel_stat="$3"
    local preabc_timing="$4"
    local postabc_stat="$5"
    local postabc_timing="$6"
    local postabc_json="$7"

    sed \
        -e "s|__HIGHLEVEL_STAT__|$highlevel_stat|g" \
        -e "s|__PREABC_TIMING__|$preabc_timing|g" \
        -e "s|__POSTABC_STAT__|$postabc_stat|g" \
        -e "s|__POSTABC_TIMING__|$postabc_timing|g" \
        -e "s|__POSTABC_JSON__|$postabc_json|g" \
        "$template" > "$output"
}

run_generic_synth() {
    local module_key="$1"
    local template="$2"
    local highlevel_stat="$RAW_DIR/${module_key}_highlevel_stat.tmp.txt"
    local preabc_timing="$RAW_DIR/${module_key}_preabc_ltp.tmp.txt"
    local postabc_stat="$RAW_DIR/${module_key}_generic_abc_stat.tmp.txt"
    local postabc_timing="$RAW_DIR/${module_key}_generic_abc_ltp.tmp.txt"
    local postabc_json="$RAW_DIR/${module_key}_generic_abc.json"
    local script="$TMP_DIR/${module_key}_generic.ys"

    render_yosys_script "$template" "$script" \
        "$highlevel_stat" \
        "$preabc_timing" \
        "$postabc_stat" \
        "$postabc_timing" \
        "$postabc_json"

    yosys -s "$script" > "$RAW_DIR/${module_key}_generic.log" 2>&1

    {
        echo "=== HIGH_LEVEL_STAT ==="
        cat "$highlevel_stat"
        echo
        echo "=== GENERIC_ABC_STAT ==="
        cat "$postabc_stat"
    } > "$RAW_DIR/${module_key}_stat.txt"

    {
        echo "=== PREABC_LTP ==="
        cat "$preabc_timing"
        echo
        echo "=== GENERIC_ABC_LTP ==="
        cat "$postabc_timing"
        if [[ "$LIBERTY_STATUS" != "found_usable" ]]; then
            echo
            echo "=== NOTE ==="
            echo "No usable combinational liberty was found; timing is limited to generic topological path reports."
        fi
    } > "$RAW_DIR/${module_key}_timing.txt"
}

run_activity_sim() {
    local module_key="$1"
    local tb_file="$2"
    local out_vvp="$TMP_DIR/${module_key}_activity.vvp"
    iverilog -g2012 -IModules -o "$out_vvp" "$tb_file"
    vvp "$out_vvp" > "$RAW_DIR/${module_key}_activity.log"
}

run_generic_synth "full_32bit_voter" "$COMPARE_DIR/synth_full_32bit_voter.ys"
run_generic_synth "segmented_error_tolerant_voter" "$COMPARE_DIR/synth_segmented_voter.ys"

run_activity_sim "full_32bit_voter" "$ROOT_DIR/Modules/full_32bit_voter_activity_tb.v"
run_activity_sim "segmented_error_tolerant_voter" "$ROOT_DIR/Modules/segmented_error_tolerant_voter_activity_tb.v"

python3 "$COMPARE_DIR/build_voter_synth_summary.py"

printf 'Summary generated at %s\n' "$COMPARE_DIR/voter_synth_summary.md"
