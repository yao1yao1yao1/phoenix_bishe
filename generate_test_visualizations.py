#!/usr/bin/env python3

from __future__ import annotations

import argparse
import html
import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import evaluate_image_approx as image_eval


ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_EXACT_DIR = ROOT_DIR / "test_logs" / "20260417_071933"
DEFAULT_APPROX_DIR = ROOT_DIR / "test_logs" / "20260417_071106"
DEFAULT_IMAGE_LOG = ROOT_DIR / "test_logs" / "manual" / "image_approx_eval_host.log"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "Documents" / "bishe" / "visualizations"

FONT_STACK = "IBM Plex Sans, DejaVu Sans, Arial, sans-serif"
PROFILE_COLORS = {
    "aggressive": "#d94841",
    "medium": "#f59e0b",
    "conservative": "#1d9a6c",
}
MODE_COLORS = {
    "exact": "#155e75",
    "approx": "#2563eb",
}
STATUS_COLORS = {
    "PASS": "#1d9a6c",
    "FAIL": "#d94841",
    "SKIP": "#f59e0b",
    "MISSING": "#94a3b8",
}


@dataclass
class RegressionCase:
    label: str
    display_label: str
    status: str
    log_path: str | None
    cycles: int | None = None
    cpu_usage: int | None = None


@dataclass
class RunSummary:
    mode: str
    log_dir: str
    timeout_s: int
    csr_summary: str
    passed: int
    failed: int
    skipped: int
    order: list[str]
    cases: dict[str, RegressionCase]


@dataclass
class ImageThreshold:
    mae: float
    nmae_percent: float
    maxae: float
    changed_percent: float


@dataclass
class ImageProfileMetrics:
    name: str
    alucsr_hex: str
    mae: float
    nmae_percent: float
    maxae: float
    changed_percent: float
    within_1_percent: float
    verdict: str


def canonical_label(raw_label: str) -> str:
    return raw_label.split(" (", 1)[0]


def friendly_label(label: str) -> str:
    if "/" not in label:
        return label
    category, name = label.split("/", 1)
    return f"{name} [{category}]"


def format_value(value: float) -> str:
    if math.isclose(value, round(value)):
        return str(int(round(value)))
    return f"{value:.3f}".rstrip("0").rstrip(".")


def parse_summary(summary_path: Path) -> RunSummary:
    text = summary_path.read_text(encoding="utf-8", errors="ignore")

    mode_match = re.search(r"Run mode:\s+(\w+)", text)
    timeout_match = re.search(r"Per-test timeout:\s+(\d+)s", text)
    csr_match = re.search(r"Startup CSR init:\s+(.+)", text)
    passed_match = re.search(r"Passed:\s+(\d+)", text)
    failed_match = re.search(r"Failed:\s+(\d+)", text)
    skipped_match = re.search(r"Skipped:\s+(\d+)", text)
    log_dir_match = re.search(r"Log directory:\s+(.+)", text)

    if not (mode_match and timeout_match and csr_match and passed_match and failed_match and skipped_match and log_dir_match):
        raise ValueError(f"Unable to parse regression summary: {summary_path}")

    order: list[str] = []
    cases: dict[str, RegressionCase] = {}

    for line in text.splitlines():
        if line.startswith("PASS "):
            rest = line[5:]
            label_text, log_path = rest.split(" -> ", 1)
            label = canonical_label(label_text)
            order.append(label)
            cases[label] = RegressionCase(
                label=label,
                display_label=label_text,
                status="PASS",
                log_path=log_path,
            )
        elif line.startswith("FAIL "):
            rest = line[5:]
            label_text, log_path = rest.split(" -> ", 1)
            label = canonical_label(label_text)
            if label not in order:
                order.append(label)
            cases[label] = RegressionCase(
                label=label,
                display_label=label_text,
                status="FAIL",
                log_path=log_path,
            )
        elif line.startswith("SKIP "):
            label_text = line[5:]
            label = canonical_label(label_text)
            if label not in order:
                order.append(label)
            cases[label] = RegressionCase(
                label=label,
                display_label=label_text,
                status="SKIP",
                log_path=None,
            )

    for case in cases.values():
        if not case.log_path:
            continue
        log_text = Path(case.log_path).read_text(encoding="utf-8", errors="ignore")
        cycles_match = re.search(r"EXECUTION FINISHED @\s*(\d+)", log_text)
        cpu_match = re.search(r"CPU USAGE:\s*(\d+)%", log_text)
        case.cycles = int(cycles_match.group(1)) if cycles_match else None
        case.cpu_usage = int(cpu_match.group(1)) if cpu_match else None

    return RunSummary(
        mode=mode_match.group(1),
        log_dir=log_dir_match.group(1),
        timeout_s=int(timeout_match.group(1)),
        csr_summary=csr_match.group(1),
        passed=int(passed_match.group(1)),
        failed=int(failed_match.group(1)),
        skipped=int(skipped_match.group(1)),
        order=order,
        cases=cases,
    )


