#!/usr/bin/env python3
"""Compare original SETA, keep-low half-fill RTL, and search-aligned half-fill SETA."""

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
SUMMARY_CSV = RESULTS_DIR / "seta_hf_search_compare_summary.csv"
DETAIL_CSV = RESULTS_DIR / "seta_hf_search_compare_detail.csv"
FIGURE_MAE = FIGURES_DIR / "seta_hf_search_compare_mae.png"
FIGURE_PSNR = FIGURES_DIR / "seta_hf_search_compare_psnr.png"
FIGURE_SSIM = FIGURES_DIR / "seta_hf_search_compare_ssim.png"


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
    ("seta_base", "SETA-Base", iqe.MODE_BY_NAME["single_seta"]),
    ("seta_hf_keep_low", "SETA-HF-KeepLow", iqe.MODE_BY_NAME["single_seta_aw8_t7_half_fill"]),
    ("seta_hf_search", "SETA-HF-Search", iqe.MODE_BY_NAME["single_seta_aw8_t7_half_fill_search"]),
]

CONFIG_COLORS = {
    "seta_base": "#0f766e",
    "seta_hf_keep_low": "#059669",
    "seta_hf_search": "#15803d",
}


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def safe_psnr(value: float) -> float:
    return 80.0 if not math.isfinite(value) else value


def evaluate_iqe_mode(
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


def write_detail_csv(
    rows_by_config: dict[str, list[CaseRow]],
    reference_rows: list[CaseRow],
) -> None:
    reference_map = {(row.benchmark, row.image_name): row for row in reference_rows}
    with DETAIL_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "config",
                "config_label",
                "benchmark",
                "benchmark_label",
                "image_name",
                "mae",
                "nmae",
                "mse",
                "psnr",
                "ssim",
                "maxae",
                "changed_ratio",
                "within1_ratio",
                "search_reference_mae",
                "search_reference_psnr",
                "search_reference_ssim",
                "search_reference_maxae",
                "delta_vs_search_mae",
                "delta_vs_search_psnr",
                "delta_vs_search_ssim",
                "delta_vs_search_maxae",
            ]
        )
        for config_name, rows in rows_by_config.items():
            for row in rows:
                reference = reference_map[(row.benchmark, row.image_name)]
                writer.writerow(
                    [
                        config_name,
                        row.config_label,
                        row.benchmark,
                        row.benchmark_label,
                        row.image_name,
                        f"{row.mae:.6f}",
                        f"{row.nmae:.6f}",
                        f"{row.mse:.6f}",
                        f"{safe_psnr(row.psnr):.6f}",
                        f"{row.ssim:.6f}",
                        row.maxae,
                        f"{row.changed_ratio:.6f}",
                        f"{row.within1_ratio:.6f}",
                        f"{reference.mae:.6f}",
                        f"{safe_psnr(reference.psnr):.6f}",
                        f"{reference.ssim:.6f}",
                        reference.maxae,
                        f"{row.mae - reference.mae:.6f}",
                        f"{safe_psnr(row.psnr) - safe_psnr(reference.psnr):.6f}",
                        f"{row.ssim - reference.ssim:.6f}",
                        row.maxae - reference.maxae,
                    ]
                )


