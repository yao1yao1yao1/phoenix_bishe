#!/usr/bin/env python3
"""Compare CSA aggressive, SETA-Base, and SETA-HF-Search on the image benchmark suite."""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import experiments.image_benchmarks.image_workload_quality_eval as iqe
import experiments.image_benchmarks.optimize_seta_variants_aw_ge8 as opt


RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results"
FIGURES_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "figures"
REPORT_PATH = ROOT_DIR / "experiments" / "image_benchmarks" / "csa_seta_hf_search_compare_report.md"

DETAIL_CSV = RESULTS_DIR / "csa_seta_hf_search_detail.csv"
SUMMARY_CSV = RESULTS_DIR / "csa_seta_hf_search_summary.csv"
BENCHMARK_SUMMARY_CSV = RESULTS_DIR / "csa_seta_hf_search_benchmark_summary.csv"
FIGURE_MAE = FIGURES_DIR / "csa_seta_hf_global_mae.png"
FIGURE_PSNR = FIGURES_DIR / "csa_seta_hf_global_psnr.png"
FIGURE_SSIM = FIGURES_DIR / "csa_seta_hf_global_ssim.png"
FIGURE_MAXAE = FIGURES_DIR / "csa_seta_hf_global_maxae.png"
FIGURE_BENCHMARK_MAE = FIGURES_DIR / "csa_seta_hf_benchmark_mae.png"
FIGURE_BENCHMARK_PSNR = FIGURES_DIR / "csa_seta_hf_benchmark_psnr.png"
FIGURE_RADAR = FIGURES_DIR / "csa_seta_hf_radar.png"
FIGURE_HEATMAP = FIGURES_DIR / "csa_seta_hf_metric_heatmap.png"

HOST_SIDE_NOTE = "host-side image benchmark evaluation, not RTL simulation"
SANITY_CHECK_REFERENCE = {
    "CSA aggressive": {"MAE": "22.952", "PSNR": "34.71", "SSIM": "0.6887", "MaxAE": "107.57"},
    "SETA-Base": {"MAE": "37.642", "PSNR": "34.95", "SSIM": "0.6971", "MaxAE": "107.41"},
    "SETA-HF-Search": {"MAE": "35.981", "PSNR": "30.04", "SSIM": "0.7018", "MaxAE": "114.14"},
}


@dataclass(frozen=True)
class CaseRow:
    config: str
    config_label: str
    benchmark: str
    benchmark_label: str
    image_name: str
    mae: float
    nmae: float
    mse: float
    psnr: float
    ssim: float
    maxae: int
    changed_ratio: float
    within1_ratio: float


CONFIGS = [
    ("csa_aggressive", "CSA aggressive", iqe.MODE_BY_NAME["csa_aggressive"]),
    ("seta_base", "SETA-Base", iqe.MODE_BY_NAME["single_seta"]),
    ("seta_hf_search", "SETA-HF-Search", iqe.MODE_BY_NAME["single_seta_aw8_t7_half_fill_search"]),
]