def parse_image_metrics(image_log_path: Path) -> tuple[ImageThreshold, list[ImageProfileMetrics]]:
    text = image_log_path.read_text(encoding="utf-8", errors="ignore")

    threshold_match = re.search(
        r"Acceptance threshold:\s+MAE <= ([\d.]+),\s+NMAE <= ([\d.]+)%,\s+MaxAE <= ([\d.]+),\s+Changed <= ([\d.]+)%",
        text,
    )
    if not threshold_match:
        raise ValueError(f"Unable to parse threshold section: {image_log_path}")

    threshold = ImageThreshold(
        mae=float(threshold_match.group(1)),
        nmae_percent=float(threshold_match.group(2)),
        maxae=float(threshold_match.group(3)),
        changed_percent=float(threshold_match.group(4)),
    )

    profile_pattern = re.compile(
        r"Profile (\w+) \(alucsr = 0x([0-9a-f]+)\)\n"
        r"\s+MAE = ([\d.]+) gray levels\n"
        r"\s+NMAE = ([\d.]+)% of full scale\n"
        r"\s+MaxAE = ([\d.]+) gray levels\n"
        r"\s+Changed pixels = ([\d.]+)%\n"
        r"\s+Pixels within 1 LSB = ([\d.]+)%\n"
        r"\s+Verdict = (\w+)",
        re.IGNORECASE,
    )

    profiles: list[ImageProfileMetrics] = []
    for match in profile_pattern.finditer(text):
        profiles.append(
            ImageProfileMetrics(
                name=match.group(1).lower(),
                alucsr_hex=f"0x{match.group(2).lower()}",
                mae=float(match.group(3)),
                nmae_percent=float(match.group(4)),
                maxae=float(match.group(5)),
                changed_percent=float(match.group(6)),
                within_1_percent=float(match.group(7)),
                verdict=match.group(8).upper(),
            )
        )

    if not profiles:
        raise ValueError(f"Unable to parse profile metrics: {image_log_path}")

    return threshold, profiles


class SvgCanvas:
    def __init__(self, width: int, height: int, background: str = "#f8fafc") -> None:
        self.width = width
        self.height = height
        self.parts: list[str] = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}">'
            ),
            f'<rect x="0" y="0" width="{width}" height="{height}" fill="{background}" />',
        ]

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: str,
        stroke: str | None = None,
        stroke_width: float = 1,
        rx: float = 0,
        opacity: float | None = None,
    ) -> None:
        attrs = [
            f'x="{x:.2f}"',
            f'y="{y:.2f}"',
            f'width="{width:.2f}"',
            f'height="{height:.2f}"',
            f'fill="{fill}"',
        ]
        if stroke:
            attrs.append(f'stroke="{stroke}"')
            attrs.append(f'stroke-width="{stroke_width}"')
        if rx:
            attrs.append(f'rx="{rx}"')
        if opacity is not None:
            attrs.append(f'opacity="{opacity}"')
        self.parts.append(f"<rect {' '.join(attrs)} />")

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        stroke: str,
        stroke_width: float = 1,
        dash: str | None = None,
    ) -> None:
        attrs = [
            f'x1="{x1:.2f}"',
            f'y1="{y1:.2f}"',
            f'x2="{x2:.2f}"',
            f'y2="{y2:.2f}"',
            f'stroke="{stroke}"',
            f'stroke-width="{stroke_width}"',
        ]
        if dash:
            attrs.append(f'stroke-dasharray="{dash}"')
        self.parts.append(f"<line {' '.join(attrs)} />")

    def text(
        self,
        x: float,
        y: float,
        value: str,
        size: int = 16,
        fill: str = "#0f172a",
        weight: str = "400",
        anchor: str = "start",
        family: str = FONT_STACK,
        transform: str | None = None,
    ) -> None:
        attrs = [
            f'x="{x:.2f}"',
            f'y="{y:.2f}"',
            f'font-size="{size}"',
            f'fill="{fill}"',
            f'font-weight="{weight}"',
            f'font-family="{family}"',
            f'text-anchor="{anchor}"',
        ]
        if transform:
            attrs.append(f'transform="{transform}"')
        escaped = html.escape(value)
        self.parts.append(f"<text {' '.join(attrs)}>{escaped}</text>")

    def save(self, path: Path) -> None:
        path.write_text("\n".join(self.parts + ["</svg>"]), encoding="utf-8")


