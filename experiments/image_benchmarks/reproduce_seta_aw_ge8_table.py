#!/usr/bin/env python3
"""Reproduce the AW>=8 comparison table for CSA, original SETA, and AW8_T7_half_fill."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import experiments.image_benchmarks.image_workload_quality_eval as iqe
import experiments.image_benchmarks.optimize_seta_variants_aw_ge8 as opt


RESULTS_DIR = ROOT_DIR / "experiments" / "image_benchmarks" / "results" / "seta_aw_ge8"


@dataclass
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


def evaluate_half_fill_variant(
    config_name: str,
    config_label: str,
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


def evaluate_half_fill_rtl_mode(
    config_name: str,
    config_label: str,
    image_cases: list[iqe.ImageCase],
    reference_cache: dict[tuple[str, str], list[list[int]]],
) -> list[CaseRow]:
    return evaluate_iqe_mode(
        config_name,
        config_label,
        iqe.MODE_BY_NAME["single_seta_aw8_t7_half_fill"],
        image_cases,
        reference_cache,
    )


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
) -> dict[str, object]:
    csa_case_map = {(row.benchmark, row.image_name): row for row in csa_rows}
    win_cases_by_mae = sum(
        1 for row in candidate_rows if row.mae <= csa_case_map[(row.benchmark, row.image_name)].mae
    )
    benchmark_win_count = sum(
        1
        for benchmark in candidate_bench
        if float(candidate_bench[benchmark]["avg_mae"]) <= float(csa_bench[benchmark]["avg_mae"])
    )
    return {
        "win_cases_by_mae": win_cases_by_mae,
        "total_cases": len(candidate_rows),
        "benchmark_win_count": benchmark_win_count,
        "total_benchmarks": len(candidate_bench),
    }


def write_markdown_report(
    payload: dict[str, object],
    csa_bench: dict[str, dict[str, float | str]],
    seta_bench: dict[str, dict[str, float | str]],
    half_bench: dict[str, dict[str, float | str]],
    md_path: Path,
    selected_label: str,
) -> None:
    configs = payload["configs"]
    lines: list[str] = []
    lines.append(f"# {selected_label} 对比复现结果")
    lines.append("")
    lines.append("## 全局对比")
    lines.append("")
    lines.append("| 方案 | AW | Fill | Low mode | Comp | MAE | PSNR (dB) | SSIM | MaxAE | MAE win cases | Benchmark wins |")
    lines.append("| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    lines.append(
        f"| CSA aggressive | - | - | - | - | {configs['csa_aggressive']['global']['avg_mae']:.3f} | "
        f"{configs['csa_aggressive']['global']['avg_psnr']:.2f} | {configs['csa_aggressive']['global']['avg_ssim']:.4f} | "
        f"{configs['csa_aggressive']['global']['avg_maxae']:.2f} | - | - |"
    )
    lines.append(
        f"| Original SETA | 8 | fill1 | all_or | 0 | {configs['original_seta']['global']['avg_mae']:.3f} | "
        f"{configs['original_seta']['global']['avg_psnr']:.2f} | {configs['original_seta']['global']['avg_ssim']:.4f} | "
        f"{configs['original_seta']['global']['avg_maxae']:.2f} | - | - |"
    )
    lines.append(
        f"| {selected_label} | 8 | half_fill | all_or | 0 | {configs['seta_half_fill']['global']['avg_mae']:.3f} | "
        f"{configs['seta_half_fill']['global']['avg_psnr']:.2f} | {configs['seta_half_fill']['global']['avg_ssim']:.4f} | "
        f"{configs['seta_half_fill']['global']['avg_maxae']:.2f} | {configs['seta_half_fill']['comparison_vs_csa']['win_cases_by_mae']} / {configs['seta_half_fill']['comparison_vs_csa']['total_cases']} | "
        f"{configs['seta_half_fill']['comparison_vs_csa']['benchmark_win_count']} / {configs['seta_half_fill']['comparison_vs_csa']['total_benchmarks']} |"
    )
    lines.append("")
    lines.append("## Benchmark 级对比")
    lines.append("")
    lines.append("| Benchmark | Selected MAE | CSA MAE | Original SETA MAE | 结论 |")
    lines.append("| --- | ---: | ---: | ---: | --- |")
    for benchmark in iqe.BENCHMARKS:
        selected_mae = float(half_bench[benchmark.name]["avg_mae"])
        csa_mae = float(csa_bench[benchmark.name]["avg_mae"])
        seta_mae = float(seta_bench[benchmark.name]["avg_mae"])
        verdict = "优于 CSA" if selected_mae <= csa_mae else "劣于 CSA"
        lines.append(
            f"| {benchmark.label} | {selected_mae:.3f} | {csa_mae:.3f} | {seta_mae:.3f} | {verdict} |"
        )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reproduce the AW>=8 CSA/SETA/half-fill comparison table.")
    parser.add_argument("--synthetic-sizes", default="16,32,64")
    parser.add_argument("--dataset-max-dim", type=int, default=64)
    parser.add_argument(
        "--half-fill-source",
        choices=("search", "rtl"),
        default="search",
        help="Use the AW>=8 search-model half_fill or the fixed RTL-aligned seta_adder_aw8_t7_half_fill model.",
    )
    args = parser.parse_args()

    synthetic_sizes = tuple(int(item) for item in args.synthetic_sizes.split(",") if item)
    dataset_max_dim = None if args.dataset_max_dim == 0 else args.dataset_max_dim

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    image_cases = iqe.build_image_cases(synthetic_sizes, ROOT_DIR / "datasets", dataset_max_dim)
    reference_mode = iqe.MODE_BY_NAME["exact"]
    reference_cache: dict[tuple[str, str], list[list[int]]] = {}
    for benchmark in iqe.BENCHMARKS:
        for image_case in image_cases:
            reference_cache[(benchmark.name, image_case.name)] = iqe.run_benchmark(image_case.pixels, benchmark, reference_mode)

    csa_rows = evaluate_iqe_mode(
        "csa_aggressive",
        "CSA Aggressive",
        iqe.MODE_BY_NAME["csa_aggressive"],
        image_cases,
        reference_cache,
    )
    seta_rows = evaluate_iqe_mode(
        "original_seta",
        "Original SETA",
        iqe.MODE_BY_NAME["single_seta"],
        image_cases,
        reference_cache,
    )
    if args.half_fill_source == "search":
        half_rows = evaluate_half_fill_variant(
            "seta_half_fill",
            "SETA AW8 T7 Half-Fill (AW>=8 search model)",
            image_cases,
            reference_cache,
        )
        json_path = RESULTS_DIR / "reproduced_aw_ge8_table.json"
        md_path = RESULTS_DIR / "reproduced_aw_ge8_table.md"
        selected_label = "Selected AW>=8 SETA"
    else:
        half_rows = evaluate_half_fill_rtl_mode(
            "seta_half_fill",
            "seta_adder_aw8_t7_half_fill (RTL-aligned)",
            image_cases,
            reference_cache,
        )
        json_path = RESULTS_DIR / "reproduced_aw8_t7_half_fill_rtl_table.json"
        md_path = RESULTS_DIR / "reproduced_aw8_t7_half_fill_rtl_table.md"
        selected_label = "seta_adder_aw8_t7_half_fill"

    csa_global = aggregate_global(csa_rows)
    seta_global = aggregate_global(seta_rows)
    half_global = aggregate_global(half_rows)

    csa_bench = aggregate_benchmark(csa_rows)
    seta_bench = aggregate_benchmark(seta_rows)
    half_bench = aggregate_benchmark(half_rows)

    half_vs_csa = compare_against_csa(half_rows, csa_rows, half_bench, csa_bench)

    payload = {
        "image_count": len(image_cases),
        "benchmark_count": len(iqe.BENCHMARKS),
        "total_cases": len(image_cases) * len(iqe.BENCHMARKS),
        "images": [image_case.name for image_case in image_cases],
        "benchmarks": [benchmark.name for benchmark in iqe.BENCHMARKS],
        "configs": {
            "csa_aggressive": {
                "aw": None,
                "fill": None,
                "low_mode": None,
                "compensation": None,
                "global": csa_global,
                "benchmark_summary": csa_bench,
            },
            "original_seta": {
                "aw": 8,
                "fill": "fill1",
                "low_mode": "all_or",
                "compensation": 0,
                "global": seta_global,
                "benchmark_summary": seta_bench,
            },
            "seta_half_fill": {
                "aw": 8,
                "fill": "half_fill",
                "low_mode": "all_or",
                "compensation": 0,
                "global": half_global,
                "benchmark_summary": half_bench,
                "comparison_vs_csa": half_vs_csa,
            },
        },
    }

    payload["half_fill_source"] = args.half_fill_source
    JSON_PATH = json_path
    MD_PATH = md_path
    JSON_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_markdown_report(payload, csa_bench, seta_bench, half_bench, MD_PATH, selected_label)

    print("Reproduced AW>=8 comparison table.")
    print(f"JSON: {JSON_PATH}")
    print(f"Markdown: {MD_PATH}")
    print(
        "CSA aggressive: "
        f"MAE={csa_global['avg_mae']:.3f}, PSNR={csa_global['avg_psnr']:.2f}, SSIM={csa_global['avg_ssim']:.4f}, MaxAE={csa_global['avg_maxae']:.2f}"
    )
    print(
        "Original SETA: "
        f"MAE={seta_global['avg_mae']:.3f}, PSNR={seta_global['avg_psnr']:.2f}, SSIM={seta_global['avg_ssim']:.4f}, MaxAE={seta_global['avg_maxae']:.2f}"
    )
    print(
        "AW8_T7_half_fill: "
        f"MAE={half_global['avg_mae']:.3f}, PSNR={half_global['avg_psnr']:.2f}, SSIM={half_global['avg_ssim']:.4f}, MaxAE={half_global['avg_maxae']:.2f}, "
        f"MAE wins={half_vs_csa['win_cases_by_mae']}/{half_vs_csa['total_cases']}, Benchmark wins={half_vs_csa['benchmark_win_count']}/{half_vs_csa['total_benchmarks']}"
    )


if __name__ == "__main__":
    main()