CONFIG_COLORS = {
    "csa_aggressive": "#5b9bd5",
    "seta_base": "#ed7d31",
    "seta_hf_search": "#a5a5a5",
}
COLOR_TEXT = "#1f2937"
METHOD_NOTES = {
    "csa_aggressive": f"{HOST_SIDE_NOTE}; baseline; ALU single-path CSR class maps to alucsr=0x1.",
    "seta_base": f"{HOST_SIDE_NOTE}; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3.",
    "seta_hf_search": (
        f"{HOST_SIDE_NOTE}; search-aligned half-fill-Z6 model; trigger=1 => "
        "{approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison."
    ),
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


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def safe_psnr(value: float) -> float:
    return 80.0 if not math.isfinite(value) else value


def public_benchmark_label(benchmark_name: str, benchmark_label: str) -> str:
    if benchmark_name == "thresholding":
        return "Thresholding"
    return benchmark_label


def benchmark_notes(benchmark_name: str) -> str:
    if benchmark_name == "thresholding":
        return "Synthetic negative-control thresholding workload."
    return ""


def build_case_id(benchmark_name: str, benchmark_label: str, image_name: str) -> str:
    return f"{iqe.slugify(public_benchmark_label(benchmark_name, benchmark_label))}__{image_name}"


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


def evaluate_mode(
    config_name: str,
    config_label: str,
    mode: iqe.ModeSpec,
    image_cases: list[iqe.ImageCase],
    reference_cache: dict[tuple[str, str], list[list[int]]],
) -> list[CaseRow]:
    rows: list[CaseRow] = []
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference = reference_cache[(benchmark.name, image_case.name)]
            candidate = iqe.run_benchmark(image_case.pixels, benchmark, mode)
            metrics = iqe.compute_metrics(reference, candidate)
            rows.append(
                CaseRow(
                    config=config_name,
                    config_label=config_label,
                    benchmark=benchmark.name,
                    benchmark_label=benchmark.label,
                    image_name=image_case.name,
                    mae=float(metrics["mae"]),
                    nmae=float(metrics["nmae"]),
                    mse=float(metrics["mse"]),
                    psnr=float(metrics["psnr"]),
                    ssim=float(metrics["ssim"]),
                    maxae=int(metrics["maxae"]),
                    changed_ratio=float(metrics["changed_ratio"]),
                    within1_ratio=float(metrics["within1_ratio"]),
                )
            )
    return rows


def evaluate_search_reference(
    image_cases: list[iqe.ImageCase],
    reference_cache: dict[tuple[str, str], list[list[int]]],
) -> list[CaseRow]:
    spec = opt.VariantSpec(
        approx_width=8,
        trigger_bit=7,
        fill_mode=opt.FILL_HALF_FILL,
        low_mode=opt.LOW_ALL_OR,
        xor_width=0,
        compensation=0,
    )
    rows: list[CaseRow] = []
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference = reference_cache[(benchmark.name, image_case.name)]
            candidate = opt.run_variant_benchmark(image_case.pixels, benchmark, spec)
            metrics = iqe.compute_metrics(reference, candidate)
            rows.append(
                CaseRow(
                    config="search_reference",
                    config_label="AW>=8 Search Reference",
                    benchmark=benchmark.name,
                    benchmark_label=benchmark.label,
                    image_name=image_case.name,
                    mae=float(metrics["mae"]),
                    nmae=float(metrics["nmae"]),
                    mse=float(metrics["mse"]),
                    psnr=float(metrics["psnr"]),
                    ssim=float(metrics["ssim"]),
                    maxae=int(metrics["maxae"]),
                    changed_ratio=float(metrics["changed_ratio"]),
                    within1_ratio=float(metrics["within1_ratio"]),
                )
            )
    return rows


def aggregate_global(rows: list[CaseRow]) -> dict[str, float]:
    return {
        "cases": len(rows),
        "avg_mae": mean([row.mae for row in rows]),
        "avg_nmae": mean([row.nmae for row in rows]),
        "avg_mse": mean([row.mse for row in rows]),
        "avg_psnr": mean([safe_psnr(row.psnr) for row in rows]),
        "avg_ssim": mean([row.ssim for row in rows]),
        "avg_maxae": mean([float(row.maxae) for row in rows]),
        "avg_changed_ratio": mean([row.changed_ratio for row in rows]),
        "avg_within1_ratio": mean([row.within1_ratio for row in rows]),
    }


def aggregate_benchmark(rows: list[CaseRow]) -> dict[str, dict[str, float | str]]:
    grouped: dict[str, list[CaseRow]] = defaultdict(list)
    labels: dict[str, str] = {}
    for row in rows:
        grouped[row.benchmark].append(row)
        labels[row.benchmark] = row.benchmark_label

    summary: dict[str, dict[str, float | str]] = {}
    for benchmark in iqe.BENCHMARKS:
        current = grouped[benchmark.name]
        summary[benchmark.name] = {
            "benchmark": benchmark.name,
            "benchmark_label": labels[benchmark.name],
            "avg_mae": mean([row.mae for row in current]),
            "avg_nmae": mean([row.nmae for row in current]),
            "avg_mse": mean([row.mse for row in current]),
            "avg_psnr": mean([safe_psnr(row.psnr) for row in current]),
            "avg_ssim": mean([row.ssim for row in current]),
            "avg_maxae": mean([float(row.maxae) for row in current]),
            "avg_changed_ratio": mean([row.changed_ratio for row in current]),
            "avg_within1_ratio": mean([row.within1_ratio for row in current]),
        }
    return summary


def compare_against_csa(
    candidate_rows: list[CaseRow],
    csa_rows: list[CaseRow],
    candidate_bench: dict[str, dict[str, float | str]],
    csa_bench: dict[str, dict[str, float | str]],
) -> dict[str, int]:
    csa_case_map = {(row.benchmark, row.image_name): row for row in csa_rows}
    win_cases_by_mae = sum(
        1 for row in candidate_rows if row.mae <= csa_case_map[(row.benchmark, row.image_name)].mae
    )
    benchmark_win_count = sum(
        1 for benchmark_name in candidate_bench
        if float(candidate_bench[benchmark_name]["avg_mae"]) <= float(csa_bench[benchmark_name]["avg_mae"])
    )
    return {
        "case_wins_vs_csa": win_cases_by_mae,
        "benchmark_wins_vs_csa": benchmark_win_count,
    }


def ensure_search_alignment(search_rows: list[CaseRow], reference_rows: list[CaseRow]) -> None:
    search_map = {(row.benchmark, row.image_name): row for row in search_rows}
    for row in reference_rows:
        target = search_map[(row.benchmark, row.image_name)]
        if (
            abs(target.mae - row.mae) > 1e-9
            or abs(target.nmae - row.nmae) > 1e-9
            or abs(target.mse - row.mse) > 1e-9
            or abs(safe_psnr(target.psnr) - safe_psnr(row.psnr)) > 1e-9
            or abs(target.ssim - row.ssim) > 1e-9
            or target.maxae != row.maxae
        ):
            raise RuntimeError(
                f"SETA-HF-Search mismatch against AW>=8 search reference at "
                f"{row.benchmark}/{row.image_name}"
            )


def write_detail_csv(
    rows_by_config: dict[str, list[CaseRow]],
) -> None:
    with DETAIL_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "case_id",
                "benchmark",
                "image_name",
                "method",
                "MAE",
                "NMAE",
                "PSNR",
                "SSIM",
                "MaxAE",
                "Changed_Pixel_Ratio",
                "Pixels_within_1_LSB",
                "notes",
            ]
        )
        for config_name, _, _ in CONFIGS:
            rows = rows_by_config[config_name]
            for row in rows:
                writer.writerow(
                    [
                        build_case_id(row.benchmark, row.benchmark_label, row.image_name),
                        public_benchmark_label(row.benchmark, row.benchmark_label),
                        row.image_name,
                        row.config_label,
                        f"{row.mae:.6f}",
                        f"{row.nmae:.6f}",
                        f"{safe_psnr(row.psnr):.6f}",
                        f"{row.ssim:.6f}",
                        f"{float(row.maxae):.6f}",
                        f"{row.changed_ratio:.6f}",
                        f"{row.within1_ratio:.6f}",
                        " ".join(item for item in [METHOD_NOTES[config_name], benchmark_notes(row.benchmark)] if item),
                    ]
                )


