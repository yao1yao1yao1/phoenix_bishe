#!/usr/bin/env python3

from __future__ import annotations

from dataclasses import dataclass


IMAGE_WIDTH = 16
IMAGE_HEIGHT = 16
PIXEL_MAX = 255
APX_LEN = 8


@dataclass(frozen=True)
class ApproxProfile:
    name: str
    alucsr: int


@dataclass(frozen=True)
class AcceptanceThreshold:
    max_abs_error_limit: int
    mae_x1000_limit: int
    nmae_basis_points_limit: int
    changed_ratio_x100_limit: int


@dataclass
class ErrorMetrics:
    sum_abs_error: int
    max_abs_error: int
    changed_pixels: int
    changed_ratio_x100: int
    mae_x1000: int
    nmae_basis_points: int
    pixels_within_1: int


PROFILES = [
    ApproxProfile("aggressive", 0x001),
    ApproxProfile("medium", 0x0F9),
    ApproxProfile("conservative", 0x7F9),
]

BLUR_THRESHOLD = AcceptanceThreshold(
    max_abs_error_limit=6,
    mae_x1000_limit=900,
    nmae_basis_points_limit=35,
    changed_ratio_x100_limit=5500,
)


def bit(value: int, index: int) -> int:
    return (value >> index) & 1


def set_bit(value: int, index: int, bit_value: int) -> int:
    if bit_value:
        return value | (1 << index)
    return value & ~(1 << index)


def half_adder(a: int, b: int) -> tuple[int, int]:
    return a ^ b, a & b


def full_adder(a: int, b: int, c_in: int) -> tuple[int, int]:
    sum_bit = a ^ b ^ c_in
    c_out = (a & b) | (a & c_in) | (b & c_in)
    return sum_bit, c_out


def error_configurable_full_adder(er: int, a: int, b: int, c_in: int) -> tuple[int, int]:
    xor_ab = a ^ b
    c_out = (er & b & c_in) | (((b | c_in) & a))
    sum_bit = int((not (er & xor_ab & c_in)) and (xor_ab or c_in))
    return sum_bit, c_out


def error_configurable_rca(bits_a: list[int], bits_b: list[int], er_bits: list[int], c_in: int) -> tuple[list[int], int]:
    carry = c_in
    sums: list[int] = []
    for idx in range(len(bits_a)):
        sum_bit, carry = error_configurable_full_adder(er_bits[idx], bits_a[idx], bits_b[idx], carry)
        sums.append(sum_bit)
    return sums, carry


def ripple_carry_adder(bits_a: list[int], bits_b: list[int], c_in: int) -> tuple[list[int], int]:
    carry = c_in
    sums: list[int] = []
    for idx in range(len(bits_a)):
        sum_bit, carry = full_adder(bits_a[idx], bits_b[idx], carry)
        sums.append(sum_bit)
    return sums, carry


def basic_unit(a_bits: list[int]) -> tuple[list[int], int]:
    c1 = a_bits[1] & a_bits[0]
    c2 = a_bits[2] & a_bits[3]
    c3 = c1 & a_bits[2]
    output = [
        1 - a_bits[0],
        a_bits[1] ^ a_bits[0],
        a_bits[2] ^ c1,
        a_bits[3] ^ c3,
    ]
    return output, c1 & c2


def approximate_add(a: int, b: int, alucsr: int) -> int:
    # Mirror the configurable ALU low-part approximation on the host so different
    # ALU CSR settings can be screened quickly before committing to long RTL runs.
    er_value = ((alucsr >> 3) & 0xFF) | (0x00 if (alucsr & 1) else 0xFF)
    er_bits = [bit(er_value, idx) for idx in range(APX_LEN)]
    bits_a = [bit(a, idx) for idx in range(32)]
    bits_b = [bit(b, idx) for idx in range(32)]
    sum_bits = [0] * 32
    carry_bits = [0] * 32

    low_sum, carry = error_configurable_rca(bits_a[0:4], bits_b[0:4], er_bits[0:4], 0)
    for idx in range(4):
        sum_bits[idx] = low_sum[idx]
    carry_bits[3] = carry

    ha_sum, ha_carry = half_adder(bits_a[4], bits_b[4])
    ec_sum_tail, ec_carry = error_configurable_rca(bits_a[5:8], bits_b[5:8], er_bits[5:8], ha_carry)
    approx_block = [ha_sum] + ec_sum_tail
    bu_output, bu_carry = basic_unit(approx_block)
    if carry_bits[3] == 0:
        chosen_block = approx_block
        carry_bits[7] = ec_carry
    else:
        chosen_block = bu_output
        carry_bits[7] = int(bool(bu_carry or ec_carry))
    for idx in range(4):
        sum_bits[4 + idx] = chosen_block[idx]

    for start in range(APX_LEN, 32, 4):
        ha_sum, ha_carry = half_adder(bits_a[start], bits_b[start])
        rca_sum_tail, rca_carry = ripple_carry_adder(bits_a[start + 1:start + 4], bits_b[start + 1:start + 4], ha_carry)
        exact_block = [ha_sum] + rca_sum_tail
        bu_output, bu_carry = basic_unit(exact_block)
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
        result = set_bit(result, idx, sum_bit)
    return result & 0xFFFFFFFF


