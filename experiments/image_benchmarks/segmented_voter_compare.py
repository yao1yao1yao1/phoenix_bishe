#!/usr/bin/env python3
"""Compare full-width and segmented ATMR voter models on image workloads."""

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
DETAIL_CSV_PATH = RESULTS_DIR / "segmented_voter_compare.csv"
SUMMARY_CSV_PATH = RESULTS_DIR / "segmented_voter_summary.csv"

VOTER_MODES = (
    "full_32bit_voter",
    "segmented_voter",
    "high_only_voter",
    "low_only_voter",
)

VOTER_LABELS = {
    "full_32bit_voter": "Full 32-bit",
    "segmented_voter": "Segmented",
    "high_only_voter": "High-only",
    "low_only_voter": "Low-only",
}

VOTER_COLORS = {
    "full_32bit_voter": (37, 99, 235),
    "segmented_voter": (13, 148, 136),
    "high_only_voter": (217, 119, 6),
    "low_only_voter": (220, 38, 38),
}


@dataclass(frozen=True)
class VoterMetricRow:
    benchmark: str
    benchmark_label: str
    image_name: str
    image_source: str
    width: int
    height: int
    voter_mode: str
    voter_label: str
    mae: float
    nmae: float
    mse: float
    psnr: float
    ssim: float
    maxae: int
    changed_ratio: float
    within1_ratio: float


@dataclass(frozen=True)
class VoterSummaryRow:
    voter_mode: str
    voter_label: str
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
    for idx, is_accurate in enumerate(accurate_flags):
        if is_accurate:
            return idx
    return 0


def high_equal(lhs: int, rhs: int) -> bool:
    return (u32(lhs) >> 8) == (u32(rhs) >> 8)


def low_diff(lhs: int, rhs: int) -> int:
    return abs((u32(lhs) & 0xFF) - (u32(rhs) & 0xFF))


def pair_agrees(lhs: int, rhs: int, voter_mode: str, full_threshold: int, low_threshold: int) -> bool:
    if voter_mode == "full_32bit_voter":
        return abs(lhs - rhs) <= full_threshold
    if voter_mode == "segmented_voter":
        return high_equal(lhs, rhs) and low_diff(lhs, rhs) <= low_threshold
    if voter_mode == "high_only_voter":
        return high_equal(lhs, rhs)
    if voter_mode == "low_only_voter":
        return low_diff(lhs, rhs) <= low_threshold
    raise ValueError(f"Unsupported voter mode: {voter_mode}")


