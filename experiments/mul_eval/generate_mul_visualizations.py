#!/usr/bin/env python3
"""Generate visualization figures for multiplier error-tolerance results.

The script intentionally keeps dependencies light. It writes SVG charts with the
standard library, then tries to convert them to PNG through common local tools.
When no PNG renderer is available, it writes a small PNG note so downstream
document paths remain stable without fabricating chart data.
"""

import argparse
import csv
import html
import json
import math
import shutil
import struct
import subprocess
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS = ROOT / "experiments" / "mul_eval" / "results"
DEFAULT_FIGURES = DEFAULT_RESULTS / "figures"
DEFAULT_DOC_FIGURES = ROOT / "Documents" / "bishe" / "visualizations_mul"
DEFAULT_REPORT = DEFAULT_RESULTS / "mul_visualization_report.md"
DEFAULT_DOC_REPORT = ROOT / "Documents" / "bishe" / "SHA-MUL误差容忍性可视化对比说明.md"

BENCHMARK_ORDER = ["exhaustive8", "random32_uniform32", "random32_small12", "random32_image_like"]
DESIGN_ORDER = ["original", "threshold_sha"]
DESIGN_LABELS = {
    "original": "Original Approx MUL",
    "sha": "Threshold Half-fill SHA-MUL",
    "threshold_sha": "Threshold Half-fill SHA-MUL",
}

COLORS = {
    "original": "#1f77b4",
    "sha": "#ff7f0e",
    "threshold_sha": "#ff7f0e",
    "positive_error_ratio": "#1f77b4",
    "negative_error_ratio": "#ff7f0e",
    "zero_error_ratio": "#2ca02c",
    "PASS": "#2ca02c",
    "FAIL": "#d62728",
    "TIMEOUT": "#ff7f0e",
    "SKIPPED": "#7f7f7f",
    "MISSING": "#c7c7c7",
}


def warn(warnings, message):
    warnings.append(message)
    print("WARNING: %s" % message)


def ensure_dirs(*paths):
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def read_csv(path, warnings, required=False):
    if not path.exists():
        msg = "missing input file: %s" % path
        if required:
            warn(warnings, msg)
        else:
            warn(warnings, msg)
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_json(path, warnings):
    if not path.exists():
        warn(warnings, "missing input file: %s" % path)
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        warn(warnings, "failed to read JSON %s: %s" % (path, exc))
        return {}


def parse_float(value, default=None):
    if value is None or value == "":
        return default
    try:
        return float(value)
    except ValueError:
        return default


def esc(text):
    return html.escape(str(text), quote=True)


def nice_label(benchmark):
    return benchmark.replace("random32_", "r32_")


def log10_value(value):
    value = max(float(value), 1e-30)
    return math.log10(value)


def svg_canvas(width, height, body):
    return """<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">
<rect x="0" y="0" width="%d" height="%d" fill="white"/>
%s
</svg>
""" % (width, height, width, height, width, height, body)


def text(x, y, value, size=12, anchor="middle", weight="normal", rotate=None):
    transform = ""
    if rotate is not None:
        transform = ' transform="rotate(%s %s %s)"' % (rotate, x, y)
    return '<text x="%.2f" y="%.2f" font-family="Arial, sans-serif" font-size="%d" font-weight="%s" text-anchor="%s"%s>%s</text>' % (
        x,
        y,
        size,
        weight,
        anchor,
        transform,
        esc(value),
    )


def line(x1, y1, x2, y2, color="#333333", width=1):
    return '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%s"/>' % (
        x1,
        y1,
        x2,
        y2,
        color,
        width,
    )


def rect(x, y, width, height, fill, stroke="none"):
    return '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" stroke="%s"/>' % (
        x,
        y,
        max(width, 0),
        max(height, 0),
        fill,
        stroke,
    )


def render_legend(x, y, items):
    parts = []
    cursor = x
    for label, color in items:
        parts.append(rect(cursor, y - 10, 12, 12, color, "#333333"))
        parts.append(text(cursor + 18, y, label, 11, anchor="start"))
        cursor += max(170, len(label) * 7 + 30)
    return "\n".join(parts)


def no_data_svg(title, lines):
    body = [
        text(450, 70, title, 22, weight="bold"),
        rect(80, 110, 740, 260, "#f7f7f7", "#999999"),
    ]
    y = 165
    for line_text in lines:
        body.append(text(450, y, line_text, 16))
        y += 34
    return svg_canvas(900, 440, "\n".join(body))