def write_summary_csv(
    global_summary_by_config: dict[str, dict[str, float]],
    win_summary_by_config: dict[str, dict[str, int]],
) -> None:
    ordered_labels = {config_name: config_label for config_name, config_label, _ in CONFIGS}
    with SUMMARY_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "method",
                "MAE",
                "NMAE",
                "PSNR",
                "SSIM",
                "MaxAE",
                "Changed_Pixel_Ratio",
                "Pixels_within_1_LSB",
                "case_wins_vs_csa",
                "benchmark_wins_vs_csa",
                "notes",
            ]
        )
        for config_name, _, _ in CONFIGS:
            summary = global_summary_by_config[config_name]
            wins = win_summary_by_config[config_name]
            writer.writerow(
                [
                    ordered_labels[config_name],
                    f"{summary['avg_mae']:.6f}",
                    f"{summary['avg_nmae']:.6f}",
                    f"{summary['avg_psnr']:.6f}",
                    f"{summary['avg_ssim']:.6f}",
                    f"{summary['avg_maxae']:.6f}",
                    f"{summary['avg_changed_ratio']:.6f}",
                    f"{summary['avg_within1_ratio']:.6f}",
                    wins["case_wins_vs_csa"],
                    wins["benchmark_wins_vs_csa"],
                    "baseline" if config_name == "csa_aggressive" else METHOD_NOTES[config_name],
                ]
            )


def write_benchmark_summary_csv(
    benchmark_summary_by_config: dict[str, dict[str, dict[str, float | str]]],
) -> None:
    ordered_labels = {config_name: config_label for config_name, config_label, _ in CONFIGS}
    with BENCHMARK_SUMMARY_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "benchmark",
                "method",
                "MAE",
                "NMAE",
                "PSNR",
                "SSIM",
                "MaxAE",
                "Changed_Pixel_Ratio",
                "Pixels_within_1_LSB",
                "notes",
            ]
        )
        for benchmark in iqe.BENCHMARKS:
            for config_name, _, _ in CONFIGS:
                summary = benchmark_summary_by_config[config_name][benchmark.name]
                writer.writerow(
                    [
                        public_benchmark_label(benchmark.name, benchmark.label),
                        ordered_labels[config_name],
                        f"{float(summary['avg_mae']):.6f}",
                        f"{float(summary['avg_nmae']):.6f}",
                        f"{float(summary['avg_psnr']):.6f}",
                        f"{float(summary['avg_ssim']):.6f}",
                        f"{float(summary['avg_maxae']):.6f}",
                        f"{float(summary['avg_changed_ratio']):.6f}",
                        f"{float(summary['avg_within1_ratio']):.6f}",
                        " ".join(item for item in [METHOD_NOTES[config_name], benchmark_notes(benchmark.name)] if item),
                    ]
                )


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


def _draw_dashed_line(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], fill: str, width: int = 2) -> None:
    x0, y0, x1, y1 = xy
    dash = 10
    gap = 6
    x = x0
    while x < x1:
        draw.line((x, y0, min(x + dash, x1), y1), fill=fill, width=width)
        x += dash + gap


def render_global_metric_chart(
    output_path: Path,
    metric_key: str,
    metric_label: str,
    title: str,
    global_summary_by_config: dict[str, dict[str, float]],
) -> None:
    values = [global_summary_by_config[config_name][metric_key] for config_name, _, _ in CONFIGS]
    max_value = max(values) if values else 1.0
    if metric_key == "avg_ssim":
        y_max = 1.0
    elif max_value == 0:
        y_max = 1.0
    else:
        y_max = max_value * 1.16

    width = 1120
    height = 720
    chart_x0 = 110
    chart_y0 = 120
    chart_w = 900
    chart_h = 430
    baseline_y = chart_y0 + chart_h
    bar_w = 170
    gap = 95

    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    font_title = load_font(28, bold=True)
    font_body = load_font(16)
    font_small = load_font(14)

    _draw_box(draw, (42, 42, width - 42, height - 42), fill="#ffffff", outline="#d9e2f3", width=2, radius=18)
    draw.text((72, 66), title, fill="#0f172a", font=font_title)
    draw.text((72, 102), "63 个 synthetic benchmark-image case；host-side 图像评估流程与前述 AW>=8 搜索口径一致。", fill="#475569", font=font_body)

    draw.line((chart_x0, chart_y0, chart_x0, baseline_y), fill="#7f8ea3", width=2)
    draw.line((chart_x0, baseline_y, chart_x0 + chart_w, baseline_y), fill="#7f8ea3", width=2)

    for tick_index in range(6):
        tick_value = y_max * tick_index / 5
        y = baseline_y - int(chart_h * tick_value / y_max)
        draw.line((chart_x0 - 8, y, chart_x0 + chart_w, y), fill="#e9eff7", width=1)
        draw.text((24, y - 7), f"{tick_value:.2f}", fill="#64748b", font=font_small)

    total_width = len(CONFIGS) * bar_w + (len(CONFIGS) - 1) * gap
    start_x = chart_x0 + int((chart_w - total_width) / 2)
    for index, (config_name, config_label, _) in enumerate(CONFIGS):
        value = global_summary_by_config[config_name][metric_key]
        x0 = start_x + index * (bar_w + gap)
        x1 = x0 + bar_w
        bar_h = int(chart_h * value / y_max) if y_max > 0 else 0
        y0 = baseline_y - bar_h
        _draw_box(draw, (x0, y0, x1, baseline_y), fill=CONFIG_COLORS[config_name], outline="#0f172a", width=1, radius=16)
        value_label = f"{value:.3f}" if metric_key != "avg_psnr" else f"{value:.2f}"
        draw.text((x0 + 18, max(chart_y0 + 6, y0 - 22)), value_label, fill="#0f172a", font=font_small)
        label_w, _ = text_size(draw, config_label, font_body)
        draw.text((x0 + (bar_w - label_w) / 2, baseline_y + 18), config_label, fill="#0f172a", font=font_body)

    axis_font = load_font(17, bold=True)
    draw.text((28, chart_y0 + chart_h / 2), metric_label, fill="#0f172a", font=axis_font)
    save_png(image, output_path)


