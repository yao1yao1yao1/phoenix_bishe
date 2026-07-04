#!/usr/bin/env python3
"""Unified CSA / original SETA / AW8_T7_half_fill comparison runner."""

from __future__ import annotations

import argparse
import html
import json
import math
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import evaluate_seta_comparison as seta_eval
import experiments.image_benchmarks.seta_aw8_t7_half_fill_model as half_fill_eval
from experiments.image_benchmarks.image_workload_quality_eval import compute_ssim
import evaluate_image_approx as baseline_eval


COMPARE_DIR = ROOT_DIR / "experiments" / "compare_adders"
RESULTS_DIR = COMPARE_DIR / "results"
VIS_DIR = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta_half_fill"
JSON_PATH = VIS_DIR / "adder_compare_data.json"
ANALYSIS_PATH = ROOT_DIR / "Documents" / "bishe" / "SETA_AW8_T7_half_fill_vs_CSA_originalSETA_对比分析.md"

RANDOM_SEED = 0x53455441
PROGRAM_TIMEOUT_SECONDS = 30
LOW8_HIGH_ERROR_THRESHOLD = 32
LOW8_SEVERE_ERROR_THRESHOLD = 64

COLOR_MAP = {
    "exact": "#1d4ed8",
    "csa_aggressive": "#d94841",
    "csa_medium": "#f59e0b",
    "csa_conservative": "#64748b",
    "original_seta": "#0f766e",
    "seta_aw8_t7_half_fill": "#059669",
}

STATUS_COLOR_MAP = {
    "PASS": "#16a34a",
    "FAIL": "#dc2626",
    "TIMEOUT": "#d97706",
    "SKIP": "#94a3b8",
    "MISSING": "#475569",
}

CONFIGS = {
    "csa_aggressive": {
        "label": "CSA Aggressive",
        "kind": "csa",
        "alucsr": "0x1",
        "error_control": 0x00,
        "description": "phoeniX 平台内置 CSA 近似加法路径，使用最激进误差控制。",
    },
    "original_seta": {
        "label": "Original SETA",
        "kind": "seta",
        "alucsr": "0x3",
        "description": "低 8 位 OR，trigger=A[7]&B[7]，命中后 bit[6:0] fill1，高位使用 trigger 作为边界进位估计。",
    },
    "seta_aw8_t7_half_fill": {
        "label": "SETA AW8 T7 Half-Fill",
        "kind": "half_fill",
        "alucsr": "0x3",
        "verilog_define": "USE_SETA_AW8_T7_HALF_FILL",
        "description": "固定 32 位 / AW=8 / T=7 / low all_or / half_fill；trigger 命中后仅强制 bit6=1。",
    },
}

REGRESSION_CONFIGS = {
    "exact": {
        "label": "Exact",
        "alucsr": "0x0",
        "extra_args": [],
    },
    "csa_aggressive": {
        "label": CONFIGS["csa_aggressive"]["label"],
        "alucsr": CONFIGS["csa_aggressive"]["alucsr"],
        "extra_args": [],
    },
    "original_seta": {
        "label": CONFIGS["original_seta"]["label"],
        "alucsr": CONFIGS["original_seta"]["alucsr"],
        "extra_args": [],
    },
    "seta_aw8_t7_half_fill": {
        "label": CONFIGS["seta_aw8_t7_half_fill"]["label"],
        "alucsr": CONFIGS["seta_aw8_t7_half_fill"]["alucsr"],
        "extra_args": ["--use-half-fill-seta"],
    },
}

IMAGE_CONFIGS = {
    "exact": {"label": "Exact", "kind": "exact"},
    "csa_aggressive": {"label": "CSA Aggressive", "kind": "csa", "error_control": 0x00},
    "csa_medium": {"label": "CSA Medium", "kind": "csa", "error_control": 0x1F},
    "csa_conservative": {"label": "CSA Conservative", "kind": "csa", "error_control": 0xFF},
    "original_seta": {"label": "Original SETA", "kind": "seta"},
    "seta_aw8_t7_half_fill": {"label": "SETA AW8 T7 Half-Fill", "kind": "half_fill"},
}


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def s32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value if value < 0x80000000 else value - 0x100000000


def signed_error(approx_value: int, exact_value: int) -> int:
    return s32(approx_value) - s32(exact_value)


def exact_add_model(a: int, b: int, cin: int = 0) -> int:
    return u32(a + b + (cin & 1))


def csa_approx_model(a: int, b: int, cin: int = 0, error_control: int = 0x00) -> int:
    """RTL-aligned CSA host model with explicit cin support."""

    def bit(value: int, index: int) -> int:
        return (value >> index) & 1

    def set_bit(value: int, index: int, bit_value: int) -> int:
        if bit_value:
            return value | (1 << index)
        return value & ~(1 << index)

    def half_adder(lhs: int, rhs: int) -> tuple[int, int]:
        return lhs ^ rhs, lhs & rhs

    def full_adder(lhs: int, rhs: int, carry_in: int) -> tuple[int, int]:
        return lhs ^ rhs ^ carry_in, (lhs & rhs) | (lhs & carry_in) | (rhs & carry_in)

    def error_configurable_full_adder(er: int, lhs: int, rhs: int, carry_in: int) -> tuple[int, int]:
        carry_out = (er & rhs & carry_in) | (((rhs | carry_in) & lhs))
        sum_bit = int((not (er & (lhs ^ rhs) & carry_in)) and ((lhs ^ rhs) or carry_in))
        return sum_bit, carry_out

    def error_configurable_rca(
        bits_a: list[int],
        bits_b: list[int],
        er_bits: list[int],
        carry_in: int,
    ) -> tuple[list[int], int]:
        carry = carry_in
        sums: list[int] = []
        for index in range(len(bits_a)):
            sum_bit, carry = error_configurable_full_adder(er_bits[index], bits_a[index], bits_b[index], carry)
            sums.append(sum_bit)
        return sums, carry

    def ripple_carry_adder(bits_a: list[int], bits_b: list[int], carry_in: int) -> tuple[list[int], int]:
        carry = carry_in
        sums: list[int] = []
        for index in range(len(bits_a)):
            sum_bit, carry = full_adder(bits_a[index], bits_b[index], carry)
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

    approx_width = 8
    er_bits = [bit(error_control & 0xFF, index) for index in range(approx_width)]
    bits_a = [bit(a, index) for index in range(32)]
    bits_b = [bit(b, index) for index in range(32)]
    sum_bits = [0] * 32
    carry_bits = [0] * 32

    low_sum, carry = error_configurable_rca(bits_a[0:4], bits_b[0:4], er_bits[0:4], cin & 1)
    for index in range(4):
        sum_bits[index] = low_sum[index]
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
    for index in range(4):
        sum_bits[4 + index] = chosen_block[index]

    for start in range(approx_width, 32, 4):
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
        for index in range(4):
            sum_bits[start + index] = chosen_block[index]

    result = 0
    for index, sum_bit in enumerate(sum_bits):
        result = set_bit(result, index, sum_bit)
    return result & 0xFFFFFFFF


def original_seta_model(a: int, b: int, cin: int = 0) -> int:
    """Mirror the current ALU integration of the original SETA path."""
    return seta_eval.seta_add(a, u32(b + (cin & 1)), width=32, approx_width=8, trigger_bit=7)


def seta_aw8_t7_half_fill_model(a: int, b: int, cin: int = 0) -> int:
    return half_fill_eval.aw8_t7_half_fill_add(a, b, cin & 1)


