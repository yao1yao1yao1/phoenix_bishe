#!/usr/bin/env python3
"""Host-side voter accuracy evaluation for thesis chapter 5.3."""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from experiments.image_benchmarks.full_vs_segmented_et_voter_compare import (
    full_vote3,
    segmented_et_vote3,
)


DEFAULT_OUTPUT_DIR = ROOT_DIR / "Documents" / "bishe" / "chapter5_accuracy_eval"
DETAIL_CSV_NAME = "voter_accuracy_detail.csv"
SUMMARY_CSV_NAME = "voter_accuracy_summary.csv"
JSON_NAME = "voter_accuracy_data.json"
MAE_FIGURE_NAME = "voter_accuracy_mae.png"
DIFF_CASES_FIGURE_NAME = "voter_accuracy_diff_cases.png"
OUTLIER_BOUNDARY_FIGURE_NAME = "voter_outlier_boundary_hits.png"
SUMMARY_MD_NAME = "voter_accuracy_summary.md"
TOTAL_SUMMARY_MD_NAME = "accuracy_eval_summary.md"

HOST_SIDE_NOTE = "host-side behavioral model, not RTL simulation"
DEFAULT_SEED = 0x1BADF00D
DEFAULT_SAMPLES = 10000
FULL_THRESHOLD = 8
T_LOW = 8
T_WRAP = 8
LOW_WIDTH = 8

SCENARIOS = [
    "r0-r1 close",
    "r0-r2 close",
    "r1-r2 close / r0 outlier",
    "r1-r2 boundary close",
    "fully unrelated random",
]

VOTER_ORDER = ["full_32bit_voter", "segmented_error_tolerant_voter"]
VOTER_LABELS = {
    "full_32bit_voter": "full_32bit_voter",
    "segmented_error_tolerant_voter": "segmented_error_tolerant_voter",
}
VOTER_COLORS = {
    "full_32bit_voter": "#5b9bd5",
    "segmented_error_tolerant_voter": "#ed7d31",
}
BAR_COLORS = {
    "Full better": "#5b9bd5",
    "Segmented better": "#ed7d31",
    "Same output": "#a5a5a5",
}

FONT_REGULAR_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
]
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
]


@dataclass(frozen=True)
class DetailRow:
    case_id: str
    scenario: str
    healthy_out: str
    r0: str
    r1: str
    r2: str
    full_out: str
    segmented_out: str
    full_abs_error: int
    segmented_abs_error: int
    full_exact_lane_outlier: int
    segmented_exact_lane_outlier: int
    segmented_boundary_hit: int
    better_voter: str
    notes: str


@dataclass(frozen=True)
class SummaryRow:
    voter: str
    MAE: float
    NMAE: float
    MaxAE: int
    Error_Rate: float
    exact_lane_outlier_hits: int
    boundary_hits: int
    win_cases: int
    lose_cases: int
    same_output_cases: int
    tie_cases: int
    notes: str


def ensure_dirs(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = FONT_BOLD_CANDIDATES if bold else FONT_REGULAR_CANDIDATES
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    if hasattr(draw, "multiline_textbbox"):
        bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=4, align="center")
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    lines = text.split("\n")
    widths: list[int] = []
    heights: list[int] = []
    for line in lines:
        width, height = draw.textsize(line, font=font)
        widths.append(width)
        heights.append(height)
    return max(widths or [0]), sum(heights) + max(0, len(lines) - 1) * 4


def save_png(image: Image.Image, output_path: Path) -> None:
    image.save(output_path, dpi=(300, 300))


def _draw_box(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    fill: str,
    outline: str,
    width: int,
    radius: int = 0,
) -> None:
    if hasattr(draw, "rounded_rectangle") and radius > 0:
        draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)
    else:
        draw.rectangle(xy, fill=fill, outline=outline, width=width)


def signed_delta(rng, low: int, high: int) -> int:
    magnitude = rng.randint(low, high)
    return magnitude if rng.randrange(2) == 0 else -magnitude


def add_u32(base: int, delta: int) -> int:
    return u32(base + delta)


def scenario_counts(total_samples: int) -> dict[str, int]:
    counts: dict[str, int] = {}
    base = total_samples // len(SCENARIOS)
    remainder = total_samples % len(SCENARIOS)
    for index, scenario in enumerate(SCENARIOS):
        counts[scenario] = base + (1 if index < remainder else 0)
    return counts


