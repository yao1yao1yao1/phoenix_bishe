#!/usr/bin/env python3

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import evaluate_seta_comparison as seta_eval
import generate_test_visualizations as base_viz


ROOT_DIR = Path(__file__).resolve().parent
LEGACY_SETA_SUMMARY = ROOT_DIR / "test_logs" / "20260418_005154" / "summary.txt"
REVISED_SETA_SUMMARY = ROOT_DIR / "test_logs" / "20260418_seta_i7" / "summary.txt"
EXACT_SUMMARY = ROOT_DIR / "test_logs" / "20260418_005040" / "summary.txt"
OUTPUT_DIR = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta"
OUTPUT_JSON = OUTPUT_DIR / "seta_revision_data.json"

LEGACY_COLOR = "#d97706"
REVISED_COLOR = "#0f766e"
EXACT_COLOR = "#155e75"


@dataclass(frozen=True)
class StructuralStats:
    approx_width: int
    trigger_bit: int
    total_fill_sources: int
    max_fill_sources: int
    fill_or2_equivalent: int
    fill_logic_levels_est: int


@dataclass(frozen=True)
class ExhaustiveErrorStats:
    mae: float
    max_abs_error: int
    changed_percent: float
    exact_match_percent: float
    within_1_percent: float
    mean_signed_error: float


@dataclass(frozen=True)
class RevisionDelta:
    revised_better_pairs: int
    revised_worse_pairs: int
    unchanged_pairs: int
    total_abs_error_delta: int


def legacy_structural_stats(approx_width: int = 8) -> StructuralStats:
    total_fill_sources = sum(approx_width - 1 - bit_index for bit_index in range(approx_width))
    fill_or2_equivalent = sum(max(0, approx_width - 2 - bit_index) for bit_index in range(approx_width))
    max_fill_sources = approx_width - 1
    fill_logic_levels_est = math.ceil(math.log2(max_fill_sources)) if max_fill_sources > 1 else max_fill_sources
    return StructuralStats(
        approx_width=approx_width,
        trigger_bit=approx_width - 1,
        total_fill_sources=total_fill_sources,
        max_fill_sources=max_fill_sources,
        fill_or2_equivalent=fill_or2_equivalent,
        fill_logic_levels_est=fill_logic_levels_est,
    )


def revised_structural_stats(approx_width: int = 8, trigger_bit: int = 7) -> StructuralStats:
    total_fill_sources = trigger_bit
    max_fill_sources = 1 if trigger_bit > 0 else 0
    fill_or2_equivalent = 0
    fill_logic_levels_est = 1 if trigger_bit > 0 else 0
    return StructuralStats(
        approx_width=approx_width,
        trigger_bit=trigger_bit,
        total_fill_sources=total_fill_sources,
        max_fill_sources=max_fill_sources,
        fill_or2_equivalent=fill_or2_equivalent,
        fill_logic_levels_est=fill_logic_levels_est,
    )


def compute_exhaustive_error_stats(adder_fn) -> ExhaustiveErrorStats:
    total_abs_error = 0
    max_abs_error = 0
    changed_pairs = 0
    exact_pairs = 0
    within_1_pairs = 0
    total_signed_error = 0
    total_pairs = 256 * 256

    for a in range(256):
        for b in range(256):
            exact = a + b
            candidate = adder_fn(a, b, width=16, approx_width=8)
            error = candidate - exact
            abs_error = abs(error)
            total_abs_error += abs_error
            total_signed_error += error
            max_abs_error = max(max_abs_error, abs_error)
            if abs_error == 0:
                exact_pairs += 1
            else:
                changed_pairs += 1
            if abs_error <= 1:
                within_1_pairs += 1

    return ExhaustiveErrorStats(
        mae=total_abs_error / total_pairs,
        max_abs_error=max_abs_error,
        changed_percent=changed_pairs * 100.0 / total_pairs,
        exact_match_percent=exact_pairs * 100.0 / total_pairs,
        within_1_percent=within_1_pairs * 100.0 / total_pairs,
        mean_signed_error=total_signed_error / total_pairs,
    )


