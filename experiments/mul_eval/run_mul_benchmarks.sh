#!/usr/bin/env bash

set -u
set -o pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RESULTS_DIR="${ROOT_DIR}/experiments/mul_eval/results"
DOC_REPORT="${ROOT_DIR}/Documents/bishe/SHA-MUL误差容忍性Benchmark评估说明.md"
PROGRAM_SUMMARY="${RESULTS_DIR}/program_stability_summary.csv"
REPORT_PATH="${RESULTS_DIR}/mul_eval_report.md"
RANDOM_SAMPLES="${MUL_EVAL_RANDOM_SAMPLES:-100000}"
IMAGE_SIZE="${MUL_EVAL_IMAGE_SIZE:-128}"
MAX_IMAGES="${MUL_EVAL_MAX_IMAGES:-8}"
PROGRAM_TIMEOUT="${MUL_EVAL_PROGRAM_TIMEOUT:-60}"
MUL_COMPARE_VVP="${RESULTS_DIR}/mul_compare_tb.vvp"

mkdir -p "${RESULTS_DIR}"

log() {
    echo "[mul-eval] $*"
}

run_step() {
    local label="$1"
    shift
    log "RUN ${label}"
    if "$@"; then
        log "PASS ${label}"
        return 0
    fi
    log "WARN ${label} failed; keeping existing results and continuing"
    return 1
}

check_image_dependencies() {
    if python3 - <<'PY'
import numpy
from PIL import Image
import matplotlib
print("Image benchmark dependencies OK")
PY
    then
        return 0
    fi
    echo "[mul-eval] ERROR image benchmark dependencies are missing"
    echo "[mul-eval] Please run:"
    echo "[mul-eval]   python3 -m pip install -r experiments/mul_eval/requirements.txt"
    return 1
}

run_program_stability() {
    local log_root="${RESULTS_DIR}/program_logs"
    local vcd_sink_base="/tmp/phoenix_mul_eval_vcd_sink"
    local programs=()
    local program
    local mode
    local status
    local note
    local log_file
    local exit_code
    local mulcsr
    local make_target
    local make_project

    mkdir -p "${log_root}"
    ln -sf /dev/null "${vcd_sink_base}.vcd"
    echo "program,mode,alucsr,mulcsr,divcsr,status,cycles,notes" > "${PROGRAM_SUMMARY}"

    for cmd in make timeout iverilog vvp python3 riscv64-unknown-elf-gcc; do
        if ! command -v "${cmd}" >/dev/null 2>&1; then
            echo "program_probe,exact,0,0,0,SKIPPED,,missing command: ${cmd}" >> "${PROGRAM_SUMMARY}"
            echo "program_probe,sha_mul,0,0x00000003,0,SKIPPED,,missing command: ${cmd}" >> "${PROGRAM_SUMMARY}"
            return 0
        fi
    done

    if [ -d "${ROOT_DIR}/Dhrystone" ]; then
        programs+=("dhrystone")
    fi

    for program in fibonacci factorial find_max_array sum1ton bubble_sort; do
        if [ -d "${ROOT_DIR}/Software/Sample_C_Codes/${program}" ]; then
            programs+=("sample:${program}")
        fi
    done

    if [ "${#programs[@]}" -eq 0 ]; then
        echo "program_probe,exact,0,0,0,SKIPPED,,no dhrystone or sample fallback programs found" >> "${PROGRAM_SUMMARY}"
        echo "program_probe,sha_mul,0,0x00000003,0,SKIPPED,,no dhrystone or sample fallback programs found" >> "${PROGRAM_SUMMARY}"
        return 0
    fi

    for program in "${programs[@]}"; do
        for mode in exact sha_mul; do
            if [ "${mode}" = "exact" ]; then
                mulcsr="0"
            else
                mulcsr="0x00000003"
            fi

            log_file="${log_root}/${mode}_${program//:/_}.log"
            mkdir -p "$(dirname "${log_file}")"

            if [ "${program}" = "dhrystone" ]; then
                make_target="dhrystone"
                make_project=""
            else
                make_target="sample"
                make_project="project=${program#sample:}"
            fi

            log "RUN program ${program} mode=${mode}"
            (
                cd "${ROOT_DIR}" || exit 1
                if [ -n "${make_project}" ]; then
                    timeout "${PROGRAM_TIMEOUT}s" make \
                        PHOENIX_ALUCSR_INIT=0 \
                        PHOENIX_MULCSR_INIT="${mulcsr}" \
                        PHOENIX_DIVCSR_INIT=0 \
                        PHOENIX_VERILOG_DEFINES="-DDUMPFILE_PATH=\\\"${vcd_sink_base}\\\"" \
                        USE_PREBUILT_FIBONACCI=0 \
                        "${make_target}" "${make_project}"
                else
                    timeout "${PROGRAM_TIMEOUT}s" make \
                        PHOENIX_ALUCSR_INIT=0 \
                        PHOENIX_MULCSR_INIT="${mulcsr}" \
                        PHOENIX_DIVCSR_INIT=0 \
                        PHOENIX_VERILOG_DEFINES="-DDUMPFILE_PATH=\\\"${vcd_sink_base}\\\"" \
                        USE_PREBUILT_FIBONACCI=0 \
                        "${make_target}"
                fi
            ) > "${log_file}" 2>&1
            exit_code=$?

            if [ "${exit_code}" -eq 0 ] && grep -q -- "--> EXECUTION FINISHED" "${log_file}"; then
                status="PASS"
                note="completed; log=${log_file#${ROOT_DIR}/}"
            elif [ "${exit_code}" -eq 124 ]; then
                status="TIMEOUT"
                note="timed out after ${PROGRAM_TIMEOUT}s; log=${log_file#${ROOT_DIR}/}"
            else
                status="FAIL"
                note="exit_code=${exit_code}; log=${log_file#${ROOT_DIR}/}"
            fi

            echo "${program},${mode},0,${mulcsr},0,${status},,${note}" >> "${PROGRAM_SUMMARY}"

        done
    done
}

