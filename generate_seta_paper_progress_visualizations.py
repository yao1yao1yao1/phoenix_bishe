#!/usr/bin/env python3

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import generate_test_visualizations as base_viz


ROOT_DIR = Path(__file__).resolve().parent
INPUT_JSON = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta" / "seta_visualization_data.json"
OUTPUT_DIR = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta"
OUTPUT_JSON = OUTPUT_DIR / "seta_paper_progress_data.json"

SETA_COLOR = "#0f766e"
PAPER_COLOR = "#155e75"
WARNING_COLOR = "#b45309"

base_viz.PROFILE_COLORS["seta"] = SETA_COLOR


@dataclass(frozen=True)
class PaperAdderMetric:
    name: str
    area_um2: float
    delay_ns: float
    power_uw: float
    er_percent: float | None
    nmed_e3: float | None


@dataclass(frozen=True)
class PaperISweepMetric:
    i_value: int
    power_uw: float
    nmed_e3: float
    pnp_e3: float


PAPER_TABLE_II = [
    PaperAdderMetric("RCA", 190.4, 1.79, 58.5, None, None),
    PaperAdderMetric("LOA", 115.8, 0.88, 33.4, 89.99, 1.71),
    PaperAdderMetric("OLOCA", 102.1, 0.88, 30.9, 99.12, 1.77),
    PaperAdderMetric("ETAI", 131.2, 0.85, 33.5, 89.99, 2.74),
    PaperAdderMetric("SETA", 114.2, 0.85, 30.6, 89.99, 2.81),
]

PAPER_TABLE_I = [
    PaperISweepMetric(7, 30.60, 2.81, 86.08),
    PaperISweepMetric(6, 30.53, 2.87, 87.71),
    PaperISweepMetric(5, 30.45, 2.90, 88.42),
    PaperISweepMetric(4, 30.38, 2.92, 88.67),
    PaperISweepMetric(3, 30.31, 2.93, 88.87),
]


def load_current_progress() -> dict:
    return json.loads(INPUT_JSON.read_text(encoding="utf-8"))


def paper_metric(name: str) -> PaperAdderMetric:
    for metric in PAPER_TABLE_II:
        if metric.name == name:
            return metric
    raise KeyError(name)


def compute_paper_summary() -> dict:
    rca = paper_metric("RCA")
    seta = paper_metric("SETA")
    etai = paper_metric("ETAI")
    loa = paper_metric("LOA")

    return {
        "table_ii": [asdict(item) for item in PAPER_TABLE_II],
        "table_i": [asdict(item) for item in PAPER_TABLE_I],
        "vs_rca_from_table_ii": {
            "area_reduction_percent": round((rca.area_um2 - seta.area_um2) * 100.0 / rca.area_um2, 2),
            "delay_reduction_percent": round((rca.delay_ns - seta.delay_ns) * 100.0 / rca.delay_ns, 2),
            "power_reduction_percent": round((rca.power_uw - seta.power_uw) * 100.0 / rca.power_uw, 2),
        },
        "vs_etai_from_table_ii": {
            "area_reduction_percent": round((etai.area_um2 - seta.area_um2) * 100.0 / etai.area_um2, 2),
            "power_reduction_percent": round((etai.power_uw - seta.power_uw) * 100.0 / etai.power_uw, 2),
            "delay_delta_percent": round((seta.delay_ns - etai.delay_ns) * 100.0 / etai.delay_ns, 2),
            "nmed_delta_percent": round((seta.nmed_e3 - etai.nmed_e3) * 100.0 / etai.nmed_e3, 2),
        },
        "paper_text_claims": {
            "abstract_area_reduction_percent_vs_conventional": 67.0,
            "abstract_power_reduction_percent_vs_conventional": 91.0,
            "abstract_pdp_improvement_percent": 13.1,
            "abstract_edp_improvement_percent": 17.0,
            "best_i_from_table_i": 7,
        },
        "printed_table_pdp_edp": {
            "loa_pdp": round(loa.power_uw * loa.delay_ns, 3),
            "loa_edp": round(loa.power_uw * loa.delay_ns * loa.delay_ns, 3),
            "etai_pdp": round(etai.power_uw * etai.delay_ns, 3),
            "etai_edp": round(etai.power_uw * etai.delay_ns * etai.delay_ns, 3),
            "seta_pdp": round(seta.power_uw * seta.delay_ns, 3),
            "seta_edp": round(seta.power_uw * seta.delay_ns * seta.delay_ns, 3),
        },
    }


