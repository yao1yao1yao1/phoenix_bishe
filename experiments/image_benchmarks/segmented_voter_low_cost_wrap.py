#!/usr/bin/env python3
"""Evaluate low-cost high-adjacent segmented ATMR voter variants.

This script intentionally does not use a full 32-bit difference as a segmented
voter fallback. The light-wrap mode only uses high-bit equality/adjacency,
8-bit low differences, and boundary-window checks.
"""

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
from experiments.image_benchmarks import segmented_voter_compare as svc


RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results"
FIGURES_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "figures"
DETAIL_CSV_PATH = RESULTS_DIR / "segmented_voter_low_cost_wrap_detail.csv"
SUMMARY_CSV_PATH = RESULTS_DIR / "segmented_voter_low_cost_wrap_summary.csv"

T_LOW = 8
HIGH_MASK = 0x00FFFFFF

VOTER_MODES = (
    "full_32bit_voter",
    "seg_original",
    "seg_high_adj_wrap_light",
    "high_only_voter",
    "low_only_voter",
)

VOTER_LABELS = {
    "full_32bit_voter": "Full 32-bit",
    "seg_original": "SEG original",
    "seg_high_adj_wrap_light": "SEG light-wrap",
    "high_only_voter": "High-only",
    "low_only_voter": "Low-only",
}

VOTER_COLORS = {
    "full_32bit_voter": (37, 99, 235),
    "seg_original": (13, 148, 136),
    "seg_high_adj_wrap_light": (15, 118, 110),
    "high_only_voter": (217, 119, 6),
    "low_only_voter": (220, 38, 38),
}

LOGIC_COST_SCORE = {
    "full_32bit_voter": 288.0,
    "seg_original": 120.0,
    "seg_high_adj_wrap_light": 192.0,
    "high_only_voter": 72.0,
    "low_only_voter": 48.0,
}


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
    boundary_accept_rate: float
    high_adjacent_false_accept_rate: float
    estimated_logic_cost_score: float


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value if value < 0x80000000 else value - 0x100000000


def high_part(value: int) -> int:
    return (u32(value) >> 8) & HIGH_MASK


def low_part(value: int) -> int:
    return u32(value) & 0xFF


def low_diff_raw(lhs: int, rhs: int) -> int:
    return abs(low_part(lhs) - low_part(rhs))


def low_diff_wrap(lhs: int, rhs: int) -> int:
    raw = low_diff_raw(lhs, rhs)
    return min(raw, 256 - raw) if raw else 0


def high_equal(lhs: int, rhs: int) -> bool:
    return high_part(lhs) == high_part(rhs)


def high_adjacent(lhs: int, rhs: int) -> bool:
    lhs_hi = high_part(lhs)
    rhs_hi = high_part(rhs)
    return (
        (rhs_hi != HIGH_MASK and lhs_hi == rhs_hi + 1)
        or (lhs_hi != HIGH_MASK and rhs_hi == lhs_hi + 1)
    )


def boundary_direction_ok(lhs: int, rhs: int, low_threshold: int = T_LOW) -> bool:
    lhs_hi = high_part(lhs)
    rhs_hi = high_part(rhs)
    lhs_lo = low_part(lhs)
    rhs_lo = low_part(rhs)
    upper_window = 255 - low_threshold
    return (
        (rhs_hi != HIGH_MASK and lhs_hi == rhs_hi + 1 and lhs_lo <= low_threshold and rhs_lo >= upper_window)
        or (lhs_hi != HIGH_MASK and rhs_hi == lhs_hi + 1 and rhs_lo <= low_threshold and lhs_lo >= upper_window)
    )


def seg_high_adj_wrap_light_agrees(lhs: int, rhs: int, low_threshold: int = T_LOW) -> bool:
    original_agree = high_equal(lhs, rhs) and low_diff_raw(lhs, rhs) <= low_threshold
    boundary_agree = (
        high_adjacent(lhs, rhs)
        and low_diff_wrap(lhs, rhs) <= low_threshold
        and boundary_direction_ok(lhs, rhs, low_threshold)
    )
    return original_agree or boundary_agree


def pair_agrees(lhs: int, rhs: int, voter_mode: str, full_threshold: int) -> bool:
    if voter_mode == "full_32bit_voter":
        return abs(lhs - rhs) <= full_threshold
    if voter_mode == "seg_original":
        return high_equal(lhs, rhs) and low_diff_raw(lhs, rhs) <= T_LOW
    if voter_mode == "seg_high_adj_wrap_light":
        return seg_high_adj_wrap_light_agrees(lhs, rhs, T_LOW)
    if voter_mode == "high_only_voter":
        return high_equal(lhs, rhs)
    if voter_mode == "low_only_voter":
        return low_diff_raw(lhs, rhs) <= T_LOW
    raise ValueError(f"Unsupported voter mode: {voter_mode}")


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


