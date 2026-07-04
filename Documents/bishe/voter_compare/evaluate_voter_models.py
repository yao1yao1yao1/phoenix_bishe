#!/usr/bin/env python3
"""Host-side workload comparison for the full and segmented ATMR voters."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from experiments.image_benchmarks import image_workload_quality_eval as iqe

COMPARE_DIR = ROOT_DIR / "Documents" / "bishe" / "voter_compare"
RESULTS_DIR = COMPARE_DIR / "results"
JSON_PATH = RESULTS_DIR / "workload_metrics.json"

THRESHOLD = 8
LOW_WIDTH = 8


@dataclass(frozen=True)
class WorkloadMetric:
    voter: str
    workload: str
    image: str
    mae: float
    nmae: float
    psnr: float
    ssim: float
    maxae: int
    changed_pixels: int
    pixels_within_1lsb: int
    total_pixels: int


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value if value < 0x80000000 else value - 0x100000000


def signed_median3(a: int, b: int, c: int) -> int:
    if (s32(a) >= s32(b) and s32(a) <= s32(c)) or (s32(a) <= s32(b) and s32(a) >= s32(c)):
        return u32(a)
    if (s32(b) >= s32(a) and s32(b) <= s32(c)) or (s32(b) <= s32(a) and s32(b) >= s32(c)):
        return u32(b)
    return u32(c)


def select_reference(accurate_flags: tuple[bool, bool, bool], reference_select: int) -> int:
    if reference_select != 3:
        return reference_select
    for idx, flag in enumerate(accurate_flags):
        if flag:
            return idx
    return 0


def full_vote_model(
    lane_values: tuple[int, int, int],
    accurate_flags: tuple[bool, bool, bool],
    threshold: int = THRESHOLD,
    reference_select: int = 3,
    strict: bool = False,
) -> int:
    lane0, lane1, lane2 = [u32(value) for value in lane_values]

    if lane0 == lane1 or lane0 == lane2:
        return lane0
    if lane1 == lane2:
        return lane1

    diff01 = abs(s32(lane0) - s32(lane1))
    diff02 = abs(s32(lane0) - s32(lane2))
    diff12 = abs(s32(lane1) - s32(lane2))

    agree01 = diff01 <= threshold
    agree02 = diff02 <= threshold
    agree12 = diff12 <= threshold

    any_accurate = any(accurate_flags)
    single_exact_0 = accurate_flags == (True, False, False)
    single_exact_1 = accurate_flags == (False, True, False)
    single_exact_2 = accurate_flags == (False, False, True)

    ref_idx = select_reference(accurate_flags, reference_select)
    ref_value = (lane0, lane1, lane2)[ref_idx]

    if ref_idx == 0:
        reference_pair_agrees = agree01 or agree02
    elif ref_idx == 1:
        reference_pair_agrees = agree01 or agree12
    else:
        reference_pair_agrees = agree02 or agree12

    accurate_fallback = lane0 if accurate_flags[0] else lane1 if accurate_flags[1] else lane2 if accurate_flags[2] else ref_value
    median = signed_median3(lane0, lane1, lane2)

    exact_lane_outlier = (
        (single_exact_0 and not agree01 and not agree02 and agree12)
        or (single_exact_1 and not agree01 and not agree12 and agree02)
        or (single_exact_2 and not agree02 and not agree12 and agree01)
    )

    reference_lane_is_exact_outlier = (
        (single_exact_0 and ref_idx == 0 and exact_lane_outlier)
        or (single_exact_1 and ref_idx == 1 and exact_lane_outlier)
        or (single_exact_2 and ref_idx == 2 and exact_lane_outlier)
    )

    if strict:
        return median if reference_lane_is_exact_outlier else ref_value
    if reference_pair_agrees:
        return ref_value
    if agree01 or agree02 or agree12:
        return median
    if any_accurate and not exact_lane_outlier:
        return accurate_fallback
    return median


def segmented_vote_model(
    lane_values: tuple[int, int, int],
    accurate_flags: tuple[bool, bool, bool],
    threshold: int = THRESHOLD,
    reference_select: int = 3,
    strict: bool = False,
) -> int:
    lane0, lane1, lane2 = [u32(value) for value in lane_values]
    highs = (lane0 >> LOW_WIDTH, lane1 >> LOW_WIDTH, lane2 >> LOW_WIDTH)
    lows = (lane0 & 0xFF, lane1 & 0xFF, lane2 & 0xFF)

    def low_diff(i: int, j: int) -> int:
        return abs(lows[i] - lows[j])

    def low_wrap(i: int, j: int) -> int:
        direct = low_diff(i, j)
        return min(direct, 256 - direct)

    def seg_agree(i: int, j: int) -> bool:
        return highs[i] == highs[j] and low_diff(i, j) <= threshold

    def boundary(i: int, j: int) -> bool:
        return abs(highs[i] - highs[j]) <= 1 and low_wrap(i, j) <= threshold

    seg01 = seg_agree(0, 1)
    seg02 = seg_agree(0, 2)
    seg12 = seg_agree(1, 2)
    b01 = boundary(0, 1)
    b02 = boundary(0, 2)
    b12 = boundary(1, 2)

    any_accurate = any(accurate_flags)
    single_exact_0 = accurate_flags == (True, False, False)
    single_exact_1 = accurate_flags == (False, True, False)
    single_exact_2 = accurate_flags == (False, False, True)
    single_exact = single_exact_0 or single_exact_1 or single_exact_2

    ref_idx = select_reference(accurate_flags, reference_select)
    ref_value = (lane0, lane1, lane2)[ref_idx]
    accurate_fallback = lane0 if accurate_flags[0] else lane1 if accurate_flags[1] else lane2 if accurate_flags[2] else lane0
    median = signed_median3(lane0, lane1, lane2)

    if ref_idx == 0:
        structural_reference_agrees = seg01 or seg02 or b01 or b02
    elif ref_idx == 1:
        structural_reference_agrees = seg01 or seg12 or b01 or b12
    else:
        structural_reference_agrees = seg02 or seg12 or b02 or b12

    any_structural_pair_agrees = seg01 or seg02 or seg12 or b01 or b02 or b12

    exact_lane_outlier = (
        (single_exact_0 and not seg01 and not seg02 and (seg12 or b12))
        or (single_exact_1 and not seg01 and not seg12 and (seg02 or b02))
        or (single_exact_2 and not seg02 and not seg12 and (seg01 or b01))
    )

    if single_exact:
        if (single_exact_0 and (seg01 or seg02)) or (single_exact_1 and (seg01 or seg12)) or (single_exact_2 and (seg02 or seg12)):
            return accurate_fallback if ref_idx == select_reference(accurate_flags, 3) else ref_value
        if exact_lane_outlier:
            return median
        if strict:
            return ref_value
        return accurate_fallback

    if not any_accurate:
        if structural_reference_agrees:
            return ref_value
        if any_structural_pair_agrees:
            return median
        if strict:
            return ref_value
        return median

    if structural_reference_agrees:
        return ref_value
    if any_structural_pair_agrees:
        return median
    if strict:
        return ref_value
    return accurate_fallback


def make_add_func(voter: str) -> Callable[[int, int], int]:
    def add(lhs: int, rhs: int) -> int:
        lane_values = (
            iqe.exact_add32(lhs, rhs),
            iqe.csa_add32(lhs, rhs, 0xFF),
            iqe.seta_add32(lhs, rhs),
        )
        if voter == "full_32bit_voter":
            return full_vote_model(lane_values, (True, False, False))
        return segmented_vote_model(lane_values, (True, False, False))

    return add


def workload_cases() -> list[tuple[str, str, list[list[int]]]]:
    return [
        ("gradient_16", "gradient", iqe.make_gradient(16)),
        ("checkerboard_16", "checkerboard", iqe.make_checkerboard(16)),
        ("noise_16", "noise", iqe.make_random_noise(16)),
    ]


def apply_convolution_with_add(
    image: list[list[int]],
    kernel: tuple[tuple[int, ...], ...],
    divisor: int,
    add_func: Callable[[int, int], int],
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
            acc = iqe.round_div_signed(acc, divisor)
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
            magnitude = add_func(abs(gx), abs(gy))
            row.append(iqe.clamp_u8(magnitude))
        output.append(row)
    return output


def run_workload(workload: str, image: list[list[int]], add_func: Callable[[int, int], int]) -> list[list[int]]:
    if workload == "box_blur_3x3":
        return apply_convolution_with_add(
            image,
            kernel=((1, 1, 1), (1, 1, 1), (1, 1, 1)),
            divisor=9,
            add_func=add_func,
        )
    if workload == "gaussian_blur_3x3":
        return apply_convolution_with_add(
            image,
            kernel=((1, 2, 1), (2, 4, 2), (1, 2, 1)),
            divisor=16,
            add_func=add_func,
        )
    if workload == "sobel_edge":
        return apply_sobel_with_add(image, add_func)
    raise ValueError(f"Unsupported workload: {workload}")


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    workloads = ("box_blur_3x3", "gaussian_blur_3x3", "sobel_edge")
    metrics: list[WorkloadMetric] = []

    for workload in workloads:
        for image_name, _, image in workload_cases():
            reference = run_workload(workload, image, lambda lhs, rhs: iqe.exact_add32(lhs, rhs))
            for voter in ("full_32bit_voter", "segmented_error_tolerant_voter"):
                candidate = run_workload(workload, image, make_add_func(voter))
                result = iqe.compute_metrics(reference, candidate)
                total_pixels = len(reference) * len(reference[0])
                metrics.append(
                    WorkloadMetric(
                        voter=voter,
                        workload=workload,
                        image=image_name,
                        mae=float(result["mae"]),
                        nmae=float(result["nmae"]),
                        psnr=float(result["psnr"]),
                        ssim=float(result["ssim"]),
                        maxae=int(result["maxae"]),
                        changed_pixels=int(round(float(result["changed_ratio"]) * total_pixels)),
                        pixels_within_1lsb=int(round(float(result["within1_ratio"]) * total_pixels)),
                        total_pixels=total_pixels,
                    )
                )

    summary: list[dict[str, object]] = []
    for voter in ("full_32bit_voter", "segmented_error_tolerant_voter"):
        for workload in workloads:
            rows = [row for row in metrics if row.voter == voter and row.workload == workload]
            summary.append(
                {
                    "voter": voter,
                    "workload": workload,
                    "cases": len(rows),
                    "mae": sum(row.mae for row in rows) / len(rows),
                    "nmae": sum(row.nmae for row in rows) / len(rows),
                    "psnr": sum(row.psnr for row in rows) / len(rows),
                    "ssim": sum(row.ssim for row in rows) / len(rows),
                    "maxae": max(row.maxae for row in rows),
                    "changed_pixels": sum(row.changed_pixels for row in rows),
                    "pixels_within_1lsb": sum(row.pixels_within_1lsb for row in rows),
                    "total_pixels": sum(row.total_pixels for row in rows),
                }
            )

    payload = {
        "note": (
            "Host-side behavioral model only. Exact/CSA/SETA lane arithmetic reuses repository Python models, "
            "while voter logic is replayed in Python to approximate RTL decision trends."
        ),
        "threshold": THRESHOLD,
        "lane_config": "lane0 exact, lane1 CSA-safe, lane2 SETA, ref=auto, strict=0",
        "metrics": [asdict(row) for row in metrics],
        "summary": summary,
    }

    with JSON_PATH.open("w", encoding="utf-8") as fp:
        json.dump(payload, fp, indent=2)

    for row in summary:
        print(
            "WORKLOAD_RESULT voter={voter} workload={workload} mae={mae:.6f} nmae={nmae:.6f} "
            "psnr={psnr:.4f} ssim={ssim:.6f} maxae={maxae} changed_pixels={changed_pixels} "
            "pixels_within_1lsb={pixels_within_1lsb} total_pixels={total_pixels}".format(**row)
        )


if __name__ == "__main__":
    main()