def grouped_bar_svg(title, rows, metrics, y_log=True):
    panel_w = 900
    panel_h = 255
    width = panel_w
    height = 80 + panel_h * len(metrics) + 55
    parts = [text(width / 2, 35, title, 22, weight="bold")]
    parts.append(render_legend(125, 62, [(DESIGN_LABELS[d], COLORS[d]) for d in DESIGN_ORDER]))

    for panel_idx, metric in enumerate(metrics):
        top = 80 + panel_idx * panel_h
        left = 105
        right = 35
        bottom = 58
        chart_w = width - left - right
        chart_h = panel_h - bottom - 35
        values = []
        for benchmark in BENCHMARK_ORDER:
            for design in DESIGN_ORDER:
                row = rows.get((benchmark, design))
                if row:
                    val = parse_float(row.get(metric))
                    if val is not None:
                        values.append(val)
        if not values:
            parts.append(text(width / 2, top + 90, "%s: MISSING" % metric, 14))
            continue

        if y_log:
            scaled_values = [log10_value(v) for v in values if v > 0]
            ymin = math.floor(min(scaled_values))
            ymax = math.ceil(max(scaled_values))
            if ymin == ymax:
                ymax += 1
            scale = lambda v, ymin=ymin, ymax=ymax: (log10_value(v) - ymin) / float(ymax - ymin)
            y_label = "%s (log10 scale)" % metric
            tick_values = [ymin, ymax]
            tick_labels = ["1e%d" % ymin, "1e%d" % ymax]
        else:
            ymax = max(values)
            if ymax == 0:
                ymax = 1.0
            scale = lambda v, ymax=ymax: float(v) / ymax
            y_label = metric
            tick_values = [0, ymax]
            tick_labels = ["0", "%.3g" % ymax]

        x0 = left
        y0 = top + chart_h
        parts.append(text(26, top + chart_h / 2, y_label, 12, rotate=-90))
        parts.append(line(x0, top, x0, y0))
        parts.append(line(x0, y0, width - right, y0))
        for tv, tl in zip(tick_values, tick_labels):
            if y_log:
                ratio = (tv - ymin) / float(ymax - ymin)
            else:
                ratio = tv / float(ymax)
            ty = y0 - ratio * chart_h
            parts.append(line(x0 - 5, ty, x0, ty))
            parts.append(text(x0 - 10, ty + 4, tl, 10, anchor="end"))

        group_w = chart_w / len(BENCHMARK_ORDER)
        bar_w = min(34, group_w / 5)
        for b_idx, benchmark in enumerate(BENCHMARK_ORDER):
            gx = left + b_idx * group_w + group_w / 2
            for d_idx, design in enumerate(DESIGN_ORDER):
                row = rows.get((benchmark, design))
                if not row:
                    continue
                val = parse_float(row.get(metric))
                if val is None:
                    continue
                ratio = max(0.0, min(1.0, scale(val)))
                bh = ratio * chart_h
                bx = gx + (d_idx - ((len(DESIGN_ORDER) - 1) / 2.0)) * (bar_w + 5)
                parts.append(rect(bx, y0 - bh, bar_w, bh, COLORS[design]))
            parts.append(text(gx, y0 + 16, nice_label(benchmark), 10, rotate=-18))
        parts.append(text(width / 2, top + panel_h - 5, "Benchmark", 12))

    return svg_canvas(width, height, "\n".join(parts))


def sign_ratio_svg(rows):
    width = 1100
    height = 600
    left = 90
    top = 80
    chart_w = width - left - 40
    chart_h = 390
    y0 = top + chart_h
    parts = [
        text(width / 2, 35, "Multiplier error sign ratio", 22, weight="bold"),
        render_legend(
            135,
            62,
            [
                ("positive_error_ratio", COLORS["positive_error_ratio"]),
                ("negative_error_ratio", COLORS["negative_error_ratio"]),
                ("zero_error_ratio", COLORS["zero_error_ratio"]),
            ],
        ),
        text(24, top + chart_h / 2, "Ratio", 12, rotate=-90),
        line(left, top, left, y0),
        line(left, y0, left + chart_w, y0),
    ]
    for ratio in (0.0, 0.5, 1.0):
        ty = y0 - ratio * chart_h
        parts.append(line(left - 5, ty, left, ty))
        parts.append(text(left - 10, ty + 4, "%.1f" % ratio, 10, anchor="end"))

    combos = []
    for benchmark in BENCHMARK_ORDER:
        for design in DESIGN_ORDER:
            if (benchmark, design) in rows:
                combos.append((benchmark, design))
    if not combos:
        return no_data_svg("Multiplier error sign ratio", ["MISSING: no device-level summary rows"])

    group_w = chart_w / len(combos)
    bar_w = min(48, group_w * 0.62)
    for idx, (benchmark, design) in enumerate(combos):
        row = rows[(benchmark, design)]
        x = left + idx * group_w + group_w / 2 - bar_w / 2
        cursor_y = y0
        for key in ("negative_error_ratio", "positive_error_ratio", "zero_error_ratio"):
            val = parse_float(row.get(key), 0.0)
            h = val * chart_h
            cursor_y -= h
            parts.append(rect(x, cursor_y, bar_w, h, COLORS[key], "#333333"))
        label = "%s\\n%s" % (nice_label(benchmark), {"original": "orig", "threshold_sha": "thr"}.get(design, design))
        parts.append(text(x + bar_w / 2, y0 + 18, label.replace("\\n", " "), 9, rotate=-34))

    return svg_canvas(width, height, "\n".join(parts))


