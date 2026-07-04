#!/usr/bin/env python3
"""Optimize segmented ATMR voter variants with fixed T_low = 8."""

from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from experiments.image_benchmarks import image_workload_quality_eval as iqe


RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results"
FIGURES_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "figures"
DETAIL_CSV_PATH = RESULTS_DIR / "segmented_voter_fixed_tlow8_detail.csv"
SUMMARY_CSV_PATH = RESULTS_DIR / "segmented_voter_fixed_tlow8_summary.csv"

FIXED_T_LOW = 8
FULL_THRESHOLD = 8
BOUNDARY_THRESHOLDS = (1, 2, 4, 8, 16)

POLICY_CONDITIONAL = "conditional"
POLICY_REFERENCE = "reference"
POLICY_MEDIAN = "median"


@dataclass(frozen=True)
class VoterSpec:
    name: str
    label: str
    family: str
    output_policy: str = POLICY_CONDITIONAL
    boundary_threshold: int = 8
    chart_include: bool = True


@dataclass(frozen=True)
class DetailRow:
    benchmark: str
    benchmark_label: str
    image_name: str
    image_source: str
    width: int
    height: int
    voter_mode: str
    voter_label: str
    voter_family: str
    output_policy: str
    t_low: int
    boundary_threshold: int
    mae: float
    nmae: float
    mse: float
    psnr: float
    ssim: float
    maxae: int
    changed_ratio: float
    within1_ratio: float


@dataclass(frozen=True)
class SummaryRow:
    voter_mode: str
    voter_label: str
    voter_family: str
    output_policy: str
    t_low: int
    boundary_threshold: int
    case_count: int
    avg_mae: float
    avg_nmae: float
    avg_mse: float
    avg_psnr: float
    avg_ssim: float
    avg_maxae: float
    avg_changed_ratio: float
    avg_within1_ratio: float
    fault_masking_rate: float
    high_fault_rejection_rate: float
    mae_gap_vs_full: float
    psnr_gap_vs_full: float
    ssim_gap_vs_full: float


BASE_SPECS = [
    VoterSpec("full_32bit_voter", "Full 32-bit", "full"),
    VoterSpec("seg_original", "SEG original", "seg_original"),
    VoterSpec("hybrid_guarded", "Hybrid guarded", "hybrid_guarded"),
    VoterSpec("guard_for_full", "Guard for full", "guard_for_full"),
    VoterSpec("high_only_voter", "High-only", "high_only"),
    VoterSpec("low_only_voter", "Low-only", "low_only"),
    VoterSpec("seg_original_reference_policy", "SEG original ref-output", "seg_original", POLICY_REFERENCE, chart_include=False),
    VoterSpec("seg_original_median_policy", "SEG original median-output", "seg_original", POLICY_MEDIAN, chart_include=False),
]

BOUNDARY_SPECS = [
    VoterSpec(
        f"boundary_close_tb{threshold}",
        f"Boundary close T_boundary={threshold}",
        "boundary_close",
        boundary_threshold=threshold,
        chart_include=(threshold == 8),
    )
    for threshold in BOUNDARY_THRESHOLDS
]

SPECS = tuple(BASE_SPECS[:2] + BOUNDARY_SPECS + BASE_SPECS[2:])
SPEC_BY_NAME = {spec.name: spec for spec in SPECS}

COLORS = {
    "full": (37, 99, 235),
    "seg_original": (13, 148, 136),
    "boundary_close": (22, 163, 74),
    "hybrid_guarded": (79, 70, 229),
    "guard_for_full": (14, 116, 144),
    "high_only": (217, 119, 6),
    "low_only": (220, 38, 38),
}


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value if value < 0x80000000 else value - 0x100000000


def signed_median3(a: int, b: int, c: int) -> int:
    if (a <= b <= c) or (c <= b <= a):
        return b
    if (b <= a <= c) or (c <= a <= b):
        return a
    return c


def select_reference(accurate_flags: tuple[bool, bool, bool], reference_select: int) -> int:
    if reference_select != 3:
        return reference_select
    for idx, flag in enumerate(accurate_flags):
        if flag:
            return idx
    return 0


def high_value(value: int) -> int:
    return u32(value) >> 8