def write_summary_csv(
    rows_by_config: dict[str, list[CaseRow]],
    reference_rows: list[CaseRow],
) -> None:
    reference_global = aggregate_global(reference_rows)
    reference_bench = aggregate_benchmark(reference_rows)

    with SUMMARY_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "scope",
                "config",
                "config_label",
                "benchmark",
                "benchmark_label",
                "avg_mae",
                "avg_nmae",
                "avg_mse",
                "avg_psnr",
                "avg_ssim",
                "avg_maxae",
                "avg_changed_ratio",
                "avg_within1_ratio",
                "search_reference_mae",
                "search_reference_psnr",
                "search_reference_ssim",
                "search_reference_maxae",
                "delta_vs_search_mae",
                "delta_vs_search_psnr",
                "delta_vs_search_ssim",
                "delta_vs_search_maxae",
            ]
        )

        for config_name, rows in rows_by_config.items():
            global_summary = aggregate_global(rows)
            writer.writerow(
                [
                    "global",
                    config_name,
                    rows[0].config_label,
                    "",
                    "",
                    f"{global_summary['avg_mae']:.6f}",
                    f"{global_summary['avg_nmae']:.6f}",
                    f"{global_summary['avg_mse']:.6f}",
                    f"{global_summary['avg_psnr']:.6f}",
                    f"{global_summary['avg_ssim']:.6f}",
                    f"{global_summary['avg_maxae']:.6f}",
                    f"{global_summary['avg_changed_ratio']:.6f}",
                    f"{global_summary['avg_within1_ratio']:.6f}",
                    f"{reference_global['avg_mae']:.6f}",
                    f"{reference_global['avg_psnr']:.6f}",
                    f"{reference_global['avg_ssim']:.6f}",
                    f"{reference_global['avg_maxae']:.6f}",
                    f"{global_summary['avg_mae'] - reference_global['avg_mae']:.6f}",
                    f"{global_summary['avg_psnr'] - reference_global['avg_psnr']:.6f}",
                    f"{global_summary['avg_ssim'] - reference_global['avg_ssim']:.6f}",
                    f"{global_summary['avg_maxae'] - reference_global['avg_maxae']:.6f}",
                ]
            )

            bench_summary = aggregate_benchmark(rows)
            for benchmark in iqe.BENCHMARKS:
                summary = bench_summary[benchmark.name]
                reference = reference_bench[benchmark.name]
                writer.writerow(
                    [
                        "benchmark",
                        config_name,
                        rows[0].config_label,
                        benchmark.name,
                        benchmark.label,
                        f"{float(summary['avg_mae']):.6f}",
                        f"{float(summary['avg_nmae']):.6f}",
                        f"{float(summary['avg_mse']):.6f}",
                        f"{float(summary['avg_psnr']):.6f}",
                        f"{float(summary['avg_ssim']):.6f}",
                        f"{float(summary['avg_maxae']):.6f}",
                        f"{float(summary['avg_changed_ratio']):.6f}",
                        f"{float(summary['avg_within1_ratio']):.6f}",
                        f"{float(reference['avg_mae']):.6f}",
                        f"{float(reference['avg_psnr']):.6f}",
                        f"{float(reference['avg_ssim']):.6f}",
                        f"{float(reference['avg_maxae']):.6f}",
                        f"{float(summary['avg_mae']) - float(reference['avg_mae']):.6f}",
                        f"{float(summary['avg_psnr']) - float(reference['avg_psnr']):.6f}",
                        f"{float(summary['avg_ssim']) - float(reference['avg_ssim']):.6f}",
                        f"{float(summary['avg_maxae']) - float(reference['avg_maxae']):.6f}",
                    ]
                )


def _draw_dashed_line(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], fill: str, width: int = 2) -> None:
    x0, y0, x1, y1 = xy
    dash = 10
    gap = 6
    x = x0
    while x < x1:
        draw.line((x, y0, min(x + dash, x1), y1), fill=fill, width=width)
        x += dash + gap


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