def generate_case(rng, scenario: str) -> tuple[int, int, int]:
    r0 = rng.getrandbits(32)
    if scenario == "r0-r1 close":
        r1 = add_u32(r0, rng.randint(-3, 3))
        r2 = add_u32(r0, signed_delta(rng, 256, 4095))
        return r0, r1, r2
    if scenario == "r0-r2 close":
        r2 = add_u32(r0, rng.randint(-3, 3))
        r1 = add_u32(r0, signed_delta(rng, 256, 4095))
        return r0, r1, r2
    if scenario == "r1-r2 close / r0 outlier":
        r1 = add_u32(r0, signed_delta(rng, 32, 1023))
        r2 = add_u32(r1, rng.randint(-3, 3))
        return r0, r1, r2
    if scenario == "r1-r2 boundary close":
        high1 = rng.randint(0, 0xFFFFFE)
        low1 = 255 - rng.randint(0, T_WRAP)
        wrap_gap = rng.randint(0, T_WRAP)
        low2 = (low1 + wrap_gap) & 0xFF
        r1 = u32((high1 << LOW_WIDTH) | low1)
        r2 = u32(((high1 + 1) << LOW_WIDTH) | low2)
        r0_high = (high1 + rng.randint(3, 1024)) & 0xFFFFFF
        r0_low = rng.getrandbits(LOW_WIDTH)
        r0 = u32((r0_high << LOW_WIDTH) | r0_low)
        return r0, r1, r2
    if scenario == "fully unrelated random":
        return rng.getrandbits(32), rng.getrandbits(32), rng.getrandbits(32)
    raise ValueError(f"Unsupported scenario: {scenario}")