MODEL_TABLE: dict[str, Callable[[int, int, int], int]] = {
    "csa_aggressive": lambda a, b, cin: csa_approx_model(a, b, cin, error_control=CONFIGS["csa_aggressive"]["error_control"]),
    "original_seta": original_seta_model,
    "seta_aw8_t7_half_fill": seta_aw8_t7_half_fill_model,
}


def ensure_clean_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def format_float(value: float, digits: int = 4) -> str:
    if math.isinf(value):
        return "inf"
    return f"{value:.{digits}f}"


def format_percent(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def percent_delta(old: float, new: float) -> float:
    if old == 0:
        return 0.0
    return (new - old) / old


def compute_random_error_metrics(
    model: Callable[[int, int, int], int],
    random_cases: int,
    seed: int,
    mixed_cin: bool,
) -> dict[str, object]:
    rng = random.Random(seed)
    total_abs_error = 0.0
    total_sq_error = 0.0
    total_signed_error = 0.0
    max_abs_error = 0
    error_count = 0
    positive_count = 0
    negative_count = 0
    signed_histogram: dict[str, int] = {}

    for _ in range(random_cases):
        lhs = rng.getrandbits(32)
        rhs = rng.getrandbits(32)
        cin = rng.getrandbits(1) if mixed_cin else 0
        exact = exact_add_model(lhs, rhs, cin)
        approx = model(lhs, rhs, cin)
        error = signed_error(approx, exact)
        abs_error = abs(error)

        total_abs_error += abs_error
        total_sq_error += error * error
        total_signed_error += error
        max_abs_error = max(max_abs_error, abs_error)
        error_count += int(error != 0)
        positive_count += int(error > 0)
        negative_count += int(error < 0)
        key = str(error)
        signed_histogram[key] = signed_histogram.get(key, 0) + 1

    mae = total_abs_error / random_cases
    mse = total_sq_error / random_cases
    mean_error = total_signed_error / random_cases
    return {
        "cases": random_cases,
        "seed": seed,
        "cin_mode": "mixed" if mixed_cin else "zero",
        "mae": mae,
        "mse": mse,
        "maxae": max_abs_error,
        "error_rate": error_count / random_cases,
        "mean_error": mean_error,
        "positive_error_count": positive_count,
        "negative_error_count": negative_count,
        "zero_error_count": random_cases - positive_count - negative_count,
        "nmed": mae / 0xFFFFFFFF,
        "signed_error_histogram": signed_histogram,
    }


def compute_low8_exhaustive_metrics(
    model: Callable[[int, int, int], int],
    cin_values: list[int],
) -> dict[str, object]:
    total_cases = 0
    total_abs_error = 0.0
    total_sq_error = 0.0
    total_signed_error = 0.0
    max_abs_error = 0
    positive_count = 0
    negative_count = 0
    error_count = 0
    threshold_count = 0
    severe_count = 0
    signed_histogram: dict[str, int] = {}
    per_cin: dict[str, dict[str, float | int]] = {}

    for cin in cin_values:
        cin_total_abs = 0.0
        cin_total_signed = 0.0
        cin_max = 0
        cin_errors = 0
        cin_positive = 0
        cin_negative = 0
        cin_threshold = 0
        cin_severe = 0

        for lhs in range(256):
            for rhs in range(256):
                exact = exact_add_model(lhs, rhs, cin)
                approx = model(lhs, rhs, cin)
                error = signed_error(approx, exact)
                abs_error = abs(error)

                total_cases += 1
                total_abs_error += abs_error
                total_sq_error += error * error
                total_signed_error += error
                max_abs_error = max(max_abs_error, abs_error)
                positive_count += int(error > 0)
                negative_count += int(error < 0)
                error_count += int(error != 0)
                threshold_count += int(abs_error >= LOW8_HIGH_ERROR_THRESHOLD)
                severe_count += int(abs_error >= LOW8_SEVERE_ERROR_THRESHOLD)
                key = str(error)
                signed_histogram[key] = signed_histogram.get(key, 0) + 1

                cin_total_abs += abs_error
                cin_total_signed += error
                cin_max = max(cin_max, abs_error)
                cin_errors += int(error != 0)
                cin_positive += int(error > 0)
                cin_negative += int(error < 0)
                cin_threshold += int(abs_error >= LOW8_HIGH_ERROR_THRESHOLD)
                cin_severe += int(abs_error >= LOW8_SEVERE_ERROR_THRESHOLD)

        per_cin[str(cin)] = {
            "cases": 256 * 256,
            "mae": cin_total_abs / (256 * 256),
            "mean_error": cin_total_signed / (256 * 256),
            "maxae": cin_max,
            "error_rate": cin_errors / (256 * 256),
            "positive_error_count": cin_positive,
            "negative_error_count": cin_negative,
            "abs_error_ge32_count": cin_threshold,
            "abs_error_ge64_count": cin_severe,
        }

    mae = total_abs_error / total_cases
    mse = total_sq_error / total_cases
    mean_error = total_signed_error / total_cases
    return {
        "cases": total_cases,
        "cin_values": cin_values,
        "high_bits_policy": "upper_bits_fixed_to_zero",
        "mae": mae,
        "mse": mse,
        "maxae": max_abs_error,
        "error_rate": error_count / total_cases,
        "mean_error": mean_error,
        "positive_error_count": positive_count,
        "negative_error_count": negative_count,
        "zero_error_count": total_cases - positive_count - negative_count,
        "nmed_low8": mae / 0x1FF,
        "abs_error_ge32_count": threshold_count,
        "abs_error_ge64_count": severe_count,
        "signed_error_histogram": signed_histogram,
        "per_cin": per_cin,
    }


def collect_projects() -> dict[str, list[dict[str, str]]]:
    def collect_category(category: str, base_dir: Path) -> list[dict[str, str]]:
        results: list[dict[str, str]] = []
        for project_dir in sorted(base_dir.iterdir(), key=lambda item: item.name):
            if not project_dir.is_dir():
                continue
            project_name = project_dir.name
            has_sources = any(
                candidate.suffix in {".c", ".s", ".S"}
                for candidate in project_dir.iterdir()
                if candidate.is_file()
            )
            canonical = any((project_dir / f"{project_name}{suffix}").exists() for suffix in (".c", ".s", ".S"))
            if not has_sources:
                continue
            results.append(
                {
                    "category": category,
                    "name": project_name,
                    "label": f"{category}/{project_name}",
                    "runnable": "true" if canonical else "false",
                }
            )
        return results

    return {
        "sample": collect_category("sample", ROOT_DIR / "Software" / "Sample_C_Codes"),
        "user": collect_category("user", ROOT_DIR / "Software" / "User_Codes"),
    }


def parse_cycle_count(log_text: str) -> int | None:
    match = re.search(r"EXECUTION FINISHED\s*@\s*([0-9]+)", log_text)
    if match:
        return int(match.group(1))
    return None


def parse_log_status(log_path: Path) -> tuple[str, int | None]:
    if not log_path.exists():
        return "MISSING", None

    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    cycle_count = parse_cycle_count(log_text)

    if "--> EXECUTION FINISHED" in log_text and "Command exit code: 0" in log_text:
        return "PASS", cycle_count
    if "Command exit code: 124" in log_text or "timed out" in log_text.lower():
        return "TIMEOUT", cycle_count
    return "FAIL", cycle_count


def run_regression_suite(timeout_seconds: int) -> dict[str, object]:
    projects = collect_projects()
    runnable_labels = [item["label"] for category in ("sample", "user") for item in projects[category] if item["runnable"] == "true"]
    skipped_labels = [item["label"] for category in ("sample", "user") for item in projects[category] if item["runnable"] != "true"]

    suite_results: dict[str, object] = {
        "timeout_seconds": timeout_seconds,
        "project_inventory": projects,
        "configs": {},
    }

    regression_root = RESULTS_DIR / "regression"
    regression_root.mkdir(parents=True, exist_ok=True)

    for config_key, spec in REGRESSION_CONFIGS.items():
        log_dir = regression_root / config_key
        ensure_clean_dir(log_dir)
        launcher_stdout = log_dir / "launcher_stdout.txt"
        launcher_stderr = log_dir / "launcher_stderr.txt"

        command = [
            str(ROOT_DIR / "run_all_tests.sh"),
            "--skip-dhrystone",
            "--timeout",
            str(timeout_seconds),
            "--log-dir",
            str(log_dir),
            "--alucsr",
            spec["alucsr"],
            "--mulcsr",
            "0",
            "--divcsr",
            "0",
        ] + spec["extra_args"]

        completed = subprocess.run(
            command,
            cwd=ROOT_DIR,
            text=True,
            capture_output=True,
            check=False,
        )
        launcher_stdout.write_text(completed.stdout, encoding="utf-8")
        launcher_stderr.write_text(completed.stderr, encoding="utf-8")

        programs: dict[str, dict[str, object]] = {}
        passed = 0
        failed = 0
        timed_out = 0
        skipped = 0

        for label in runnable_labels:
            category, name = label.split("/", 1)
            log_path = log_dir / f"{category}_{name}.log"
            status, cycle_count = parse_log_status(log_path)
            programs[label] = {
                "status": status,
                "cycles": cycle_count,
                "log_path": str(log_path),
            }
            if status == "PASS":
                passed += 1
            elif status == "TIMEOUT":
                timed_out += 1
                failed += 1
            else:
                failed += 1

        for label in skipped_labels:
            programs[label] = {
                "status": "SKIP",
                "cycles": None,
                "log_path": None,
            }
            skipped += 1

        suite_results["configs"][config_key] = {
            "label": spec["label"],
            "command": command,
            "returncode": completed.returncode,
            "log_dir": str(log_dir),
            "launcher_stdout": str(launcher_stdout),
            "launcher_stderr": str(launcher_stderr),
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "timeouts": timed_out,
            "programs": programs,
        }

    return suite_results


def box_blur_3x3(image: list[list[int]], add_model: Callable[[int, int, int], int]) -> list[list[int]]:
    output: list[list[int]] = []
    for y in range(1, len(image) - 1):
        row: list[int] = []
        for x in range(1, len(image[0]) - 1):
            total = 0
            for ky in (-1, 0, 1):
                for kx in (-1, 0, 1):
                    total = add_model(total, image[y + ky][x + kx], 0)
            row.append((total + 4) // 9)
        output.append(row)
    return output


def compute_image_metrics(reference: list[list[int]], candidate: list[list[int]]) -> dict[str, float | int]:
    height = len(reference)
    width = len(reference[0])
    pixels = height * width
    sum_abs_error = 0
    sum_sq_error = 0
    max_abs_error = 0
    changed_pixels = 0
    within1_pixels = 0

    for y in range(height):
        for x in range(width):
            error = abs(reference[y][x] - candidate[y][x])
            sum_abs_error += error
            sum_sq_error += error * error
            max_abs_error = max(max_abs_error, error)
            changed_pixels += int(error != 0)
            within1_pixels += int(error <= 1)

    mae = sum_abs_error / pixels
    mse = sum_sq_error / pixels
    psnr = float("inf") if mse == 0 else 10.0 * math.log10((255.0 * 255.0) / mse)
    return {
        "mae": mae,
        "nmae": mae / 255.0,
        "mse": mse,
        "maxae": max_abs_error,
        "changed_pixels": changed_pixels,
        "changed_ratio": changed_pixels / pixels,
        "within1_pixels": within1_pixels,
        "within1_ratio": within1_pixels / pixels,
        "psnr": psnr,
        "ssim": compute_ssim(reference, candidate),
        "output_width": width,
        "output_height": height,
    }


def compute_image_blur_metrics() -> dict[str, object]:
    image = baseline_eval.build_test_image()
    reference = box_blur_3x3(image, exact_add_model)
    results: dict[str, object] = {
        "image_name": "synthetic_16x16_from_evaluate_image_approx",
        "benchmark": "3x3_box_blur",
        "modes": {},
    }

    for mode_name, spec in IMAGE_CONFIGS.items():
        if spec["kind"] == "exact":
            model = exact_add_model
        elif spec["kind"] == "csa":
            model = lambda a, b, cin, error_control=spec["error_control"]: csa_approx_model(a, b, cin, error_control)
        elif spec["kind"] == "seta":
            model = original_seta_model
        else:
            model = seta_aw8_t7_half_fill_model

        candidate = box_blur_3x3(image, model)
        metrics = compute_image_metrics(reference, candidate)
        results["modes"][mode_name] = {
            "label": spec["label"],
            **metrics,
        }

    return results


def build_structure_proxy() -> dict[str, dict[str, str]]:
    return {
        "csa_aggressive": {
            "label": CONFIGS["csa_aggressive"]["label"],
            "approx_width": "8-bit low region",
            "trigger_bit": "N/A",
            "low_base_logic": "Error-configurable FA + BU/MUX blocks",
            "low_carry_chain": "Approximate 8-bit carry path present",
            "wide_fill_after_trigger": "No",
            "runtime_parameters": "Yes (ALUCSR[10:3] error-control bits)",
            "lookup_or_compensation": "No",
            "fixed_standalone_rtl": "Built-in circuit, but profile chosen at runtime",
            "paper_reproducibility": "Moderate",
        },
        "original_seta": {
            "label": CONFIGS["original_seta"]["label"],
            "approx_width": "8-bit low region",
            "trigger_bit": "T = 7",
            "low_base_logic": "OR",
            "low_carry_chain": "No low-region exact carry chain",
            "wide_fill_after_trigger": "Yes, bit[6:0] fill1",
            "runtime_parameters": "No runtime tuning in the single SETA path",
            "lookup_or_compensation": "No",
            "fixed_standalone_rtl": "Parameterized original SETA path",
            "paper_reproducibility": "Good",
        },
        "seta_aw8_t7_half_fill": {
            "label": CONFIGS["seta_aw8_t7_half_fill"]["label"],
            "approx_width": "8-bit low region",
            "trigger_bit": "T = 7",
            "low_base_logic": "OR",
            "low_carry_chain": "No low-region exact carry chain",
            "wide_fill_after_trigger": "Sparse: only bit6 forced to 1",
            "runtime_parameters": "No",
            "lookup_or_compensation": "No",
            "fixed_standalone_rtl": "Yes, dedicated fixed module",
            "paper_reproducibility": "Strong",
        },
    }


def svg_text(x: float, y: float, text: str, size: int = 14, weight: str = "400", fill: str = "#0f172a", anchor: str = "start") -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">'
        f"{html.escape(text)}</text>"
    )


def svg_rect(x: float, y: float, width: float, height: float, fill: str, stroke: str = "none", rx: float = 0) -> str:
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}" '
        f'stroke="{stroke}" rx="{rx}" ry="{rx}" />'
    )