run_rtl_compare() {
    local benchmark="$1"
    local vectors="$2"
    local out_csv="$3"

    if [ ! -f "${MUL_COMPARE_VVP}" ]; then
        iverilog -IModules -o "${MUL_COMPARE_VVP}" Modules/Multiplier_Unit_MulCompare_Testbench.v
    fi

    vvp "${MUL_COMPARE_VVP}" "+VECTORS=${vectors}" "+OUT=${out_csv}" +ORIG_ER=0
    python3 experiments/mul_eval/parse_mul_rtl_results.py --input "${out_csv}" --benchmark "${benchmark}"
}

generate_report() {
    python3 - <<'PY'
import csv
import json
import math
import shutil
from pathlib import Path

root = Path.cwd()
results = root / "experiments" / "mul_eval" / "results"
doc_report = root / "Documents" / "bishe" / "SHA-MUL误差容忍性Benchmark评估说明.md"
report = results / "mul_eval_report.md"
summary_path = results / "mul_error_summary.json"
compare_summary_path = results / "mul_error_compare_summary.json"


def load_json(path):
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def load_csv(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def fmt(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return "%.6g" % value
    return str(value)


def metric_table(summary, keys):
    lines = ["| Benchmark | Cases | ER | MAE | MSE | MaxAE | ME | NMED | +Err | -Err | Zero |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key in keys:
        item = summary.get(key)
        if not item:
            continue
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            key,
            item.get("num_cases", ""),
            fmt(item.get("ER")),
            fmt(item.get("MAE")),
            fmt(item.get("MSE")),
            fmt(item.get("MaxAE")),
            fmt(item.get("ME")),
            fmt(item.get("NMED")),
            fmt(item.get("positive_error_ratio")),
            fmt(item.get("negative_error_ratio")),
            fmt(item.get("zero_error_ratio")),
        ))
    if len(lines) == 2:
        lines.append("| pending |  |  |  |  |  |  |  |  |  |  |")
    return "\n".join(lines)


def compare_metric_table(summary, keys):
    lines = ["| Benchmark | Design | Cases | ER | MAE | MSE | MaxAE | ME | NMED | +Err | -Err | Zero |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    design_names = {
        "original": "Original Approx MUL",
        "sha": "Threshold Half-fill SHA-MUL",
        "threshold_sha": "Threshold Half-fill SHA-MUL",
    }
    for key in keys:
        item = summary.get(key, {})
        for design in ("original", "threshold_sha"):
            if design not in item:
                continue
            data = item[design]
            lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                key,
                design_names[design],
                data.get("num_cases", ""),
                fmt(data.get("ER")),
                fmt(data.get("MAE")),
                fmt(data.get("MSE")),
                fmt(data.get("MaxAE")),
                fmt(data.get("ME")),
                fmt(data.get("NMED")),
                fmt(data.get("positive_error_ratio")),
                fmt(data.get("negative_error_ratio")),
                fmt(data.get("zero_error_ratio")),
            ))
    if len(lines) == 2:
        lines.append("| pending | Original Approx MUL |  |  |  |  |  |  |  |  |  |  |")
        lines.append("| pending | Threshold Half-fill SHA-MUL |  |  |  |  |  |  |  |  |  |  |")
    return "\n".join(lines)