def to_hex32(value: int) -> str:
    return f"0x{u32(value):08X}"


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def evaluate(samples: int, seed: int) -> tuple[list[DetailRow], list[SummaryRow], dict[str, object]]:
    rng = random.Random(seed)
    counts_by_scenario = scenario_counts(samples)
    detail_rows: list[DetailRow] = []
    error_lists: dict[str, list[int]] = {name: [] for name in VOTER_ORDER}
    exact_outlier_hits = {name: 0 for name in VOTER_ORDER}
    boundary_hits = {name: 0 for name in VOTER_ORDER}
    error_rates = {name: 0 for name in VOTER_ORDER}
    pairwise_counts = {
        "different_output_cases": 0,
        "full_better_cases": 0,
        "segmented_better_cases": 0,
        "same_output_cases": 0,
        "tie_cases": 0,
    }
    per_scenario: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {
            "count": 0,
            "full_abs_error_sum": 0,
            "segmented_abs_error_sum": 0,
            "full_error_rate_count": 0,
            "segmented_error_rate_count": 0,
            "different_output_cases": 0,
            "same_output_cases": 0,
            "tie_cases": 0,
            "full_better_cases": 0,
            "segmented_better_cases": 0,
            "full_exact_lane_outlier_hits": 0,
            "segmented_exact_lane_outlier_hits": 0,
            "segmented_boundary_hits": 0,
        }
    )

    case_index = 0
    for scenario in SCENARIOS:
        for _ in range(counts_by_scenario[scenario]):
            case_index += 1
            r0, r1, r2 = generate_case(rng, scenario)
            healthy_out = u32(r0)
            full_out, _, full_outlier, _ = full_vote3((r0, r1, r2), (True, False, False), FULL_THRESHOLD)
            segmented_out, _, segmented_outlier, segmented_boundary = segmented_et_vote3((r0, r1, r2), T_LOW, T_WRAP, LOW_WIDTH)
            full_out = u32(full_out)
            segmented_out = u32(segmented_out)
            full_error = abs(full_out - healthy_out)
            segmented_error = abs(segmented_out - healthy_out)

            error_lists["full_32bit_voter"].append(full_error)
            error_lists["segmented_error_tolerant_voter"].append(segmented_error)
            exact_outlier_hits["full_32bit_voter"] += int(full_outlier)
            exact_outlier_hits["segmented_error_tolerant_voter"] += int(segmented_outlier)
            boundary_hits["segmented_error_tolerant_voter"] += int(segmented_boundary)
            error_rates["full_32bit_voter"] += int(full_out != healthy_out)
            error_rates["segmented_error_tolerant_voter"] += int(segmented_out != healthy_out)

            if full_out == segmented_out:
                pairwise_counts["same_output_cases"] += 1
                better_voter = "same_output"
            else:
                pairwise_counts["different_output_cases"] += 1
                if full_error < segmented_error:
                    pairwise_counts["full_better_cases"] += 1
                    better_voter = "full"
                elif segmented_error < full_error:
                    pairwise_counts["segmented_better_cases"] += 1
                    better_voter = "segmented"
                else:
                    pairwise_counts["tie_cases"] += 1
                    better_voter = "tie"

            scenario_stats = per_scenario[scenario]
            scenario_stats["count"] += 1
            scenario_stats["full_abs_error_sum"] += full_error
            scenario_stats["segmented_abs_error_sum"] += segmented_error
            scenario_stats["full_error_rate_count"] += int(full_out != healthy_out)
            scenario_stats["segmented_error_rate_count"] += int(segmented_out != healthy_out)
            scenario_stats["full_exact_lane_outlier_hits"] += int(full_outlier)
            scenario_stats["segmented_exact_lane_outlier_hits"] += int(segmented_outlier)
            scenario_stats["segmented_boundary_hits"] += int(segmented_boundary)
            if full_out == segmented_out:
                scenario_stats["same_output_cases"] += 1
            else:
                scenario_stats["different_output_cases"] += 1
                if full_error < segmented_error:
                    scenario_stats["full_better_cases"] += 1
                elif segmented_error < full_error:
                    scenario_stats["segmented_better_cases"] += 1
                else:
                    scenario_stats["tie_cases"] += 1

            detail_rows.append(
                DetailRow(
                    case_id=f"case_{case_index:05d}",
                    scenario=scenario,
                    healthy_out=to_hex32(healthy_out),
                    r0=to_hex32(r0),
                    r1=to_hex32(r1),
                    r2=to_hex32(r2),
                    full_out=to_hex32(full_out),
                    segmented_out=to_hex32(segmented_out),
                    full_abs_error=full_error,
                    segmented_abs_error=segmented_error,
                    full_exact_lane_outlier=int(full_outlier),
                    segmented_exact_lane_outlier=int(segmented_outlier),
                    segmented_boundary_hit=int(segmented_boundary),
                    better_voter=better_voter,
                    notes=f"{HOST_SIDE_NOTE}; full_threshold=8; t_low=8; t_wrap=8; low_width=8.",
                )
            )

    summary_rows: list[SummaryRow] = []
    total = len(detail_rows)
    same_output_cases = pairwise_counts["same_output_cases"]
    full_better_cases = pairwise_counts["full_better_cases"]
    segmented_better_cases = pairwise_counts["segmented_better_cases"]
    tie_cases = pairwise_counts["tie_cases"]
    for voter in VOTER_ORDER:
        errors = error_lists[voter]
        if voter == "full_32bit_voter":
            win_cases = full_better_cases
            lose_cases = segmented_better_cases
        else:
            win_cases = segmented_better_cases
            lose_cases = full_better_cases
        summary_rows.append(
            SummaryRow(
                voter=voter,
                MAE=mean([float(item) for item in errors]),
                NMAE=mean([float(item) for item in errors]) / 0xFFFFFFFF,
                MaxAE=max(errors) if errors else 0,
                Error_Rate=error_rates[voter] / total if total else 0.0,
                exact_lane_outlier_hits=exact_outlier_hits[voter],
                boundary_hits=boundary_hits[voter],
                win_cases=win_cases,
                lose_cases=lose_cases,
                same_output_cases=same_output_cases,
                tie_cases=tie_cases,
                notes=f"{HOST_SIDE_NOTE}; healthy_out=r0; samples={samples}; seed=0x{seed:08X}.",
            )
        )

    normalized_scenario_summary: dict[str, dict[str, float | int]] = {}
    for scenario, stats in per_scenario.items():
        count = int(stats["count"])
        normalized_scenario_summary[scenario] = {
            "count": count,
            "full_MAE": float(stats["full_abs_error_sum"]) / count if count else 0.0,
            "segmented_MAE": float(stats["segmented_abs_error_sum"]) / count if count else 0.0,
            "full_Error_Rate": float(stats["full_error_rate_count"]) / count if count else 0.0,
            "segmented_Error_Rate": float(stats["segmented_error_rate_count"]) / count if count else 0.0,
            "different_output_cases": int(stats["different_output_cases"]),
            "same_output_cases": int(stats["same_output_cases"]),
            "tie_cases": int(stats["tie_cases"]),
            "full_better_cases": int(stats["full_better_cases"]),
            "segmented_better_cases": int(stats["segmented_better_cases"]),
            "full_exact_lane_outlier_hits": int(stats["full_exact_lane_outlier_hits"]),
            "segmented_exact_lane_outlier_hits": int(stats["segmented_exact_lane_outlier_hits"]),
            "segmented_boundary_hits": int(stats["segmented_boundary_hits"]),
        }

    json_payload = {
        "config": {
            "seed": f"0x{seed:08X}",
            "samples": samples,
            "full_threshold": FULL_THRESHOLD,
            "t_low": T_LOW,
            "t_wrap": T_WRAP,
            "low_width": LOW_WIDTH,
            "notes": HOST_SIDE_NOTE,
        },
        "scenario_counts": counts_by_scenario,
        "summary": [asdict(row) for row in summary_rows],
        "pairwise_counts": pairwise_counts,
        "scenario_summary": normalized_scenario_summary,
    }
    return detail_rows, summary_rows, json_payload