def svg_line(x1: float, y1: float, x2: float, y2: float, stroke: str = "#cbd5e1", width: float = 1) -> str:
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{width}" />'


def write_svg(path: Path, width: int, height: int, elements: list[str]) -> None:
    body = "\n".join(elements)
    path.write_text(
        "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                body,
                "</svg>",
            ]
        ),
        encoding="utf-8",
    )


def add_chart_panel(
    elements: list[str],
    x: int,
    y: int,
    width: int,
    height: int,
    title: str,
    values: list[float],
    labels: list[str],
    colors: list[str],
    formatter: Callable[[float], str],
) -> None:
    elements.append(svg_rect(x, y, width, height, "#ffffff", "#cbd5e1", 14))
    elements.append(svg_text(x + 16, y + 28, title, 18, "700"))
    chart_left = x + 48
    chart_bottom = y + height - 48
    chart_top = y + 52
    chart_height = chart_bottom - chart_top
    elements.append(svg_line(chart_left, chart_top, chart_left, chart_bottom, "#94a3b8", 1.2))
    elements.append(svg_line(chart_left, chart_bottom, x + width - 24, chart_bottom, "#94a3b8", 1.2))

    max_value = max(values) if values else 1.0
    if max_value == 0:
        max_value = 1.0
    bar_width = (width - 110) / max(1, len(values))

    for index, value in enumerate(values):
        bar_x = chart_left + 18 + index * bar_width
        usable_width = max(24, bar_width - 28)
        bar_height = 0 if max_value == 0 else chart_height * (value / max_value)
        bar_y = chart_bottom - bar_height
        elements.append(svg_rect(bar_x, bar_y, usable_width, bar_height, colors[index], rx=10))
        elements.append(svg_text(bar_x + usable_width / 2, chart_bottom + 22, labels[index], 13, "600", anchor="middle"))
        elements.append(svg_text(bar_x + usable_width / 2, max(chart_top + 14, bar_y - 10), formatter(value), 12, "500", "#334155", "middle"))