def draw_metric_panel(
    canvas: base_viz.SvgCanvas,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    values: list[tuple[str, float]],
    highlight_name: str = "SETA",
    subtitle: str | None = None,
) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 18, y + 28, title, size=18, weight="700")
    if subtitle:
        canvas.text(x + 18, y + 48, subtitle, size=11, fill="#64748b")

    plot_x = x + 18
    plot_y = y + 64
    plot_w = width - 36
    plot_h = height - 92

    max_value = max(value for _, value in values)
    max_value = max(1.0, max_value * 1.12)

    for step in range(5):
        tick_value = max_value * step / 4
        line_y = plot_y + plot_h - (tick_value / max_value) * plot_h
        canvas.line(plot_x, line_y, plot_x + plot_w, line_y, stroke="#e2e8f0")
        canvas.text(plot_x - 6, line_y + 4, base_viz.format_value(tick_value), size=10, fill="#64748b", anchor="end")

    bar_group_w = plot_w / len(values)
    bar_w = min(34, bar_group_w * 0.42)
    for index, (name, value) in enumerate(values):
        center_x = plot_x + bar_group_w * (index + 0.5)
        bar_h = (value / max_value) * plot_h
        fill = SETA_COLOR if name == highlight_name else PAPER_COLOR
        opacity = 1.0 if name == highlight_name else 0.72
        canvas.rect(center_x - bar_w / 2, plot_y + plot_h - bar_h, bar_w, bar_h, fill=fill, rx=8, opacity=opacity)
        canvas.text(center_x, plot_y + plot_h + 18, name, size=10, fill="#334155", anchor="middle")
        canvas.text(center_x, plot_y + plot_h - bar_h - 8, base_viz.format_value(value), size=10, fill="#0f172a", weight="700", anchor="middle")


def draw_i_tradeoff_panel(canvas: base_viz.SvgCanvas, x: float, y: float, width: float, height: float) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 18, y + 28, "Paper Table I: i Sweep", size=18, weight="700")
    canvas.text(x + 18, y + 48, "The paper reports the best power-accuracy tradeoff at i = 7.", size=11, fill="#64748b")

    header_y = y + 84
    columns = [("i", 44), ("Power", 112), ("NMED", 210), ("PNP", 300)]
    for label, offset in columns:
        canvas.text(x + offset, header_y, label, size=12, fill="#475569", weight="700")

    for row_index, item in enumerate(PAPER_TABLE_I):
        row_y = header_y + 30 + row_index * 28
        row_fill = "#ecfeff" if item.i_value == 7 else "#f8fafc"
        row_stroke = "#0891b2" if item.i_value == 7 else "#e2e8f0"
        canvas.rect(x + 18, row_y - 16, width - 36, 22, fill=row_fill, stroke=row_stroke, stroke_width=1, rx=8)
        canvas.text(x + 44, row_y, str(item.i_value), size=12, weight="700")
        canvas.text(x + 112, row_y, f"{item.power_uw:.2f}", size=12)
        canvas.text(x + 210, row_y, f"{item.nmed_e3:.2f}", size=12)
        canvas.text(x + 300, row_y, f"{item.pnp_e3:.2f}", size=12)

    canvas.rect(x + 18, y + height - 64, width - 36, 38, fill="#f0fdf4", stroke="#16a34a", stroke_width=1.2, rx=12)
    canvas.text(
        x + 36,
        y + height - 40,
        "Key paper takeaway: power drops slightly as i decreases, but NMED and PNP worsen; i = 7 is the chosen balance point.",
        size=11,
        fill="#14532d",
    )