def image_quality_svg(rows):
    ok_rows = [r for r in rows if r.get("status", "OK") == "OK"]
    if not ok_rows:
        notes = sorted(set(r.get("notes", "") for r in rows if r.get("notes")))
        if not notes:
            notes = ["Image benchmark data is MISSING or SKIPPED."]
        return no_data_svg("Image workload quality comparison", ["SKIPPED: no OK image rows"] + notes[:4]), False

    metrics = ["MAE", "PSNR", "SSIM", "MaxAE"]
    tasks = []
    for row in ok_rows:
        key = "%s:%s" % (row.get("task", ""), row.get("image", ""))
        if key not in tasks:
            tasks.append(key)
    data = {}
    for row in ok_rows:
        task_key = "%s:%s" % (row.get("task", ""), row.get("image", ""))
        data[(task_key, row.get("design", ""))] = row

    width = 1000
    panel_h = 235
    height = 80 + panel_h * len(metrics) + 40
    parts = [text(width / 2, 35, "Image workload quality comparison", 22, weight="bold")]
    parts.append(render_legend(140, 62, [(DESIGN_LABELS[d], COLORS[d]) for d in DESIGN_ORDER]))
    for panel_idx, metric in enumerate(metrics):
        top = 80 + panel_idx * panel_h
        left = 100
        right = 35
        bottom = 58
        chart_w = width - left - right
        chart_h = panel_h - bottom - 30
        values = []
        for task in tasks:
            for design in DESIGN_ORDER:
                row = data.get((task, design))
                if row:
                    val = parse_float(row.get(metric))
                    if val is not None:
                        values.append(val)
        ymax = max(values) if values else 1.0
        if ymax == 0:
            ymax = 1.0
        x0 = left
        y0 = top + chart_h
        parts.append(text(30, top + chart_h / 2, metric, 12, rotate=-90))
        parts.append(line(x0, top, x0, y0))
        parts.append(line(x0, y0, width - right, y0))
        parts.append(text(x0 - 10, top + 4, "%.3g" % ymax, 10, anchor="end"))
        group_w = chart_w / max(1, len(tasks))
        bar_w = min(28, group_w / 5)
        for t_idx, task in enumerate(tasks):
            gx = left + t_idx * group_w + group_w / 2
            for d_idx, design in enumerate(DESIGN_ORDER):
                row = data.get((task, design))
                if not row:
                    continue
                val = parse_float(row.get(metric))
                if val is None:
                    continue
                bh = (val / ymax) * chart_h
                bx = gx + (d_idx - ((len(DESIGN_ORDER) - 1) / 2.0)) * (bar_w + 5)
                parts.append(rect(bx, y0 - bh, bar_w, bh, COLORS[design]))
            parts.append(text(gx, y0 + 16, task[:24], 9, rotate=-18))
    return svg_canvas(width, height, "\n".join(parts)), True


def program_matrix_svg(rows):
    if not rows:
        return no_data_svg("Program stability matrix", ["MISSING: program_stability_summary.csv"])
    programs = []
    modes = []
    data = {}
    for row in rows:
        program = row.get("program", "")
        mode = row.get("mode", "")
        if program not in programs:
            programs.append(program)
        if mode not in modes:
            modes.append(mode)
        data[(program, mode)] = row.get("status", "MISSING")
    modes = [m for m in ("exact", "sha_mul") if m in modes] + [m for m in modes if m not in ("exact", "sha_mul")]

    cell_w = 155
    cell_h = 38
    left = 235
    top = 95
    width = left + cell_w * len(modes) + 90
    height = top + cell_h * len(programs) + 105
    parts = [text(width / 2, 35, "Program stability matrix", 22, weight="bold")]
    parts.append(render_legend(90, 62, [(s, COLORS[s]) for s in ("PASS", "FAIL", "TIMEOUT", "SKIPPED")]))
    for idx, mode in enumerate(modes):
        parts.append(text(left + idx * cell_w + cell_w / 2, top - 18, mode, 13, weight="bold"))
    for p_idx, program in enumerate(programs):
        y = top + p_idx * cell_h
        parts.append(text(left - 12, y + 24, program, 12, anchor="end"))
        for m_idx, mode in enumerate(modes):
            status = data.get((program, mode), "MISSING")
            color = COLORS.get(status, COLORS["MISSING"])
            x = left + m_idx * cell_w
            parts.append(rect(x, y, cell_w - 4, cell_h - 4, color, "#333333"))
            parts.append(text(x + cell_w / 2 - 2, y + 23, status, 11, weight="bold"))
    return svg_canvas(width, height, "\n".join(parts))


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def write_png_note(path, title):
    width, height = 900, 300
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            if 24 <= x < width - 24 and 24 <= y < height - 24:
                color = (248, 248, 248)
            else:
                color = (230, 230, 230)
            row.extend(color)
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)
    payload = b"\x89PNG\r\n\x1a\n"
    payload += png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    payload += png_chunk(b"tEXt", ("Title\x00%s; see SVG chart for plotted data" % title).encode("latin-1", "replace"))
    payload += png_chunk(b"IDAT", zlib.compress(raw, 9))
    payload += png_chunk(b"IEND", b"")
    path.write_bytes(payload)