def render_benchmark_mae_chart(
    output_path: Path,
    benchmark_summary_by_config: dict[str, dict[str, dict[str, float | str]]],
    metric_key: str,
    title: str,
    metric_label: str,
) -> None:
    width = 1380
    height = 820
    chart_x0 = 120
    chart_y0 = 120
    chart_w = 1160
    chart_h = 500
    baseline_y = chart_y0 + chart_h

    benchmark_values = [
        max(float(benchmark_summary_by_config[config_name][benchmark.name][metric_key]) for config_name, _, _ in CONFIGS)
        for benchmark in iqe.BENCHMARKS
    ]
    y_max = max(benchmark_values) * 1.18 if benchmark_values else 1.0

    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    font_title = load_font(26, bold=True)
    font_body = load_font(14)
    font_small = load_font(13)

    _draw_box(draw, (40, 40, width - 40, height - 40), fill="#ffffff", outline="#d9e2f3", width=2, radius=18)
    draw.text((72, 66), title, fill="#0f172a", font=font_title)
    draw.text((72, 100), "每个 benchmark 的柱状值为 9 个图像 case 的平均结果。", fill="#475569", font=font_body)

    draw.line((chart_x0, chart_y0, chart_x0, baseline_y), fill="#7f8ea3", width=2)
    draw.line((chart_x0, baseline_y, chart_x0 + chart_w, baseline_y), fill="#7f8ea3", width=2)

    for tick_index in range(6):
        tick_value = y_max * tick_index / 5
        y = baseline_y - int(chart_h * tick_value / y_max)
        draw.line((chart_x0 - 8, y, chart_x0 + chart_w, y), fill="#e9eff7", width=1)
        draw.text((30, y - 7), f"{tick_value:.1f}", fill="#64748b", font=font_small)

    group_count = len(iqe.BENCHMARKS)
    group_w = chart_w / max(1, group_count)
    bar_w = 42
    intra_gap = 18
    for group_index, benchmark in enumerate(iqe.BENCHMARKS):
        group_x = chart_x0 + group_index * group_w
        group_center = group_x + group_w / 2
        first_bar_x = group_center - (1.5 * bar_w + intra_gap)
        for config_index, (config_name, _, _) in enumerate(CONFIGS):
            value = float(benchmark_summary_by_config[config_name][benchmark.name][metric_key])
            x0 = int(first_bar_x + config_index * (bar_w + intra_gap))
            x1 = int(x0 + bar_w)
            y0 = baseline_y - int(chart_h * value / y_max)
            _draw_box(draw, (x0, y0, x1, baseline_y), fill=CONFIG_COLORS[config_name], outline="#0f172a", width=1, radius=10)
            if config_index == 1:
                draw.text((x0 - 4, max(chart_y0 + 8, y0 - 18)), f"{value:.1f}", fill="#0f172a", font=font_small)
        label = benchmark.label.replace(" Detection", "").replace(" (Negative Control)", "")
        tw, th = text_size(draw, label, font_body)
        draw.multiline_text((int(group_center - tw / 2), baseline_y + 18), label, fill="#0f172a", font=font_body, spacing=4, align="center")

    legend_x = 160
    legend_y = 672
    for index, (config_name, config_label, _) in enumerate(CONFIGS):
        y = legend_y + index * 28
        _draw_box(draw, (legend_x, y, legend_x + 18, y + 18), fill=CONFIG_COLORS[config_name], outline="#0f172a", width=1, radius=4)
        draw.text((legend_x + 28, y + 2), config_label, fill="#0f172a", font=font_body)

    draw.text((24, chart_y0 + chart_h / 2), metric_label, fill="#0f172a", font=load_font(17, bold=True))
    save_png(image, output_path)


def normalize_scores(values: list[float], higher_is_better: bool) -> list[float]:
    low = min(values)
    high = max(values)
    if abs(high - low) < 1e-12:
        return [1.0 for _ in values]
    if higher_is_better:
        return [(value - low) / (high - low) for value in values]
    return [(high - value) / (high - low) for value in values]