def vote3(
    lane_values: tuple[int, int, int],
    accurate_flags: tuple[bool, bool, bool],
    voter_mode: str,
    full_threshold: int,
    low_threshold: int,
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

    agree01 = pair_agrees(lane0, lane1, voter_mode, full_threshold, low_threshold)
    agree02 = pair_agrees(lane0, lane2, voter_mode, full_threshold, low_threshold)
    agree12 = pair_agrees(lane1, lane2, voter_mode, full_threshold, low_threshold)

    if ref_idx == 0:
        reference_agrees = agree01 or agree02
    elif ref_idx == 1:
        reference_agrees = agree01 or agree12
    else:
        reference_agrees = agree02 or agree12

    if reference_agrees:
        return ref_value

    if agree01 or agree02 or agree12:
        return signed_median3(lane0, lane1, lane2)

    if any(accurate_flags):
        for idx, is_accurate in enumerate(accurate_flags):
            if is_accurate:
                return lane_values[idx]
    return signed_median3(lane0, lane1, lane2)


@lru_cache(maxsize=524288)
def voter_add32_cached(lhs: int, rhs: int, voter_mode: str, full_threshold: int, low_threshold: int) -> int:
    lane_values = (
        iqe.exact_add32(lhs, rhs),
        iqe.csa_add32(lhs, rhs, 0x00),
        iqe.seta_add32(lhs, rhs),
    )
    return vote3(
        lane_values=lane_values,
        accurate_flags=(True, False, False),
        voter_mode=voter_mode,
        full_threshold=full_threshold,
        low_threshold=low_threshold,
        reference_select=3,
        strict=False,
    )


def make_add_func(voter_mode: str, full_threshold: int, low_threshold: int) -> Callable[[int, int], int]:
    def add_func(lhs: int, rhs: int) -> int:
        return voter_add32_cached(lhs, rhs, voter_mode, full_threshold, low_threshold)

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


def evaluate_rows(
    image_cases: list[iqe.ImageCase],
    full_threshold: int,
    low_threshold: int,
) -> list[VoterMetricRow]:
    rows: list[VoterMetricRow] = []
    exact_mode = iqe.MODE_BY_NAME["exact"]

    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference = iqe.run_benchmark(image_case.pixels, benchmark, exact_mode)
            for voter_mode in VOTER_MODES:
                candidate = run_benchmark_with_add(
                    image_case.pixels,
                    benchmark,
                    make_add_func(voter_mode, full_threshold, low_threshold),
                )
                metrics = iqe.compute_metrics(reference, candidate)
                rows.append(
                    VoterMetricRow(
                        benchmark=benchmark.name,
                        benchmark_label=benchmark.label,
                        image_name=image_case.name,
                        image_source=image_case.source,
                        width=image_case.width,
                        height=image_case.height,
                        voter_mode=voter_mode,
                        voter_label=VOTER_LABELS[voter_mode],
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
        (0x00000001, 0xFFFFFFFF),
    ]
    while len(vectors) < count:
        lhs = rng.randrange(0, 0x100000000)
        rhs = rng.randrange(0, 0x100000000)
        vectors.append((s32(lhs), s32(rhs)))
    return vectors


def fault_masking_rate(voter_mode: str, full_threshold: int, low_threshold: int, seed: int) -> float:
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
                voted = vote3(
                    lane_values=(faulty_lanes[0], faulty_lanes[1], faulty_lanes[2]),
                    accurate_flags=(True, False, False),
                    voter_mode=voter_mode,
                    full_threshold=full_threshold,
                    low_threshold=low_threshold,
                    reference_select=3,
                    strict=False,
                )
                total += 1
                if u32(voted) == u32(golden):
                    masked += 1
    return masked / total if total else 0.0


def aggregate_rows(rows: list[VoterMetricRow], full_threshold: int, low_threshold: int, seed: int) -> list[VoterSummaryRow]:
    summaries: list[VoterSummaryRow] = []
    for voter_mode in VOTER_MODES:
        items = [row for row in rows if row.voter_mode == voter_mode]

        def mean(selector: Callable[[VoterMetricRow], float]) -> float:
            return sum(selector(item) for item in items) / len(items)

        summaries.append(
            VoterSummaryRow(
                voter_mode=voter_mode,
                voter_label=VOTER_LABELS[voter_mode],
                case_count=len(items),
                avg_mae=mean(lambda item: item.mae),
                avg_nmae=mean(lambda item: item.nmae),
                avg_mse=mean(lambda item: item.mse),
                avg_psnr=mean(lambda item: item.psnr if math.isfinite(item.psnr) else 80.0),
                avg_ssim=mean(lambda item: item.ssim),
                avg_maxae=mean(lambda item: float(item.maxae)),
                avg_changed_ratio=mean(lambda item: item.changed_ratio),
                avg_within1_ratio=mean(lambda item: item.within1_ratio),
                fault_masking_rate=fault_masking_rate(voter_mode, full_threshold, low_threshold, seed),
            )
        )
    return summaries


def write_detail_csv(rows: list[VoterMetricRow]) -> None:
    with DETAIL_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(VoterMetricRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def write_summary_csv(rows: list[VoterSummaryRow]) -> None:
    with SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(VoterSummaryRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def load_font(size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ):
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw_bar_chart(
    summaries: list[VoterSummaryRow],
    metric_name: str,
    title: str,
    output_path: Path,
    suffix: str = "",
) -> None:
    width = 980
    height = 560
    margin_left = 90
    margin_right = 40
    margin_top = 76
    margin_bottom = 118
    chart_w = width - margin_left - margin_right
    chart_h = height - margin_top - margin_bottom
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    title_font = load_font(24)
    label_font = load_font(15)
    small_font = load_font(12)

    values = [float(getattr(row, metric_name)) for row in summaries]
    max_value = max(values) if values else 1.0
    if max_value <= 0:
        max_value = 1.0
    max_value *= 1.15

    draw.text((margin_left, 24), title, fill=(15, 23, 42), font=title_font)
    draw.line((margin_left, margin_top, margin_left, margin_top + chart_h), fill=(148, 163, 184), width=2)
    draw.line((margin_left, margin_top + chart_h, margin_left + chart_w, margin_top + chart_h), fill=(148, 163, 184), width=2)

    bar_gap = 34
    bar_w = (chart_w - bar_gap * (len(summaries) + 1)) / max(1, len(summaries))
    for idx, row in enumerate(summaries):
        value = float(getattr(row, metric_name))
        x0 = margin_left + bar_gap + idx * (bar_w + bar_gap)
        bar_h = 0 if max_value == 0 else value / max_value * chart_h
        y0 = margin_top + chart_h - bar_h
        x1 = x0 + bar_w
        y1 = margin_top + chart_h
        color = VOTER_COLORS[row.voter_mode]
        draw.rectangle((x0, y0, x1, y1), fill=color)
        label = f"{value:.4f}" if value < 1 else f"{value:.2f}"
        if suffix:
            label += suffix
        draw.text((x0 + bar_w / 2, y0 - 22), label, fill=(15, 23, 42), font=small_font, anchor="mm")
        draw.text((x0 + bar_w / 2, margin_top + chart_h + 28), row.voter_label, fill=(15, 23, 42), font=label_font, anchor="mm")

    image.save(output_path)


def write_charts(summaries: list[VoterSummaryRow]) -> None:
    draw_bar_chart(
        summaries,
        "avg_mae",
        "ATMR voter comparison: global MAE",
        FIGURES_DIR / "segmented_voter_mae_compare.png",
    )
    draw_bar_chart(
        summaries,
        "avg_psnr",
        "ATMR voter comparison: global PSNR",
        FIGURES_DIR / "segmented_voter_psnr_compare.png",
        " dB",
    )
    draw_bar_chart(
        summaries,
        "fault_masking_rate",
        "ATMR voter comparison: synthetic single-fault masking rate",
        FIGURES_DIR / "segmented_voter_fault_masking_compare.png",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="16,32,64", help="Comma-separated synthetic image sizes.")
    parser.add_argument("--dataset-dir", type=Path, default=iqe.DATASET_DIR)
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument("--full-threshold", type=int, default=8)
    parser.add_argument("--low-threshold", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20260418)
    args = parser.parse_args()

    ensure_dirs()
    synthetic_sizes = tuple(int(item.strip()) for item in args.sizes.split(",") if item.strip())
    dataset_max_dim = None if args.dataset_max_dim <= 0 else args.dataset_max_dim
    image_cases = iqe.build_image_cases(synthetic_sizes, args.dataset_dir, dataset_max_dim)
    if not image_cases:
        raise SystemExit("No image cases found.")

    rows = evaluate_rows(image_cases, args.full_threshold, args.low_threshold)
    summaries = aggregate_rows(rows, args.full_threshold, args.low_threshold, args.seed)
    write_detail_csv(rows)
    write_summary_csv(summaries)
    write_charts(summaries)

    print(f"Evaluated {len(rows)} voter/image/benchmark rows.")
    print(f"Wrote {DETAIL_CSV_PATH}")
    print(f"Wrote {SUMMARY_CSV_PATH}")
    for row in summaries:
        print(
            f"{row.voter_mode}: MAE={row.avg_mae:.4f}, "
            f"PSNR={row.avg_psnr:.2f}, SSIM={row.avg_ssim:.4f}, "
            f"fault_masking={row.fault_masking_rate:.4f}"
        )


if __name__ == "__main__":
    main()
