#!/usr/bin/env python3
"""Compare Original Approx MUL and PHX-SAP-GC with device-level proxies.

The current PHX-SAP-GC RTL is a behavior-level column prototype. This script
therefore reports two kinds of numbers:

1. Exact Python-model error and output-toggle statistics for PHX-SAP-GC.
2. Structural PPA proxies for PHX-SAP-GC, compared with the existing Yosys
   synthesis proxy for Original Approx MUL.

These are not post-layout or signoff power numbers.
"""

import argparse
import csv
import json
import math
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
POWER_DIR = RESULTS_DIR / "power"
OUT_DIR = RESULTS_DIR / "phx_sap_gc"
FIG_DIR = OUT_DIR / "figures"
DOC_DIR = ROOT / "Documents" / "bishe"
DOC_FIG_DIR = DOC_DIR / "visualizations_mul" / "phx_sap_gc"

UINT32_MASK = (1 << 32) - 1
UINT32_MAX = UINT32_MASK
BENCHMARKS = ("exhaustive8", "random32_uniform32", "random32_small12", "random32_image_like")
BENCH_LABELS = {
    "exhaustive8": "exhaustive8",
    "random32_uniform32": "uniform32",
    "random32_small12": "small12",
    "random32_image_like": "image_like",
}
RTL_CSV = {
    "exhaustive8": RESULTS_DIR / "mul_rtl_exhaustive8.csv",
    "random32_uniform32": RESULTS_DIR / "mul_rtl_random32_uniform32.csv",
    "random32_small12": RESULTS_DIR / "mul_rtl_random32_small12.csv",
    "random32_image_like": RESULTS_DIR / "mul_rtl_random32_image_like.csv",
}
VECTOR_FILES = {
    "exhaustive8": RESULTS_DIR / "vectors_exhaustive8.hex",
    "random32_uniform32": RESULTS_DIR / "vectors_random32_uniform32.hex",
    "random32_small12": RESULTS_DIR / "vectors_random32_small12.hex",
    "random32_image_like": RESULTS_DIR / "vectors_random32_image_like.hex",
}


def ensure_dirs():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    DOC_FIG_DIR.mkdir(parents=True, exist_ok=True)


def popcount32(value):
    value &= UINT32_MASK
    count = 0
    while value:
        value &= value - 1
        count += 1
    return count


def hamming32(a, b):
    return popcount32((a ^ b) & UINT32_MASK)


class Metrics:
    def __init__(self):
        self.count = 0
        self.error_count = 0
        self.abs_sum = 0
        self.sq_sum = 0
        self.err_sum = 0
        self.max_abs = 0
        self.pos = 0
        self.neg = 0
        self.zero = 0

    def update(self, error):
        abs_error = abs(error)
        self.count += 1
        self.abs_sum += abs_error
        self.sq_sum += error * error
        self.err_sum += error
        self.max_abs = max(self.max_abs, abs_error)
        if error > 0:
            self.pos += 1
            self.error_count += 1
        elif error < 0:
            self.neg += 1
            self.error_count += 1
        else:
            self.zero += 1

    def as_dict(self):
        if self.count == 0:
            return {
                "num_cases": 0,
                "ER": 0.0,
                "MAE": 0.0,
                "MSE": 0.0,
                "MaxAE": 0,
                "ME": 0.0,
                "NMED": 0.0,
                "positive_error_ratio": 0.0,
                "negative_error_ratio": 0.0,
                "zero_error_ratio": 0.0,
            }
        mae = self.abs_sum / self.count
        return {
            "num_cases": self.count,
            "ER": self.error_count / self.count,
            "MAE": mae,
            "MSE": self.sq_sum / self.count,
            "MaxAE": self.max_abs,
            "ME": self.err_sum / self.count,
            "NMED": mae / UINT32_MAX,
            "positive_error_ratio": self.pos / self.count,
            "negative_error_ratio": self.neg / self.count,
            "zero_error_ratio": self.zero / self.count,
        }


def exact_mul(a, b):
    return (int(a) * int(b)) & UINT32_MASK


def exact_column_count(column, a, b):
    total = 0
    for i in range(32):
        if i <= column:
            total += ((a >> i) & 1) & ((b >> (column - i)) & 1)
    return total


