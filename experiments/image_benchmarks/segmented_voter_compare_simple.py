#!/usr/bin/env python3
"""Simple image-quality comparison for full voter and original segmented voter."""

from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from experiments.image_benchmarks import image_workload_quality_eval as iqe
from experiments.image_benchmarks import segmented_voter_compare as svc


RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results"
FIGURES_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "figures"
DETAIL_CSV_PATH = RESULTS_DIR / "segmented_voter_simple_detail.csv"
SUMMARY_CSV_PATH = RESULTS_DIR / "segmented_voter_simple_summary.csv"

VOTER_MODES = (
    "full_32bit_voter",
    "segmented_voter",
    "high_only_voter",
    "low_only_voter",
)


@dataclass(frozen=True)
class SimpleSummaryRow:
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


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def high_fault_rejection_rate(voter_mode: str, full_threshold: int, low_threshold: int) -> float:
    cases = [
        (0x00000103, 0x00000403, 0x00000104),
        (0x00000120, 0x00010120, 0x00000125),
        (0x000000FF, 0x000200FF, 0x00000100),
        (0x00001008, 0x00001308, 0x0000100A),
        (0xFFFFFFFF, 0x00000001, 0x00000020),
    ]
    rejected = 0
    for lane0, lane1, lane2 in cases:
        lane0_s = svc.s32(lane0)
        lane1_s = svc.s32(lane1)
        lane2_s = svc.s32(lane2)
        fault_pair_agrees = svc.pair_agrees(lane0_s, lane1_s, voter_mode, full_threshold, low_threshold)
        voted = svc.vote3(
            (lane0_s, lane1_s, lane2_s),
            (True, False, False),
            voter_mode,
            full_threshold,
            low_threshold,
            reference_select=3,
            strict=False,
        )
        if (not fault_pair_agrees) and svc.u32(voted) == svc.u32(lane0_s):
            rejected += 1
    return rejected / len(cases)


def aggregate_rows(
    rows: list[svc.VoterMetricRow],
    full_threshold: int,
    low_threshold: int,
    seed: int,
) -> list[SimpleSummaryRow]:
    summaries: list[SimpleSummaryRow] = []
    for voter_mode in VOTER_MODES:
        items = [row for row in rows if row.mode == voter_mode] if hasattr(rows[0], "mode") else []
        if not items:
            items = [row for row in rows if row.voter_mode == voter_mode]

        def mean(selector: Callable[[svc.VoterMetricRow], float]) -> float:
            return sum(selector(item) for item in items) / len(items)

        summaries.append(
            SimpleSummaryRow(
                voter_mode=voter_mode,
                voter_label=svc.VOTER_LABELS[voter_mode],
                case_count=len(items),
                avg_mae=mean(lambda item: item.mae),
                avg_nmae=mean(lambda item: item.nmae),
                avg_mse=mean(lambda item: item.mse),
                avg_psnr=mean(lambda item: item.psnr if math.isfinite(item.psnr) else 80.0),
                avg_ssim=mean(lambda item: item.ssim),
                avg_maxae=mean(lambda item: float(item.maxae)),
                avg_changed_ratio=mean(lambda item: item.changed_ratio),
                avg_within1_ratio=mean(lambda item: item.within1_ratio),
                fault_masking_rate=svc.fault_masking_rate(voter_mode, full_threshold, low_threshold, seed),
                high_fault_rejection_rate=high_fault_rejection_rate(voter_mode, full_threshold, low_threshold),
            )
        )
    return summaries


def write_detail_csv(rows: list[svc.VoterMetricRow]) -> None:
    with DETAIL_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(svc.VoterMetricRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def write_summary_csv(rows: list[SimpleSummaryRow]) -> None:
    with SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SimpleSummaryRow.__dataclass_fields__.keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def write_charts(rows: list[SimpleSummaryRow]) -> None:
    svc.draw_bar_chart(rows, "avg_mae", "Simple segmented voter comparison: MAE", FIGURES_DIR / "segmented_voter_simple_mae.png")
    svc.draw_bar_chart(rows, "avg_psnr", "Simple segmented voter comparison: PSNR", FIGURES_DIR / "segmented_voter_simple_psnr.png", " dB")
    svc.draw_bar_chart(rows, "avg_ssim", "Simple segmented voter comparison: SSIM", FIGURES_DIR / "segmented_voter_simple_ssim.png")
    svc.draw_bar_chart(rows, "fault_masking_rate", "Simple segmented voter comparison: fault masking", FIGURES_DIR / "segmented_voter_simple_fault_masking.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="16,32,64")
    parser.add_argument("--dataset-dir", type=Path, default=iqe.DATASET_DIR)
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument("--full-threshold", type=int, default=8)
    parser.add_argument("--low-threshold", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20260418)
    args = parser.parse_args()

    ensure_dirs()
    sizes = tuple(int(item.strip()) for item in args.sizes.split(",") if item.strip())
    dataset_max_dim = None if args.dataset_max_dim <= 0 else args.dataset_max_dim
    image_cases = iqe.build_image_cases(sizes, args.dataset_dir, dataset_max_dim)
    if not image_cases:
        raise SystemExit("No image cases found.")

    rows = svc.evaluate_rows(image_cases, args.full_threshold, args.low_threshold)
    rows = [row for row in rows if row.voter_mode in VOTER_MODES]
    summaries = aggregate_rows(rows, args.full_threshold, args.low_threshold, args.seed)
    write_detail_csv(rows)
    write_summary_csv(summaries)
    write_charts(summaries)

    print(f"Evaluated {len(rows)} simple voter rows with T_low fixed at {args.low_threshold}.")
    print(f"Wrote {DETAIL_CSV_PATH}")
    print(f"Wrote {SUMMARY_CSV_PATH}")
    for row in summaries:
        print(
            f"{row.voter_mode}: MAE={row.avg_mae:.4f}, PSNR={row.avg_psnr:.2f}, "
            f"SSIM={row.avg_ssim:.4f}, fault_mask={row.fault_masking_rate:.4f}, "
            f"high_reject={row.high_fault_rejection_rate:.4f}"
        )


if __name__ == "__main__":
    main()
