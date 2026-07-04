#!/usr/bin/env bash

set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_SCRIPT="${ROOT_DIR}/Setup/phoenix_env.sh"
DEFAULT_LOG_ROOT="${ROOT_DIR}/test_logs"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
LATEST_LOG_LINK="${DEFAULT_LOG_ROOT}/latest"

TIMEOUT_SECONDS=120
LOG_DIR="${DEFAULT_LOG_ROOT}/${TIMESTAMP}"
RUN_DHRYSTONE=1
STOP_ON_FAIL=0
SUMMARY_FILE=""
# Default mode keeps the configuration deterministic unless the caller
# explicitly selects the approximation profile or overrides CSR values.
RUN_MODE="exact"
ALUCSR_INIT=""
MULCSR_INIT=""
DIVCSR_INIT=""
SETA_TRIGGER_BIT="7"
USE_PREBUILT_FIBONACCI=0
declare -a VERILOG_DEFINES=()

declare -a PASSED_TESTS=()
declare -a PASSED_LOGS=()
declare -a FAILED_TESTS=()
declare -a FAILED_LOGS=()
declare -a SKIPPED_TESTS=()

usage() {
    cat <<EOF
Usage: $(basename "$0") [options]

Options:
  --timeout SEC       Timeout for each test case in seconds. Default: ${TIMEOUT_SECONDS}
  --log-dir DIR       Directory for per-test logs. Default: ${LOG_DIR}
  --mode MODE         Execution profile: exact or approx. Default: exact
  --alucsr VALUE      Override startup value written to CSR 0x800
  --mulcsr VALUE      Override startup value written to CSR 0x801
  --divcsr VALUE      Override startup value written to CSR 0x802
  --seta-trigger-bit N
                      Override compile-time SETA trigger bit used inside the ALU. Default: ${SETA_TRIGGER_BIT}
  --verilog-define MACRO
                      Forward an extra Verilog compile-time define to iverilog.
                      Can be repeated, for example:
                      --verilog-define USE_SETA_AW8_T7_HALF_FILL
  --use-half-fill-seta
                      Shorthand for --verilog-define USE_SETA_AW8_T7_HALF_FILL
  --skip-dhrystone    Skip the Dhrystone benchmark target
  --stop-on-fail      Stop as soon as one test fails
  -h, --help          Show this help message

Notes:
  exact  -> alucsr=0, mulcsr=0, divcsr=0
  approx -> alucsr=0, mulcsr=1, divcsr=1
            This keeps the main ALU exact to avoid destabilizing control flow.
            Use --alucsr/--mulcsr/--divcsr for custom profiles.
EOF
}

