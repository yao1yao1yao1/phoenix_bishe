#!/usr/bin/env python3
"""Search hardware-friendly SETA variants with APPROX_WIDTH >= 8."""

from __future__ import annotations

import argparse
import csv
import json
import math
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
FULL_APPROX_WIDTHS = (8,)
WIDER_APPROX_WIDTHS = (9, 10, 11, 12)
COMPENSATION_VALUES = (1, 2, 4, 8, 16, 32)
HYBRID_XOR_WIDTHS = (1, 2, 3, 4)

PIXEL_CASES = ("gradient_32", "checkerboard_32", "random_noise_32")
PROXY_BENCHMARKS = (
    "box_blur_3x3",
    "gaussian_blur_3x3",
    "sharpening_3x3",
    "sobel_edge",
    "laplacian_filter",
)

RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results" / "seta_aw_ge8"
REPORT_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "report"

BASELINE_JSON_PATH = ROOT_DIR / "experiments" / "image_benchmarks" / "results" / "image_quality_metrics.json"
BASELINE_CSV_PATH = ROOT_DIR / "experiments" / "image_benchmarks" / "results" / "image_quality_metrics.csv"
BASELINE_REPORT_PATH = REPORT_DIR / "image_benchmark_summary.md"

DETAIL_CSV_PATH = RESULTS_DIR / "seta_aw_ge8_variant_detail.csv"
GLOBAL_SUMMARY_CSV_PATH = RESULTS_DIR / "seta_aw_ge8_global_summary.csv"
BENCHMARK_SUMMARY_CSV_PATH = RESULTS_DIR / "seta_aw_ge8_benchmark_summary.csv"
BEST_JSON_PATH = RESULTS_DIR / "best_seta_aw_ge8.json"

GLOBAL_MAE_PNG = RESULTS_DIR / "aw_ge8_global_mae_compare.png"
GLOBAL_PSNR_PNG = RESULTS_DIR / "aw_ge8_global_psnr_compare.png"
GLOBAL_SSIM_PNG = RESULTS_DIR / "aw_ge8_global_ssim_compare.png"
AW8_CANDIDATE_MAE_PNG = RESULTS_DIR / "aw8_candidates_mae_compare.png"
BEST_BENCHMARK_MAE_PNG = RESULTS_DIR / "best_aw_ge8_vs_csa_by_benchmark_mae.png"
BEST_BENCHMARK_PSNR_PNG = RESULTS_DIR / "best_aw_ge8_vs_csa_by_benchmark_psnr.png"
HEATMAP_PNG = RESULTS_DIR / "aw_ge8_heatmap_approx_width_trigger_bit.png"
ERROR_DIST_PNG = RESULTS_DIR / "best_aw_ge8_error_distribution.png"

REPORT_PATH = REPORT_DIR / "seta_aw_ge8_optimization_report.md"


FILL_FILL1 = 0
FILL_KEEP_BASE = 1
FILL_FILL0 = 2
FILL_HALF_FILL = 3
FILL_MSB_ONLY = 4
FILL_ALT_0101 = 5
FILL_ALT_1010 = 6

LOW_ALL_OR = 0
LOW_ALL_XOR = 1
LOW_XOR_OR_HYBRID = 2
LOW_OR_XOR_HYBRID = 3

FILL_LABELS = {
    FILL_FILL1: "fill1",
    FILL_KEEP_BASE: "keep_or",
    FILL_FILL0: "fill0",
    FILL_HALF_FILL: "half_fill",
    FILL_MSB_ONLY: "msb_only_fill",
    FILL_ALT_0101: "alternating_fill_0101",
    FILL_ALT_1010: "alternating_fill_1010",
}

LOW_LABELS = {
    LOW_ALL_OR: "all_or",
    LOW_ALL_XOR: "all_xor",
    LOW_XOR_OR_HYBRID: "xor_or_hybrid",
    LOW_OR_XOR_HYBRID: "or_xor_hybrid",
}

MAIN_BENCHMARKS = ("box_blur_3x3", "gaussian_blur_3x3", "sobel_edge")
SENSITIVE_BENCHMARKS = ("sharpening_3x3", "sharpening_5x5", "laplacian_filter")
MANDATORY_AW8_NAMES = {
    "AW8_T7_keep_or",
    "AW8_T7_fill0",
    "AW8_T7_half_fill",
    "AW8_T4_keep_or",
    "AW8_T7_xor4_or4_keep_or",
    "AW8_T7_xor4_or4_half_fill",
    "AW8_T7_keep_or_bias",
    "AW8_T5_xor3_or5_keep_or",
    "AW8_T5_xor3_or5_keep_or_bias",
}


@dataclass(frozen=True)
class VariantSpec:
    approx_width: int
    trigger_bit: int
    fill_mode: int
    low_mode: int
    xor_width: int
    compensation: int
    user_label: str = ""
    parent_name: str = ""

    @property
    def fill_strategy(self) -> str:
        return FILL_LABELS[self.fill_mode]

    @property
    def low_mode_label(self) -> str:
        return LOW_LABELS[self.low_mode]

    @property
    def complexity_rank(self) -> int:
        rank = 0
        if self.low_mode in {LOW_XOR_OR_HYBRID, LOW_OR_XOR_HYBRID}:
            rank += 1
        if self.low_mode == LOW_ALL_XOR:
            rank += 1
        if self.fill_mode in {FILL_MSB_ONLY, FILL_ALT_0101, FILL_ALT_1010}:
            rank += 1
        if self.compensation != 0:
            rank += 1
        return rank

    @property
    def hardware_friendly(self) -> bool:
        return True

    @property
    def carry_chain_bits_in_approx(self) -> int:
        return 0

    @property
    def variant_name(self) -> str:
        if self.user_label:
            return self.user_label

        prefix = f"AW{self.approx_width}_T{self.trigger_bit}"
        low_part = ""
        if self.low_mode == LOW_ALL_OR:
            low_part = ""
        elif self.low_mode == LOW_ALL_XOR:
            low_part = "_all_xor"
        elif self.low_mode == LOW_XOR_OR_HYBRID:
            low_part = f"_xor{self.xor_width}_or{self.approx_width - self.xor_width}"
        elif self.low_mode == LOW_OR_XOR_HYBRID:
            low_part = f"_or{self.xor_width}_xor{self.approx_width - self.xor_width}"

        name = prefix + low_part
        if self.fill_mode != FILL_FILL1 or self.low_mode == LOW_ALL_OR:
            name += f"_{self.fill_strategy}"
        if self.compensation != 0:
            comp = f"p{abs(self.compensation)}" if self.compensation > 0 else f"m{abs(self.compensation)}"
            name += f"_comp{comp}"
        return name

    @property
    def cache_key(self) -> tuple[int, int, int, int, int, int]:
        return (
            self.approx_width,
            self.trigger_bit,
            self.fill_mode,
            self.low_mode,
            self.xor_width,
            self.compensation,
        )


