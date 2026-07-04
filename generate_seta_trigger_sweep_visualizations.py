#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path

import generate_test_visualizations as base_viz


ROOT_DIR = Path(__file__).resolve().parent
INPUT_JSON = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta" / "seta_trigger_sweep_data.json"
OUTPUT_DIR = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta"

ACCENT = "#0f766e"


def draw_series_panel(
    canvas: base_viz.SvgCanvas,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    points: list[tuple[int, float]],
    highlight_i: int | None = None,
    note: str | None = None,
) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 16, y + 28, title, size=18, weight="700")
    if note:
        canvas.text(x + 16, y + 48, note, size=11, fill="#64748b")

    plot_x = x + 22
    plot_y = y + 64
    plot_w = width - 44
    plot_h = height - 96

    values = [value for _, value in points]
    max_value = max(1.0, max(values) * 1.1)

    for step in range(5):
        tick = max_value * step / 4
        line_y = plot_y + plot_h - (tick / max_value) * plot_h
        canvas.line(plot_x, line_y, plot_x + plot_w, line_y, stroke="#e2e8f0")
        canvas.text(plot_x - 6, line_y + 4, base_viz.format_value(tick), size=10, fill="#64748b", anchor="end")

    group_w = plot_w / len(points)
    bar_w = min(42, group_w * 0.5)
    for index, (trigger_bit, value) in enumerate(points):
        center_x = plot_x + group_w * (index + 0.5)
        bar_h = (value / max_value) * plot_h
        fill = ACCENT if trigger_bit == highlight_i else "#94a3b8"
        opacity = 1.0 if trigger_bit == highlight_i else 0.85
        canvas.rect(center_x - bar_w / 2, plot_y + plot_h - bar_h, bar_w, bar_h, fill=fill, rx=8, opacity=opacity)
        canvas.text(center_x, plot_y + plot_h + 18, f"i={trigger_bit}", size=10, fill="#475569", anchor="middle")
        canvas.text(center_x, plot_y + plot_h - bar_h - 8, base_viz.format_value(value), size=10, fill="#0f172a", weight="700", anchor="middle")


def main() -> None:
    data = json.loads(INPUT_JSON.read_text(encoding="utf-8"))
    points = data["points"]

    blur_mae_points = [(point["trigger_bit"], point["blur_mae"]) for point in points]
    exhaustive_mae_points = [(point["trigger_bit"], point["exhaustive_mae"]) for point in points]
    bias_points = [(point["trigger_bit"], abs(point["exhaustive_mean_bias"])) for point in points]
    fanout_points = [(point["trigger_bit"], point["fill_fanout_targets"]) for point in points]

    best_blur_point = min(points, key=lambda point: point["blur_mae"])
    best_exhaustive_point = min(points, key=lambda point: point["exhaustive_mae"])
    lowest_bias_point = min(points, key=lambda point: abs(point["exhaustive_mean_bias"]))
    paper_point = next(point for point in points if point["trigger_bit"] == 7)

    canvas = base_viz.SvgCanvas(1220, 860)
    canvas.text(36, 42, "SETA Trigger Sweep: Error Optimization vs Delay Intent", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Changing the SETA trigger bit i gives us a concrete error-delay tradeoff: lower i reduces fanout targets, but the best error point depends on the workload.",
        size=15,
        fill="#475569",
    )

    draw_series_panel(canvas, 36, 118, 560, 270, "Blur MAE", blur_mae_points, highlight_i=best_blur_point["trigger_bit"], note="Current 16 x 16 blur workload; lower is better")
    draw_series_panel(canvas, 624, 118, 560, 270, "Exhaustive 8-bit MAE", exhaustive_mae_points, highlight_i=best_exhaustive_point["trigger_bit"], note="All 65,536 input pairs; lower is better")
    draw_series_panel(canvas, 36, 420, 560, 270, "|Mean Bias|", bias_points, highlight_i=lowest_bias_point["trigger_bit"], note="Closer to zero is better")
    draw_series_panel(canvas, 624, 420, 560, 270, "Fill Fanout Targets", fanout_points, highlight_i=paper_point["trigger_bit"], note="Proxy for lower-fill distribution cost; lower is simpler")

    canvas.rect(36, 724, 1148, 96, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=16)
    canvas.text(56, 754, "How to read the sweep", size=18, weight="700")
    canvas.text(56, 782, f"1. On the current blur workload, the best tested trigger is i = {best_blur_point['trigger_bit']} (MAE {best_blur_point['blur_mae']:.3f}).", size=12, fill="#334155")
    canvas.text(56, 806, f"2. On exhaustive 8-bit addition, the best tested trigger is i = {best_exhaustive_point['trigger_bit']} (MAE {best_exhaustive_point['exhaustive_mae']:.3f}).", size=12, fill="#334155")
    canvas.text(620, 782, f"3. The paper-style i = 7 keeps the simplest single-trigger explanation and also the best exhaustive MAE among the tested points.", size=12, fill="#334155")
    canvas.text(620, 806, f"4. Delay optimization is reflected by the fanout / logic-distribution burden: i goes lower -> fewer target bits to fill, but error does not improve uniformly.", size=12, fill="#334155")

    canvas.save(OUTPUT_DIR / "seta_trigger_sweep_tradeoff.svg")
    print(f"Generated trigger sweep visualization in: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