def app2_style_column_count(column, a, b):
    total = 0
    group = []
    for i in range(32):
        if i <= column:
            group.append(((a >> i) & 1) & ((b >> (column - i)) & 1))
            if len(group) == 4:
                g0, g1, g2, g3 = group
                group_sum = (g0 ^ g1) | (g2 ^ g3) | ((g0 & g1) & (g2 & g3))
                group_carry = (g0 & g1) | (g2 & g3)
                total += group_sum + (group_carry << 1)
                group = []
    total += sum(group)
    return total


def low_round_estimate(g, a, b):
    edge_any = False
    edge_pair_seen = False
    if g <= 0:
        return 0
    column = g - 1
    for i in range(32):
        if i <= column:
            bit = ((a >> i) & 1) & ((b >> (column - i)) & 1)
            if bit:
                edge_pair_seen = edge_pair_seen or edge_any
                edge_any = True
    return 1 if edge_any and edge_pair_seen else 0


def phx_sap_gc_mul(a, b, g=8, exact_start=24, round_enable=False):
    a &= UINT32_MASK
    b &= UINT32_MASK
    g = max(1, min(31, int(g)))
    exact_start = max(g, min(31, int(exact_start)))
    out = 0
    carry = 0
    for column in range(32):
        if column == g:
            carry = low_round_estimate(g, a, b) if round_enable else 0
        if column >= g:
            if column < exact_start:
                total = carry + app2_style_column_count(column, a, b)
            else:
                total = carry + exact_column_count(column, a, b)
            if total & 1:
                out |= 1 << column
            carry = total >> 1
    return out & UINT32_MASK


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


def read_existing_original_summary():
    path = RESULTS_DIR / "mul_error_compare_summary.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for benchmark in BENCHMARKS:
        original = data.get(benchmark, {}).get("original")
        if original:
            out[benchmark] = original
    return out


def iter_vectors(benchmark, sample_limit=None):
    if benchmark == "exhaustive8":
        for a in range(256):
            for b in range(256):
                yield a, b
        return

    path = VECTOR_FILES[benchmark]
    count = 0
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) != 2:
                    continue
                yield int(parts[0], 16), int(parts[1], 16)
                count += 1
                if sample_limit is not None and count >= sample_limit:
                    return
        return

    rng = random.Random(2026 + sum(ord(ch) for ch in benchmark))
    limit = sample_limit or 100000
    for _ in range(limit):
        if benchmark == "random32_uniform32":
            yield rng.getrandbits(32), rng.getrandbits(32)
        elif benchmark == "random32_small12":
            yield rng.randrange(4096), rng.randrange(4096)
        else:
            yield rng.randrange(256), rng.randrange(256)


def effective_sample_limit(benchmark, sample_limit):
    return None if benchmark == "exhaustive8" else sample_limit


def original_metrics_from_rtl(sample_limit=None):
    rows = []
    summary = {}
    for benchmark in BENCHMARKS:
        metric = Metrics()
        xz_count = 0
        limit = effective_sample_limit(benchmark, sample_limit)
        for index, row in enumerate(read_csv(RTL_CSV[benchmark])):
            if limit is not None and index >= limit:
                break
            if row.get("status", "OK") != "OK":
                xz_count += 1
                continue
            metric.update(int(row["original_error"], 0))
        result = {"benchmark": benchmark, "design": "original", "label": "Original Approx MUL"}
        result.update(metric.as_dict())
        result["xz_count"] = xz_count
        summary[benchmark] = result
        rows.append(result)
    return summary, rows


def summarize_gc_errors(sample_limit=None):
    rows = []
    summary = {}
    detail_path = OUT_DIR / "phx_sap_gc_device_samples.csv"
    detail_fields = ["benchmark", "index", "a", "b", "exact32", "phx_sap_gc32", "error", "abs_error"]
    with detail_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=detail_fields)
        writer.writeheader()
        for benchmark in BENCHMARKS:
            metric = Metrics()
            limit = effective_sample_limit(benchmark, sample_limit)
            for index, (a, b) in enumerate(iter_vectors(benchmark, sample_limit=limit)):
                exact = exact_mul(a, b)
                gc = phx_sap_gc_mul(a, b)
                error = gc - exact
                metric.update(error)
                if index < 4096:
                    writer.writerow({
                        "benchmark": benchmark,
                        "index": index,
                        "a": "0x%08x" % a,
                        "b": "0x%08x" % b,
                        "exact32": exact,
                        "phx_sap_gc32": gc,
                        "error": error,
                        "abs_error": abs(error),
                    })
            summary[benchmark] = metric.as_dict()
            row = {"benchmark": benchmark, "design": "phx_sap_gc", "label": "PHX-SAP-GC A8G24"}
            row.update(summary[benchmark])
            row["xz_count"] = 0
            rows.append(row)
    return summary, rows, detail_path


