#!/usr/bin/env python3

from __future__ import annotations

from dataclasses import dataclass

import evaluate_image_approx as baseline_eval


@dataclass(frozen=True)
class ComparisonProfile:
    name: str
    circuit: str
    alucsr_hex: str


@dataclass
class SignedErrorStats:
    mean_error_x1000: int
    positive_pixels: int
    negative_pixels: int
    zero_pixels: int
    min_error: int
    max_error: int


@dataclass
class ComparisonResult:
    profile: ComparisonProfile
    metrics: baseline_eval.ErrorMetrics
    signed_stats: SignedErrorStats


COMPARISON_PROFILES = [
    ComparisonProfile("aggressive", "CSA", "0x1"),
    ComparisonProfile("medium", "CSA", "0xf9"),
    ComparisonProfile("conservative", "CSA", "0x7f9"),
    ComparisonProfile("seta_legacy", "SETA_LEGACY", "0x3"),
    ComparisonProfile("seta", "SETA", "0x3"),
]


def parse_alucsr(alucsr_hex: str) -> int:
    return int(alucsr_hex, 16)


def legacy_seta_add(a: int, b: int, width: int = 32, approx_width: int = 8) -> int:
    # Preserve the original repository-side SETA-inspired behavior so we can
    # compare the revised paper-style trigger logic against the previous model.
    pair_detect = [((a >> bit_index) & 1) & ((b >> bit_index) & 1) for bit_index in range(approx_width)]
    result = 0

    # Approximate part: OR is used by default, and any detected higher-order
    # pair (A=B=1) forces all lower bits to 1.
    for bit_index in range(approx_width):
        lower_fill = 1 if any(pair_detect[fill_index] for fill_index in range(bit_index + 1, approx_width)) else 0
        sum_bit = (((a >> bit_index) & 1) | ((b >> bit_index) & 1) | lower_fill) & 1
        if sum_bit:
            result |= 1 << bit_index

    # Exact part: use the simplified carry estimate from the boundary bit, just
    # like the current Verilog seta_adder implementation.
    carry_estimate = pair_detect[approx_width - 1]
    upper_mask = (1 << (width - approx_width)) - 1
    upper_sum = (((a >> approx_width) + (b >> approx_width) + carry_estimate) & upper_mask)
    result |= upper_sum << approx_width

    return result & ((1 << width) - 1)


def seta_add(a: int, b: int, width: int = 32, approx_width: int = 8, trigger_bit: int | None = None) -> int:
    # Mirror the revised RTL implementation of seta_adder: only one trigger bit
    # i is checked, and if A[i] = B[i] = 1, the lower bits below i are filled
    # with 1 while the upper part receives the simplified carry estimate.
    if trigger_bit is None:
        trigger_bit = approx_width - 1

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


def add_with_profile(a: int, b: int, profile: ComparisonProfile) -> int:
    if profile.circuit == "SETA":
        return seta_add(a, b)
    if profile.circuit == "SETA_LEGACY":
        return legacy_seta_add(a, b)
    return baseline_eval.approximate_add(a, b, parse_alucsr(profile.alucsr_hex))