def compute_revision_delta() -> RevisionDelta:
    revised_better_pairs = 0
    revised_worse_pairs = 0
    unchanged_pairs = 0
    total_abs_error_delta = 0

    for a in range(256):
        for b in range(256):
            exact = a + b
            legacy = seta_eval.legacy_seta_add(a, b, width=16, approx_width=8)
            revised = seta_eval.seta_add(a, b, width=16, approx_width=8)
            legacy_abs_error = abs(legacy - exact)
            revised_abs_error = abs(revised - exact)

            if revised_abs_error < legacy_abs_error:
                revised_better_pairs += 1
                total_abs_error_delta += legacy_abs_error - revised_abs_error
            elif revised_abs_error > legacy_abs_error:
                revised_worse_pairs += 1
                total_abs_error_delta -= revised_abs_error - legacy_abs_error
            else:
                unchanged_pairs += 1

    return RevisionDelta(
        revised_better_pairs=revised_better_pairs,
        revised_worse_pairs=revised_worse_pairs,
        unchanged_pairs=unchanged_pairs,
        total_abs_error_delta=total_abs_error_delta,
    )


def draw_small_row(canvas: base_viz.SvgCanvas, x: float, y: float, label: str, value: str, color: str = "#0f172a") -> None:
    canvas.text(x, y, label, size=12, fill="#64748b")
    canvas.text(x + 220, y, value, size=12, fill=color, weight="700", anchor="end")


def draw_structural_card(
    canvas: base_viz.SvgCanvas,
    x: float,
    y: float,
    width: float,
    title: str,
    subtitle: str,
    stats: StructuralStats,
    accent: str,
) -> None:
    canvas.rect(x, y, width, 252, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 18, y + 30, title, size=22, weight="700")
    canvas.text(x + 18, y + 54, subtitle, size=12, fill="#64748b")
    canvas.rect(x + 18, y + 72, 126, 28, fill=accent, rx=10)
    canvas.text(x + 81, y + 91, f"i = {stats.trigger_bit}", size=12, fill="#ffffff", weight="700", anchor="middle")

    draw_small_row(canvas, x + 18, y + 130, "Approx width", str(stats.approx_width), accent)
    draw_small_row(canvas, x + 18, y + 158, "Total fill sources", str(stats.total_fill_sources), accent)
    draw_small_row(canvas, x + 18, y + 186, "Worst fill sources", str(stats.max_fill_sources), accent)
    draw_small_row(canvas, x + 18, y + 214, "OR2 eq. for fill", str(stats.fill_or2_equivalent), accent)
    draw_small_row(canvas, x + 18, y + 242, "Logic depth est.", str(stats.fill_logic_levels_est), accent)


def draw_dual_metric_panel(
    canvas: base_viz.SvgCanvas,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    legacy_value: float,
    revised_value: float,
    higher_is_better: bool,
) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=16)
    canvas.text(x + 16, y + 26, title, size=16, weight="700")
    canvas.text(x + width - 16, y + 26, "higher better" if higher_is_better else "lower better", size=10, fill="#64748b", anchor="end")

    plot_x = x + 16
    plot_y = y + 42
    plot_w = width - 32
    plot_h = height - 64
    max_value = max(1.0, legacy_value, revised_value) * 1.15

    for step in range(4):
        tick_value = max_value * step / 3
        line_y = plot_y + plot_h - (tick_value / max_value) * plot_h
        canvas.line(plot_x, line_y, plot_x + plot_w, line_y, stroke="#e2e8f0")

    bar_w = 50
    for index, (label, value, color) in enumerate((("Legacy", legacy_value, LEGACY_COLOR), ("Revised", revised_value, REVISED_COLOR))):
        bx = plot_x + 42 + index * 114
        bar_h = (value / max_value) * plot_h
        canvas.rect(bx, plot_y + plot_h - bar_h, bar_w, bar_h, fill=color, rx=8)
        canvas.text(bx + bar_w / 2, plot_y + plot_h + 16, label, size=10, fill="#475569", anchor="middle")
        canvas.text(bx + bar_w / 2, plot_y + plot_h - bar_h - 8, base_viz.format_value(value), size=10, fill="#0f172a", weight="700", anchor="middle")


