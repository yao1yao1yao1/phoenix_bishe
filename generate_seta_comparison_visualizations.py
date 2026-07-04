#!/usr/bin/env python3

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import evaluate_image_approx as baseline_eval
import evaluate_seta_comparison as seta_eval
import generate_test_visualizations as base_viz


ROOT_DIR = Path(__file__).resolve().parent
PREVIOUS_VIZ_DATA = ROOT_DIR / "Documents" / "bishe" / "visualizations" / "visualization_data.json"
CURRENT_EXACT_SUMMARY = ROOT_DIR / "test_logs" / "20260418_005040" / "summary.txt"
CURRENT_SETA_SUMMARY = ROOT_DIR / "test_logs" / "20260418_seta_i7" / "summary.txt"
CSA_FAIL_SUMMARY = ROOT_DIR / "test_logs" / "20260418_010258" / "summary.txt"
OUTPUT_DIR = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta"
DATA_JSON = OUTPUT_DIR / "seta_visualization_data.json"

SETA_COLOR = "#0f766e"
base_viz.PROFILE_COLORS["seta"] = SETA_COLOR


@dataclass
class CaseSnapshot:
    label: str
    status: str
    cycles: int | None
    cpu_usage: int | None
    timeout_seconds: int | None


def load_previous_visualization_data() -> dict:
    return json.loads(PREVIOUS_VIZ_DATA.read_text(encoding="utf-8"))


def parse_case_snapshot(log_path: str, label: str) -> CaseSnapshot:
    text = Path(log_path).read_text(encoding="utf-8", errors="ignore")
    cycles_match = re.search(r"EXECUTION FINISHED @\s*(\d+)", text)
    cpu_match = re.search(r"CPU USAGE:\s*(\d+)%", text)
    timeout_match = re.search(r"timed out after (\d+)s", text)

    if cycles_match:
        return CaseSnapshot(
            label=label,
            status="PASS",
            cycles=int(cycles_match.group(1)),
            cpu_usage=int(cpu_match.group(1)) if cpu_match else None,
            timeout_seconds=None,
        )

    return CaseSnapshot(
        label=label,
        status="FAIL",
        cycles=None,
        cpu_usage=None,
        timeout_seconds=int(timeout_match.group(1)) if timeout_match else None,
    )


def draw_small_metric_row(canvas: base_viz.SvgCanvas, x: float, y: float, label: str, value: str, value_color: str = "#0f172a") -> None:
    canvas.text(x, y, label, size=13, fill="#64748b")
    canvas.text(x + 220, y, value, size=13, fill=value_color, weight="700", anchor="end")


def draw_enablement_card(
    canvas: base_viz.SvgCanvas,
    x: float,
    y: float,
    width: float,
    title: str,
    subtitle: str,
    csr_summary: str,
    pass_count: int,
    fail_count: int,
    skip_count: int,
    alu_approx_active: bool,
) -> None:
    canvas.rect(x, y, width, 230, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=20)
    canvas.text(x + 20, y + 32, title, size=20, weight="700")
    canvas.text(x + 20, y + 56, subtitle, size=12, fill="#64748b")
    canvas.text(x + 20, y + 82, f"CSR: {csr_summary}", size=13, fill="#475569")

    badge_fill = "#0f766e" if alu_approx_active else "#475569"
    badge_text = "ALU Approx = ON" if alu_approx_active else "ALU Approx = OFF"
    canvas.rect(x + 20, y + 98, 150, 30, fill=badge_fill, rx=12)
    canvas.text(x + 95, y + 118, badge_text, size=12, fill="#ffffff", weight="700", anchor="middle")

    metric_y = y + 154
    metric_w = (width - 56) / 3
    for index, (label, value) in enumerate((("PASS", pass_count), ("FAIL", fail_count), ("SKIP", skip_count))):
        item_x = x + 14 + index * (metric_w + 14)
        color = base_viz.STATUS_COLORS[label]
        canvas.rect(item_x, metric_y, metric_w, 58, fill="#f8fafc", stroke=color, stroke_width=1.2, rx=14)
        canvas.text(item_x + 14, metric_y + 24, label, size=13, fill=color, weight="700")
        canvas.text(item_x + metric_w - 14, metric_y + 40, str(value), size=24, fill="#0f172a", weight="700", anchor="end")