@dataclass
class CaseMetric:
    variant_name: str
    approx_width: int
    trigger_bit: int
    fill_strategy: str
    low_mode: str
    xor_width: int
    compensation: int
    complexity_rank: int
    hardware_friendly: int
    carry_chain_bits_in_approx: int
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
    positive_error_ratio: float
    negative_error_ratio: float
    csa_mae: float
    csa_psnr: float
    csa_ssim: float
    csa_maxae: float
    csa_changed_ratio: float
    csa_within1_ratio: float
    mae_better_than_csa: int
    psnr_better_than_csa: int
    ssim_better_than_csa: int


@dataclass
class BenchmarkSummary:
    variant_name: str
    approx_width: int
    trigger_bit: int
    fill_strategy: str
    low_mode: str
    xor_width: int
    compensation: int
    complexity_rank: int
    benchmark: str
    benchmark_label: str
    benchmark_avg_mae: float
    benchmark_avg_nmae: float
    benchmark_avg_mse: float
    benchmark_avg_psnr: float
    benchmark_avg_ssim: float
    benchmark_avg_maxae: float
    benchmark_avg_changed_ratio: float
    benchmark_avg_within1_ratio: float
    benchmark_avg_mean_bias: float
    benchmark_avg_positive_error_ratio: float
    benchmark_avg_negative_error_ratio: float
    csa_avg_mae: float
    csa_avg_psnr: float
    csa_avg_ssim: float
    csa_avg_maxae: float
    mae_better_than_csa: int
    psnr_better_than_csa: int
    ssim_better_than_csa: int


@dataclass
class GlobalSummary:
    variant_name: str
    approx_width: int
    trigger_bit: int
    fill_strategy: str
    low_mode: str
    xor_width: int
    compensation: int
    complexity_rank: int
    hardware_friendly: int
    carry_chain_bits_in_approx: int
    global_avg_mae: float
    global_avg_nmae: float
    global_avg_mse: float
    global_avg_psnr: float
    global_avg_ssim: float
    global_avg_maxae: float
    global_avg_changed_ratio: float
    global_avg_within1_ratio: float
    global_avg_mean_bias: float
    global_avg_positive_error_ratio: float
    global_avg_negative_error_ratio: float
    win_cases_by_mae: int
    win_cases_by_psnr: int
    win_cases_by_ssim: int
    total_cases: int
    win_rate_by_mae: float
    benchmark_win_count: int
    main_benchmark_win_count: int
    sensitive_not_worse_than_original_count: int
    is_better_than_csa_aggressive: int
    meets_primary_goals: int
    meets_case_goals: int
    meets_paper_goal: int


BASELINE_CASE_ROWS: dict[tuple[str, str, str], dict[str, float | str]] = {}
BASELINE_REPORT_TEXT = ""
IMAGE_CASES: list[iqe.ImageCase] = []
REFERENCE_OUTPUTS: dict[tuple[str, str], list[list[int]]] = {}


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)


def load_existing_baseline() -> None:
    global BASELINE_CASE_ROWS, BASELINE_REPORT_TEXT

    BASELINE_CASE_ROWS = {}
    if BASELINE_CSV_PATH.exists():
        with BASELINE_CSV_PATH.open("r", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                BASELINE_CASE_ROWS[(row["benchmark"], row["image_name"], row["mode"])] = {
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

    BASELINE_REPORT_TEXT = BASELINE_REPORT_PATH.read_text(encoding="utf-8") if BASELINE_REPORT_PATH.exists() else ""


def baseline_mode_case(benchmark_name: str, image_name: str, mode_name: str) -> dict[str, float | str]:
    return BASELINE_CASE_ROWS[(benchmark_name, image_name, mode_name)]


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


def prepare_context(synthetic_sizes: tuple[int, ...], dataset_dir: Path, dataset_max_dim: int | None) -> None:
    global IMAGE_CASES, REFERENCE_OUTPUTS
    IMAGE_CASES = iqe.build_image_cases(synthetic_sizes, dataset_dir, dataset_max_dim)
    REFERENCE_OUTPUTS = {}
    exact_mode = iqe.MODE_BY_NAME["exact"]
    for benchmark in iqe.BENCHMARKS:
        for image_case in IMAGE_CASES:
            REFERENCE_OUTPUTS[(benchmark.name, image_case.name)] = iqe.run_benchmark(image_case.pixels, benchmark, exact_mode)


def build_aw8_full_variants() -> list[VariantSpec]:
    variants: list[VariantSpec] = []
    for approx_width in FULL_APPROX_WIDTHS:
        for trigger_bit in range(approx_width):
            for fill_mode in (
                FILL_FILL1,
                FILL_KEEP_BASE,
                FILL_FILL0,
                FILL_HALF_FILL,
                FILL_MSB_ONLY,
                FILL_ALT_0101,
                FILL_ALT_1010,
            ):
                variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_ALL_OR, 0, 0))
                variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_ALL_XOR, 0, 0))
                for xor_width in HYBRID_XOR_WIDTHS:
                    variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_XOR_OR_HYBRID, xor_width, 0))
                    variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_OR_XOR_HYBRID, xor_width, 0))
    return dedupe_variants(variants)


def build_wider_proxy_variants() -> list[VariantSpec]:
    variants: list[VariantSpec] = []
    for approx_width in WIDER_APPROX_WIDTHS:
        for trigger_bit in range(approx_width):
            for fill_mode in (
                FILL_FILL1,
                FILL_KEEP_BASE,
                FILL_FILL0,
                FILL_HALF_FILL,
                FILL_MSB_ONLY,
            ):
                variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_ALL_OR, 0, 0))
                variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_ALL_XOR, 0, 0))
                for xor_width in (2, 3, 4):
                    if xor_width < approx_width:
                        variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_XOR_OR_HYBRID, xor_width, 0))
                        variants.append(VariantSpec(approx_width, trigger_bit, fill_mode, LOW_OR_XOR_HYBRID, xor_width, 0))
    return dedupe_variants(variants)


def dedupe_variants(variants: list[VariantSpec]) -> list[VariantSpec]:
    seen: set[tuple[object, ...]] = set()
    unique: list[VariantSpec] = []
    for spec in variants:
        key = spec.cache_key + (spec.user_label,)
        if key in seen:
            continue
        seen.add(key)
        unique.append(spec)
    return unique


def base_low_bit(lhs_u: int, rhs_u: int, bit_index: int, spec: VariantSpec) -> int:
    bit_a = (lhs_u >> bit_index) & 1
    bit_b = (rhs_u >> bit_index) & 1
    if spec.low_mode == LOW_ALL_OR:
        return bit_a | bit_b
    if spec.low_mode == LOW_ALL_XOR:
        return bit_a ^ bit_b
    if spec.low_mode == LOW_XOR_OR_HYBRID:
        return (bit_a ^ bit_b) if bit_index < spec.xor_width else (bit_a | bit_b)
    if spec.low_mode == LOW_OR_XOR_HYBRID:
        return (bit_a | bit_b) if bit_index < spec.xor_width else (bit_a ^ bit_b)
    raise ValueError(f"Unsupported low_mode {spec.low_mode}")