def vote3(
    lane_values: tuple[int, int, int],
    accurate_flags: tuple[bool, bool, bool],
    voter_mode: str,
    full_threshold: int,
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

    agree01 = pair_agrees(lane0, lane1, voter_mode, full_threshold)
    agree02 = pair_agrees(lane0, lane2, voter_mode, full_threshold)
    agree12 = pair_agrees(lane1, lane2, voter_mode, full_threshold)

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
def voter_add32_cached(lhs: int, rhs: int, voter_mode: str, full_threshold: int) -> int:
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
        reference_select=3,
        strict=False,
    )


def make_add_func(voter_mode: str, full_threshold: int) -> Callable[[int, int], int]:
    def add_func(lhs: int, rhs: int) -> int:
        return voter_add32_cached(lhs, rhs, voter_mode, full_threshold)

    return add_func


def evaluate_rows(image_cases: list[iqe.ImageCase], full_threshold: int) -> list[DetailRow]:
    rows: list[DetailRow] = []
    exact_mode = iqe.MODE_BY_NAME["exact"]
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference = iqe.run_benchmark(image_case.pixels, benchmark, exact_mode)
            for voter_mode in VOTER_MODES:
                candidate = svc.run_benchmark_with_add(
                    image_case.pixels,
                    benchmark,
                    make_add_func(voter_mode, full_threshold),
                )
                metrics = iqe.compute_metrics(reference, candidate)
                rows.append(
                    DetailRow(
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
        vectors.append((s32(rng.randrange(0, 0x100000000)), s32(rng.randrange(0, 0x100000000))))
    return vectors


def fault_masking_rate(voter_mode: str, full_threshold: int, seed: int) -> float:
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
                    reference_select=3,
                    strict=False,
                )
                total += 1
                if u32(voted) == u32(golden):
                    masked += 1
    return masked / total if total else 0.0


def high_fault_rejection_rate(voter_mode: str, full_threshold: int) -> float:
    cases = [
        (0x00000103, 0x00000403, 0x00000104),
        (0x00000120, 0x00010120, 0x00000125),
        (0x000000FF, 0x000200FF, 0x00000100),
        (0x00001008, 0x00001308, 0x0000100A),
        (0xFFFFFFFF, 0x00000001, 0x00000020),
    ]
    rejected = 0
    for lane0, lane1, lane2 in cases:
        lane0_s = s32(lane0)
        lane1_s = s32(lane1)
        lane2_s = s32(lane2)
        fault_pair_agrees = pair_agrees(lane0_s, lane1_s, voter_mode, full_threshold)
        voted = vote3(
            (lane0_s, lane1_s, lane2_s),
            (True, False, False),
            voter_mode,
            full_threshold,
            reference_select=3,
            strict=False,
        )
        if (not fault_pair_agrees) and u32(voted) == u32(lane0_s):
            rejected += 1
    return rejected / len(cases)


def boundary_accept_rate(voter_mode: str, full_threshold: int) -> float:
    cases = [
        (0x00000100, 0x000000FF),
        (0x000000FF, 0x00000100),
        (0x00000101, 0x000000FA),
        (0x000000FA, 0x00000101),
        (0x00000208, 0x000001F8),
        (0x000001F8, 0x00000208),
    ]
    accepted = sum(1 for lhs, rhs in cases if pair_agrees(s32(lhs), s32(rhs), voter_mode, full_threshold))
    return accepted / len(cases)


def high_adjacent_false_accept_rate(voter_mode: str, full_threshold: int) -> float:
    cases = [
        (0x00000100, 0x00000000),
        (0x00000180, 0x00000080),
        (0x000001F0, 0x000000F0),
        (0x00000200, 0x00000100),
        (0x000001F7, 0x000000F7),
    ]
    false_accepts = sum(1 for lhs, rhs in cases if pair_agrees(s32(lhs), s32(rhs), voter_mode, full_threshold))
    return false_accepts / len(cases)


def aggregate_rows(rows: list[DetailRow], full_threshold: int, seed: int) -> list[SummaryRow]:
    summaries: list[SummaryRow] = []
    for voter_mode in VOTER_MODES:
        items = [row for row in rows if row.voter_mode == voter_mode]

        def mean(selector: Callable[[DetailRow], float]) -> float:
            return sum(selector(item) for item in items) / len(items)

        summaries.append(
            SummaryRow(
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
                fault_masking_rate=fault_masking_rate(voter_mode, full_threshold, seed),
                high_fault_rejection_rate=high_fault_rejection_rate(voter_mode, full_threshold),
                boundary_accept_rate=boundary_accept_rate(voter_mode, full_threshold),
                high_adjacent_false_accept_rate=high_adjacent_false_accept_rate(voter_mode, full_threshold),
                estimated_logic_cost_score=LOGIC_COST_SCORE[voter_mode],
            )
        )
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


def load_font(size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ):
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw_bar_chart(rows: list[SummaryRow], metric_name: str, title: str, output_path: Path, suffix: str = "") -> None:
    width = 1120
    height = 580
    margin_left = 96
    margin_right = 46
    margin_top = 78
    margin_bottom = 126
    chart_w = width - margin_left - margin_right
    chart_h = height - margin_top - margin_bottom
    image = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(image)
    title_font = load_font(24)
    label_font = load_font(14)
    small_font = load_font(12)

    values = [float(getattr(row, metric_name)) for row in rows]
    max_value = max(values) if values else 1.0
    if max_value <= 0:
        max_value = 1.0
    max_value *= 1.15

    draw.text((margin_left, 24), title, fill=(15, 23, 42), font=title_font)
    draw.line((margin_left, margin_top, margin_left, margin_top + chart_h), fill=(148, 163, 184), width=2)
    draw.line((margin_left, margin_top + chart_h, margin_left + chart_w, margin_top + chart_h), fill=(148, 163, 184), width=2)

    bar_gap = 30
    bar_w = (chart_w - bar_gap * (len(rows) + 1)) / max(1, len(rows))
    for idx, row in enumerate(rows):
        value = float(getattr(row, metric_name))
        x0 = margin_left + bar_gap + idx * (bar_w + bar_gap)
        bar_h = 0 if max_value == 0 else value / max_value * chart_h
        y0 = margin_top + chart_h - bar_h
        x1 = x0 + bar_w
        y1 = margin_top + chart_h
        draw.rectangle((x0, y0, x1, y1), fill=VOTER_COLORS[row.voter_mode])
        label = f"{value:.4f}" if value < 1 else f"{value:.2f}"
        if suffix:
            label += suffix
        draw.text((x0 + bar_w / 2, y0 - 22), label, fill=(15, 23, 42), font=small_font, anchor="mm")
        draw.text((x0 + bar_w / 2, margin_top + chart_h + 28), row.voter_label, fill=(15, 23, 42), font=label_font, anchor="mm")

    image.save(output_path)


def write_charts(rows: list[SummaryRow]) -> None:
    draw_bar_chart(rows, "avg_mae", "Low-cost segmented voter: global MAE", FIGURES_DIR / "segmented_voter_low_cost_wrap_mae.png")
    draw_bar_chart(rows, "avg_psnr", "Low-cost segmented voter: global PSNR", FIGURES_DIR / "segmented_voter_low_cost_wrap_psnr.png", " dB")
    draw_bar_chart(rows, "fault_masking_rate", "Low-cost segmented voter: single-fault masking", FIGURES_DIR / "segmented_voter_low_cost_wrap_fault.png")
    draw_bar_chart(rows, "estimated_logic_cost_score", "Low-cost segmented voter: estimated logic cost score", FIGURES_DIR / "segmented_voter_low_cost_wrap_cost_score.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="16,32,64", help="Comma-separated synthetic image sizes.")
    parser.add_argument("--dataset-dir", type=Path, default=iqe.DATASET_DIR)
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument("--full-threshold", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20260418)
    args = parser.parse_args()

    ensure_dirs()
    synthetic_sizes = tuple(int(item.strip()) for item in args.sizes.split(",") if item.strip())
    dataset_max_dim = None if args.dataset_max_dim <= 0 else args.dataset_max_dim
    image_cases = iqe.build_image_cases(synthetic_sizes, args.dataset_dir, dataset_max_dim)
    if not image_cases:
        raise SystemExit("No image cases found.")

    rows = evaluate_rows(image_cases, args.full_threshold)
    summaries = aggregate_rows(rows, args.full_threshold, args.seed)
    write_detail_csv(rows)
    write_summary_csv(summaries)
    write_charts(summaries)

    print(f"Evaluated {len(rows)} low-cost voter rows with fixed T_low={T_LOW}.")
    print(f"Wrote {DETAIL_CSV_PATH}")
    print(f"Wrote {SUMMARY_CSV_PATH}")
    for row in summaries:
        print(
            f"{row.voter_mode}: MAE={row.avg_mae:.4f}, PSNR={row.avg_psnr:.2f}, "
            f"SSIM={row.avg_ssim:.4f}, fault_mask={row.fault_masking_rate:.4f}, "
            f"boundary_accept={row.boundary_accept_rate:.4f}, "
            f"false_accept={row.high_adjacent_false_accept_rate:.4f}, "
            f"cost_score={row.estimated_logic_cost_score:.1f}"
        )


if __name__ == "__main__":
    main()