collect_projects() {
    local category="$1"
    local base_dir="$2"
    local result_array_name="$3"
    local -n result_array="${result_array_name}"
    local project_dir
    local project_name

    for project_dir in "${base_dir}"/*; do
        [ -d "${project_dir}" ] || continue

        project_name="$(basename "${project_dir}")"

        if ! find "${project_dir}" -maxdepth 1 -type f \( -name '*.c' -o -name '*.s' -o -name '*.S' \) | grep -q .; then
            continue
        fi

        # Keep auto-discovery strict: only directories with a canonical entry file
        # are treated as runnable projects. This avoids accidentally sweeping draft
        # experiments into the regression run.
        if [ -f "${project_dir}/${project_name}.c" ] || [ -f "${project_dir}/${project_name}.s" ] || [ -f "${project_dir}/${project_name}.S" ]; then
            result_array+=("${project_name}")
        else
            echo "[SKIP] ${category}/${project_name} - missing ${project_name}.c/.s/.S entry file"
            SKIPPED_TESTS+=("${category}/${project_name} (missing ${project_name}.c/.s/.S entry file)")
        fi
    done
}

record_failure() {
    local label="$1"
    local log_file="$2"
    local reason="$3"

    echo "[FAIL] ${label} - ${reason}"
    FAILED_TESTS+=("${label}")
    FAILED_LOGS+=("${label}:${log_file}")
}

write_summary_file() {
    {
        echo "Test summary"
        echo "Log directory: ${LOG_DIR}"
        echo "Per-test timeout: ${TIMEOUT_SECONDS}s"
        echo "Run mode: ${RUN_MODE}"
        echo "Startup CSR init: alucsr=${ALUCSR_INIT}, mulcsr=${MULCSR_INIT}, divcsr=${DIVCSR_INIT}"
        echo "SETA trigger bit: ${SETA_TRIGGER_BIT}"
        if [ "${#VERILOG_DEFINES[@]}" -gt 0 ]; then
            echo "Verilog defines: ${VERILOG_DEFINES[*]}"
        else
            echo "Verilog defines: (none)"
        fi
        echo "Use prebuilt fibonacci: ${USE_PREBUILT_FIBONACCI}"
        echo "Passed: ${#PASSED_TESTS[@]}"
        echo "Failed: ${#FAILED_TESTS[@]}"
        echo "Skipped: ${#SKIPPED_TESTS[@]}"
        echo

        if [ "${#PASSED_LOGS[@]}" -gt 0 ]; then
            echo "Passed tests"
            printf '%s\n' "${PASSED_LOGS[@]}" | while IFS=: read -r label log_path; do
                echo "PASS ${label} -> ${log_path}"
            done
            echo
        fi

        if [ "${#FAILED_LOGS[@]}" -gt 0 ]; then
            echo "Failed tests"
            printf '%s\n' "${FAILED_LOGS[@]}" | while IFS=: read -r label log_path; do
                echo "FAIL ${label} -> ${log_path}"
            done
            echo
        fi

        if [ "${#SKIPPED_TESTS[@]}" -gt 0 ]; then
            echo "Skipped tests"
            printf '%s\n' "${SKIPPED_TESTS[@]}" | sed 's/^/SKIP /'
        fi
    } > "${SUMMARY_FILE}"
}

run_logged_command() {
    local label="$1"
    local log_file="$2"
    shift 2

    echo "[RUN ] ${label}"

    {
        echo "phoeniX Test Log"
        echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S %Z')"
        echo "Test: ${label}"
        echo "Run mode: ${RUN_MODE}"
        echo "Startup CSR init: alucsr=${ALUCSR_INIT}, mulcsr=${MULCSR_INIT}, divcsr=${DIVCSR_INIT}"
        echo "SETA trigger bit: ${SETA_TRIGGER_BIT}"
        if [ "${#VERILOG_DEFINES[@]}" -gt 0 ]; then
            echo "Verilog defines: ${VERILOG_DEFINES[*]}"
        else
            echo "Verilog defines: (none)"
        fi
        echo "Command: $*"
        echo
    } > "${log_file}"

    (
        cd "${ROOT_DIR}" || exit 1
        timeout "${TIMEOUT_SECONDS}s" "$@"
    ) >>"${log_file}" 2>&1

    local exit_code=$?

    {
        echo
        echo "Command exit code: ${exit_code}"
    } >> "${log_file}"

    if [ "${exit_code}" -eq 0 ]; then
        if grep -q -- "--> EXECUTION FINISHED" "${log_file}"; then
            echo "[PASS] ${label}"
            PASSED_TESTS+=("${label}")
            PASSED_LOGS+=("${label}:${log_file}")
            return 0
        fi

        record_failure "${label}" "${log_file}" "missing EXECUTION FINISHED marker"
        return 1
    fi

    if [ "${exit_code}" -eq 124 ]; then
        record_failure "${label}" "${log_file}" "timed out after ${TIMEOUT_SECONDS}s"
    else
        record_failure "${label}" "${log_file}" "command exited with code ${exit_code}"
    fi

    return 1
}

while [ $# -gt 0 ]; do
    case "$1" in
        --timeout)
            if [ $# -lt 2 ]; then
                echo "Missing value for --timeout" >&2
                exit 1
            fi
            TIMEOUT_SECONDS="$2"
            shift 2
            ;;
        --log-dir)
            if [ $# -lt 2 ]; then
                echo "Missing value for --log-dir" >&2
                exit 1
            fi
            LOG_DIR="$2"
            shift 2
            ;;
        --mode)
            if [ $# -lt 2 ]; then
                echo "Missing value for --mode" >&2
                exit 1
            fi
            RUN_MODE="$2"
            shift 2
            ;;
        --alucsr)
            if [ $# -lt 2 ]; then
                echo "Missing value for --alucsr" >&2
                exit 1
            fi
            ALUCSR_INIT="$2"
            shift 2
            ;;
        --mulcsr)
            if [ $# -lt 2 ]; then
                echo "Missing value for --mulcsr" >&2
                exit 1
            fi
            MULCSR_INIT="$2"
            shift 2
            ;;
        --divcsr)
            if [ $# -lt 2 ]; then
                echo "Missing value for --divcsr" >&2
                exit 1
            fi
            DIVCSR_INIT="$2"
            shift 2
            ;;
        --seta-trigger-bit)
            if [ $# -lt 2 ]; then
                echo "Missing value for --seta-trigger-bit" >&2
                exit 1
            fi
            SETA_TRIGGER_BIT="$2"
            shift 2
            ;;
        --verilog-define)
            if [ $# -lt 2 ]; then
                echo "Missing value for --verilog-define" >&2
                exit 1
            fi
            VERILOG_DEFINES+=("$2")
            shift 2
            ;;
        --use-half-fill-seta)
            VERILOG_DEFINES+=("USE_SETA_AW8_T7_HALF_FILL")
            shift
            ;;
        --skip-dhrystone)
            RUN_DHRYSTONE=0
            shift
            ;;
        --stop-on-fail)
            STOP_ON_FAIL=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 1
            ;;
    esac
done

if [ ! -f "${ENV_SCRIPT}" ]; then
    echo "Environment script not found: ${ENV_SCRIPT}" >&2
    exit 1
fi

# shellcheck disable=SC1090
source "${ENV_SCRIPT}"

case "${RUN_MODE}" in
    exact)
        : "${ALUCSR_INIT:=0}"
        : "${MULCSR_INIT:=0}"
        : "${DIVCSR_INIT:=0}"
        ;;
    approx)
        # The default approximate profile keeps the main ALU exact. This avoids
        # destabilizing address generation, stack updates, and branch-sensitive
        # control flow while still allowing MUL/DIV approximation experiments.
        : "${ALUCSR_INIT:=0}"
        : "${MULCSR_INIT:=1}"
        : "${DIVCSR_INIT:=1}"
        ;;
    *)
        echo "Unsupported mode: ${RUN_MODE}. Use exact or approx." >&2
        exit 1
        ;;
esac

case "${LOG_DIR}" in
    /*) ;;
    *) LOG_DIR="${ROOT_DIR}/${LOG_DIR}" ;;
esac

for required_command in make timeout iverilog vvp python3 riscv64-unknown-elf-gcc; do
    if ! command -v "${required_command}" >/dev/null 2>&1; then
        echo "Missing required command: ${required_command}" >&2
        exit 1
    fi
done

mkdir -p "${LOG_DIR}"
mkdir -p "${DEFAULT_LOG_ROOT}"

SUMMARY_FILE="${LOG_DIR}/summary.txt"
ln -sfn "${LOG_DIR}" "${LATEST_LOG_LINK}"

MAKE_RUN_ARGS=(
    "PHOENIX_ALUCSR_INIT=${ALUCSR_INIT}"
    "PHOENIX_MULCSR_INIT=${MULCSR_INIT}"
    "PHOENIX_DIVCSR_INIT=${DIVCSR_INIT}"
    "PHOENIX_ALU_SETA_TRIGGER_BIT=${SETA_TRIGGER_BIT}"
    "USE_PREBUILT_FIBONACCI=${USE_PREBUILT_FIBONACCI}"
)

if [ "${#VERILOG_DEFINES[@]}" -gt 0 ]; then
    EXTRA_DEFINE_FLAGS=""
    for macro in "${VERILOG_DEFINES[@]}"; do
        EXTRA_DEFINE_FLAGS="${EXTRA_DEFINE_FLAGS} -D${macro}"
    done
    MAKE_RUN_ARGS+=("PHOENIX_VERILOG_DEFINES=${EXTRA_DEFINE_FLAGS# }")
fi

declare -a SAMPLE_PROJECTS=()
declare -a USER_PROJECTS=()

# Gather all runnable projects first so the log directory and summary reflect
# the exact sweep content even if the run exits early on failure.
collect_projects "sample" "${ROOT_DIR}/Software/Sample_C_Codes" SAMPLE_PROJECTS
collect_projects "user" "${ROOT_DIR}/Software/User_Codes" USER_PROJECTS

echo "Log directory: ${LOG_DIR}"
echo "Per-test timeout: ${TIMEOUT_SECONDS}s"
echo "Run mode: ${RUN_MODE}"
echo "Startup CSR init: alucsr=${ALUCSR_INIT}, mulcsr=${MULCSR_INIT}, divcsr=${DIVCSR_INIT}"
echo "SETA trigger bit: ${SETA_TRIGGER_BIT}"
if [ "${#VERILOG_DEFINES[@]}" -gt 0 ]; then
    echo "Verilog defines: ${VERILOG_DEFINES[*]}"
else
    echo "Verilog defines: (none)"
fi
echo

for project in "${SAMPLE_PROJECTS[@]}"; do
    log_file="${LOG_DIR}/sample_${project}.log"
    if ! run_logged_command "sample/${project}" "${log_file}" make "${MAKE_RUN_ARGS[@]}" sample "project=${project}"; then
        if [ "${STOP_ON_FAIL}" -eq 1 ]; then
            break
        fi
    fi
done

if [ "${STOP_ON_FAIL}" -eq 0 ] || [ "${#FAILED_TESTS[@]}" -eq 0 ]; then
    for project in "${USER_PROJECTS[@]}"; do
        log_file="${LOG_DIR}/user_${project}.log"
        if ! run_logged_command "user/${project}" "${log_file}" make "${MAKE_RUN_ARGS[@]}" code "project=${project}"; then
            if [ "${STOP_ON_FAIL}" -eq 1 ]; then
                break
            fi
        fi
    done
fi

if [ "${RUN_DHRYSTONE}" -eq 1 ] && { [ "${STOP_ON_FAIL}" -eq 0 ] || [ "${#FAILED_TESTS[@]}" -eq 0 ]; }; then
    log_file="${LOG_DIR}/benchmark_dhrystone.log"
    run_logged_command "benchmark/dhrystone" "${log_file}" make "${MAKE_RUN_ARGS[@]}" dhrystone || true
fi

write_summary_file

echo
echo "Test summary"
echo "Summary file: ${SUMMARY_FILE}"
echo "Latest logs: ${LATEST_LOG_LINK}"
echo "Passed: ${#PASSED_TESTS[@]}"
echo "Failed: ${#FAILED_TESTS[@]}"
echo "Skipped: ${#SKIPPED_TESTS[@]}"

if [ "${#PASSED_LOGS[@]}" -gt 0 ]; then
    printf '%s\n' "${PASSED_LOGS[@]}" | while IFS=: read -r label log_path; do
        echo "  PASS  ${label} -> ${log_path}"
    done
fi

if [ "${#FAILED_LOGS[@]}" -gt 0 ]; then
    printf '%s\n' "${FAILED_LOGS[@]}" | while IFS=: read -r label log_path; do
        echo "  FAIL  ${label} -> ${log_path}"
    done
fi

if [ "${#SKIPPED_TESTS[@]}" -gt 0 ]; then
    printf '%s\n' "${SKIPPED_TESTS[@]}" | sed 's/^/  SKIP  /'
fi

if [ "${#FAILED_TESTS[@]}" -gt 0 ]; then
    exit 1
fi

exit 0
