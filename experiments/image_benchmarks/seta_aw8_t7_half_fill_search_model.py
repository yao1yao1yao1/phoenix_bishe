#!/usr/bin/env python3
"""Python reference model for the search-report-aligned AW8_T7 half-fill SETA variant."""

from __future__ import annotations

import random


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def _reference_rule(a: int, b: int, cin: int) -> tuple[int, int]:
    lhs = u32(a)
    rhs = u32(b)
    carry_in = cin & 1

    approx_base = (lhs & 0xFF) | (rhs & 0xFF)
    trigger = ((lhs >> 7) & 1) & ((rhs >> 7) & 1)

    if trigger:
        low_sum = (approx_base & 0x80) | 0x40
    else:
        low_sum = approx_base

    high_cin = trigger | carry_in
    high_sum_full = (lhs >> 8) + (rhs >> 8) + high_cin
    high_sum = high_sum_full & 0xFFFFFF
    cout = (high_sum_full >> 24) & 1

    return u32((high_sum << 8) | low_sum), cout


def aw8_t7_half_fill_search_add_with_cout(a: int, b: int, cin: int = 0) -> tuple[int, int]:
    return _reference_rule(a, b, cin)


def aw8_t7_half_fill_search_add(a: int, b: int, cin: int = 0) -> int:
    return aw8_t7_half_fill_search_add_with_cout(a, b, cin)[0]


def _self_test() -> None:
    search_sum, search_cout = aw8_t7_half_fill_search_add_with_cout(0x0000009F, 0x00000080, 0)
    assert (search_sum & 0xFF) == 0xC0, f"0x9F trigger-hit low_sum expected 0xC0, got 0x{search_sum & 0xFF:02X}"
    assert search_cout == 0

    search_sum, search_cout = aw8_t7_half_fill_search_add_with_cout(0x000000BF, 0x00000080, 0)
    assert (search_sum & 0xFF) == 0xC0, f"0xBF trigger-hit low_sum expected 0xC0, got 0x{search_sum & 0xFF:02X}"
    assert search_cout == 0

    search_sum, _ = aw8_t7_half_fill_search_add_with_cout(0x00000012, 0x00000021, 0)
    assert (search_sum & 0xFF) == 0x33, f"trigger-miss OR low_sum expected 0x33, got 0x{search_sum & 0xFF:02X}"

    search_sum, search_cout = aw8_t7_half_fill_search_add_with_cout(0x00000080, 0x00000080, 0)
    assert search_sum == 0x000001C0, f"boundary carry case expected 0x000001C0, got 0x{search_sum:08X}"
    assert search_cout == 0

    rng = random.Random(0xA57F5706)
    for _ in range(10000):
        lhs = rng.getrandbits(32)
        rhs = rng.getrandbits(32)
        carry_in = rng.getrandbits(1)
        expected = _reference_rule(lhs, rhs, carry_in)
        actual = aw8_t7_half_fill_search_add_with_cout(lhs, rhs, carry_in)
        assert actual == expected, (
            f"random mismatch for a=0x{lhs:08X} b=0x{rhs:08X} cin={carry_in}: "
            f"expected={expected}, got={actual}"
        )

    print("SETA AW8 T7 half-fill search Python model self-test passed.")


if __name__ == "__main__":
    _self_test()