def draw_summary_card(canvas: SvgCanvas, x: float, y: float, width: float, height: float, title: str, run: RunSummary) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 20, y + 32, title, size=22, weight="700")
    canvas.text(x + 20, y + 62, f"CSR: {run.csr_summary}", size=14, fill="#475569")

    metric_y = y + 98
    metrics = [
        ("PASS", run.passed),
        ("FAIL", run.failed),
        ("SKIP", run.skipped),
    ]
    for index, (label, value) in enumerate(metrics):
        card_x = x + 18 + index * ((width - 36) / 3)
        card_w = (width - 54) / 3
        color = STATUS_COLORS[label]
        canvas.rect(card_x, metric_y, card_w, 74, fill="#f8fafc", stroke=color, stroke_width=1.2, rx=14)
        canvas.text(card_x + 16, metric_y + 30, label, size=14, fill=color, weight="700")
        canvas.text(card_x + card_w - 16, metric_y + 48, str(value), size=30, fill="#0f172a", weight="700", anchor="end")


def generate_regression_matrix_svg(exact_run: RunSummary, approx_run: RunSummary, output_path: Path) -> None:
    labels = exact_run.order[:]
    for label in approx_run.order:
        if label not in labels:
            labels.append(label)

    row_height = 44
    table_y = 260
    height = table_y + len(labels) * row_height + 84
    canvas = SvgCanvas(980, height)

    canvas.text(36, 42, "phoeniX Regression Status Matrix", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Existing sample and user testcases under the exact profile and the current safe approximate profile",
        size=15,
        fill="#475569",
    )

    draw_summary_card(canvas, 36, 102, 430, 150, "Exact Mode", exact_run)
    draw_summary_card(canvas, 514, 102, 430, 150, "Approx Mode", approx_run)

    table_x = 36
    table_w = 908
    name_w = 520
    cell_w = 160

    canvas.rect(table_x, table_y, table_w, row_height, fill="#e2e8f0", stroke="#cbd5e1", rx=10)
    canvas.text(table_x + 18, table_y + 28, "Testcase", size=16, weight="700")
    canvas.text(table_x + name_w + cell_w / 2, table_y + 28, "Exact", size=16, weight="700", anchor="middle")
    canvas.text(table_x + name_w + cell_w + cell_w / 2, table_y + 28, "Approx", size=16, weight="700", anchor="middle")

    for row_index, label in enumerate(labels):
        row_y = table_y + row_height + row_index * row_height
        background = "#ffffff" if row_index % 2 == 0 else "#f8fafc"
        canvas.rect(table_x, row_y, table_w, row_height, fill=background, stroke="#e2e8f0")
        canvas.text(table_x + 18, row_y + 28, friendly_label(label), size=15)

        for col_index, run in enumerate((exact_run, approx_run)):
            case = run.cases.get(label)
            status = case.status if case else "MISSING"
            fill = STATUS_COLORS[status]
            cell_x = table_x + name_w + col_index * cell_w + 18
            cell_y = row_y + 8
            cell_inner_w = cell_w - 36
            canvas.rect(cell_x, cell_y, cell_inner_w, row_height - 16, fill=fill, stroke=fill, rx=10)
            canvas.text(cell_x + cell_inner_w / 2, cell_y + 24, status, size=14, fill="#ffffff", weight="700", anchor="middle")

    legend_y = height - 32
    legend_x = 38
    for label in ("PASS", "FAIL", "SKIP"):
        color = STATUS_COLORS[label]
        canvas.rect(legend_x, legend_y - 14, 24, 24, fill=color, rx=6)
        canvas.text(legend_x + 34, legend_y + 4, label, size=14, fill="#334155")
        legend_x += 120

    canvas.save(output_path)