def build_test_image() -> list[list[int]]:
    # This synthetic image mixes gradients, edges, and contrast transitions so
    # blur-related approximation errors are easier to expose in a compact test.
    image: list[list[int]] = []
    for y in range(IMAGE_HEIGHT):
        row: list[int] = []
        for x in range(IMAGE_WIDTH):
            value = x * 7 + y * 11
            if x >= IMAGE_WIDTH // 2:
                value += 48
            if y >= IMAGE_HEIGHT // 2:
                value += 20
            if ((x // 2) + (y // 2)) & 1:
                value += 18
            if x == y or (x + y) == (IMAGE_WIDTH - 1):
                value += 40
            row.append(max(0, min(PIXEL_MAX, value)))
        image.append(row)
    return image


def box_blur_3x3(image: list[list[int]], profile: ApproxProfile | None) -> list[list[int]]:
    output: list[list[int]] = []
    for y in range(1, IMAGE_HEIGHT - 1):
        row: list[int] = []
        for x in range(1, IMAGE_WIDTH - 1):
            if profile is None:
                total = 0
                for ky in (-1, 0, 1):
                    for kx in (-1, 0, 1):
                        total += image[y + ky][x + kx]
            else:
                # Route each accumulation through the approximate adder model to
                # capture the error growth that would happen in the ALU datapath.
                total = 0
                for ky in (-1, 0, 1):
                    for kx in (-1, 0, 1):
                        total = approximate_add(total, image[y + ky][x + kx], profile.alucsr)
            row.append((total + 4) // 9)
        output.append(row)
    return output


def compute_error_metrics(reference: list[list[int]], candidate: list[list[int]]) -> ErrorMetrics:
    height = len(reference)
    width = len(reference[0])
    pixels = height * width
    sum_abs_error = 0
    max_abs_error = 0
    changed_pixels = 0
    pixels_within_1 = 0

    for y in range(height):
        for x in range(width):
            error = abs(reference[y][x] - candidate[y][x])
            sum_abs_error += error
            max_abs_error = max(max_abs_error, error)
            if error != 0:
                changed_pixels += 1
            if error <= 1:
                pixels_within_1 += 1

    return ErrorMetrics(
        sum_abs_error=sum_abs_error,
        max_abs_error=max_abs_error,
        changed_pixels=changed_pixels,
        changed_ratio_x100=(changed_pixels * 10000) // pixels,
        mae_x1000=(sum_abs_error * 1000) // pixels,
        nmae_basis_points=(sum_abs_error * 10000) // (pixels * PIXEL_MAX),
        pixels_within_1=pixels_within_1,
    )


def is_acceptable(metrics: ErrorMetrics, threshold: AcceptanceThreshold) -> bool:
    # Keep the accept/reject rule explicit so report documents can cite the exact
    # threshold policy without reverse-engineering the implementation details.
    return (
        metrics.max_abs_error <= threshold.max_abs_error_limit
        and metrics.mae_x1000 <= threshold.mae_x1000_limit
        and metrics.nmae_basis_points <= threshold.nmae_basis_points_limit
        and metrics.changed_ratio_x100 <= threshold.changed_ratio_x100_limit
    )


def format_scaled_3(value_x1000: int) -> str:
    return f"{value_x1000 / 1000:.3f}"


def format_percent_x100(value_x100: int) -> str:
    return f"{value_x100 / 100:.2f}"


def main() -> None:
    image = build_test_image()
    reference = box_blur_3x3(image, None)
    pixels = len(reference) * len(reference[0])

    print("phoeniX Host-Side ALU Approximation Evaluator")
    print(f"Input image: {IMAGE_WIDTH}x{IMAGE_HEIGHT} synthetic grayscale pattern")
    print(f"Kernel: 3x3 box blur, output pixels: {pixels}")
    print(
        "Acceptance threshold: "
        f"MAE <= {format_scaled_3(BLUR_THRESHOLD.mae_x1000_limit)}, "
        f"NMAE <= {format_percent_x100(BLUR_THRESHOLD.nmae_basis_points_limit)}%, "
        f"MaxAE <= {BLUR_THRESHOLD.max_abs_error_limit}, "
        f"Changed <= {format_percent_x100(BLUR_THRESHOLD.changed_ratio_x100_limit)}%"
    )
    print()

    for profile in PROFILES:
        # Print report-ready metrics for each profile against the exact reference.
        candidate = box_blur_3x3(image, profile)
        metrics = compute_error_metrics(reference, candidate)
        within_1_ratio = (metrics.pixels_within_1 * 10000) // pixels
        print(f"Profile {profile.name} (alucsr = 0x{profile.alucsr:x})")
        print(f"  MAE = {format_scaled_3(metrics.mae_x1000)} gray levels")
        print(f"  NMAE = {format_percent_x100(metrics.nmae_basis_points)}% of full scale")
        print(f"  MaxAE = {metrics.max_abs_error} gray levels")
        print(f"  Changed pixels = {format_percent_x100(metrics.changed_ratio_x100)}%")
        print(f"  Pixels within 1 LSB = {format_percent_x100(within_1_ratio)}%")
        print(f"  Verdict = {'ACCEPT' if is_acceptable(metrics, BLUR_THRESHOLD) else 'REJECT'}")
        print()

    print("Guideline:")
    print("  ACCEPT here means the approximation is visually mild for this blur-style preprocessing workload.")
    print("  For restoration, scientific imaging, or downstream-sensitive pipelines, tighten the thresholds.")


if __name__ == "__main__":
    main()