def filled_low_bit(lhs_u: int, rhs_u: int, bit_index: int, spec: VariantSpec, trigger_hit: int) -> int:
    base_bit = base_low_bit(lhs_u, rhs_u, bit_index, spec)
    if not trigger_hit:
        return base_bit

    if spec.fill_mode == FILL_FILL1:
        return 1 if bit_index < spec.trigger_bit else base_bit
    if spec.fill_mode == FILL_KEEP_BASE:
        return base_bit
    if spec.fill_mode == FILL_FILL0:
        return 0 if bit_index < spec.trigger_bit else base_bit
    if spec.fill_mode == FILL_HALF_FILL:
        if bit_index < spec.trigger_bit:
            return 1 if bit_index == max(0, spec.trigger_bit - 1) else 0
        return base_bit
    if spec.fill_mode == FILL_MSB_ONLY:
        return 1 if bit_index == spec.approx_width - 1 else 0
    if spec.fill_mode == FILL_ALT_0101:
        return bit_index & 1
    if spec.fill_mode == FILL_ALT_1010:
        return (bit_index + 1) & 1
    raise ValueError(f"Unsupported fill_mode {spec.fill_mode}")


@lru_cache(maxsize=1048576)
def variant_add32_cached(
    lhs: int,
    rhs: int,
    approx_width: int,
    trigger_bit: int,
    fill_mode: int,
    low_mode: int,
    xor_width: int,
    compensation: int,
) -> int:
    lhs_u = iqe.u32(lhs)
    rhs_u = iqe.u32(rhs)
    trigger_hit = ((lhs_u >> trigger_bit) & 1) & ((rhs_u >> trigger_bit) & 1)
    spec = VariantSpec(approx_width, trigger_bit, fill_mode, low_mode, xor_width, compensation)

    lower = 0
    for bit_index in range(approx_width):
        lower |= (filled_low_bit(lhs_u, rhs_u, bit_index, spec, trigger_hit) & 1) << bit_index

    if approx_width < 32:
        upper_mask = (1 << (32 - approx_width)) - 1
        upper = (((lhs_u >> approx_width) + (rhs_u >> approx_width) + trigger_hit) & upper_mask) << approx_width
    else:
        upper = 0

    result = iqe.s32(lower | upper)
    if compensation:
        result = iqe.s32(result + compensation)
    return result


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
        return iqe.apply_thresholding(image, iqe.MODE_BY_NAME["exact"])
    raise ValueError(f"Unsupported benchmark kind: {benchmark.kind}")


def compute_metrics(reference: list[list[int]], candidate: list[list[int]]) -> dict[str, float | int]:
    metrics = iqe.compute_metrics(reference, candidate)
    height = len(reference)
    width = len(reference[0])
    pixels = height * width
    signed_error_sum = 0
    positive = 0
    negative = 0
    for y in range(height):
        for x in range(width):
            delta = candidate[y][x] - reference[y][x]
            signed_error_sum += delta
            if delta > 0:
                positive += 1
            elif delta < 0:
                negative += 1
    metrics["mean_bias"] = signed_error_sum / pixels
    metrics["positive_error_ratio"] = positive / pixels
    metrics["negative_error_ratio"] = negative / pixels
    return metrics


def iter_eval_targets(
    benchmark_filter: set[str] | None = None,
    image_filter: set[str] | None = None,
) -> list[tuple[iqe.BenchmarkSpec, iqe.ImageCase]]:
    targets: list[tuple[iqe.BenchmarkSpec, iqe.ImageCase]] = []
    for benchmark in iqe.BENCHMARKS:
        if benchmark_filter is not None and benchmark.name not in benchmark_filter:
            continue
        for image_case in IMAGE_CASES:
            if image_filter is not None and image_case.name not in image_filter:
                continue
            targets.append((benchmark, image_case))
    return targets