def generate_cycles_svg(exact_run: RunSummary, approx_run: RunSummary, output_path: Path) -> None:
    labels = [
        label
        for label in exact_run.order
        if label in approx_run.cases
        and exact_run.cases[label].cycles is not None
        and approx_run.cases[label].cycles is not None
    ]

    values_exact = [exact_run.cases[label].cycles or 0 for label in labels]
    values_approx = [approx_run.cases[label].cycles or 0 for label in labels]
    max_value = max(values_exact + values_approx)

    width = 1180
    height = 640
    canvas = SvgCanvas(width, height)

    canvas.text(36, 42, "Execution Cycles by Testcase", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Exact and approximate runs produce the same cycle counts on the retained regression set",
        size=15,
        fill="#475569",
    )

    plot_x = 76
    plot_y = 120
    plot_w = 1040
    plot_h = 400

    canvas.rect(plot_x - 18, plot_y - 24, plot_w + 36, plot_h + 52, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=20)

    for step in range(6):
        value = max_value * step / 5
        y = plot_y + plot_h - (value / max_value) * plot_h
        canvas.line(plot_x, y, plot_x + plot_w, y, stroke="#e2e8f0", stroke_width=1)
        canvas.text(plot_x - 14, y + 5, f"{int(round(value)):,}", size=12, fill="#64748b", anchor="end")

    canvas.line(plot_x, plot_y + plot_h, plot_x + plot_w, plot_y + plot_h, stroke="#94a3b8", stroke_width=1.4)
    canvas.line(plot_x, plot_y, plot_x, plot_y + plot_h, stroke="#94a3b8", stroke_width=1.4)
    canvas.text(24, plot_y + plot_h / 2, "Cycles", size=15, fill="#334155", weight="700", transform=f"rotate(-90 24 {plot_y + plot_h / 2:.2f})")

    group_gap = plot_w / len(labels)
    bar_w = min(34, group_gap * 0.22)

    for index, label in enumerate(labels):
        center_x = plot_x + group_gap * (index + 0.5)
        exact_value = values_exact[index]
        approx_value = values_approx[index]

        for offset, mode, value in (
            (-bar_w / 1.3, "exact", exact_value),
            (bar_w / 1.3, "approx", approx_value),
        ):
            bar_h = (value / max_value) * plot_h
            canvas.rect(
                center_x + offset - bar_w / 2,
                plot_y + plot_h - bar_h,
                bar_w,
                bar_h,
                fill=MODE_COLORS[mode],
                rx=8,
            )

        label_y = plot_y + plot_h + 32
        canvas.text(
            center_x,
            label_y,
            friendly_label(label),
            size=12,
            fill="#334155",
            anchor="end",
            transform=f"rotate(-30 {center_x:.2f} {label_y:.2f})",
        )

        if exact_value == approx_value:
            canvas.text(center_x, plot_y + plot_h - (exact_value / max_value) * plot_h - 12, f"{exact_value:,}", size=11, fill="#0f172a", weight="700", anchor="middle")

    legend_x = 820
    legend_y = 94
    for index, mode in enumerate(("exact", "approx")):
        color = MODE_COLORS[mode]
        item_x = legend_x + index * 128
        canvas.rect(item_x, legend_y - 16, 24, 24, fill=color, rx=6)
        canvas.text(item_x + 36, legend_y + 2, mode.title(), size=14, fill="#334155")

    note = "All seven runnable retained tests keep identical cycle counts because the current approx profile leaves alucsr = 0."
    canvas.text(76, 584, note, size=14, fill="#475569")

    canvas.save(output_path)