def create_error_metrics_chart(data: dict[str, object]) -> None:
    add_only = data["random_error_metrics"]["add_only"]
    labels = [CONFIGS[key]["label"] for key in CONFIGS]
    colors = [COLOR_MAP[key] for key in CONFIGS]

    panels = [
        ("MAE", [add_only[key]["mae"] for key in CONFIGS], lambda value: f"{value:.2f}"),
        ("NMED", [add_only[key]["nmed"] for key in CONFIGS], lambda value: f"{value:.2e}"),
        ("MaxAE", [add_only[key]["maxae"] for key in CONFIGS], lambda value: f"{value:.0f}"),
        ("Error Rate", [add_only[key]["error_rate"] * 100.0 for key in CONFIGS], lambda value: f"{value:.1f}%"),
    ]

    width = 1500
    height = 440
    elements = [svg_rect(0, 0, width, height, "#f8fafc")]
    elements.append(svg_text(32, 38, "Adder Error Metrics (Random ADD-only, cin=0)", 26, "700"))
    elements.append(svg_text(32, 62, "Compare CSA aggressive, original SETA, and AW8_T7_half_fill on 100000 random 32-bit additions.", 14, "400", "#475569"))

    panel_width = 340
    gap = 20
    for index, (title, values, formatter) in enumerate(panels):
        add_chart_panel(elements, 32 + index * (panel_width + gap), 88, panel_width, 310, title, values, labels, colors, formatter)

    write_svg(VIS_DIR / "adder_error_metrics_bar.svg", width, height, elements)


def create_bias_distribution_chart(data: dict[str, object]) -> None:
    add_only = data["low8_exhaustive_metrics"]["add_only"]
    labels = [CONFIGS[key]["label"] for key in CONFIGS]
    colors = [COLOR_MAP[key] for key in CONFIGS]
    panels = [
        ("Mean Error", [add_only[key]["mean_error"] for key in CONFIGS], lambda value: f"{value:.2f}"),
        ("Positive Error Count", [add_only[key]["positive_error_count"] for key in CONFIGS], lambda value: f"{value:.0f}"),
        ("Negative Error Count", [add_only[key]["negative_error_count"] for key in CONFIGS], lambda value: f"{value:.0f}"),
    ]

    width = 1160
    height = 420
    elements = [svg_rect(0, 0, width, height, "#f8fafc")]
    elements.append(svg_text(32, 38, "Bias Distribution (Low8 Exhaustive, upper=0, cin=0)", 24, "700"))
    elements.append(svg_text(32, 62, "This view isolates the fill policy itself and highlights how half-fill suppresses the original fill1 bias.", 14, "400", "#475569"))

    panel_width = 340
    gap = 28
    for index, (title, values, formatter) in enumerate(panels):
        add_chart_panel(elements, 32 + index * (panel_width + gap), 88, panel_width, 300, title, values, labels, colors, formatter)

    write_svg(VIS_DIR / "adder_bias_distribution.svg", width, height, elements)


def create_regression_status_matrix(data: dict[str, object]) -> None:
    regression = data["regression_results"]["configs"]
    project_inventory = data["regression_results"]["project_inventory"]
    programs = [item["label"] for category in ("sample", "user") for item in project_inventory[category]]
    config_order = list(REGRESSION_CONFIGS.keys())

    cell_w = 120
    cell_h = 44
    label_w = 220
    header_h = 120
    width = label_w + len(programs) * cell_w + 40
    height = header_h + len(config_order) * cell_h + 90
    elements = [svg_rect(0, 0, width, height, "#f8fafc")]
    elements.append(svg_text(28, 38, "Regression Status Matrix", 26, "700"))
    elements.append(svg_text(28, 62, "PASS / FAIL / TIMEOUT / SKIP across sample and user programs under each ALU approximation configuration.", 14, "400", "#475569"))

    for index, program in enumerate(programs):
        x = label_w + index * cell_w + 20
        elements.append(svg_rect(x, 82, cell_w, cell_h, "#e2e8f0", "#cbd5e1", 10))
        elements.append(svg_text(x + cell_w / 2, 108, program, 11, "600", anchor="middle"))

    for row_index, config_key in enumerate(config_order):
        y = header_h + row_index * cell_h
        label = REGRESSION_CONFIGS[config_key]["label"]
        elements.append(svg_rect(20, y, label_w - 20, cell_h, "#ffffff", "#cbd5e1", 10))
        elements.append(svg_text(34, y + 28, label, 14, "700"))

        for col_index, program in enumerate(programs):
            x = label_w + col_index * cell_w + 20
            status = regression[config_key]["programs"][program]["status"]
            cycle_count = regression[config_key]["programs"][program]["cycles"]
            fill = STATUS_COLOR_MAP.get(status, "#475569")
            elements.append(svg_rect(x, y, cell_w, cell_h, fill, "#ffffff", 10))
            elements.append(svg_text(x + cell_w / 2, y + 19, status, 12, "700", "#ffffff", "middle"))
            if cycle_count is not None and status == "PASS":
                elements.append(svg_text(x + cell_w / 2, y + 34, f"{cycle_count}", 10, "500", "#ffffff", "middle"))

    legend_y = height - 30
    legend_x = 26
    for status in ("PASS", "FAIL", "TIMEOUT", "SKIP"):
        elements.append(svg_rect(legend_x, legend_y - 12, 18, 18, STATUS_COLOR_MAP[status], "#ffffff", 4))
        elements.append(svg_text(legend_x + 26, legend_y + 2, status, 12, "600"))
        legend_x += 120

    write_svg(VIS_DIR / "regression_status_matrix.svg", width, height, elements)


