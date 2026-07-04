#!/usr/bin/env python3
"""Software reference model for the fixed AW8_T7_half_fill SETA variant."""

from __future__ import annotations


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def aw8_t7_half_fill_add_with_cout(a: int, b: int, cin: int) -> tuple[int, int]:
    lhs = u32(a)
    rhs = u32(b)
    carry_in = cin & 1

    approx_base = (lhs | rhs) & 0xFF
    trigger = ((lhs >> 7) & 1) & ((rhs >> 7) & 1)
    low_sum = (approx_base & 0xBF) | (((approx_base >> 6) & 1) | trigger) << 6

    high_cin = trigger | carry_in
    high_sum = ((lhs >> 8) + (rhs >> 8) + high_cin) & 0x1FFFFFF

    sum_u32 = ((high_sum & 0xFFFFFF) << 8) | (low_sum & 0xFF)
    cout = (high_sum >> 24) & 1
    return u32(sum_u32), cout


def aw8_t7_half_fill_add(a: int, b: int, cin: int) -> int:
    return aw8_t7_half_fill_add_with_cout(a, b, cin)[0]


def _self_test() -> None:
    vectors = [
        (0x00000001, 0x00000002, 0, 0x00000003, 0),
        (0x00000040, 0x00000020, 0, 0x00000060, 0),
        (0x00000080, 0x00000080, 0, 0x000001C0, 0),
        (0x00000000, 0xFFFFFFFF, 1, 0x000000FF, 1),
    ]
    for lhs, rhs, cin, expected_sum, expected_cout in vectors:
        actual_sum, actual_cout = aw8_t7_half_fill_add_with_cout(lhs, rhs, cin)
        assert actual_sum == expected_sum, (
            f"sum mismatch for a=0x{lhs:08X} b=0x{rhs:08X} cin={cin}: "
            f"expected 0x{expected_sum:08X}, got 0x{actual_sum:08X}"
        )
        assert actual_cout == expected_cout, (
            f"cout mismatch for a=0x{lhs:08X} b=0x{rhs:08X} cin={cin}: "
            f"expected {expected_cout}, got {actual_cout}"
        )

    print("SETA AW8 T7 half-fill Python model self-test passed.")


if __name__ == "__main__":
    _self_test()