def box_blur_for_profile(
    image: list[list[int]],
    profile: ComparisonProfile,
) -> list[list[int]]:
    output: list[list[int]] = []
    for y in range(1, baseline_eval.IMAGE_HEIGHT - 1):
        row: list[int] = []
        for x in range(1, baseline_eval.IMAGE_WIDTH - 1):
            total = 0
            for ky in (-1, 0, 1):
                for kx in (-1, 0, 1):
                    total = add_with_profile(total, image[y + ky][x + kx], profile)
            row.append((total + 4) // 9)
        output.append(row)
    return output


def compute_signed_error_stats(
    reference: list[list[int]],
    candidate: list[list[int]],
) -> SignedErrorStats:
    errors = [
        candidate[row_index][col_index] - reference[row_index][col_index]
        for row_index in range(len(reference))
        for col_index in range(len(reference[0]))
    ]

    return SignedErrorStats(
        mean_error_x1000=(sum(errors) * 1000) // len(errors),
        positive_pixels=sum(1 for error in errors if error > 0),
        negative_pixels=sum(1 for error in errors if error < 0),
        zero_pixels=sum(1 for error in errors if error == 0),
        min_error=min(errors),
        max_error=max(errors),
    )


def evaluate_profiles() -> tuple[list[list[int]], list[list[int]], list[ComparisonResult]]:
    image = baseline_eval.build_test_image()
    reference = baseline_eval.box_blur_3x3(image, None)
    results: list[ComparisonResult] = []

    for profile in COMPARISON_PROFILES:
        candidate = box_blur_for_profile(image, profile)
        results.append(
            ComparisonResult(
                profile=profile,
                metrics=baseline_eval.compute_error_metrics(reference, candidate),
                signed_stats=compute_signed_error_stats(reference, candidate),
            )
        )

    return image, reference, results


def format_mean_error(mean_error_x1000: int) -> str:
    return f"{mean_error_x1000 / 1000:.3f}"


def main() -> None:
    image, reference, results = evaluate_profiles()
    pixels = len(reference) * len(reference[0])

    print("phoeniX Host-Side SETA Comparison Evaluator")
    print(f"Input image: {baseline_eval.IMAGE_WIDTH}x{baseline_eval.IMAGE_HEIGHT} synthetic grayscale pattern")
    print(f"Kernel: 3x3 box blur, output pixels: {pixels}")
    print(
        "Acceptance threshold: "
        f"MAE <= {baseline_eval.format_scaled_3(baseline_eval.BLUR_THRESHOLD.mae_x1000_limit)}, "
        f"NMAE <= {baseline_eval.format_percent_x100(baseline_eval.BLUR_THRESHOLD.nmae_basis_points_limit)}%, "
        f"MaxAE <= {baseline_eval.BLUR_THRESHOLD.max_abs_error_limit}, "
        f"Changed <= {baseline_eval.format_percent_x100(baseline_eval.BLUR_THRESHOLD.changed_ratio_x100_limit)}%"
    )
    print()

    for result in results:
        within_1_ratio = (result.metrics.pixels_within_1 * 10000) // pixels
        print(
            f"Profile {result.profile.name} "
            f"(circuit = {result.profile.circuit}, alucsr = {result.profile.alucsr_hex})"
        )
        print(f"  MAE = {baseline_eval.format_scaled_3(result.metrics.mae_x1000)} gray levels")
        print(f"  NMAE = {baseline_eval.format_percent_x100(result.metrics.nmae_basis_points)}% of full scale")
        print(f"  MaxAE = {result.metrics.max_abs_error} gray levels")
        print(f"  Changed pixels = {baseline_eval.format_percent_x100(result.metrics.changed_ratio_x100)}%")
        print(f"  Pixels within 1 LSB = {baseline_eval.format_percent_x100(within_1_ratio)}%")
        print(f"  Mean signed error = {format_mean_error(result.signed_stats.mean_error_x1000)} gray levels")
        print(
            "  Signed error distribution = "
            f"+:{result.signed_stats.positive_pixels}, "
            f"-:{result.signed_stats.negative_pixels}, "
            f"0:{result.signed_stats.zero_pixels}"
        )
        print(
            "  Signed error range = "
            f"[{result.signed_stats.min_error}, {result.signed_stats.max_error}]"
        )
        print(
            "  Verdict = "
            f"{'ACCEPT' if baseline_eval.is_acceptable(result.metrics, baseline_eval.BLUR_THRESHOLD) else 'REJECT'}"
        )
        print()

    print("Guideline:")
    print("  This report is intended to compare the newly integrated SETA path against the previously visualized CSA profiles.")
    print("  Program-level stability and image-quality metrics should be read together before choosing a default ALU profile.")


if __name__ == "__main__":
    main()