def original_switch_rows_from_rtl(sample_limit=None):
    rows = []
    for benchmark in BENCHMARKS:
        rtl_rows = read_csv(RTL_CSV[benchmark])
        prev = None
        toggle = 0
        ones = 0
        count = 0
        limit = effective_sample_limit(benchmark, sample_limit)
        for index, row in enumerate(rtl_rows):
            if limit is not None and index >= limit:
                break
            if row.get("status", "OK") != "OK":
                continue
            value = int(row["original32"], 0)
            ones += popcount32(value)
            if prev is not None:
                toggle += hamming32(prev, value)
            prev = value
            count += 1
        if count:
            transitions = max(count - 1, 1)
            rows.append({
                "benchmark": benchmark,
                "design": "original",
                "label": "Original Approx MUL",
                "num_cases": count,
                "output_toggle_bits": toggle,
                "output_toggle_bits_per_transition": toggle / transitions,
                "normalized_output_toggle_activity": toggle / (transitions * 32),
                "avg_output_one_bits": ones / count,
                "proxy_note": "RTL output switching proxy only, not internal dynamic power",
            })
    return rows


def gc_switch_rows(sample_limit=None):
    rows = []
    for benchmark in BENCHMARKS:
        prev = None
        toggle = 0
        ones = 0
        count = 0
        limit = effective_sample_limit(benchmark, sample_limit)
        for a, b in iter_vectors(benchmark, sample_limit=limit):
            value = phx_sap_gc_mul(a, b)
            ones += popcount32(value)
            if prev is not None:
                toggle += hamming32(prev, value)
            prev = value
            count += 1
        transitions = max(count - 1, 1)
        rows.append({
            "benchmark": benchmark,
            "design": "phx_sap_gc",
            "label": "PHX-SAP-GC A8G24",
            "num_cases": count,
            "output_toggle_bits": toggle,
            "output_toggle_bits_per_transition": toggle / transitions,
            "normalized_output_toggle_activity": toggle / (transitions * 32),
            "avg_output_one_bits": ones / count if count else 0.0,
            "proxy_note": "Model output switching proxy only, not internal dynamic power",
        })
    return rows


def read_original_synthesis_proxy():
    path = POWER_DIR / "20260826_original_lpq_synthesis_proxy.csv"
    rows = read_csv(path)
    for row in rows:
        if row.get("design") == "original":
            return {
                "design": "original",
                "label": "Original Approx MUL",
                "number_of_wire_bits": int(row["number_of_wire_bits"]),
                "number_of_cells": int(row["number_of_cells"]),
                "cell_ratio_vs_original": 1.0,
                "wire_bit_ratio_vs_original": 1.0,
                "proxy_type": row.get("power_metric_type", "yosys_generic_gate_area_proxy"),
                "note": "Existing Yosys generic-gate synthesis proxy",
            }
    return {}


