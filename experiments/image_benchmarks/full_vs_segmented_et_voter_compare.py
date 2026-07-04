#!/usr/bin/env python3
"""Application-level comparison for full and segmented ET ATMR voters.

This benchmark mirrors the output style of ``segmented_voter_low_cost_wrap.py``
but focuses only on:

* ``full_32bit_voter``
* ``segmented_error_tolerant_voter``

The workload model assumes the common ATMR lane mix:

* lane0: exact adder
* lane1: CSA adder
* lane2: SETA adder

The segmented voter model intentionally follows the standalone
``segmented_error_tolerant_voter`` core semantics, where lane0 is treated as
the exact/reference lane and boundary-close detection is only applied to the
two approximate lanes.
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
DETAIL_CSV_PATH = RESULTS_DIR / "full_vs_segmented_et_voter_detail.csv"
SUMMARY_CSV_PATH = RESULTS_DIR / "full_vs_segmented_et_voter_summary.csv"

VOTER_MODES = (
    "full_32bit_voter",
    "segmented_error_tolerant_voter",
)

VOTER_LABELS = {
    "full_32bit_voter": "Full 32-bit",
    "segmented_error_tolerant_voter": "Segmented ET",
}

VOTER_COLORS = {
    "full_32bit_voter": (37, 99, 235),
    "segmented_error_tolerant_voter": (13, 148, 136),
}

DECISION_REFERENCE = 0
DECISION_MEDIAN = 1
DECISION_FALLBACK = 2
DECISION_STRICT = 3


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
    add_calls: int
    reference_decisions: int
    median_decisions: int
    fallback_decisions: int
    strict_decisions: int
    exact_outlier_decisions: int
    boundary_decisions: int
    different_pixels_vs_full: int
    total_pixels: int
    output_match_to_full_ratio: float


@dataclass(frozen=True)
class SummaryRow:
    voter_mode: str
    voter_label: str
    case_count: int
    total_add_calls: int
    avg_mae: float
    avg_nmae: float
    avg_mse: float
    avg_psnr: float
    avg_ssim: float
    avg_maxae: float
    avg_changed_ratio: float
    avg_within1_ratio: float
    fault_masking_rate: float
    workload_reference_rate: float
    workload_median_rate: float
    workload_fallback_rate: float
    workload_strict_rate: float
    workload_exact_outlier_rate: float
    workload_boundary_rate: float
    output_match_to_full_rate: float


@dataclass
class WorkloadDecisionStats:
    add_calls: int = 0
    reference_decisions: int = 0
    median_decisions: int = 0
    fallback_decisions: int = 0
    strict_decisions: int = 0
    exact_outlier_decisions: int = 0
    boundary_decisions: int = 0

    def observe(self, decision_code: int, exact_outlier: bool, boundary_hit: bool) -> None:
        self.add_calls += 1
        if decision_code == DECISION_REFERENCE:
            self.reference_decisions += 1
        elif decision_code == DECISION_MEDIAN:
            self.median_decisions += 1
        elif decision_code == DECISION_FALLBACK:
            self.fallback_decisions += 1
        elif decision_code == DECISION_STRICT:
            self.strict_decisions += 1
        else:
            raise ValueError(f"Unsupported decision code: {decision_code}")

        if exact_outlier:
            self.exact_outlier_decisions += 1
        if boundary_hit:
            self.boundary_decisions += 1


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value if value < 0x80000000 else value - 0x100000000


def high_part(value: int, low_width: int) -> int:
    return (u32(value) >> low_width) & ((1 << (32 - low_width)) - 1)


def low_part(value: int, low_width: int) -> int:
    return u32(value) & ((1 << low_width) - 1)


def low_diff_raw(lhs: int, rhs: int, low_width: int) -> int:
    return abs(low_part(lhs, low_width) - low_part(rhs, low_width))


def low_diff_wrap(lhs: int, rhs: int, low_width: int) -> int:
    modulus = 1 << low_width
    raw = low_diff_raw(lhs, rhs, low_width)
    return min(raw, modulus - raw) if raw else 0


def signed_median3(a: int, b: int, c: int) -> int:
    if (a <= b <= c) or (c <= b <= a):
        return b
    if (b <= a <= c) or (c <= a <= b):
        return a
    return c


def select_reference(reference_select: int, accurate_flags: tuple[bool, bool, bool]) -> int:
    if reference_select != 3:
        return reference_select
    for idx, is_accurate in enumerate(accurate_flags):
        if is_accurate:
            return idx
    return 0


def full_vote3(
    lane_values: tuple[int, int, int],
    accurate_flags: tuple[bool, bool, bool],
    full_threshold: int,
    reference_select: int = 3,
    strict: bool = False,
) -> tuple[int, int, bool, bool]:
    lane0, lane1, lane2 = lane_values

    if u32(lane0) == u32(lane1) or u32(lane0) == u32(lane2):
        return lane0, DECISION_REFERENCE, False, False
    if u32(lane1) == u32(lane2):
        return lane1, DECISION_REFERENCE, False, False

    ref_idx = select_reference(reference_select, accurate_flags)
    ref_value = lane_values[ref_idx]

    agree01 = abs(lane0 - lane1) <= full_threshold
    agree02 = abs(lane0 - lane2) <= full_threshold
    agree12 = abs(lane1 - lane2) <= full_threshold

    if ref_idx == 0:
        reference_pair_agrees = agree01 or agree02
    elif ref_idx == 1:
        reference_pair_agrees = agree01 or agree12
    else:
        reference_pair_agrees = agree02 or agree12

    exact_lane_outlier = not agree01 and not agree02 and agree12
    median_value = signed_median3(lane0, lane1, lane2)

    if strict:
        if exact_lane_outlier:
            return median_value, DECISION_MEDIAN, True, False
        return ref_value, DECISION_STRICT, False, False

    if reference_pair_agrees:
        return ref_value, DECISION_REFERENCE, False, False
    if agree01 or agree02 or agree12:
        return median_value, DECISION_MEDIAN, exact_lane_outlier, False
    if any(accurate_flags) and not exact_lane_outlier:
        for idx, is_accurate in enumerate(accurate_flags):
            if is_accurate:
                return lane_values[idx], DECISION_FALLBACK, False, False
    return median_value, DECISION_MEDIAN, exact_lane_outlier, False


def segmented_et_vote3(
    lane_values: tuple[int, int, int],
    t_low: int,
    t_wrap: int,
    low_width: int,
    reference_select: int = 3,
    strict: bool = False,
) -> tuple[int, int, bool, bool]:
    lane0, lane1, lane2 = lane_values
    accurate_flags = (True, False, False)
    ref_idx = select_reference(reference_select, accurate_flags)
    reference_lane = lane_values[ref_idx]

    high_equal_01 = high_part(lane0, low_width) == high_part(lane1, low_width)
    high_equal_02 = high_part(lane0, low_width) == high_part(lane2, low_width)
    high_equal_12 = high_part(lane1, low_width) == high_part(lane2, low_width)

    low_diff_01 = low_diff_raw(lane0, lane1, low_width)
    low_diff_02 = low_diff_raw(lane0, lane2, low_width)
    low_diff_12 = low_diff_raw(lane1, lane2, low_width)
    high_diff_12 = abs(high_part(lane1, low_width) - high_part(lane2, low_width))
    low_wrap_12 = low_diff_wrap(lane1, lane2, low_width)

    seg_01 = high_equal_01 and low_diff_01 <= t_low
    seg_02 = high_equal_02 and low_diff_02 <= t_low
    seg_12 = high_equal_12 and low_diff_12 <= t_low
    boundary_12 = high_diff_12 <= 1 and low_wrap_12 <= t_wrap

    median_value = signed_median3(lane0, lane1, lane2)

    if seg_01 or seg_02:
        return lane0, DECISION_REFERENCE, False, False
    if seg_12:
        return median_value, DECISION_MEDIAN, True, False
    if boundary_12:
        return median_value, DECISION_MEDIAN, True, True
    if strict:
        return reference_lane, DECISION_STRICT, False, False
    return lane0, DECISION_FALLBACK, False, False


@lru_cache(maxsize=524288)
def voter_add32_decision_cached(
    lhs: int,
    rhs: int,
    voter_mode: str,
    full_threshold: int,
    t_low: int,
    t_wrap: int,
    low_width: int,
    csa_error_control: int,
) -> tuple[int, int, bool, bool]:
    lane_values = (
        iqe.exact_add32(lhs, rhs),
        iqe.csa_add32(lhs, rhs, csa_error_control),
        iqe.seta_add32(lhs, rhs),
    )
    if voter_mode == "full_32bit_voter":
        return full_vote3(lane_values, (True, False, False), full_threshold)
    if voter_mode == "segmented_error_tolerant_voter":
        return segmented_et_vote3(lane_values, t_low, t_wrap, low_width)
    raise ValueError(f"Unsupported voter mode: {voter_mode}")


def make_tracked_add_func(
    voter_mode: str,
    full_threshold: int,
    t_low: int,
    t_wrap: int,
    low_width: int,
    csa_error_control: int,
    stats: WorkloadDecisionStats,
) -> Callable[[int, int], int]:
    def add_func(lhs: int, rhs: int) -> int:
        vote, decision_code, exact_outlier, boundary_hit = voter_add32_decision_cached(
            lhs,
            rhs,
            voter_mode,
            full_threshold,
            t_low,
            t_wrap,
            low_width,
            csa_error_control,
        )
        stats.observe(decision_code, exact_outlier, boundary_hit)
        return vote

    return add_func


def pixel_difference_count(lhs: list[list[int]], rhs: list[list[int]]) -> int:
    return sum(1 for row_l, row_r in zip(lhs, rhs) for px_l, px_r in zip(row_l, row_r) if px_l != px_r)


def evaluate_rows(
    image_cases: list[iqe.ImageCase],
    full_threshold: int,
    t_low: int,
    t_wrap: int,
    low_width: int,
    csa_error_control: int,
) -> list[DetailRow]:
    rows: list[DetailRow] = []
    exact_mode = iqe.MODE_BY_NAME["exact"]

    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference = iqe.run_benchmark(image_case.pixels, benchmark, exact_mode)
            candidate_by_voter: dict[str, list[list[int]]] = {}
            stats_by_voter: dict[str, WorkloadDecisionStats] = {}

            for voter_mode in VOTER_MODES:
                stats = WorkloadDecisionStats()
                candidate = svc.run_benchmark_with_add(
                    image_case.pixels,
                    benchmark,
                    make_tracked_add_func(
                        voter_mode,
                        full_threshold,
                        t_low,
                        t_wrap,
                        low_width,
                        csa_error_control,
                        stats,
                    ),
                )
                candidate_by_voter[voter_mode] = candidate
                stats_by_voter[voter_mode] = stats

            full_output = candidate_by_voter["full_32bit_voter"]
            total_pixels = len(reference) * len(reference[0])

            for voter_mode in VOTER_MODES:
                candidate = candidate_by_voter[voter_mode]
                stats = stats_by_voter[voter_mode]
                metrics = iqe.compute_metrics(reference, candidate)
                different_pixels_vs_full = pixel_difference_count(candidate, full_output)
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
                        add_calls=stats.add_calls,
                        reference_decisions=stats.reference_decisions,
                        median_decisions=stats.median_decisions,
                        fallback_decisions=stats.fallback_decisions,
                        strict_decisions=stats.strict_decisions,
                        exact_outlier_decisions=stats.exact_outlier_decisions,
                        boundary_decisions=stats.boundary_decisions,
                        different_pixels_vs_full=different_pixels_vs_full,
                        total_pixels=total_pixels,
                        output_match_to_full_ratio=1.0 - (different_pixels_vs_full / total_pixels if total_pixels else 0.0),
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


def fault_masking_rate(
    voter_mode: str,
    full_threshold: int,
    t_low: int,
    t_wrap: int,
    low_width: int,
    csa_error_control: int,
    seed: int,
) -> float:
    fault_bits = (0, 3, 7, 8, 16, 31)
    vectors = synthetic_fault_vectors(512, seed)
    total = 0
    masked = 0
    for lhs, rhs in vectors:
        golden = iqe.exact_add32(lhs, rhs)
        healthy_lanes = [
            iqe.exact_add32(lhs, rhs),
            iqe.csa_add32(lhs, rhs, csa_error_control),
            iqe.seta_add32(lhs, rhs),
        ]
        for lane_idx in range(3):
            for bit_idx in fault_bits:
                faulty_lanes = list(healthy_lanes)
                faulty_lanes[lane_idx] = s32(u32(faulty_lanes[lane_idx]) ^ (1 << bit_idx))
                if voter_mode == "full_32bit_voter":
                    voted, _, _, _ = full_vote3(tuple(faulty_lanes), (True, False, False), full_threshold)
                else:
                    voted, _, _, _ = segmented_et_vote3(tuple(faulty_lanes), t_low, t_wrap, low_width)
                total += 1
                if u32(voted) == u32(golden):
                    masked += 1
    return masked / total if total else 0.0


def aggregate_rows(
    rows: list[DetailRow],
    full_threshold: int,
    t_low: int,
    t_wrap: int,
    low_width: int,
    csa_error_control: int,
    seed: int,
) -> list[SummaryRow]:
    summaries: list[SummaryRow] = []

    for voter_mode in VOTER_MODES:
        items = [row for row in rows if row.voter_mode == voter_mode]
        total_add_calls = sum(item.add_calls for item in items)
        total_pixels = sum(item.total_pixels for item in items)
        total_different_pixels = sum(item.different_pixels_vs_full for item in items)

        def mean(selector: Callable[[DetailRow], float]) -> float:
            return sum(selector(item) for item in items) / len(items)

        def rate(total: int) -> float:
            return total / total_add_calls if total_add_calls else 0.0

        summaries.append(
            SummaryRow(
                voter_mode=voter_mode,
                voter_label=VOTER_LABELS[voter_mode],
                case_count=len(items),
                total_add_calls=total_add_calls,
                avg_mae=mean(lambda item: item.mae),
                avg_nmae=mean(lambda item: item.nmae),
                avg_mse=mean(lambda item: item.mse),
                avg_psnr=mean(lambda item: item.psnr if math.isfinite(item.psnr) else 80.0),
                avg_ssim=mean(lambda item: item.ssim),
                avg_maxae=mean(lambda item: float(item.maxae)),
                avg_changed_ratio=mean(lambda item: item.changed_ratio),
                avg_within1_ratio=mean(lambda item: item.within1_ratio),
                fault_masking_rate=fault_masking_rate(
                    voter_mode,
                    full_threshold,
                    t_low,
                    t_wrap,
                    low_width,
                    csa_error_control,
                    seed,
                ),
                workload_reference_rate=rate(sum(item.reference_decisions for item in items)),
                workload_median_rate=rate(sum(item.median_decisions for item in items)),
                workload_fallback_rate=rate(sum(item.fallback_decisions for item in items)),
                workload_strict_rate=rate(sum(item.strict_decisions for item in items)),
                workload_exact_outlier_rate=rate(sum(item.exact_outlier_decisions for item in items)),
                workload_boundary_rate=rate(sum(item.boundary_decisions for item in items)),
                output_match_to_full_rate=1.0 - (total_different_pixels / total_pixels if total_pixels else 0.0),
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
    width = 960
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

    values = [float(getattr(row, metric_name)) for row in rows]
    max_value = max(values) if values else 1.0
    if max_value <= 0:
        max_value = 1.0
    max_value *= 1.15

    draw.text((margin_left, 24), title, fill=(15, 23, 42), font=title_font)
    draw.line((margin_left, margin_top, margin_left, margin_top + chart_h), fill=(148, 163, 184), width=2)
    draw.line((margin_left, margin_top + chart_h, margin_left + chart_w, margin_top + chart_h), fill=(148, 163, 184), width=2)

    bar_gap = 34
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
    draw_bar_chart(
        rows,
        "avg_mae",
        "Full vs segmented ET voter: global MAE",
        FIGURES_DIR / "full_vs_segmented_et_voter_mae.png",
    )
    draw_bar_chart(
        rows,
        "avg_psnr",
        "Full vs segmented ET voter: global PSNR",
        FIGURES_DIR / "full_vs_segmented_et_voter_psnr.png",
        " dB",
    )
    draw_bar_chart(
        rows,
        "fault_masking_rate",
        "Full vs segmented ET voter: synthetic single-fault masking",
        FIGURES_DIR / "full_vs_segmented_et_voter_fault.png",
    )
    draw_bar_chart(
        rows,
        "workload_boundary_rate",
        "Full vs segmented ET voter: workload boundary-trigger share",
        FIGURES_DIR / "full_vs_segmented_et_voter_boundary.png",
    )


def parse_int(value: str) -> int:
    return int(value, 0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="16,32,64", help="Comma-separated synthetic image sizes.")
    parser.add_argument("--dataset-dir", type=Path, default=iqe.DATASET_DIR)
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument("--full-threshold", type=int, default=8)
    parser.add_argument("--t-low", type=int, default=8)
    parser.add_argument("--t-wrap", type=int, default=8)
    parser.add_argument("--low-width", type=int, default=8)
    parser.add_argument("--csa-error-control", type=parse_int, default=0x00)
    parser.add_argument("--seed", type=int, default=20260506)
    args = parser.parse_args()

    ensure_dirs()
    synthetic_sizes = tuple(int(item.strip()) for item in args.sizes.split(",") if item.strip())
    dataset_max_dim = None if args.dataset_max_dim <= 0 else args.dataset_max_dim
    image_cases = iqe.build_image_cases(synthetic_sizes, args.dataset_dir, dataset_max_dim)
    if not image_cases:
        raise SystemExit("No image cases found.")

    rows = evaluate_rows(
        image_cases=image_cases,
        full_threshold=args.full_threshold,
        t_low=args.t_low,
        t_wrap=args.t_wrap,
        low_width=args.low_width,
        csa_error_control=args.csa_error_control,
    )
    summaries = aggregate_rows(
        rows=rows,
        full_threshold=args.full_threshold,
        t_low=args.t_low,
        t_wrap=args.t_wrap,
        low_width=args.low_width,
        csa_error_control=args.csa_error_control,
        seed=args.seed,
    )
    write_detail_csv(rows)
    write_summary_csv(summaries)
    write_charts(summaries)

    print(
        "Lane config: lane0=exact lane1=CSA(error_control=0x{0:02X}) lane2=SETA "
        "full_threshold={1} t_low={2} t_wrap={3}".format(
            args.csa_error_control & 0xFF,
            args.full_threshold,
            args.t_low,
            args.t_wrap,
        )
    )
    print(f"Evaluated {len(rows)} voter/image/benchmark rows.")
    print(f"Wrote {DETAIL_CSV_PATH}")
    print(f"Wrote {SUMMARY_CSV_PATH}")
    for row in summaries:
        print(
            f"{row.voter_mode}: MAE={row.avg_mae:.4f}, PSNR={row.avg_psnr:.2f}, "
            f"SSIM={row.avg_ssim:.4f}, fault_mask={row.fault_masking_rate:.4f}, "
            f"decision_ref={row.workload_reference_rate:.4f}, decision_median={row.workload_median_rate:.4f}, "
            f"decision_fallback={row.workload_fallback_rate:.4f}, "
            f"boundary_rate={row.workload_boundary_rate:.6f}, match_to_full={row.output_match_to_full_rate:.4f}"
        )


if __name__ == "__main__":
    main()