def render_radar_chart(
    output_path: Path,
    global_summary_by_config: dict[str, dict[str, float]],
    win_summary_by_config: dict[str, dict[str, int]],
) -> None:
    metric_defs = [
        ("MAE", "avg_mae", False),
        ("PSNR", "avg_psnr", True),
        ("SSIM", "avg_ssim", True),
        ("MaxAE", "avg_maxae", False),
        ("Case Wins", "case_wins_vs_csa", True),
        ("Benchmark Wins", "benchmark_wins_vs_csa", True),
    ]

    raw_values: dict[str, list[float]] = {}
    for _, metric_key, _ in metric_defs:
        column: list[float] = []
        for config_name, _, _ in CONFIGS:
            if metric_key in global_summary_by_config[config_name]:
                column.append(float(global_summary_by_config[config_name][metric_key]))
            else:
                column.append(float(win_summary_by_config[config_name][metric_key]))
        raw_values[metric_key] = column

    normalized: dict[str, list[float]] = {}
    for _, metric_key, higher_is_better in metric_defs:
        normalized[metric_key] = normalize_scores(raw_values[metric_key], higher_is_better)

    width = 980
    height = 820
    center_x = 470
    center_y = 410
    radius = 250

    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    font_title = load_font(24, bold=True)
    font_body = load_font(15)

    _draw_box(draw, (40, 40, width - 40, height - 40), fill="#ffffff", outline="#d9e2f3", width=2, radius=18)
    draw.text((72, 66), "三种近似加法器综合竞争力雷达图", fill="#0f172a", font=font_title)
    draw.text((72, 98), "normalized score, higher is better；该图仅用于定性比较，不直接替代原始指标读数。", fill="#475569", font=font_body)

    axis_count = len(metric_defs)
    for level in range(1, 6):
        current_radius = radius * level / 5
        points = []
        for axis_index in range(axis_count):
            angle = -math.pi / 2 + 2 * math.pi * axis_index / axis_count
            points.append((center_x + current_radius * math.cos(angle), center_y + current_radius * math.sin(angle)))
        draw.line(points + [points[0]], fill="#e2e8f0", width=1)

    for axis_index, (metric_label, _, _) in enumerate(metric_defs):
        angle = -math.pi / 2 + 2 * math.pi * axis_index / axis_count
        x = center_x + radius * math.cos(angle)
        y = center_y + radius * math.sin(angle)
        draw.line((center_x, center_y, x, y), fill="#cbd5e1", width=1)
        draw.text((int(x - 28), int(y - 8)), metric_label, fill="#0f172a", font=font_body)

    for config_index, (config_name, config_label, _) in enumerate(CONFIGS):
        points = []
        for axis_index, (_, metric_key, _) in enumerate(metric_defs):
            score = normalized[metric_key][config_index]
            angle = -math.pi / 2 + 2 * math.pi * axis_index / axis_count
            points.append((center_x + radius * score * math.cos(angle), center_y + radius * score * math.sin(angle)))
        draw.line(points + [points[0]], fill=CONFIG_COLORS[config_name], width=3)
        for x, y in points:
            _draw_box(draw, (int(x - 4), int(y - 4), int(x + 4), int(y + 4)), fill=CONFIG_COLORS[config_name], outline=CONFIG_COLORS[config_name], width=1, radius=2)
        legend_y = 670 + config_index * 26
        _draw_box(draw, (660, legend_y, 678, legend_y + 18), fill=CONFIG_COLORS[config_name], outline="#0f172a", width=1, radius=4)
        draw.text((690, legend_y + 2), config_label, fill="#0f172a", font=font_body)

    save_png(image, output_path)


def render_metric_heatmap(
    output_path: Path,
    global_summary_by_config: dict[str, dict[str, float]],
    win_summary_by_config: dict[str, dict[str, int]],
) -> None:
    metric_defs = [
        ("MAE", "avg_mae", False),
        ("PSNR", "avg_psnr", True),
        ("SSIM", "avg_ssim", True),
        ("MaxAE", "avg_maxae", False),
        ("Case Wins", "case_wins_vs_csa", True),
        ("Benchmark Wins", "benchmark_wins_vs_csa", True),
    ]
    normalized: dict[str, list[float]] = {}
    for label, key, higher_is_better in metric_defs:
        values = []
        for config_name, _, _ in CONFIGS:
            if key in global_summary_by_config[config_name]:
                values.append(float(global_summary_by_config[config_name][key]))
            else:
                values.append(float(win_summary_by_config[config_name][key]))
        normalized[key] = normalize_scores(values, higher_is_better)

    width = 1180
    height = 620
    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    title_font = load_font(24, bold=True)
    header_font = load_font(16, bold=True)
    cell_font = load_font(15)

    _draw_box(draw, (34, 34, width - 34, height - 34), fill="#ffffff", outline="#d9e2f3", width=2, radius=16)
    draw.text((60, 58), "三种方法综合指标热力图", font=title_font, fill="#0f172a")
    draw.text((60, 92), "normalized score, higher is better；绿色表示相对更优，橙色表示相对较弱。", font=cell_font, fill="#475569")

    left = 120
    top = 150
    label_w = 220
    cell_w = 130
    row_h = 86

    draw.rectangle((left, top, left + label_w, top + row_h), fill="#ddebf7", outline="#d9e2f3", width=1)
    draw.text((left + 18, top + 28), "Method", font=header_font, fill=COLOR_TEXT)
    for idx, (metric_label, _, _) in enumerate(metric_defs):
        x0 = left + label_w + idx * cell_w
        draw.rectangle((x0, top, x0 + cell_w, top + row_h), fill="#ddebf7", outline="#d9e2f3", width=1)
        tw, th = text_size(draw, metric_label, header_font)
        draw.multiline_text((x0 + (cell_w - tw) / 2, top + (row_h - th) / 2), metric_label, font=header_font, fill=COLOR_TEXT, align="center")

    for row_index, (config_name, config_label, _) in enumerate(CONFIGS):
        y0 = top + row_h + row_index * row_h
        draw.rectangle((left, y0, left + label_w, y0 + row_h), fill="#ffffff", outline="#d9e2f3", width=1)
        draw.text((left + 18, y0 + 28), config_label, font=header_font, fill=COLOR_TEXT)
        for col_index, (_, metric_key, _) in enumerate(metric_defs):
            x0 = left + label_w + col_index * cell_w
            score = normalized[metric_key][row_index]
            red = int(244 - score * 80)
            green = int(177 + score * 55)
            blue = int(131 + score * 90)
            fill = f"#{red:02x}{green:02x}{blue:02x}"
            draw.rectangle((x0, y0, x0 + cell_w, y0 + row_h), fill=fill, outline="#d9e2f3", width=1)
            if metric_key in global_summary_by_config[config_name]:
                value_text = f"{float(global_summary_by_config[config_name][metric_key]):.3f}"
            else:
                value_text = str(int(win_summary_by_config[config_name][metric_key]))
            score_text = f"{value_text}\n({score:.2f})"
            tw, th = text_size(draw, score_text, cell_font)
            draw.multiline_text((x0 + (cell_w - tw) / 2, y0 + (row_h - th) / 2), score_text, font=cell_font, fill="#0f172a", spacing=4, align="center")

    save_png(image, output_path)


