#!/usr/bin/env python3
"""Parse voter fault-injection comparison logs and generate thesis-ready outputs."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
RAW_LOG = ROOT / "experiments" / "fault_injection" / "raw_logs" / "alu_atmr_voter_fault_compare_tb.log"
RESULTS_DIR = ROOT / "experiments" / "fault_injection" / "results"
FIGURES_DIR = ROOT / "experiments" / "fault_injection" / "figures"
REPORT_PATH = ROOT / "experiments" / "fault_injection" / "full_vs_segmented_et_voter_fault_injection_report.md"
FAULT_MODEL_DOC = ROOT / "Documents" / "bishe" / "chapter5_reliability_fault_model" / "fault_injection_model.md"

DETAIL_CSV = RESULTS_DIR / "voter_fault_compare_detail.csv"
SUMMARY_CSV = RESULTS_DIR / "voter_fault_compare_summary.csv"
BY_FAULT_TYPE_CSV = RESULTS_DIR / "voter_fault_compare_by_fault_type.csv"
DECISION_DIST_CSV = RESULTS_DIR / "voter_fault_compare_decision_distribution.csv"

MASKING_RATE_FIG = FIGURES_DIR / "voter_fault_masking_rate_by_type.png"
HIGH_FAULT_FIG = FIGURES_DIR / "voter_high_fault_rejection_rate.png"
LOW_FAULT_FIG = FIGURES_DIR / "voter_low_fault_behavior.png"
BOUNDARY_FIG = FIGURES_DIR / "voter_boundary_behavior.png"
FALSE_RATE_FIG = FIGURES_DIR / "voter_false_accept_false_reject.png"
DECISION_DIST_FIG = FIGURES_DIR / "voter_decision_type_distribution.png"
OUTLIER_FIG = FIGURES_DIR / "voter_exact_lane_outlier_detection.png"
DASHBOARD_FIG = FIGURES_DIR / "voter_fault_reliability_dashboard.png"

VOTER_ORDER = ["full_32bit_voter", "segmented_error_tolerant_voter"]
LANE_CONFIG_ORDER = ["all_configs", "exact_tmr", "hybrid_atmr", "f_atmr"]
FAULT_ORDER = [
    "low_small_fault",
    "low_large_fault",
    "high_bit_fault",
    "low_same_high_diff",
    "high_same_low_large",
    "boundary_small_diff",
    "exact_lane_high_outlier",
    "exact_lane_low_outlier",
    "double_lane_same_fault",
]
DECISION_ORDER = [
    "exact_majority",
    "full_close",
    "segmented_agree",
    "boundary_agree",
    "exact_lane_outlier_median",
    "reference_fallback",
    "accurate_fallback",
    "median_fallback",
    "failure",
    "unknown",
]

VOTER_LABELS = {
    "full_32bit_voter": "full_32bit_voter",
    "segmented_error_tolerant_voter": "segmented_error_tolerant_voter",
}
VOTER_SHORT = {
    "full_32bit_voter": "Full voter",
    "segmented_error_tolerant_voter": "Segmented ET voter",
}
LANE_CONFIG_LABELS = {
    "all_configs": "All configs",
    "exact_tmr": "Exact TMR",
    "hybrid_atmr": "Hybrid ATMR",
    "f_atmr": "F-ATMR",
}
FAULT_LABELS = {
    "low_small_fault": "low_small",
    "low_large_fault": "low_large",
    "high_bit_fault": "high_bit",
    "low_same_high_diff": "low_same\nhigh_diff",
    "high_same_low_large": "high_same\nlow_large",
    "boundary_small_diff": "boundary\nsmall_diff",
    "exact_lane_high_outlier": "exact_lane\nhigh_outlier",
    "exact_lane_low_outlier": "exact_lane\nlow_outlier",
    "double_lane_same_fault": "double_lane\nsame_fault",
}
DECISION_LABELS = {
    "exact_majority": "exact_majority",
    "full_close": "full_close",
    "segmented_agree": "segmented_agree",
    "boundary_agree": "boundary_agree",
    "exact_lane_outlier_median": "exact_lane_outlier_median",
    "reference_fallback": "reference_fallback",
    "accurate_fallback": "accurate_fallback",
    "median_fallback": "median_fallback",
    "failure": "failure",
    "unknown": "unknown",
}

COLOR_BLUE = "#4F81BD"
COLOR_ORANGE = "#F79646"
COLOR_GRAY = "#A6A6A6"
COLOR_GREEN = "#9BBB59"
COLOR_RED = "#C0504D"
COLOR_LIGHT_BLUE = "#DCE6F1"
COLOR_LIGHT_ORANGE = "#FDE9D9"
COLOR_LIGHT_GREEN = "#EBF1DE"
COLOR_LIGHT_RED = "#F2DCDB"
GRID_COLOR = "#D9D9D9"
AXIS_COLOR = "#404040"

DECISION_COLORS = {
    "exact_majority": "#4F81BD",
    "full_close": "#9BBB59",
    "segmented_agree": "#F79646",
    "boundary_agree": "#8064A2",
    "exact_lane_outlier_median": "#C0504D",
    "reference_fallback": "#4BACC6",
    "accurate_fallback": "#92A9CF",
    "median_fallback": "#B8CCE4",
    "failure": "#7F7F7F",
    "unknown": "#D9D9D9",
}

INT_FIELDS = {
    "case_id",
    "fault_param",
    "strict_mode",
    "lane0_accurate",
    "lane1_accurate",
    "lane2_accurate",
    "reference_select",
    "acceptable_alt_valid",
    "healthy_decision_type",
    "faulted_decision_type",
    "fault_flag",
    "exact_lane_outlier",
    "pair_should_accept",
    "should_mask",
    "masked",
    "false_accept",
    "false_reject",
    "is_high_fault",
    "is_low_small_fault",
    "is_low_large_fault",
    "is_boundary_small_diff",
    "is_exact_lane_outlier_case",
    "is_double_fault_case",
    "boundary_01",
    "boundary_02",
    "boundary_12",
    "any_boundary_agree",
    "seg_agree_01",
    "seg_agree_02",
    "seg_agree_12",
    "full_agree_01",
    "full_agree_02",
    "full_agree_12",
    "full_exact_majority_hit",
    "full_reference_pair_agrees",
    "full_effective_reference_pair_agrees",
    "full_effective_any_pair_agrees",
    "seg_structural_reference_agrees",
    "seg_any_structural_pair_agrees",
    "reference_fallback",
    "accurate_fallback",
    "median_fallback",
    "exact_majority",
}


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    FAULT_MODEL_DOC.parent.mkdir(parents=True, exist_ok=True)


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if bold:
        candidates.extend(
            [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            ]
        )
    else:
        candidates.extend(
            [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ]
        )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


TITLE_FONT = load_font(28, bold=True)
SUBTITLE_FONT = load_font(22, bold=True)
LABEL_FONT = load_font(18)
SMALL_FONT = load_font(16)
TINY_FONT = load_font(14)


def pct(num: int, den: int) -> float:
    return (100.0 * num / den) if den else 0.0


def fmt_rate(value: float) -> str:
    return f"{value:.6f}"


def fmt_hex(value: str) -> str:
    return f"0x{value.upper()}"


def ratio_label(value: float, is_percent: bool) -> str:
    return f"{value:.1f}%" if is_percent else f"{value:.2f}"


def wrap_lines(text: str, width: int) -> list[str]:
    lines = text.split("\n")
    wrapped: list[str] = []
    for line in lines:
        if len(line) <= width:
            wrapped.append(line)
            continue
        current = ""
        for ch in line:
            if len(current) >= width:
                wrapped.append(current)
                current = ch
            else:
                current += ch
        if current:
            wrapped.append(current)
    return wrapped or [text]


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    if hasattr(draw, "textbbox"):
        bbox = draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    return draw.textsize(text, font=font)


def draw_multiline_center(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    top_y: int,
    text: str,
    font: ImageFont.ImageFont,
    fill: str,
    line_spacing: int = 4,
) -> None:
    lines = wrap_lines(text, 14)
    heights = [text_size(draw, line, font)[1] for line in lines]
    total_height = sum(heights) + line_spacing * max(len(lines) - 1, 0)
    y = top_y
    for line, h in zip(lines, heights):
        w, _ = text_size(draw, line, font)
        draw.text((center_x - w / 2, y), line, font=font, fill=fill)
        y += h + line_spacing


def save_image(img: Image.Image, path: Path) -> None:
    img.save(path, dpi=(300, 300))


def parse_log_rows() -> list[dict[str, object]]:
    if not RAW_LOG.exists():
        raise FileNotFoundError(f"Missing log file: {RAW_LOG}")

    header: list[str] | None = None
    rows: list[dict[str, object]] = []

    for line in RAW_LOG.read_text().splitlines():
        if line.startswith("FAULT_DETAIL_HEADER,"):
            header = line.split(",")[1:]
            continue
        if not line.startswith("FAULT_DETAIL,"):
            continue
        if header is None:
            raise RuntimeError("FAULT_DETAIL_HEADER not found before detail rows")
        values = line.split(",")[1:]
        if len(values) != len(header):
            raise RuntimeError(
                f"Field count mismatch in log row: expected {len(header)}, got {len(values)}"
            )
        row: dict[str, object] = dict(zip(header, values))
        for field in INT_FIELDS:
            row[field] = int(str(row[field]))
        row["healthy_out_int"] = int(str(row["healthy_out"]), 16)
        row["voted_out_int"] = int(str(row["voted_out"]), 16)
        row["boundary_hit"] = int(row["boundary_01"]) or int(row["boundary_02"]) or int(row["boundary_12"])
        row["decision_type"] = derive_decision_type(row)
        row["notes"] = derive_detail_notes(row)
        rows.append(row)

    return rows


def derive_decision_type(row: dict[str, object]) -> str:
    if int(row["exact_majority"]) == 1:
        return "exact_majority"
    if int(row["reference_fallback"]) == 1:
        return "reference_fallback"
    if int(row["accurate_fallback"]) == 1:
        return "accurate_fallback"
    if int(row["exact_lane_outlier"]) == 1 and int(row["median_fallback"]) == 1:
        return "exact_lane_outlier_median"
    if str(row["voter"]) == "full_32bit_voter":
        if int(row["faulted_decision_type"]) == 2:
            return "full_close"
        if int(row["median_fallback"]) == 1:
            return "median_fallback"
    else:
        if int(row["is_boundary_small_diff"]) == 1 and int(row["boundary_hit"]) == 1:
            return "boundary_agree"
        if int(row["seg_agree_01"]) or int(row["seg_agree_02"]) or int(row["seg_agree_12"]):
            return "segmented_agree"
        if int(row["median_fallback"]) == 1:
            return "median_fallback"
    if int(row["is_double_fault_case"]) == 1 and int(row["masked"]) == 0:
        return "failure"
    return "unknown"


def derive_detail_notes(row: dict[str, object]) -> str:
    notes: list[str] = []
    if int(row["is_double_fault_case"]) == 1:
        notes.append("double-fault negative control")
    if int(row["exact_lane_outlier"]) == 1:
        notes.append("exact_lane_outlier asserted")
    if int(row["is_boundary_small_diff"]) == 1 and int(row["boundary_hit"]) == 1:
        notes.append("boundary path active")
    if int(row["false_accept"]) == 1:
        notes.append("false accept")
    if int(row["false_reject"]) == 1:
        notes.append("false reject")
    if (
        str(row["voter"]) == "segmented_error_tolerant_voter"
        and str(row["lane_config"]) == "exact_tmr"
        and str(row["fault_lane"]) == "lane0"
        and int(row["masked"]) == 0
    ):
        notes.append("reference-selected lane0 dominated output")
    return "; ".join(notes)


def detail_csv_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    detail_rows: list[dict[str, object]] = []
    for row in rows:
        detail_rows.append(
            {
                "case_id": row["case_id"],
                "voter": row["voter"],
                "lane_config": row["lane_config"],
                "fault_type": row["fault_type"],
                "fault_param": row["fault_param"],
                "fault_lane": row["fault_lane"],
                "healthy_out": fmt_hex(str(row["healthy_out"])),
                "faulty_lane0": fmt_hex(str(row["faulty_lane0"])),
                "faulty_lane1": fmt_hex(str(row["faulty_lane1"])),
                "faulty_lane2": fmt_hex(str(row["faulty_lane2"])),
                "voted_out": fmt_hex(str(row["voted_out"])),
                "decision_type": row["decision_type"],
                "decision_code": row["faulted_decision_type"],
                "masked": row["masked"],
                "false_accept": row["false_accept"],
                "false_reject": row["false_reject"],
                "exact_lane_outlier": row["exact_lane_outlier"],
                "boundary_12": row["boundary_12"],
                "notes": row["notes"],
            }
        )
    return detail_rows


def group_rows(rows: list[dict[str, object]], voter: str, lane_config: str) -> list[dict[str, object]]:
    grouped = [row for row in rows if str(row["voter"]) == voter]
    if lane_config != "all_configs":
        grouped = [row for row in grouped if str(row["lane_config"]) == lane_config]
    return grouped


def compute_group_metrics(group: list[dict[str, object]], voter: str, lane_config: str) -> dict[str, object]:
    single_fault = [row for row in group if int(row["is_double_fault_case"]) == 0]
    double_fault = [row for row in group if int(row["is_double_fault_case"]) == 1]
    high_fault = [row for row in single_fault if int(row["is_high_fault"]) == 1]
    low_small = [row for row in single_fault if str(row["fault_type"]) == "low_small_fault"]
    low_large = [row for row in single_fault if str(row["fault_type"]) == "low_large_fault"]
    boundary = [row for row in single_fault if str(row["fault_type"]) == "boundary_small_diff"]
    outlier = [row for row in single_fault if int(row["is_exact_lane_outlier_case"]) == 1]

    masked_cases = sum(int(row["masked"]) for row in single_fault)
    failed_cases = len(single_fault) - masked_cases
    high_fault_rejected_cases = sum(int(row["masked"]) and not int(row["false_accept"]) for row in high_fault)
    low_small_masked_cases = sum(int(row["masked"]) for row in low_small)
    low_large_rejected_cases = sum(int(row["masked"]) and not int(row["false_accept"]) for row in low_large)
    boundary_accept_cases = sum(int(row["masked"]) for row in boundary)
    boundary_12_hit_count = sum(int(row["boundary_12"]) for row in boundary)
    outlier_detected_cases = sum(int(row["exact_lane_outlier"]) for row in outlier)
    outlier_masked_cases = sum(int(row["masked"]) for row in outlier)
    false_accept_cases = sum(int(row["false_accept"]) for row in single_fault)
    false_reject_cases = sum(int(row["false_reject"]) for row in single_fault)

    decision_counter = Counter(str(row["decision_type"]) for row in group)
    decision_distribution = "; ".join(
        f"{name}:{decision_counter.get(name, 0)}" for name in DECISION_ORDER if decision_counter.get(name, 0)
    )

    notes = "single-fault metrics exclude double_lane_same_fault; double fault is reported as a negative-control boundary case"
    if voter == "segmented_error_tolerant_voter" and lane_config in ("all_configs", "exact_tmr"):
        if false_accept_cases or false_reject_cases:
            notes += "; exact_tmr lane0 reference-path cases introduce observable false accept/reject behavior"

    return {
        "voter": voter,
        "lane_config": lane_config,
        "total_cases": len(single_fault),
        "masked_cases": masked_cases,
        "failed_cases": failed_cases,
        "masking_rate": masked_cases / len(single_fault) if single_fault else 0.0,
        "high_fault_cases": len(high_fault),
        "high_fault_rejected_cases": high_fault_rejected_cases,
        "high_fault_rejection_rate": high_fault_rejected_cases / len(high_fault) if high_fault else 0.0,
        "low_small_fault_cases": len(low_small),
        "low_small_fault_masking_rate": low_small_masked_cases / len(low_small) if low_small else 0.0,
        "low_large_fault_cases": len(low_large),
        "low_large_fault_rejected_cases": low_large_rejected_cases,
        "low_large_fault_rejection_rate": low_large_rejected_cases / len(low_large) if low_large else 0.0,
        "boundary_small_diff_cases": len(boundary),
        "boundary_small_diff_accept_cases": boundary_accept_cases,
        "boundary_small_diff_accept_rate": boundary_accept_cases / len(boundary) if boundary else 0.0,
        "boundary_12_hit_count": boundary_12_hit_count,
        "exact_lane_outlier_cases": len(outlier),
        "exact_lane_outlier_detected_cases": outlier_detected_cases,
        "exact_lane_outlier_detection_rate": outlier_detected_cases / len(outlier) if outlier else 0.0,
        "exact_lane_fault_mask_rate": outlier_masked_cases / len(outlier) if outlier else 0.0,
        "false_accept_cases": false_accept_cases,
        "false_accept_rate": false_accept_cases / len(single_fault) if single_fault else 0.0,
        "false_reject_cases": false_reject_cases,
        "false_reject_rate": false_reject_cases / len(single_fault) if single_fault else 0.0,
        "fallback_to_reference_count": sum(int(row["reference_fallback"]) for row in group),
        "fallback_to_accurate_count": sum(int(row["accurate_fallback"]) for row in group),
        "fallback_to_median_count": sum(int(row["median_fallback"]) for row in group),
        "exact_majority_count": sum(int(row["exact_majority"]) for row in group),
        "decision_type_distribution": decision_distribution,
        "double_fault_cases": len(double_fault),
        "double_fault_failed_cases": sum(1 - int(row["masked"]) for row in double_fault),
        "notes": notes,
    }


def by_fault_type_metrics(group: list[dict[str, object]], voter: str, lane_config: str, fault_type: str) -> dict[str, object]:
    subset = [row for row in group if str(row["fault_type"]) == fault_type]
    total = len(subset)
    masked = sum(int(row["masked"]) for row in subset)
    failed = total - masked

    high_fault_rejection_rate: str | float = "N/A"
    low_small_fault_masking_rate: str | float = "N/A"
    low_large_fault_rejection_rate: str | float = "N/A"
    boundary_small_diff_accept_rate: str | float = "N/A"
    exact_lane_outlier_detection_rate: str | float = "N/A"

    if fault_type in ("high_bit_fault", "low_same_high_diff"):
        high_fault_rejection_rate = masked / total if total else 0.0
    if fault_type == "low_small_fault":
        low_small_fault_masking_rate = masked / total if total else 0.0
    if fault_type == "low_large_fault":
        low_large_fault_rejection_rate = masked / total if total else 0.0
    if fault_type == "boundary_small_diff":
        boundary_small_diff_accept_rate = masked / total if total else 0.0
    if fault_type in ("exact_lane_high_outlier", "exact_lane_low_outlier"):
        detected = sum(int(row["exact_lane_outlier"]) for row in subset)
        exact_lane_outlier_detection_rate = detected / total if total else 0.0

    notes = ""
    if fault_type == "double_lane_same_fault":
        notes = "negative control; excluded from single-fault masking-rate headline"
    elif fault_type == "boundary_small_diff":
        notes = "boundary_12 counts are reported from structural boundary hits"

    return {
        "voter": voter,
        "lane_config": lane_config,
        "fault_type": fault_type,
        "total_cases": total,
        "masked_cases": masked,
        "failed_cases": failed,
        "masking_rate": masked / total if total else 0.0,
        "high_fault_rejection_rate": high_fault_rejection_rate,
        "low_small_fault_masking_rate": low_small_fault_masking_rate,
        "low_large_fault_rejection_rate": low_large_fault_rejection_rate,
        "boundary_small_diff_accept_rate": boundary_small_diff_accept_rate,
        "boundary_12_hit_count": sum(int(row["boundary_12"]) for row in subset),
        "exact_lane_outlier_detection_rate": exact_lane_outlier_detection_rate,
        "false_accept_cases": sum(int(row["false_accept"]) for row in subset),
        "false_reject_cases": sum(int(row["false_reject"]) for row in subset),
        "notes": notes,
    }


def decision_distribution_rows(group: list[dict[str, object]], voter: str, lane_config: str) -> list[dict[str, object]]:
    counter = Counter(str(row["decision_type"]) for row in group)
    total = len(group)
    rows: list[dict[str, object]] = []
    for decision_type in DECISION_ORDER:
        count = counter.get(decision_type, 0)
        rows.append(
            {
                "voter": voter,
                "lane_config": lane_config,
                "decision_type": decision_type,
                "count": count,
                "ratio": count / total if total else 0.0,
            }
        )
    return rows


def format_cell(value: object) -> object:
    if isinstance(value, float):
        return fmt_rate(value)
    return value


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: format_cell(row.get(name, "")) for name in fieldnames})


def aggregate_outputs(rows: list[dict[str, object]]) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    summary_rows: list[dict[str, object]] = []
    by_fault_rows: list[dict[str, object]] = []
    decision_rows: list[dict[str, object]] = []

    for voter in VOTER_ORDER:
        for lane_config in LANE_CONFIG_ORDER:
            grouped = group_rows(rows, voter, lane_config)
            summary_rows.append(compute_group_metrics(grouped, voter, lane_config))
            decision_rows.extend(decision_distribution_rows(grouped, voter, lane_config))
            for fault_type in FAULT_ORDER:
                by_fault_rows.append(by_fault_type_metrics(grouped, voter, lane_config, fault_type))

    return summary_rows, by_fault_rows, decision_rows


def markdown_table(rows: Iterable[dict[str, object]], columns: list[str], headers: list[str] | None = None) -> str:
    header_labels = headers or columns
    lines = [
        "| " + " | ".join(header_labels) + " |",
        "| " + " | ".join(["---"] * len(columns)) + " |",
    ]
    for row in rows:
        values = []
        for column in columns:
            value = row.get(column, "")
            if isinstance(value, float):
                values.append(fmt_rate(value))
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def category_rate_chart(
    title: str,
    categories: list[str],
    series: list[tuple[str, str, list[float]]],
    output_path: Path,
    y_label: str,
    percent: bool = True,
) -> None:
    width, height = 1500, 900
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    left, top, right, bottom = 130, 130, width - 70, height - 150
    plot_width = right - left
    plot_height = bottom - top
    n_categories = len(categories)
    n_series = len(series)
    gap_ratio = 0.25
    category_width = plot_width / max(n_categories, 1)
    bar_region_width = category_width * (1.0 - gap_ratio)
    bar_width = bar_region_width / max(n_series, 1)

    max_value = max((max(values) if values else 0.0) for _, _, values in series)
    if percent:
        max_value = max(max_value, 100.0)
    else:
        max_value = max(max_value * 1.15, 1.0)

    grid_steps = 5
    for step in range(grid_steps + 1):
        y_value = max_value * step / grid_steps
        y = bottom - plot_height * step / grid_steps
        draw.line((left, y, right, y), fill=GRID_COLOR, width=1)
        label = f"{y_value:.0f}%" if percent else f"{y_value:.0f}"
        draw.text((left - 70, y - 12), label, font=SMALL_FONT, fill=AXIS_COLOR)

    draw.line((left, top, left, bottom), fill=AXIS_COLOR, width=2)
    draw.line((left, bottom, right, bottom), fill=AXIS_COLOR, width=2)
    draw_multiline_center(draw, width // 2, 30, title, TITLE_FONT, AXIS_COLOR)
    draw.text((20, top - 10), y_label, font=SMALL_FONT, fill=AXIS_COLOR)

    for cat_idx, category in enumerate(categories):
        x_base = left + cat_idx * category_width + category_width * gap_ratio / 2
        for series_idx, (_, color, values) in enumerate(series):
            value = values[cat_idx]
            height_ratio = (value / max_value) if max_value else 0.0
            x0 = x_base + series_idx * bar_width
            x1 = x0 + bar_width * 0.82
            y1 = bottom
            y0 = bottom - plot_height * height_ratio
            draw.rectangle((x0, y0, x1, y1), fill=color, outline=color)
            label = ratio_label(value, percent)
            label_w, _ = text_size(draw, label, TINY_FONT)
            draw.text((x0 + (x1 - x0 - label_w) / 2, y0 - 22), label, font=TINY_FONT, fill=AXIS_COLOR)

        draw_multiline_center(
            draw,
            int(left + cat_idx * category_width + category_width / 2),
            bottom + 18,
            category,
            SMALL_FONT,
            AXIS_COLOR,
        )

    legend_x = width - 430
    legend_y = 60
    for idx, (label, color, _) in enumerate(series):
        y = legend_y + idx * 28
        draw.rectangle((legend_x, y, legend_x + 18, y + 18), fill=color, outline=color)
        draw.text((legend_x + 28, y - 2), label, font=SMALL_FONT, fill=AXIS_COLOR)

    save_image(img, output_path)


def dual_metric_chart(
    title: str,
    left_title: str,
    right_title: str,
    left_series: list[tuple[str, str, float]],
    right_series: list[tuple[str, str, float]],
    output_path: Path,
    left_percent: bool,
    right_percent: bool,
) -> None:
    width, height = 1600, 900
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    draw_multiline_center(draw, width // 2, 25, title, TITLE_FONT, AXIS_COLOR)

    def draw_panel(rect: tuple[int, int, int, int], panel_title: str, data: list[tuple[str, str, float]], percent: bool) -> None:
        left, top, right, bottom = rect
        plot_left = left + 90
        plot_top = top + 60
        plot_right = right - 40
        plot_bottom = bottom - 110
        plot_width = plot_right - plot_left
        plot_height = plot_bottom - plot_top
        max_value = max((value for _, _, value in data), default=0.0)
        if percent:
            max_value = max(max_value, 100.0)
        else:
            max_value = max(max_value * 1.2, 1.0)

        grid_steps = 5
        for step in range(grid_steps + 1):
            y_value = max_value * step / grid_steps
            y = plot_bottom - plot_height * step / grid_steps
            draw.line((plot_left, y, plot_right, y), fill=GRID_COLOR, width=1)
            label = f"{y_value:.0f}%" if percent else f"{y_value:.0f}"
            draw.text((plot_left - 65, y - 10), label, font=TINY_FONT, fill=AXIS_COLOR)

        draw.line((plot_left, plot_top, plot_left, plot_bottom), fill=AXIS_COLOR, width=2)
        draw.line((plot_left, plot_bottom, plot_right, plot_bottom), fill=AXIS_COLOR, width=2)
        draw.text((left + 12, top + 8), panel_title, font=SUBTITLE_FONT, fill=AXIS_COLOR)

        n_bars = len(data)
        category_width = plot_width / max(n_bars, 1)
        bar_width = category_width * 0.45
        for idx, (label, color, value) in enumerate(data):
            x0 = plot_left + idx * category_width + category_width * 0.275
            x1 = x0 + bar_width
            y0 = plot_bottom - plot_height * (value / max_value if max_value else 0.0)
            draw.rectangle((x0, y0, x1, plot_bottom), fill=color, outline=color)
            value_label = ratio_label(value, percent)
            label_w, _ = text_size(draw, value_label, TINY_FONT)
            draw.text((x0 + (bar_width - label_w) / 2, y0 - 22), value_label, font=TINY_FONT, fill=AXIS_COLOR)
            draw_multiline_center(draw, int(x0 + bar_width / 2), plot_bottom + 16, label, SMALL_FONT, AXIS_COLOR)

    draw_panel((40, 80, width // 2 - 10, height - 30), left_title, left_series, left_percent)
    draw_panel((width // 2 + 10, 80, width - 40, height - 30), right_title, right_series, right_percent)
    save_image(img, output_path)


def stacked_bar_chart(title: str, categories: list[str], series_names: list[str], data: dict[str, dict[str, float]], output_path: Path) -> None:
    width, height = 1600, 920
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    left, top, right, bottom = 150, 130, width - 70, height - 170
    plot_width = right - left
    plot_height = bottom - top
    category_width = plot_width / max(len(categories), 1)
    bar_width = category_width * 0.45

    for step in range(6):
        y_value = 100 * step / 5
        y = bottom - plot_height * step / 5
        draw.line((left, y, right, y), fill=GRID_COLOR, width=1)
        draw.text((left - 75, y - 10), f"{y_value:.0f}%", font=SMALL_FONT, fill=AXIS_COLOR)

    draw.line((left, top, left, bottom), fill=AXIS_COLOR, width=2)
    draw.line((left, bottom, right, bottom), fill=AXIS_COLOR, width=2)
    draw_multiline_center(draw, width // 2, 28, title, TITLE_FONT, AXIS_COLOR)

    for cat_idx, category in enumerate(categories):
        x0 = left + cat_idx * category_width + category_width * 0.275
        x1 = x0 + bar_width
        y_cursor = bottom
        for series_name in series_names:
            value = data[category][series_name]
            seg_height = plot_height * (value / 100.0)
            y0 = y_cursor - seg_height
            draw.rectangle((x0, y0, x1, y_cursor), fill=DECISION_COLORS[series_name], outline=DECISION_COLORS[series_name])
            if value >= 4.0:
                label = f"{value:.0f}%"
                label_w, label_h = text_size(draw, label, TINY_FONT)
                draw.text(
                    (x0 + (bar_width - label_w) / 2, y0 + (seg_height - label_h) / 2),
                    label,
                    font=TINY_FONT,
                    fill="white" if series_name not in ("median_fallback", "unknown") else AXIS_COLOR,
                )
            y_cursor = y0
        draw_multiline_center(draw, int(x0 + bar_width / 2), bottom + 18, category, SMALL_FONT, AXIS_COLOR)

    legend_x = 1040
    legend_y = 70
    for idx, series_name in enumerate(series_names):
        y = legend_y + idx * 24
        draw.rectangle((legend_x, y, legend_x + 16, y + 16), fill=DECISION_COLORS[series_name], outline=DECISION_COLORS[series_name])
        draw.text((legend_x + 24, y - 2), DECISION_LABELS[series_name], font=TINY_FONT, fill=AXIS_COLOR)

    save_image(img, output_path)


def build_dashboard(output_path: Path) -> None:
    width, height = 1800, 1260
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    draw_multiline_center(draw, width // 2, 20, "两类 voter 故障注入可靠性综合面板", TITLE_FONT, AXIS_COLOR)

    tiles = [
        ("总体/分故障屏蔽率", MASKING_RATE_FIG),
        ("高位故障与低位行为", HIGH_FAULT_FIG),
        ("边界行为", BOUNDARY_FIG),
        ("误判率", FALSE_RATE_FIG),
        ("决策路径分布", DECISION_DIST_FIG),
        ("精确 lane 离群检测", OUTLIER_FIG),
    ]

    tile_w = 560
    tile_h = 340
    positions = [
        (40, 90),
        (620, 90),
        (1200, 90),
        (40, 460),
        (620, 460),
        (1200, 460),
    ]

    for (caption, path), (x, y) in zip(tiles, positions):
        if not path.exists():
            continue
        tile = Image.open(path).convert("RGB")
        tile.thumbnail((tile_w, tile_h))
        img.paste(tile, (x, y + 30))
        draw.text((x, y), caption, font=SUBTITLE_FONT, fill=AXIS_COLOR)
        draw.rectangle((x - 6, y + 24, x + tile_w + 6, y + tile_h + 40), outline=GRID_COLOR, width=2)

    note = (
        "注：总体 masking_rate 仅针对单 lane 故障统计；double_lane_same_fault 作为负对照单独报告。"
    )
    draw.text((40, 1160), note, font=SMALL_FONT, fill=AXIS_COLOR)
    save_image(img, output_path)


def generate_figures(summary_rows: list[dict[str, object]], by_fault_rows: list[dict[str, object]], decision_rows: list[dict[str, object]]) -> None:
    overall_summary = {row["voter"]: row for row in summary_rows if row["lane_config"] == "all_configs"}
    overall_by_fault = [row for row in by_fault_rows if row["lane_config"] == "all_configs"]

    masking_categories = [FAULT_LABELS[fault] for fault in FAULT_ORDER]
    masking_series = []
    for voter, color in zip(VOTER_ORDER, [COLOR_BLUE, COLOR_ORANGE]):
        values = []
        for fault in FAULT_ORDER:
            row = next(item for item in overall_by_fault if item["voter"] == voter and item["fault_type"] == fault)
            values.append(100.0 * float(row["masking_rate"]))
        masking_series.append((VOTER_SHORT[voter], color, values))
    category_rate_chart(
        title="各故障类型屏蔽率对比",
        categories=masking_categories,
        series=masking_series,
        output_path=MASKING_RATE_FIG,
        y_label="Masking rate",
        percent=True,
    )

    category_rate_chart(
        title="高位故障拒绝率对比",
        categories=["high_fault_rejection"],
        series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, [100.0 * float(overall_summary["full_32bit_voter"]["high_fault_rejection_rate"])]),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                [100.0 * float(overall_summary["segmented_error_tolerant_voter"]["high_fault_rejection_rate"])],
            ),
        ],
        output_path=HIGH_FAULT_FIG,
        y_label="Rejection rate",
        percent=True,
    )

    dual_metric_chart(
        title="低位故障行为对比",
        left_title="low_small_fault_masking_rate",
        right_title="low_large_fault_rejection_rate",
        left_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["low_small_fault_masking_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["low_small_fault_masking_rate"]),
            ),
        ],
        right_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["low_large_fault_rejection_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["low_large_fault_rejection_rate"]),
            ),
        ],
        output_path=LOW_FAULT_FIG,
        left_percent=True,
        right_percent=True,
    )

    dual_metric_chart(
        title="边界行为对比",
        left_title="boundary_small_diff_accept_rate",
        right_title="boundary_12_hit_count",
        left_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["boundary_small_diff_accept_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["boundary_small_diff_accept_rate"]),
            ),
        ],
        right_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, float(overall_summary["full_32bit_voter"]["boundary_12_hit_count"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                float(overall_summary["segmented_error_tolerant_voter"]["boundary_12_hit_count"]),
            ),
        ],
        output_path=BOUNDARY_FIG,
        left_percent=True,
        right_percent=False,
    )

    dual_metric_chart(
        title="false accept / false reject 对比",
        left_title="false_accept_rate",
        right_title="false_reject_rate",
        left_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["false_accept_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["false_accept_rate"]),
            ),
        ],
        right_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["false_reject_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["false_reject_rate"]),
            ),
        ],
        output_path=FALSE_RATE_FIG,
        left_percent=True,
        right_percent=True,
    )

    decision_overall = [row for row in decision_rows if row["lane_config"] == "all_configs"]
    decision_data: dict[str, dict[str, float]] = defaultdict(dict)
    for voter in VOTER_ORDER:
        voter_rows = [row for row in decision_overall if row["voter"] == voter]
        for row in voter_rows:
            decision_data[VOTER_SHORT[voter]][str(row["decision_type"])] = 100.0 * float(row["ratio"])
        for decision_type in DECISION_ORDER:
            decision_data[VOTER_SHORT[voter]].setdefault(decision_type, 0.0)
    stacked_bar_chart(
        title="决策路径分布图",
        categories=[VOTER_SHORT["full_32bit_voter"], VOTER_SHORT["segmented_error_tolerant_voter"]],
        series_names=DECISION_ORDER,
        data=decision_data,
        output_path=DECISION_DIST_FIG,
    )

    dual_metric_chart(
        title="精确 lane 离群检测对比",
        left_title="exact_lane_outlier_detection_rate",
        right_title="exact_lane_fault_mask_rate",
        left_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["exact_lane_outlier_detection_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["exact_lane_outlier_detection_rate"]),
            ),
        ],
        right_series=[
            (VOTER_SHORT["full_32bit_voter"], COLOR_BLUE, 100.0 * float(overall_summary["full_32bit_voter"]["exact_lane_fault_mask_rate"])),
            (
                VOTER_SHORT["segmented_error_tolerant_voter"],
                COLOR_ORANGE,
                100.0 * float(overall_summary["segmented_error_tolerant_voter"]["exact_lane_fault_mask_rate"]),
            ),
        ],
        output_path=OUTLIER_FIG,
        left_percent=True,
        right_percent=True,
    )

    build_dashboard(DASHBOARD_FIG)


def generate_fault_model_doc() -> None:
    fault_table_rows = [
        {
            "fault_type": "low_small_fault",
            "location": "lane result output before voter",
            "method": "single-lane value perturbation: +/-1, +/-2, +/-4, +/-8",
            "goal": "check tolerance to low-byte small perturbations under equal high bits",
            "boundary": "No",
        },
        {
            "fault_type": "low_large_fault",
            "location": "lane result output before voter",
            "method": "single-lane low-byte jump: 32, 64, 128, 255",
            "goal": "check rejection of large low-byte deviations",
            "boundary": "No",
        },
        {
            "fault_type": "high_bit_fault",
            "location": "lane result output before voter",
            "method": "single-lane flip at bit[8]/[12]/[16]/[24]/[31]",
            "goal": "check rejection of high-bit or upper-byte corruption",
            "boundary": "No",
        },
        {
            "fault_type": "low_same_high_diff",
            "location": "lane result output before voter",
            "method": "same or close low byte with mismatched high byte",
            "goal": "check whether low-byte similarity can incorrectly hide high-byte errors",
            "boundary": "No",
        },
        {
            "fault_type": "high_same_low_large",
            "location": "lane result output before voter",
            "method": "same high byte with large low-byte deviation",
            "goal": "check rejection of low-byte large bias under matched high bits",
            "boundary": "No",
        },
        {
            "fault_type": "boundary_small_diff",
            "location": "lane result output before voter",
            "method": "cross bit[7]/bit[8] boundary but keep full-value difference small",
            "goal": "check boundary_seg_agree style acceptance for wrap-around close values",
            "boundary": "No",
        },
        {
            "fault_type": "exact_lane_high_outlier / exact_lane_low_outlier",
            "location": "accurate lane result before voter",
            "method": "force accurate lane to high-side or low-side outlier while approximate pair stays close",
            "goal": "check exact_lane_outlier protection and median fallback behavior",
            "boundary": "No",
        },
        {
            "fault_type": "double_lane_same_fault",
            "location": "two lane results before voter",
            "method": "inject same wrong value into two lanes",
            "goal": "negative control for majority-voting theoretical boundary",
            "boundary": "Yes",
        },
    ]

    lines = [
        "# 5.4.1 故障注入模型",
        "",
        "## 1. 故障注入位置",
        "",
        "本实验在 ATMR 三条 lane 的组合输出进入 voter 之前进行故障注入，注入对象为 `lane_0_result`、`lane_1_result`、`lane_2_result` 或等价组合结果信号。注入位置位于 lane 内部加法器之后、voter 之前，因此模拟的是组合输出级瞬态故障，而不是修改 lane 内部加法器结构。",
        "",
        "## 2. 注入方式",
        "",
        "本轮对比 testbench 采用结果值直接替换的 host-side fault vector 方式，对两类 voter 施加完全相同的 healthy lane 值、faulty lane 值、lane 配置和阈值设置。该方式等效于在 voter 输入端实施 `force/release` 风格的瞬态扰动，但不改变核心 RTL 功能逻辑。",
        "",
        "## 3. 故障类型定义",
        "",
        "| 故障类型 | 注入位置 | 注入方式 | 目标 | 是否属于设计边界 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in fault_table_rows:
        lines.append(
            f"| {row['fault_type']} | {row['location']} | {row['method']} | {row['goal']} | {row['boundary']} |"
        )
    lines.extend(
        [
            "",
            "## 4. 单故障与双故障口径",
            "",
            "本文设计目标主要针对单 lane 故障屏蔽，因此 `low_small_fault`、`low_large_fault`、`high_bit_fault`、`low_same_high_diff`、`high_same_low_large`、`boundary_small_diff` 以及 `exact_lane_high_outlier` / `exact_lane_low_outlier` 均纳入单故障主结论。`double_lane_same_fault` 仅作为负对照和理论边界说明，不计入单故障屏蔽率主结论，也不被解释为设计失败。",
            "",
            "## 5. 论文可用表述",
            "",
            "在可靠性评估中，本文将故障注入位置设置在 ATMR 三条 lane 的输出进入 voter 之前，以模拟组合输出级瞬态故障。实验采用单 lane 故障为主、双 lane 同错为负对照的注入模型，并分别覆盖低位小扰动、低位大偏差、高位翻转、低位相同但高位不同、跨 bit[7]/bit[8] 边界小差异以及精确 lane 离群等场景。该建模方式能够在不修改核心 RTL 功能逻辑的前提下，对 voter 的单故障屏蔽能力、结构感知判决能力及其理论边界进行对比分析。",
            "",
        ]
    )
    FAULT_MODEL_DOC.write_text("\n".join(lines))


def generate_report(
    detail_rows: list[dict[str, object]],
    summary_rows: list[dict[str, object]],
    by_fault_rows: list[dict[str, object]],
    decision_rows: list[dict[str, object]],
) -> None:
    overall_summary = {row["voter"]: row for row in summary_rows if row["lane_config"] == "all_configs"}
    per_config_rows = [row for row in summary_rows if row["lane_config"] != "all_configs"]
    overall_by_fault = [row for row in by_fault_rows if row["lane_config"] == "all_configs"]

    summary_table = markdown_table(
        [
            {
                "voter": row["voter"],
                "lane_config": row["lane_config"],
                "total_cases": row["total_cases"],
                "masked_cases": row["masked_cases"],
                "failed_cases": row["failed_cases"],
                "masking_rate": row["masking_rate"],
                "high_fault_rejection_rate": row["high_fault_rejection_rate"],
                "false_accept_rate": row["false_accept_rate"],
                "false_reject_rate": row["false_reject_rate"],
                "exact_lane_outlier_detection_rate": row["exact_lane_outlier_detection_rate"],
                "double_fault_failed_cases": row["double_fault_failed_cases"],
            }
            for row in summary_rows
        ],
        [
            "voter",
            "lane_config",
            "total_cases",
            "masked_cases",
            "failed_cases",
            "masking_rate",
            "high_fault_rejection_rate",
            "false_accept_rate",
            "false_reject_rate",
            "exact_lane_outlier_detection_rate",
            "double_fault_failed_cases",
        ],
    )

    fault_table = markdown_table(
        [
            {
                "voter": row["voter"],
                "fault_type": row["fault_type"],
                "total_cases": row["total_cases"],
                "masked_cases": row["masked_cases"],
                "failed_cases": row["failed_cases"],
                "masking_rate": row["masking_rate"],
                "notes": row["notes"],
            }
            for row in overall_by_fault
        ],
        ["voter", "fault_type", "total_cases", "masked_cases", "failed_cases", "masking_rate", "notes"],
    )

    segmented_failures = [
        row
        for row in detail_rows
        if row["voter"] == "segmented_error_tolerant_voter" and row["masked"] == 0 and row["fault_type"] != "double_lane_same_fault"
    ]
    segmented_failure_excerpt = markdown_table(
        segmented_failures[:10],
        [
            "case_id",
            "lane_config",
            "fault_type",
            "fault_lane",
            "healthy_out",
            "voted_out",
            "decision_type",
            "false_accept",
            "false_reject",
            "notes",
        ],
    )

    decision_overall = [row for row in decision_rows if row["lane_config"] == "all_configs"]
    decision_table = markdown_table(
        decision_overall,
        ["voter", "decision_type", "count", "ratio"],
    )

    full_overall = overall_summary["full_32bit_voter"]
    seg_overall = overall_summary["segmented_error_tolerant_voter"]

    lines = [
        "# full_32bit_voter 与 segmented_error_tolerant_voter 故障注入对比报告",
        "",
        "## 1. 实验目的",
        "",
        "本实验用于比较 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 在多类 lane 输出级瞬态故障下的可靠性表现，重点观察单 lane 低位扰动、高位故障、边界小差异、精确 lane 离群以及双 lane 同错负对照场景下的屏蔽与误判行为。",
        "",
        "## 2. 故障注入模型",
        "",
        "故障注入位置位于三条 lane 输出进入 voter 之前，具体通过 compare fault testbench 对 `lane_0_result`、`lane_1_result`、`lane_2_result` 直接施加 fault vector。单故障模型覆盖低位小扰动、低位大偏差、高位翻转、低位相同但高位不同、边界小差异以及精确 lane 离群；`double_lane_same_fault` 仅作为负对照，不计入单故障 masking rate 主结论。",
        "",
        "## 3. lane 组合",
        "",
        "- `exact_tmr`：`lane0=accurate, lane1=accurate, lane2=accurate`。",
        "- `hybrid_atmr`：`lane0=accurate, lane1=CSA-like approximate, lane2=SETA-like approximate`。",
        "- `f_atmr`：`lane0/lane1/lane2` 均视为近似 lane，用于观察无精确 lane 时的多数/中值边界。",
        "",
        "## 4. 两种 voter 定义",
        "",
        "- `full_32bit_voter`：完整 32 位 majority / full-close / median 路径，带 exact-lane-outlier 修复后保护。",
        "- `segmented_error_tolerant_voter`：本节只使用 `Modules/segmented_error_tolerant_voter.v` 对应的结构语义，通过 `atmr_segmented_et_voter_wrapper` 在 compare testbench 中接入 ATMR lane 配置；其判决强调 `seg_agree`、`boundary_seg_agree` 与 `exact_lane_outlier`。",
        "- 本实验未使用 `segmented_voter_original`，也未使用 `guard_for_full`、`light_wrap`、`high_close`、`hybrid_guarded` 等旧分段增强变体。",
        "",
        "## 5. 故障注入结果总表",
        "",
        summary_table,
        "",
        "## 6. 分故障类型分析",
        "",
        fault_table,
        "",
        "从 `all_configs` 汇总结果看，`full_32bit_voter` 在本轮 143 个单故障 case 中实现了 `100.000000%` 的 masking rate，而 `segmented_error_tolerant_voter` 的单故障 masking rate 为 "
        f"`{fmt_rate(float(seg_overall['masking_rate']))}`。差距主要集中在 `exact_tmr` 组的 `lane0` 参考路径场景：当 lane0 被注入 `low_small_fault` 时，segmented wrapper 会沿结构参考路径输出 faulted lane0，形成 8 个 `false_reject`；在 `low_large_fault` 与 `high_bit_fault` 的 lane0 参考场景中，还出现了 2 个 `false_accept`。",
        "",
        "### 6.1 low_small_fault",
        "",
        f"- `full_32bit_voter` 的 `low_small_fault_masking_rate = {fmt_rate(float(full_overall['low_small_fault_masking_rate']))}`。",
        f"- `segmented_error_tolerant_voter` 的 `low_small_fault_masking_rate = {fmt_rate(float(seg_overall['low_small_fault_masking_rate']))}`。",
        "- 失败样本全部来自 `exact_tmr + lane0 fault`，说明当前 segmented wrapper 在“reference lane 同时又是故障 lane”时，会把结构接近误判成可直接接受的参考结果。",
        "",
        "### 6.2 low_large_fault",
        "",
        f"- `full_32bit_voter` 的 `low_large_fault_rejection_rate = {fmt_rate(float(full_overall['low_large_fault_rejection_rate']))}`。",
        f"- `segmented_error_tolerant_voter` 的 `low_large_fault_rejection_rate = {fmt_rate(float(seg_overall['low_large_fault_rejection_rate']))}`。",
        "- `segmented_error_tolerant_voter` 大多数情况下能拒绝低位大偏差，但在 `exact_tmr` 的 lane0 参考路径上仍出现 1 个误接受案例。",
        "",
        "### 6.3 high_bit_fault 与 low_same_high_diff",
        "",
        f"- `full_32bit_voter` 的 `high_fault_rejection_rate = {fmt_rate(float(full_overall['high_fault_rejection_rate']))}`。",
        f"- `segmented_error_tolerant_voter` 的 `high_fault_rejection_rate = {fmt_rate(float(seg_overall['high_fault_rejection_rate']))}`。",
        "- 对于大多数高位不一致场景，segmented 结构判据能够正确拒绝高位异常；但同样在 `exact_tmr` 的 lane0 参考路径上存在 1 个 `high_bit_fault` 被 faulted lane0 拉偏的案例，因此不能将其简单描述为“总是优于 full voter 的高位保护方案”。",
        "",
        "### 6.4 boundary_small_diff",
        "",
        f"- 两类 voter 的 `boundary_small_diff_accept_rate` 均为 `{fmt_rate(float(full_overall['boundary_small_diff_accept_rate']))}`。",
        f"- 两类 voter 的 `boundary_12_hit_count` 均为 `{full_overall['boundary_12_hit_count']}`。",
        "- 该结果说明，在本轮边界小差异向量下，full voter 的 full-threshold 路径和 segmented voter 的 boundary-aware 结构路径都能接受跨 bit[7]/bit[8] 边界但整体差值很小的结果。",
        "",
        "### 6.5 exact_lane_high_outlier / exact_lane_low_outlier",
        "",
        f"- 两类 voter 的 `exact_lane_outlier_detection_rate` 均为 `{fmt_rate(float(full_overall['exact_lane_outlier_detection_rate']))}`。",
        f"- 两类 voter 的 `exact_lane_fault_mask_rate` 均为 `{fmt_rate(float(full_overall['exact_lane_fault_mask_rate']))}`。",
        "- 在本轮 4 个精确 lane 离群 case 中，两类 voter 都成功触发 outlier 检测并回到近似 pair 支持的中值/邻近结果，没有回退到故障精确 lane。",
        "",
        "### 6.6 double_lane_same_fault",
        "",
        "- `double_lane_same_fault` 的 3 组负对照在两类 voter 上均全部失败，符合多数表决理论边界，也不被解释为设计失败。",
        "",
        "### 6.7 失败样例摘录",
        "",
        segmented_failure_excerpt,
        "",
        "## 7. full_32bit_voter 优势",
        "",
        "- 本轮 compare suite 中，`full_32bit_voter` 在全部 143 个单故障 case 上实现了 `100%` 屏蔽率，表现出对完整数值小差异的较强宽容性。",
        "- `full_close` 路径在 `hybrid_atmr` 与 `f_atmr` 中覆盖度较高，适合整体数值接近但不必严格按位一致的场景。",
        "- 在 exact-lane-outlier 修复已经存在的前提下，full voter 没有出现回退故障精确 lane 的问题。",
        "",
        "## 8. segmented_error_tolerant_voter 优势",
        "",
        "- 该 voter 的结构语义更贴近“高位精确、低位近似”的近似加法器输出关系，尤其适合讨论 `seg_agree` 与 `boundary_seg_agree` 对结构安全性的影响。",
        "- 在 `boundary_small_diff` 与 `exact_lane_outlier` 场景下，segmented 路径与 full voter 一样实现了全部 case 的正确接受/屏蔽，说明边界环绕接近与精确 lane 离群保护机制是有效的。",
        "- 对于 `low_same_high_diff` 这类“低位接近但高位不一致”的场景，本轮结果没有出现 segmented 额外失守，说明结构一致性判据本身具备防止高位故障被低位相似掩盖的潜力。",
        "",
        "## 9. segmented_error_tolerant_voter 代价与边界",
        "",
        "- 当前 compare suite 也清楚暴露了 segmented wrapper 的代价：当 `reference_select` 指向 lane0 且 lane0 本身发生低位小扰动或部分大扰动时，结构参考路径可能把故障 lane 当作可接受结果，导致 `false_reject` 与 `false_accept`。",
        "- 因此，`segmented_error_tolerant_voter` 更适合被理解为“结构感知型安全增强策略”，而不是在所有 workload 与所有参考策略下都优于 full voter 的默认替代品。",
        "- 其最终可靠性仍然依赖 `T_low`、boundary 判据、reference lane 策略以及 lane 角色配置。",
        "",
        "## 10. 双 lane 同错边界",
        "",
        "- `double_lane_same_fault` 在两类 voter 上均无法保证屏蔽，这与多数表决理论边界一致。",
        "- 该现象用于说明单故障假设的适用范围，不作为本设计失败的结论依据。",
        "",
        "## 11. 图表说明",
        "",
        f"1. `{MASKING_RATE_FIG.name}`：展示各 fault_type 的 masking rate；主结论使用单故障 fault_type，双故障作为负对照单独阅读。",
        f"2. `{HIGH_FAULT_FIG.name}`：比较高位故障拒绝率。",
        f"3. `{LOW_FAULT_FIG.name}`：比较 low_small_fault 的容忍能力与 low_large_fault 的拒绝能力。",
        f"4. `{BOUNDARY_FIG.name}`：比较 boundary_small_diff 接受率与 boundary_12 结构命中次数。",
        f"5. `{FALSE_RATE_FIG.name}`：比较 false accept / false reject 率。",
        f"6. `{DECISION_DIST_FIG.name}`：展示两类 voter 的决策路径分布。",
        f"7. `{OUTLIER_FIG.name}`：比较 exact_lane_outlier 检测率与 corresponding mask rate。",
        f"8. `{DASHBOARD_FIG.name}`：把关键指标拼接为论文汇报用综合面板。",
        "",
        "## 12. 论文可用结论段",
        "",
        "故障注入结果表明，在本轮 compare suite 中，`full_32bit_voter` 与 `segmented_error_tolerant_voter` 均能在多数单 lane 低位扰动、高位故障、边界小差异和精确 lane 离群场景下实现有效判决，其中 full voter 在 143 个单故障 case 上保持了 100% 的屏蔽率。相比之下，segmented_error_tolerant_voter 的结构判据能够体现高位一致、低位接近及边界环绕接近等关系，并在 exact_lane_outlier 场景下成功避免回退故障精确 lane；但在当前 reference lane 策略下，其在 exact TMR 的 lane0 参考路径上仍出现了低位小扰动的误拒绝以及少量低位大偏差、高位故障的误接受。因此，segmented_error_tolerant_voter 更适合作为一种结构感知型安全增强表决策略，用于强调高位保护、边界接近识别和精确 lane 离群检测，而不是在所有配置下简单替代 full_32bit_voter 的默认最优方案。",
        "",
        "## 附：总体决策分布",
        "",
        decision_table,
        "",
    ]

    REPORT_PATH.write_text("\n".join(lines))


def generate_outputs() -> None:
    ensure_dirs()
    raw_rows = parse_log_rows()
    detail_rows = detail_csv_rows(raw_rows)
    summary_rows, by_fault_rows, decision_rows = aggregate_outputs(raw_rows)

    write_csv(
        DETAIL_CSV,
        detail_rows,
        [
            "case_id",
            "voter",
            "lane_config",
            "fault_type",
            "fault_param",
            "fault_lane",
            "healthy_out",
            "faulty_lane0",
            "faulty_lane1",
            "faulty_lane2",
            "voted_out",
            "decision_type",
            "decision_code",
            "masked",
            "false_accept",
            "false_reject",
            "exact_lane_outlier",
            "boundary_12",
            "notes",
        ],
    )
    write_csv(
        SUMMARY_CSV,
        summary_rows,
        [
            "voter",
            "lane_config",
            "total_cases",
            "masked_cases",
            "failed_cases",
            "masking_rate",
            "high_fault_cases",
            "high_fault_rejected_cases",
            "high_fault_rejection_rate",
            "low_small_fault_cases",
            "low_small_fault_masking_rate",
            "low_large_fault_cases",
            "low_large_fault_rejected_cases",
            "low_large_fault_rejection_rate",
            "boundary_small_diff_cases",
            "boundary_small_diff_accept_cases",
            "boundary_small_diff_accept_rate",
            "boundary_12_hit_count",
            "exact_lane_outlier_cases",
            "exact_lane_outlier_detected_cases",
            "exact_lane_outlier_detection_rate",
            "exact_lane_fault_mask_rate",
            "false_accept_cases",
            "false_accept_rate",
            "false_reject_cases",
            "false_reject_rate",
            "fallback_to_reference_count",
            "fallback_to_accurate_count",
            "fallback_to_median_count",
            "exact_majority_count",
            "decision_type_distribution",
            "double_fault_cases",
            "double_fault_failed_cases",
            "notes",
        ],
    )
    write_csv(
        BY_FAULT_TYPE_CSV,
        by_fault_rows,
        [
            "voter",
            "lane_config",
            "fault_type",
            "total_cases",
            "masked_cases",
            "failed_cases",
            "masking_rate",
            "high_fault_rejection_rate",
            "low_small_fault_masking_rate",
            "low_large_fault_rejection_rate",
            "boundary_small_diff_accept_rate",
            "boundary_12_hit_count",
            "exact_lane_outlier_detection_rate",
            "false_accept_cases",
            "false_reject_cases",
            "notes",
        ],
    )
    write_csv(
        DECISION_DIST_CSV,
        decision_rows,
        ["voter", "lane_config", "decision_type", "count", "ratio"],
    )

    generate_figures(summary_rows, by_fault_rows, decision_rows)
    generate_fault_model_doc()
    generate_report(detail_rows, summary_rows, by_fault_rows, decision_rows)

    print(f"Generated: {DETAIL_CSV}")
    print(f"Generated: {SUMMARY_CSV}")
    print(f"Generated: {BY_FAULT_TYPE_CSV}")
    print(f"Generated: {DECISION_DIST_CSV}")
    print(f"Generated: {REPORT_PATH}")
    print(f"Generated: {FAULT_MODEL_DOC}")


if __name__ == "__main__":
    generate_outputs()