def generate_paper_reference_tradeoff_svg(output_path: Path) -> None:
    canvas = base_viz.SvgCanvas(1280, 860)
    canvas.text(36, 42, "Paper Reference: What SETA Is Expected To Improve", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Source: local PDF 'Approximate adder design with simplified lower-part approximation' (Table I and Table II).",
        size=15,
        fill="#475569",
    )

    draw_metric_panel(canvas, 36, 118, 286, 250, "Area (um^2)", [(item.name, item.area_um2) for item in PAPER_TABLE_II], subtitle="Printed Table II values")
    draw_metric_panel(canvas, 340, 118, 286, 250, "Power (uW)", [(item.name, item.power_uw) for item in PAPER_TABLE_II], subtitle="Lower is better")
    draw_metric_panel(canvas, 644, 118, 286, 250, "Delay (ns)", [(item.name, item.delay_ns) for item in PAPER_TABLE_II], subtitle="SETA matches ETAI in speed")
    draw_metric_panel(
        canvas,
        948,
        118,
        296,
        250,
        "NMED (1e-3)",
        [(item.name, item.nmed_e3) for item in PAPER_TABLE_II if item.nmed_e3 is not None],
        subtitle="Approximate adders only",
    )

    draw_i_tradeoff_panel(canvas, 36, 402, 420, 248)

    canvas.rect(492, 402, 752, 248, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(510, 430, "Paper-Level Summary", size=20, weight="700")
    canvas.text(510, 460, "Using the printed Table II numbers from the local PDF:", size=12, fill="#64748b")

    summary = compute_paper_summary()
    table_vs_rca = summary["vs_rca_from_table_ii"]
    table_vs_etai = summary["vs_etai_from_table_ii"]

    bullets = [
        f"SETA vs RCA (Table II): area {table_vs_rca['area_reduction_percent']:.2f}% smaller, delay {table_vs_rca['delay_reduction_percent']:.2f}% lower, power {table_vs_rca['power_reduction_percent']:.2f}% lower.",
        f"SETA vs ETAI (Table II): area {table_vs_etai['area_reduction_percent']:.2f}% smaller, power {table_vs_etai['power_reduction_percent']:.2f}% lower, same listed delay, but NMED is {table_vs_etai['nmed_delta_percent']:.2f}% worse.",
        "Paper text claims the main win is energy efficiency: improved PDP / EDP and still-acceptable image quality.",
        "In the local PDF, the abstract percentages and the rounded Table II numbers are not numerically identical; the charts here follow the printed table values.",
    ]
    for index, bullet in enumerate(bullets):
        canvas.text(530, 500 + index * 28, f"{index + 1}. {bullet}", size=12, fill="#334155")

    canvas.rect(492, 594, 752, 36, fill="#ecfeff", stroke="#0891b2", stroke_width=1.2, rx=12)
    canvas.text(
        512,
        618,
        "Interpretation: the paper positions SETA as a better power / delay / energy tradeoff than the older approximate adders, not as a zero-error design.",
        size=12,
        fill="#164e63",
    )

    canvas.rect(36, 690, 1208, 110, fill="#fff7ed", stroke=WARNING_COLOR, stroke_width=1.2, rx=16)
    canvas.text(56, 720, "How To Read This Figure", size=18, weight="700", fill="#7c2d12")
    canvas.text(56, 748, "This is the literature-level hardware reference for SETA. It tells us what benefits we should expect from a faithful SETA-style adder in isolation.", size=12, fill="#7c2d12")
    canvas.text(56, 772, "It does not by itself prove that the current Phoenix RTL reproduces the same system-level error-quality balance; that requires a separate integration-level chart.", size=12, fill="#7c2d12")
    canvas.save(output_path)


def generate_phoenix_progress_svg(progress_data: dict, output_path: Path) -> None:
    current_exact = progress_data["current_exact_summary"]
    current_seta = progress_data["current_seta_summary"]
    aggressive_csa = progress_data["aggressive_csa_stop_on_fail_summary"]
    bubble = progress_data["bubble_sort_snapshots"]

    image_by_name = {
        item["profile"]["name"]: item
        for item in progress_data["image_comparison_results"]
    }

    canvas = base_viz.SvgCanvas(1280, 900)
    canvas.text(36, 42, "Phoenix Integration: Delivered Progress vs Remaining Gap", size=30, weight="700")
    canvas.text(
        36,
        72,
        "This figure separates the gains already measured in Phoenix from the remaining gaps that still need workload-level tuning.",
        size=15,
        fill="#475569",
    )

    canvas.rect(36, 118, 590, 286, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(56, 148, "Measured Program-Level Progress", size=20, weight="700")
    canvas.text(56, 176, "What the current Phoenix integration already proves", size=12, fill="#64748b")

    chips = [
        ("Exact baseline", f"{current_exact['passed']} PASS / {current_exact['failed']} FAIL", PAPER_COLOR),
        ("SETA active", f"{current_seta['passed']} PASS / {current_seta['failed']} FAIL", SETA_COLOR),
        ("Aggressive CSA", f"{aggressive_csa['passed']} PASS / {aggressive_csa['failed']} FAIL", "#d94841"),
    ]
    for index, (label, value, color) in enumerate(chips):
        x = 56 + index * 178
        canvas.rect(x, 208, 160, 84, fill="#f8fafc", stroke=color, stroke_width=1.4, rx=14)
        canvas.text(x + 14, 236, label, size=13, fill="#475569", weight="700")
        canvas.text(x + 14, 268, value, size=18, fill="#0f172a", weight="700")

    rows = [
        ("SETA ALU mode", current_seta["csr_summary"]),
        ("bubble_sort exact", f"{bubble['exact']['status']} @ {bubble['exact']['cycles']} cycles"),
        ("bubble_sort SETA", f"{bubble['seta']['status']} @ {bubble['seta']['cycles']} cycles"),
        ("bubble_sort CSA 0x1", bubble["csa_aggressive"]["status"]),
    ]
    for row_index, (label, value) in enumerate(rows):
        row_y = 326 + row_index * 26
        canvas.text(56, row_y, label, size=12, fill="#64748b")
        value_color = "#d94841" if "FAIL" in value else "#0f172a"
        canvas.text(258, row_y, value, size=12, fill=value_color, weight="700")

    canvas.rect(36, 424, 590, 136, fill="#f0fdf4", stroke="#16a34a", stroke_width=1.2, rx=14)
    canvas.text(56, 452, "Delivered now", size=18, weight="700", fill="#14532d")
    canvas.text(56, 482, "1. Phoenix can run with ALU approximation truly enabled (`alucsr = 0x3`) and still retain the current 7-test pass set.", size=12, fill="#14532d")
    canvas.text(56, 506, "2. The representative integer program bubble_sort finishes with the same 37,818-cycle completion as exact.", size=12, fill="#14532d")
    canvas.text(56, 530, "3. Relative to the older aggressive CSA path, SETA is a more usable active-ALU mode in this repository.", size=12, fill="#14532d")

    canvas.rect(654, 118, 590, 442, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(674, 148, "Measured Image-Quality Reality Check", size=20, weight="700")
    canvas.text(674, 176, "Current blur workload metrics from evaluate_seta_comparison.py", size=12, fill="#64748b")

    metric_specs = [
        ("MAE", image_by_name["aggressive"]["metrics"]["mae_x1000"] / 1000.0, image_by_name["seta"]["metrics"]["mae_x1000"] / 1000.0),
        ("NMAE (%)", image_by_name["aggressive"]["metrics"]["nmae_basis_points"] / 100.0, image_by_name["seta"]["metrics"]["nmae_basis_points"] / 100.0),
        ("Changed (%)", image_by_name["aggressive"]["metrics"]["changed_ratio_x100"] / 100.0, image_by_name["seta"]["metrics"]["changed_ratio_x100"] / 100.0),
        ("Within 1 LSB (%)", image_by_name["aggressive"]["metrics"]["pixels_within_1"] * 100.0 / 196.0, image_by_name["seta"]["metrics"]["pixels_within_1"] * 100.0 / 196.0),
    ]

    for index, (label, csa_value, seta_value) in enumerate(metric_specs):
        panel_x = 674 + (index % 2) * 278
        panel_y = 206 + (index // 2) * 142
        canvas.rect(panel_x, panel_y, 258, 118, fill="#f8fafc", stroke="#e2e8f0", stroke_width=1, rx=14)
        canvas.text(panel_x + 16, panel_y + 26, label, size=15, weight="700")
        max_value = max(1.0, csa_value, seta_value) * 1.15
        for bar_index, (bar_label, bar_value, bar_color) in enumerate((("CSA 0x1", csa_value, "#d94841"), ("SETA 0x3", seta_value, SETA_COLOR))):
            bx = panel_x + 20 + bar_index * 118
            by = panel_y + 88
            bar_h = (bar_value / max_value) * 54
            canvas.rect(bx, by - bar_h, 52, bar_h, fill=bar_color, rx=8)
            canvas.text(bx + 26, by + 18, bar_label, size=10, fill="#475569", anchor="middle")
            canvas.text(bx + 26, by - bar_h - 8, base_viz.format_value(bar_value), size=10, weight="700", anchor="middle")

    canvas.rect(674, 482, 550, 54, fill="#fff7ed", stroke=WARNING_COLOR, stroke_width=1.2, rx=12)
    canvas.text(
        694,
        514,
        "Measured result: on the current blur workload, SETA error is larger than the older aggressive CSA profile, so no image-error reduction has been demonstrated yet.",
        size=12,
        fill="#7c2d12",
    )

    canvas.rect(36, 586, 1208, 244, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(56, 616, "Paper / RTL Alignment Note", size=20, weight="700")
    canvas.text(56, 644, "After the i = 7 revision, the Phoenix RTL now matches the paper's single-trigger lower-fill pattern more closely; the remaining gap is evaluation outcome, not trigger structure.", size=12, fill="#64748b")

    canvas.rect(56, 674, 560, 122, fill="#ecfeff", stroke="#0891b2", stroke_width=1.2, rx=14)
    canvas.text(76, 702, "Paper reference", size=18, weight="700", fill="#164e63")
    canvas.text(76, 730, "1. The paper describes a simplified lower-part approximation with one selected trigger position i.", size=12, fill="#164e63")
    canvas.text(76, 754, "2. Table I says i = 7 is the best power-accuracy tradeoff among the tested choices.", size=12, fill="#164e63")
    canvas.text(76, 778, "3. The paper's application-level claim is acceptable output quality, not exact arithmetic.", size=12, fill="#164e63")

    canvas.rect(648, 674, 576, 122, fill="#f0fdf4", stroke="#16a34a", stroke_width=1.2, rx=14)
    canvas.text(668, 702, "Current Phoenix RTL / host model", size=18, weight="700", fill="#14532d")
    canvas.text(668, 730, "1. The RTL now uses one trigger bit i = 7 for lower-fill control, matching the paper's simplified structure.", size=12, fill="#14532d")
    canvas.text(668, 754, "2. The host evaluator mirrors the same single-trigger logic, so RTL and software-side screening are aligned again.", size=12, fill="#14532d")
    canvas.text(668, 778, "3. Remaining issue: workload-level image metrics are still not improved, so quality tuning is the next step rather than logic-shape alignment.", size=12, fill="#14532d")

    canvas.save(output_path)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    current_progress = load_current_progress()
    paper_summary = compute_paper_summary()

    generate_paper_reference_tradeoff_svg(OUTPUT_DIR / "seta_paper_reference_tradeoff.svg")
    generate_phoenix_progress_svg(current_progress, OUTPUT_DIR / "seta_phoenix_progress_gap.svg")

    payload = {
        "paper_summary": paper_summary,
        "phoenix_progress": current_progress,
        "notes": {
            "paper_pdf": str(ROOT_DIR / "Documents" / "bishe" / "Approximate adder design with simplified lower-part approximation.pdf"),
            "rtl_reference": str(ROOT_DIR / "Modules" / "Arithmetic_Logic_Unit.v"),
            "host_reference": str(ROOT_DIR / "evaluate_seta_comparison.py"),
        },
    }
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Generated paper-referenced SETA progress visualizations in: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