def high_diff(lhs: int, rhs: int) -> int:
    return abs(high_value(lhs) - high_value(rhs))


def high_equal(lhs: int, rhs: int) -> bool:
    return high_diff(lhs, rhs) == 0


def low_diff(lhs: int, rhs: int) -> int:
    return abs((u32(lhs) & 0xFF) - (u32(rhs) & 0xFF))


def full_diff(lhs: int, rhs: int) -> int:
    return abs(lhs - rhs)


def original_segmented_agree(lhs: int, rhs: int) -> bool:
    return high_equal(lhs, rhs) and low_diff(lhs, rhs) <= FIXED_T_LOW


def boundary_close(lhs: int, rhs: int, boundary_threshold: int) -> bool:
    return high_diff(lhs, rhs) == 1 and full_diff(lhs, rhs) <= boundary_threshold


def pair_agrees(lhs: int, rhs: int, spec: VoterSpec) -> bool:
    full_close = full_diff(lhs, rhs) <= FULL_THRESHOLD
    original = original_segmented_agree(lhs, rhs)

    if spec.family == "full":
        return full_close
    if spec.family == "seg_original":
        return original
    if spec.family == "boundary_close":
        return original or boundary_close(lhs, rhs, spec.boundary_threshold)
    if spec.family == "hybrid_guarded":
        return original or (full_close and high_diff(lhs, rhs) <= 1)
    if spec.family == "guard_for_full":
        return (full_close and high_diff(lhs, rhs) <= 1) or ((not full_close) and original)
    if spec.family == "high_only":
        return high_equal(lhs, rhs)
    if spec.family == "low_only":
        return low_diff(lhs, rhs) <= FIXED_T_LOW
    raise ValueError(f"Unsupported voter family: {spec.family}")


def vote3(
    lane_values: tuple[int, int, int],
    accurate_flags: tuple[bool, bool, bool],
    spec: VoterSpec,
    reference_select: int = 3,
    strict: bool = False,
) -> int:
    lane0, lane1, lane2 = lane_values
    if u32(lane0) == u32(lane1) or u32(lane0) == u32(lane2):
        return lane0
    if u32(lane1) == u32(lane2):
        return lane1

    ref_idx = select_reference(accurate_flags, reference_select)
    ref_value = lane_values[ref_idx]
    if strict:
        return ref_value

    agree01 = pair_agrees(lane0, lane1, spec)
    agree02 = pair_agrees(lane0, lane2, spec)
    agree12 = pair_agrees(lane1, lane2, spec)
    any_agree = agree01 or agree02 or agree12

    if ref_idx == 0:
        reference_agrees = agree01 or agree02
    elif ref_idx == 1:
        reference_agrees = agree01 or agree12
    else:
        reference_agrees = agree02 or agree12

    if spec.output_policy == POLICY_REFERENCE and any_agree:
        return ref_value
    if spec.output_policy == POLICY_MEDIAN and any_agree:
        return signed_median3(lane0, lane1, lane2)

    if reference_agrees:
        return ref_value
    if any_agree:
        return signed_median3(lane0, lane1, lane2)

    if any(accurate_flags):
        for idx, is_accurate in enumerate(accurate_flags):
            if is_accurate:
                return lane_values[idx]
    return signed_median3(lane0, lane1, lane2)


@lru_cache(maxsize=524288)
def voter_add32_cached(lhs: int, rhs: int, spec_name: str) -> int:
    spec = SPEC_BY_NAME[spec_name]
    lane_values = (
        iqe.exact_add32(lhs, rhs),
        iqe.csa_add32(lhs, rhs, 0x00),
        iqe.seta_add32(lhs, rhs),
    )
    return vote3(lane_values, (True, False, False), spec, reference_select=3, strict=False)


def make_add_func(spec_name: str) -> Callable[[int, int], int]:
    def add_func(lhs: int, rhs: int) -> int:
        return voter_add32_cached(lhs, rhs, spec_name)

    return add_func