def write_detail_csv(output_dir: Path, rows: list[DetailRow]) -> Path:
    output_path = output_dir / DETAIL_CSV_NAME
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "case_id",
                "scenario",
                "healthy_out",
                "r0",
                "r1",
                "r2",
                "full_out",
                "segmented_out",
                "full_abs_error",
                "segmented_abs_error",
                "full_exact_lane_outlier",
                "segmented_exact_lane_outlier",
                "segmented_boundary_hit",
                "better_voter",
                "notes",
            ]
        )
        for row in rows:
            writer.writerow(list(asdict(row).values()))
    return output_path


def write_summary_csv(output_dir: Path, rows: list[SummaryRow]) -> Path:
    output_path = output_dir / SUMMARY_CSV_NAME
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "voter",
                "MAE",
                "NMAE",
                "MaxAE",
                "Error_Rate",
                "exact_lane_outlier_hits",
                "boundary_hits",
                "win_cases",
                "lose_cases",
                "same_output_cases",
                "tie_cases",
                "notes",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.voter,
                    f"{row.MAE:.6f}",
                    f"{row.NMAE:.12f}",
                    row.MaxAE,
                    f"{row.Error_Rate:.6f}",
                    row.exact_lane_outlier_hits,
                    row.boundary_hits,
                    row.win_cases,
                    row.lose_cases,
                    row.same_output_cases,
                    row.tie_cases,
                    row.notes,
                ]
            )
    return output_path


def write_json(output_dir: Path, payload: dict[str, object]) -> Path:
    output_path = output_dir / JSON_NAME
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path


def draw_simple_bar_chart(
    output_path: Path,
    title: str,
    subtitle: str,
    x_labels: list[str],
    values: list[float],
    colors: list[str],
    y_label: str,
    value_format: str,
) -> None:
    width = 1080
    height = 720
    chart_x0 = 120
    chart_y0 = 130
    chart_w = 860
    chart_h = 430
    baseline_y = chart_y0 + chart_h
    bar_w = 170
    gap = 120
    max_value = max(values) if values else 1.0
    y_max = 1.0 if max_value == 0 else max_value * 1.16

    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    font_title = load_font(28, bold=True)
    font_body = load_font(16)
    font_small = load_font(14)

    _draw_box(draw, (42, 42, width - 42, height - 42), fill="#ffffff", outline="#d9e2f3", width=2, radius=18)
    draw.text((72, 68), title, fill="#0f172a", font=font_title)
    draw.text((72, 104), subtitle, fill="#475569", font=font_body)
    draw.line((chart_x0, chart_y0, chart_x0, baseline_y), fill="#7f8ea3", width=2)
    draw.line((chart_x0, baseline_y, chart_x0 + chart_w, baseline_y), fill="#7f8ea3", width=2)

    for tick_index in range(6):
        tick_value = y_max * tick_index / 5
        y = baseline_y - int(chart_h * tick_value / y_max)
        draw.line((chart_x0 - 8, y, chart_x0 + chart_w, y), fill="#e9eff7", width=1)
        draw.text((24, y - 7), f"{tick_value:.2f}", fill="#64748b", font=font_small)

    total_width = len(values) * bar_w + max(0, len(values) - 1) * gap
    start_x = chart_x0 + int((chart_w - total_width) / 2)
    for index, (label, value, color) in enumerate(zip(x_labels, values, colors)):
        x0 = start_x + index * (bar_w + gap)
        x1 = x0 + bar_w
        bar_h = int(chart_h * value / y_max) if y_max > 0 else 0
        y0 = baseline_y - bar_h
        _draw_box(draw, (x0, y0, x1, baseline_y), fill=color, outline="#0f172a", width=1, radius=16)
        draw.text((x0 + 18, max(chart_y0 + 6, y0 - 22)), value_format.format(value), fill="#0f172a", font=font_small)
        label_w, _ = text_size(draw, label, font_body)
        draw.text((x0 + (bar_w - label_w) / 2, baseline_y + 18), label, fill="#0f172a", font=font_body)

    draw.text((32, chart_y0 + chart_h / 2), y_label, fill="#0f172a", font=load_font(17, bold=True))
    save_png(image, output_path)


def draw_pairwise_case_chart(output_path: Path, pairwise_counts: dict[str, int]) -> None:
    labels = ["Full better", "Segmented better", "Same output"]
    values = [
        pairwise_counts["full_better_cases"],
        pairwise_counts["segmented_better_cases"],
        pairwise_counts["same_output_cases"],
    ]
    colors = [BAR_COLORS[label] for label in labels]
    tie_cases = pairwise_counts["tie_cases"]
    subtitle = (
        f"10,000 host-side behavioral samples; tie cases={tie_cases} "
        "(different output but equal absolute error)."
    )
    draw_simple_bar_chart(
        output_path,
        "Voter pairwise case comparison",
        subtitle,
        labels,
        [float(item) for item in values],
        colors,
        "Cases",
        "{:.0f}",
    )