def generate_logic_compare_svg(
    exact_summary: base_viz.RunSummary,
    legacy_summary: base_viz.RunSummary,
    revised_summary: base_viz.RunSummary,
    output_path: Path,
) -> None:
    legacy_stats = legacy_structural_stats()
    revised_stats = revised_structural_stats()

    legacy_bubble = legacy_summary.cases["sample/bubble_sort"]
    revised_bubble = revised_summary.cases["sample/bubble_sort"]
    exact_bubble = exact_summary.cases["sample/bubble_sort"]

    canvas = base_viz.SvgCanvas(1220, 760)
    canvas.text(36, 42, "SETA Revision: Paper-Style Trigger Logic", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Before vs after: the revised Phoenix SETA keeps platform stability while simplifying the lower-fill decision network to the paper-style i = 7 trigger.",
        size=15,
        fill="#475569",
    )

    draw_structural_card(
        canvas,
        36,
        118,
        556,
        "Legacy SETA",
        "Previous repository implementation: OR-reduction over all higher pair_detect bits.",
        legacy_stats,
        LEGACY_COLOR,
    )
    draw_structural_card(
        canvas,
        628,
        118,
        556,
        "Revised SETA",
        "Current implementation: single trigger bit i = 7, matching the paper's simplified lower-part idea.",
        revised_stats,
        REVISED_COLOR,
    )

    canvas.rect(36, 402, 1148, 136, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(56, 432, "Measured Program Stability", size=20, weight="700")
    draw_small_row(canvas, 56, 468, "Exact bubble_sort", f"PASS @ {exact_bubble.cycles} cycles", EXACT_COLOR)
    draw_small_row(canvas, 56, 496, "Legacy SETA bubble_sort", f"PASS @ {legacy_bubble.cycles} cycles", LEGACY_COLOR)
    draw_small_row(canvas, 56, 524, "Revised SETA bubble_sort", f"PASS @ {revised_bubble.cycles} cycles", REVISED_COLOR)

    draw_small_row(canvas, 650, 468, "Legacy SETA summary", f"{legacy_summary.passed} PASS / {legacy_summary.failed} FAIL", LEGACY_COLOR)
    draw_small_row(canvas, 650, 496, "Revised SETA summary", f"{revised_summary.passed} PASS / {revised_summary.failed} FAIL", REVISED_COLOR)
    draw_small_row(canvas, 650, 524, "Skipped tests", str(revised_summary.skipped), "#64748b")

    canvas.rect(36, 570, 1148, 130, fill="#ecfeff", stroke="#0891b2", stroke_width=1.2, rx=16)
    canvas.text(56, 600, "What improved", size=20, weight="700", fill="#164e63")
    canvas.text(56, 630, "1. The lower-fill network is now constant-trigger and structurally closer to the paper SETA architecture.", size=12, fill="#164e63")
    canvas.text(56, 654, "2. Estimated fill-generation complexity drops from 21 OR2-equivalent reductions to 0 explicit reduction OR gates.", size=12, fill="#164e63")
    canvas.text(56, 678, "3. The platform-level result is preserved: 7 sample/user passes and the same 37,818-cycle bubble_sort completion as exact.", size=12, fill="#164e63")
    canvas.save(output_path)


def generate_error_compare_svg(output_path: Path) -> dict:
    _, _, comparison_results = seta_eval.evaluate_profiles()
    metrics_by_name = {result.profile.name: result for result in comparison_results}

    legacy_blur = metrics_by_name["seta_legacy"]
    revised_blur = metrics_by_name["seta"]
    legacy_exhaustive = compute_exhaustive_error_stats(seta_eval.legacy_seta_add)
    revised_exhaustive = compute_exhaustive_error_stats(seta_eval.seta_add)
    revision_delta = compute_revision_delta()

    canvas = base_viz.SvgCanvas(1280, 860)
    canvas.text(36, 42, "SETA Revision: Error Impact Before vs After", size=30, weight="700")
    canvas.text(
        36,
        72,
        "The revised logic aligns better with the paper structure, but the current Phoenix error picture is mixed rather than uniformly improved.",
        size=15,
        fill="#475569",
    )

    canvas.rect(36, 118, 590, 282, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(56, 148, "Current Blur Workload", size=20, weight="700")
    canvas.text(56, 176, "Host-side 16 x 16 blur evaluator", size=12, fill="#64748b")

    draw_dual_metric_panel(canvas, 56, 206, 252, 148, "MAE", legacy_blur.metrics.mae_x1000 / 1000.0, revised_blur.metrics.mae_x1000 / 1000.0, False)
    draw_dual_metric_panel(canvas, 328, 206, 252, 148, "Within 1 LSB (%)", legacy_blur.metrics.pixels_within_1 * 100.0 / 196.0, revised_blur.metrics.pixels_within_1 * 100.0 / 196.0, True)

    canvas.rect(56, 366, 524, 18, fill="#f8fafc", stroke="#e2e8f0", stroke_width=1, rx=8)
    canvas.text(70, 379, "Observation: this blur workload is effectively insensitive to the SETA revision; legacy and revised metrics are identical here.", size=11, fill="#475569")

    canvas.rect(654, 118, 590, 282, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(674, 148, "Exhaustive 8-Bit Addition", size=20, weight="700")
    canvas.text(674, 176, "All 65,536 input pairs, exact reference = a + b", size=12, fill="#64748b")

    draw_dual_metric_panel(canvas, 674, 206, 170, 148, "MAE", legacy_exhaustive.mae, revised_exhaustive.mae, False)
    draw_dual_metric_panel(canvas, 864, 206, 170, 148, "Within 1 LSB (%)", legacy_exhaustive.within_1_percent, revised_exhaustive.within_1_percent, True)
    draw_dual_metric_panel(canvas, 1054, 206, 170, 148, "|Mean Bias|", abs(legacy_exhaustive.mean_signed_error), abs(revised_exhaustive.mean_signed_error), False)

    canvas.rect(674, 366, 550, 18, fill="#f8fafc", stroke="#e2e8f0", stroke_width=1, rx=8)
    canvas.text(
        688,
        379,
        f"Pairwise result: revised is better on {revision_delta.revised_better_pairs} pairs, worse on {revision_delta.revised_worse_pairs}, unchanged on {revision_delta.unchanged_pairs}.",
        size=11,
        fill="#475569",
    )

    canvas.rect(36, 434, 1208, 176, fill="#fff7ed", stroke="#ea580c", stroke_width=1.2, rx=16)
    canvas.text(56, 464, "Interpretation", size=20, weight="700", fill="#9a3412")
    canvas.text(56, 494, "1. Structural / hardware-side progress is real: the revised RTL now matches the paper-style single-trigger decision pattern.", size=12, fill="#9a3412")
    canvas.text(56, 518, "2. Program-level robustness is preserved: sample/user regression still passes 7 / 7 and bubble_sort still completes.", size=12, fill="#9a3412")
    canvas.text(56, 542, "3. Error-side progress is not yet universal: the current blur workload does not improve, and exhaustive 8-bit MAE becomes worse even though mean bias gets smaller.", size=12, fill="#9a3412")
    canvas.text(56, 566, "4. So the next optimization target is clear: keep the simpler i = 7 trigger structure, but retune the error behavior before claiming image-quality gains.", size=12, fill="#9a3412")

    canvas.rect(36, 640, 1208, 160, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(56, 670, "Key Numbers", size=20, weight="700")
    draw_small_row(canvas, 56, 706, "Legacy exhaustive MAE", f"{legacy_exhaustive.mae:.3f}", LEGACY_COLOR)
    draw_small_row(canvas, 56, 734, "Revised exhaustive MAE", f"{revised_exhaustive.mae:.3f}", REVISED_COLOR)
    draw_small_row(canvas, 56, 762, "Legacy |mean bias|", f"{abs(legacy_exhaustive.mean_signed_error):.3f}", LEGACY_COLOR)
    draw_small_row(canvas, 56, 790, "Revised |mean bias|", f"{abs(revised_exhaustive.mean_signed_error):.3f}", REVISED_COLOR)

    draw_small_row(canvas, 650, 706, "Legacy blur MAE", f"{legacy_blur.metrics.mae_x1000 / 1000.0:.3f}", LEGACY_COLOR)
    draw_small_row(canvas, 650, 734, "Revised blur MAE", f"{revised_blur.metrics.mae_x1000 / 1000.0:.3f}", REVISED_COLOR)
    draw_small_row(canvas, 650, 762, "Abs-error delta sum", str(revision_delta.total_abs_error_delta), "#0f172a")
    draw_small_row(canvas, 650, 790, "Revised worse-pair count", str(revision_delta.revised_worse_pairs), "#d94841")

    canvas.save(output_path)

    return {
        "legacy_blur": {
            "mae": legacy_blur.metrics.mae_x1000 / 1000.0,
            "within_1_percent": legacy_blur.metrics.pixels_within_1 * 100.0 / 196.0,
            "changed_percent": legacy_blur.metrics.changed_ratio_x100 / 100.0,
        },
        "revised_blur": {
            "mae": revised_blur.metrics.mae_x1000 / 1000.0,
            "within_1_percent": revised_blur.metrics.pixels_within_1 * 100.0 / 196.0,
            "changed_percent": revised_blur.metrics.changed_ratio_x100 / 100.0,
        },
        "legacy_exhaustive": asdict(legacy_exhaustive),
        "revised_exhaustive": asdict(revised_exhaustive),
        "revision_delta": asdict(revision_delta),
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    exact_summary = base_viz.parse_summary(EXACT_SUMMARY)
    legacy_summary = base_viz.parse_summary(LEGACY_SETA_SUMMARY)
    revised_summary = base_viz.parse_summary(REVISED_SETA_SUMMARY)

    generate_logic_compare_svg(exact_summary, legacy_summary, revised_summary, OUTPUT_DIR / "seta_revision_logic_compare.svg")
    error_payload = generate_error_compare_svg(OUTPUT_DIR / "seta_revision_error_compare.svg")

    payload = {
        "exact_summary": {
            "mode": exact_summary.mode,
            "csr_summary": exact_summary.csr_summary,
            "passed": exact_summary.passed,
            "failed": exact_summary.failed,
            "skipped": exact_summary.skipped,
        },
        "legacy_seta_summary": {
            "mode": legacy_summary.mode,
            "csr_summary": legacy_summary.csr_summary,
            "passed": legacy_summary.passed,
            "failed": legacy_summary.failed,
            "skipped": legacy_summary.skipped,
        },
        "revised_seta_summary": {
            "mode": revised_summary.mode,
            "csr_summary": revised_summary.csr_summary,
            "passed": revised_summary.passed,
            "failed": revised_summary.failed,
            "skipped": revised_summary.skipped,
        },
        "legacy_structural": asdict(legacy_structural_stats()),
        "revised_structural": asdict(revised_structural_stats()),
        "error_payload": error_payload,
    }
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Generated SETA revision visualizations in: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