def image_table(rows):
    lines = ["| Task | Image | Design | MAE | MSE | PSNR | SSIM | MaxAE | Changed | Within-1 | Status | Notes |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for row in rows:
        if row.get("design", "") not in ("original", "sha", "threshold_sha"):
            continue
        design_name = {
            "original": "Original Approx MUL",
            "sha": "Threshold Half-fill SHA-MUL",
            "threshold_sha": "Threshold Half-fill SHA-MUL",
        }.get(row.get("design", ""), row.get("design", ""))
        lines.append("| {task} | {image} | {design} | {MAE} | {MSE} | {PSNR} | {SSIM} | {MaxAE} | {changed_ratio} | {within1_ratio} | {status} | {notes} |".format(
            task=row.get("task", ""),
            image=row.get("image", ""),
            design=design_name,
            MAE=fmt(float(row["MAE"])) if row.get("MAE") else "",
            MSE=fmt(float(row["MSE"])) if row.get("MSE") else "",
            PSNR=fmt(float(row["PSNR"])) if row.get("PSNR") and row["PSNR"] != "inf" else row.get("PSNR", ""),
            SSIM=fmt(float(row["SSIM"])) if row.get("SSIM") else "",
            MaxAE=row.get("MaxAE", ""),
            changed_ratio=fmt(float(row["changed_ratio"])) if row.get("changed_ratio") else "",
            within1_ratio=fmt(float(row["within1_ratio"])) if row.get("within1_ratio") else "",
            status=row.get("status", ""),
            notes=row.get("notes", "").replace("|", "/"),
        ))
    if len(lines) == 2:
        lines.append("| pending |  |  |  |  |  |  |  |  |  |  |  |")
    return "\n".join(lines)


def program_table(rows):
    lines = ["| Program | Mode | alucsr | mulcsr | divcsr | Status | Cycles | Notes |",
             "|---|---|---:|---:|---:|---|---:|---|"]
    for row in rows:
        lines.append("| {program} | {mode} | {alucsr} | {mulcsr} | {divcsr} | {status} | {cycles} | {notes} |".format(**row))
    if len(lines) == 2:
        lines.append("| pending |  |  |  |  |  |  |  |")
    return "\n".join(lines)


summary = load_json(summary_path)
compare_summary = load_json(compare_summary_path)
gaussian_rows = load_csv(results / "image_gaussian_summary.csv")
sobel_rows = load_csv(results / "image_sobel_summary.csv")
program_rows = load_csv(results / "program_stability_summary.csv")
image_rows = gaussian_rows + sobel_rows
active_image_rows = [row for row in image_rows if row.get("design", "") in ("original", "sha", "threshold_sha")]

dataset_source = "synthetic_fallback"
image_deps = "numpy/Pillow/matplotlib dependency status not checked"
try:
    import numpy  # noqa: F401
    from PIL import Image  # noqa: F401
    import matplotlib  # noqa: F401
    image_deps = "numpy/Pillow/matplotlib detected"
except Exception as exc:
    image_deps = "image dependency missing: %s" % exc

gaussian_ok = any(row.get("status") == "OK" for row in gaussian_rows)
sobel_ok = any(row.get("status") == "OK" for row in sobel_rows)
if active_image_rows and all(row.get("source") == "dependency_missing" for row in active_image_rows):
    dataset_source = "image benchmark skipped because numpy/Pillow is unavailable"
elif active_image_rows and any(row.get("source") == "USC-SIPI" for row in active_image_rows):
    dataset_source = "USC-SIPI"
elif active_image_rows and any(row.get("source") == "synthetic_fallback" for row in active_image_rows):
    dataset_source = "synthetic_fallback"
elif active_image_rows and any(row.get("source") == "dataset" for row in active_image_rows):
    dataset_source = "user-provided dataset"

if gaussian_ok and sobel_ok and dataset_source == "synthetic_fallback":
    image_conclusion = "图像 benchmark 已在 synthetic fallback 上跑通，但该结果主要用于验证流程；当前 SHA-MUL 的 synthetic 图像 PSNR/SSIM 较低，正式应用级误差容忍性结论仍建议使用 USC-SIPI 或 Kodak 图像集补充。"
elif gaussian_ok and sobel_ok:
    image_conclusion = "Gaussian Blur 和 Sobel Edge Detection 均已完成，可结合 PSNR/SSIM/MAE 判断图像应用级误差影响。"
else:
    image_conclusion = "图像 benchmark 尚未完整完成，不能据此判断应用级误差容忍性。"

content = """# SHA-MUL 误差容忍性 Benchmark 评估说明

## 1. 实验目的

本实验用于评估当前有效的 Threshold Half-fill SHA-MUL 在器件级与应用级工作负载下的误差容忍性，并验证其接入 phoeniX 乘法单元后不会破坏基础程序执行流程。

## 2. Benchmark 选择原因

- Exhaustive 8-bit multiplication 覆盖图像像素常见范围内的全部输入组合。
- Random 32-bit multiplication 刻画全 32 位、小数值、图像类三种输入分布。
- Gaussian Blur 和 Sobel Edge Detection 分别代表平滑滤波与边缘检测两类图像误差容忍工作负载。
- 程序稳定性测试用于确认 exact 与 SHA-MUL 模式均能完成处理器级仿真流程。

## 3. 评估对象

- Exact Multiplier：Python 中的精确低 32 位无符号乘法模型。
- Original Approximate Multiplier：通过 `Multiplier_Unit_MulCompare_Testbench.v` 直接导出 RTL 结果，避免手写不准确的 Python 模型。
- Threshold Half-fill SHA-MUL：与当前 RTL 一致，低位代表值为 `{{L[7], (L[6:0] >= 7'd16), 6'b000000}}`。
- LPQ-SHA-MUL：历史归档设计。该方案仅针对小系数卷积核修补误差，不具备通用近似乘法器定位，且 cell count 未显著减少；后续默认 benchmark 不再将其作为比较对象。

## 4. 误差指标定义

- ER：错误率，近似乘法结果与 exact 不一致的比例。
- MAE：平均绝对误差。
- MSE：均方误差。
- MaxAE：最大绝对误差。
- ME：平均有符号误差，`approx - exact`。
- NMED：`MAE / (2^32 - 1)`。
- PSNR/SSIM：图像质量指标；SSIM 为全图简化实现。

## 5. Exhaustive 8-bit 结果摘要

{exhaustive_compare}

## 6. Random 32-bit 结果摘要

{random_compare}

## 7. Gaussian Blur 结果摘要

当前图像依赖：{image_deps}。Gaussian Blur 完成状态：{gaussian_status}。

{gaussian}

## 8. Sobel Edge Detection 结果摘要

当前图像数据源：{dataset_source}。Sobel Edge Detection 完成状态：{sobel_status}。

{sobel}

## 9. 程序稳定性测试摘要

{program}

## 10. 结论与局限性

本实验用于评估当前有效 SHA-MUL 设计在器件级与应用级工作负载下的误差容忍性。器件级实验用于刻画近似乘法器的误差分布，图像类实验用于判断误差在滤波与边缘检测任务中的应用质量影响，程序稳定性实验用于验证 SHA-MUL 接入后是否破坏处理器级执行流程。若图像 PSNR/SSIM 仍处于可接受范围，且程序稳定性测试通过，则可以说明该近似乘法器适合用于图像类误差容忍工作负载；但对于控制敏感或要求精确乘法结果的程序，仍应保持精确模式。

当前图像数据源：{dataset_source}。{image_conclusion} 如果未使用 USC-SIPI，synthetic fallback 仅用于验证流程可运行，正式论文实验建议替换为 USC-SIPI 或其他公开图像库。器件级 Original Approximate Multiplier 已通过 RTL testbench 纳入统计；图像 benchmark 也设计为通过 RTL 乘法查表获得 original、threshold_sha 两路结果。Threshold Half-fill SHA-MUL 的代表值集合较少，会将 1/2/4 映射为 0，并将 17 映射为 64；该结论将作为后续 PHX-SAP-T8/PHX-SAP-C12 等结构级近似乘法器改进的基线。若图像依赖缺失或程序仿真超时，则不能据此判断应用级质量或处理器级稳定性。
""".format(
    exhaustive_compare=compare_metric_table(compare_summary, ["exhaustive8"]) if compare_summary else metric_table(summary, ["exhaustive8"]),
    random_compare=compare_metric_table(compare_summary, ["random32_uniform32", "random32_small12", "random32_image_like"]) if compare_summary else metric_table(summary, ["random32_uniform32", "random32_small12", "random32_image_like"]),
    gaussian=image_table(gaussian_rows),
    sobel=image_table(sobel_rows),
    program=program_table(program_rows),
    dataset_source=dataset_source,
    image_deps=image_deps,
    gaussian_status="OK" if gaussian_ok else "SKIPPED/MISSING",
    sobel_status="OK" if sobel_ok else "SKIPPED/MISSING",
    image_conclusion=image_conclusion,
)

results.mkdir(parents=True, exist_ok=True)
report.write_text(content, encoding="utf-8")
doc_report.write_text(content, encoding="utf-8")
print("Wrote %s" % report.relative_to(root))
print("Wrote %s" % doc_report.relative_to(root))
PY
}