def draw_hit_chart(output_path: Path, summary_rows: list[SummaryRow]) -> None:
    summary_by_name = {row.voter: row for row in summary_rows}
    width = 1180
    height = 760
    chart_x0 = 120
    chart_y0 = 140
    chart_w = 920
    chart_h = 430
    baseline_y = chart_y0 + chart_h
    group_gap = 160
    bar_w = 92
    intra_gap = 26

    groups = [
        ("Exact lane outlier hits", [
            summary_by_name["full_32bit_voter"].exact_lane_outlier_hits,
            summary_by_name["segmented_error_tolerant_voter"].exact_lane_outlier_hits,
        ]),
        ("Boundary hits", [
            summary_by_name["full_32bit_voter"].boundary_hits,
            summary_by_name["segmented_error_tolerant_voter"].boundary_hits,
        ]),
    ]
    max_value = max(max(values) for _, values in groups) if groups else 1
    y_max = 1.0 if max_value == 0 else max_value * 1.15

    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    font_title = load_font(28, bold=True)
    font_body = load_font(16)
    font_small = load_font(14)

    _draw_box(draw, (42, 42, width - 42, height - 42), fill="#ffffff", outline="#d9e2f3", width=2, radius=18)
    draw.text((72, 68), "Voter outlier / boundary hit statistics", fill="#0f172a", font=font_title)
    draw.text((72, 104), "host-side behavioral model; boundary_hits is defined only for segmented_error_tolerant_voter.", fill="#475569", font=font_body)
    draw.line((chart_x0, chart_y0, chart_x0, baseline_y), fill="#7f8ea3", width=2)
    draw.line((chart_x0, baseline_y, chart_x0 + chart_w, baseline_y), fill="#7f8ea3", width=2)

    for tick_index in range(6):
        tick_value = y_max * tick_index / 5
        y = baseline_y - int(chart_h * tick_value / y_max)
        draw.line((chart_x0 - 8, y, chart_x0 + chart_w, y), fill="#e9eff7", width=1)
        draw.text((24, y - 7), f"{tick_value:.0f}", fill="#64748b", font=font_small)

    total_group_width = len(groups) * (2 * bar_w + intra_gap) + max(0, len(groups) - 1) * group_gap
    start_x = chart_x0 + int((chart_w - total_group_width) / 2)
    for group_index, (group_label, values) in enumerate(groups):
        group_x = start_x + group_index * (2 * bar_w + intra_gap + group_gap)
        for bar_index, voter in enumerate(VOTER_ORDER):
            x0 = group_x + bar_index * (bar_w + intra_gap)
            x1 = x0 + bar_w
            value = float(values[bar_index])
            bar_h = int(chart_h * value / y_max) if y_max > 0 else 0
            y0 = baseline_y - bar_h
            _draw_box(draw, (x0, y0, x1, baseline_y), fill=VOTER_COLORS[voter], outline="#0f172a", width=1, radius=12)
            draw.text((x0 + 14, max(chart_y0 + 6, y0 - 22)), f"{value:.0f}", fill="#0f172a", font=font_small)
        label_w, label_h = text_size(draw, group_label, font_body)
        draw.multiline_text((group_x + bar_w - label_w / 2, baseline_y + 20), group_label, fill="#0f172a", font=font_body, spacing=4, align="center")

    legend_x = 150
    legend_y = 640
    for index, voter in enumerate(VOTER_ORDER):
        y = legend_y + index * 28
        _draw_box(draw, (legend_x, y, legend_x + 18, y + 18), fill=VOTER_COLORS[voter], outline="#0f172a", width=1, radius=4)
        draw.text((legend_x + 28, y + 2), VOTER_LABELS[voter], fill="#0f172a", font=font_body)

    draw.text((30, chart_y0 + chart_h / 2), "Hits", fill="#0f172a", font=load_font(17, bold=True))
    save_png(image, output_path)


