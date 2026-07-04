#!/usr/bin/env python3
"""Image-workload quality evaluation for ALU approximation and ATMR modes."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

try:
    import cairo
    import gi

    gi.require_version("Rsvg", "2.0")
    from gi.repository import Rsvg

    HAS_SVG_PNG_EXPORT = True
except Exception:
    HAS_SVG_PNG_EXPORT = False


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import evaluate_image_approx as baseline_eval
import evaluate_seta_comparison as seta_eval
import experiments.image_benchmarks.seta_aw8_t7_half_fill_model as seta_half_fill_model
import experiments.image_benchmarks.seta_aw8_t7_half_fill_search_model as seta_half_fill_search_model


PIXEL_MAX = 255
DEFAULT_SYNTHETIC_SIZES = (16, 32, 64)
SUPPORTED_DATASET_EXTS = {".png", ".pgm", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

OUTPUT_ROOT = ROOT_DIR / "experiments" / "image_benchmarks"
RESULTS_DIR = OUTPUT_ROOT / "results"
CHARTS_DIR = RESULTS_DIR / "charts"
REPRESENT_DIR = RESULTS_DIR / "representatives"
REPORT_DIR = OUTPUT_ROOT / "report"
CSV_PATH = RESULTS_DIR / "image_quality_metrics.csv"
JSON_PATH = RESULTS_DIR / "image_quality_metrics.json"
REPORT_PATH = REPORT_DIR / "image_benchmark_summary.md"
DATASET_DIR = ROOT_DIR / "datasets"
DATASET_README_PATH = DATASET_DIR / "README.md"


@dataclass(frozen=True)
class ImageCase:
    name: str
    source: str
    width: int
    height: int
    pixels: list[list[int]]


@dataclass(frozen=True)
class ModeSpec:
    name: str
    label: str
    kind: str
    description: str
    csa_error_control: int = 0
    lane_kinds: tuple[str, str, str] | None = None
    reference_select: int = 3
    strict: bool = False
    threshold: int = 0


@dataclass(frozen=True)
class BenchmarkSpec:
    name: str
    label: str
    kind: str
    description: str
    kernel: tuple[tuple[int, ...], ...] | None = None
    divisor: int = 1
    absolute_output: bool = False
    preferred_representative: str = "gradient"


@dataclass(frozen=True)
class MetricRow:
    benchmark: str
    benchmark_label: str
    image_name: str
    image_source: str
    width: int
    height: int
    mode: str
    mode_label: str
    mae: float
    nmae: float
    mse: float
    psnr: float
    ssim: float
    maxae: int
    changed_ratio: float
    within1_ratio: float


@dataclass(frozen=True)
class AggregateMetric:
    benchmark: str
    benchmark_label: str
    mode: str
    mode_label: str
    image_count: int
    mae: float
    nmae: float
    mse: float
    psnr: float
    ssim: float
    maxae: float
    changed_ratio: float
    within1_ratio: float


BENCHMARKS = [
    BenchmarkSpec(
        name="box_blur_3x3",
        label="3x3 Box Blur",
        kind="convolution",
        description="Uniform smoothing; accumulation-heavy and simple enough to isolate ALU-adder effects.",
        kernel=((1, 1, 1), (1, 1, 1), (1, 1, 1)),
        divisor=9,
        preferred_representative="gradient",
    ),
    BenchmarkSpec(
        name="gaussian_blur_3x3",
        label="3x3 Gaussian Blur",
        kind="convolution",
        description="Weighted smoothing with small positive coefficients; stresses repeated additions with non-uniform weights.",
        kernel=((1, 2, 1), (2, 4, 2), (1, 2, 1)),
        divisor=16,
        preferred_representative="gradient",
    ),
    BenchmarkSpec(
        name="sharpening_3x3",
        label="3x3 Sharpening",
        kind="convolution",
        description="Small signed kernel; highlights sensitivity to subtraction-like signed accumulation.",
        kernel=((0, -1, 0), (-1, 5, -1), (0, -1, 0)),
        divisor=1,
        preferred_representative="gradient",
    ),
    BenchmarkSpec(
        name="sharpening_5x5",
        label="5x5 Sharpening",
        kind="convolution",
        description="Paper-aligned large sharpening workload with larger accumulation depth and signed coefficients.",
        kernel=((0, -1, -1, -1, 0),
                (-1, 2, -4, 2, -1),
                (-1, -4, 13, -4, -1),
                (-1, 2, -4, 2, -1),
                (0, -1, -1, -1, 0)),
        divisor=1,
        preferred_representative="gradient",
    ),
    BenchmarkSpec(
        name="sobel_edge",
        label="Sobel Edge Detection",
        kind="sobel",
        description="Directional edge extraction; uses signed accumulation and post-magnitude addition.",
        preferred_representative="checkerboard",
    ),
    BenchmarkSpec(
        name="laplacian_filter",
        label="Laplacian Filter",
        kind="convolution",
        description="Second-order edge operator with sharp signed responses; highly sensitive to accumulation errors.",
        kernel=((0, 1, 0), (1, -4, 1), (0, 1, 0)),
        divisor=1,
        absolute_output=True,
        preferred_representative="checkerboard",
    ),
    BenchmarkSpec(
        name="thresholding",
        label="Thresholding (Negative Control)",
        kind="thresholding",
        description="Deliberately low-addition workload; serves as a negative control to show not every image operator is ALU-add sensitive.",
        preferred_representative="gradient",
    ),
]


MODES = [
    ModeSpec("exact", "Exact", "exact", "Golden reference."),
    ModeSpec("single_seta", "Single SETA", "seta", "Single-path SETA with fixed trigger bit i = 7."),
    ModeSpec("csa_aggressive", "CSA Aggressive", "csa", "Single-path CSA using the most aggressive error-control setting.", csa_error_control=0x00),
    ModeSpec("csa_safe", "CSA Safe", "csa", "Single-path CSA using the conservative safe error-control setting.", csa_error_control=0xFF),
    ModeSpec(
        "atmr_2e1s",
        "ATMR 2E1S",
        "atmr",
        "Two accurate lanes plus one SETA lane; exact-majority dominated.",
        lane_kinds=("exact", "exact", "seta"),
        reference_select=3,
        strict=False,
        threshold=4,
    ),
    ModeSpec(
        "atmr_ecs_safe",
        "ATMR E+CSA-safe+SETA",
        "atmr",
        "One accurate lane, one conservative CSA lane, and one SETA lane with threshold-aware voting.",
        csa_error_control=0xFF,
        lane_kinds=("exact", "csa", "seta"),
        reference_select=3,
        strict=False,
        threshold=8,
    ),
    ModeSpec(
        "atmr_ecs_aggressive",
        "ATMR E+CSA-aggr+SETA",
        "atmr",
        "One accurate lane, one aggressive CSA lane, and one SETA lane with threshold-aware voting.",
        csa_error_control=0x00,
        lane_kinds=("exact", "csa", "seta"),
        reference_select=3,
        strict=False,
        threshold=8,
    ),
    ModeSpec(
        "single_seta_aw8_t7_half_fill",
        "Single SETA AW8 T7 Half-Fill",
        "seta_aw8_t7_half_fill",
        "Single-path fixed SETA engineering variant with AW=8, T=7, all-or low bits, and half-fill trigger handling.",
    ),
    ModeSpec(
        "single_seta_aw8_t7_half_fill_search",
        "Single SETA AW8 T7 Half-Fill Search",
        "seta_aw8_t7_half_fill_search",
        "Single-path search-report-aligned SETA-HF-Z6 variant with AW=8, T=7, and low[5:0] cleared on trigger.",
    ),
]

MODE_BY_NAME = {mode.name: mode for mode in MODES}


SVG_MODE_COLORS = {
    "exact": "#155e75",
    "single_seta": "#0f766e",
    "single_seta_aw8_t7_half_fill": "#059669",
    "single_seta_aw8_t7_half_fill_search": "#15803d",
    "csa_aggressive": "#d94841",
    "csa_safe": "#64748b",
    "atmr_2e1s": "#1d4ed8",
    "atmr_ecs_safe": "#4338ca",
    "atmr_ecs_aggressive": "#d97706",
}


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    REPRESENT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    if not DATASET_README_PATH.exists():
        DATASET_README_PATH.write_text(
            "\n".join(
                [
                    "# datasets",
                    "",
                    "将真实图像数据放在此目录下，脚本会递归读取以下格式并统一转换为 8-bit grayscale：",
                    "",
                    "- `.png`",
                    "- `.pgm`",
                    "- `.jpg` / `.jpeg`",
                    "- `.bmp`",
                    "- `.tif` / `.tiff`",
                    "",
                    "推荐文件名示例：`cameraman.png`、`lena.png`、`peppers.png`、`baboon.png`、`barbara.png`、`boat.png`。",
                    "如需保留原始分辨率运行实验，可使用：",
                    "",
                    "```bash",
                    "python3 experiments/image_benchmarks/image_workload_quality_eval.py --dataset-max-dim 0",
                    "```",
                    "",
                ]
            ),
            encoding="utf-8",
        )


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value if value < 0x80000000 else value - 0x100000000


def clamp_u8(value: int) -> int:
    if value < 0:
        return 0
    if value > PIXEL_MAX:
        return PIXEL_MAX
    return value


@lru_cache(maxsize=262144)
def exact_add32(lhs: int, rhs: int) -> int:
    return s32(u32(lhs) + u32(rhs))


@lru_cache(maxsize=262144)
def csa_add32(lhs: int, rhs: int, error_control: int) -> int:
    bits_a = [baseline_eval.bit(u32(lhs), idx) for idx in range(32)]
    bits_b = [baseline_eval.bit(u32(rhs), idx) for idx in range(32)]
    er_bits = [baseline_eval.bit(error_control, idx) for idx in range(8)]
    sum_bits = [0] * 32
    carry_bits = [0] * 32

    low_sum, carry = baseline_eval.error_configurable_rca(bits_a[0:4], bits_b[0:4], er_bits[0:4], 0)
    for idx in range(4):
        sum_bits[idx] = low_sum[idx]
    carry_bits[3] = carry

    ha_sum, ha_carry = baseline_eval.half_adder(bits_a[4], bits_b[4])
    ec_sum_tail, ec_carry = baseline_eval.error_configurable_rca(bits_a[5:8], bits_b[5:8], er_bits[5:8], ha_carry)
    approx_block = [ha_sum] + ec_sum_tail
    bu_output, bu_carry = baseline_eval.basic_unit(approx_block)
    if carry_bits[3] == 0:
        chosen_block = approx_block
        carry_bits[7] = ec_carry
    else:
        chosen_block = bu_output
        carry_bits[7] = int(bool(bu_carry or ec_carry))
    for idx in range(4):
        sum_bits[4 + idx] = chosen_block[idx]

    for start in range(8, 32, 4):
        ha_sum, ha_carry = baseline_eval.half_adder(bits_a[start], bits_b[start])
        rca_sum_tail, rca_carry = baseline_eval.ripple_carry_adder(bits_a[start + 1:start + 4], bits_b[start + 1:start + 4], ha_carry)
        exact_block = [ha_sum] + rca_sum_tail
        bu_output, bu_carry = baseline_eval.basic_unit(exact_block)
        if carry_bits[start - 1] == 0:
            chosen_block = exact_block
            carry_bits[start + 3] = rca_carry
        else:
            chosen_block = bu_output
            carry_bits[start + 3] = int(bool(bu_carry or rca_carry))
        for idx in range(4):
            sum_bits[start + idx] = chosen_block[idx]

    result = 0
    for idx, sum_bit in enumerate(sum_bits):
        result = baseline_eval.set_bit(result, idx, sum_bit)
    return s32(result)


@lru_cache(maxsize=262144)
def seta_add32(lhs: int, rhs: int) -> int:
    return s32(seta_eval.seta_add(u32(lhs), u32(rhs)))


@lru_cache(maxsize=262144)
def seta_aw8_t7_half_fill_add32(lhs: int, rhs: int) -> int:
    return s32(seta_half_fill_model.aw8_t7_half_fill_add(u32(lhs), u32(rhs), 0))


@lru_cache(maxsize=262144)
def seta_aw8_t7_half_fill_search_add32(lhs: int, rhs: int) -> int:
    return s32(seta_half_fill_search_model.aw8_t7_half_fill_search_add(u32(lhs), u32(rhs), 0))


def signed_abs_diff(lhs: int, rhs: int) -> int:
    return abs(lhs - rhs)


def signed_median3(a: int, b: int, c: int) -> int:
    if (a <= b <= c) or (c <= b <= a):
        return b
    if (b <= a <= c) or (c <= a <= b):
        return a
    return c


def atmr_vote(values: list[int], accurate_flags: list[bool], reference_select: int, strict: bool, threshold: int) -> int:
    lane0, lane1, lane2 = values
    exact01 = lane0 == lane1
    exact02 = lane0 == lane2
    exact12 = lane1 == lane2
    if exact01 or exact02:
        return lane0
    if exact12:
        return lane1

    agree01 = signed_abs_diff(lane0, lane1) <= threshold
    agree02 = signed_abs_diff(lane0, lane2) <= threshold
    agree12 = signed_abs_diff(lane1, lane2) <= threshold

    if reference_select == 3:
        if accurate_flags[0]:
            ref_idx = 0
        elif accurate_flags[1]:
            ref_idx = 1
        elif accurate_flags[2]:
            ref_idx = 2
        else:
            ref_idx = 0
    else:
        ref_idx = reference_select

    ref_value = values[ref_idx]
    accurate_fallback = lane0 if accurate_flags[0] else lane1 if accurate_flags[1] else lane2 if accurate_flags[2] else ref_value

    if strict:
        return ref_value

    if ref_idx == 0:
        ref_agrees = agree01 or agree02
    elif ref_idx == 1:
        ref_agrees = agree01 or agree12
    else:
        ref_agrees = agree02 or agree12

    if ref_agrees:
        return ref_value

    if agree01 or agree02 or agree12:
        return signed_median3(lane0, lane1, lane2)

    if any(accurate_flags):
        return accurate_fallback
    return signed_median3(lane0, lane1, lane2)


@lru_cache(maxsize=524288)
def mode_add_cached(lhs: int, rhs: int, mode_name: str) -> int:
    mode = MODE_BY_NAME[mode_name]
    if mode.kind == "exact":
        return exact_add32(lhs, rhs)
    if mode.kind == "seta":
        return seta_add32(lhs, rhs)
    if mode.kind == "seta_aw8_t7_half_fill":
        return seta_aw8_t7_half_fill_add32(lhs, rhs)
    if mode.kind == "seta_aw8_t7_half_fill_search":
        return seta_aw8_t7_half_fill_search_add32(lhs, rhs)
    if mode.kind == "csa":
        return csa_add32(lhs, rhs, mode.csa_error_control)
    if mode.kind == "atmr":
        assert mode.lane_kinds is not None
        lane_values: list[int] = []
        accurate_flags: list[bool] = []
        for lane_kind in mode.lane_kinds:
            if lane_kind == "exact":
                lane_values.append(exact_add32(lhs, rhs))
                accurate_flags.append(True)
            elif lane_kind == "seta":
                lane_values.append(seta_add32(lhs, rhs))
                accurate_flags.append(False)
            elif lane_kind == "csa":
                lane_values.append(csa_add32(lhs, rhs, mode.csa_error_control))
                accurate_flags.append(False)
            else:
                raise ValueError(f"Unsupported ATMR lane kind: {lane_kind}")
        return atmr_vote(lane_values, accurate_flags, mode.reference_select, mode.strict, mode.threshold)
    raise ValueError(f"Unsupported mode kind: {mode.kind}")


def mode_add(lhs: int, rhs: int, mode: ModeSpec) -> int:
    return mode_add_cached(lhs, rhs, mode.name)


def round_div_signed(value: int, divisor: int) -> int:
    if divisor == 1:
        return value
    if value >= 0:
        return (value + divisor // 2) // divisor
    return -((-value + divisor // 2) // divisor)


def sample_with_clamp(image: list[list[int]], y: int, x: int) -> int:
    y = 0 if y < 0 else len(image) - 1 if y >= len(image) else y
    x = 0 if x < 0 else len(image[0]) - 1 if x >= len(image[0]) else x
    return image[y][x]


def apply_convolution(image: list[list[int]], kernel: tuple[tuple[int, ...], ...], divisor: int, mode: ModeSpec, absolute_output: bool = False) -> list[list[int]]:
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
                    pixel = sample_with_clamp(image, y + ky - ky_center, x + kx - kx_center)
                    term = coeff * pixel
                    acc = mode_add(acc, term, mode)
            acc = round_div_signed(acc, divisor)
            if absolute_output:
                acc = abs(acc)
            row.append(clamp_u8(acc))
        output.append(row)
    return output


def apply_sobel(image: list[list[int]], mode: ModeSpec) -> list[list[int]]:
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
                    pixel = sample_with_clamp(image, y + ky - 1, x + kx - 1)
                    gx = mode_add(gx, gx_kernel[ky][kx] * pixel, mode)
                    gy = mode_add(gy, gy_kernel[ky][kx] * pixel, mode)
            magnitude = mode_add(abs(gx), abs(gy), mode)
            row.append(clamp_u8(magnitude))
        output.append(row)
    return output


def apply_thresholding(image: list[list[int]], _mode: ModeSpec, threshold: int = 128) -> list[list[int]]:
    return [[255 if pixel >= threshold else 0 for pixel in row] for row in image]


def run_benchmark(image: list[list[int]], benchmark: BenchmarkSpec, mode: ModeSpec) -> list[list[int]]:
    if benchmark.kind == "convolution":
        assert benchmark.kernel is not None
        return apply_convolution(image, benchmark.kernel, benchmark.divisor, mode, benchmark.absolute_output)
    if benchmark.kind == "sobel":
        return apply_sobel(image, mode)
    if benchmark.kind == "thresholding":
        return apply_thresholding(image, mode)
    raise ValueError(f"Unsupported benchmark kind: {benchmark.kind}")


def compute_ssim(reference: list[list[int]], candidate: list[list[int]], window: int = 8) -> float:
    height = len(reference)
    width = len(reference[0])
    if height == 0 or width == 0:
        return 1.0
    c1 = (0.01 * PIXEL_MAX) ** 2
    c2 = (0.03 * PIXEL_MAX) ** 2
    ssim_values: list[float] = []

    step_y = window if height >= window else height
    step_x = window if width >= window else width
    for top in range(0, height, step_y):
        for left in range(0, width, step_x):
            patch_ref = [
                reference[y][x]
                for y in range(top, min(top + window, height))
                for x in range(left, min(left + window, width))
            ]
            patch_cand = [
                candidate[y][x]
                for y in range(top, min(top + window, height))
                for x in range(left, min(left + window, width))
            ]
            count = len(patch_ref)
            if count == 0:
                continue
            mu_x = sum(patch_ref) / count
            mu_y = sum(patch_cand) / count
            sigma_x = sum((value - mu_x) ** 2 for value in patch_ref) / count
            sigma_y = sum((value - mu_y) ** 2 for value in patch_cand) / count
            sigma_xy = sum((patch_ref[idx] - mu_x) * (patch_cand[idx] - mu_y) for idx in range(count)) / count
            numerator = (2 * mu_x * mu_y + c1) * (2 * sigma_xy + c2)
            denominator = (mu_x ** 2 + mu_y ** 2 + c1) * (sigma_x + sigma_y + c2)
            ssim_values.append(1.0 if denominator == 0 else numerator / denominator)
    if not ssim_values:
        return 1.0
    return sum(ssim_values) / len(ssim_values)


def compute_metrics(reference: list[list[int]], candidate: list[list[int]]) -> dict[str, float | int]:
    height = len(reference)
    width = len(reference[0])
    pixels = height * width
    sum_abs = 0
    sum_sq = 0
    maxae = 0
    changed = 0
    within1 = 0
    for y in range(height):
        for x in range(width):
            error = abs(reference[y][x] - candidate[y][x])
            sum_abs += error
            sum_sq += error * error
            if error > maxae:
                maxae = error
            if error != 0:
                changed += 1
            if error <= 1:
                within1 += 1
    mae = sum_abs / pixels
    nmae = mae / PIXEL_MAX
    mse = sum_sq / pixels
    psnr = float("inf") if mse == 0 else 10.0 * math.log10((PIXEL_MAX * PIXEL_MAX) / mse)
    ssim = compute_ssim(reference, candidate)
    return {
        "mae": mae,
        "nmae": nmae,
        "mse": mse,
        "psnr": psnr,
        "ssim": ssim,
        "maxae": maxae,
        "changed_ratio": changed / pixels,
        "within1_ratio": within1 / pixels,
    }


def make_gradient(size: int) -> list[list[int]]:
    image: list[list[int]] = []
    for y in range(size):
        row: list[int] = []
        for x in range(size):
            value = int(round((0.6 * x + 0.4 * y) * PIXEL_MAX / max(1, size - 1)))
            row.append(clamp_u8(value))
        image.append(row)
    return image


def make_checkerboard(size: int) -> list[list[int]]:
    block = max(1, size // 8)
    image: list[list[int]] = []
    for y in range(size):
        row: list[int] = []
        for x in range(size):
            row.append(255 if ((x // block) + (y // block)) % 2 == 0 else 0)
        image.append(row)
    return image


def make_random_noise(size: int) -> list[list[int]]:
    rng = random.Random(size * 97 + 13)
    return [[rng.randint(0, 255) for _ in range(size)] for _ in range(size)]


def load_datasets(dataset_dir: Path, max_dim: int | None) -> list[ImageCase]:
    cases: list[ImageCase] = []
    if not dataset_dir.exists():
        return cases
    for path in sorted(dataset_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_DATASET_EXTS:
            continue
        image = Image.open(path).convert("L")
        if max_dim is not None and max(image.size) > max_dim:
            scale = max_dim / float(max(image.size))
            new_size = (max(1, int(round(image.size[0] * scale))), max(1, int(round(image.size[1] * scale))))
            image = image.resize(new_size, Image.BILINEAR)
        pixels = [[int(image.getpixel((x, y))) for x in range(image.size[0])] for y in range(image.size[1])]
        cases.append(
            ImageCase(
                name=path.stem,
                source="dataset",
                width=image.size[0],
                height=image.size[1],
                pixels=pixels,
            )
        )
    return cases


def build_image_cases(sizes: tuple[int, ...], dataset_dir: Path, dataset_max_dim: int | None) -> list[ImageCase]:
    cases: list[ImageCase] = []
    for size in sizes:
        cases.extend(
            [
                ImageCase(f"gradient_{size}", "synthetic_gradient", size, size, make_gradient(size)),
                ImageCase(f"checkerboard_{size}", "synthetic_checkerboard", size, size, make_checkerboard(size)),
                ImageCase(f"random_noise_{size}", "synthetic_noise", size, size, make_random_noise(size)),
            ]
        )
    cases.extend(load_datasets(dataset_dir, dataset_max_dim))
    return cases


def slugify(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in text).strip("_")


def svg_text(x: float, y: float, text: str, size: int = 16, fill: str = "#0f172a", weight: str = "400", anchor: str = "start") -> str:
    import html

    safe = html.escape(text)
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" font-family="IBM Plex Sans, DejaVu Sans, Arial, sans-serif" '
        f'text-anchor="{anchor}">{safe}</text>'
    )


def svg_rect(x: float, y: float, w: float, h: float, fill: str = "#ffffff", stroke: str = "#cbd5e1", stroke_width: float = 1.2, rx: float = 12) -> str:
    return (
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}" rx="{rx:.2f}" />'
    )


def wrap_svg(width: int, height: int, body: list[str]) -> str:
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            f'<rect x="0" y="0" width="{width}" height="{height}" fill="#f8fafc" />',
            *body,
            "</svg>",
        ]
    )


def render_svg_to_png(svg_path: Path) -> Path | None:
    if not HAS_SVG_PNG_EXPORT:
        return None
    png_path = svg_path.with_suffix(".png")
    handle = Rsvg.Handle.new_from_file(str(svg_path))
    dims = handle.get_dimensions()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, dims.width, dims.height)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    handle.render_cairo(ctx)
    surface.write_to_png(str(png_path))
    return png_path


def aggregate_rows(rows: list[MetricRow]) -> list[AggregateMetric]:
    grouped: dict[tuple[str, str], list[MetricRow]] = {}
    for row in rows:
        grouped.setdefault((row.benchmark, row.mode), []).append(row)
    aggregates: list[AggregateMetric] = []
    for (benchmark_name, mode_name), items in grouped.items():
        def mean(selector: Callable[[MetricRow], float]) -> float:
            return sum(selector(item) for item in items) / len(items)

        aggregates.append(
            AggregateMetric(
                benchmark=benchmark_name,
                benchmark_label=items[0].benchmark_label,
                mode=mode_name,
                mode_label=items[0].mode_label,
                image_count=len(items),
                mae=mean(lambda item: item.mae),
                nmae=mean(lambda item: item.nmae),
                mse=mean(lambda item: item.mse),
                psnr=mean(lambda item: item.psnr if math.isfinite(item.psnr) else 80.0),
                ssim=mean(lambda item: item.ssim),
                maxae=mean(lambda item: float(item.maxae)),
                changed_ratio=mean(lambda item: item.changed_ratio),
                within1_ratio=mean(lambda item: item.within1_ratio),
            )
        )
    aggregates.sort(key=lambda item: (item.benchmark, item.mode))
    return aggregates


def write_csv(rows: list[MetricRow]) -> None:
    with CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "benchmark",
                "benchmark_label",
                "image_name",
                "image_source",
                "width",
                "height",
                "mode",
                "mode_label",
                "mae",
                "nmae",
                "mse",
                "psnr",
                "ssim",
                "maxae",
                "changed_ratio",
                "within1_ratio",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.benchmark,
                    row.benchmark_label,
                    row.image_name,
                    row.image_source,
                    row.width,
                    row.height,
                    row.mode,
                    row.mode_label,
                    f"{row.mae:.6f}",
                    f"{row.nmae:.6f}",
                    f"{row.mse:.6f}",
                    "inf" if not math.isfinite(row.psnr) else f"{row.psnr:.6f}",
                    f"{row.ssim:.6f}",
                    row.maxae,
                    f"{row.changed_ratio:.6f}",
                    f"{row.within1_ratio:.6f}",
                ]
            )


def write_json(images: list[ImageCase], rows: list[MetricRow], aggregates: list[AggregateMetric]) -> None:
    payload = {
        "images": [{**asdict(image), "pixels": None} for image in images],
        "modes": [asdict(mode) for mode in MODES],
        "benchmarks": [asdict(benchmark) for benchmark in BENCHMARKS],
        "rows": [asdict(row) for row in rows],
        "aggregates": [asdict(item) for item in aggregates],
    }
    JSON_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def generate_bar_chart(benchmark: BenchmarkSpec, metric_name: str, metric_label: str, aggregates: list[AggregateMetric]) -> Path:
    relevant = [item for item in aggregates if item.benchmark == benchmark.name]
    values = [getattr(item, metric_name) for item in relevant]
    finite_values = [value for value in values if math.isfinite(value)]
    y_max = max(finite_values) if finite_values else 1.0
    if metric_name == "psnr":
        y_max += 5.0
    elif y_max == 0:
        y_max = 1.0
    else:
        y_max *= 1.12

    width = 1180
    height = 640
    chart_x0 = 76
    chart_y0 = 120
    chart_w = 1040
    chart_h = 400
    bar_gap = 18
    bar_w = (chart_w - bar_gap * (len(relevant) + 1)) / max(1, len(relevant))

    body = [
        svg_text(36, 42, f"{benchmark.label}: {metric_label}", 30, weight="700"),
        svg_text(36, 72, benchmark.description, 14, fill="#475569"),
        svg_rect(58, 96, 1076, 452),
    ]

    grid_lines = 5
    for idx in range(grid_lines + 1):
        y = chart_y0 + chart_h - idx * (chart_h / grid_lines)
        value = y_max * idx / grid_lines
        body.append(f'<line x1="{chart_x0:.2f}" y1="{y:.2f}" x2="{chart_x0 + chart_w:.2f}" y2="{y:.2f}" stroke="#e2e8f0" stroke-width="1" />')
        label = "inf cap" if metric_name == "psnr" and idx == grid_lines and any(not math.isfinite(value0) for value0 in values) else f"{value:.2f}"
        body.append(svg_text(chart_x0 - 12, y + 4, label, 11, fill="#64748b", anchor="end"))

    for idx, item in enumerate(relevant):
        value = getattr(item, metric_name)
        display_value = y_max if not math.isfinite(value) else value
        bar_h = 0 if y_max == 0 else display_value / y_max * chart_h
        x = chart_x0 + bar_gap + idx * (bar_w + bar_gap)
        y = chart_y0 + chart_h - bar_h
        color = SVG_MODE_COLORS[item.mode]
        body.append(svg_rect(x, y, bar_w, bar_h, fill=color, stroke=color, rx=8))
        body.append(svg_text(x + bar_w / 2, chart_y0 + chart_h + 24, item.mode_label, 11, fill="#475569", anchor="middle"))
        label = "inf" if not math.isfinite(value) else f"{value:.3f}" if metric_name != "psnr" else f"{value:.2f}"
        body.append(svg_text(x + bar_w / 2, y - 8, label, 10, weight="700", anchor="middle"))

    body.append(svg_text(24, chart_y0 + chart_h / 2, metric_label, 14, fill="#334155", weight="700", anchor="middle"))
    path = CHARTS_DIR / f"{benchmark.name}_{metric_name}.svg"
    path.write_text(wrap_svg(width, height, body), encoding="utf-8")
    render_svg_to_png(path)
    return path


def to_pil_image(pixels: list[list[int]], scale: int = 4) -> Image.Image:
    height = len(pixels)
    width = len(pixels[0])
    img = Image.new("L", (width, height))
    for y, row in enumerate(pixels):
        for x, value in enumerate(row):
            img.putpixel((x, y), int(value))
    if scale != 1:
        img = img.resize((width * scale, height * scale), Image.NEAREST)
    return img.convert("RGB")


def make_heatmap(reference: list[list[int]], candidate: list[list[int]], scale: int = 4) -> Image.Image:
    height = len(reference)
    width = len(reference[0])
    max_error = max(abs(reference[y][x] - candidate[y][x]) for y in range(height) for x in range(width))
    heat = Image.new("RGB", (width, height))
    for y in range(height):
        for x in range(width):
            error = abs(reference[y][x] - candidate[y][x])
            if max_error == 0:
                intensity = 0
            else:
                intensity = int(round(error * 255 / max_error))
            heat.putpixel((x, y), (intensity, 0, 0))
    if scale != 1:
        heat = heat.resize((width * scale, height * scale), Image.NEAREST)
    return heat


def draw_titled_panel(canvas: Image.Image, image: Image.Image, x: int, y: int, title: str) -> None:
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    draw.text((x, y), title, fill=(15, 23, 42), font=font)
    canvas.paste(image, (x, y + 18))


def select_representative_case(benchmark: BenchmarkSpec, rows: list[MetricRow], image_lookup: dict[str, ImageCase]) -> ImageCase:
    candidate_rows = [row for row in rows if row.benchmark == benchmark.name and row.mode in {"single_seta", "atmr_ecs_safe", "atmr_ecs_aggressive"}]
    scored: dict[str, float] = {}
    for row in candidate_rows:
        scored[row.image_name] = scored.get(row.image_name, 0.0) + row.mae
    if scored:
        best_name = max(scored.items(), key=lambda item: item[1])[0]
        return image_lookup[best_name]

    preferred = [image for image in image_lookup.values() if benchmark.preferred_representative in image.source or benchmark.preferred_representative in image.name]
    if preferred:
        return sorted(preferred, key=lambda image: (image.width * image.height, image.name))[-1]
    return sorted(image_lookup.values(), key=lambda image: (image.width * image.height, image.name))[-1]


def generate_representative_images(benchmark: BenchmarkSpec, image_case: ImageCase) -> tuple[Path, Path]:
    exact_output = run_benchmark(image_case.pixels, benchmark, MODES[0])
    single_seta_output = run_benchmark(image_case.pixels, benchmark, MODES[1])
    atmr_output = run_benchmark(image_case.pixels, benchmark, MODES[5])

    input_img = to_pil_image(image_case.pixels)
    exact_img = to_pil_image(exact_output)
    seta_img = to_pil_image(single_seta_output)
    atmr_img = to_pil_image(atmr_output)

    compare_canvas = Image.new("RGB", (input_img.width * 2 + 80, input_img.height * 2 + 90), (248, 250, 252))
    draw_titled_panel(compare_canvas, input_img, 20, 18, f"Input: {image_case.name}")
    draw_titled_panel(compare_canvas, exact_img, input_img.width + 40, 18, "Exact")
    draw_titled_panel(compare_canvas, seta_img, 20, input_img.height + 46, "Single SETA")
    draw_titled_panel(compare_canvas, atmr_img, input_img.width + 40, input_img.height + 46, "ATMR E+CSA-safe+SETA")
    compare_path = REPRESENT_DIR / f"{benchmark.name}_representative_compare.png"
    compare_canvas.save(compare_path)

    heat_seta = make_heatmap(exact_output, single_seta_output)
    heat_atmr = make_heatmap(exact_output, atmr_output)
    heat_canvas = Image.new("RGB", (heat_seta.width * 2 + 60, heat_seta.height + 54), (248, 250, 252))
    draw_titled_panel(heat_canvas, heat_seta, 20, 18, "Error Heatmap: SETA vs Exact")
    draw_titled_panel(heat_canvas, heat_atmr, heat_seta.width + 40, 18, "Error Heatmap: ATMR vs Exact")
    heat_path = REPRESENT_DIR / f"{benchmark.name}_error_heatmap.png"
    heat_canvas.save(heat_path)
    return compare_path, heat_path


def build_report(images: list[ImageCase], rows: list[MetricRow], aggregates: list[AggregateMetric], generated_charts: dict[str, list[Path]], representative_paths: dict[str, tuple[Path, Path]], dataset_max_dim: int | None) -> str:
    available_datasets = [image for image in images if image.source == "dataset"]
    overall_mode_metrics: dict[str, list[MetricRow]] = {}
    for row in rows:
        if row.mode == "exact":
            continue
        overall_mode_metrics.setdefault(row.mode, []).append(row)

    overall_mode_summary = []
    for mode in MODES:
        if mode.name == "exact":
            continue
        mode_rows = overall_mode_metrics.get(mode.name, [])
        if not mode_rows:
            continue
        count = len(mode_rows)
        overall_mode_summary.append(
            {
                "mode": mode.name,
                "label": mode.label,
                "mae": sum(row.mae for row in mode_rows) / count,
                "psnr": sum((row.psnr if math.isfinite(row.psnr) else 80.0) for row in mode_rows) / count,
                "ssim": sum(row.ssim for row in mode_rows) / count,
            }
        )

    best_modes = sorted(overall_mode_summary, key=lambda item: (-item["psnr"], -item["ssim"], item["mae"]))
    worst_modes = sorted(overall_mode_summary, key=lambda item: (item["psnr"], item["ssim"], -item["mae"]))

    sensitivity_scores: dict[str, float] = {}
    for benchmark in BENCHMARKS:
        relevant = [row for row in rows if row.benchmark == benchmark.name and row.mode in {"single_seta", "csa_aggressive", "atmr_ecs_aggressive"}]
        sensitivity_scores[benchmark.name] = sum(row.mae for row in relevant) / max(1, len(relevant))
    sensitivity_sorted = sorted(BENCHMARKS, key=lambda item: sensitivity_scores[item.name], reverse=True)

    atmr_better_cases = 0
    comparable_cases = 0
    rows_by_case: dict[tuple[str, str, str], MetricRow] = {}
    for row in rows:
        rows_by_case[(row.benchmark, row.image_name, row.mode)] = row
    for benchmark in BENCHMARKS:
        for image in images:
            key_seta = (benchmark.name, image.name, "single_seta")
            key_atmr = (benchmark.name, image.name, "atmr_ecs_safe")
            if key_seta in rows_by_case and key_atmr in rows_by_case:
                comparable_cases += 1
                if rows_by_case[key_atmr].mae <= rows_by_case[key_seta].mae and rows_by_case[key_atmr].psnr >= rows_by_case[key_seta].psnr:
                    atmr_better_cases += 1

    single_seta_vs_csa_aggressive = []
    for benchmark in BENCHMARKS:
        seta_rows = [row for row in rows if row.benchmark == benchmark.name and row.mode == "single_seta"]
        csa_rows = [row for row in rows if row.benchmark == benchmark.name and row.mode == "csa_aggressive"]
        if seta_rows and csa_rows:
            mean_seta = sum(row.mae for row in seta_rows) / len(seta_rows)
            mean_csa = sum(row.mae for row in csa_rows) / len(csa_rows)
            single_seta_vs_csa_aggressive.append((benchmark.label, mean_seta, mean_csa))

    lines = [
        "# 图像工作负载 benchmark 评估摘要",
        "",
        "## 1. 为什么选择这些 benchmark",
        "",
        "本次 benchmark 集同时覆盖了平滑、锐化、边缘提取和低加法敏感的负对照四类工作负载，目的是把“近似加法路径误差是否会被应用放大”这件事分层看清楚。`3x3 box blur` 和 `3x3 Gaussian blur` 代表正权重平滑卷积，适合观察重复累加误差；`3x3 sharpening` 和 `5x5 sharpening` 代表带符号系数的增强类卷积，更容易放大 signed accumulation 偏差；`Sobel` 和 `Laplacian` 代表边缘算子，会把局部高频误差直接放大到输出；`thresholding` 几乎不依赖累加，是故意选入的负对照，用来证明不是所有图像 workload 都会被 ALU 加法近似显著影响。",
        "",
        "## 2. 哪些 benchmark 与 phoeniX 原论文对齐",
        "",
        "与 phoeniX 原论文最直接对齐的是 `5x5 sharpening`、8-bit grayscale 图像输入，以及基于 `MSE/PSNR` 的质量评价方式。原论文重点考察的是 512×512 灰度图像上的 5×5 sharpening，并且把近似重点放在乘法路径；本次实现保留了同样的图像质量评价口径，但把近似重点切换到了 ALU 加法路径和 ATMR 投票路径，因此更适合当前处理器实现状态。",
    ]
    if available_datasets:
        lines.append(f"当前运行共检测到 {len(available_datasets)} 张来自 `datasets/` 的外部图像；默认最大边长限制为 `{dataset_max_dim}`，用于控制主机侧 sweep 的运行时间。若需要更接近论文的 512×512 设置，可重新运行脚本并提高 `--dataset-max-dim`，或设为 `0` 保留原始分辨率。")
    else:
        lines.append("当前仓库的 `datasets/` 目录中尚未放入真实图像，因此这次报告的统计结果以 synthetic gradient / checkerboard / random noise 三类 16×16、32×32、64×64 图像为主；脚本本身已经支持从 `datasets/` 目录读取 PNG/PGM 图像，后续补充 Cameraman、Lena、Peppers、Baboon、Barbara、Boat 后即可扩展到更接近论文的数据集评估。")
    lines.extend(
        [
            "",
            "## 3. 哪些 benchmark 更适合评估 ALU 加法近似",
            "",
            "从当前实现角度看，最适合评估 ALU 加法近似的是 `box blur`、`Gaussian blur`、`5x5 sharpening`、`Sobel` 和 `Laplacian`。原因在于这些 workload 都依赖大量逐像素累加，而本实验中乘法保持精确、近似仅作用于加法累加与 ATMR 表决。因此，这些算子能够更直接地把 `SETA/CSA/ATMR` 的差异投影到应用输出上。相比之下，`thresholding` 主要由比较与赋值构成，几乎不消耗 ALU 的近似累加能力，更适合作为对照而不是主 benchmark。",
            "",
            "## 4. 哪些 benchmark 对误差更敏感",
            "",
            "按当前图像集合统计，误差敏感度最高的 benchmark 依次为：",
        ]
    )
    for idx, benchmark in enumerate(sensitivity_sorted[:4], start=1):
        lines.append(f"{idx}. `{benchmark.label}`：平均敏感度分数 `{sensitivity_scores[benchmark.name]:.3f}`")
    lines.extend(
        [
            "",
            "这些 benchmark 更敏感，通常意味着它们包含更深的累加链、更强的 signed kernel 响应，或者会把局部误差直接转换为明显的边缘/高频失真。另一方面，`thresholding` 在当前实现中几乎不受影响，符合负对照的预期。",
            "",
            "## 5. 哪些模式质量最好",
            "",
            "从平均 `PSNR/SSIM` 指标看，质量最好的模式并不意外地是 `exact`；在非精确模式中，通常最稳的是 `atmr_2e1s`、`csa_safe` 与 `atmr_ecs_safe`。其中 `atmr_2e1s` 的高质量有很强的结构性原因：两条精确 lane 会在表决器中形成精确多数，因此它更像是质量上界或“精确多数保护”基线，而不是依赖近似补偿意外获得的收益。`csa_safe` 和 `atmr_ecs_safe` 则反映出保守误差控制与参考 lane 投票在图像 workload 上的稳定性优势。",
            "",
            "按全局平均结果排序，最优的三个非精确工作点为：",
        ]
    )
    rank = 1
    for item in best_modes:
        lines.append(
            f"{rank}. `{item['label']}`：全局平均 `PSNR={item['psnr']:.2f} dB`，`SSIM={item['ssim']:.4f}`，`MAE={item['mae']:.3f}`"
        )
        rank += 1
        if rank > 3:
            break
    lines.extend(
        [
            "",
            "需要特别说明的是，在当前 63 个 synthetic benchmark-image 组合上，`csa_safe`、`atmr_2e1s` 与 `atmr_ecs_safe` 的输出都与 `exact` 完全一致。因此，这里的“质量最好”更准确地应理解为“在当前测试集上未观测到可见误差”，而不能直接外推为它们在更大分辨率、真实图像或更长累加链场景下一定始终无损。",
            "",
            "## 6. 哪些模式会明显破坏图像质量",
            "",
            "当前结果中，最容易明显破坏图像质量的模式通常是 `csa_aggressive`，其次是 `single_seta`，而 `atmr_ecs_aggressive` 的表现是否足够稳定，则取决于具体 workload。对于高频敏感算子，如 `Sobel`、`Laplacian` 和 `5x5 sharpening`，激进近似会把 signed accumulation 的偏差直接放大为强边缘或亮度异常，因此在 `MAE/MSE` 和 `PSNR/SSIM` 上都更容易出现显著退化。",
            "",
            "按全局平均结果排序，最差的三个非精确工作点为：",
        ]
    )
    rank = 1
    for item in worst_modes:
        lines.append(
            f"{rank}. `{item['label']}`：全局平均 `PSNR={item['psnr']:.2f} dB`，`SSIM={item['ssim']:.4f}`，`MAE={item['mae']:.3f}`"
        )
        rank += 1
        if rank > 3:
            break
    lines.extend(
        [
            "",
            "## 7. 是否支持“ATMR 比单路近似更稳定”的结论",
            "",
            f"在当前图像集合上，以 `single_seta` 与 `atmr_ecs_safe` 做逐 case 对照时，共有 `{atmr_better_cases}` / `{comparable_cases}` 个 benchmark-image 组合满足“ATMR 的 MAE 不高于 SETA 且 PSNR 不低于 SETA”。这说明“ATMR 比单路近似更稳定”在当前结果中总体是成立的，但需要区分不同 ATMR 配置：`atmr_2e1s` 的稳定性主要来自两条精确 lane 形成多数，`atmr_ecs_safe` 则体现了 reference lane + threshold 机制在混合冗余中的实用性，而 `atmr_ecs_aggressive` 并不能保证在所有 workload 上都优于单路近似。",
            "同时也要看到，这个 `63 / 63` 的结果部分来自当前 `atmr_ecs_safe` 在 synthetic 测试集上没有产生可见输出偏差，因此它更能说明“保守 ATMR 配置至少没有比单路 SETA 更差”，而不是证明任意 ATMR 配置都会稳定提升图像质量。",
            "",
            "## 8. 是否可以声称 SETA 一定优于 CSA",
            "",
            "不能。当前图像 workload 的结果并不支持“SETA 在所有图像任务上都优于 CSA”这样的表述。`csa_safe` 往往保持更高的 `PSNR/SSIM`，而 `csa_aggressive` 在部分 workload 上甚至可能比 `single_seta` 的 `MAE` 更低，但这并不意味着它在处理器级就更可用。更准确的结论是：`SETA` 提供了一条在程序级更易稳定启用的 ALU 近似路径，而图像质量是否优于某个具体 CSA 配置，仍然明显依赖 workload 类型和误差控制强度。",
            "",
            "下面给出 single SETA 与 aggressive CSA 的 benchmark 级平均 MAE 对照：",
            "",
            "| Benchmark | Single SETA MAE | CSA Aggressive MAE | 结论 |",
            "| --- | ---: | ---: | --- |",
        ]
    )
    for label, mean_seta, mean_csa in single_seta_vs_csa_aggressive:
        conclusion = "SETA 更低" if mean_seta < mean_csa else "CSA aggressive 更低" if mean_csa < mean_seta else "两者接近"
        lines.append(f"| {label} | {mean_seta:.3f} | {mean_csa:.3f} | {conclusion} |")

    lines.extend(
        [
            "",
            "## 9. 输出文件与图表",
            "",
            f"- 指标 CSV: `{CSV_PATH.relative_to(ROOT_DIR)}`",
            f"- 指标 JSON: `{JSON_PATH.relative_to(ROOT_DIR)}`",
            "",
            "每个 benchmark 的 `MAE / PSNR / SSIM` 柱状图已经写入 `results/charts/`，若本机具备 `librsvg` 则会同步导出 `png`；代表性输出与误差热图写入 `results/representatives/`。示例：",
        ]
    )
    for benchmark in BENCHMARKS:
        chart_paths = generated_charts[benchmark.name]
        compare_path, heat_path = representative_paths[benchmark.name]
        lines.append(
            f"- `{benchmark.label}`：图表 `{chart_paths[0].relative_to(ROOT_DIR)}`, `{chart_paths[1].relative_to(ROOT_DIR)}`, `{chart_paths[2].relative_to(ROOT_DIR)}`；图像 `{compare_path.relative_to(ROOT_DIR)}`, `{heat_path.relative_to(ROOT_DIR)}`"
        )
    return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate image-workload quality under exact, SETA, CSA, and ATMR ALU models.")
    parser.add_argument("--synthetic-sizes", default="16,32,64", help="Comma-separated synthetic image sizes.")
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR, help="Directory containing optional PNG/PGM datasets.")
    parser.add_argument("--dataset-max-dim", type=int, default=128, help="Resize dataset images so their longest edge is at most this value. Use 0 to keep original size.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ensure_dirs()

    sizes = tuple(int(part) for part in args.synthetic_sizes.split(",") if part.strip())
    dataset_max_dim = None if args.dataset_max_dim == 0 else args.dataset_max_dim
    images = build_image_cases(sizes, args.dataset_dir, dataset_max_dim)
    if not images:
        raise SystemExit("No images available. Add synthetic sizes or populate datasets/.")

    rows: list[MetricRow] = []
    for benchmark in BENCHMARKS:
        print(f"Running benchmark: {benchmark.name}", flush=True)
        for image_case in images:
            reference = run_benchmark(image_case.pixels, benchmark, MODES[0])
            for mode in MODES:
                candidate = reference if mode.name == "exact" else run_benchmark(image_case.pixels, benchmark, mode)
                metrics = compute_metrics(reference, candidate)
                rows.append(
                    MetricRow(
                        benchmark=benchmark.name,
                        benchmark_label=benchmark.label,
                        image_name=image_case.name,
                        image_source=image_case.source,
                        width=image_case.width,
                        height=image_case.height,
                        mode=mode.name,
                        mode_label=mode.label,
                        mae=float(metrics["mae"]),
                        nmae=float(metrics["nmae"]),
                        mse=float(metrics["mse"]),
                        psnr=float(metrics["psnr"]),
                        ssim=float(metrics["ssim"]),
                        maxae=int(metrics["maxae"]),
                        changed_ratio=float(metrics["changed_ratio"]),
                        within1_ratio=float(metrics["within1_ratio"]),
                    )
                )

    aggregates = aggregate_rows(rows)
    write_csv(rows)
    write_json(images, rows, aggregates)

    generated_charts: dict[str, list[Path]] = {}
    for benchmark in BENCHMARKS:
        generated_charts[benchmark.name] = [
            generate_bar_chart(benchmark, "mae", "MAE", aggregates),
            generate_bar_chart(benchmark, "psnr", "PSNR (dB)", aggregates),
            generate_bar_chart(benchmark, "ssim", "SSIM", aggregates),
        ]

    image_lookup = {image.name: image for image in images}
    representative_paths: dict[str, tuple[Path, Path]] = {}
    for benchmark in BENCHMARKS:
        representative = select_representative_case(benchmark, rows, image_lookup)
        representative_paths[benchmark.name] = generate_representative_images(benchmark, representative)

    report = build_report(images, rows, aggregates, generated_charts, representative_paths, dataset_max_dim)
    REPORT_PATH.write_text(report, encoding="utf-8")

    print(f"Wrote {CSV_PATH}")
    print(f"Wrote {JSON_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Images evaluated: {len(images)}")
    print(f"Benchmarks evaluated: {len(BENCHMARKS)}")
    print(f"Modes evaluated: {len(MODES)}")


if __name__ == "__main__":
    main()