def generate_regression_enablement_svg(
    previous_data: dict,
    current_exact: base_viz.RunSummary,
    current_seta: base_viz.RunSummary,
    output_path: Path,
) -> None:
    canvas = base_viz.SvgCanvas(1200, 460)
    canvas.text(36, 42, "SETA Enablement vs Previous Regression Visuals", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Compared with the previous safe approx profile, SETA keeps the same retained pass count while alucsr is actively approximating.",
        size=15,
        fill="#475569",
    )

    draw_enablement_card(
        canvas,
        36,
        110,
        352,
        "Previous Safe Approx",
        "from the earlier visualization baseline",
        previous_data["approx_run"]["csr_summary"],
        previous_data["approx_run"]["passed"],
        previous_data["approx_run"]["failed"],
        previous_data["approx_run"]["skipped"],
        False,
    )
    draw_enablement_card(
        canvas,
        424,
        110,
        352,
        "Current Exact",
        "fresh rerun after SETA integration",
        current_exact.csr_summary,
        current_exact.passed,
        current_exact.failed,
        current_exact.skipped,
        False,
    )
    draw_enablement_card(
        canvas,
        812,
        110,
        352,
        "Current SETA",
        "fresh rerun with alucsr = 0x3",
        current_seta.csr_summary,
        current_seta.passed,
        current_seta.failed,
        current_seta.skipped,
        True,
    )

    canvas.rect(36, 370, 1128, 52, fill="#ecfeff", stroke="#0891b2", stroke_width=1.2, rx=16)
    canvas.text(
        56,
        402,
        "Key advantage: before this integration, the visualized safe approx path avoided ALU approximation (alucsr = 0). After adding SETA, ALU approximation can be enabled (alucsr = 0x3) without losing the retained 7-test pass count.",
        size=13,
        fill="#0f172a",
    )
    canvas.save(output_path)


def generate_bubble_sort_focus_svg(
    exact_snapshot: CaseSnapshot,
    seta_snapshot: CaseSnapshot,
    csa_snapshot: CaseSnapshot,
    output_path: Path,
) -> None:
    canvas = base_viz.SvgCanvas(1120, 520)
    canvas.text(36, 42, "Representative Program Stability: bubble_sort", size=30, weight="700")
    canvas.text(
        36,
        72,
        "A single representative program shows why SETA is a more usable active ALU-approximation candidate than the older aggressive CSA profile.",
        size=15,
        fill="#475569",
    )

    cards = [
        ("Exact", "#155e75", exact_snapshot, "alucsr = 0"),
        ("SETA", SETA_COLOR, seta_snapshot, "alucsr = 0x3"),
        ("CSA Aggressive", "#d94841", csa_snapshot, "alucsr = 0x1"),
    ]

    for index, (title, color, snapshot, subtitle) in enumerate(cards):
        x = 36 + index * 352
        y = 118
        canvas.rect(x, y, 316, 290, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=20)
        canvas.text(x + 20, y + 32, title, size=22, weight="700")
        canvas.text(x + 20, y + 58, subtitle, size=13, fill="#64748b")
        badge_fill = "#1d9a6c" if snapshot.status == "PASS" else "#d94841"
        badge_text = "EXECUTION FINISHED" if snapshot.status == "PASS" else "TIMEOUT / FAIL"
        canvas.rect(x + 20, y + 78, 160, 30, fill=badge_fill, rx=12)
        canvas.text(x + 100, y + 98, badge_text, size=12, fill="#ffffff", weight="700", anchor="middle")

        draw_small_metric_row(canvas, x + 20, y + 140, "Status", snapshot.status, "#0f172a")
        if snapshot.cycles is not None:
            draw_small_metric_row(canvas, x + 20, y + 170, "Cycles", f"{snapshot.cycles:,}", color)
        else:
            draw_small_metric_row(canvas, x + 20, y + 170, "Cycles", "not reached", "#d94841")
        if snapshot.cpu_usage is not None:
            draw_small_metric_row(canvas, x + 20, y + 200, "CPU Usage", f"{snapshot.cpu_usage}%", color)
        else:
            draw_small_metric_row(canvas, x + 20, y + 200, "CPU Usage", "n/a", "#d94841")
        if snapshot.timeout_seconds is not None:
            draw_small_metric_row(canvas, x + 20, y + 230, "Timeout", f"{snapshot.timeout_seconds}s", "#d94841")
        else:
            draw_small_metric_row(canvas, x + 20, y + 230, "Timeout", "none", "#1d9a6c")

        explanation = (
            "Representative integer program completes with the same cycle count as exact."
            if snapshot.status == "PASS"
            else "Representative integer program does not complete under the aggressive CSA ALU profile."
        )
        canvas.text(x + 20, y + 270, explanation, size=12, fill="#475569")

    canvas.rect(36, 432, 1048, 52, fill="#f0fdf4", stroke="#16a34a", stroke_width=1.2, rx=16)
    canvas.text(
        56,
        464,
        "Program-level advantage of SETA in the current integration: bubble_sort finishes normally with the same 37,818-cycle completion as exact, while the older aggressive CSA profile times out at the 120s test limit.",
        size=13,
        fill="#0f172a",
    )
    canvas.save(output_path)