def render_metric_chart(
    output_path: Path,
    metric_key: str,
    metric_label: str,
    title: str,
    rows_by_config: dict[str, list[CaseRow]],
    reference_rows: list[CaseRow],
) -> None:
    global_values = {
        config_name: aggregate_global(rows)[metric_key]
        for config_name, rows in rows_by_config.items()
    }
    reference_value = aggregate_global(reference_rows)[metric_key]

    width = 1180
    height = 760
    chart_x0 = 110
    chart_y0 = 120
    chart_w = 940
    chart_h = 470
    baseline_y = chart_y0 + chart_h
    bar_w = 180
    gap = 80
    max_value = max([reference_value, *global_values.values()])
    y_max = max_value * 1.18 if max_value > 0 else 1.0

    image = Image.new("RGB", (width, height), "#f8fafc")
    draw = ImageDraw.Draw(image)
    font_title = ImageFont.load_default()
    font_body = ImageFont.load_default()

    _draw_box(draw, (48, 48, width - 48, height - 48), fill="#ffffff", outline="#cbd5e1", width=2, radius=18)
    draw.text((78, 74), title, fill="#0f172a", font=font_title)
    draw.text((78, 98), "Three SETA variants under the AW>=8 image-workload evaluation flow.", fill="#475569", font=font_body)

    draw.line((chart_x0, chart_y0, chart_x0, baseline_y), fill="#64748b", width=2)
    draw.line((chart_x0, baseline_y, chart_x0 + chart_w, baseline_y), fill="#64748b", width=2)

    for tick_index in range(6):
        tick_value = y_max * tick_index / 5
        y = baseline_y - int(chart_h * tick_value / y_max)
        draw.line((chart_x0 - 8, y, chart_x0 + chart_w, y), fill="#e2e8f0", width=1)
        draw.text((36, y - 7), f"{tick_value:.2f}", fill="#64748b", font=font_body)

    target_y = baseline_y - int(chart_h * reference_value / y_max)
    _draw_dashed_line(draw, (chart_x0, target_y, chart_x0 + chart_w, target_y), fill="#b91c1c", width=3)
    draw.text((chart_x0 + chart_w - 210, target_y - 20), f"Search ref: {reference_value:.3f}", fill="#b91c1c", font=font_body)

    config_items = list(rows_by_config.items())
    total_bar_width = len(config_items) * bar_w + (len(config_items) - 1) * gap
    start_x = chart_x0 + int((chart_w - total_bar_width) / 2)

    for index, (config_name, rows) in enumerate(config_items):
        value = global_values[config_name]
        x0 = start_x + index * (bar_w + gap)
        x1 = x0 + bar_w
        bar_h = int(chart_h * value / y_max)
        y0 = baseline_y - bar_h
        _draw_box(draw, (x0, y0, x1, baseline_y), fill=CONFIG_COLORS[config_name], outline="#0f172a", width=1, radius=18)
        draw.text((x0 + 16, y0 - 22), f"{value:.3f}", fill="#0f172a", font=font_body)
        draw.text((x0 + 6, baseline_y + 18), rows[0].config_label, fill="#0f172a", font=font_body)

    draw.text((78, 638), f"{metric_label} lower-is-better" if metric_key == "avg_mae" else f"{metric_label} higher-is-better", fill="#475569", font=font_body)
    image.save(output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare SETA-Base, SETA-HF-KeepLow, and SETA-HF-Search.")
    parser.add_argument("--synthetic-sizes", default="16,32,64")
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    args = parser.parse_args()

    synthetic_sizes = tuple(int(item) for item in args.synthetic_sizes.split(",") if item)
    dataset_max_dim = None if args.dataset_max_dim == 0 else args.dataset_max_dim

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    image_cases = iqe.build_image_cases(synthetic_sizes, ROOT_DIR / "datasets", dataset_max_dim)
    reference_mode = iqe.MODE_BY_NAME["exact"]
    reference_cache: dict[tuple[str, str], list[list[int]]] = {}
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference_cache[(benchmark.name, image_case.name)] = iqe.run_benchmark(image_case.pixels, benchmark, reference_mode)

    rows_by_config: dict[str, list[CaseRow]] = {}
    for config_name, config_label, mode in CONFIGS:
        rows_by_config[config_name] = evaluate_iqe_mode(config_name, config_label, mode, image_cases, reference_cache)

    reference_rows = evaluate_search_reference(image_cases, reference_cache)

    write_detail_csv(rows_by_config, reference_rows)
    write_summary_csv(rows_by_config, reference_rows)

    render_metric_chart(FIGURE_MAE, "avg_mae", "MAE", "SETA HF Search Compare: MAE", rows_by_config, reference_rows)
    render_metric_chart(FIGURE_PSNR, "avg_psnr", "PSNR (dB)", "SETA HF Search Compare: PSNR", rows_by_config, reference_rows)
    render_metric_chart(FIGURE_SSIM, "avg_ssim", "SSIM", "SETA HF Search Compare: SSIM", rows_by_config, reference_rows)

    reference_global = aggregate_global(reference_rows)
    print(f"Wrote {SUMMARY_CSV}")
    print(f"Wrote {DETAIL_CSV}")
    print(f"Wrote {FIGURE_MAE}")
    print(f"Wrote {FIGURE_PSNR}")
    print(f"Wrote {FIGURE_SSIM}")
    for config_name, rows in rows_by_config.items():
        summary = aggregate_global(rows)
        print(
            f"{rows[0].config_label}: "
            f"MAE={summary['avg_mae']:.3f}, PSNR={summary['avg_psnr']:.2f}, "
            f"SSIM={summary['avg_ssim']:.4f}, MaxAE={summary['avg_maxae']:.2f}"
        )
    print(
        "AW>=8 Search Reference: "
        f"MAE={reference_global['avg_mae']:.3f}, PSNR={reference_global['avg_psnr']:.2f}, "
        f"SSIM={reference_global['avg_ssim']:.4f}, MaxAE={reference_global['avg_maxae']:.2f}"
    )


if __name__ == "__main__":
    main()