def create_bubble_sort_focus_chart(data: dict[str, object]) -> None:
    bubble_data = data["bubble_sort_results"]
    config_order = list(REGRESSION_CONFIGS.keys())
    width = 980
    height = 380
    elements = [svg_rect(0, 0, width, height, "#f8fafc")]
    elements.append(svg_text(32, 38, "bubble_sort Focus", 26, "700"))
    elements.append(svg_text(32, 62, "Program-level completion and cycle count under exact / CSA aggressive / original SETA / half-fill.", 14, "400", "#475569"))

    cycle_values = [bubble_data[key]["cycles"] for key in config_order if bubble_data[key]["status"] == "PASS" and bubble_data[key]["cycles"] is not None]
    max_cycle = max(cycle_values) if cycle_values else 1

    base_x = 260
    base_y = 110
    bar_height = 42
    bar_gap = 18
    max_bar_width = 640

    for index, config_key in enumerate(config_order):
        y = base_y + index * (bar_height + bar_gap)
        label = REGRESSION_CONFIGS[config_key]["label"]
        status = bubble_data[config_key]["status"]
        cycles = bubble_data[config_key]["cycles"]

        elements.append(svg_text(34, y + 27, label, 15, "700"))
        elements.append(svg_rect(base_x, y, max_bar_width, bar_height, "#e2e8f0", "#cbd5e1", 12))

        if status == "PASS" and cycles is not None:
            filled = max_bar_width * (cycles / max_cycle)
            elements.append(svg_rect(base_x, y, filled, bar_height, COLOR_MAP.get(config_key, "#334155"), "none", 12))
            elements.append(svg_text(base_x + filled + 12, y + 27, f"{cycles} cycles", 14, "600"))
        else:
            elements.append(svg_text(base_x + 18, y + 27, status, 15, "700", STATUS_COLOR_MAP.get(status, "#334155")))

    write_svg(VIS_DIR / "bubble_sort_focus.svg", width, height, elements)


def create_image_blur_chart(data: dict[str, object]) -> None:
    modes = data["image_blur_metrics"]["modes"]
    mode_order = ["csa_aggressive", "original_seta", "seta_aw8_t7_half_fill"]
    labels = [modes[key]["label"] for key in mode_order]
    colors = [COLOR_MAP[key] for key in mode_order]
    panels = [
        ("MAE", [modes[key]["mae"] for key in mode_order], lambda value: f"{value:.2f}"),
        ("NMAE", [modes[key]["nmae"] for key in mode_order], lambda value: f"{value:.3f}"),
        ("MaxAE", [modes[key]["maxae"] for key in mode_order], lambda value: f"{value:.0f}"),
        ("Changed Pixels", [modes[key]["changed_pixels"] for key in mode_order], lambda value: f"{value:.0f}"),
    ]

    width = 1500
    height = 440
    elements = [svg_rect(0, 0, width, height, "#f8fafc")]
    elements.append(svg_text(32, 38, "Image Blur Quality Compare (16x16 synthetic, 3x3 box blur)", 26, "700"))
    elements.append(svg_text(32, 62, "Compare the three approximate adders on the host-side image accumulation workload.", 14, "400", "#475569"))

    panel_width = 340
    gap = 20
    for index, (title, values, formatter) in enumerate(panels):
        add_chart_panel(elements, 32 + index * (panel_width + gap), 88, panel_width, 310, title, values, labels, colors, formatter)

    write_svg(VIS_DIR / "image_blur_quality_compare.svg", width, height, elements)


def create_structure_proxy_chart(data: dict[str, object]) -> None:
    proxy = data["structure_proxy"]
    rows = ["csa_aggressive", "original_seta", "seta_aw8_t7_half_fill"]
    columns = [
        ("low_carry_chain", "Low 8b carry path"),
        ("wide_fill_after_trigger", "Trigger fill scope"),
        ("runtime_parameters", "Runtime tuning"),
        ("lookup_or_compensation", "Lookup / compensation"),
        ("fixed_standalone_rtl", "Fixed standalone RTL"),
        ("paper_reproducibility", "Paper reproducibility"),
    ]

    cell_w = 170
    cell_h = 58
    row_label_w = 220
    width = row_label_w + len(columns) * cell_w + 40
    height = 120 + len(rows) * cell_h + 40
    elements = [svg_rect(0, 0, width, height, "#f8fafc")]
    elements.append(svg_text(28, 38, "Structure Complexity Proxy", 26, "700"))
    elements.append(svg_text(28, 62, "This is a structural proxy only; it is not measured silicon area, power, or timing.", 14, "400", "#475569"))

    for col_index, (_, title) in enumerate(columns):
        x = row_label_w + col_index * cell_w + 20
        elements.append(svg_rect(x, 82, cell_w, cell_h, "#e2e8f0", "#cbd5e1", 12))
        elements.append(svg_text(x + cell_w / 2, 115, title, 12, "700", anchor="middle"))

    for row_index, key in enumerate(rows):
        y = 140 + row_index * cell_h
        elements.append(svg_rect(20, y, row_label_w - 20, cell_h, "#ffffff", "#cbd5e1", 12))
        elements.append(svg_text(34, y + 33, proxy[key]["label"], 14, "700"))
        for col_index, (field, _) in enumerate(columns):
            x = row_label_w + col_index * cell_w + 20
            fill = "#ffffff"
            value = proxy[key][field]
            if value.startswith("Yes") or value == "Strong":
                fill = "#dcfce7"
            elif value.startswith("No"):
                fill = "#fef2f2"
            elif value == "Moderate":
                fill = "#fff7ed"
            elif value == "Good":
                fill = "#dbeafe"
            elements.append(svg_rect(x, y, cell_w, cell_h, fill, "#cbd5e1", 12))
            elements.append(svg_text(x + cell_w / 2, y + 24, value, 11, "600", "#0f172a", "middle"))

    write_svg(VIS_DIR / "structure_complexity_proxy.svg", width, height, elements)


def create_visualizations(data: dict[str, object]) -> None:
    VIS_DIR.mkdir(parents=True, exist_ok=True)
    create_error_metrics_chart(data)
    create_bias_distribution_chart(data)
    create_regression_status_matrix(data)
    create_bubble_sort_focus_chart(data)
    create_image_blur_chart(data)
    create_structure_proxy_chart(data)


def bubble_sort_summary(regression_results: dict[str, object]) -> dict[str, object]:
    result: dict[str, object] = {}
    for config_key in REGRESSION_CONFIGS:
        program_data = regression_results["configs"][config_key]["programs"]["sample/bubble_sort"]
        result[config_key] = {
            "label": REGRESSION_CONFIGS[config_key]["label"],
            "status": program_data["status"],
            "cycles": program_data["cycles"],
            "timeout": program_data["status"] == "TIMEOUT",
        }
    return result


def choose_program_stability_summary(data: dict[str, object]) -> str:
    regression = data["regression_results"]["configs"]
    csa = regression["csa_aggressive"]
    original = regression["original_seta"]
    half_fill = regression["seta_aw8_t7_half_fill"]

    if csa["failed"] > 0 and original["failed"] > 0 and half_fill["failed"] > 0:
        return "按当前仓库和本次重新运行的结果，除了 exact 基线之外，`CSA aggressive`、`original SETA` 和 `SETA_AW8_T7_half_fill` 三条单路近似 ALU 路径都在 sample/user 回归中出现了 `TIMEOUT`。这说明此前文档中的旧回归口径不能直接沿用到当前代码状态，也说明单路近似直接进入主 ALU 路径仍然具有较高程序级风险。"
    if half_fill["failed"] == 0 and original["failed"] == 0 and csa["timeouts"] > 0:
        return "当前回归显示，`CSA aggressive` 至少在部分 sample/user 程序上出现 `TIMEOUT`，而 `original SETA` 与 `SETA_AW8_T7_half_fill` 仍能完成同一组程序，说明基于 SETA 的路径在程序级稳定性上更接近“可实际打开”的 ALU 近似方案。"
    if half_fill["failed"] > original["failed"]:
        return "当前回归没有支持“half_fill 比 original SETA 更稳定”这一结论：`SETA_AW8_T7_half_fill` 的失败/超时数量高于 `original SETA`。结合补充的 mixed-cin 误差统计，这说明其当前 `high_cin = trigger | cin` 处理在一般 ALU 路径上仍存在风险，需要后续进一步收敛。"
    if csa["timeouts"] > 0:
        return "当前回归再次验证了激进 CSA 的程序级风险：它更容易在控制敏感程序上出现 `TIMEOUT`。相比之下，SETA 家族路径至少保持了更好的可运行性。"
    return "当前回归中三种配置都能完成大部分程序，因此程序级差异更多体现在是否出现个别 fail/timeout，而不是 cycle 收敛本身。需要强调的是，当程序 cycle 一致时，这并不意味着 half_fill 带来了程序级加速；它的价值仍主要在硬件结构和误差分布层面。"