def draw_tradeoff_panel(
    canvas: base_viz.SvgCanvas,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    values: list[tuple[str, float]],
    threshold: float | None,
) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 18, y + 28, title, size=18, weight="700")

    plot_x = x + 18
    plot_y = y + 52
    plot_w = width - 36
    plot_h = height - 82

    max_value = max(value for _, value in values)
    if threshold is not None:
        max_value = max(max_value, threshold)
    max_value = max(1.0, max_value * 1.15)

    for step in range(5):
        value = max_value * step / 4
        line_y = plot_y + plot_h - (value / max_value) * plot_h
        canvas.line(plot_x, line_y, plot_x + plot_w, line_y, stroke="#e2e8f0")
        canvas.text(plot_x - 6, line_y + 4, base_viz.format_value(value), size=11, fill="#64748b", anchor="end")

    if threshold is not None:
        threshold_y = plot_y + plot_h - (threshold / max_value) * plot_h
        canvas.line(plot_x, threshold_y, plot_x + plot_w, threshold_y, stroke="#b91c1c", stroke_width=2, dash="8 6")
        canvas.text(plot_x + plot_w - 4, threshold_y - 8, f"threshold {base_viz.format_value(threshold)}", size=11, fill="#b91c1c", anchor="end")

    bar_group_w = plot_w / len(values)
    bar_w = min(36, bar_group_w * 0.34)
    for index, (name, value) in enumerate(values):
        center_x = plot_x + bar_group_w * (index + 0.5)
        color = base_viz.PROFILE_COLORS.get(name, "#475569")
        bar_h = (value / max_value) * plot_h
        canvas.rect(center_x - bar_w / 2, plot_y + plot_h - bar_h, bar_w, bar_h, fill=color, rx=8)
        canvas.text(center_x, plot_y + plot_h + 20, name.title(), size=11, fill="#334155", anchor="middle")
        canvas.text(center_x, plot_y + plot_h - bar_h - 8, base_viz.format_value(value), size=11, fill="#0f172a", weight="700", anchor="middle")


