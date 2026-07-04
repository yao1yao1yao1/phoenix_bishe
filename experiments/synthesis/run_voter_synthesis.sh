#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/results"
YOSYS_BIN="${YOSYS_BIN:-yosys}"
ABC_BIN="${ABC_BIN:-yosys-abc}"

mkdir -p "${RESULTS_DIR}"

if ! command -v "${YOSYS_BIN}" >/dev/null 2>&1; then
    {
        echo "ERROR: '${YOSYS_BIN}' was not found."
        echo
        echo "Ubuntu/Debian installation:"
        echo "  sudo apt update"
        echo "  sudo apt install -y yosys"
        echo
        echo "If sudo is unavailable, install Yosys through your system package manager"
        echo "or set YOSYS_BIN to a compatible executable before running this script."
        echo "Example:"
        echo "  YOSYS_BIN=/path/to/yosys bash experiments/synthesis/run_voter_synthesis.sh"
    } | tee "${RESULTS_DIR}/voter_synthesis.log"
    exit 127
fi

cd "${ROOT_DIR}"

{
    echo "Yosys executable: ${YOSYS_BIN}"
    "${YOSYS_BIN}" -V
    echo "ABC executable: $(command -v "${ABC_BIN}" 2>/dev/null || echo unavailable)"
    echo
    "${YOSYS_BIN}" -s experiments/synthesis/voter_area_compare.ys
} 2>&1 | tee "${RESULTS_DIR}/voter_synthesis.log"

if command -v "${ABC_BIN}" >/dev/null 2>&1; then
    run_abc_stat() {
        local module_name="$1"
        local source_file="$2"
        local output_file="$3"

        "${YOSYS_BIN}" -p "
            read_verilog ${source_file}
            synth -top ${module_name}
            abc -exe ${ABC_BIN} -g AND,OR,XOR,XNOR,MUX
            tee -o ${output_file} stat -width
        "
    }

    {
        echo
        echo "Running optional ABC generic-gate mapping."
        run_abc_stat \
            voter_full_32bit_standalone \
            experiments/synthesis/voter_full_32bit_standalone.v \
            experiments/synthesis/results/full_32bit_abc_stat.txt
        run_abc_stat \
            voter_seg_original_standalone \
            experiments/synthesis/voter_seg_original_standalone.v \
            experiments/synthesis/results/seg_original_abc_stat.txt
        run_abc_stat \
            voter_seg_light_wrap_standalone \
            experiments/synthesis/voter_seg_light_wrap_standalone.v \
            experiments/synthesis/results/seg_light_wrap_abc_stat.txt
    } 2>&1 | tee -a "${RESULTS_DIR}/voter_synthesis.log"
else
    echo "ABC executable not found; skipping optional ABC mapping." | tee -a "${RESULTS_DIR}/voter_synthesis.log"
fi

python3 experiments/synthesis/parse_voter_synthesis.py