cd "${ROOT_DIR}" || exit 1

if [ "${1:-}" = "--report-only" ]; then
    generate_report
    exit 0
fi

if [ "${1:-}" = "--program-only" ]; then
    run_program_stability
    exit 0
fi

if [ "${1:-}" = "--visual-only" ]; then
    python3 experiments/mul_eval/generate_mul_visualizations.py
    exit 0
fi

run_step "exhaustive8 device error" python3 experiments/mul_eval/evaluate_mul_error.py --mode exhaustive8 || true
run_step "random32 device error" python3 experiments/mul_eval/evaluate_mul_error.py --mode random32 --num-samples "${RANDOM_SAMPLES}" --seed 2026 --dist all || true
run_step "generate exhaustive8 RTL vectors" python3 experiments/mul_eval/generate_mul_vectors.py --mode exhaustive8 || true
run_step "generate random32 RTL vectors" python3 experiments/mul_eval/generate_mul_vectors.py --mode random32 --num-samples "${RANDOM_SAMPLES}" --seed 2026 --dist all || true
run_step "compile RTL multiplier compare testbench" iverilog -IModules -o "${MUL_COMPARE_VVP}" Modules/Multiplier_Unit_MulCompare_Testbench.v || true
run_step "RTL compare exhaustive8" run_rtl_compare exhaustive8 experiments/mul_eval/results/vectors_exhaustive8.hex experiments/mul_eval/results/mul_rtl_exhaustive8.csv || true
run_step "RTL compare random32 uniform32" run_rtl_compare random32_uniform32 experiments/mul_eval/results/vectors_random32_uniform32.hex experiments/mul_eval/results/mul_rtl_random32_uniform32.csv || true
run_step "RTL compare random32 small12" run_rtl_compare random32_small12 experiments/mul_eval/results/vectors_random32_small12.hex experiments/mul_eval/results/mul_rtl_random32_small12.csv || true
run_step "RTL compare random32 image_like" run_rtl_compare random32_image_like experiments/mul_eval/results/vectors_random32_image_like.hex experiments/mul_eval/results/mul_rtl_random32_image_like.csv || true
check_image_dependencies || exit 1
run_step "gaussian image benchmark" python3 experiments/mul_eval/evaluate_mul_image.py --task gaussian --dataset datasets/USC-SIPI --max-images "${MAX_IMAGES}" --size "${IMAGE_SIZE}" || true
run_step "sobel image benchmark" python3 experiments/mul_eval/evaluate_mul_image.py --task sobel --dataset datasets/USC-SIPI --max-images "${MAX_IMAGES}" --size "${IMAGE_SIZE}" || true
run_step "program stability benchmark" run_program_stability || true
run_step "markdown report generation" generate_report || true
run_step "visualization generation" python3 experiments/mul_eval/generate_mul_visualizations.py || true

log "Visualization files generated under:"
log "  experiments/mul_eval/results/figures/"
log "  Documents/bishe/visualizations_mul/"

log "Result files:"
find "${RESULTS_DIR}" -maxdepth 2 -type f | sort | sed "s#${ROOT_DIR}/#  #"