def convert_svg_to_png(svg_path, png_path):
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        subprocess.check_call([rsvg, "-o", str(png_path), str(svg_path)])
        return "rsvg-convert"
    magick = shutil.which("magick")
    if magick:
        subprocess.check_call([magick, str(svg_path), str(png_path)])
        return "magick"
    convert = shutil.which("convert")
    if convert:
        subprocess.check_call([convert, str(svg_path), str(png_path)])
        return "convert"
    inkscape = shutil.which("inkscape")
    if inkscape:
        subprocess.check_call([inkscape, str(svg_path), "--export-filename=%s" % png_path])
        return "inkscape"
    return None


def save_figure(name, svg, out_dir, doc_out, warnings, generated, title):
    svg_path = out_dir / ("%s.svg" % name)
    png_path = out_dir / ("%s.png" % name)
    doc_svg_path = doc_out / svg_path.name
    doc_png_path = doc_out / png_path.name
    svg_path.write_text(svg, encoding="utf-8")
    doc_svg_path.write_text(svg, encoding="utf-8")
    generated.append(str(svg_path.relative_to(ROOT)))
    generated.append(str(doc_svg_path.relative_to(ROOT)))

    converter = convert_svg_to_png(svg_path, png_path)
    if converter:
        shutil.copy2(png_path, doc_png_path)
        generated.append(str(png_path.relative_to(ROOT)))
        generated.append(str(doc_png_path.relative_to(ROOT)))
    else:
        write_png_note(png_path, title)
        write_png_note(doc_png_path, title)
        generated.append(str(png_path.relative_to(ROOT)))
        generated.append(str(doc_png_path.relative_to(ROOT)))
        warn(warnings, "no SVG-to-PNG renderer found; wrote PNG note placeholder for %s" % name)


def write_note_markdown(name, out_dir, doc_out, lines, generated):
    content = "# %s\n\n%s\n" % (name, "\n".join("- %s" % line for line in lines))
    for base in (out_dir, doc_out):
        path = base / ("%s.md" % name)
        path.write_text(content, encoding="utf-8")
        generated.append(str(path.relative_to(ROOT)))


def save_matplotlib_figure(fig, name, out_dir, doc_out, generated):
    svg_path = out_dir / ("%s.svg" % name)
    png_path = out_dir / ("%s.png" % name)
    doc_svg_path = doc_out / svg_path.name
    doc_png_path = doc_out / png_path.name
    fig.savefig(svg_path, bbox_inches="tight")
    fig.savefig(png_path, dpi=150, bbox_inches="tight")
    shutil.copy2(svg_path, doc_svg_path)
    shutil.copy2(png_path, doc_png_path)
    generated.extend([
        str(svg_path.relative_to(ROOT)),
        str(doc_svg_path.relative_to(ROOT)),
        str(png_path.relative_to(ROOT)),
        str(doc_png_path.relative_to(ROOT)),
    ])