def evaluate_variant(
    spec: VariantSpec,
    benchmark_filter: set[str] | None = None,
    image_filter: set[str] | None = None,
) -> tuple[list[CaseMetric], list[BenchmarkSummary], GlobalSummary]:
    case_rows: list[CaseMetric] = []
    per_benchmark: dict[str, list[CaseMetric]] = defaultdict(list)
    targets = iter_eval_targets(benchmark_filter, image_filter)

    for benchmark, image_case in targets:
        reference = REFERENCE_OUTPUTS[(benchmark.name, image_case.name)]
        candidate = run_variant_benchmark(image_case.pixels, benchmark, spec)
        metrics = compute_metrics(reference, candidate)
        csa_case = baseline_mode_case(benchmark.name, image_case.name, "csa_aggressive")
        row = CaseMetric(
            variant_name=spec.variant_name,
            approx_width=spec.approx_width,
            trigger_bit=spec.trigger_bit,
            fill_strategy=spec.fill_strategy,
            low_mode=spec.low_mode_label,
            xor_width=spec.xor_width,
            compensation=spec.compensation,
            complexity_rank=spec.complexity_rank,
            hardware_friendly=int(spec.hardware_friendly),
            carry_chain_bits_in_approx=spec.carry_chain_bits_in_approx,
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
            positive_error_ratio=float(metrics["positive_error_ratio"]),
            negative_error_ratio=float(metrics["negative_error_ratio"]),
            csa_mae=float(csa_case["mae"]),
            csa_psnr=float(csa_case["psnr"]),
            csa_ssim=float(csa_case["ssim"]),
            csa_maxae=float(csa_case["maxae"]),
            csa_changed_ratio=float(csa_case["changed_ratio"]),
            csa_within1_ratio=float(csa_case["within1_ratio"]),
            mae_better_than_csa=int(float(metrics["mae"]) <= float(csa_case["mae"])),
            psnr_better_than_csa=int(float(metrics["psnr"]) >= float(csa_case["psnr"])),
            ssim_better_than_csa=int(float(metrics["ssim"]) >= float(csa_case["ssim"])),
        )
        case_rows.append(row)
        per_benchmark[benchmark.name].append(row)

    csa_bench = baseline_mode_benchmark("csa_aggressive")
    benchmark_rows: list[BenchmarkSummary] = []
    for benchmark in iqe.BENCHMARKS:
        rows = per_benchmark.get(benchmark.name, [])
        if not rows:
            continue
        csa_summary = csa_bench[benchmark.name]
        benchmark_rows.append(
            BenchmarkSummary(
                variant_name=spec.variant_name,
                approx_width=spec.approx_width,
                trigger_bit=spec.trigger_bit,
                fill_strategy=spec.fill_strategy,
                low_mode=spec.low_mode_label,
                xor_width=spec.xor_width,
                compensation=spec.compensation,
                complexity_rank=spec.complexity_rank,
                benchmark=benchmark.name,
                benchmark_label=benchmark.label,
                benchmark_avg_mae=mean(row.mae for row in rows),
                benchmark_avg_nmae=mean(row.nmae for row in rows),
                benchmark_avg_mse=mean(row.mse for row in rows),
                benchmark_avg_psnr=mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in rows),
                benchmark_avg_ssim=mean(row.ssim for row in rows),
                benchmark_avg_maxae=mean(float(row.maxae) for row in rows),
                benchmark_avg_changed_ratio=mean(row.changed_ratio for row in rows),
                benchmark_avg_within1_ratio=mean(row.within1_ratio for row in rows),
                benchmark_avg_mean_bias=mean(row.mean_bias for row in rows),
                benchmark_avg_positive_error_ratio=mean(row.positive_error_ratio for row in rows),
                benchmark_avg_negative_error_ratio=mean(row.negative_error_ratio for row in rows),
                csa_avg_mae=float(csa_summary["avg_mae"]),
                csa_avg_psnr=float(csa_summary["avg_psnr"]),
                csa_avg_ssim=float(csa_summary["avg_ssim"]),
                csa_avg_maxae=float(csa_summary["avg_maxae"]),
                mae_better_than_csa=int(mean(row.mae for row in rows) <= float(csa_summary["avg_mae"])),
                psnr_better_than_csa=int(mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in rows) >= float(csa_summary["avg_psnr"])),
                ssim_better_than_csa=int(mean(row.ssim for row in rows) >= float(csa_summary["avg_ssim"])),
            )
        )

    csa_global = baseline_mode_global("csa_aggressive")
    original_bench = baseline_mode_benchmark("single_seta")
    total_cases = len(case_rows)
    win_cases_by_mae = sum(row.mae_better_than_csa for row in case_rows)
    win_cases_by_psnr = sum(row.psnr_better_than_csa for row in case_rows)
    win_cases_by_ssim = sum(row.ssim_better_than_csa for row in case_rows)
    benchmark_win_count = sum(item.mae_better_than_csa for item in benchmark_rows)
    main_benchmark_win_count = sum(item.mae_better_than_csa for item in benchmark_rows if item.benchmark in MAIN_BENCHMARKS)
    sensitive_not_worse = sum(
        1
        for item in benchmark_rows
        if item.benchmark in SENSITIVE_BENCHMARKS and item.benchmark_avg_mae <= float(original_bench[item.benchmark]["avg_mae"])
    )
    avg_mae = mean(row.mae for row in case_rows)
    avg_psnr = mean(80.0 if not math.isfinite(row.psnr) else row.psnr for row in case_rows)
    avg_ssim = mean(row.ssim for row in case_rows)
    meets_primary = int(
        avg_mae < float(csa_global["avg_mae"])
        and avg_psnr >= float(csa_global["avg_psnr"])
        and avg_ssim >= float(csa_global["avg_ssim"])
    )
    meets_case_goals = int(win_cases_by_mae >= 45 and benchmark_win_count >= 5)
    meets_paper_goal = int(
        meets_primary
        and meets_case_goals
        and main_benchmark_win_count >= 2
        and sensitive_not_worse == len(SENSITIVE_BENCHMARKS)
        and spec.carry_chain_bits_in_approx == 0
    )
    global_row = GlobalSummary(
        variant_name=spec.variant_name,
        approx_width=spec.approx_width,
        trigger_bit=spec.trigger_bit,
        fill_strategy=spec.fill_strategy,
        low_mode=spec.low_mode_label,
        xor_width=spec.xor_width,
        compensation=spec.compensation,
        complexity_rank=spec.complexity_rank,
        hardware_friendly=int(spec.hardware_friendly),
        carry_chain_bits_in_approx=spec.carry_chain_bits_in_approx,
        global_avg_mae=avg_mae,
        global_avg_nmae=mean(row.nmae for row in case_rows),
        global_avg_mse=mean(row.mse for row in case_rows),
        global_avg_psnr=avg_psnr,
        global_avg_ssim=avg_ssim,
        global_avg_maxae=mean(float(row.maxae) for row in case_rows),
        global_avg_changed_ratio=mean(row.changed_ratio for row in case_rows),
        global_avg_within1_ratio=mean(row.within1_ratio for row in case_rows),
        global_avg_mean_bias=mean(row.mean_bias for row in case_rows),
        global_avg_positive_error_ratio=mean(row.positive_error_ratio for row in case_rows),
        global_avg_negative_error_ratio=mean(row.negative_error_ratio for row in case_rows),
        win_cases_by_mae=win_cases_by_mae,
        win_cases_by_psnr=win_cases_by_psnr,
        win_cases_by_ssim=win_cases_by_ssim,
        total_cases=total_cases,
        win_rate_by_mae=win_cases_by_mae / total_cases,
        benchmark_win_count=benchmark_win_count,
        main_benchmark_win_count=main_benchmark_win_count,
        sensitive_not_worse_than_original_count=sensitive_not_worse,
        is_better_than_csa_aggressive=int(meets_primary and meets_case_goals),
        meets_primary_goals=meets_primary,
        meets_case_goals=meets_case_goals,
        meets_paper_goal=meets_paper_goal,
    )
    return case_rows, benchmark_rows, global_row


def evaluate_variant_worker(payload: dict[str, object]) -> tuple[list[dict[str, object]], list[dict[str, object]], dict[str, object]]:
    spec = VariantSpec(**payload["spec"])
    benchmark_filter = set(payload["benchmark_filter"]) if payload["benchmark_filter"] else None
    image_filter = set(payload["image_filter"]) if payload["image_filter"] else None
    case_rows, benchmark_rows, global_row = evaluate_variant(spec, benchmark_filter, image_filter)
    return [asdict(row) for row in case_rows], [asdict(row) for row in benchmark_rows], asdict(global_row)


def evaluate_variants(
    variants: list[VariantSpec],
    workers: int,
    benchmark_filter: set[str] | None = None,
    image_filter: set[str] | None = None,
) -> tuple[list[CaseMetric], list[BenchmarkSummary], list[GlobalSummary]]:
    case_rows: list[CaseMetric] = []
    benchmark_rows: list[BenchmarkSummary] = []
    global_rows: list[GlobalSummary] = []
    if workers <= 1:
        for index, spec in enumerate(variants, start=1):
            print(f"[{index}/{len(variants)}] {spec.variant_name}", flush=True)
            case_items, benchmark_items, global_item = evaluate_variant(spec, benchmark_filter, image_filter)
            case_rows.extend(case_items)
            benchmark_rows.extend(benchmark_items)
            global_rows.append(global_item)
        return case_rows, benchmark_rows, global_rows

    with ProcessPoolExecutor(max_workers=workers) as executor:
        future_map = {
            executor.submit(
                evaluate_variant_worker,
                {
                    "spec": asdict(spec),
                    "benchmark_filter": sorted(benchmark_filter) if benchmark_filter else [],
                    "image_filter": sorted(image_filter) if image_filter else [],
                },
            ): spec.variant_name
            for spec in variants
        }
        completed = 0
        for future in as_completed(future_map):
            completed += 1
            name = future_map[future]
            print(f"[{completed}/{len(variants)}] {name}", flush=True)
            case_dicts, benchmark_dicts, global_dict = future.result()
            case_rows.extend(CaseMetric(**item) for item in case_dicts)
            benchmark_rows.extend(BenchmarkSummary(**item) for item in benchmark_dicts)
            global_rows.append(GlobalSummary(**global_dict))
    return case_rows, benchmark_rows, global_rows


def sort_global_rows(rows: list[GlobalSummary]) -> list[GlobalSummary]:
    return sorted(
        rows,
        key=lambda row: (
            -row.meets_paper_goal,
            -row.is_better_than_csa_aggressive,
            -(1 if row.approx_width == 8 else 0),
            row.complexity_rank,
            1 if abs(row.compensation) > 16 else 0,
            row.global_avg_mae,
            -row.global_avg_psnr,
            -row.global_avg_ssim,
            row.global_avg_maxae,
        ),
    )