def interpolate_rgb(start: tuple[int, int, int], end: tuple[int, int, int], ratio: float) -> str:
    ratio = max(0.0, min(1.0, ratio))
    channels = [
        round(start[index] + (end[index] - start[index]) * ratio)
        for index in range(3)
    ]
    return f"rgb({channels[0]},{channels[1]},{channels[2]})"


def draw_metric_panel(
    canvas: SvgCanvas,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    values: list[tuple[str, float]],
    threshold: float | None,
    higher_is_better: bool = False,
) -> None:
    canvas.rect(x, y, width, height, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=20)
    canvas.text(x + 18, y + 30, title, size=18, weight="700")

    plot_x = x + 22
    plot_y = y + 58
    plot_w = width - 44
    plot_h = height - 90

    max_value = max(value for _, value in values)
    if threshold is not None:
        max_value = max(max_value, threshold)
    if max_value <= 0:
        max_value = 1.0
    max_value *= 1.15

    for step in range(5):
        value = max_value * step / 4
        line_y = plot_y + plot_h - (value / max_value) * plot_h
        canvas.line(plot_x, line_y, plot_x + plot_w, line_y, stroke="#e2e8f0")
        canvas.text(plot_x - 6, line_y + 4, format_value(value), size=11, fill="#64748b", anchor="end")

    if threshold is not None:
        ratio = threshold / max_value
        threshold_y = plot_y + plot_h - ratio * plot_h
        canvas.line(plot_x, threshold_y, plot_x + plot_w, threshold_y, stroke="#b91c1c", stroke_width=2, dash="8 6")
        canvas.text(plot_x + plot_w - 4, threshold_y - 8, f"threshold {format_value(threshold)}", size=11, fill="#b91c1c", anchor="end")

    group_w = plot_w / len(values)
    bar_w = min(46, group_w * 0.36)
    for index, (profile_name, value) in enumerate(values):
        center_x = plot_x + group_w * (index + 0.5)
        color = PROFILE_COLORS[profile_name]
        bar_h = (value / max_value) * plot_h
        canvas.rect(center_x - bar_w / 2, plot_y + plot_h - bar_h, bar_w, bar_h, fill=color, rx=8)
        canvas.text(center_x, plot_y + plot_h + 22, profile_name.title(), size=12, fill="#334155", anchor="middle")
        canvas.text(center_x, plot_y + plot_h - bar_h - 10, format_value(value), size=12, fill="#0f172a", weight="700", anchor="middle")

    if higher_is_better:
        canvas.text(x + width - 18, y + height - 14, "higher is better", size=11, fill="#64748b", anchor="end")


def generate_image_metrics_svg(threshold: ImageThreshold, metrics: list[ImageProfileMetrics], output_path: Path) -> None:
    width = 1160
    height = 760
    canvas = SvgCanvas(width, height)

    canvas.text(36, 42, "Image Approximation Metrics Dashboard", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Application-level image quality metrics derived from the retained blur testcase and the host-side ALU model",
        size=15,
        fill="#475569",
    )

    panels = [
        ("MAE", [(m.name, m.mae) for m in metrics], threshold.mae, False),
        ("NMAE (%)", [(m.name, m.nmae_percent) for m in metrics], threshold.nmae_percent, False),
        ("MaxAE", [(m.name, m.maxae) for m in metrics], threshold.maxae, False),
        ("Changed Pixels (%)", [(m.name, m.changed_percent) for m in metrics], threshold.changed_percent, False),
        ("Pixels Within 1 LSB (%)", [(m.name, m.within_1_percent) for m in metrics], None, True),
    ]

    panel_positions = [
        (36, 112),
        (410, 112),
        (784, 112),
        (36, 424),
        (410, 424),
    ]
    panel_w = 340
    panel_h = 270

    for (title, values, metric_threshold, higher_is_better), (panel_x, panel_y) in zip(panels, panel_positions):
        draw_metric_panel(canvas, panel_x, panel_y, panel_w, panel_h, title, values, metric_threshold, higher_is_better)

    summary_x = 784
    summary_y = 424
    canvas.rect(summary_x, summary_y, 340, 270, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=20)
    canvas.text(summary_x + 18, summary_y + 30, "Verdict Summary", size=18, weight="700")
    canvas.text(summary_x + 18, summary_y + 58, "Threshold-based decision used in the local report", size=12, fill="#64748b")

    for index, metric in enumerate(metrics):
        card_y = summary_y + 80 + index * 58
        color = PROFILE_COLORS[metric.name]
        verdict_fill = STATUS_COLORS["PASS"] if metric.verdict == "ACCEPT" else STATUS_COLORS["FAIL"]
        canvas.rect(summary_x + 18, card_y, 304, 44, fill="#f8fafc", stroke=color, stroke_width=1.2, rx=12)
        canvas.text(summary_x + 32, card_y + 28, f"{metric.name.title()} ({metric.alucsr_hex})", size=14, fill="#0f172a", weight="700")
        canvas.rect(summary_x + 220, card_y + 8, 88, 28, fill=verdict_fill, rx=10)
        canvas.text(summary_x + 264, card_y + 27, metric.verdict, size=13, fill="#ffffff", weight="700", anchor="middle")

    canvas.save(output_path)


