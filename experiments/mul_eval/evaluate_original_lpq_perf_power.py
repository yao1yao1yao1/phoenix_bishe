#!/usr/bin/env python3
"""Summarize Original Approx MUL vs LPQ-SHA-MUL performance and power proxies."""

import argparse
import csv
import json
import math
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
POWER_DIR = RESULTS_DIR / "power"
DOC_DIR = ROOT / "Documents" / "bishe"
SYNTH_WRAPPER = ROOT / "experiments" / "mul_eval" / "mul_power_wrappers.v"
RTL_SOURCE = ROOT / "Modules" / "Multiplier_Unit.v"
DESIGNS = ("original", "lpq_sha")
DESIGN_LABELS = {
    "original": "Original Approx MUL",
    "lpq_sha": "LPQ-SHA-MUL",
}
BENCHMARKS = ("exhaustive8", "random32_uniform32", "random32_small12", "random32_image_like")
IMAGE_TASKS = ("gaussian", "sobel")
UINT32_MAX = (1 << 32) - 1


def fmt(value):
    if value is None or value == "":
        return ""
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return "%.6g" % value
    return str(value)


def parse_float(value, default=None):
    if value is None or value == "":
        return default
    if value == "inf":
        return float("inf")
    return float(value)


def hamming32(a, b):
    return popcount32((int(a) ^ int(b)) & UINT32_MAX)


def popcount32(value):
    value = int(value) & UINT32_MAX
    count = 0
    while value:
        value &= value - 1
        count += 1
    return count