def proxy_rank_rows(rows: list[GlobalSummary]) -> list[GlobalSummary]:
    return sorted(
        rows,
        key=lambda row: (
            -(1 if row.approx_width == 8 else 0),
            row.global_avg_mae,
            -row.global_avg_psnr,
            -row.global_avg_ssim,
            row.complexity_rank,
        ),
    )


def select_wider_variants_from_proxy(proxy_rows: list[GlobalSummary]) -> list[str]:
    selected: list[str] = []
    grouped: dict[int, list[GlobalSummary]] = defaultdict(list)
    for row in proxy_rank_rows(proxy_rows):
        grouped[row.approx_width].append(row)
    for approx_width in WIDER_APPROX_WIDTHS:
        selected.extend(row.variant_name for row in grouped[approx_width][:8])
    return selected


def build_compensation_variants(full_base_rows: list[GlobalSummary]) -> list[VariantSpec]:
    selected = sort_global_rows(full_base_rows)
    chosen: list[GlobalSummary] = []
    chosen.extend([row for row in selected if row.approx_width == 8][:24])
    chosen.extend([row for row in selected if row.approx_width in {9, 10}][:12])
    chosen.extend([row for row in selected if row.variant_name in MANDATORY_AW8_NAMES])

    dedup: dict[str, GlobalSummary] = {row.variant_name: row for row in chosen}
    variants: list[VariantSpec] = []
    for row in dedup.values():
        if abs(row.global_avg_mean_bias) < 1e-9:
            continue
        sign = -1 if row.global_avg_mean_bias > 0 else 1
        for compensation in COMPENSATION_VALUES:
            variants.append(
                VariantSpec(
                    approx_width=row.approx_width,
                    trigger_bit=row.trigger_bit,
                    fill_mode=fill_mode_from_label(row.fill_strategy),
                    low_mode=low_mode_from_label(row.low_mode),
                    xor_width=row.xor_width,
                    compensation=sign * compensation,
                    parent_name=row.variant_name,
                )
            )
    return dedupe_variants(variants)


def fill_mode_from_label(label: str) -> int:
    for key, value in FILL_LABELS.items():
        if value == label:
            return key
    raise KeyError(label)


def low_mode_from_label(label: str) -> int:
    for key, value in LOW_LABELS.items():
        if value == label:
            return key
    raise KeyError(label)


def find_summary(rows: list[GlobalSummary], variant_name: str) -> GlobalSummary | None:
    for row in rows:
        if row.variant_name == variant_name:
            return row
    return None


def select_best_candidate(rows: list[GlobalSummary]) -> GlobalSummary:
    ordered = sort_global_rows(rows)
    return ordered[0]


def top5_near_miss(rows: list[GlobalSummary]) -> list[GlobalSummary]:
    return sorted(
        rows,
        key=lambda row: (
            -row.is_better_than_csa_aggressive,
            -row.meets_primary_goals,
            -(1 if row.approx_width == 8 else 0),
            row.global_avg_mae,
            -row.global_avg_psnr,
            -row.global_avg_ssim,
            -row.win_cases_by_mae,
            -row.benchmark_win_count,
            row.complexity_rank,
        ),
    )[:5]


def safe_psnr(value: float) -> float:
    return 80.0 if not math.isfinite(value) else value


def write_detail_csv(rows: list[CaseMetric]) -> None:
    fieldnames = list(asdict(rows[0]).keys()) if rows else []
    with DETAIL_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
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
        for row in sorted(rows, key=lambda item: (item.variant_name, item.benchmark)):
            writer.writerow(asdict(row))


def write_global_csv(rows: list[GlobalSummary]) -> None:
    fieldnames = list(asdict(rows[0]).keys()) if rows else []
    with GLOBAL_SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in sort_global_rows(rows):
            writer.writerow(asdict(row))


def make_canvas(width: int, height: int) -> tuple[Image.Image, ImageDraw.ImageDraw, ImageFont.ImageFont]:
    image = Image.new("RGB", (width, height), (248, 250, 252))
    return image, ImageDraw.Draw(image), ImageFont.load_default()


def draw_title(draw: ImageDraw.ImageDraw, font: ImageFont.ImageFont, title: str, subtitle: str) -> None:
    draw.text((24, 18), title, fill=(15, 23, 42), font=font)
    draw.text((24, 36), subtitle, fill=(71, 85, 105), font=font)


def bar_color(label: str) -> tuple[int, int, int]:
    if label == "CSA Aggressive":
        return (217, 72, 65)
    if label == "Original SETA":
        return (15, 118, 110)
    return (29, 78, 216)


def generate_global_chart(rows: list[GlobalSummary], metric: str, title: str, path: Path) -> None:
    csa = baseline_mode_global("csa_aggressive")
    original = baseline_mode_global("single_seta")
    selected = [
        ("CSA Aggressive", float(csa[f"avg_{metric}"])),
        ("Original SETA", float(original[f"avg_{metric}"])),
    ]
    selected.extend((row.variant_name, getattr(row, f"global_avg_{metric}")) for row in sort_global_rows(rows)[:10])
    dedup: list[tuple[str, float]] = []
    seen: set[str] = set()
    for label, value in selected:
        if label in seen:
            continue
        seen.add(label)
        dedup.append((label, value))

    if metric == "mae":
        dedup.sort(key=lambda item: item[1])
    else:
        dedup.sort(key=lambda item: item[1], reverse=True)

    width = 1360
    height = 120 + 54 * len(dedup)
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, title, "CSA baseline, original SETA, and leading AW>=8 variants.")
    values = [safe_psnr(value) if metric == "psnr" else value for _, value in dedup]
    min_value = min(values)
    max_value = max(values)
    span = max(max_value - min_value, 1e-9)
    left = 360
    right = width - 40
    for index, (label, value) in enumerate(dedup):
        y = 80 + 54 * index
        draw.text((24, y + 12), label, fill=(15, 23, 42), font=font)
        plotted = safe_psnr(value) if metric == "psnr" else value
        norm = (plotted - min_value) / span
        draw.rectangle((left, y + 8, left + int(norm * (right - left)), y + 30), fill=bar_color(label))
        draw.text((right - 160, y + 12), f"{value:.4f}" if metric == "ssim" else f"{value:.3f}", fill=(15, 23, 42), font=font)
    image.save(path)


def generate_aw8_candidate_mae_chart(rows: list[GlobalSummary]) -> None:
    names = [
        "AW8_T7_keep_or",
        "AW8_T7_fill0",
        "AW8_T7_half_fill",
        "AW8_T4_keep_or",
        "AW8_T7_xor4_or4_keep_or",
        "AW8_T7_xor4_or4_half_fill",
    ]
    selected = [find_summary(rows, name) for name in names]
    selected = [row for row in selected if row is not None]
    best = select_best_candidate(rows)
    if best.variant_name not in {row.variant_name for row in selected}:
        selected.append(best)

    width = 1280
    height = 120 + 54 * len(selected)
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, "AW8 Candidate MAE Compare", "Requested AW8 candidates plus the selected best variant.")
    values = [row.global_avg_mae for row in selected]
    min_value = min(values)
    max_value = max(values)
    span = max(max_value - min_value, 1e-9)
    left = 420
    right = width - 40
    for index, row in enumerate(sorted(selected, key=lambda item: item.global_avg_mae)):
        y = 80 + 54 * index
        draw.text((24, y + 12), row.variant_name, fill=(15, 23, 42), font=font)
        norm = (row.global_avg_mae - min_value) / span
        draw.rectangle((left, y + 8, left + int(norm * (right - left)), y + 30), fill=(29, 78, 216))
        draw.text((right - 140, y + 12), f"{row.global_avg_mae:.3f}", fill=(15, 23, 42), font=font)
    image.save(AW8_CANDIDATE_MAE_PNG)


