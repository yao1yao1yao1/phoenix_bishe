#!/usr/bin/env python3

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import evaluate_image_approx as baseline_eval


ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_JSON = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta" / "seta_trigger_sweep_data.json"


@dataclass(frozen=True)
class SweepPoint:
    trigger_bit: int
    blur_mae: float
    blur_nmae_percent: float
    blur_changed_percent: float
    exhaustive_mae: float
    exhaustive_within1_percent: float
    exhaustive_mean_bias: float
    fill_fanout_targets: int
    fill_logic_depth_est: int


def seta_add(a: int, b: int, width: int = 32, approx_width: int = 8, trigger_bit: int = 7) -> int:
    trigger_pair_detect = ((a >> trigger_bit) & 1) & ((b >> trigger_bit) & 1)
    result = 0

    for bit_index in range(approx_width):
        lower_fill = 1 if (bit_index < trigger_bit and trigger_pair_detect) else 0
        sum_bit = (((a >> bit_index) & 1) | ((b >> bit_index) & 1) | lower_fill) & 1
        if sum_bit:
            result |= 1 << bit_index

    upper_mask = (1 << (width - approx_width)) - 1
    upper_sum = (((a >> approx_width) + (b >> approx_width) + trigger_pair_detect) & upper_mask)
    result |= upper_sum << approx_width

    return result & ((1 << width) - 1)


def blur_metrics(trigger_bit: int) -> tuple[float, float, float]:
    image = baseline_eval.build_test_image()
    reference = baseline_eval.box_blur_3x3(image, None)
    output: list[list[int]] = []

    for y in range(1, baseline_eval.IMAGE_HEIGHT - 1):
        row: list[int] = []
        for x in range(1, baseline_eval.IMAGE_WIDTH - 1):
            total = 0
            for ky in (-1, 0, 1):
                for kx in (-1, 0, 1):
                    total = seta_add(total, image[y + ky][x + kx], trigger_bit=trigger_bit)
            row.append((total + 4) // 9)
        output.append(row)

    metrics = baseline_eval.compute_error_metrics(reference, output)
    return (
        metrics.mae_x1000 / 1000.0,
        metrics.nmae_basis_points / 100.0,
        metrics.changed_ratio_x100 / 100.0,
    )


def exhaustive_metrics(trigger_bit: int) -> tuple[float, float, float]:
    total_pairs = 256 * 256
    total_abs_error = 0
    total_signed_error = 0
    within1_pairs = 0

    for a in range(256):
        for b in range(256):
            exact = a + b
            candidate = seta_add(a, b, width=16, approx_width=8, trigger_bit=trigger_bit)
            error = candidate - exact
            abs_error = abs(error)
            total_abs_error += abs_error
            total_signed_error += error
            if abs_error <= 1:
                within1_pairs += 1

    return (
        total_abs_error / total_pairs,
        within1_pairs * 100.0 / total_pairs,
        total_signed_error / total_pairs,
    )


def structural_metrics(trigger_bit: int) -> tuple[int, int]:
    return trigger_bit, 1 if trigger_bit > 0 else 0


def evaluate_trigger_sweep() -> list[SweepPoint]:
    points: list[SweepPoint] = []
    for trigger_bit in range(7, 2, -1):
        blur_mae, blur_nmae_percent, blur_changed_percent = blur_metrics(trigger_bit)
        exhaustive_mae, exhaustive_within1_percent, exhaustive_mean_bias = exhaustive_metrics(trigger_bit)
        fill_fanout_targets, fill_logic_depth_est = structural_metrics(trigger_bit)
        points.append(
            SweepPoint(
                trigger_bit=trigger_bit,
                blur_mae=blur_mae,
                blur_nmae_percent=blur_nmae_percent,
                blur_changed_percent=blur_changed_percent,
                exhaustive_mae=exhaustive_mae,
                exhaustive_within1_percent=exhaustive_within1_percent,
                exhaustive_mean_bias=exhaustive_mean_bias,
                fill_fanout_targets=fill_fanout_targets,
                fill_logic_depth_est=fill_logic_depth_est,
            )
        )
    return points


def main() -> None:
    points = evaluate_trigger_sweep()
    payload = {"points": [asdict(point) for point in points]}
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    for point in points:
        print(
            f"i={point.trigger_bit}: "
            f"blur_mae={point.blur_mae:.3f}, "
            f"blur_nmae={point.blur_nmae_percent:.2f}%, "
            f"ex_mae={point.exhaustive_mae:.3f}, "
            f"within1={point.exhaustive_within1_percent:.2f}%, "
            f"bias={point.exhaustive_mean_bias:.3f}, "
            f"fanout={point.fill_fanout_targets}"
        )


if __name__ == "__main__":
    main()