def build_voter_summary_markdown(
    summary_rows: list[SummaryRow],
    payload: dict[str, object],
    output_dir: Path,
) -> str:
    summary_by_name = {row.voter: row for row in summary_rows}
    pairwise_counts = payload["pairwise_counts"]
    scenario_summary = payload["scenario_summary"]
    config = payload["config"]
    full = summary_by_name["full_32bit_voter"]
    segmented = summary_by_name["segmented_error_tolerant_voter"]

    summary_table = []
    for row in summary_rows:
        summary_table.append(
            "| {voter} | {mae:.6f} | {nmae:.12f} | {maxae} | {error_rate:.6f} | {outlier_hits} | {boundary_hits} | {win_cases} | {lose_cases} | {same_output_cases} | {tie_cases} | {notes} |".format(
                voter=row.voter,
                mae=row.MAE,
                nmae=row.NMAE,
                maxae=row.MaxAE,
                error_rate=row.Error_Rate,
                outlier_hits=row.exact_lane_outlier_hits,
                boundary_hits=row.boundary_hits,
                win_cases=row.win_cases,
                lose_cases=row.lose_cases,
                same_output_cases=row.same_output_cases,
                tie_cases=row.tie_cases,
                notes=row.notes,
            )
        )

    scenario_lines = []
    for scenario in SCENARIOS:
        stats = scenario_summary[scenario]
        scenario_lines.append(
            "- `{scenario}`: full_MAE=`{full_mae:.3f}`，segmented_MAE=`{seg_mae:.3f}`，different_output_cases=`{diff_cases}`，full_better=`{full_better}`，segmented_better=`{seg_better}`。".format(
                scenario=scenario,
                full_mae=float(stats["full_MAE"]),
                seg_mae=float(stats["segmented_MAE"]),
                diff_cases=int(stats["different_output_cases"]),
                full_better=int(stats["full_better_cases"]),
                seg_better=int(stats["segmented_better_cases"]),
            )
        )

    if full.MAE <= segmented.MAE:
        thesis_sentence = (
            f"在基于 10000 组伪随机输入的 host-side behavioral model 评估中，"
            f"`full_32bit_voter` 的 `MAE={full.MAE:.3f}`，低于 "
            f"`segmented_error_tolerant_voter` 的 `MAE={segmented.MAE:.3f}`。"
        )
    else:
        thesis_sentence = (
            f"在基于 10000 组伪随机输入的 host-side behavioral model 评估中，"
            f"`segmented_error_tolerant_voter` 的 `MAE={segmented.MAE:.3f}`，低于 "
            f"`full_32bit_voter` 的 `MAE={full.MAE:.3f}`。"
        )

    return f"""# full_32bit_voter 与 segmented_error_tolerant_voter 输出误差评估报告

## 1. 实验目的

本实验用于比较 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 在相同输入分布下的输出误差趋势，重点观察 exact-lane-outlier、boundary-close 与 pairwise disagreement 对最终投票结果的影响。

## 2. 方法说明

- `full_32bit_voter`：保持完整 `32` 位多数优先与阈值比较语义，在 `reference pair agrees` 时优先输出参考 lane，在其余场景下根据中位值或回退策略决策。
- `segmented_error_tolerant_voter`：使用高位段一致、低位接近与 `boundary_12` 规则，在 approximate lanes 的 boundary-close 情况下更容易转入结构感知判决。
- 本实验统一采用 `healthy_out = r0`，并将 `r0` 视为精确参考 lane。
- 重要限制：本节结果是 `{HOST_SIDE_NOTE}`。

## 3. 输入场景

- 样本数：`{config['samples']}`
- 固定随机种子：`{config['seed']}`
- 阈值设置：`full_threshold={config['full_threshold']}`、`t_low={config['t_low']}`、`t_wrap={config['t_wrap']}`、`low_width={config['low_width']}`
- 场景：
  - `r0-r1 close`
  - `r0-r2 close`
  - `r1-r2 close / r0 outlier`
  - `r1-r2 boundary close`
  - `fully unrelated random`

## 4. 结果表

| Voter | MAE | NMAE | MaxAE | Error_Rate | exact_lane_outlier_hits | boundary_hits | win_cases | lose_cases | same_output_cases | tie_cases | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(summary_table)}

## 5. 差异 case 分析

- 两个 voter 输出完全相同的 case 数：`{pairwise_counts['same_output_cases']}`
- 两个 voter 输出不同的 case 数：`{pairwise_counts['different_output_cases']}`
- `full_32bit_voter` 更接近 `healthy_out` 的 case 数：`{pairwise_counts['full_better_cases']}`
- `segmented_error_tolerant_voter` 更接近 `healthy_out` 的 case 数：`{pairwise_counts['segmented_better_cases']}`
- 输出不同但绝对误差相同的 `tie_cases`：`{pairwise_counts['tie_cases']}`
- 分场景摘要：
{chr(10).join(scenario_lines)}

## 6. 限制说明

- 本实验是 `{HOST_SIDE_NOTE}`，不是 `RTL` 实测。
- 这里比较的是固定输入分布下的输出误差趋势，不能直接替代后续故障注入、时序、面积或整机程序级实验。
- `boundary_hits` 只对 `segmented_error_tolerant_voter` 有定义；`full_32bit_voter` 该字段固定为 `0`。

## 7. 论文可用结论段

{thesis_sentence} 两种 voter 共有 `{pairwise_counts['same_output_cases']}` 个 case 输出完全一致，另有 `{pairwise_counts['different_output_cases']}` 个 case 输出不同，其中 `full_32bit_voter` 更优 `{pairwise_counts['full_better_cases']}` 个，`segmented_error_tolerant_voter` 更优 `{pairwise_counts['segmented_better_cases']}` 个。与此同时，`segmented_error_tolerant_voter` 在本轮评估中记录到 `boundary_hits={segmented.boundary_hits}`，说明其会以不同方式接受 approximate lane 的 boundary-close 结果。因此，可以谨慎写入论文的结论是：`full_32bit_voter` 与 `segmented_error_tolerant_voter` 的输出差异进一步说明，不同投票策略对近似 lane 结果的接受方式不同，后续需要结合可靠性实验和硬件开销共同确定默认表决器策略。需要强调的是，本节结果基于 `{HOST_SIDE_NOTE}`，而非 RTL 实测。
"""