def generate_benchmark_compare_chart(benchmark_rows: list[BenchmarkSummary], best_variant_name: str, metric: str, path: Path, title: str) -> None:
    best_map = {row.benchmark: row for row in benchmark_rows if row.variant_name == best_variant_name}
    csa_map = baseline_mode_benchmark("csa_aggressive")
    original_map = baseline_mode_benchmark("single_seta")

    width = 1380
    height = 720
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, title, "Per-benchmark comparison among CSA aggressive, original SETA, and selected AW>=8 variant.")
    labels = [benchmark.label for benchmark in iqe.BENCHMARKS]
    keys = [benchmark.name for benchmark in iqe.BENCHMARKS]
    values = []
    for key in keys:
        values.extend([
            float(csa_map[key][f"avg_{metric}"]),
            float(original_map[key][f"avg_{metric}"]),
            float(getattr(best_map[key], f"benchmark_avg_{metric}")),
        ])
    if metric == "psnr":
        values = [safe_psnr(value) for value in values]
    v_min = 0.0 if metric != "ssim" else min(values)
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
        ("Selected", best_map, (29, 78, 216)),
    ]
    for group_index, key in enumerate(keys):
        x0 = chart_left + group_index * group_w
        draw.text((x0 + 4, chart_bottom + 12), labels[group_index], fill=(15, 23, 42), font=font)
        for series_index, (_, source, color) in enumerate(series):
            value = float(source[key][f"avg_{metric}"]) if isinstance(source[key], dict) else float(getattr(source[key], f"benchmark_avg_{metric}"))
            plotted = safe_psnr(value) if metric == "psnr" else value
            y = chart_bottom - (plotted - v_min) / max(v_max - v_min, 1e-9) * chart_h
            x1 = x0 + (series_index + 1) * bar_w
            draw.rectangle((x1, y, x1 + bar_w, chart_bottom), fill=color)
    image.save(path)


def generate_heatmap(rows: list[GlobalSummary]) -> None:
    best_cell: dict[tuple[int, int], GlobalSummary] = {}
    for row in rows:
        key = (row.approx_width, row.trigger_bit)
        prev = best_cell.get(key)
        if prev is None or row.global_avg_mae < prev.global_avg_mae:
            best_cell[key] = row

    width = 1320
    height = 560
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, "AW>=8 SETA Heatmap", "Each cell shows the lowest-MAE fully evaluated variant for one (APPROX_WIDTH, TRIGGER_BIT).")
    left = 140
    top = 120
    cell_w = 94
    cell_h = 62
    values = [row.global_avg_mae for row in best_cell.values()]
    v_min = min(values)
    v_max = max(values)
    max_trigger = max(WIDER_APPROX_WIDTHS)
    for aw_index, approx_width in enumerate((8, 9, 10, 11, 12)):
        y = top + aw_index * cell_h
        draw.text((32, y + 18), f"AW={approx_width}", fill=(15, 23, 42), font=font)
        for trigger_bit in range(max_trigger):
            x = left + trigger_bit * cell_w
            draw.rectangle((x, y, x + cell_w - 6, y + cell_h - 6), outline=(203, 213, 225))
            if trigger_bit >= approx_width:
                draw.text((x + 24, y + 20), "N/A", fill=(148, 163, 184), font=font)
                continue
            row = best_cell.get((approx_width, trigger_bit))
            if row is None:
                draw.text((x + 16, y + 20), "skip", fill=(148, 163, 184), font=font)
                continue
            norm = 0.0 if v_max == v_min else (row.global_avg_mae - v_min) / (v_max - v_min)
            color = (int(30 + norm * 190), int(120 + (1.0 - norm) * 70), int(110 + (1.0 - norm) * 90))
            draw.rectangle((x + 1, y + 1, x + cell_w - 7, y + cell_h - 7), fill=color)
            draw.text((x + 8, y + 10), f"{row.global_avg_mae:.2f}", fill=(255, 255, 255), font=font)
            draw.text((x + 8, y + 28), row.fill_strategy[:8], fill=(255, 255, 255), font=font)
    for trigger_bit in range(max_trigger):
        draw.text((left + trigger_bit * cell_w + 18, 86), f"T={trigger_bit}", fill=(15, 23, 42), font=font)
    image.save(HEATMAP_PNG)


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


def collect_signed_errors_for_mode(mode_name: str) -> list[int]:
    mode = iqe.MODE_BY_NAME[mode_name]
    errors: list[int] = []
    for benchmark in iqe.BENCHMARKS:
        for image_case in IMAGE_CASES:
            reference = REFERENCE_OUTPUTS[(benchmark.name, image_case.name)]
            candidate = iqe.run_benchmark(image_case.pixels, benchmark, mode)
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
    csa_errors = collect_signed_errors_for_mode("csa_aggressive")
    original_errors = collect_signed_errors_for_mode("single_seta")
    best_errors = collect_signed_errors_for_variant(best_spec)
    bins = tuple(range(-128, 145, 16))
    series = [
        ("CSA Aggressive", histogram_counts(csa_errors, bins), (217, 72, 65)),
        ("Original SETA", histogram_counts(original_errors, bins), (15, 118, 110)),
        ("Selected AW>=8", histogram_counts(best_errors, bins), (29, 78, 216)),
    ]
    max_count = max(max(counts) for _, counts, _ in series)
    width = 1380
    height = 720
    image, draw, font = make_canvas(width, height)
    draw_title(draw, font, "AW>=8 Error Distribution", "Signed pixel-error histogram over all benchmark outputs.")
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
        draw.text((x0 + 2, bottom + 10), f"{bins[bin_index]}", fill=(15, 23, 42), font=font)
        for series_index, (_, counts, color) in enumerate(series):
            x1 = x0 + (series_index + 1) * single_w
            bar_h = 0 if max_count == 0 else counts[bin_index] / max_count * chart_h
            draw.rectangle((x1, bottom - bar_h, x1 + single_w, bottom), fill=color)
    image.save(ERROR_DIST_PNG)