def load_json(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def parse_yosys_stat(text):
    counts = {
        "number_of_wires": 0,
        "number_of_wire_bits": 0,
        "number_of_public_wires": 0,
        "number_of_public_wire_bits": 0,
        "number_of_memories": 0,
        "number_of_memory_bits": 0,
        "number_of_processes": 0,
        "number_of_cells": 0,
    }
    cells = {}
    count_re = re.compile(r"^\s*Number of ([A-Za-z ]+):\s+([0-9]+)\s*$")
    cell_re = re.compile(r"^\s+(\$?\S+)\s+([0-9]+)\s*$")
    in_cells = False
    for line in text.splitlines():
        count_match = count_re.match(line)
        if count_match:
            key = "number_of_" + count_match.group(1).strip().lower().replace(" ", "_")
            if key in counts:
                counts[key] = int(count_match.group(2))
            in_cells = key == "number_of_cells"
            if in_cells:
                cells = {}
            continue
        if in_cells:
            cell_match = cell_re.match(line)
            if cell_match:
                cells[cell_match.group(1)] = cells.get(cell_match.group(1), 0) + int(cell_match.group(2))
            elif line.strip() == "" or line.lstrip().startswith("==="):
                in_cells = False
    return counts, cells


def prepare_synth_source(date_prefix):
    source = RTL_SOURCE.read_text(encoding="utf-8")
    source = source.replace(
        "for (genvar i = 1; i < 9; i = i + 1)",
        "genvar i;\n        for (i = 1; i < 9; i = i + 1)",
    )
    wrapper = SYNTH_WRAPPER.read_text(encoding="utf-8")
    wrapper = "\n".join(line for line in wrapper.splitlines() if not line.strip().startswith("`include"))
    synth_source = POWER_DIR / ("%s_mul_synth_source.v" % date_prefix)
    synth_source.write_text(source + "\n\n" + wrapper + "\n", encoding="utf-8")
    return synth_source


def run_yosys(top, out_prefix, synth_source):
    stat_path = POWER_DIR / ("%s_stat.txt" % out_prefix)
    log_path = POWER_DIR / ("%s_yosys.log" % out_prefix)
    json_path = POWER_DIR / ("%s_netlist.json" % out_prefix)
    cmd = [
        "yosys",
        "-p",
        "read_verilog -I Modules %s; synth -top %s; abc -g AND,OR,XOR,XNOR,MUX; tee -o %s stat -width; write_json %s"
        % (synth_source.relative_to(ROOT), top, stat_path.relative_to(ROOT), json_path.relative_to(ROOT)),
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log_path.write_text(proc.stdout, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError("yosys failed for %s, see %s" % (top, log_path.relative_to(ROOT)))
    text = stat_path.read_text(encoding="utf-8", errors="replace")
    counts, cells = parse_yosys_stat(text)
    row = {
        "design": out_prefix,
        "top": top,
        "stat_file": str(stat_path.relative_to(ROOT)),
        "log_file": str(log_path.relative_to(ROOT)),
        "number_of_wire_bits": counts["number_of_wire_bits"],
        "number_of_cells": counts["number_of_cells"],
        "cell_and": cells.get("$_AND_", 0) + cells.get("$_ANDNOT_", 0),
        "cell_or": cells.get("$_OR_", 0) + cells.get("$_ORNOT_", 0),
        "cell_xor": cells.get("$_XOR_", 0) + cells.get("$_XNOR_", 0),
        "cell_mux": cells.get("$_MUX_", 0),
        "cell_not": cells.get("$_NOT_", 0),
        "cell_other": counts["number_of_cells"] - sum([
            cells.get("$_AND_", 0), cells.get("$_ANDNOT_", 0),
            cells.get("$_OR_", 0), cells.get("$_ORNOT_", 0),
            cells.get("$_XOR_", 0), cells.get("$_XNOR_", 0),
            cells.get("$_MUX_", 0), cells.get("$_NOT_", 0),
        ]),
    }
    return row


def synthesize_power_proxy(date_prefix):
    POWER_DIR.mkdir(parents=True, exist_ok=True)
    synth_source = prepare_synth_source(date_prefix)
    rows = [
        run_yosys("original_mul_power_top", "original", synth_source),
        run_yosys("lpq_sha_mul_power_top", "lpq_sha", synth_source),
    ]
    original_cells = next((r["number_of_cells"] for r in rows if r["design"] == "original"), 0)
    original_wires = next((r["number_of_wire_bits"] for r in rows if r["design"] == "original"), 0)
    for row in rows:
        row["cell_ratio_vs_original"] = row["number_of_cells"] / original_cells if original_cells else ""
        row["wire_bit_ratio_vs_original"] = row["number_of_wire_bits"] / original_wires if original_wires else ""
        row["power_metric_type"] = "generic_gate_area_proxy_not_real_power"
    out_csv = POWER_DIR / ("%s_original_lpq_synthesis_proxy.csv" % date_prefix)
    fields = [
        "design", "top", "number_of_wire_bits", "number_of_cells",
        "cell_and", "cell_or", "cell_xor", "cell_mux", "cell_not", "cell_other",
        "cell_ratio_vs_original", "wire_bit_ratio_vs_original", "power_metric_type",
        "stat_file", "log_file",
    ]
    write_csv(out_csv, rows, fields)
    return rows, out_csv


def summarize_device_metrics():
    summary = load_json(RESULTS_DIR / "mul_error_compare_summary.json")
    rows = []
    for bench in BENCHMARKS:
        item = summary.get(bench, {})
        for design in DESIGNS:
            data = item.get(design)
            if not data:
                continue
            rows.append({
                "benchmark": bench,
                "design": design,
                "label": DESIGN_LABELS[design],
                "num_cases": data.get("num_cases", ""),
                "ER": data.get("ER", ""),
                "MAE": data.get("MAE", ""),
                "MSE": data.get("MSE", ""),
                "MaxAE": data.get("MaxAE", ""),
                "ME": data.get("ME", ""),
                "NMED": data.get("NMED", ""),
                "xz_count": data.get("xz_count", ""),
            })
    return rows


def average_image_metrics(path):
    rows = [row for row in read_csv(path) if row.get("status") == "OK" and row.get("design") in DESIGNS]
    out = []
    for design in DESIGNS:
        items = [row for row in rows if row["design"] == design]
        if not items:
            continue
        psnr_values = [parse_float(row.get("PSNR")) for row in items if parse_float(row.get("PSNR")) is not None and not math.isinf(parse_float(row.get("PSNR")))]
        out.append({
            "task": items[0].get("task", path.stem),
            "design": design,
            "label": DESIGN_LABELS[design],
            "source": ",".join(sorted(set(row.get("source", "") for row in items))),
            "num_images": len(items),
            "avg_MAE": sum(parse_float(row.get("MAE"), 0.0) for row in items) / len(items),
            "avg_MSE": sum(parse_float(row.get("MSE"), 0.0) for row in items) / len(items),
            "avg_PSNR": float("inf") if not psnr_values else sum(psnr_values) / len(psnr_values),
            "avg_SSIM": sum(parse_float(row.get("SSIM"), 0.0) for row in items) / len(items),
            "MaxAE": max(int(float(row.get("MaxAE", 0))) for row in items),
        })
    return out


def summarize_image_metrics():
    rows = []
    rows.extend(average_image_metrics(RESULTS_DIR / "image_gaussian_summary.csv"))
    rows.extend(average_image_metrics(RESULTS_DIR / "image_sobel_summary.csv"))
    return rows


def summarize_paper_sharpening():
    rows = [row for row in read_csv(RESULTS_DIR / "paper_sharpening" / "paper_sharpening_summary.csv") if row.get("status") == "OK"]
    out = []
    keys = [
        ("original", "0", "Original Approx MUL L0"),
        ("original", "6", "Original Approx MUL L6"),
        ("lpq_sha", "low_value_preserved_quantized", "LPQ-SHA-MUL"),
    ]
    for design, level, label in keys:
        items = [row for row in rows if row.get("design") == design and row.get("error_level") == level]
        if not items:
            continue
        psnr_values = [parse_float(row.get("PSNR")) for row in items if parse_float(row.get("PSNR")) is not None and not math.isinf(parse_float(row.get("PSNR")))]
        out.append({
            "task": "paper_sharpening",
            "design": design,
            "label": label,
            "error_level": level,
            "source": ",".join(sorted(set(row.get("source", "") for row in items))),
            "num_images": len(items),
            "avg_MAE": sum(parse_float(row.get("MAE"), 0.0) for row in items) / len(items),
            "avg_MSE": sum(parse_float(row.get("MSE"), 0.0) for row in items) / len(items),
            "avg_PSNR": float("inf") if not psnr_values else sum(psnr_values) / len(psnr_values),
            "avg_SSIM": sum(parse_float(row.get("SSIM"), 0.0) for row in items) / len(items),
            "MaxAE": max(int(float(row.get("MaxAE", 0))) for row in items),
        })
    return out


def summarize_switching_proxy(date_prefix):
    files = {
        "exhaustive8": RESULTS_DIR / "mul_rtl_exhaustive8.csv",
        "random32_small12": RESULTS_DIR / "mul_rtl_random32_small12.csv",
        "random32_image_like": RESULTS_DIR / "mul_rtl_random32_image_like.csv",
    }
    out = []
    for bench, path in files.items():
        rows = [row for row in read_csv(path) if row.get("status") == "OK"]
        if not rows:
            continue
        for design, column in (("original", "original32"), ("lpq_sha", "lpq_sha32")):
            prev = None
            toggles = 0
            ones = 0
            for row in rows:
                value = int(row[column])
                ones += popcount32(value)
                if prev is not None:
                    toggles += hamming32(prev, value)
                prev = value
            transitions = max(len(rows) - 1, 1)
            out.append({
                "benchmark": bench,
                "design": design,
                "label": DESIGN_LABELS[design],
                "num_cases": len(rows),
                "output_toggle_bits": toggles,
                "output_toggle_bits_per_transition": toggles / transitions,
                "normalized_output_toggle_activity": (toggles / transitions) / 32.0,
                "avg_output_one_bits": ones / len(rows),
                "proxy_note": "RTL output switching proxy only, not internal dynamic power",
            })
    out_csv = POWER_DIR / ("%s_original_lpq_switching_proxy.csv" % date_prefix)
    fields = [
        "benchmark", "design", "label", "num_cases", "output_toggle_bits",
        "output_toggle_bits_per_transition", "normalized_output_toggle_activity",
        "avg_output_one_bits", "proxy_note",
    ]
    write_csv(out_csv, out, fields)
    return out, out_csv


def markdown_table(rows, fields):
    lines = ["| " + " | ".join(fields) + " |", "| " + " | ".join(["---"] * len(fields)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(fmt(row.get(field, "")) for field in fields) + " |")
    if len(lines) == 2:
        lines.append("| " + " | ".join([""] * len(fields)) + " |")
    return "\n".join(lines)


def write_report(date_prefix, device_rows, image_rows, sharpening_rows, synth_rows, switching_rows, output_csvs):
    report_name = "%s_Original_LPQ乘法器性能功耗评估说明.md" % date_prefix
    report_path = DOC_DIR / report_name
    result_report = RESULTS_DIR / report_name
    DOC_DIR.mkdir(parents=True, exist_ok=True)

    synth_original = next((row for row in synth_rows if row["design"] == "original"), {})
    synth_lpq = next((row for row in synth_rows if row["design"] == "lpq_sha"), {})
    cell_ratio = synth_lpq.get("cell_ratio_vs_original", "")
    wire_ratio = synth_lpq.get("wire_bit_ratio_vs_original", "")
    source_values = sorted(set(row.get("source", "") for row in image_rows + sharpening_rows if row.get("source")))
    source_note = ", ".join(source_values) if source_values else "unknown"

    content = """# Original Approx MUL 与 LPQ-SHA-MUL 性能功耗评估说明

## 1. 实验目的

本文档重新评估 phoeniX 原有近似乘法器 `Original Approx MUL` 与本文新增 `LPQ-SHA-MUL` 的误差性能、图像应用质量和功耗/面积代理指标。评估遵守当前课题背景：不改变全局译码、寄存器堆、流水线寄存器、CSR 文件和顶层控制逻辑，仅比较 `Multiplier_Unit` 局部乘法路径。

## 2. 评估对象

- Original Approx MUL：`Approximate_Accuracy_Controllable_Multiplier`，当前比较使用 `ORIG_ER=0`。
- LPQ-SHA-MUL：`lpq_sha_mul`，等价 CSR 配置 `mulcsr = 32'h0000_0005`。

## 3. 误差性能评估

{device_table}

## 4. 图像应用级性能评估

图像数据源：{source_note}。如果数据源为 `synthetic_fallback`，结果只用于流程验证，不作为正式论文图像质量结论。

{image_table}

## 5. 5x5 Sharpening 对比

{sharpening_table}

## 6. 功耗/面积代理评估

当前仓库没有标准单元库、版图寄生参数和 SAIF/VCD 功耗回标流程，因此本次不报告真实功耗数值。这里使用两类代理指标：

1. Yosys generic-gate synthesis cell count：反映组合逻辑规模，可作为面积和静态/动态功耗趋势的粗略代理。
2. RTL 输出切换活动：统计固定输入序列下低 32 位输出的 Hamming toggle，只能反映输出侧活动，不能等同内部动态功耗。

{synth_table}

LPQ 相对 Original 的 generic cell ratio 为 `{cell_ratio}`，wire-bit ratio 为 `{wire_ratio}`。该结果说明当前 `lpq_sha_mul` 在 generic synthesis 视角下的结构规模趋势，但不能直接换算为 mW/uW。

## 7. 输出切换活动代理

{switching_table}

## 8. 结论

从误差性能看，LPQ-SHA-MUL 在 exhaustive8、small12 和 image_like 等低值或图像类输入分布上，相比 Original Approx MUL 明显降低 MAE/NMED。在 Gaussian 与 Sobel 图像 workload 中，LPQ-SHA-MUL 当前也保持较好的 PSNR/SSIM 表现。

从功耗角度看，LPQ-SHA-MUL 的低功耗依据主要来自结构机制：`L < 16` 保留小值，`L >= 16` 时清零低 4 位，从而降低部分积低位复杂度和部分信号翻转。Yosys generic synthesis 和输出切换代理可以支持“具备低功耗潜力”的表述，但不能替代标准单元库下的真实功耗分析。若论文需要严格功耗结论，后续应补充目标工艺库、时序约束、SAIF/VCD 活动回标和 power report。

## 9. 生成文件

{output_files}
""".format(
        source_note=source_note,
        device_table=markdown_table(device_rows, ["benchmark", "label", "num_cases", "ER", "MAE", "MSE", "MaxAE", "ME", "NMED", "xz_count"]),
        image_table=markdown_table(image_rows, ["task", "label", "source", "num_images", "avg_MAE", "avg_MSE", "avg_PSNR", "avg_SSIM", "MaxAE"]),
        sharpening_table=markdown_table(sharpening_rows, ["task", "label", "error_level", "source", "num_images", "avg_MAE", "avg_MSE", "avg_PSNR", "avg_SSIM", "MaxAE"]),
        synth_table=markdown_table(synth_rows, ["label", "number_of_wire_bits", "number_of_cells", "cell_and", "cell_or", "cell_xor", "cell_mux", "cell_other", "cell_ratio_vs_original", "power_metric_type"]),
        switching_table=markdown_table(switching_rows, ["benchmark", "label", "num_cases", "output_toggle_bits_per_transition", "normalized_output_toggle_activity", "avg_output_one_bits"]),
        output_files="\n".join("- `%s`" % path for path in output_csvs),
        cell_ratio=fmt(cell_ratio),
        wire_ratio=fmt(wire_ratio),
    )

    report_path.write_text(content, encoding="utf-8")
    result_report.write_text(content, encoding="utf-8")
    return report_path, result_report


def main():
    parser = argparse.ArgumentParser(description="Summarize Original Approx MUL vs LPQ-SHA-MUL performance and power proxies.")
    parser.add_argument("--date", default="20260826", help="date prefix used in generated file names")
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    POWER_DIR.mkdir(parents=True, exist_ok=True)

    device_rows = summarize_device_metrics()
    image_rows = summarize_image_metrics()
    sharpening_rows = summarize_paper_sharpening()
    synth_rows, synth_csv = synthesize_power_proxy(args.date)
    for row in synth_rows:
        row["label"] = DESIGN_LABELS[row["design"]]
    switching_rows, switching_csv = summarize_switching_proxy(args.date)

    device_csv = RESULTS_DIR / ("%s_original_lpq_device_metrics.csv" % args.date)
    image_csv = RESULTS_DIR / ("%s_original_lpq_image_metrics.csv" % args.date)
    sharpening_csv = RESULTS_DIR / ("%s_original_lpq_sharpening_metrics.csv" % args.date)
    summary_json = RESULTS_DIR / ("%s_original_lpq_perf_power_summary.json" % args.date)
    write_csv(device_csv, device_rows, ["benchmark", "design", "label", "num_cases", "ER", "MAE", "MSE", "MaxAE", "ME", "NMED", "xz_count"])
    write_csv(image_csv, image_rows, ["task", "design", "label", "source", "num_images", "avg_MAE", "avg_MSE", "avg_PSNR", "avg_SSIM", "MaxAE"])
    write_csv(sharpening_csv, sharpening_rows, ["task", "design", "label", "error_level", "source", "num_images", "avg_MAE", "avg_MSE", "avg_PSNR", "avg_SSIM", "MaxAE"])
    summary_json.write_text(json.dumps({
        "date": args.date,
        "device": device_rows,
        "image": image_rows,
        "paper_sharpening": sharpening_rows,
        "synthesis_proxy": synth_rows,
        "switching_proxy": switching_rows,
        "limitations": [
            "Yosys generic synthesis is an area/power proxy, not a real standard-cell power report.",
            "RTL output switching proxy is not internal dynamic power.",
            "Synthetic fallback image results are not formal paper image-quality conclusions.",
        ],
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    report_path, result_report = write_report(
        args.date,
        device_rows,
        image_rows,
        sharpening_rows,
        synth_rows,
        switching_rows,
        [
            str(device_csv.relative_to(ROOT)),
            str(image_csv.relative_to(ROOT)),
            str(sharpening_csv.relative_to(ROOT)),
            str(synth_csv.relative_to(ROOT)),
            str(switching_csv.relative_to(ROOT)),
            str(summary_json.relative_to(ROOT)),
        ],
    )
    print("Wrote %s" % report_path.relative_to(ROOT))
    print("Wrote %s" % result_report.relative_to(ROOT))
    print("Wrote %s" % summary_json.relative_to(ROOT))


if __name__ == "__main__":
    main()