def generate_matplotlib_figures(compare_rows_raw, image_rows, program_rows, out_dir, doc_out, generated):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    compare = {(row.get("benchmark"), row.get("design")): row for row in compare_rows_raw}
    x = list(range(len(BENCHMARK_ORDER)))
    width = 0.24
    offsets = {
        design: (idx - ((len(DESIGN_ORDER) - 1) / 2.0)) * width
        for idx, design in enumerate(DESIGN_ORDER)
    }

    if compare:
        fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
        for ax, metric in zip(axes, ("MAE", "MaxAE", "NMED")):
            for design in DESIGN_ORDER:
                offset = offsets[design]
                values = [parse_float(compare.get((bench, design), {}).get(metric), 0.0) for bench in BENCHMARK_ORDER]
                ax.bar([i + offset for i in x], values, width, label=DESIGN_LABELS[design])
            ax.set_yscale("log")
            ax.set_ylabel(metric)
            ax.grid(axis="y", alpha=0.25)
        axes[0].set_title("Multiplier error metric comparison")
        axes[-1].set_xticks(x)
        axes[-1].set_xticklabels(BENCHMARK_ORDER, rotation=20, ha="right")
        axes[0].legend()
        save_matplotlib_figure(fig, "mul_error_metrics_compare", out_dir, doc_out, generated)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(10, 4.5))
        for design in DESIGN_ORDER:
            offset = offsets[design]
            values = [parse_float(compare.get((bench, design), {}).get("NMED"), 0.0) for bench in BENCHMARK_ORDER]
            ax.bar([i + offset for i in x], values, width, label=DESIGN_LABELS[design])
        ax.set_yscale("log")
        ax.set_title("NMED comparison across benchmarks")
        ax.set_ylabel("NMED")
        ax.set_xticks(x)
        ax.set_xticklabels(BENCHMARK_ORDER, rotation=20, ha="right")
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        save_matplotlib_figure(fig, "mul_nmed_compare", out_dir, doc_out, generated)
        plt.close(fig)

        combos = [(bench, design) for bench in BENCHMARK_ORDER for design in DESIGN_ORDER if (bench, design) in compare]
        labels = ["%s\n%s" % (nice_label(bench), {"original": "orig", "threshold_sha": "thr"}.get(design, design)) for bench, design in combos]
        fig, ax = plt.subplots(figsize=(12, 5))
        bottom = [0.0] * len(combos)
        for key in ("negative_error_ratio", "positive_error_ratio", "zero_error_ratio"):
            values = [parse_float(compare[(bench, design)].get(key), 0.0) for bench, design in combos]
            ax.bar(range(len(combos)), values, bottom=bottom, label=key)
            bottom = [b + v for b, v in zip(bottom, values)]
        ax.set_ylim(0, 1.0)
        ax.set_ylabel("Ratio")
        ax.set_title("Multiplier error sign ratio")
        ax.set_xticks(range(len(combos)))
        ax.set_xticklabels(labels, rotation=35, ha="right")
        ax.legend()
        save_matplotlib_figure(fig, "mul_error_sign_ratio", out_dir, doc_out, generated)
        plt.close(fig)
    else:
        for name, title in (
            ("mul_error_metrics_compare", "Multiplier error metric comparison"),
            ("mul_nmed_compare", "NMED comparison across benchmarks"),
            ("mul_error_sign_ratio", "Multiplier error sign ratio"),
        ):
            fig, ax = plt.subplots(figsize=(8, 3))
            ax.axis("off")
            ax.text(0.5, 0.5, "MISSING: mul_error_compare_summary.csv", ha="center", va="center")
            ax.set_title(title)
            save_matplotlib_figure(fig, name, out_dir, doc_out, generated)
            plt.close(fig)

    ok_images = [row for row in image_rows if row.get("status") == "OK"]
    if ok_images:
        metrics = ["MAE", "PSNR", "SSIM", "MaxAE"]
        image_keys = []
        data = {}
        for row in ok_images:
            key = "%s:%s" % (row.get("task", ""), row.get("image", ""))
            if key not in image_keys:
                image_keys.append(key)
            data[(key, row.get("design", ""))] = row
        fig, axes = plt.subplots(2, 2, figsize=(13, 8))
        for ax, metric in zip(axes.flatten(), metrics):
            for design in DESIGN_ORDER:
                offset = offsets[design]
                values = [parse_float(data.get((key, design), {}).get(metric), 0.0) for key in image_keys]
                ax.bar([i + offset for i in range(len(image_keys))], values, width, label=DESIGN_LABELS[design])
            ax.set_title(metric)
            ax.grid(axis="y", alpha=0.25)
            ax.set_xticks(range(len(image_keys)))
            ax.set_xticklabels(image_keys, rotation=35, ha="right", fontsize=8)
        axes.flatten()[0].legend()
        fig.suptitle("Image workload quality comparison")
        save_matplotlib_figure(fig, "mul_image_quality_compare", out_dir, doc_out, generated)
        plt.close(fig)
    else:
        fig, ax = plt.subplots(figsize=(8, 3))
        ax.axis("off")
        ax.text(0.5, 0.5, "SKIPPED: no OK image benchmark rows", ha="center", va="center")
        ax.set_title("Image workload quality comparison")
        save_matplotlib_figure(fig, "mul_image_quality_compare", out_dir, doc_out, generated)
        plt.close(fig)

    if program_rows:
        programs = []
        modes = []
        status_map = {"PASS": 0, "FAIL": 1, "TIMEOUT": 2, "SKIPPED": 3, "MISSING": 4}
        colors = ["#2ca02c", "#d62728", "#ff7f0e", "#7f7f7f", "#c7c7c7"]
        data = {}
        for row in program_rows:
            program = row.get("program", "")
            mode = row.get("mode", "")
            if program not in programs:
                programs.append(program)
            if mode not in modes:
                modes.append(mode)
            data[(program, mode)] = row.get("status", "MISSING")
        modes = [m for m in ("exact", "sha_mul") if m in modes] + [m for m in modes if m not in ("exact", "sha_mul")]
        matrix = [[status_map.get(data.get((program, mode), "MISSING"), 4) for mode in modes] for program in programs]
        fig, ax = plt.subplots(figsize=(6, max(4, 0.45 * len(programs))))
        ax.imshow(matrix, cmap=ListedColormap(colors), vmin=0, vmax=4)
        ax.set_xticks(range(len(modes)))
        ax.set_xticklabels(modes)
        ax.set_yticks(range(len(programs)))
        ax.set_yticklabels(programs)
        for y, program in enumerate(programs):
            for x_idx, mode in enumerate(modes):
                ax.text(x_idx, y, data.get((program, mode), "MISSING"), ha="center", va="center", fontsize=8)
        ax.set_title("Program stability matrix")
        save_matplotlib_figure(fig, "mul_program_stability_matrix", out_dir, doc_out, generated)
        plt.close(fig)
    else:
        fig, ax = plt.subplots(figsize=(8, 3))
        ax.axis("off")
        ax.text(0.5, 0.5, "MISSING: program_stability_summary.csv", ha="center", va="center")
        ax.set_title("Program stability matrix")
        save_matplotlib_figure(fig, "mul_program_stability_matrix", out_dir, doc_out, generated)
        plt.close(fig)