def gc_structure_proxy(original_row):
    full_pp = 32 * 32
    low32_pp = sum(column + 1 for column in range(32))
    trunc_pp = sum(column + 1 for column in range(8))
    approx_pp = sum(column + 1 for column in range(8, 24))
    exact_pp = sum(column + 1 for column in range(24, 32))
    active_pp = approx_pp + exact_pp
    approx_groups = sum((column + 1) // 4 for column in range(8, 24))
    approx_leftovers = sum((column + 1) % 4 for column in range(8, 24))
    exact_guard_inputs = exact_pp
    deleted_high_triangle_pp = full_pp - low32_pp

    # Conservative structural proxy. APP2 ACP is counted as 7 primitive ops;
    # exact guard reduction is estimated as full-adder-heavy compression.
    pp_and_cost = active_pp
    approx_comp_cost = approx_groups * 7 + approx_leftovers
    exact_guard_cost = max(0, exact_guard_inputs - 8) * 5
    carry_chain_cost = (32 - 8) * 5
    estimated_cells = pp_and_cost + approx_comp_cost + exact_guard_cost + carry_chain_cost
    estimated_wire_bits = active_pp + approx_groups * 3 + exact_guard_inputs * 2 + 64

    original_cells = int(original_row.get("number_of_cells", 0) or 0)
    original_wires = int(original_row.get("number_of_wire_bits", 0) or 0)
    return {
        "design": "phx_sap_gc",
        "label": "PHX-SAP-GC A8G24",
        "number_of_wire_bits": estimated_wire_bits,
        "number_of_cells": estimated_cells,
        "cell_ratio_vs_original": estimated_cells / original_cells if original_cells else "",
        "wire_bit_ratio_vs_original": estimated_wire_bits / original_wires if original_wires else "",
        "proxy_type": "structural_estimate_for_gc_prototype_not_yosys_signoff",
        "note": "Counts only low32 active triangle, approximate middle band, exact guard, and carry-chain proxy",
        "full_pp": full_pp,
        "low32_triangle_pp": low32_pp,
        "deleted_high_triangle_pp": deleted_high_triangle_pp,
        "truncated_low_pp": trunc_pp,
        "approx_band_pp": approx_pp,
        "exact_guard_pp": exact_pp,
        "active_pp": active_pp,
        "approx_groups": approx_groups,
    }


def combine_device_rows(original_rows, gc_rows):
    rows = []
    for benchmark in BENCHMARKS:
        rows.extend([row for row in original_rows if row["benchmark"] == benchmark])
        rows.extend([row for row in gc_rows if row["benchmark"] == benchmark])
    return rows


def save_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fmt(value):
    if isinstance(value, float):
        return "%.6g" % value
    return str(value)


def try_plot(device_rows, switch_rows, ppa_rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return ["matplotlib unavailable: %s" % exc]

    warnings = []
    colors = {"original": "#4C78A8", "phx_sap_gc": "#F58518"}

    def grouped(metric, out_name, title, ylabel, log=False, rows=device_rows):
        fig, ax = plt.subplots(figsize=(10, 4.8))
        x = list(range(len(BENCHMARKS)))
        width = 0.35
        for offset, design in [(-width / 2, "original"), (width / 2, "phx_sap_gc")]:
            vals = []
            for benchmark in BENCHMARKS:
                row = next((r for r in rows if r["benchmark"] == benchmark and r["design"] == design), None)
                vals.append(float(row.get(metric, 0.0)) if row else 0.0)
            ax.bar([v + offset for v in x], vals, width=width, label=("Original" if design == "original" else "PHX-SAP-GC"), color=colors[design])
        ax.set_xticks(x)
        ax.set_xticklabels([BENCH_LABELS[b] for b in BENCHMARKS], rotation=15, ha="right")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        if log:
            ax.set_yscale("log")
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        fig.tight_layout()
        png = FIG_DIR / ("%s.png" % out_name)
        svg = FIG_DIR / ("%s.svg" % out_name)
        fig.savefig(png, dpi=180)
        fig.savefig(svg)
        fig.savefig(DOC_FIG_DIR / png.name, dpi=180)
        fig.savefig(DOC_FIG_DIR / svg.name)
        plt.close(fig)

    grouped("MAE", "phx_sap_gc_mae_compare", "MAE: Original Approx MUL vs PHX-SAP-GC", "MAE", log=True)
    grouped("NMED", "phx_sap_gc_nmed_compare", "NMED: Original Approx MUL vs PHX-SAP-GC", "NMED", log=True)
    grouped("normalized_output_toggle_activity", "phx_sap_gc_toggle_compare", "Output Toggle Activity Proxy", "toggle / transition / bit", rows=switch_rows)

    fig, ax = plt.subplots(figsize=(8, 4.8))
    labels = [row["label"] for row in ppa_rows]
    cells = [float(row["number_of_cells"]) for row in ppa_rows]
    wires = [float(row["number_of_wire_bits"]) for row in ppa_rows]
    x = range(len(labels))
    ax.bar([i - 0.18 for i in x], cells, width=0.35, label="cell proxy", color="#54A24B")
    ax.bar([i + 0.18 for i in x], wires, width=0.35, label="wire-bit proxy", color="#E45756")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, rotation=8, ha="right")
    ax.set_yscale("log")
    ax.set_title("PPA Proxy: Original Yosys vs PHX-SAP-GC Structure")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.tight_layout()
    for path in [FIG_DIR / "phx_sap_gc_ppa_proxy.png", FIG_DIR / "phx_sap_gc_ppa_proxy.svg", DOC_FIG_DIR / "phx_sap_gc_ppa_proxy.png", DOC_FIG_DIR / "phx_sap_gc_ppa_proxy.svg"]:
        fig.savefig(path, dpi=180 if path.suffix == ".png" else None)
    plt.close(fig)
    return warnings


def write_report(device_rows, switch_rows, ppa_rows, warnings, sample_limit):
    original_ppa = next(r for r in ppa_rows if r["design"] == "original")
    gc_ppa = next(r for r in ppa_rows if r["design"] == "phx_sap_gc")
    report_path = OUT_DIR / "phx_sap_gc_perf_power_report.md"
    doc_report_path = DOC_DIR / "20260827_PHX-SAP-GC性能功耗对比说明.md"

    lines = []
    lines.append("# PHX-SAP-GC 与 Original Approx MUL 性能功耗代理对比")
    lines.append("")
    lines.append("本报告比较 `Original Approx MUL` 与初版 `PHX-SAP-GC A8G24`。当前 `PHX-SAP-GC` RTL 是行为级列累加原型，因此功耗/性能部分采用结构代理和输出切换代理，不是后端 signoff power。")
    lines.append("")
    lines.append("输入规模：`exhaustive8` 使用 65536 组全量输入；随机分布使用每个向量文件前 `%s` 组输入，Original 与 PHX-SAP-GC 使用同一批样本。" % sample_limit)
    lines.append("")
    lines.append("## 1. 器件级误差")
    lines.append("")
    lines.append("| benchmark | design | cases | ER | MAE | NMED | MaxAE | ME |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for row in device_rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            row["benchmark"], row["label"], row.get("num_cases", ""), fmt(row.get("ER", "")), fmt(row.get("MAE", "")),
            fmt(row.get("NMED", "")), fmt(row.get("MaxAE", "")), fmt(row.get("ME", ""))))
    lines.append("")
    lines.append("## 2. 输出切换代理")
    lines.append("")
    lines.append("| benchmark | design | toggle/transition | normalized toggle | avg one bits |")
    lines.append("|---|---:|---:|---:|---:|")
    for row in switch_rows:
        lines.append("| %s | %s | %s | %s | %s |" % (
            row["benchmark"], row["label"], fmt(row["output_toggle_bits_per_transition"]),
            fmt(row["normalized_output_toggle_activity"]), fmt(row["avg_output_one_bits"])))
    lines.append("")
    lines.append("## 3. PPA 结构代理")
    lines.append("")
    lines.append("| design | cell proxy | wire-bit proxy | cell ratio vs original | wire ratio vs original | note |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for row in ppa_rows:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            row["label"], row["number_of_cells"], row["number_of_wire_bits"],
            fmt(row["cell_ratio_vs_original"]), fmt(row["wire_bit_ratio_vs_original"]), row["note"]))
    lines.append("")
    lines.append("PHX-SAP-GC 结构统计：")
    lines.append("")
    lines.append("- full 32x32 partial products: `%s`" % gc_ppa["full_pp"])
    lines.append("- low32 triangle partial products: `%s`" % gc_ppa["low32_triangle_pp"])
    lines.append("- deleted high-triangle partial products: `%s`" % gc_ppa["deleted_high_triangle_pp"])
    lines.append("- truncated low-column partial products: `%s`" % gc_ppa["truncated_low_pp"])
    lines.append("- active partial products after low32+low-G pruning: `%s`" % gc_ppa["active_pp"])
    lines.append("- APP2-style approximate groups in columns 8..23: `%s`" % gc_ppa["approx_groups"])
    lines.append("")
    lines.append("## 4. 结论")
    lines.append("")
    lines.append("- PHX-SAP-GC 相比 Original Approx MUL 的主要硬件收益来自 `i+j>31` 高三角删除和 `i+j<8` 低列删除。")
    lines.append("- 在 image-like / exhaustive8 分布上，PHX-SAP-GC 的误差主要受低 8 位清零影响；在 uniform32 上，低列误差相对完整 32 位乘积尺度很小。")
    lines.append("- 在 small12 分布上，PHX-SAP-GC 的 MAE 高于 Original Approx MUL，说明低列截断对小值乘法更敏感；后续可通过 `G=4` 或启用边界补偿作为可重构配置改善该场景。")
    lines.append("- 当前 PPA 结果是代理指标。正式论文中的面积、功耗和延迟应以后续显式 compressor-tree RTL 的 Yosys/OpenSTA 或 ASIC/FPGA 综合结果为准。")
    if warnings:
        lines.append("")
        lines.append("## 5. Warnings")
        for warning in warnings:
            lines.append("- %s" % warning)
    text = "\n".join(lines) + "\n"
    report_path.write_text(text, encoding="utf-8")
    doc_report_path.write_text(text, encoding="utf-8")
    return report_path, doc_report_path