def read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def build_total_summary_markdown(
    adder_summary_rows: list[dict[str, str]],
    voter_summary_rows: list[SummaryRow],
    payload: dict[str, object],
    output_dir: Path,
) -> str:
    pairwise_counts = payload["pairwise_counts"]
    config = payload["config"]
    adder_table = []
    for row in adder_summary_rows:
        adder_table.append(
            "| {method} | {MAE} | {NMAE} | {PSNR} | {SSIM} | {MaxAE} | {Changed_Pixel_Ratio} | {Pixels_within_1_LSB} | {case_wins_vs_csa} | {benchmark_wins_vs_csa} | {notes} |".format(
                **row
            )
        )

    voter_table = []
    for row in voter_summary_rows:
        voter_table.append(
            "| {voter} | {mae:.6f} | {nmae:.12f} | {maxae} | {error_rate:.6f} | {outlier_hits} | {boundary_hits} | {win_cases} | {lose_cases} | {same_output_cases} | {tie_cases} |".format(
                voter=row.voter,
                mae=row.MAE,
                nmae=row.NMAE,
                maxae=row.MaxAE,
                error_rate=row.Error_Rate,
                outlier_hits=row.exact_lane_outlier_hits,
                boundary_hits=row.boundary_hits,
                win_cases=row.win_cases,
                lose_cases=row.lose_cases,
                same_output_cases=row.same_output_cases,
                tie_cases=row.tie_cases,
            )
        )

    adder_by_method = {row["method"]: row for row in adder_summary_rows}
    csa = adder_by_method["CSA aggressive"]
    seta_base = adder_by_method["SETA-Base"]
    seta_hf = adder_by_method["SETA-HF-Search"]
    full = next(row for row in voter_summary_rows if row.voter == "full_32bit_voter")
    segmented = next(row for row in voter_summary_rows if row.voter == "segmented_error_tolerant_voter")
    voter_sentence = (
        "full_32bit_voter 与 segmented_error_tolerant_voter 的输出差异进一步说明，不同投票策略对近似 lane 结果的接受方式不同，后续需要结合可靠性实验和硬件开销共同确定默认表决器策略。"
        if voter_summary_rows
        else ""
    )

    return f"""# 第 5.3 节精度评估汇总

## 1. 近似加法器精度评估

本轮近似加法器部分固定使用当前仓库已验证的 `63` 个 synthetic benchmark-image case，结果来自 `host-side image benchmark evaluation`，不是 `RTL` 应用级逐 workload 实测。

| Method | MAE | NMAE | PSNR | SSIM | MaxAE | Changed_Pixel_Ratio | Pixels_within_1_LSB | case_wins_vs_csa | benchmark_wins_vs_csa | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(adder_table)}

## 2. 表决器输出误差评估

本轮表决器部分固定使用 `{config['samples']}` 组伪随机输入，结果来自 `{HOST_SIDE_NOTE}`。

| Voter | MAE | NMAE | MaxAE | Error_Rate | exact_lane_outlier_hits | boundary_hits | win_cases | lose_cases | same_output_cases | tie_cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(voter_table)}

补充统计：`different_output_cases={pairwise_counts['different_output_cases']}`，`same_output_cases={pairwise_counts['same_output_cases']}`。

## 3. 主要图表路径

- [csa_seta_hf_global_mae.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_global_mae.png'})
- [csa_seta_hf_global_psnr.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_global_psnr.png'})
- [csa_seta_hf_global_ssim.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_global_ssim.png'})
- [csa_seta_hf_global_maxae.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_global_maxae.png'})
- [csa_seta_hf_benchmark_mae.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_benchmark_mae.png'})
- [csa_seta_hf_benchmark_psnr.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_benchmark_psnr.png'})
- [csa_seta_hf_radar.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_radar.png'})
- [csa_seta_hf_metric_heatmap.png]({ROOT_DIR / 'experiments' / 'image_benchmarks' / 'figures' / 'csa_seta_hf_metric_heatmap.png'})
- [voter_accuracy_mae.png]({output_dir / MAE_FIGURE_NAME})
- [voter_accuracy_diff_cases.png]({output_dir / DIFF_CASES_FIGURE_NAME})
- [voter_outlier_boundary_hits.png]({output_dir / OUTLIER_BOUNDARY_FIGURE_NAME})

## 4. 论文第 5.3 节可用总结

实验结果表明，`SETA-HF-Search` 相比 `SETA-Base` 在 `MAE` 和 `SSIM` 上具有一定改善：前者的全局 `MAE={seta_hf['MAE']}`，低于 `SETA-Base` 的 `{seta_base['MAE']}`；全局 `SSIM={seta_hf['SSIM']}`，高于 `SETA-Base` 的 `{seta_base['SSIM']}`。这说明 half-fill-Z6 策略能够缓解原始 fill1 结构的部分误差偏置。然而，`SETA-HF-Search` 并未全面超过 `CSA aggressive`。`CSA aggressive` 在全局 `MAE={csa['MAE']}` 和 `PSNR={csa['PSNR']}` 上仍然更优，而 `SETA-HF-Search` 在 `SSIM={seta_hf['SSIM']}` 和部分 benchmark 上表现出一定竞争力。因此，本文不将 `SETA-HF-Search` 描述为单路最优近似加法器，而是将其作为结构清晰、可综合、与 `AW>=8` 搜索模型一致的 SETA 优化 lane，并通过后续 `ATMR` 投票和 `CSR` 动态选择机制提升整体稳定性。{voter_sentence} 需要强调的是：近似加法器部分来自 `host-side image benchmark evaluation`，表决器部分来自 `{HOST_SIDE_NOTE}`，二者都不应表述为 `RTL` 应用级实测。
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate full and segmented voter output accuracy.")
    parser.add_argument("--seed", type=lambda text: int(text, 0), default=DEFAULT_SEED)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    ensure_dirs(args.output_dir)
    detail_rows, summary_rows, payload = evaluate(args.samples, args.seed)

    detail_csv_path = write_detail_csv(args.output_dir, detail_rows)
    summary_csv_path = write_summary_csv(args.output_dir, summary_rows)
    json_path = write_json(args.output_dir, payload)

    summary_by_name = {row.voter: row for row in summary_rows}
    draw_simple_bar_chart(
        args.output_dir / MAE_FIGURE_NAME,
        "Voter output MAE comparison",
        "10,000 host-side behavioral samples; healthy_out=r0; lower is better.",
        [VOTER_LABELS[name] for name in VOTER_ORDER],
        [summary_by_name[name].MAE for name in VOTER_ORDER],
        [VOTER_COLORS[name] for name in VOTER_ORDER],
        "MAE",
        "{:.3f}",
    )
    draw_pairwise_case_chart(args.output_dir / DIFF_CASES_FIGURE_NAME, payload["pairwise_counts"])
    draw_hit_chart(args.output_dir / OUTLIER_BOUNDARY_FIGURE_NAME, summary_rows)

    voter_summary_md = build_voter_summary_markdown(summary_rows, payload, args.output_dir)
    summary_md_path = args.output_dir / SUMMARY_MD_NAME
    summary_md_path.write_text(voter_summary_md, encoding="utf-8")

    adder_summary_csv = ROOT_DIR / "experiments" / "image_benchmarks" / "results" / "csa_seta_hf_search_summary.csv"
    if adder_summary_csv.exists():
        adder_summary_rows = read_csv_rows(adder_summary_csv)
        total_summary_md = build_total_summary_markdown(adder_summary_rows, summary_rows, payload, args.output_dir)
        total_summary_path = args.output_dir / TOTAL_SUMMARY_MD_NAME
        total_summary_path.write_text(total_summary_md, encoding="utf-8")
        print(f"Wrote {total_summary_path}")
    else:
        print(f"SKIP total summary: missing {adder_summary_csv}")

    print(f"Wrote {detail_csv_path}")
    print(f"Wrote {summary_csv_path}")
    print(f"Wrote {json_path}")
    print(f"Wrote {args.output_dir / MAE_FIGURE_NAME}")
    print(f"Wrote {args.output_dir / DIFF_CASES_FIGURE_NAME}")
    print(f"Wrote {args.output_dir / OUTLIER_BOUNDARY_FIGURE_NAME}")
    print(f"Wrote {summary_md_path}")
    print(f"seed=0x{args.seed:08X} samples={args.samples} full_threshold={FULL_THRESHOLD} t_low={T_LOW} t_wrap={T_WRAP} low_width={LOW_WIDTH}")
    for row in summary_rows:
        print(
            f"{row.voter}: MAE={row.MAE:.6f}, NMAE={row.NMAE:.12f}, "
            f"MaxAE={row.MaxAE}, Error_Rate={row.Error_Rate:.6f}, "
            f"exact_lane_outlier_hits={row.exact_lane_outlier_hits}, boundary_hits={row.boundary_hits}"
        )


if __name__ == "__main__":
    main()