def generate_image_tradeoff_svg(
    comparison_results: list[seta_eval.ComparisonResult],
    output_path: Path,
) -> None:
    metrics_by_name = {result.profile.name: result for result in comparison_results}
    ordered_names = ["aggressive", "medium", "conservative", "seta"]

    canvas = base_viz.SvgCanvas(1160, 760)
    canvas.text(36, 42, "SETA vs Previous Image-Quality Visuals", size=30, weight="700")
    canvas.text(
        36,
        72,
        "This figure compares the newly integrated SETA path against the previously visualized CSA ALU profiles on the same blur workload.",
        size=15,
        fill="#475569",
    )

    panel_specs = [
        ("MAE", [(name, metrics_by_name[name].metrics.mae_x1000 / 1000.0) for name in ordered_names], baseline_eval.BLUR_THRESHOLD.mae_x1000_limit / 1000.0),
        ("NMAE (%)", [(name, metrics_by_name[name].metrics.nmae_basis_points / 100.0) for name in ordered_names], baseline_eval.BLUR_THRESHOLD.nmae_basis_points_limit / 100.0),
        ("Changed Pixels (%)", [(name, metrics_by_name[name].metrics.changed_ratio_x100 / 100.0) for name in ordered_names], baseline_eval.BLUR_THRESHOLD.changed_ratio_x100_limit / 100.0),
        ("Mean Signed Error", [(name, metrics_by_name[name].signed_stats.mean_error_x1000 / 1000.0) for name in ordered_names], None),
    ]
    panel_positions = [(36, 118), (598, 118), (36, 430), (598, 430)]

    for (title, values, threshold), (x, y) in zip(panel_specs, panel_positions):
        draw_tradeoff_panel(canvas, x, y, 526, 250, title, values, threshold)

    canvas.rect(36, 698, 1088, 34, fill="#fff7ed", stroke="#ea580c", stroke_width=1.2, rx=12)
    canvas.text(
        56,
        720,
        "Image-quality takeaway: in the current 8-bit low-part SETA implementation, blur metrics are worse than the previously visualized CSA profiles. The measured advantage of SETA in this repository is therefore program-level robustness under active ALU approximation, not better blur quality.",
        size=12,
        fill="#7c2d12",
    )
    canvas.save(output_path)


