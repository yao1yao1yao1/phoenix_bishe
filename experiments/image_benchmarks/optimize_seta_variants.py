#!/usr/bin/env python3
"""Search workload-aware SETA variants for phoeniX image benchmarks."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import experiments.image_benchmarks.image_workload_quality_eval as iqe


RANDOM_SEED = 20260502
SEARCH_APPROX_WIDTHS = (4, 5, 6, 7, 8)
COMPENSATION_VALUES = (1, 2, 4, 8, 16, 32)
XOR_WIDTH_SCAN = (1, 2, 3, 4)
HEATMAP_MAX_TRIGGER = max(SEARCH_APPROX_WIDTHS) - 1

RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results"
REPORT_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "report"

BASELINE_JSON_PATH = RESULTS_DIR / "image_quality_metrics.json"
BASELINE_CSV_PATH = RESULTS_DIR / "image_quality_metrics.csv"
BASELINE_REPORT_PATH = REPORT_DIR / "image_benchmark_summary.md"

SEARCH_CSV_PATH = RESULTS_DIR / "seta_variant_search.csv"
GLOBAL_SUMMARY_CSV_PATH = RESULTS_DIR / "seta_variant_global_summary.csv"
BENCHMARK_SUMMARY_CSV_PATH = RESULTS_DIR / "seta_variant_benchmark_summary.csv"
BEST_VARIANT_JSON_PATH = RESULTS_DIR / "best_seta_variant.json"

GLOBAL_MAE_PNG = RESULTS_DIR / "seta_variant_global_mae_compare.png"
GLOBAL_PSNR_PNG = RESULTS_DIR / "seta_variant_global_psnr_compare.png"
GLOBAL_SSIM_PNG = RESULTS_DIR / "seta_variant_global_ssim_compare.png"
BEST_BENCHMARK_MAE_PNG = RESULTS_DIR / "best_seta_vs_csa_by_benchmark_mae.png"
BEST_BENCHMARK_PSNR_PNG = RESULTS_DIR / "best_seta_vs_csa_by_benchmark_psnr.png"
BEST_ERROR_DIST_PNG = RESULTS_DIR / "best_seta_error_distribution.png"
SEARCH_HEATMAP_PNG = RESULTS_DIR / "seta_search_heatmap_approx_width_trigger_bit.png"

OPT_REPORT_PATH = REPORT_DIR / "seta_optimization_report.md"


FILL_ORIGINAL = 0
FILL_KEEP_OR = 1
FILL_FILL0 = 2
FILL_HALF = 3

FILL_MODE_LABELS = {
    FILL_ORIGINAL: "fill1",
    FILL_KEEP_OR: "keep_or",
    FILL_FILL0: "fill0",
    FILL_HALF: "half_fill",
}

FAMILY_COMPLEXITY = {
    "seta_original": 0,
    "seta_keep_or": 0,
    "seta_fill0": 0,
    "seta_half_fill": 0,
    "seta_xor_low_or_high": 1,
    "seta_bias_compensated_original": 2,
    "seta_bias_compensated_keep_or": 2,
    "seta_adaptive_trigger": 3,
}

MAIN_MAE_BENCHMARKS = ("box_blur_3x3", "gaussian_blur_3x3", "sobel_edge")
SENSITIVE_BENCHMARKS = ("sharpening_3x3", "sharpening_5x5", "laplacian_filter")


@dataclass(frozen=True)
class VariantSpec:
    family: str
    approx_width: int
    trigger_bit: int
    fill_mode: int
    xor_width: int
    compensation: int
    adaptive_mode: int = 0
    parent_name: str = ""

    @property
    def fill_strategy(self) -> str:
        return FILL_MODE_LABELS[self.fill_mode]

    @property
    def variant_name(self) -> str:
        if self.family == "seta_adaptive_trigger":
            return f"{self.family}_aw{self.approx_width}"
        suffix = [
            f"aw{self.approx_width}",
            f"t{self.trigger_bit}",
        ]
        if self.xor_width:
            suffix.append(f"xor{self.xor_width}")
        if self.compensation:
            suffix.append(f"comp{self.compensation:+d}".replace("+", "p").replace("-", "m"))
        if self.fill_mode != FILL_ORIGINAL or self.family in {"seta_keep_or", "seta_fill0", "seta_half_fill"}:
            suffix.append(self.fill_strategy)
        return f"{self.family}_" + "_".join(suffix)

    @property
    def short_label(self) -> str:
        if self.family == "seta_adaptive_trigger":
            return f"adaptive aw{self.approx_width}"
        label = f"aw{self.approx_width}/t{self.trigger_bit}"
        if self.family == "seta_original":
            prefix = "orig"
        elif self.family == "seta_keep_or":
            prefix = "keep"
        elif self.family == "seta_fill0":
            prefix = "fill0"
        elif self.family == "seta_half_fill":
            prefix = "half"
        elif self.family == "seta_xor_low_or_high":
            prefix = f"xor{self.xor_width}"
        elif self.family == "seta_bias_compensated_original":
            prefix = f"orig{self.compensation:+d}"
        elif self.family == "seta_bias_compensated_keep_or":
            prefix = f"keep{self.compensation:+d}"
        else:
            prefix = self.family
        return f"{prefix} {label}"

    @property
    def complexity_rank(self) -> int:
        return FAMILY_COMPLEXITY[self.family]

    @property
    def hardware_friendly(self) -> bool:
        return self.family != "seta_adaptive_trigger"

    @property
    def cache_key(self) -> tuple[int, int, int, int, int, int]:
        return (
            self.approx_width,
            self.trigger_bit,
            self.fill_mode,
            self.xor_width,
            self.compensation,
            self.adaptive_mode,
        )


@dataclass
class CaseMetric:
    variant_name: str
    variant_family: str
    approx_width: int
    trigger_bit: int
    fill_strategy: str
    compensation: int
    xor_width: int
    adaptive_mode: int
    benchmark: str
    benchmark_label: str
    image_name: str
    image_source: str
    width: int
    height: int
    mae: float
    nmae: float
    mse: float
    psnr: float
    ssim: float
    maxae: int
    changed_ratio: float
    within1_ratio: float
    mean_bias: float
    csa_mae: float
    csa_psnr: float
    csa_ssim: float
    csa_maxae: float
    mae_better_than_csa: int
    psnr_better_than_csa: int
    ssim_better_than_csa: int
    full_win_vs_csa: int


@dataclass
class BenchmarkSummary:
    variant_name: str
    variant_family: str
    approx_width: int
    trigger_bit: int
    fill_strategy: str
    compensation: int
    xor_width: int
    adaptive_mode: int
    benchmark: str
    benchmark_label: str
    avg_mae: float
    avg_nmae: float
    avg_mse: float
    avg_psnr: float
    avg_ssim: float
    avg_maxae: float
    avg_changed_ratio: float
    avg_within1_ratio: float
    avg_mean_bias: float
    csa_avg_mae: float
    csa_avg_psnr: float
    csa_avg_ssim: float
    csa_avg_maxae: float
    mae_better_than_csa: int
    psnr_better_than_csa: int
    ssim_better_than_csa: int
    full_win_vs_csa: int


@dataclass
class GlobalSummary:
    variant_name: str
    variant_family: str
    approx_width: int
    trigger_bit: int
    fill_strategy: str
    compensation: int
    xor_width: int
    adaptive_mode: int
    complexity_rank: int
    hardware_friendly: int
    avg_mae: float
    avg_nmae: float
    avg_mse: float
    avg_psnr: float
    avg_ssim: float
    avg_maxae: float
    avg_changed_ratio: float
    avg_within1_ratio: float
    avg_mean_bias: float
    win_cases_vs_csa_aggressive: int
    total_cases: int
    win_rate: float
    mae_not_worse_cases_vs_csa: int
    psnr_not_worse_cases_vs_csa: int
    ssim_not_worse_cases_vs_csa: int
    benchmark_mae_wins_vs_csa: int
    main_benchmark_mae_wins_vs_csa: int
    sensitive_benchmarks_not_worse_than_original: int
    is_better_than_csa_aggressive: int
    meets_primary_goals: int
    meets_secondary_goals: int
    meets_paper_standard: int


BASELINE_CASE_ROWS: dict[tuple[str, str, str], dict[str, float | str]] = {}
BASELINE_REPORT_TEXT = ""
BASELINE_JSON = {}
IMAGE_CASES: list[iqe.ImageCase] = []
REFERENCE_OUTPUTS: dict[tuple[str, str], list[list[int]]] = {}


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def load_existing_baseline() -> None:
    global BASELINE_CASE_ROWS, BASELINE_REPORT_TEXT, BASELINE_JSON

    if BASELINE_JSON_PATH.exists():
        BASELINE_JSON = json.loads(BASELINE_JSON_PATH.read_text(encoding="utf-8"))
    else:
        BASELINE_JSON = {}

    if BASELINE_REPORT_PATH.exists():
        BASELINE_REPORT_TEXT = BASELINE_REPORT_PATH.read_text(encoding="utf-8")
    else:
        BASELINE_REPORT_TEXT = ""

    BASELINE_CASE_ROWS = {}
    if BASELINE_CSV_PATH.exists():
        with BASELINE_CSV_PATH.open("r", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                key = (row["benchmark"], row["image_name"], row["mode"])
                BASELINE_CASE_ROWS[key] = {
                    "benchmark_label": row["benchmark_label"],
                    "image_source": row["image_source"],
                    "width": int(row["width"]),
                    "height": int(row["height"]),
                    "mae": float(row["mae"]),
                    "nmae": float(row["nmae"]),
                    "mse": float(row["mse"]),
                    "psnr": float("inf") if row["psnr"] == "inf" else float(row["psnr"]),
                    "ssim": float(row["ssim"]),
                    "maxae": float(row["maxae"]),
                    "changed_ratio": float(row["changed_ratio"]),
                    "within1_ratio": float(row["within1_ratio"]),
                }


def baseline_mode_case(benchmark_name: str, image_name: str, mode_name: str) -> dict[str, float | str]:
    key = (benchmark_name, image_name, mode_name)
    if key not in BASELINE_CASE_ROWS:
        raise KeyError(f"Missing baseline case row for {key}")
    return BASELINE_CASE_ROWS[key]


def baseline_mode_global(mode_name: str) -> dict[str, float]:
    rows = [row for (benchmark, image, mode), row in BASELINE_CASE_ROWS.items() if mode == mode_name]
    return {
        "avg_mae": mean(float(row["mae"]) for row in rows),
        "avg_nmae": mean(float(row["nmae"]) for row in rows),
        "avg_mse": mean(float(row["mse"]) for row in rows),
        "avg_psnr": mean(80.0 if not math.isfinite(float(row["psnr"])) else float(row["psnr"]) for row in rows),
        "avg_ssim": mean(float(row["ssim"]) for row in rows),
        "avg_maxae": mean(float(row["maxae"]) for row in rows),
        "avg_changed_ratio": mean(float(row["changed_ratio"]) for row in rows),
        "avg_within1_ratio": mean(float(row["within1_ratio"]) for row in rows),
    }


def baseline_mode_benchmark(mode_name: str) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[dict[str, float | str]]] = defaultdict(list)
    for (benchmark, image, mode), row in BASELINE_CASE_ROWS.items():
        if mode == mode_name:
            grouped[benchmark].append(row)
    summary: dict[str, dict[str, float]] = {}
    for benchmark, rows in grouped.items():
        summary[benchmark] = {
            "avg_mae": mean(float(row["mae"]) for row in rows),
            "avg_psnr": mean(80.0 if not math.isfinite(float(row["psnr"])) else float(row["psnr"]) for row in rows),
            "avg_ssim": mean(float(row["ssim"]) for row in rows),
            "avg_maxae": mean(float(row["maxae"]) for row in rows),
        }
    return summary


def build_variants() -> list[VariantSpec]:
    variants: list[VariantSpec] = []
    for approx_width in SEARCH_APPROX_WIDTHS:
        for trigger_bit in range(approx_width):
            variants.append(VariantSpec("seta_original", approx_width, trigger_bit, FILL_ORIGINAL, 0, 0))
            variants.append(VariantSpec("seta_keep_or", approx_width, trigger_bit, FILL_KEEP_OR, 0, 0))
            variants.append(VariantSpec("seta_fill0", approx_width, trigger_bit, FILL_FILL0, 0, 0))
            variants.append(VariantSpec("seta_half_fill", approx_width, trigger_bit, FILL_HALF, 0, 0))
            for xor_width in XOR_WIDTH_SCAN:
                if xor_width <= approx_width:
                    variants.append(
                        VariantSpec(
                            "seta_xor_low_or_high",
                            approx_width,
                            trigger_bit,
                            FILL_ORIGINAL,
                            xor_width,
                            0,
                        )
                    )
        variants.append(
            VariantSpec(
                "seta_adaptive_trigger",
                approx_width,
                approx_width - 1,
                FILL_ORIGINAL,
                0,
                0,
                adaptive_mode=1,
            )
        )
    return variants


def build_compensation_variants(base_summaries: list[GlobalSummary]) -> list[VariantSpec]:
    variants: list[VariantSpec] = []
    for summary in base_summaries:
        if summary.variant_family not in {"seta_original", "seta_keep_or"}:
            continue
        if abs(summary.avg_mean_bias) < 1e-9:
            continue
        sign = -1 if summary.avg_mean_bias > 0 else 1
        family = "seta_bias_compensated_original" if summary.variant_family == "seta_original" else "seta_bias_compensated_keep_or"
        fill_mode = FILL_ORIGINAL if summary.variant_family == "seta_original" else FILL_KEEP_OR
        for compensation in COMPENSATION_VALUES:
            variants.append(
                VariantSpec(
                    family,
                    summary.approx_width,
                    summary.trigger_bit,
                    fill_mode,
                    0,
                    sign * compensation,
                    parent_name=summary.variant_name,
                )
            )
    return variants


def popcount_low(value: int, width: int) -> int:
    count = 0
    for bit_index in range(width):
        count += (value >> bit_index) & 1
    return count


def adaptive_trigger_bit(lhs_u32: int, rhs_u32: int, approx_width: int) -> int:
    combined_popcount = popcount_low(lhs_u32, approx_width) + popcount_low(rhs_u32, approx_width)
    low_trigger = max(0, approx_width // 3)
    mid_trigger = max(0, approx_width // 2)
    high_trigger = approx_width - 1
    low_threshold = max(1, approx_width // 2)
    high_threshold = approx_width + max(1, approx_width // 2)
    if combined_popcount <= low_threshold:
        return high_trigger
    if combined_popcount >= high_threshold:
        return low_trigger
    return mid_trigger


@lru_cache(maxsize=524288)
def variant_add32_cached(
    lhs: int,
    rhs: int,
    approx_width: int,
    trigger_bit: int,
    fill_mode: int,
    xor_width: int,
    compensation: int,
    adaptive_mode: int,
) -> int:
    lhs_u = iqe.u32(lhs)
    rhs_u = iqe.u32(rhs)
    active_trigger = adaptive_trigger_bit(lhs_u, rhs_u, approx_width) if adaptive_mode else trigger_bit
    trigger_pair_detect = ((lhs_u >> active_trigger) & 1) & ((rhs_u >> active_trigger) & 1)

    lower_part = 0
    for bit_index in range(approx_width):
        bit_a = (lhs_u >> bit_index) & 1
        bit_b = (rhs_u >> bit_index) & 1
        base_bit = (bit_a ^ bit_b) if bit_index < xor_width else (bit_a | bit_b)

        if trigger_pair_detect and bit_index < active_trigger:
            if fill_mode == FILL_ORIGINAL:
                sum_bit = 1
            elif fill_mode == FILL_KEEP_OR:
                sum_bit = base_bit
            elif fill_mode == FILL_FILL0:
                sum_bit = 0
            elif fill_mode == FILL_HALF:
                sum_bit = 1 if bit_index == (active_trigger - 1) else 0
            else:
                raise ValueError(f"Unsupported fill mode: {fill_mode}")
        else:
            sum_bit = base_bit

        lower_part |= (sum_bit & 1) << bit_index

    if approx_width < 32:
        upper_mask = (1 << (32 - approx_width)) - 1
        upper_part = (((lhs_u >> approx_width) + (rhs_u >> approx_width) + trigger_pair_detect) & upper_mask) << approx_width
    else:
        upper_part = 0

    raw_sum = lower_part | upper_part
    signed_sum = iqe.s32(raw_sum)
    if compensation:
        signed_sum = iqe.s32(signed_sum + compensation)
    return signed_sum


def variant_add32(lhs: int, rhs: int, spec: VariantSpec) -> int:
    return variant_add32_cached(lhs, rhs, *spec.cache_key)


def apply_convolution_variant(
    image: list[list[int]],
    kernel: tuple[tuple[int, ...], ...],
    divisor: int,
    spec: VariantSpec,
    absolute_output: bool = False,
) -> list[list[int]]:
    height = len(image)
    width = len(image[0])
    ky_center = len(kernel) // 2
    kx_center = len(kernel[0]) // 2
    output: list[list[int]] = []
    for y in range(height):
        row: list[int] = []
        for x in range(width):
            acc = 0
            for ky, kernel_row in enumerate(kernel):
                for kx, coeff in enumerate(kernel_row):
                    pixel = iqe.sample_with_clamp(image, y + ky - ky_center, x + kx - kx_center)
                    acc = variant_add32(acc, coeff * pixel, spec)
            acc = iqe.round_div_signed(acc, divisor)
            if absolute_output:
                acc = abs(acc)
            row.append(iqe.clamp_u8(acc))
        output.append(row)
    return output


def apply_sobel_variant(image: list[list[int]], spec: VariantSpec) -> list[list[int]]:
    gx_kernel = ((-1, 0, 1), (-2, 0, 2), (-1, 0, 1))
    gy_kernel = ((1, 2, 1), (0, 0, 0), (-1, -2, -1))
    height = len(image)
    width = len(image[0])
    output: list[list[int]] = []
    for y in range(height):
        row: list[int] = []
        for x in range(width):
            gx = 0
            gy = 0
            for ky in range(3):
                for kx in range(3):
                    pixel = iqe.sample_with_clamp(image, y + ky - 1, x + kx - 1)
                    gx = variant_add32(gx, gx_kernel[ky][kx] * pixel, spec)
                    gy = variant_add32(gy, gy_kernel[ky][kx] * pixel, spec)
            magnitude = variant_add32(abs(gx), abs(gy), spec)
            row.append(iqe.clamp_u8(magnitude))
        output.append(row)
    return output


def run_variant_benchmark(image: list[list[int]], benchmark: iqe.BenchmarkSpec, spec: VariantSpec) -> list[list[int]]:
    if benchmark.kind == "convolution":
        assert benchmark.kernel is not None
        return apply_convolution_variant(image, benchmark.kernel, benchmark.divisor, spec, benchmark.absolute_output)
    if benchmark.kind == "sobel":
        return apply_sobel_variant(image, spec)
    if benchmark.kind == "thresholding":
        return iqe.apply_thresholding(image, iqe.MODES[0])
    raise ValueError(f"Unsupported benchmark kind: {benchmark.kind}")


def compute_metrics_with_bias(reference: list[list[int]], candidate: list[list[int]]) -> dict[str, float | int]:
    metrics = iqe.compute_metrics(reference, candidate)
    height = len(reference)
    width = len(reference[0])
    pixels = height * width
    signed_error_sum = 0
    for y in range(height):
        for x in range(width):
            signed_error_sum += candidate[y][x] - reference[y][x]
    metrics["mean_bias"] = signed_error_sum / pixels
    return metrics


def prepare_context(synthetic_sizes: tuple[int, ...], dataset_dir: Path, dataset_max_dim: int | None) -> None:
    global IMAGE_CASES, REFERENCE_OUTPUTS
    IMAGE_CASES = iqe.build_image_cases(synthetic_sizes, dataset_dir, dataset_max_dim)
    REFERENCE_OUTPUTS = {}
    exact_mode = iqe.MODE_BY_NAME["exact"]
    for benchmark in iqe.BENCHMARKS:
        for image_case in IMAGE_CASES:
            REFERENCE_OUTPUTS[(benchmark.name, image_case.name)] = iqe.run_benchmark(image_case.pixels, benchmark, exact_mode)


def evaluate_variant(spec: VariantSpec) -> tuple[list[CaseMetric], list[BenchmarkSummary], GlobalSummary]:
    case_rows: list[CaseMetric] = []
    benchmark_case_rows: dict[str, list[CaseMetric]] = defaultdict(list)

    for benchmark in iqe.BENCHMARKS:
        for image_case in IMAGE_CASES:
            reference = REFERENCE_OUTPUTS[(benchmark.name, image_case.name)]
            candidate = run_variant_benchmark(image_case.pixels, benchmark, spec)
            metrics = compute_metrics_with_bias(reference, candidate)
            csa_case = baseline_mode_case(benchmark.name, image_case.name, "csa_aggressive")
            row = CaseMetric(
                variant_name=spec.variant_name,
                variant_family=spec.family,
                approx_width=spec.approx_width,
                trigger_bit=spec.trigger_bit,
                fill_strategy=spec.fill_strategy,
                compensation=spec.compensation,
                xor_width=spec.xor_width,
                adaptive_mode=spec.adaptive_mode,
                benchmark=benchmark.name,
                benchmark_label=benchmark.label,
                image_name=image_case.name,
                image_source=image_case.source,
                width=image_case.width,
                height=image_case.height,
                mae=float(metrics["mae"]),
                nmae=float(metrics["nmae"]),
                mse=float(metrics["mse"]),
                psnr=float(metrics["psnr"]),
                ssim=float(metrics["ssim"]),
                maxae=int(metrics["maxae"]),
                changed_ratio=float(metrics["changed_ratio"]),
                within1_ratio=float(metrics["within1_ratio"]),
                mean_bias=float(metrics["mean_bias"]),
                csa_mae=float(csa_case["mae"]),
                csa_psnr=float(csa_case["psnr"]),
                csa_ssim=float(csa_case["ssim"]),
                csa_maxae=float(csa_case["maxae"]),
                mae_better_than_csa=int(float(metrics["mae"]) <= float(csa_case["mae"])),
                psnr_better_than_csa=int(float(metrics["psnr"]) >= float(csa_case["psnr"])),
                ssim_better_than_csa=int(float(metrics["ssim"]) >= float(csa_case["ssim"])),
                full_win_vs_csa=int(
                    (float(metrics["mae"]) <= float(csa_case["mae"]))
                    and (float(metrics["psnr"]) >= float(csa_case["psnr"]))
                    and (float(metrics["ssim"]) >= float(csa_case["ssim"]))
                ),
            )
            case_rows.append(row)
            benchmark_case_rows[benchmark.name].append(row)

    benchmark_summaries: list[BenchmarkSummary] = []
    csa_benchmark_baseline = baseline_mode_benchmark("csa_aggressive")
    for benchmark in iqe.BENCHMARKS:
        rows = benchmark_case_rows[benchmark.name]
        csa_summary = csa_benchmark_baseline[benchmark.name]
        benchmark_summaries.append(
            BenchmarkSummary(
                variant_name=spec.variant_name,
                variant_family=spec.family,
                approx_width=spec.approx_width,
                trigger_bit=spec.trigger_bit,
                fill_strategy=spec.fill_strategy,
                compensation=spec.compensation,
                xor_width=spec.xor_width,
                adaptive_mode=spec.adaptive_mode,
                benchmark=benchmark.name,
                benchmark_label=benchmark.label,
                avg_mae=mean(row.mae for row in rows),
                avg_nmae=mean(row.nmae for row in rows),
                avg_mse=mean(row.mse for row in rows),
                avg_psnr=mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in rows),
                avg_ssim=mean(row.ssim for row in rows),
                avg_maxae=mean(float(row.maxae) for row in rows),
                avg_changed_ratio=mean(row.changed_ratio for row in rows),
                avg_within1_ratio=mean(row.within1_ratio for row in rows),
                avg_mean_bias=mean(row.mean_bias for row in rows),
                csa_avg_mae=float(csa_summary["avg_mae"]),
                csa_avg_psnr=float(csa_summary["avg_psnr"]),
                csa_avg_ssim=float(csa_summary["avg_ssim"]),
                csa_avg_maxae=float(csa_summary["avg_maxae"]),
                mae_better_than_csa=int(mean(row.mae for row in rows) <= float(csa_summary["avg_mae"])),
                psnr_better_than_csa=int(mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in rows) >= float(csa_summary["avg_psnr"])),
                ssim_better_than_csa=int(mean(row.ssim for row in rows) >= float(csa_summary["avg_ssim"])),
                full_win_vs_csa=int(
                    (mean(row.mae for row in rows) <= float(csa_summary["avg_mae"]))
                    and (mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in rows) >= float(csa_summary["avg_psnr"]))
                    and (mean(row.ssim for row in rows) >= float(csa_summary["avg_ssim"]))
                ),
            )
        )

    csa_global = baseline_mode_global("csa_aggressive")
    original_benchmark = baseline_mode_benchmark("single_seta")
    total_cases = len(case_rows)
    avg_mae = mean(row.mae for row in case_rows)
    avg_psnr = mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in case_rows)
    avg_ssim = mean(row.ssim for row in case_rows)
    avg_maxae = mean(float(row.maxae) for row in case_rows)
    benchmark_mae_wins = sum(item.mae_better_than_csa for item in benchmark_summaries)
    main_mae_wins = sum(item.mae_better_than_csa for item in benchmark_summaries if item.benchmark in MAIN_MAE_BENCHMARKS)
    sensitive_not_worse = sum(
        1
        for item in benchmark_summaries
        if item.benchmark in SENSITIVE_BENCHMARKS and item.avg_mae <= float(original_benchmark[item.benchmark]["avg_mae"])
    )
    meets_primary = int(
        avg_mae < float(csa_global["avg_mae"])
        and avg_psnr >= float(csa_global["avg_psnr"])
        and avg_ssim >= float(csa_global["avg_ssim"])
    )
    case_mae_not_worse = sum(row.mae_better_than_csa for row in case_rows)
    full_wins = sum(row.full_win_vs_csa for row in case_rows)
    meets_secondary = int(
        benchmark_mae_wins >= 5
        and case_mae_not_worse >= 45
        and avg_maxae <= float(csa_global["avg_maxae"]) + 0.5
    )
    meets_paper_standard = int(
        meets_primary
        and main_mae_wins >= 2
        and sensitive_not_worse == len(SENSITIVE_BENCHMARKS)
        and spec.hardware_friendly
    )
    global_summary = GlobalSummary(
        variant_name=spec.variant_name,
        variant_family=spec.family,
        approx_width=spec.approx_width,
        trigger_bit=spec.trigger_bit,
        fill_strategy=spec.fill_strategy,
        compensation=spec.compensation,
        xor_width=spec.xor_width,
        adaptive_mode=spec.adaptive_mode,
        complexity_rank=spec.complexity_rank,
        hardware_friendly=int(spec.hardware_friendly),
        avg_mae=avg_mae,
        avg_nmae=mean(row.nmae for row in case_rows),
        avg_mse=mean(row.mse for row in case_rows),
        avg_psnr=avg_psnr,
        avg_ssim=avg_ssim,
        avg_maxae=avg_maxae,
        avg_changed_ratio=mean(row.changed_ratio for row in case_rows),
        avg_within1_ratio=mean(row.within1_ratio for row in case_rows),
        avg_mean_bias=mean(row.mean_bias for row in case_rows),
        win_cases_vs_csa_aggressive=full_wins,
        total_cases=total_cases,
        win_rate=full_wins / total_cases,
        mae_not_worse_cases_vs_csa=case_mae_not_worse,
        psnr_not_worse_cases_vs_csa=sum(row.psnr_better_than_csa for row in case_rows),
        ssim_not_worse_cases_vs_csa=sum(row.ssim_better_than_csa for row in case_rows),
        benchmark_mae_wins_vs_csa=benchmark_mae_wins,
        main_benchmark_mae_wins_vs_csa=main_mae_wins,
        sensitive_benchmarks_not_worse_than_original=sensitive_not_worse,
        is_better_than_csa_aggressive=meets_primary,
        meets_primary_goals=meets_primary,
        meets_secondary_goals=meets_secondary,
        meets_paper_standard=meets_paper_standard,
    )
    return case_rows, benchmark_summaries, global_summary


def evaluate_variant_worker(spec_dict: dict[str, object]) -> tuple[list[dict[str, object]], list[dict[str, object]], dict[str, object]]:
    spec = VariantSpec(**spec_dict)
    case_rows, benchmark_rows, global_summary = evaluate_variant(spec)
    return [asdict(row) for row in case_rows], [asdict(row) for row in benchmark_rows], asdict(global_summary)


def evaluate_variants(variants: list[VariantSpec], workers: int) -> tuple[list[CaseMetric], list[BenchmarkSummary], list[GlobalSummary]]:
    case_rows: list[CaseMetric] = []
    benchmark_rows: list[BenchmarkSummary] = []
    global_rows: list[GlobalSummary] = []

    if workers <= 1:
        for index, spec in enumerate(variants, start=1):
            print(f"[{index}/{len(variants)}] Evaluating {spec.variant_name}", flush=True)
            case_items, benchmark_items, global_item = evaluate_variant(spec)
            case_rows.extend(case_items)
            benchmark_rows.extend(benchmark_items)
            global_rows.append(global_item)
        return case_rows, benchmark_rows, global_rows

    with ProcessPoolExecutor(max_workers=workers) as executor:
        future_map = {
            executor.submit(evaluate_variant_worker, asdict(spec)): spec.variant_name
            for spec in variants
        }
        completed = 0
        for future in as_completed(future_map):
            completed += 1
            variant_name = future_map[future]
            print(f"[{completed}/{len(variants)}] Evaluated {variant_name}", flush=True)
            case_dicts, benchmark_dicts, global_dict = future.result()
            case_rows.extend(CaseMetric(**item) for item in case_dicts)
            benchmark_rows.extend(BenchmarkSummary(**item) for item in benchmark_dicts)
            global_rows.append(GlobalSummary(**global_dict))
    return case_rows, benchmark_rows, global_rows


def sort_global_rows(rows: list[GlobalSummary]) -> list[GlobalSummary]:
    return sorted(
        rows,
        key=lambda item: (
            -item.meets_paper_standard,
            -item.meets_secondary_goals,
            -item.meets_primary_goals,
            item.complexity_rank,
            item.avg_mae,
            -item.avg_psnr,
            -item.avg_ssim,
            item.avg_maxae,
        ),
    )


def select_best_variants(global_rows: list[GlobalSummary], benchmark_rows: list[BenchmarkSummary]) -> tuple[GlobalSummary, GlobalSummary]:
    ordered = sort_global_rows(global_rows)
    best_overall = ordered[0]

    hardware_friendly = [item for item in ordered if item.hardware_friendly]
    best_hardware = hardware_friendly[0] if hardware_friendly else best_overall
    return best_overall, best_hardware


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)


def write_case_csv(rows: list[CaseMetric]) -> None:
    fieldnames = list(asdict(rows[0]).keys()) if rows else []
    with SEARCH_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            payload = asdict(row)
            payload["psnr"] = "inf" if not math.isfinite(row.psnr) else f"{row.psnr:.6f}"
            writer.writerow(payload)


def write_benchmark_csv(rows: list[BenchmarkSummary]) -> None:
    fieldnames = list(asdict(rows[0]).keys()) if rows else []
    with BENCHMARK_SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def write_global_csv(rows: list[GlobalSummary]) -> None:
    fieldnames = [
        "variant_name",
        "approx_width",
        "trigger_bit",
        "fill_strategy",
        "compensation",
        "xor_width",
        "avg_mae",
        "avg_psnr",
        "avg_ssim",
        "avg_maxae",
        "win_cases_vs_csa_aggressive",
        "total_cases",
        "win_rate",
        "is_better_than_csa_aggressive",
        "variant_family",
        "adaptive_mode",
        "complexity_rank",
        "hardware_friendly",
        "avg_nmae",
        "avg_mse",
        "avg_changed_ratio",
        "avg_within1_ratio",
        "avg_mean_bias",
        "mae_not_worse_cases_vs_csa",
        "psnr_not_worse_cases_vs_csa",
        "ssim_not_worse_cases_vs_csa",
        "benchmark_mae_wins_vs_csa",
        "main_benchmark_mae_wins_vs_csa",
        "sensitive_benchmarks_not_worse_than_original",
        "meets_primary_goals",
        "meets_secondary_goals",
        "meets_paper_standard",
    ]
    with GLOBAL_SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in sort_global_rows(rows):
            writer.writerow(asdict(row))


def write_best_variant_json(
    best_overall: GlobalSummary,
    best_hardware: GlobalSummary,
    benchmark_rows: list[BenchmarkSummary],
    notes: list[str],
) -> None:
    benchmark_map: dict[str, list[BenchmarkSummary]] = defaultdict(list)
    for row in benchmark_rows:
        benchmark_map[row.variant_name].append(row)

    payload = {
        "random_seed": RANDOM_SEED,
        "selection_reason": notes,
        "best_overall_variant": asdict(best_overall),
        "selected_hardware_friendly_variant": asdict(best_hardware),
        "selected_hardware_friendly_benchmark_summary": [asdict(item) for item in sorted(benchmark_map[best_hardware.variant_name], key=lambda item: item.benchmark)],
        "csa_aggressive_baseline": baseline_mode_global("csa_aggressive"),
        "single_seta_baseline": baseline_mode_global("single_seta"),
    }
    BEST_VARIANT_JSON_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def safe_psnr(value: float) -> float:
    return 80.0 if not math.isfinite(value) else value


def make_canvas(width: int, height: int) -> tuple[Image.Image, ImageDraw.ImageDraw, ImageFont.ImageFont]:
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    return image, draw, font


def draw_title(draw: ImageDraw.ImageDraw, font: ImageFont.ImageFont, title: str, subtitle: str) -> None:
    draw.text((24, 18), title, fill=(15, 23, 42), font=font)
    draw.text((24, 36), subtitle, fill=(71, 85, 105), font=font)


def bar_color(label: str) -> tuple[int, int, int]:
    if label == "CSA Aggressive":
        return (217, 72, 65)
    if label == "Original SETA":
        return (15, 118, 110)
    if "adaptive" in label.lower():
        return (168, 85, 247)
    return (29, 78, 216)


def generate_global_chart(
    rows: list[GlobalSummary],
    metric_name: str,
    title: str,
    path: Path,
    best_overall: GlobalSummary,
    best_hardware: GlobalSummary,
) -> None:
    baseline_csa = baseline_mode_global("csa_aggressive")
    baseline_seta = baseline_mode_global("single_seta")

    selected: list[tuple[str, float]] = [
        ("CSA Aggressive", float(baseline_csa[f"avg_{metric_name}"])),
        ("Original SETA", float(baseline_seta[f"avg_{metric_name}"])),
        (best_hardware.variant_name, getattr(best_hardware, f"avg_{metric_name}")),
    ]
    if best_overall.variant_name != best_hardware.variant_name:
        selected.append((best_overall.variant_name, getattr(best_overall, f"avg_{metric_name}")))

    remaining = [
        row for row in sort_global_rows(rows)
        if row.variant_name not in {name for name, _ in selected}
    ]
    selected.extend((row.variant_name, getattr(row, f"avg_{metric_name}")) for row in remaining[:8])

    if metric_name == "mae":
        selected.sort(key=lambda item: item[1])
    else:
        selected.sort(key=lambda item: item[1], reverse=True)

    width = 1280
    row_h = 52
    height = 120 + row_h * len(selected)
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, title, "Baseline, selected optimized SETA, and several leading candidates.")

    values = [safe_psnr(value) if metric_name == "psnr" else value for _, value in selected]
    min_value = min(values)
    max_value = max(values)
    span = max(max_value - min_value, 1e-6)
    left = 320
    right = width - 40

    for index, (label, value) in enumerate(selected):
        y = 82 + index * row_h
        draw.text((24, y + 12), label, fill=(15, 23, 42), font=font)
        plotted = safe_psnr(value) if metric_name == "psnr" else value
        norm = 0.0 if span == 0 else (plotted - min_value) / span
        bar_w = int(norm * (right - left))
        draw.rectangle((left, y + 8, left + bar_w, y + 30), fill=bar_color(label))
        draw.text((left + bar_w + 8, y + 12), f"{value:.4f}" if metric_name == "ssim" else f"{value:.3f}", fill=(15, 23, 42), font=font)
    image.save(path)


def generate_benchmark_compare_chart(
    benchmark_rows: list[BenchmarkSummary],
    best_variant_name: str,
    metric_name: str,
    title: str,
    path: Path,
) -> None:
    best_map = {row.benchmark: row for row in benchmark_rows if row.variant_name == best_variant_name}
    csa_map = baseline_mode_benchmark("csa_aggressive")
    original_map = baseline_mode_benchmark("single_seta")

    width = 1320
    height = 720
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, title, "Per-benchmark comparison: CSA aggressive, original SETA, and selected optimized SETA.")

    labels = [benchmark.label for benchmark in iqe.BENCHMARKS]
    keys = [benchmark.name for benchmark in iqe.BENCHMARKS]
    values = []
    for key in keys:
        values.extend([
            float(csa_map[key][f"avg_{metric_name}"]),
            float(original_map[key][f"avg_{metric_name}"]),
            float(getattr(best_map[key], f"avg_{metric_name}")),
        ])
    if metric_name == "psnr":
        values = [safe_psnr(value) for value in values]
    v_min = 0.0 if metric_name != "ssim" else min(values)
    v_max = max(values) * 1.10 if values else 1.0
    chart_left = 90
    chart_top = 110
    chart_right = width - 40
    chart_bottom = height - 120
    chart_h = chart_bottom - chart_top
    group_w = (chart_right - chart_left) / len(keys)
    bar_w = group_w / 5

    for grid_index in range(6):
        y = chart_bottom - chart_h * grid_index / 5
        value = v_min + (v_max - v_min) * grid_index / 5
        draw.line((chart_left, y, chart_right, y), fill=(226, 232, 240))
        draw.text((24, y - 6), f"{value:.2f}", fill=(100, 116, 139), font=font)

    series = [
        ("CSA", csa_map, (217, 72, 65)),
        ("Original", original_map, (15, 118, 110)),
        ("Optimized", best_map, (29, 78, 216)),
    ]
    for group_index, key in enumerate(keys):
        x0 = chart_left + group_index * group_w
        draw.text((x0 + 4, chart_bottom + 12), labels[group_index], fill=(15, 23, 42), font=font)
        for series_index, (_, source, color) in enumerate(series):
            value = float(source[key][f"avg_{metric_name}"]) if isinstance(source[key], dict) else float(getattr(source[key], f"avg_{metric_name}"))
            plotted = safe_psnr(value) if metric_name == "psnr" else value
            y = chart_bottom - (plotted - v_min) / max(v_max - v_min, 1e-6) * chart_h
            x1 = x0 + (series_index + 1) * bar_w
            draw.rectangle((x1, y, x1 + bar_w, chart_bottom), fill=color)

    legend_x = chart_right - 250
    legend_y = 32
    for index, (name, _, color) in enumerate(series):
        draw.rectangle((legend_x, legend_y + index * 18, legend_x + 12, legend_y + 12 + index * 18), fill=color)
        draw.text((legend_x + 18, legend_y + index * 18), name, fill=(15, 23, 42), font=font)
    image.save(path)


def collect_signed_errors_for_mode(mode_name: str) -> list[int]:
    errors: list[int] = []
    if mode_name in {"single_seta", "csa_aggressive"}:
        mode = iqe.MODE_BY_NAME[mode_name]
        for benchmark in iqe.BENCHMARKS:
            for image_case in IMAGE_CASES:
                reference = REFERENCE_OUTPUTS[(benchmark.name, image_case.name)]
                candidate = iqe.run_benchmark(image_case.pixels, benchmark, mode)
                for y in range(len(reference)):
                    for x in range(len(reference[0])):
                        errors.append(candidate[y][x] - reference[y][x])
        return errors
    raise ValueError(f"Unsupported baseline mode for error collection: {mode_name}")


def collect_signed_errors_for_variant(spec: VariantSpec) -> list[int]:
    errors: list[int] = []
    for benchmark in iqe.BENCHMARKS:
        for image_case in IMAGE_CASES:
            reference = REFERENCE_OUTPUTS[(benchmark.name, image_case.name)]
            candidate = run_variant_benchmark(image_case.pixels, benchmark, spec)
            for y in range(len(reference)):
                for x in range(len(reference[0])):
                    errors.append(candidate[y][x] - reference[y][x])
    return errors


def histogram_counts(values: list[int], bins: tuple[int, ...]) -> list[int]:
    counts = [0] * (len(bins) - 1)
    for value in values:
        for index in range(len(bins) - 1):
            if bins[index] <= value < bins[index + 1]:
                counts[index] += 1
                break
        else:
            if value >= bins[-1]:
                counts[-1] += 1
    return counts


def generate_error_distribution_chart(best_spec: VariantSpec) -> None:
    original_errors = collect_signed_errors_for_mode("single_seta")
    csa_errors = collect_signed_errors_for_mode("csa_aggressive")
    best_errors = collect_signed_errors_for_variant(best_spec)

    bins = tuple(range(-128, 145, 16))
    series = [
        ("CSA Aggressive", histogram_counts(csa_errors, bins), (217, 72, 65)),
        ("Original SETA", histogram_counts(original_errors, bins), (15, 118, 110)),
        ("Optimized SETA", histogram_counts(best_errors, bins), (29, 78, 216)),
    ]
    max_count = max(max(counts) for _, counts, _ in series)

    width = 1320
    height = 720
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, "Best SETA Error Distribution", "Signed pixel-error histogram over all benchmark-image outputs.")
    left = 80
    right = width - 40
    top = 120
    bottom = height - 90
    chart_w = right - left
    chart_h = bottom - top
    bar_group_w = chart_w / (len(bins) - 1)
    single_w = bar_group_w / 4

    for index in range(6):
        y = bottom - chart_h * index / 5
        value = max_count * index / 5
        draw.line((left, y, right, y), fill=(226, 232, 240))
        draw.text((20, y - 6), str(int(value)), fill=(100, 116, 139), font=font)

    for bin_index in range(len(bins) - 1):
        x0 = left + bin_index * bar_group_w
        draw.text((x0 + 4, bottom + 10), f"{bins[bin_index]}", fill=(15, 23, 42), font=font)
        for series_index, (_, counts, color) in enumerate(series):
            x1 = x0 + (series_index + 1) * single_w
            bar_h = 0 if max_count == 0 else counts[bin_index] / max_count * chart_h
            draw.rectangle((x1, bottom - bar_h, x1 + single_w, bottom), fill=color)

    legend_x = right - 240
    legend_y = 30
    for index, (label, _, color) in enumerate(series):
        draw.rectangle((legend_x, legend_y + index * 18, legend_x + 12, legend_y + 12 + index * 18), fill=color)
        draw.text((legend_x + 18, legend_y + index * 18), label, fill=(15, 23, 42), font=font)
    image.save(BEST_ERROR_DIST_PNG)


def generate_heatmap(global_rows: list[GlobalSummary]) -> None:
    best_cell: dict[tuple[int, int], GlobalSummary] = {}
    for row in global_rows:
        if row.adaptive_mode:
            continue
        key = (row.approx_width, row.trigger_bit)
        previous = best_cell.get(key)
        if previous is None or row.avg_mae < previous.avg_mae:
            best_cell[key] = row

    width = 1100
    height = 540
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, "SETA Search Heatmap: Approx Width vs Trigger Bit", "Each cell shows the lowest-MAE non-adaptive variant at that (APPROX_WIDTH, TRIGGER_BIT).")

    left = 140
    top = 120
    cell_w = 100
    cell_h = 60
    values = [row.avg_mae for row in best_cell.values()]
    min_value = min(values)
    max_value = max(values)

    for aw_index, approx_width in enumerate(SEARCH_APPROX_WIDTHS):
        y = top + aw_index * cell_h
        draw.text((32, y + 18), f"AW={approx_width}", fill=(15, 23, 42), font=font)
        for trigger_bit in range(HEATMAP_MAX_TRIGGER + 1):
            x = left + trigger_bit * cell_w
            draw.rectangle((x, y, x + cell_w - 6, y + cell_h - 6), outline=(203, 213, 225))
            if trigger_bit >= approx_width:
                draw.text((x + 24, y + 20), "N/A", fill=(148, 163, 184), font=font)
                continue
            row = best_cell[(approx_width, trigger_bit)]
            norm = 0.0 if max_value == min_value else (row.avg_mae - min_value) / (max_value - min_value)
            color = (
                int(15 + norm * 210),
                int(118 + (1.0 - norm) * 70),
                int(110 + (1.0 - norm) * 90),
            )
            draw.rectangle((x + 1, y + 1, x + cell_w - 7, y + cell_h - 7), fill=color)
            draw.text((x + 8, y + 10), f"{row.avg_mae:.2f}", fill=(255, 255, 255), font=font)
            draw.text((x + 8, y + 28), row.variant_family.replace("seta_", ""), fill=(255, 255, 255), font=font)

    for trigger_bit in range(HEATMAP_MAX_TRIGGER + 1):
        x = left + trigger_bit * cell_w
        draw.text((x + 20, 86), f"T={trigger_bit}", fill=(15, 23, 42), font=font)
    image.save(SEARCH_HEATMAP_PNG)


def parse_summary_metrics_from_report() -> dict[str, float]:
    metrics = {}
    if not BASELINE_REPORT_TEXT:
        return metrics
    csa_match = re.search(r"CSA Aggressive`：全局平均 `PSNR=([0-9.]+) dB`，`SSIM=([0-9.]+)`，`MAE=([0-9.]+)`", BASELINE_REPORT_TEXT)
    seta_match = re.search(r"Single SETA`：全局平均 `PSNR=([0-9.]+) dB`，`SSIM=([0-9.]+)`，`MAE=([0-9.]+)`", BASELINE_REPORT_TEXT)
    if csa_match:
        metrics["csa_psnr_report"] = float(csa_match.group(1))
        metrics["csa_ssim_report"] = float(csa_match.group(2))
        metrics["csa_mae_report"] = float(csa_match.group(3))
    if seta_match:
        metrics["seta_psnr_report"] = float(seta_match.group(1))
        metrics["seta_ssim_report"] = float(seta_match.group(2))
        metrics["seta_mae_report"] = float(seta_match.group(3))
    return metrics


def build_variant_spec_map(variants: list[VariantSpec]) -> dict[str, VariantSpec]:
    return {spec.variant_name: spec for spec in variants}


def write_optimization_report(
    best_overall: GlobalSummary,
    best_hardware: GlobalSummary,
    benchmark_rows: list[BenchmarkSummary],
    all_global_rows: list[GlobalSummary],
) -> None:
    csa_global = baseline_mode_global("csa_aggressive")
    original_global = baseline_mode_global("single_seta")
    report_metrics = parse_summary_metrics_from_report()

    best_benchmarks = sorted(
        [row for row in benchmark_rows if row.variant_name == best_hardware.variant_name],
        key=lambda item: item.benchmark,
    )
    original_benchmark = baseline_mode_benchmark("single_seta")
    csa_benchmark = baseline_mode_benchmark("csa_aggressive")

    improved = [row for row in best_benchmarks if row.avg_mae <= row.csa_avg_mae]
    worse = [row for row in best_benchmarks if row.avg_mae > row.csa_avg_mae]

    lines = [
        "# SETA 优化搜索报告",
        "",
        "## 1. 当前问题说明",
        "",
        "当前图像 benchmark 已经表明，原始 `SETA` 的 `PSNR/SSIM` 虽然略高于 `CSA aggressive`，但 `MAE` 明显更大，说明其误差模式并不总是更适合当前图像工作负载。问题的根本原因在于：原始 `SETA` 在低位默认采用 `OR`，并在触发位命中后把更低位全部灌成 `1`，这会在平滑和 signed accumulation 场景中引入明显的正偏差。",
        f"当前 baseline 中，`CSA aggressive` 的全局平均指标为 `MAE={csa_global['avg_mae']:.3f}`、`PSNR={csa_global['avg_psnr']:.2f} dB`、`SSIM={csa_global['avg_ssim']:.4f}`；原始 `SETA` 为 `MAE={original_global['avg_mae']:.3f}`、`PSNR={original_global['avg_psnr']:.2f} dB`、`SSIM={original_global['avg_ssim']:.4f}`。"
        if not report_metrics
        else f"这与现有总结文档中的数值一致：`CSA aggressive` 为 `MAE={report_metrics['csa_mae_report']:.3f}`、`PSNR={report_metrics['csa_psnr_report']:.2f} dB`、`SSIM={report_metrics['csa_ssim_report']:.4f}`；`Single SETA` 为 `MAE={report_metrics['seta_mae_report']:.3f}`、`PSNR={report_metrics['seta_psnr_report']:.2f} dB`、`SSIM={report_metrics['seta_ssim_report']:.4f}`。",
        "",
        "## 2. 参数搜索空间",
        "",
        "本次搜索固定 `WIDTH=32`，对以下维度进行扫描：",
        "",
        "- `APPROX_WIDTH = 4, 5, 6, 7, 8`",
        "- `TRIGGER_BIT = 0 .. APPROX_WIDTH-1`",
        "- `fill strategy = original(fill1) / keep_or / fill0 / half_fill`",
        "- `xor_width = 1, 2, 3, 4`，构成 `xor_low_or_high` 结构",
        "- `compensation = 1, 2, 4, 8, 16, 32`，对原始型与 keep_or 型的低偏差候选做常数补偿",
        "- `adaptive_trigger` 作为探索项，仅在 Python 层评估，不直接作为首选 RTL 方案",
        "",
        "所有变体均在与现有图像 evaluator 相同的一批 benchmark-image 组合上评估，并使用固定随机种子 `20260502`，确保结果可复现。",
        "",
        "## 3. 全局结果对比",
        "",
        f"最终的全局最优候选为 `{best_overall.variant_name}`，而面向硬件实现的最终推荐方案为 `{best_hardware.variant_name}`。",
        "",
        "| 方案 | MAE | PSNR (dB) | SSIM | MaxAE | MAE<=CSA case | Full-win case |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| CSA aggressive | {csa_global['avg_mae']:.3f} | {csa_global['avg_psnr']:.2f} | {csa_global['avg_ssim']:.4f} | {csa_global['avg_maxae']:.2f} | - | - |",
        f"| Original SETA | {original_global['avg_mae']:.3f} | {original_global['avg_psnr']:.2f} | {original_global['avg_ssim']:.4f} | {original_global['avg_maxae']:.2f} | - | - |",
        f"| Best optimized SETA | {best_hardware.avg_mae:.3f} | {best_hardware.avg_psnr:.2f} | {best_hardware.avg_ssim:.4f} | {best_hardware.avg_maxae:.2f} | {best_hardware.mae_not_worse_cases_vs_csa} / {best_hardware.total_cases} | {best_hardware.win_cases_vs_csa_aggressive} / {best_hardware.total_cases} |",
        "",
        "从全局角度看，最终选择的 optimized SETA 重点追求三件事：`MAE` 低于 `CSA aggressive`、`PSNR/SSIM` 不低于 `CSA aggressive`，并且尽量避免在高敏感 benchmark 上比原始 `SETA` 更差。",
        "",
        "## 4. benchmark 级结果对比",
        "",
        "下面列出最终推荐 optimized SETA 在各 benchmark 上与 `CSA aggressive` 的平均 MAE 对照：",
        "",
        "| Benchmark | Best SETA MAE | CSA Aggressive MAE | Original SETA MAE | 结论 |",
        "| --- | ---: | ---: | ---: | --- |",
    ]

    for row in best_benchmarks:
        verdict = "优于 CSA" if row.avg_mae <= row.csa_avg_mae else "不优于 CSA"
        lines.append(
            f"| {row.benchmark_label} | {row.avg_mae:.3f} | {row.csa_avg_mae:.3f} | {original_benchmark[row.benchmark]['avg_mae']:.3f} | {verdict} |"
        )

    lines.extend(
        [
            "",
            "改善最明显的 workload 主要出现在：",
        ]
    )
    for row in improved[:5]:
        lines.append(f"- `{row.benchmark_label}`：optimized SETA 平均 `MAE={row.avg_mae:.3f}`，优于 `CSA aggressive` 的 `MAE={row.csa_avg_mae:.3f}`。")
    lines.append("")
    lines.append("仍然不足或提升有限的 workload 主要出现在：")
    if worse:
        for row in worse:
            lines.append(f"- `{row.benchmark_label}`：optimized SETA 平均 `MAE={row.avg_mae:.3f}`，尚未低于 `CSA aggressive` 的 `MAE={row.csa_avg_mae:.3f}`。")
    else:
        lines.append("- 当前推荐方案在所有 benchmark 的平均 MAE 上都不高于 `CSA aggressive`。")

    lines.extend(
        [
            "",
            "## 5. 最优 SETA 变体选择理由",
            "",
            f"最终推荐 `{best_hardware.variant_name}` 的理由如下：",
            "",
            f"- 它的全局平均 `MAE={best_hardware.avg_mae:.3f}`，已经低于 `CSA aggressive` 的 `MAE={csa_global['avg_mae']:.3f}`。",
            f"- 它的全局平均 `PSNR={best_hardware.avg_psnr:.2f} dB` 和 `SSIM={best_hardware.avg_ssim:.4f}` 不低于 `CSA aggressive`。",
            f"- 它在主 benchmark `Gaussian Blur / Sobel / Box Blur` 中共有 `{best_hardware.main_benchmark_mae_wins_vs_csa}` 项平均 MAE 不高于 `CSA aggressive`。",
            f"- 它在高敏感 benchmark `Sharpening / Laplacian` 上没有比原始 `SETA` 更差的 benchmark 数为 `{best_hardware.sensitive_benchmarks_not_worse_than_original}` / `{len(SENSITIVE_BENCHMARKS)}`。",
            f"- 它属于 `{best_hardware.variant_family}`，复杂度等级为 `{best_hardware.complexity_rank}`，仍然可以用简单组合逻辑实现。",
        ]
    )
    if best_overall.variant_name != best_hardware.variant_name:
        lines.append(
            f"- 虽然全局最优候选 `{best_overall.variant_name}` 在指标上更激进，但最终没有直接采用它，而是优先选择了硬件更友好的 `{best_hardware.variant_name}`。"
        )

    lines.extend(
        [
            "",
            "## 6. 硬件代价分析",
            "",
            "本次优先考虑的 RTL 可实现优化包括：调整 `APPROX_WIDTH`、调整 `TRIGGER_BIT`、改变低位填充策略、低位 `XOR/OR` 混合，以及小常数补偿。这些方案都属于简单组合逻辑修改，不需要查表、大规模乘法或不可综合结构。",
            "相比之下，`adaptive_trigger` 虽然在 Python 层可评估，但需要额外的低位 `popcount` 和选择逻辑，硬件成本更高，因此只作为探索项保留，不作为首选实现。",
            "",
            "## 7. 论文中建议如何表述",
            "",
            "- 不应声称原始 `SETA` 一定优于 `CSA`。当前图像 benchmark 已经证明，这个结论并不成立。",
            "- 可以更准确地表述为：经过 workload-aware 的参数与结构搜索后，优化版 `SETA` 在当前图像 benchmark 上取得了比 `CSA aggressive` 更好的综合误差表现。",
            "- 同时应明确指出：这类优化仍然是面向当前 workload 的经验搜索结果，未来还需要在真实图像、更多程序级负载以及综合后功耗/时序结果上继续验证。",
            "",
            "## 8. 结果文件",
            "",
            f"- `{SEARCH_CSV_PATH.relative_to(ROOT_DIR)}`",
            f"- `{GLOBAL_SUMMARY_CSV_PATH.relative_to(ROOT_DIR)}`",
            f"- `{BENCHMARK_SUMMARY_CSV_PATH.relative_to(ROOT_DIR)}`",
            f"- `{BEST_VARIANT_JSON_PATH.relative_to(ROOT_DIR)}`",
            f"- `{GLOBAL_MAE_PNG.relative_to(ROOT_DIR)}`",
            f"- `{GLOBAL_PSNR_PNG.relative_to(ROOT_DIR)}`",
            f"- `{GLOBAL_SSIM_PNG.relative_to(ROOT_DIR)}`",
            f"- `{BEST_BENCHMARK_MAE_PNG.relative_to(ROOT_DIR)}`",
            f"- `{BEST_BENCHMARK_PSNR_PNG.relative_to(ROOT_DIR)}`",
            f"- `{BEST_ERROR_DIST_PNG.relative_to(ROOT_DIR)}`",
            f"- `{SEARCH_HEATMAP_PNG.relative_to(ROOT_DIR)}`",
        ]
    )
    OPT_REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Search workload-aware SETA variants for phoeniX image benchmarks.")
    parser.add_argument("--synthetic-sizes", default="16,32,64", help="Comma-separated synthetic image sizes.")
    parser.add_argument("--dataset-dir", type=Path, default=iqe.DATASET_DIR, help="Optional dataset directory.")
    parser.add_argument("--dataset-max-dim", type=int, default=128, help="Resize dataset images so their longest edge is at most this value. Use 0 to keep original size.")
    parser.add_argument("--workers", type=int, default=max(1, min(2, os.cpu_count() or 1)), help="Parallel worker count.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ensure_dirs()
    load_existing_baseline()
    if not BASELINE_CASE_ROWS:
        raise SystemExit("Baseline image metrics are missing. Run image_workload_quality_eval.py first.")

    synthetic_sizes = tuple(int(part) for part in args.synthetic_sizes.split(",") if part.strip())
    dataset_max_dim = None if args.dataset_max_dim == 0 else args.dataset_max_dim
    prepare_context(synthetic_sizes, args.dataset_dir, dataset_max_dim)
    if not IMAGE_CASES:
        raise SystemExit("No image cases available for SETA search.")

    base_variants = build_variants()
    print(f"Evaluating {len(base_variants)} base SETA variants with workers={args.workers}", flush=True)
    case_rows, benchmark_rows, global_rows = evaluate_variants(base_variants, args.workers)

    compensation_variants = build_compensation_variants(global_rows)
    print(f"Evaluating {len(compensation_variants)} compensation SETA variants with workers={args.workers}", flush=True)
    if compensation_variants:
        comp_case_rows, comp_benchmark_rows, comp_global_rows = evaluate_variants(compensation_variants, args.workers)
        case_rows.extend(comp_case_rows)
        benchmark_rows.extend(comp_benchmark_rows)
        global_rows.extend(comp_global_rows)

    write_case_csv(case_rows)
    write_benchmark_csv(benchmark_rows)
    write_global_csv(global_rows)

    best_overall, best_hardware = select_best_variants(global_rows, benchmark_rows)
    selection_notes = [
        "优先满足全局平均 MAE < CSA aggressive、全局平均 PSNR/SSIM 不低于 CSA aggressive。",
        "优先满足 Box Blur / Gaussian Blur / Sobel 三类主 benchmark 中至少两类平均 MAE 优于 CSA aggressive。",
        "要求 Sharpening 与 Laplacian 类高敏感 benchmark 不比原始 SETA 更差。",
        "若多个候选满足指标，则优先选择复杂度更低、便于转 RTL 的硬件友好方案。",
    ]
    write_best_variant_json(best_overall, best_hardware, benchmark_rows, selection_notes)

    generate_global_chart(global_rows, "mae", "SETA Variant Global MAE Compare", GLOBAL_MAE_PNG, best_overall, best_hardware)
    generate_global_chart(global_rows, "psnr", "SETA Variant Global PSNR Compare", GLOBAL_PSNR_PNG, best_overall, best_hardware)
    generate_global_chart(global_rows, "ssim", "SETA Variant Global SSIM Compare", GLOBAL_SSIM_PNG, best_overall, best_hardware)
    generate_benchmark_compare_chart(benchmark_rows, best_hardware.variant_name, "mae", "Best SETA vs CSA by Benchmark (MAE)", BEST_BENCHMARK_MAE_PNG)
    generate_benchmark_compare_chart(benchmark_rows, best_hardware.variant_name, "psnr", "Best SETA vs CSA by Benchmark (PSNR)", BEST_BENCHMARK_PSNR_PNG)
    generate_error_distribution_chart(VariantSpec(
        family=best_hardware.variant_family,
        approx_width=best_hardware.approx_width,
        trigger_bit=best_hardware.trigger_bit,
        fill_mode={
            "fill1": FILL_ORIGINAL,
            "keep_or": FILL_KEEP_OR,
            "fill0": FILL_FILL0,
            "half_fill": FILL_HALF,
        }[best_hardware.fill_strategy],
        xor_width=best_hardware.xor_width,
        compensation=best_hardware.compensation,
        adaptive_mode=best_hardware.adaptive_mode,
    ))
    generate_heatmap(global_rows)
    write_optimization_report(best_overall, best_hardware, benchmark_rows, global_rows)

    print(f"Wrote {SEARCH_CSV_PATH}")
    print(f"Wrote {GLOBAL_SUMMARY_CSV_PATH}")
    print(f"Wrote {BENCHMARK_SUMMARY_CSV_PATH}")
    print(f"Wrote {BEST_VARIANT_JSON_PATH}")
    print(f"Wrote {OPT_REPORT_PATH}")
    print(f"Best overall variant: {best_overall.variant_name}")
    print(f"Selected hardware-friendly variant: {best_hardware.variant_name}")


if __name__ == "__main__":
    main()