def parse_args():
    parser = argparse.ArgumentParser(description="Compare Original Approx MUL and PHX-SAP-GC with error/switch/PPA proxies.")
    parser.add_argument(
        "--sample-limit",
        type=int,
        default=5000,
        help="Number of random-vector cases per benchmark. exhaustive8 is always full. Default: 5000.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    ensure_dirs()
    original_summary, original_rows = original_metrics_from_rtl(sample_limit=args.sample_limit)
    gc_summary, gc_rows, detail_path = summarize_gc_errors(sample_limit=args.sample_limit)
    device_rows = combine_device_rows(original_rows, gc_rows)

    device_fields = [
        "benchmark", "design", "label", "num_cases", "ER", "MAE", "MSE", "MaxAE", "ME", "NMED",
        "positive_error_ratio", "negative_error_ratio", "zero_error_ratio", "xz_count",
    ]
    device_csv = OUT_DIR / "phx_sap_gc_device_error_compare.csv"
    write_csv(device_csv, device_rows, device_fields)

    original_switch = original_switch_rows_from_rtl(sample_limit=args.sample_limit)
    switch_rows = original_switch + gc_switch_rows(sample_limit=args.sample_limit)
    switch_csv = OUT_DIR / "phx_sap_gc_switching_proxy.csv"
    switch_fields = [
        "benchmark", "design", "label", "num_cases", "output_toggle_bits",
        "output_toggle_bits_per_transition", "normalized_output_toggle_activity",
        "avg_output_one_bits", "proxy_note",
    ]
    write_csv(switch_csv, switch_rows, switch_fields)

    original_ppa = read_original_synthesis_proxy()
    gc_ppa = gc_structure_proxy(original_ppa)
    ppa_rows = [original_ppa, gc_ppa]
    ppa_csv = OUT_DIR / "phx_sap_gc_ppa_proxy.csv"
    ppa_fields = [
        "design", "label", "number_of_wire_bits", "number_of_cells",
        "cell_ratio_vs_original", "wire_bit_ratio_vs_original", "proxy_type", "note",
        "full_pp", "low32_triangle_pp", "deleted_high_triangle_pp", "truncated_low_pp",
        "approx_band_pp", "exact_guard_pp", "active_pp", "approx_groups",
    ]
    write_csv(ppa_csv, ppa_rows, ppa_fields)

    summary_json = OUT_DIR / "phx_sap_gc_perf_power_summary.json"
    save_json(summary_json, {
        "device_error": device_rows,
        "switching_proxy": switch_rows,
        "ppa_proxy": ppa_rows,
        "notes": [
            "Original device-error values are recomputed from existing RTL comparison CSVs.",
            "Original and PHX-SAP-GC device/switching rows use the same sampled input count in this report.",
            "PHX-SAP-GC device-error values are computed by a Python model matching the behavior-level RTL.",
            "PHX-SAP-GC PPA values are structural estimates for the prototype, not Yosys signoff.",
            "random_sample_limit=%s" % args.sample_limit,
        ],
    })

    warnings = try_plot(device_rows, switch_rows, ppa_rows)
    report_path, doc_report_path = write_report(device_rows, switch_rows, ppa_rows, warnings, args.sample_limit)

    print("Wrote %s" % device_csv.relative_to(ROOT))
    print("Wrote %s" % switch_csv.relative_to(ROOT))
    print("Wrote %s" % ppa_csv.relative_to(ROOT))
    print("Wrote %s" % summary_json.relative_to(ROOT))
    print("Wrote %s" % report_path.relative_to(ROOT))
    print("Wrote %s" % doc_report_path.relative_to(ROOT))
    print("Wrote figures to %s" % FIG_DIR.relative_to(ROOT))
    print("Wrote doc figures to %s" % DOC_FIG_DIR.relative_to(ROOT))
    print("Detail samples: %s" % detail_path.relative_to(ROOT))


if __name__ == "__main__":
    main()