def generate_image_output_compare_svg(
    output_path: Path,
) -> None:
    image = baseline_eval.build_test_image()
    reference = baseline_eval.box_blur_3x3(image, None)

    aggressive_profile = seta_eval.ComparisonProfile("aggressive", "CSA", "0x1")
    seta_profile = seta_eval.ComparisonProfile("seta", "SETA", "0x3")
    aggressive_output = seta_eval.box_blur_for_profile(image, aggressive_profile)
    seta_output = seta_eval.box_blur_for_profile(image, seta_profile)

    aggressive_error = [
        [abs(reference[row][col] - aggressive_output[row][col]) for col in range(len(reference[0]))]
        for row in range(len(reference))
    ]
    seta_error = [
        [abs(reference[row][col] - seta_output[row][col]) for col in range(len(reference[0]))]
        for row in range(len(reference))
    ]
    max_error = max(
        max(max(row) for row in aggressive_error),
        max(max(row) for row in seta_error),
    )

    canvas = base_viz.SvgCanvas(1120, 620)
    canvas.text(36, 42, "Image Output Comparison: Previous CSA vs SETA", size=30, weight="700")
    canvas.text(
        36,
        72,
        "The outputs below compare the previously visualized aggressive CSA profile against the new SETA path on the same synthetic blur workload.",
        size=15,
        fill="#475569",
    )

    top_y = 110
    bottom_y = 358
    lefts_top = [36, 250, 464, 678]
    base_viz.draw_pixel_panel(canvas, lefts_top[0], top_y, "Input Image", image, subtitle="16 x 16 synthetic grayscale")
    base_viz.draw_pixel_panel(canvas, lefts_top[1], top_y, "Exact Blur", reference, subtitle="reference output")
    base_viz.draw_pixel_panel(canvas, lefts_top[2], top_y, "CSA Aggressive", aggressive_output, subtitle="alucsr = 0x1")
    base_viz.draw_pixel_panel(canvas, lefts_top[3], top_y, "SETA", seta_output, subtitle="alucsr = 0x3")

    base_viz.draw_pixel_panel(
        canvas,
        250,
        bottom_y,
        "CSA Aggressive |error|",
        aggressive_error,
        color_mode="error",
        max_error=max_error,
        subtitle="MAE 25.831 | Changed 99.48%",
    )
    base_viz.draw_pixel_panel(
        canvas,
        464,
        bottom_y,
        "SETA |error|",
        seta_error,
        color_mode="error",
        max_error=max_error,
        subtitle="MAE 42.168 | Changed 100.00%",
    )

    legend_x = 712
    legend_y = 410
    canvas.rect(legend_x, legend_y, 360, 132, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(legend_x + 18, legend_y + 28, "Interpretation", size=18, weight="700")
    canvas.text(legend_x + 18, legend_y + 58, "1. Both paths deviate strongly from exact on this blur workload.", size=12, fill="#475569")
    canvas.text(legend_x + 18, legend_y + 82, "2. SETA currently shows larger bright-region and edge distortion.", size=12, fill="#475569")
    canvas.text(legend_x + 18, legend_y + 106, "3. This reinforces that SETA's present advantage is robustness in full programs, not blur fidelity.", size=12, fill="#475569")

    canvas.save(output_path)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    previous_data = load_previous_visualization_data()
    current_exact = base_viz.parse_summary(CURRENT_EXACT_SUMMARY)
    current_seta = base_viz.parse_summary(CURRENT_SETA_SUMMARY)
    csa_fail = base_viz.parse_summary(CSA_FAIL_SUMMARY)

    exact_bubble_sort = parse_case_snapshot(current_exact.cases["sample/bubble_sort"].log_path, "sample/bubble_sort")
    seta_bubble_sort = parse_case_snapshot(current_seta.cases["sample/bubble_sort"].log_path, "sample/bubble_sort")
    csa_bubble_sort = parse_case_snapshot(csa_fail.cases["sample/bubble_sort"].log_path, "sample/bubble_sort")

    _, _, comparison_results = seta_eval.evaluate_profiles()

    generate_regression_enablement_svg(previous_data, current_exact, current_seta, OUTPUT_DIR / "seta_regression_enablement.svg")
    generate_bubble_sort_focus_svg(exact_bubble_sort, seta_bubble_sort, csa_bubble_sort, OUTPUT_DIR / "seta_bubble_sort_focus.svg")
    generate_image_tradeoff_svg(comparison_results, OUTPUT_DIR / "seta_image_tradeoff.svg")
    generate_image_output_compare_svg(OUTPUT_DIR / "seta_image_output_compare.svg")

    payload = {
        "previous_visualization_data": previous_data,
        "current_exact_summary": {
            "mode": current_exact.mode,
            "csr_summary": current_exact.csr_summary,
            "passed": current_exact.passed,
            "failed": current_exact.failed,
            "skipped": current_exact.skipped,
        },
        "current_seta_summary": {
            "mode": current_seta.mode,
            "csr_summary": current_seta.csr_summary,
            "passed": current_seta.passed,
            "failed": current_seta.failed,
            "skipped": current_seta.skipped,
        },
        "aggressive_csa_stop_on_fail_summary": {
            "mode": csa_fail.mode,
            "csr_summary": csa_fail.csr_summary,
            "passed": csa_fail.passed,
            "failed": csa_fail.failed,
            "skipped": csa_fail.skipped,
        },
        "bubble_sort_snapshots": {
            "exact": asdict(exact_bubble_sort),
            "seta": asdict(seta_bubble_sort),
            "csa_aggressive": asdict(csa_bubble_sort),
        },
        "image_comparison_results": [
            {
                "profile": asdict(result.profile),
                "metrics": asdict(result.metrics),
                "signed_stats": asdict(result.signed_stats),
            }
            for result in comparison_results
        ],
    }
    DATA_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Generated SETA comparison visualizations in: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