def build_best_json(
    rows: list[GlobalSummary],
    benchmark_rows: list[BenchmarkSummary],
    proxy_count: int,
    full_base_count: int,
    full_comp_count: int,
) -> None:
    best = select_best_candidate(rows)
    csa = baseline_mode_global("csa_aggressive")
    original = baseline_mode_global("single_seta")
    top5 = top5_near_miss(rows)
    blockers = []
    best_bench_rows = [row for row in benchmark_rows if row.variant_name == best.variant_name]
    for item in sorted(best_bench_rows, key=lambda row: row.benchmark):
        if item.benchmark_avg_mae > item.csa_avg_mae:
            blockers.append(
                {
                    "benchmark": item.benchmark,
                    "benchmark_label": item.benchmark_label,
                    "selected_avg_mae": item.benchmark_avg_mae,
                    "csa_avg_mae": item.csa_avg_mae,
                }
            )

    payload = {
        "random_seed": RANDOM_SEED,
        "search_notes": [
            "AW=8 candidates were fully evaluated on all 63 benchmark-image cases.",
            "AW=9..12 used a staged proxy sweep first, then fully evaluated only the leading wider candidates.",
            "Compensation was applied as a second-stage bias-guided refinement on promising fully evaluated variants.",
        ],
        "counts": {
            "proxy_variants_evaluated": proxy_count,
            "full_base_variants_evaluated": full_base_count,
            "full_compensation_variants_evaluated": full_comp_count,
            "total_fully_evaluated_variants": len(rows),
        },
        "criteria": {
            "global_avg_mae_lt_csa": float(csa["avg_mae"]),
            "global_avg_psnr_ge_csa": float(csa["avg_psnr"]),
            "global_avg_ssim_ge_csa": float(csa["avg_ssim"]),
            "win_cases_by_mae_ge": 45,
            "benchmark_win_count_ge": 5,
        },
        "csa_aggressive_baseline": csa,
        "original_seta_baseline": original,
        "selected_variant": asdict(best),
        "satisfies_all_constraints": bool(best.is_better_than_csa_aggressive),
        "top5_nearest_variants": [asdict(row) for row in top5],
        "selected_benchmark_summary": [asdict(row) for row in sorted(best_bench_rows, key=lambda item: item.benchmark)],
        "blocker_benchmarks": blockers,
    }
    BEST_JSON_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_report(rows: list[GlobalSummary], benchmark_rows: list[BenchmarkSummary], proxy_count: int, full_base_count: int, full_comp_count: int) -> None:
    best = select_best_candidate(rows)
    csa = baseline_mode_global("csa_aggressive")
    original = baseline_mode_global("single_seta")
    best_bench = [row for row in benchmark_rows if row.variant_name == best.variant_name]
    top5 = top5_near_miss(rows)
    lines = [
        "# SETA AW>=8 优化报告",
        "",
        "## 1. 为什么 AW=4 虽然指标好但不适合作为最终论文方案",
        "",
        "上一轮搜索中，`AW=4, T=3, fill0` 在当前 synthetic 图像 benchmark 上获得了很低的误差，但它把近似区缩到 4 bit，已经偏离了本文默认的“低 8 位近似、高 24 位精确”的 SETA 设计初衷。对于论文硬件实现部分，这种配置虽然质量好，却弱化了低位近似加法器的面积/功耗收益，因此不宜直接作为最终结论。",
        "",
        "## 2. 为什么本文要求 APPROX_WIDTH >= 8",
        "",
        "本文当前 RTL 和论文前文都默认 SETA 以 32 位加法器的低 8 位作为近似区，因此本轮搜索显式加入硬约束：`APPROX_WIDTH >= 8`，并且最终推荐优先从 `APPROX_WIDTH = 8` 中选取。这样可以确保图像质量改进不是靠把近似区缩小到几乎接近精确加法得到的。",
        "",
        "## 3. AW>=8 搜索空间说明",
        "",
        f"- 固定 `WIDTH=32`，其中 `AW=8` 做了全量 full evaluation，`AW=9~12` 做了 proxy sweep 后再对领先候选做 full evaluation。",
        "- `TRIGGER_BIT = 0 .. APPROX_WIDTH-1`。",
        "- `fill strategy` 扫描了 `fill1 / keep_or / fill0 / half_fill / msb_only_fill / alternating_fill_0101 / alternating_fill_1010`。",
        "- `low-bit generation` 扫描了 `all_or / all_xor / xor_or_hybrid / or_xor_hybrid`。",
        "- `compensation` 对有明显 bias 的 promising 候选做了 `1, 2, 4, 8, 16, 32` 的自动符号补偿。",
        f"- 随机种子固定为 `{RANDOM_SEED}`。",
        f"- proxy/full 评估数量分别为 `{proxy_count}` / `{full_base_count + full_comp_count}` 个变体。",
        "",
        "## 4. 原始 SETA、CSA aggressive、最优 AW>=8 SETA 的全局对比",
        "",
        "| 方案 | AW | Fill | Low mode | Comp | MAE | PSNR (dB) | SSIM | MaxAE | MAE win cases | Benchmark wins |",
        "| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| CSA aggressive | - | - | - | - | {csa['avg_mae']:.3f} | {csa['avg_psnr']:.2f} | {csa['avg_ssim']:.4f} | {csa['avg_maxae']:.2f} | - | - |",
        f"| Original SETA | 8 | fill1 | all_or | 0 | {original['avg_mae']:.3f} | {original['avg_psnr']:.2f} | {original['avg_ssim']:.4f} | {original['avg_maxae']:.2f} | - | - |",
        f"| Selected AW>=8 SETA | {best.approx_width} | {best.fill_strategy} | {best.low_mode} | {best.compensation} | {best.global_avg_mae:.3f} | {best.global_avg_psnr:.2f} | {best.global_avg_ssim:.4f} | {best.global_avg_maxae:.2f} | {best.win_cases_by_mae} / {best.total_cases} | {best.benchmark_win_count} / 7 |",
        "",
        "## 5. benchmark 级对比",
        "",
        "| Benchmark | Selected MAE | CSA MAE | Original SETA MAE | 结论 |",
        "| --- | ---: | ---: | ---: | --- |",
    ]

    original_bench = baseline_mode_benchmark("single_seta")
    for row in sorted(best_bench, key=lambda item: item.benchmark):
        verdict = "优于 CSA" if row.benchmark_avg_mae <= row.csa_avg_mae else "劣于 CSA"
        lines.append(
            f"| {row.benchmark_label} | {row.benchmark_avg_mae:.3f} | {row.csa_avg_mae:.3f} | {original_bench[row.benchmark]['avg_mae']:.3f} | {verdict} |"
        )

    lines.extend(
        [
            "",
            "## 6. 最优方案的硬件实现复杂度分析",
            "",
            f"最终选中的方案是 `{best.variant_name}`。它的复杂度等级记为 `{best.complexity_rank}`，近似区内部完整进位传播位数为 `{best.carry_chain_bits_in_approx}`，因此没有退化成低位精确 RCA。",
            "如果该方案采用 `all_or` 或简单 `xor/or` 混合，它只是在原始 SETA 的低位生成逻辑上增加少量 XOR 和选择门；如果带小常数 compensation，则额外增加一个很短的常数加减路径，但不需要乘法器、查表或不可综合逻辑。",
            "",
            "## 7. 是否真正优于 CSA aggressive",
            "",
        ]
    )
    if best.is_better_than_csa_aggressive:
        lines.append(
            f"在本轮 AW>=8 约束下，选中方案 `{best.variant_name}` 满足论文设定的主要标准：`MAE={best.global_avg_mae:.3f} < {csa['avg_mae']:.3f}`、`PSNR={best.global_avg_psnr:.2f} >= {csa['avg_psnr']:.2f}`、`SSIM={best.global_avg_ssim:.4f} >= {csa['avg_ssim']:.4f}`，同时 `MAE win cases = {best.win_cases_by_mae}`、`benchmark wins = {best.benchmark_win_count}`。"
        )
    else:
        lines.append(
            f"在本轮 AW>=8 约束下，所有 fully evaluated 的硬件友好 SETA 变体都没有同时完全满足“全局 MAE、PSNR、SSIM 都优于 CSA aggressive 且 case/benchmark 胜率达标”的强条件。当前最接近的候选是 `{best.variant_name}`，它的全局指标为 `MAE={best.global_avg_mae:.3f}`、`PSNR={best.global_avg_psnr:.2f}`、`SSIM={best.global_avg_ssim:.4f}`。"
        )
        lines.append("")
        lines.append("最接近满足条件的 Top-5 方案如下：")
        for row in top5:
            lines.append(
                f"- `{row.variant_name}`：MAE={row.global_avg_mae:.3f}，PSNR={row.global_avg_psnr:.2f}，SSIM={row.global_avg_ssim:.4f}，case wins={row.win_cases_by_mae}，benchmark wins={row.benchmark_win_count}。"
            )

    lines.extend(
        [
            "",
            "## 8. 如果没有全面优于 CSA aggressive，原因与下一步策略",
            "",
            "若单路 SETA 在 `AW>=8` 约束下仍难以全面超过 `CSA aggressive`，通常问题会集中在 `sharpening / laplacian / sobel` 这类 signed accumulation 更敏感的 workload 上。它们同时需要大量正负项累加、边缘增强和后续裁剪，低位 OR/XOR 近似很容易造成偏差放大。",
            "这说明单路近似加法器很难对所有 workload 同时最优，也进一步支持本文 ATMR 和 workload-aware CSR 切换的必要性：对于对图像质量更敏感的卷积，可通过 `ATMR` 投票抑制离群误差；对于平滑类 workload，则可在 `CSR` 中选更激进的单路近似模式。",
            "",
            "## 9. 论文建议表述",
            "",
            "- 不要写“SETA 天然优于 CSA aggressive”。",
            "- 应写成“在保持近似区宽度不低于 8 位的约束下，通过低位生成逻辑、触发后填充策略和小常数补偿的联合调整，SETA 的图像质量指标得到改善”。",
            "- 如果本轮最佳方案满足条件，可写“优化 SETA 在当前 synthetic 图像 benchmark 上取得了优于 CSA aggressive 的综合指标”。",
            "- 如果没有完全满足，可写“单路 SETA 在 AW>=8 约束下难以全面超过 CSA aggressive，进一步说明了 ATMR 投票结构和 workload-aware CSR 选择的必要性”。",
        ]
    )
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Search AW>=8 workload-aware SETA variants.")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument("--synthetic-sizes", default="16,32,64")
    args = parser.parse_args()

    ensure_dirs()
    load_existing_baseline()
    synthetic_sizes = tuple(int(item) for item in args.synthetic_sizes.split(",") if item)
    dataset_max_dim = None if args.dataset_max_dim == 0 else args.dataset_max_dim
    prepare_context(synthetic_sizes, ROOT_DIR / "datasets", dataset_max_dim)

    print("Stage 1/4: full-evaluating AW=8 base variants", flush=True)
    aw8_base_variants = build_aw8_full_variants()
    aw8_case_rows, aw8_benchmark_rows, aw8_global_rows = evaluate_variants(aw8_base_variants, args.workers)

    print("Stage 2/4: proxy-evaluating AW=9..12 wider variants", flush=True)
    wider_proxy_variants = build_wider_proxy_variants()
    _, _, wider_proxy_rows = evaluate_variants(
        wider_proxy_variants,
        args.workers,
        benchmark_filter=set(PROXY_BENCHMARKS),
        image_filter=set(PIXEL_CASES),
    )

    selected_wider_names = set(select_wider_variants_from_proxy(wider_proxy_rows))
    wider_full_variants = [spec for spec in wider_proxy_variants if spec.variant_name in selected_wider_names]
    print(f"Stage 3/4: full-evaluating {len(wider_full_variants)} selected wider variants", flush=True)
    wider_case_rows, wider_benchmark_rows, wider_global_rows = evaluate_variants(wider_full_variants, args.workers)

    base_case_rows = aw8_case_rows + wider_case_rows
    base_benchmark_rows = aw8_benchmark_rows + wider_benchmark_rows
    base_global_rows = aw8_global_rows + wider_global_rows

    print("Stage 4/4: bias-compensation refinement on promising variants", flush=True)
    compensation_variants = build_compensation_variants(base_global_rows)
    comp_case_rows: list[CaseMetric] = []
    comp_benchmark_rows: list[BenchmarkSummary] = []
    comp_global_rows: list[GlobalSummary] = []
    if compensation_variants:
        comp_case_rows, comp_benchmark_rows, comp_global_rows = evaluate_variants(compensation_variants, args.workers)

    all_case_rows = base_case_rows + comp_case_rows
    all_benchmark_rows = base_benchmark_rows + comp_benchmark_rows
    all_global_rows = base_global_rows + comp_global_rows

    write_detail_csv(all_case_rows)
    write_benchmark_csv(all_benchmark_rows)
    write_global_csv(all_global_rows)
    generate_global_chart(all_global_rows, "mae", "AW>=8 Global MAE Compare", GLOBAL_MAE_PNG)
    generate_global_chart(all_global_rows, "psnr", "AW>=8 Global PSNR Compare", GLOBAL_PSNR_PNG)
    generate_global_chart(all_global_rows, "ssim", "AW>=8 Global SSIM Compare", GLOBAL_SSIM_PNG)
    generate_aw8_candidate_mae_chart(all_global_rows)
    best = select_best_candidate(all_global_rows)
    generate_benchmark_compare_chart(all_benchmark_rows, best.variant_name, "mae", BEST_BENCHMARK_MAE_PNG, "Best AW>=8 vs CSA by Benchmark MAE")
    generate_benchmark_compare_chart(all_benchmark_rows, best.variant_name, "psnr", BEST_BENCHMARK_PSNR_PNG, "Best AW>=8 vs CSA by Benchmark PSNR")
    generate_heatmap(all_global_rows)
    generate_error_distribution_chart(
        VariantSpec(
            approx_width=best.approx_width,
            trigger_bit=best.trigger_bit,
            fill_mode=fill_mode_from_label(best.fill_strategy),
            low_mode=low_mode_from_label(best.low_mode),
            xor_width=best.xor_width,
            compensation=best.compensation,
            user_label=best.variant_name,
        )
    )
    build_best_json(all_global_rows, all_benchmark_rows, len(wider_proxy_variants), len(base_global_rows), len(comp_global_rows))
    write_report(all_global_rows, all_benchmark_rows, len(wider_proxy_variants), len(base_global_rows), len(comp_global_rows))
    print(f"Selected variant: {best.variant_name}", flush=True)
    print(f"  MAE={best.global_avg_mae:.3f} PSNR={best.global_avg_psnr:.2f} SSIM={best.global_avg_ssim:.4f}", flush=True)


if __name__ == "__main__":
    main()