def choose_atmr_summary(data: dict[str, object]) -> str:
    regression = data["regression_results"]["configs"]
    random_add_only = data["random_error_metrics"]["add_only"]
    mixed_cin = data["random_error_metrics"]["mixed_cin"]
    low8_add_only = data["low8_exhaustive_metrics"]["add_only"]

    if regression["seta_aw8_t7_half_fill"]["failed"] == 0:
        return (
            "就 ATMR lane 设计而言，half_fill 的价值在于它保留了 `AW=8`、`T=7` 和 `OR` 型低位主结构，同时在 `cin=0` 的加法主场景下相对 original SETA 降低了 `MAE`、`Mean Error` 和 `MaxAE`，因此更容易形成“结构固定、误差分布较 original fill1 更温和”的近似 lane。"
        )
    return (
        "就 ATMR lane 设计而言，half_fill 仍然具有结构上的吸引力：它是固定 RTL、稀疏 fill、无低位完整进位链的 SETA 工程变体，而且在 `cin=0` 的低8位隔离测试中相对 original SETA 降低了 `MAE`（"
        f"{low8_add_only['original_seta']['mae']:.3f} -> {low8_add_only['seta_aw8_t7_half_fill']['mae']:.3f}"
        "）与 `Mean Error`。但当前 mixed-cin 随机结果和程序级回归也表明，若直接将其作为通用 ALU 默认近似路径，仍需进一步处理 `cin` 相关风险。"
    )