def round_div_signed(value: int, divisor: int) -> int:
    if divisor == 1:
        return value
    if value >= 0:
        return (value + divisor // 2) // divisor
    return -((-value + divisor // 2) // divisor)


def apply_convolution_with_add(
    image: list[list[int]],
    kernel: tuple[tuple[int, ...], ...],
    divisor: int,
    add_func: Callable[[int, int], int],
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
                    acc = add_func(acc, coeff * pixel)
            acc = round_div_signed(acc, divisor)
            if absolute_output:
                acc = abs(acc)
            row.append(iqe.clamp_u8(acc))
        output.append(row)
    return output


def apply_sobel_with_add(image: list[list[int]], add_func: Callable[[int, int], int]) -> list[list[int]]:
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
                    gx = add_func(gx, gx_kernel[ky][kx] * pixel)
                    gy = add_func(gy, gy_kernel[ky][kx] * pixel)
            row.append(iqe.clamp_u8(add_func(abs(gx), abs(gy))))
        output.append(row)
    return output


def run_benchmark_with_add(
    image: list[list[int]],
    benchmark: iqe.BenchmarkSpec,
    add_func: Callable[[int, int], int],
) -> list[list[int]]:
    if benchmark.kind == "convolution":
        assert benchmark.kernel is not None
        return apply_convolution_with_add(image, benchmark.kernel, benchmark.divisor, add_func, benchmark.absolute_output)
    if benchmark.kind == "sobel":
        return apply_sobel_with_add(image, add_func)
    if benchmark.kind == "thresholding":
        return iqe.apply_thresholding(image, iqe.MODE_BY_NAME["exact"])
    raise ValueError(f"Unsupported benchmark kind: {benchmark.kind}")


def evaluate_detail_rows(image_cases: list[iqe.ImageCase]) -> list[DetailRow]:
    rows: list[DetailRow] = []
    exact_mode = iqe.MODE_BY_NAME["exact"]
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference = iqe.run_benchmark(image_case.pixels, benchmark, exact_mode)
            for spec in SPECS:
                candidate = run_benchmark_with_add(image_case.pixels, benchmark, make_add_func(spec.name))
                metrics = iqe.compute_metrics(reference, candidate)
                rows.append(
                    DetailRow(
                        benchmark=benchmark.name,
                        benchmark_label=benchmark.label,
                        image_name=image_case.name,
                        image_source=image_case.source,
                        width=image_case.width,
                        height=image_case.height,
                        voter_mode=spec.name,
                        voter_label=spec.label,
                        voter_family=spec.family,
                        output_policy=spec.output_policy,
                        t_low=FIXED_T_LOW,
                        boundary_threshold=spec.boundary_threshold,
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
    return rows


def synthetic_fault_vectors(count: int, seed: int) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    vectors = [
        (0x000000FF, 0x00000001),
        (0x0000007F, 0x00000001),
        (0x0000FFFF, 0x00000001),
        (0xFFFFFFFF, 0x00000001),
        (0x7FFFFFFF, 0x00000001),
        (0x00000100, 0xFFFFFFF0),
        (0x00000103, 0x00000300),
    ]
    while len(vectors) < count:
        vectors.append((s32(rng.randrange(0, 0x100000000)), s32(rng.randrange(0, 0x100000000))))
    return vectors


def fault_masking_rate(spec: VoterSpec, seed: int) -> float:
    fault_bits = (0, 3, 7, 8, 16, 31)
    vectors = synthetic_fault_vectors(512, seed)
    total = 0
    masked = 0
    for lhs, rhs in vectors:
        golden = iqe.exact_add32(lhs, rhs)
        healthy_lanes = [
            iqe.exact_add32(lhs, rhs),
            iqe.csa_add32(lhs, rhs, 0x00),
            iqe.seta_add32(lhs, rhs),
        ]
        for lane_idx in range(3):
            for bit_idx in fault_bits:
                faulty_lanes = list(healthy_lanes)
                faulty_lanes[lane_idx] = s32(u32(faulty_lanes[lane_idx]) ^ (1 << bit_idx))
                voted = vote3((faulty_lanes[0], faulty_lanes[1], faulty_lanes[2]), (True, False, False), spec)
                total += 1
                if u32(voted) == u32(golden):
                    masked += 1
    return masked / total if total else 0.0


def high_fault_rejection_rate(spec: VoterSpec) -> float:
    cases = [
        (0x00000103, 0x00000403, 0x00000104),
        (0x00000120, 0x00010120, 0x00000125),
        (0x000000FF, 0x000200FF, 0x00000100),
        (0x00001008, 0x00001308, 0x0000100A),
        (0xFFFFFFFF, 0x00000001, 0x00000020),
    ]
    rejected = 0
    total = 0
    for lane0, lane1, lane2 in cases:
        total += 1
        agrees_with_fault = pair_agrees(s32(lane0), s32(lane1), spec)
        voted = vote3((s32(lane0), s32(lane1), s32(lane2)), (True, False, False), spec)
        if (not agrees_with_fault) and u32(voted) == u32(lane0):
            rejected += 1
    return rejected / total if total else 0.0


def aggregate_rows(rows: list[DetailRow], seed: int) -> list[SummaryRow]:
    full_rows = [row for row in rows if row.voter_mode == "full_32bit_voter"]
    full_mae = sum(row.mae for row in full_rows) / len(full_rows)
    full_psnr = sum((80.0 if not math.isfinite(row.psnr) else row.psnr) for row in full_rows) / len(full_rows)
    full_ssim = sum(row.ssim for row in full_rows) / len(full_rows)
    summaries: list[SummaryRow] = []
    for spec in SPECS:
        items = [row for row in rows if row.voter_mode == spec.name]

        def mean(selector: Callable[[DetailRow], float]) -> float:
            return sum(selector(item) for item in items) / len(items)

        avg_mae = mean(lambda item: item.mae)
        avg_psnr = mean(lambda item: item.psnr if math.isfinite(item.psnr) else 80.0)
        avg_ssim = mean(lambda item: item.ssim)
        summaries.append(
            SummaryRow(
                voter_mode=spec.name,
                voter_label=spec.label,
                voter_family=spec.family,
                output_policy=spec.output_policy,
                t_low=FIXED_T_LOW,
                boundary_threshold=spec.boundary_threshold,
                case_count=len(items),
                avg_mae=avg_mae,
                avg_nmae=mean(lambda item: item.nmae),
                avg_mse=mean(lambda item: item.mse),
                avg_psnr=avg_psnr,
                avg_ssim=avg_ssim,
                avg_maxae=mean(lambda item: float(item.maxae)),
                avg_changed_ratio=mean(lambda item: item.changed_ratio),
                avg_within1_ratio=mean(lambda item: item.within1_ratio),
                fault_masking_rate=fault_masking_rate(spec, seed),
                high_fault_rejection_rate=high_fault_rejection_rate(spec),
                mae_gap_vs_full=avg_mae - full_mae,
                psnr_gap_vs_full=avg_psnr - full_psnr,
                ssim_gap_vs_full=avg_ssim - full_ssim,
            )
        )
    summaries.sort(key=lambda row: (row.avg_mae, -row.avg_psnr, -row.avg_ssim))
    return summaries


def write_detail_csv(rows: list[DetailRow]) -> None:
    with DETAIL_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(DetailRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def write_summary_csv(rows: list[SummaryRow]) -> None:
    with SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SummaryRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def load_font(size: int = 16) -> ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ):
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def chart_rows(summaries: list[SummaryRow]) -> list[SummaryRow]:
    selected_names = {
        "full_32bit_voter",
        "seg_original",
        "hybrid_guarded",
        "guard_for_full",
        "high_only_voter",
        "low_only_voter",
    }
    boundary_rows = [row for row in summaries if row.voter_family == "boundary_close"]
    best_boundary = min(boundary_rows, key=lambda row: (row.avg_mae, -row.avg_psnr, -row.avg_ssim))
    selected_names.add(best_boundary.voter_mode)
    ordered = []
    for name in (
        "full_32bit_voter",
        "seg_original",
        best_boundary.voter_mode,
        "hybrid_guarded",
        "guard_for_full",
        "high_only_voter",
        "low_only_voter",
    ):
        ordered.append(next(row for row in summaries if row.voter_mode == name))
    return ordered


def draw_bar_chart(rows: list[SummaryRow], metric_name: str, title: str, output_path: Path, suffix: str = "") -> None:
    width = 1180
    height = 620
    margin_left = 92
    margin_right = 40
    margin_top = 82
    margin_bottom = 150
    chart_w = width - margin_left - margin_right
    chart_h = height - margin_top - margin_bottom
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    title_font = load_font(24)
    label_font = load_font(13)
    small_font = load_font(12)
    values = [float(getattr(row, metric_name)) for row in rows]
    max_value = max(values) if values else 1.0
    if max_value <= 0:
        max_value = 1.0
    max_value *= 1.15

    draw.text((margin_left, 26), title, fill=(15, 23, 42), font=title_font)
    draw.line((margin_left, margin_top, margin_left, margin_top + chart_h), fill=(148, 163, 184), width=2)
    draw.line((margin_left, margin_top + chart_h, margin_left + chart_w, margin_top + chart_h), fill=(148, 163, 184), width=2)

    bar_gap = 22
    bar_w = (chart_w - bar_gap * (len(rows) + 1)) / max(1, len(rows))
    for idx, row in enumerate(rows):
        value = float(getattr(row, metric_name))
        x0 = margin_left + bar_gap + idx * (bar_w + bar_gap)
        bar_h = value / max_value * chart_h
        y0 = margin_top + chart_h - bar_h
        x1 = x0 + bar_w
        y1 = margin_top + chart_h
        color = COLORS.get(row.voter_family, (71, 85, 105))
        draw.rectangle((x0, y0, x1, y1), fill=color)
        label = f"{value:.4f}" if value < 1 else f"{value:.2f}"
        if suffix:
            label += suffix
        draw.text((x0 + bar_w / 2, y0 - 18), label, fill=(15, 23, 42), font=small_font, anchor="mm")
        text = row.voter_label.replace(" ", "\n")
        draw.multiline_text((x0 + bar_w / 2, margin_top + chart_h + 26), text, fill=(15, 23, 42), font=label_font, anchor="ma", align="center")

    image.save(output_path)


def write_charts(summaries: list[SummaryRow]) -> None:
    rows = chart_rows(summaries)
    draw_bar_chart(rows, "avg_mae", "Segmented voter fixed T_low=8: MAE", FIGURES_DIR / "segmented_voter_fixed_tlow8_mae.png")
    draw_bar_chart(rows, "avg_psnr", "Segmented voter fixed T_low=8: PSNR", FIGURES_DIR / "segmented_voter_fixed_tlow8_psnr.png", " dB")
    draw_bar_chart(rows, "avg_ssim", "Segmented voter fixed T_low=8: SSIM", FIGURES_DIR / "segmented_voter_fixed_tlow8_ssim.png")
    draw_bar_chart(rows, "fault_masking_rate", "Segmented voter fixed T_low=8: fault masking", FIGURES_DIR / "segmented_voter_fixed_tlow8_fault_masking.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="16,32,64")
    parser.add_argument("--dataset-dir", type=Path, default=iqe.DATASET_DIR)
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument("--seed", type=int, default=20260418)
    args = parser.parse_args()

    ensure_dirs()
    sizes = tuple(int(item.strip()) for item in args.sizes.split(",") if item.strip())
    dataset_max_dim = None if args.dataset_max_dim <= 0 else args.dataset_max_dim
    image_cases = iqe.build_image_cases(sizes, args.dataset_dir, dataset_max_dim)
    if not image_cases:
        raise SystemExit("No image cases found.")

    detail_rows = evaluate_detail_rows(image_cases)
    summary_rows = aggregate_rows(detail_rows, args.seed)
    write_detail_csv(detail_rows)
    write_summary_csv(summary_rows)
    write_charts(summary_rows)

    print(f"T_low fixed at {FIXED_T_LOW}; evaluated {len(detail_rows)} rows.")
    print(f"Wrote {DETAIL_CSV_PATH}")
    print(f"Wrote {SUMMARY_CSV_PATH}")
    for row in summary_rows[:8]:
        print(
            f"{row.voter_mode}: MAE={row.avg_mae:.4f}, PSNR={row.avg_psnr:.2f}, "
            f"SSIM={row.avg_ssim:.4f}, fault_mask={row.fault_masking_rate:.4f}, "
            f"high_reject={row.high_fault_rejection_rate:.4f}"
        )


if __name__ == "__main__":
    main()