def draw_pixel_panel(
    canvas: SvgCanvas,
    x: float,
    y: float,
    title: str,
    pixels: list[list[int]],
    color_mode: str = "gray",
    max_error: int = 1,
    subtitle: str | None = None,
) -> None:
    canvas.rect(x, y, 196, 226, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(x + 98, y + 26, title, size=18, weight="700", anchor="middle")
    if subtitle:
        canvas.text(x + 98, y + 46, subtitle, size=11, fill="#64748b", anchor="middle")

    rows = len(pixels)
    cols = len(pixels[0])
    grid_size = min(150 / cols, 150 / rows)
    offset_x = x + (196 - cols * grid_size) / 2
    offset_y = y + 60

    for row_index, row in enumerate(pixels):
        for col_index, value in enumerate(row):
            if color_mode == "gray":
                clamped = max(0, min(255, int(value)))
                fill = f"rgb({clamped},{clamped},{clamped})"
            else:
                ratio = 0.0 if max_error <= 0 else value / max_error
                fill = interpolate_rgb((255, 247, 237), (185, 28, 28), ratio)
            canvas.rect(
                offset_x + col_index * grid_size,
                offset_y + row_index * grid_size,
                grid_size,
                grid_size,
                fill=fill,
            )

    canvas.rect(offset_x, offset_y, cols * grid_size, rows * grid_size, fill="none", stroke="#334155", stroke_width=1.1, rx=0)


def generate_image_outputs_svg(metrics: list[ImageProfileMetrics], output_path: Path) -> None:
    input_image = image_eval.build_test_image()
    exact_output = image_eval.box_blur_3x3(input_image, None)

    outputs = {}
    errors = {}
    for profile in image_eval.PROFILES:
        candidate = image_eval.box_blur_3x3(input_image, profile)
        outputs[profile.name] = candidate
        errors[profile.name] = [
            [abs(exact_output[row][col] - candidate[row][col]) for col in range(len(candidate[0]))]
            for row in range(len(candidate))
        ]

    metric_lookup = {metric.name: metric for metric in metrics}
    max_error = max(max(max(row) for row in grid) for grid in errors.values())

    width = 1120
    height = 620
    canvas = SvgCanvas(width, height)

    canvas.text(36, 42, "Image Output and Error Heatmap View", size=30, weight="700")
    canvas.text(
        36,
        72,
        "Synthetic 16x16 input, exact 3x3 blur reference, approximate outputs, and absolute-error heatmaps",
        size=15,
        fill="#475569",
    )

    top_y = 110
    bottom_y = 358
    lefts_top = [36, 250, 464, 678, 892]
    draw_pixel_panel(canvas, lefts_top[0], top_y, "Input Image", input_image, subtitle="16 x 16 synthetic grayscale")
    draw_pixel_panel(canvas, lefts_top[1], top_y, "Exact Blur", exact_output, subtitle="reference output")

    for index, profile_name in enumerate(("aggressive", "medium", "conservative"), start=2):
        metric = metric_lookup[profile_name]
        subtitle = f"{metric.alucsr_hex} | {metric.verdict}"
        draw_pixel_panel(canvas, lefts_top[index], top_y, f"{profile_name.title()} Blur", outputs[profile_name], subtitle=subtitle)

    lefts_bottom = [250, 464, 678]
    for left, profile_name in zip(lefts_bottom, ("aggressive", "medium", "conservative")):
        metric = metric_lookup[profile_name]
        subtitle = f"MAE {metric.mae:.3f} | Changed {metric.changed_percent:.2f}%"
        draw_pixel_panel(
            canvas,
            left,
            bottom_y,
            f"{profile_name.title()} |error|",
            errors[profile_name],
            color_mode="error",
            max_error=max_error,
            subtitle=subtitle,
        )

    legend_x = 914
    legend_y = 410
    canvas.rect(legend_x, legend_y, 180, 132, fill="#ffffff", stroke="#cbd5e1", stroke_width=1.2, rx=18)
    canvas.text(legend_x + 18, legend_y + 28, "Error Heatmap Legend", size=16, weight="700")
    for step in range(6):
        ratio = step / 5
        fill = interpolate_rgb((255, 247, 237), (185, 28, 28), ratio)
        canvas.rect(legend_x + 18 + step * 24, legend_y + 48, 24, 20, fill=fill)
    canvas.text(legend_x + 18, legend_y + 88, "0", size=12, fill="#334155")
    canvas.text(legend_x + 138, legend_y + 88, str(max_error), size=12, fill="#334155", anchor="end")
    canvas.text(legend_x + 18, legend_y + 112, "Darker red means larger absolute pixel error", size=11, fill="#64748b")

    canvas.save(output_path)


def write_visualization_data(
    exact_run: RunSummary,
    approx_run: RunSummary,
    threshold: ImageThreshold,
    metrics: list[ImageProfileMetrics],
    output_path: Path,
) -> None:
    payload = {
        "exact_run": {
            "mode": exact_run.mode,
            "log_dir": exact_run.log_dir,
            "timeout_s": exact_run.timeout_s,
            "csr_summary": exact_run.csr_summary,
            "passed": exact_run.passed,
            "failed": exact_run.failed,
            "skipped": exact_run.skipped,
            "cases": {label: asdict(case) for label, case in exact_run.cases.items()},
        },
        "approx_run": {
            "mode": approx_run.mode,
            "log_dir": approx_run.log_dir,
            "timeout_s": approx_run.timeout_s,
            "csr_summary": approx_run.csr_summary,
            "passed": approx_run.passed,
            "failed": approx_run.failed,
            "skipped": approx_run.skipped,
            "cases": {label: asdict(case) for label, case in approx_run.cases.items()},
        },
        "image_threshold": asdict(threshold),
        "image_metrics": [asdict(metric) for metric in metrics],
    }
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate report-ready SVG visualizations from retained phoeniX regression logs."
    )
    parser.add_argument("--exact-dir", type=Path, default=DEFAULT_EXACT_DIR, help="Directory containing the exact-mode summary.txt")
    parser.add_argument("--approx-dir", type=Path, default=DEFAULT_APPROX_DIR, help="Directory containing the approx-mode summary.txt")
    parser.add_argument("--image-log", type=Path, default=DEFAULT_IMAGE_LOG, help="Host-side image approximation log")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for generated SVG outputs")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    exact_run = parse_summary(args.exact_dir / "summary.txt")
    approx_run = parse_summary(args.approx_dir / "summary.txt")
    threshold, metrics = parse_image_metrics(args.image_log)

    generate_regression_matrix_svg(exact_run, approx_run, output_dir / "regression_mode_matrix.svg")
    generate_cycles_svg(exact_run, approx_run, output_dir / "regression_cycles.svg")
    generate_image_metrics_svg(threshold, metrics, output_dir / "image_metrics_dashboard.svg")
    generate_image_outputs_svg(metrics, output_dir / "image_outputs.svg")
    write_visualization_data(exact_run, approx_run, threshold, metrics, output_dir / "visualization_data.json")

    print(f"Generated visualizations in: {output_dir}")


if __name__ == "__main__":
    main()