def generate_analysis_markdown(data: dict[str, object]) -> None:
    random_add_only = data["random_error_metrics"]["add_only"]
    random_mixed = data["random_error_metrics"]["mixed_cin"]
    low8_add_only = data["low8_exhaustive_metrics"]["add_only"]
    image_modes = data["image_blur_metrics"]["modes"]
    regression = data["regression_results"]["configs"]
    bubble = data["bubble_sort_results"]
    structure = data["structure_proxy"]

    low8_mae_improve = -percent_delta(low8_add_only["original_seta"]["mae"], low8_add_only["seta_aw8_t7_half_fill"]["mae"]) * 100.0
    low8_bias_improve = -percent_delta(abs(low8_add_only["original_seta"]["mean_error"]), abs(low8_add_only["seta_aw8_t7_half_fill"]["mean_error"])) * 100.0
    low8_maxae_improve = -percent_delta(low8_add_only["original_seta"]["maxae"], low8_add_only["seta_aw8_t7_half_fill"]["maxae"]) * 100.0

    random_mae_improve = -percent_delta(random_add_only["original_seta"]["mae"], random_add_only["seta_aw8_t7_half_fill"]["mae"]) * 100.0
    random_bias_improve = -percent_delta(abs(random_add_only["original_seta"]["mean_error"]), abs(random_add_only["seta_aw8_t7_half_fill"]["mean_error"])) * 100.0

    csa_timeout = regression["csa_aggressive"]["timeouts"] > 0
    half_fill_failed = regression["seta_aw8_t7_half_fill"]["failed"] > 0

    lines: list[str] = []
    lines.append("# SETA_AW8_T7_half_fill 与 CSA / Original SETA 对比分析")
    lines.append("")
    lines.append("## 1. 实验目的")
    lines.append("当前 phoeniX 平台中与 ALU 加法路径直接相关的近似方案至少有三类：平台内置的 `CSA` 近似加法器、原始 `original SETA` 加法器，以及新增固定结构 `SETA_AW8_T7_half_fill`。本实验从结构、随机误差、低8位穷举误差、系统 sample/user 程序可运行性、bubble_sort 代表程序以及主机侧图像 blur workload 六个层面，对三种加法器进行统一比较，以判断哪一种更适合作为论文主实现与后续 ATMR 近似 lane 的工程候选。")
    lines.append("")
    lines.append("在当前 ALU 中，`control_status_register[0]` 用于打开近似模式，`control_status_register[2:1]` 用于选择近似电路：`00=CSA`、`01=SETA`、`10=ATMR`、`11=optimized SETA`。因此，本文的单路比较口径分别采用：`exact -> alucsr=0x0`、`CSA aggressive -> alucsr=0x1`、`original SETA -> alucsr=0x3`、`SETA_AW8_T7_half_fill -> alucsr=0x3 + -DUSE_SETA_AW8_T7_HALF_FILL`。")
    lines.append("")
    lines.append("## 2. 三种加法器结构对比")
    lines.append("")
    lines.append("| 加法器 | 近似区宽度 | 触发位 | 低位基础逻辑 | 触发后填充方式 | 低位完整进位链 | 固定结构 | 运行时参数 | 论文复现性 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    lines.append("| CSA aggressive | 8-bit | 无 | Error-configurable FA + BU/MUX | 无 fill | 有近似 8-bit carry path | 内置电路，但误差配置由 CSR 选 | 有 | 中等 |")
    lines.append("| original SETA | 8-bit | T=7 | OR | `trigger` 命中后 `bit[6:0] fill1` | 无 | 主路径固定，但仍是参数化模块 | 无单路运行时调参 | 良好 |")
    lines.append("| SETA_AW8_T7_half_fill | 8-bit | T=7 | OR | `trigger` 命中后仅 `bit6=1` | 无 | 是，独立固定 RTL | 无 | 很强 |")
    lines.append("")
    lines.append("需要特别强调的是，`SETA_AW8_T7_half_fill` 并没有缩小近似区，也没有回到低位完整加法。它仍然保持 `AW=8`、`T=7` 和 `OR` 型低位主结构，只是把 original SETA 的大范围 `fill1` 收敛成“只拉高 `bit6`”的稀疏 `half_fill`。因此，它的目标并不是追求所有误差指标都压倒 `CSA aggressive`，而是在不引入低位完整进位链、查表或补偿器的前提下，降低 original SETA 的 lower-fill 偏置。")
    lines.append("")
    lines.append("## 3. 功能与程序级稳定性对比")
    lines.append("")
    lines.append(f"本次统一回归通过 `run_all_tests.sh` 对 exact、`CSA aggressive`、`original SETA` 和 `SETA_AW8_T7_half_fill` 四组配置重新执行 sample/user 程序，且 half_fill 配置明确通过 `--use-half-fill-seta` 传入 `-DUSE_SETA_AW8_T7_HALF_FILL`。回归超时阈值设为 `{data['regression_results']['timeout_seconds']} s`。")
    lines.append("")
    lines.append("| 配置 | Passed | Failed | Skipped | Timeouts | bubble_sort | bubble_sort cycles |")
    lines.append("| --- | ---: | ---: | ---: | ---: | --- | ---: |")
    for config_key in REGRESSION_CONFIGS:
        summary = regression[config_key]
        bubble_row = bubble[config_key]
        lines.append(
            f"| {REGRESSION_CONFIGS[config_key]['label']} | {summary['passed']} | {summary['failed']} | {summary['skipped']} | {summary['timeouts']} | {bubble_row['status']} | "
            + (f"{bubble_row['cycles']}" if bubble_row["cycles"] is not None else "-")
            + " |"
        )
    lines.append("")
    lines.append(choose_program_stability_summary(data))
    lines.append("")
    if half_fill_failed:
        lines.append("这一点对于论文表述非常关键：当前结果并不支持把 `SETA_AW8_T7_half_fill` 直接写成“比 original SETA 更稳定的通用 ALU 替代路径”。更准确的说法应该是，它是一种结构上更固定、fill 偏置更弱的工程变体，但当前 `cin` 处理策略仍需进一步验证。")
    else:
        lines.append("如果只看程序可运行性，当前结果支持将 `SETA_AW8_T7_half_fill` 作为“默认不破坏原始 SETA 回归”的固定结构候选。这一优势对论文工程实现很重要，因为它说明该模块不是纯主机侧模型，而是已经具备实际接入 phoeniX ALU 的可运行性。")
    lines.append("")
    lines.append("## 4. 随机误差与低位穷举误差对比")
    lines.append("")
    lines.append("为了把“填充策略本身”的影响与 `cin` 路径影响区分开来，本文分别给出两组统计：")
    lines.append("1. `Random ADD-only (cin=0)`：100000 组随机 32 位加法，只比较加法主场景。")
    lines.append("2. `Low8 exhaustive (upper=0, cin=0)`：穷举 `A[7:0]`、`B[7:0]`，高位固定为 0，专门观察低位 fill 结构。")
    lines.append("")
    lines.append("| 配置 | Random MAE | Random NMED | Random MaxAE | Random Error Rate | Random Mean Error | Low8 MAE | Low8 Mean Error | Low8 MaxAE |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for key in CONFIGS:
        lines.append(
            f"| {CONFIGS[key]['label']} | {random_add_only[key]['mae']:.3f} | {random_add_only[key]['nmed']:.3e} | {random_add_only[key]['maxae']} | {random_add_only[key]['error_rate'] * 100:.2f}% | {random_add_only[key]['mean_error']:.3f} | "
            f"{low8_add_only[key]['mae']:.3f} | {low8_add_only[key]['mean_error']:.3f} | {low8_add_only[key]['maxae']} |"
        )
    lines.append("")
    lines.append(
        f"从 add-only 随机统计和 low8 穷举统计都可以看到，`SETA_AW8_T7_half_fill` 相对 `original SETA` 确实抑制了 `fill1` 带来的正偏置：在 `Random ADD-only` 统计中，`MAE` 从 {random_add_only['original_seta']['mae']:.3f} 下降到 {random_add_only['seta_aw8_t7_half_fill']['mae']:.3f}（改善 {random_mae_improve:.2f}%），`Mean Error` 的绝对值从 {abs(random_add_only['original_seta']['mean_error']):.3f} 降到 {abs(random_add_only['seta_aw8_t7_half_fill']['mean_error']):.3f}（改善 {random_bias_improve:.2f}%）；在 `Low8 exhaustive` 中，`MAE` 从 {low8_add_only['original_seta']['mae']:.3f} 下降到 {low8_add_only['seta_aw8_t7_half_fill']['mae']:.3f}（改善 {low8_mae_improve:.2f}%），`Mean Error` 绝对值改善 {low8_bias_improve:.2f}%，`MaxAE` 也从 {low8_add_only['original_seta']['maxae']} 降到 {low8_add_only['seta_aw8_t7_half_fill']['maxae']}（改善 {low8_maxae_improve:.2f}%）。"
    )
    lines.append("")
    lines.append("但这并不意味着 half_fill 全面优于 `CSA aggressive`。当前 `Random ADD-only` 结果恰恰表明：`CSA aggressive` 的 `MAE` 仍低于 two SETA 方案，而 `SETA_AW8_T7_half_fill` 的优势更多体现在相对 original SETA 的偏置抑制，以及相对 `CSA aggressive` 的部分 worst-case 收敛（如 `MaxAE` 更低）上。")
    lines.append("")
    lines.append("另外，补充的 `mixed-cin` 统计还揭示了当前工程实现的重要限制：")
    lines.append("")
    lines.append("| 配置 | Mixed-cin MAE | Mixed-cin Mean Error | Mixed-cin MaxAE | Mixed-cin Error Rate |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for key in CONFIGS:
        lines.append(
            f"| {CONFIGS[key]['label']} | {random_mixed[key]['mae']:.3f} | {random_mixed[key]['mean_error']:.3f} | {random_mixed[key]['maxae']} | {random_mixed[key]['error_rate'] * 100:.2f}% |"
        )
    lines.append("")
    lines.append("可以看到，`SETA_AW8_T7_half_fill` 在 mixed-cin 条件下出现了明显更强的正偏置。这与当前固定模块采用 `high_cin = trigger | cin` 的工程折中直接相关。也就是说，half_fill 的主要优势更适合表述为“在加法主场景和低位 fill 结构层面抑制了 original SETA 偏置”，而不应写成“对所有 `ADD/SUB` 场景都无条件更优”。")
    lines.append("")
    lines.append("## 5. 图像 blur workload 对比")
    lines.append("")
    lines.append("针对 `16x16` synthetic image 的 `3x3 box blur`，本文分别比较 exact、`CSA aggressive`、`CSA medium`、`CSA conservative`、`original SETA` 和 `SETA_AW8_T7_half_fill`。结果如下：")
    lines.append("")
    lines.append("| 配置 | MAE | NMAE | MaxAE | Changed pixels | Pixels within 1 LSB | PSNR | SSIM |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for key in ("exact", "csa_aggressive", "csa_medium", "csa_conservative", "original_seta", "seta_aw8_t7_half_fill"):
        metrics = image_modes[key]
        lines.append(
            f"| {metrics['label']} | {metrics['mae']:.3f} | {metrics['nmae']:.4f} | {metrics['maxae']} | {metrics['changed_pixels']} | {metrics['within1_pixels']} | "
            + (f"{metrics['psnr']:.2f}" if not math.isinf(metrics["psnr"]) else "inf")
            + f" | {metrics['ssim']:.4f} |"
        )
    lines.append("")
    lines.append("这组 blur 结果再次说明图像质量具有明显的 workload 相关性。当前 `3x3 box blur` 并没有支持“SETA 图像质量最好”的说法：`CSA aggressive` 的 `MAE` 仍低于两条 SETA 路径，而 `SETA_AW8_T7_half_fill` 与 `original SETA` 在这个 workload 上得到的统计值完全一致。")
    lines.append("")
    lines.append("因此，更合理的结论应当是：")
    lines.append("1. half_fill 的结构优化方向在低位 fill 偏置层面是有效的；")
    lines.append("2. 但单一路径图像质量并不能仅凭一种 workload 下的 `MAE/PSNR/SSIM` 就宣称全面优于某个 CSA 配置；")
    lines.append("3. 这也恰好支持论文主线，即单路近似难以覆盖所有 workload，需要配合 ATMR 和 workload-aware CSR 切换。")
    lines.append("")
    lines.append("## 6. 结构复杂度与工程实现价值")
    lines.append("")
    lines.append("即使不引入真实综合面积/功耗数字，`SETA_AW8_T7_half_fill` 仍然具备明显的工程实现价值：")
    lines.append("1. 它是固定结构、独立可综合 RTL，论文表达比 `seta_adder_optimized` 清晰得多。")
    lines.append("2. 它保留了 `AW=8`、`T=7` 和 `OR` 型低位主结构，没有缩小近似区，也没有偷偷退回低位完整加法。")
    lines.append("3. 它用稀疏 `half_fill` 替代 original SETA 的大范围 `fill1`，在 `cin=0` 的加法主场景下确实降低了系统性正偏置。")
    lines.append("4. 它不引入低位完整进位链，不引入补偿器、乘法器和查表单元。")
    lines.append("5. 它已经具有独立 testbench、Python 参考模型和 ALU 宏接入路径，默认不定义宏时也不会破坏仓库原有行为。")
    lines.append("")
    lines.append("需要强调的是，这一节讨论的是“结构复杂度代理”和“工程复现价值”，而不是后端真实面积、功耗或时序结论。若要声称功耗优势，后续仍需结合工艺库、时序约束和 SAIF/VCD 切换活动进行分析。")
    lines.append("")
    lines.append("## 7. 对 ATMR 架构的意义")
    lines.append("")
    lines.append(choose_atmr_summary(data))
    lines.append("")
    lines.append("与 `CSA aggressive` 相比，half_fill 的优势更适合定位在“固定结构、误差来源更可描述、便于与投票阈值联动建模”的工程层面，而不是在所有误差指标上压倒性更优。与 `original SETA` 相比，它的价值则更直接：在不增加完整进位链和复杂补偿逻辑的前提下，确实缓解了 fill1 过强带来的偏置问题。")
    lines.append("")
    lines.append("## 8. 论文建议结论")
    lines.append("")
    if half_fill_failed:
        lines.append(
            "实验结果表明，`SETA_AW8_T7_half_fill` 在保持 `AW=8`、`T=7` 和低位 `OR` 近似主结构不变的前提下，通过将 original SETA 的大范围 `fill1` 修改为稀疏 `half_fill`，在 `cin=0` 的加法主场景和低8位隔离测试中降低了触发后的系统性正偏置。但当前结果同样表明，其优势并不表现为在所有 workload 和所有误差指标上全面优于 `CSA aggressive`，而且在 mixed-cin 条件和程序级回归中仍暴露出 `cin` 相关风险。因此，更稳妥的论文表述应当是：`SETA_AW8_T7_half_fill` 是一种具有固定结构、偏置抑制和较好论文复现性的 SETA 工程变体，它验证了在 `AW>=8` 约束下弱化 original fill1 的优化方向是有效的；但若要把它作为通用 ALU 默认近似路径或 ATMR 近似 lane 的最终实现，仍需进一步处理 `cin` 对高位边界估计的影响。"
        )
    else:
        lines.append(
            "实验结果表明，`SETA_AW8_T7_half_fill` 在保持 `AW=8`、`T=7` 和低位 `OR` 近似主结构不变的前提下，通过将 original SETA 的大范围 `fill1` 修改为稀疏 `half_fill`，在随机加法和低8位穷举统计中降低了触发后的系统性正偏置。与平台内置 `CSA aggressive` 相比，该结构的主要优势并不是在所有误差指标和所有 workload 上全面占优，而是在固定结构、偏置抑制、程序稳定性与 ATMR 可建模性之间提供了更平衡的折中；与 `original SETA` 相比，它在不增加完整进位链和复杂补偿逻辑的情况下改善了 lower-fill 过强的问题。因此，本文可将 `SETA_AW8_T7_half_fill` 作为后续 ATMR 近似 lane 的主要工程实现之一，但仍需明确说明其功耗和最终后端收益还需要结合工艺库、时序约束与切换活动进一步验证。"
        )

    ANALYSIS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_json_payload(
    random_add_only: dict[str, object],
    random_mixed: dict[str, object],
    low8_add_only: dict[str, object],
    low8_mixed: dict[str, object],
    regression_results: dict[str, object],
    image_blur_metrics: dict[str, object],
) -> dict[str, object]:
    return {
        "configs": CONFIGS,
        "random_error_metrics": {
            "add_only": random_add_only,
            "mixed_cin": random_mixed,
        },
        "low8_exhaustive_metrics": {
            "add_only": low8_add_only,
            "mixed_cin": low8_mixed,
        },
        "regression_results": regression_results,
        "bubble_sort_results": bubble_sort_summary(regression_results),
        "image_blur_metrics": image_blur_metrics,
        "structure_proxy": build_structure_proxy(),
    }


def print_console_summary(data: dict[str, object]) -> None:
    random_add_only = data["random_error_metrics"]["add_only"]
    random_mixed = data["random_error_metrics"]["mixed_cin"]
    regression = data["regression_results"]["configs"]

    print("CSA / SETA / Half-Fill comparison complete.")
    print(f"JSON: {JSON_PATH}")
    print(f"Analysis: {ANALYSIS_PATH}")
    print("Core random ADD-only MAE:")
    for key in CONFIGS:
        print(
            f"  {CONFIGS[key]['label']}: MAE={random_add_only[key]['mae']:.3f}, "
            f"MeanError={random_add_only[key]['mean_error']:.3f}, MaxAE={random_add_only[key]['maxae']}"
        )
    print("Supplementary mixed-cin MAE:")
    for key in CONFIGS:
        print(
            f"  {CONFIGS[key]['label']}: MAE={random_mixed[key]['mae']:.3f}, "
            f"MeanError={random_mixed[key]['mean_error']:.3f}, MaxAE={random_mixed[key]['maxae']}"
        )
    print("Regression summary:")
    for key in REGRESSION_CONFIGS:
        item = regression[key]
        print(
            f"  {REGRESSION_CONFIGS[key]['label']}: "
            f"PASS={item['passed']} FAIL={item['failed']} SKIP={item['skipped']} TIMEOUT={item['timeouts']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run unified CSA / SETA / half-fill comparison experiments.")
    parser.add_argument("--random-cases", type=int, default=100000, help="Number of random 32-bit ADD-only and mixed-cin samples.")
    parser.add_argument("--timeout-seconds", type=int, default=PROGRAM_TIMEOUT_SECONDS, help="Per-program timeout for run_all_tests.sh.")
    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    VIS_DIR.mkdir(parents=True, exist_ok=True)

    random_add_only = {
        key: compute_random_error_metrics(MODEL_TABLE[key], args.random_cases, RANDOM_SEED + index, mixed_cin=False)
        for index, key in enumerate(CONFIGS)
    }
    random_mixed = {
        key: compute_random_error_metrics(MODEL_TABLE[key], args.random_cases, RANDOM_SEED + 100 + index, mixed_cin=True)
        for index, key in enumerate(CONFIGS)
    }
    low8_add_only = {
        key: compute_low8_exhaustive_metrics(MODEL_TABLE[key], [0])
        for key in CONFIGS
    }
    low8_mixed = {
        key: compute_low8_exhaustive_metrics(MODEL_TABLE[key], [0, 1])
        for key in CONFIGS
    }
    regression_results = run_regression_suite(args.timeout_seconds)
    image_blur_metrics = compute_image_blur_metrics()

    data = build_json_payload(
        random_add_only,
        random_mixed,
        low8_add_only,
        low8_mixed,
        regression_results,
        image_blur_metrics,
    )

    JSON_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    create_visualizations(data)
    generate_analysis_markdown(data)
    print_console_summary(data)


if __name__ == "__main__":
    main()