def markdown_table(rows, fields):
    lines = ["| " + " | ".join(fields) + " |", "| " + " | ".join(["---"] * len(fields)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(field, "")) for field in fields) + " |")
    return "\n".join(lines)


def generate_report(
    report_path,
    doc_report_path,
    generated,
    warnings,
    compare_rows,
    image_rows,
    program_rows,
    image_has_ok,
):
    designs = sorted(set(r.get("design") for r in compare_rows if r.get("design") in DESIGN_ORDER))
    benchmarks_by_design = {}
    for row in compare_rows:
        if row.get("design") not in DESIGN_ORDER:
            continue
        benchmarks_by_design.setdefault(row.get("design"), set()).add(row.get("benchmark"))
    direct_compare = (
        "original" in benchmarks_by_design
        and "threshold_sha" in benchmarks_by_design
        and bool(benchmarks_by_design["original"] & benchmarks_by_design["threshold_sha"])
    )
    exact_rows = [r for r in program_rows if r.get("mode") == "exact"]
    exact_all_timeout = bool(exact_rows) and all(r.get("status") == "TIMEOUT" for r in exact_rows)

    if not compare_rows:
        device_note = "器件级对比数据缺失，不能进行 Original Approx MUL 与 SHA-MUL 直接比较。"
    elif not direct_compare:
        device_note = "当前仅完成单侧误差统计，原有乘法器或 SHA-MUL 对比数据待补充。"
    else:
        device_note = "Original Approx MUL 与 Threshold Half-fill SHA-MUL 已具有同输入统计结果，可进行直接误差对比。LPQ-SHA-MUL 已归档，不再作为后续默认比较对象。"

    if not image_rows:
        image_note = "图像 benchmark 数据缺失。"
    elif not image_has_ok:
        image_note = "图像 benchmark 当前为 SKIPPED，图像应用级评价尚未完成。"
    else:
        image_note = "图像 benchmark 存在 OK 行，可比较图像任务质量指标。"

    if not program_rows:
        program_note = "程序稳定性数据缺失。"
    elif exact_all_timeout:
        program_note = "exact 模式在当前仿真环境下均 TIMEOUT，程序稳定性对比未形成有效结论。"
    else:
        program_note = "程序稳定性数据存在，可按 PASS/FAIL/TIMEOUT/SKIPPED 逐项分析。"

    image_ok_rows = [row for row in image_rows if row.get("status") == "OK"]
    image_sources = sorted(set(row.get("source", "") for row in image_ok_rows if row.get("source")))
    image_summary_rows = []
    for task in sorted(set(row.get("task", "") for row in image_ok_rows)):
        for design in DESIGN_ORDER:
            rows = [row for row in image_ok_rows if row.get("task") == task and row.get("design") == design]
            if not rows:
                continue
            psnr_values = [parse_float(row.get("PSNR")) for row in rows if row.get("PSNR") != "inf"]
            image_summary_rows.append({
                "task": task,
                "design": DESIGN_LABELS[design],
                "avg_MAE": "%.6g" % (sum(parse_float(row.get("MAE"), 0.0) for row in rows) / len(rows)),
                "avg_PSNR": "inf" if not psnr_values else "%.6g" % (sum(psnr_values) / len(psnr_values)),
                "avg_SSIM": "%.6g" % (sum(parse_float(row.get("SSIM"), 0.0) for row in rows) / len(rows)),
                "MaxAE": max(int(float(row.get("MaxAE", 0))) for row in rows),
            })
    if image_summary_rows:
        image_metric_table = markdown_table(image_summary_rows, ["task", "design", "avg_MAE", "avg_PSNR", "avg_SSIM", "MaxAE"])
    else:
        image_metric_table = "| task | design | avg_MAE | avg_PSNR | avg_SSIM | MaxAE |\n|---|---|---:|---:|---:|---:|\n| SKIPPED |  |  |  |  |  |"

    conclusion = []
    if direct_compare:
        conclusion.append("器件级统计支持二者在相同输入集合上的直接误差对比。")
    else:
        conclusion.append("当前不应写 SHA-MUL 优于原有乘法器，因为缺少完整同输入对比数据。")
    if not image_has_ok:
        conclusion.append("由于图像 benchmark 未完成，不应写应用级误差已经可接受。")
    elif "synthetic_fallback" in image_sources:
        conclusion.append("图像 benchmark 当前使用 synthetic fallback，只能说明流程已跑通；正式应用级结论仍建议使用 USC-SIPI 或 Kodak 图像集补充。")
        conclusion.append("当前 synthetic 图像结果中 SHA-MUL 的 PSNR/SSIM 较低，不宜直接声称图像应用级误差已经可接受。")
    if exact_all_timeout:
        conclusion.append("由于 exact 模式也 TIMEOUT，不应归因于 SHA-MUL 导致程序失败。")

    content = """# SHA-MUL 误差容忍性可视化对比说明

## 1. 可视化目的

本报告将乘法器误差容忍性评估结果整理为论文可引用图表，重点对比 `Original Approx MUL` 与当前有效 SHA-MUL 设计在器件级误差、误差方向、图像任务质量和程序稳定性上的表现。LPQ-SHA-MUL 作为历史归档设计，不再进入后续默认可视化比较。

## 2. 数据来源

- `experiments/mul_eval/results/mul_error_compare_summary.csv`
- `experiments/mul_eval/results/mul_error_compare_summary.json`
- `experiments/mul_eval/results/image_gaussian_summary.csv`
- `experiments/mul_eval/results/image_sobel_summary.csv`
- `experiments/mul_eval/results/program_stability_summary.csv`

检测到的器件级 design：{designs}

## 3. 图表文件列表

{generated_files}

## 4. 器件级误差对比说明

{device_note}

生成图：

- `mul_error_metrics_compare.svg/png`
- `mul_nmed_compare.svg/png`

## 5. NMED 对比说明

NMED 图用于展示不同输入分布下的归一化平均误差。若 Original 与 SHA-MUL 均存在同 benchmark 行，则该图可直接用于横向比较；若某设计缺失，则只能作为已有数据展示。

## 6. 误差方向比例说明

`mul_error_sign_ratio.svg/png` 展示 positive、negative、zero 三类误差比例，用于观察近似误差偏正、偏负或是否相对均衡。

## 7. 图像任务质量对比说明

{image_note}

图像数据源：{image_sources}

{image_metric_table}

如果图像任务为 `SKIPPED`，报告不作“应用级质量可接受”的结论。

## 8. 程序稳定性说明

{program_note}

程序稳定性图以矩阵形式展示 exact 与 sha_mul 模式下的状态，不把 exact 模式同样出现的问题归因于 SHA-MUL。

## 9. 当前数据缺失项与局限性

{warnings}

## 10. 可写入论文的结论建议

{conclusion}
""".format(
        designs=", ".join(DESIGN_LABELS.get(d, d) for d in designs) if designs else "MISSING",
        generated_files="\n".join("- `%s`" % item for item in generated),
        device_note=device_note,
        image_note=image_note,
        image_sources=", ".join(image_sources) if image_sources else "MISSING/SKIPPED",
        image_metric_table=image_metric_table,
        program_note=program_note,
        warnings="\n".join("- %s" % item for item in warnings) if warnings else "- 暂无脚本级 warning。",
        conclusion="\n".join("- %s" % item for item in conclusion),
    )
    report_path.write_text(content, encoding="utf-8")
    doc_report_path.write_text(content, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate multiplier evaluation visualization figures.")
    parser.add_argument("--results-dir", default=str(DEFAULT_RESULTS))
    parser.add_argument("--out-dir", default=str(DEFAULT_FIGURES))
    parser.add_argument("--doc-out", default=str(DEFAULT_DOC_FIGURES))
    args = parser.parse_args()

    results_dir = (ROOT / args.results_dir).resolve() if not Path(args.results_dir).is_absolute() else Path(args.results_dir)
    out_dir = (ROOT / args.out_dir).resolve() if not Path(args.out_dir).is_absolute() else Path(args.out_dir)
    doc_out = (ROOT / args.doc_out).resolve() if not Path(args.doc_out).is_absolute() else Path(args.doc_out)
    ensure_dirs(out_dir, doc_out, DEFAULT_REPORT.parent, DEFAULT_DOC_REPORT.parent)

    warnings = []
    generated = []

    matplotlib_available = True
    try:
        import matplotlib  # noqa: F401
    except Exception as exc:
        matplotlib_available = False
        warn(warnings, "matplotlib unavailable: %s; SVG charts are generated directly" % exc)

    read_json(results_dir / "mul_error_compare_summary.json", warnings)
    compare_rows_raw = [
        row for row in read_csv(results_dir / "mul_error_compare_summary.csv", warnings, required=True)
        if row.get("design") in DESIGN_ORDER
    ]
    compare_rows = {}
    for row in compare_rows_raw:
        benchmark = row.get("benchmark", "")
        design = row.get("design", "")
        if benchmark and design:
            compare_rows[(benchmark, design)] = row

    image_rows = []
    image_rows.extend(read_csv(results_dir / "image_gaussian_summary.csv", warnings))
    image_rows.extend(read_csv(results_dir / "image_sobel_summary.csv", warnings))
    image_rows = [row for row in image_rows if row.get("design") in DESIGN_ORDER]
    program_rows = read_csv(results_dir / "program_stability_summary.csv", warnings)

    if matplotlib_available:
        generate_matplotlib_figures(compare_rows_raw, image_rows, program_rows, out_dir, doc_out, generated)
        image_has_ok = any(row.get("status") == "OK" for row in image_rows)
        if not image_has_ok:
            write_note_markdown(
                "mul_image_quality_compare",
                out_dir,
                doc_out,
                ["Image benchmark is SKIPPED or MISSING; no application-level quality conclusion is drawn."],
                generated,
            )
        else:
            for base in (out_dir, doc_out):
                note_path = base / "mul_image_quality_compare.md"
                if note_path.exists():
                    note_path.unlink()
    elif compare_rows:
        save_figure(
            "mul_error_metrics_compare",
            grouped_bar_svg("Multiplier error metric comparison", compare_rows, ["MAE", "MaxAE", "NMED"], y_log=True),
            out_dir,
            doc_out,
            warnings,
            generated,
            "Multiplier error metric comparison",
        )
        save_figure(
            "mul_nmed_compare",
            grouped_bar_svg("NMED comparison across benchmarks", compare_rows, ["NMED"], y_log=True),
            out_dir,
            doc_out,
            warnings,
            generated,
            "NMED comparison across benchmarks",
        )
        save_figure(
            "mul_error_sign_ratio",
            sign_ratio_svg(compare_rows),
            out_dir,
            doc_out,
            warnings,
            generated,
            "Multiplier error sign ratio",
        )
    else:
        save_figure(
            "mul_error_metrics_compare",
            no_data_svg("Multiplier error metric comparison", ["MISSING: mul_error_compare_summary.csv"]),
            out_dir,
            doc_out,
            warnings,
            generated,
            "Multiplier error metric comparison",
        )
        save_figure(
            "mul_nmed_compare",
            no_data_svg("NMED comparison across benchmarks", ["MISSING: mul_error_compare_summary.csv"]),
            out_dir,
            doc_out,
            warnings,
            generated,
            "NMED comparison across benchmarks",
        )
        save_figure(
            "mul_error_sign_ratio",
            no_data_svg("Multiplier error sign ratio", ["MISSING: mul_error_compare_summary.csv"]),
            out_dir,
            doc_out,
            warnings,
            generated,
            "Multiplier error sign ratio",
        )

    if not matplotlib_available:
        image_svg, image_has_ok = image_quality_svg(image_rows)
        save_figure(
            "mul_image_quality_compare",
            image_svg,
            out_dir,
            doc_out,
            warnings,
            generated,
            "Image workload quality comparison",
        )
        if not image_has_ok:
            write_note_markdown(
                "mul_image_quality_compare",
                out_dir,
                doc_out,
                ["Image benchmark is SKIPPED or MISSING; no application-level quality conclusion is drawn."],
                generated,
            )

        save_figure(
            "mul_program_stability_matrix",
            program_matrix_svg(program_rows),
            out_dir,
            doc_out,
            warnings,
            generated,
            "Program stability matrix",
        )

    generate_report(
        DEFAULT_REPORT,
        DEFAULT_DOC_REPORT,
        generated,
        warnings,
        compare_rows_raw,
        image_rows,
        program_rows,
        image_has_ok,
    )
    print("Wrote %s" % DEFAULT_REPORT.relative_to(ROOT))
    print("Wrote %s" % DEFAULT_DOC_REPORT.relative_to(ROOT))
    print("Visualization files generated under:")
    print("  %s" % out_dir.relative_to(ROOT))
    print("  %s" % doc_out.relative_to(ROOT))


if __name__ == "__main__":
    main()