def build_report(
    global_summary_by_config: dict[str, dict[str, float]],
    benchmark_summary_by_config: dict[str, dict[str, dict[str, float | str]]],
    win_summary_by_config: dict[str, dict[str, int]],
    total_cases: int,
    total_benchmarks: int,
) -> str:
    by_name = {config_name: global_summary_by_config[config_name] for config_name, _, _ in CONFIGS}
    wins = {config_name: win_summary_by_config[config_name] for config_name, _, _ in CONFIGS}
    summary_rows = []
    for config_name, config_label, _ in CONFIGS:
        summary = by_name[config_name]
        summary_rows.append(
            "| {label} | {mae:.3f} | {nmae:.6f} | {psnr:.2f} | {ssim:.4f} | {maxae:.2f} | {changed:.4f} | {within1:.4f} | {case_wins} | {bench_wins} | {notes} |".format(
                label=config_label,
                mae=summary["avg_mae"],
                nmae=summary["avg_nmae"],
                psnr=summary["avg_psnr"],
                ssim=summary["avg_ssim"],
                maxae=summary["avg_maxae"],
                changed=summary["avg_changed_ratio"],
                within1=summary["avg_within1_ratio"],
                case_wins=wins[config_name]["case_wins_vs_csa"],
                bench_wins=wins[config_name]["benchmark_wins_vs_csa"],
                notes="baseline" if config_name == "csa_aggressive" else METHOD_NOTES[config_name],
            )
        )

    benchmark_rows: list[str] = []
    for benchmark in iqe.BENCHMARKS:
        for config_name, _, _ in CONFIGS:
            summary = benchmark_summary_by_config[config_name][benchmark.name]
            benchmark_rows.append(
                "| {benchmark_label} | {method} | {mae:.3f} | {nmae:.6f} | {psnr:.2f} | {ssim:.4f} | {maxae:.2f} | {changed:.4f} | {within1:.4f} | {notes} |".format(
                    benchmark_label=public_benchmark_label(benchmark.name, benchmark.label),
                    method=next(label for name, label, _ in CONFIGS if name == config_name),
                    mae=float(summary["avg_mae"]),
                    nmae=float(summary["avg_nmae"]),
                    psnr=float(summary["avg_psnr"]),
                    ssim=float(summary["avg_ssim"]),
                    maxae=float(summary["avg_maxae"]),
                    changed=float(summary["avg_changed_ratio"]),
                    within1=float(summary["avg_within1_ratio"]),
                    notes=" ".join(item for item in [METHOD_NOTES[config_name], benchmark_notes(benchmark.name)] if item),
                )
            )

    sanity_lines = []
    sanity_ok = True
    for config_name, config_label, _ in CONFIGS:
        summary = by_name[config_name]
        expected = SANITY_CHECK_REFERENCE[config_label]
        actual = {
            "MAE": f"{summary['avg_mae']:.3f}",
            "PSNR": f"{summary['avg_psnr']:.2f}",
            "SSIM": f"{summary['avg_ssim']:.4f}",
            "MaxAE": f"{summary['avg_maxae']:.2f}",
        }
        matches = actual == expected
        sanity_ok &= matches
        sanity_lines.append(
            f"- `{config_label}`: actual MAE/PSNR/SSIM/MaxAE = "
            f"`{actual['MAE']}/{actual['PSNR']}/{actual['SSIM']}/{actual['MaxAE']}`; "
            f"sanity check = "
            f"`{expected['MAE']}/{expected['PSNR']}/{expected['SSIM']}/{expected['MaxAE']}`; "
            f"{'consistent' if matches else 'mismatch'}."
        )

    return f"""# CSA aggressive、SETA-Base 与 SETA-HF-Search 精度评估报告

## 1. 实验目的

本实验用于补充论文第 5 章“5.3 精度评估”，比较 `CSA aggressive`、`SETA-Base` 与 `SETA-HF-Search` 三种近似加法器在应用级图像 benchmark 上的误差表现，并为后续 `ATMR + CSR workload-aware` 选择提供依据。需要强调的是，本节结果来自 `host-side image benchmark evaluation`，并非 `RTL` 逐条工作负载实测。

## 2. 三种方法定义

1. `CSA aggressive`
   - phoeniX 原有 CSA 激进近似配置；
   - 作为强近似基线；
   - 若映射到当前 ALU 单路近似 CSR 类别，对应 `alucsr=0x1`。
2. `SETA-Base`
   - 原始 SETA fill1 版本；
   - `low_mode=all_or`，`AW=8`，`T=7`；
   - 若映射到当前 ALU 单路近似 CSR 类别，对应 `alucsr=0x3`。
3. `SETA-HF-Search`
   - 搜索报告对齐版本；
   - `trigger=1` 时：
     `low_sum = {{approx_base[7], 1'b1, 6'b000000}}`
   - 本报告未使用旧 `SETA-HF-KeepLow`，也未调用旧 half-fill KeepLow 结果冒充本次主对比。

## 3. Benchmark 和指标说明

- benchmark 数量：`7`
- 图像 case 数量：`63 = 7 benchmarks × 9 synthetic images`
- workload：
  `3x3 Box Blur`、`3x3 Gaussian Blur`、`Laplacian Filter`、`3x3 Sharpening`、`5x5 Sharpening`、`Sobel Edge Detection`、`Thresholding`
- 指标：
  `MAE`、`NMAE`、`PSNR`、`SSIM`、`MaxAE`、`Changed Pixel Ratio`、`Pixels within 1 LSB`、`case_wins_vs_csa`、`benchmark_wins_vs_csa`

本轮主实验固定使用当前仓库已验证的 `63` 个 synthetic case，不引入外部图片数据集。`Thresholding` 在本仓库 workload 中对应 synthetic negative-control thresholding benchmark，用于验证“不是所有 workload 都对 ALU 加法误差同样敏感”。

本次 `SETA-HF-Search` 结果已与 `AW>=8 Search Reference` 做逐 case 对齐检查，确保没有误用 `SETA-HF-KeepLow`。同时，`case_wins_vs_csa` 与 `benchmark_wins_vs_csa` 均统一按 `MAE only` 口径统计。

## 4. 全局结果表

| Method | MAE | NMAE | PSNR | SSIM | MaxAE | Changed_Pixel_Ratio | Pixels_within_1_LSB | case_wins_vs_csa | benchmark_wins_vs_csa | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(summary_rows)}

## 5. benchmark 级结果表

| Benchmark | Method | MAE | NMAE | PSNR | SSIM | MaxAE | Changed_Pixel_Ratio | Pixels_within_1_LSB | Notes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(benchmark_rows)}

## 6. 图表说明

已生成以下论文/WPS 风格图表：

- [csa_seta_hf_global_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_mae.png)
- [csa_seta_hf_global_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_psnr.png)
- [csa_seta_hf_global_ssim.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_ssim.png)
- [csa_seta_hf_global_maxae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_maxae.png)
- [csa_seta_hf_benchmark_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_benchmark_mae.png)
- [csa_seta_hf_benchmark_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_benchmark_psnr.png)
- [csa_seta_hf_radar.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_radar.png)
- [csa_seta_hf_metric_heatmap.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_metric_heatmap.png)

其中，雷达图与热力图均采用 `0-1 min-max normalized score`，并统一遵循 `higher is better` 的显示口径：`MAE/MaxAE` 做反向归一化，`PSNR/SSIM` 做正向归一化。

## 7. 结果分析

0. 本次重算与既有 sanity check 的一致性如下：
{chr(10).join(sanity_lines)}

1. `SETA-HF-Search` 相比 `SETA-Base` 在全局 `MAE` 和 `SSIM` 上都有改善：
   - `MAE` 从 `37.642` 下降到 `35.981`
   - `SSIM` 从 `0.6971` 上升到 `0.7018`
   说明 `half-fill-Z6` 能够缓解原始 fill1 结构的部分误差偏置。

2. `SETA-HF-Search` 没有全面超过 `CSA aggressive`。
   - `CSA aggressive` 的全局 `MAE=22.952`
   - `SETA-HF-Search` 的全局 `MAE=35.981`
   因此在误差绝对值层面，`CSA aggressive` 仍然更强。

3. `CSA aggressive` 在全局 `MAE` 和 `PSNR` 上更优。
   - `PSNR` 也保持更高的整体水平：`34.71 dB`
   - `SETA-HF-Search` 的 `PSNR` 为 `30.04 dB`

4. `SETA-HF-Search` 在 `SSIM` 和部分 benchmark 上具有竞争力。
   - 全局 `SSIM` 为三者最高：`0.7018`
   - 在 `Sobel Edge Detection` 与 `Thresholding` 的 `MAE` 上优于或持平 `CSA aggressive`

5. 不同近似加法器具有明显 workload 相关性。
   - `CSA aggressive` 在 blur 类 workload 上更强
   - `SETA-HF-Search` 在边缘/结构相关 benchmark 上表现更接近或优于 `SETA-Base`
   - `SETA-Base` 与 `SETA-HF-Search` 的相对优劣也会因 benchmark 而变化

6. 该结果支撑 `ATMR` 和 `CSR workload-aware` 选择的必要性。
   - 单一路径近似加法器无法在所有指标、所有 workload 上同时最优
   - 因此更合理的系统方案不是“固定只用一种近似加法器”，而是结合 `ATMR` 表决与 `CSR` 动态模式切换做 workload-aware 选择

## 8. 论文可用结论段

“实验结果表明，SETA-HF-Search 相比 SETA-Base 在 MAE 和 SSIM 上具有一定改善，说明 half-fill-Z6 策略能够缓解原始 fill1 结构的部分误差偏置。然而，SETA-HF-Search 并未全面超过 CSA aggressive。CSA aggressive 在全局 MAE 和 PSNR 上仍然更优，而 SETA-HF-Search 在 SSIM 和部分 benchmark 上表现出一定竞争力。因此，本文不将 SETA-HF-Search 描述为单路最优近似加法器，而是将其作为结构清晰、可综合、与 AW>=8 搜索模型一致的 SETA 优化 lane，并通过后续 ATMR 投票和 CSR 动态选择机制提升整体稳定性。本节结果来自 host-side image benchmark evaluation，而非 RTL 应用级逐 workload 实测。”"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare CSA aggressive, SETA-Base, and SETA-HF-Search.")
    parser.add_argument("--synthetic-sizes", default="16,32,64")
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    args = parser.parse_args()

    synthetic_sizes = tuple(int(item) for item in args.synthetic_sizes.split(",") if item)
    dataset_max_dim = None if args.dataset_max_dim == 0 else args.dataset_max_dim

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    all_image_cases = iqe.build_image_cases(synthetic_sizes, ROOT_DIR / "datasets", dataset_max_dim)
    image_cases = [image_case for image_case in all_image_cases if image_case.source.startswith("synthetic_")]
    reference_mode = iqe.MODE_BY_NAME["exact"]
    reference_cache: dict[tuple[str, str], list[list[int]]] = {}
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference_cache[(benchmark.name, image_case.name)] = iqe.run_benchmark(image_case.pixels, benchmark, reference_mode)

    rows_by_config: dict[str, list[CaseRow]] = {}
    for config_name, config_label, mode in CONFIGS:
        rows_by_config[config_name] = evaluate_mode(config_name, config_label, mode, image_cases, reference_cache)

    search_reference_rows = evaluate_search_reference(image_cases, reference_cache)
    ensure_search_alignment(rows_by_config["seta_hf_search"], search_reference_rows)

    global_summary_by_config = {
        config_name: aggregate_global(rows_by_config[config_name])
        for config_name, _, _ in CONFIGS
    }
    benchmark_summary_by_config = {
        config_name: aggregate_benchmark(rows_by_config[config_name])
        for config_name, _, _ in CONFIGS
    }

    csa_rows = rows_by_config["csa_aggressive"]
    csa_bench = benchmark_summary_by_config["csa_aggressive"]
    total_cases = len(csa_rows)
    total_benchmarks = len(iqe.BENCHMARKS)

    win_summary_by_config: dict[str, dict[str, int]] = {}
    for config_name, _, _ in CONFIGS:
        if config_name == "csa_aggressive":
            win_summary_by_config[config_name] = {
                "case_wins_vs_csa": 0,
                "benchmark_wins_vs_csa": 0,
            }
        else:
            win_summary_by_config[config_name] = compare_against_csa(
                rows_by_config[config_name],
                csa_rows,
                benchmark_summary_by_config[config_name],
                csa_bench,
            )

    write_detail_csv(rows_by_config)
    write_summary_csv(global_summary_by_config, win_summary_by_config)
    write_benchmark_summary_csv(benchmark_summary_by_config)

    render_global_metric_chart(FIGURE_MAE, "avg_mae", "MAE", "全局 MAE 对比", global_summary_by_config)
    render_global_metric_chart(FIGURE_PSNR, "avg_psnr", "PSNR (dB)", "全局 PSNR 对比", global_summary_by_config)
    render_global_metric_chart(FIGURE_SSIM, "avg_ssim", "SSIM", "全局 SSIM 对比", global_summary_by_config)
    render_global_metric_chart(FIGURE_MAXAE, "avg_maxae", "MaxAE", "全局 MaxAE 对比", global_summary_by_config)
    render_benchmark_mae_chart(FIGURE_BENCHMARK_MAE, benchmark_summary_by_config, "avg_mae", "benchmark 级 MAE 对比", "MAE")
    render_benchmark_mae_chart(FIGURE_BENCHMARK_PSNR, benchmark_summary_by_config, "avg_psnr", "benchmark 级 PSNR 对比", "PSNR (dB)")
    render_radar_chart(FIGURE_RADAR, global_summary_by_config, win_summary_by_config)
    render_metric_heatmap(FIGURE_HEATMAP, global_summary_by_config, win_summary_by_config)
    REPORT_PATH.write_text(
        build_report(
            global_summary_by_config,
            benchmark_summary_by_config,
            win_summary_by_config,
            total_cases,
            total_benchmarks,
        ),
        encoding="utf-8",
    )

    print(f"Wrote {DETAIL_CSV}")
    print(f"Wrote {SUMMARY_CSV}")
    print(f"Wrote {BENCHMARK_SUMMARY_CSV}")
    print(f"Wrote {FIGURE_MAE}")
    print(f"Wrote {FIGURE_PSNR}")
    print(f"Wrote {FIGURE_SSIM}")
    print(f"Wrote {FIGURE_MAXAE}")
    print(f"Wrote {FIGURE_BENCHMARK_MAE}")
    print(f"Wrote {FIGURE_BENCHMARK_PSNR}")
    print(f"Wrote {FIGURE_RADAR}")
    print(f"Wrote {FIGURE_HEATMAP}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Using synthetic-only benchmark-image cases: {len(image_cases)}")
    print("SETA-HF-Search matches the AW>=8 search reference exactly.")
    for config_name, config_label, _ in CONFIGS:
        summary = global_summary_by_config[config_name]
        wins = win_summary_by_config[config_name]
        print(
            f"{config_label}: "
            f"MAE={summary['avg_mae']:.3f}, PSNR={summary['avg_psnr']:.2f}, "
            f"SSIM={summary['avg_ssim']:.4f}, MaxAE={summary['avg_maxae']:.2f}, "
            f"case_wins_vs_csa={wins['case_wins_vs_csa']}/{total_cases}, "
            f"benchmark_wins_vs_csa={wins['benchmark_wins_vs_csa']}/{total_benchmarks}"
        )


if __name__ == "__main__":
    main()
