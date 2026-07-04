#!/usr/bin/env python3
"""Generate chapter-5 visualization assets for the thesis.

This script creates a small set of chapter-specific summary SVGs and exports
both the new SVGs and selected existing SVGs to PNG using librsvg.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import cairo
import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Rsvg


ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "Documents" / "bishe" / "visualizations_ch5"
PNG_DIR = OUT_DIR / "png"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def ensure_dirs() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PNG_DIR.mkdir(parents=True, exist_ok=True)


def summary_counts(path: Path) -> dict[str, int]:
    text = read_text(path)
    result = {}
    for key in ("Passed", "Failed", "Skipped"):
        match = re.search(rf"{key}:\s+(\d+)", text)
        if not match:
            raise RuntimeError(f"Could not parse {key} from {path}")
        result[key.lower()] = int(match.group(1))
    return result


def bubble_cycles(path: Path) -> int | None:
    text = read_text(path)
    match = re.search(r"EXECUTION FINISHED @\s+(\d+)", text)
    if match:
        return int(match.group(1))
    return None


def svg_text(
    x: float,
    y: float,
    text: str,
    size: int = 16,
    fill: str = "#0f172a",
    weight: str = "400",
    anchor: str = "start",
) -> str:
    safe = html.escape(text)
    return (
        f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" font-family="IBM Plex Sans, DejaVu Sans, Arial, sans-serif" '
        f'text-anchor="{anchor}">{safe}</text>'
    )


def svg_rect(
    x: float,
    y: float,
    w: float,
    h: float,
    fill: str = "#ffffff",
    stroke: str = "#cbd5e1",
    stroke_width: float = 1.2,
    rx: float = 18,
) -> str:
    return (
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}" rx="{rx:.2f}" />'
    )


def wrap_svg(width: int, height: int, body: list[str]) -> str:
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            f'<rect x="0" y="0" width="{width}" height="{height}" fill="#f8fafc" />',
            *body,
            "</svg>",
        ]
    )


def render_svg_to_png(svg_path: Path, png_path: Path) -> None:
    handle = Rsvg.Handle.new_from_file(str(svg_path))
    dims = handle.get_dimensions()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, dims.width, dims.height)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    handle.render_cairo(ctx)
    surface.write_to_png(str(png_path))


def write_svg(name: str, content: str) -> Path:
    path = OUT_DIR / name
    path.write_text(content, encoding="utf-8")
    return path


def export_existing_svg(src: Path) -> None:
    dst_svg = OUT_DIR / src.name
    dst_svg.write_text(read_text(src), encoding="utf-8")
    render_svg_to_png(dst_svg, PNG_DIR / (src.stem + ".png"))


def build_mode_switch_summary() -> Path:
    exact = summary_counts(ROOT / "test_logs" / "20260418_atmr_exact" / "summary.txt")
    seta = summary_counts(ROOT / "test_logs" / "20260418_seta_i7" / "summary.txt")
    safe = summary_counts(ROOT / "test_logs" / "20260418_atmr_safe" / "summary.txt")
    exact_cycles = bubble_cycles(ROOT / "test_logs" / "20260418_atmr_exact" / "sample_bubble_sort.log")
    seta_cycles = bubble_cycles(ROOT / "test_logs" / "20260418_seta_i7" / "sample_bubble_sort.log")
    safe_cycles = bubble_cycles(ROOT / "test_logs" / "20260418_atmr_safe" / "sample_bubble_sort.log")
    aggressive_cycles = bubble_cycles(ROOT / "test_logs" / "20260418_atmr_threshold" / "sample_bubble_sort.log")

    cards = [
        ("Exact", "alucsr=0", exact, f"PASS @ {exact_cycles} cycles", "#155e75"),
        ("SETA", "alucsr=0x3", seta, f"PASS @ {seta_cycles} cycles", "#0f766e"),
        ("ATMR Safe", "alucsr=0xFF080725", safe, f"PASS @ {safe_cycles} cycles", "#1d4ed8"),
        ("ATMR Aggressive", "alucsr=0x00080725", {"passed": 0, "failed": 1, "skipped": 0}, "bubble_sort timeout", "#d94841"),
    ]

    body = [
        svg_text(36, 42, "Chapter 5 Mode-Switch Validation Summary", 30, weight="700"),
        svg_text(
            36,
            72,
            "Representative CSR settings used in chapter-5 validation. Stable configurations keep the retained programs passing, while aggressive ATMR exposes the runtime boundary.",
            15,
            fill="#475569",
        ),
    ]

    x0 = 36
    y0 = 118
    card_w = 276
    card_h = 300
    gap = 20
    for idx, (title, csr, counts, cycle_text, accent) in enumerate(cards):
        x = x0 + idx * (card_w + gap)
        body.append(svg_rect(x, y0, card_w, card_h))
        body.append(svg_text(x + 20, y0 + 32, title, 22, weight="700"))
        body.append(svg_text(x + 20, y0 + 58, csr, 12, fill="#64748b"))
        body.append(svg_rect(x + 20, y0 + 80, 128, 28, fill=accent, stroke=accent, rx=10))
        body.append(svg_text(x + 84, y0 + 99, "MODE ACTIVE", 12, fill="#ffffff", weight="700", anchor="middle"))
        body.append(svg_text(x + 20, y0 + 140, "Pass / Fail / Skip", 12, fill="#64748b"))
        body.append(svg_text(x + card_w - 20, y0 + 140, f"{counts['passed']} / {counts['failed']} / {counts['skipped']}", 16, weight="700", anchor="end"))
        body.append(svg_text(x + 20, y0 + 174, "Representative program", 12, fill="#64748b"))
        body.append(svg_text(x + card_w - 20, y0 + 174, "bubble_sort", 14, weight="700", anchor="end"))
        body.append(svg_text(x + 20, y0 + 208, "Observed result", 12, fill="#64748b"))
        body.append(svg_text(x + card_w - 20, y0 + 208, cycle_text, 14, fill=accent, weight="700", anchor="end"))
        if title == "ATMR Aggressive":
            note = "Shows that lane mix and error strength matter, even when ATMR is enabled."
        elif title == "ATMR Safe":
            note = "1 accurate + CSA(conservative) + SETA remains stable in retained regression."
        elif title == "SETA":
            note = "ALU approximation is truly enabled while program-level stability is preserved."
        else:
            note = "Acts as the golden reference for the rest of chapter-5 comparisons."
        body.append(svg_text(x + 20, y0 + 248, note, 11, fill="#475569"))

    body.extend(
        [
            svg_rect(36, 452, 1148, 108, fill="#ffffff"),
            svg_text(56, 486, "Takeaway", 18, weight="700"),
            svg_text(56, 516, "1. CSR switching is not only syntactic: different values really activate exact, SETA, and ATMR paths.", 12, fill="#334155"),
            svg_text(56, 542, "2. Exact and SETA finish bubble_sort at 37818 cycles; safe ATMR finishes at 37820 cycles; aggressive ATMR times out.", 12, fill="#334155"),
            svg_text(56, 568, "3. The runtime boundary is therefore controlled jointly by circuit choice, threshold, and approximation strength.", 12, fill="#334155"),
        ]
    )
    return write_svg("ch5_mode_switch_summary.svg", wrap_svg(1220, 596, body))


def build_seta_unit_validation() -> Path:
    body = [
        svg_text(36, 42, "SETA Unit-Level Validation Coverage", 30, weight="700"),
        svg_text(
            36,
            72,
            "The SETA testbench checks path selection, arithmetic compatibility, and the paper-style i = 7 trigger behavior inside the ALU.",
            15,
            fill="#475569",
        ),
    ]

    panels = [
        ("Case A", "alucsr = 0", "Exact adder selected", "a=0x0000ffff, b=0x00000001", "sum = 0x00010000", "#155e75"),
        ("Case B", "alucsr = 0x1", "CSA path selected", "same arithmetic vector", "output differs from exact when approximation is active", "#d97706"),
        ("Case C", "alucsr = 0x3", "SETA path selected", "same arithmetic vector", "low-part approximation is observable", "#0f766e"),
        ("Case D", "trigger vector", "paper-style lower-fill check", "a=0x00000080, b=0x00000080", "trigger=1, lower_fill=0x7f, sum=0x000001ff", "#1d4ed8"),
    ]
    x0 = 36
    y0 = 120
    card_w = 560
    card_h = 164
    gap_x = 24
    gap_y = 24
    for idx, (case, ctrl, focus, vector, observed, accent) in enumerate(panels):
        row = idx // 2
        col = idx % 2
        x = x0 + col * (card_w + gap_x)
        y = y0 + row * (card_h + gap_y)
        body.append(svg_rect(x, y, card_w, card_h))
        body.append(svg_rect(x + 18, y + 18, 112, 28, fill=accent, stroke=accent, rx=10))
        body.append(svg_text(x + 74, y + 37, case, 12, fill="#ffffff", weight="700", anchor="middle"))
        body.append(svg_text(x + 150, y + 38, ctrl, 18, weight="700"))
        body.append(svg_text(x + 18, y + 74, "Validation focus", 12, fill="#64748b"))
        body.append(svg_text(x + 180, y + 74, focus, 14, weight="700"))
        body.append(svg_text(x + 18, y + 106, "Stimulus", 12, fill="#64748b"))
        body.append(svg_text(x + 180, y + 106, vector, 13, fill="#334155"))
        body.append(svg_text(x + 18, y + 138, "Observed result", 12, fill="#64748b"))
        body.append(svg_text(x + 180, y + 138, observed, 13, fill=accent, weight="700"))

    body.extend(
        [
            svg_rect(36, 500, 1148, 92, fill="#ffffff"),
            svg_text(56, 532, "Why this matters", 18, weight="700"),
            svg_text(56, 560, "The testbench confirms not only that SETA can be selected through CSR, but also that the final fixed parameter i = 7 is functionally exercised inside the RTL.", 12, fill="#334155"),
        ]
    )
    return write_svg("ch5_seta_unit_validation.svg", wrap_svg(1220, 620, body))


def build_atmr_unit_validation() -> Path:
    body = [
        svg_text(36, 42, "ATMR Unit-Level Validation Coverage", 30, weight="700"),
        svg_text(
            36,
            72,
            "The dedicated ATMR testbench covers exact majority, threshold-aware voting, strict fallback, and F-ATMR behavior under multiple lane mixes.",
            15,
            fill="#475569",
        ),
    ]

    rows = [
        ("Scenario 1", "0x00040605", "2 accurate + 1 SETA", "Exact majority is formed directly", "PASS", "#155e75"),
        ("Scenario 2", "0xFF080725", "1 accurate + CSA + SETA", "Reference lane + threshold voting is triggered", "PASS", "#0f766e"),
        ("Scenario 3", "strict = 1", "same mixed-lane vector", "No exact majority -> fallback to reference accurate lane", "PASS", "#1d4ed8"),
        ("Scenario 4", "F-ATMR", "3 approximate lanes", "Near-consensus uses approximate majority / median fallback", "PASS", "#d97706"),
    ]
    x = 36
    y = 126
    row_h = 108
    for idx, (name, csr, mix, behavior, verdict, accent) in enumerate(rows):
        yy = y + idx * (row_h + 18)
        body.append(svg_rect(x, yy, 1148, row_h))
        body.append(svg_rect(x + 18, yy + 18, 138, 28, fill=accent, stroke=accent, rx=10))
        body.append(svg_text(x + 87, yy + 37, name, 12, fill="#ffffff", weight="700", anchor="middle"))
        body.append(svg_text(x + 184, yy + 38, csr, 18, weight="700"))
        body.append(svg_text(x + 18, yy + 72, "Lane mix", 12, fill="#64748b"))
        body.append(svg_text(x + 126, yy + 72, mix, 13, fill="#334155"))
        body.append(svg_text(x + 430, yy + 72, "Expected voter behavior", 12, fill="#64748b"))
        body.append(svg_text(x + 640, yy + 72, behavior, 13, fill="#334155"))
        body.append(svg_text(x + 1040, yy + 72, verdict, 16, fill=accent, weight="700"))

    body.extend(
        [
            svg_rect(36, 616, 1148, 110, fill="#ffffff"),
            svg_text(56, 650, "Validated voter capabilities", 18, weight="700"),
            svg_text(56, 680, "1. exact majority first", 12, fill="#334155"),
            svg_text(56, 704, "2. threshold-aware reference voting", 12, fill="#334155"),
            svg_text(360, 680, "3. strict-mode fallback", 12, fill="#334155"),
            svg_text(360, 704, "4. F-ATMR approximate majority / median path", 12, fill="#334155"),
        ]
    )
    return write_svg("ch5_atmr_unit_validation.svg", wrap_svg(1220, 756, body))


def build_fault_injection_summary() -> Path:
    fault_log = read_text(ROOT / "test_logs" / "manual" / "atmr_fault_injection.log")
    body = [
        svg_text(36, 42, "Fault-Injection Results and Reliability Boundary", 30, weight="700"),
        svg_text(
            36,
            72,
            "Single-lane transient faults are injected with force/release at the voter inputs. The retained log shows successful masking in all tested one-fault cases and a clear failure boundary for coordinated double faults.",
            15,
            fill="#475569",
        ),
    ]

    cards = [
        ("Triple Accurate TMR", "lane0/lane1/lane2 single-bit flips", "healthy_out stays equal to voted_out", "#155e75"),
        ("Mixed ATMR", "a=1, b=2 -> exact sum 3", "single fault on any lane still votes to 3", "#0f766e"),
        ("F-ATMR", "a=1, b=2 -> approximate consensus", "single fault on any lane still votes to 3", "#1d4ed8"),
        ("Double-Fault Limit", "lane0/lane1 forced to 0xdeadbeef", "voted_out becomes 0xdeadbeef", "#d94841"),
    ]
    x0 = 36
    y0 = 122
    card_w = 276
    card_h = 228
    gap = 20
    for idx, (title, inject, outcome, accent) in enumerate(cards):
        x = x0 + idx * (card_w + gap)
        body.append(svg_rect(x, y0, card_w, card_h))
        body.append(svg_text(x + 20, y0 + 32, title, 20, weight="700"))
        body.append(svg_text(x + 20, y0 + 68, "Injection pattern", 12, fill="#64748b"))
        body.append(svg_text(x + 20, y0 + 92, inject, 13, fill="#334155"))
        body.append(svg_text(x + 20, y0 + 132, "Observed outcome", 12, fill="#64748b"))
        body.append(svg_text(x + 20, y0 + 156, outcome, 13, fill=accent, weight="700"))
        badge = "MASKED" if idx < 3 else "BOUNDARY"
        body.append(svg_rect(x + 20, y0 + 184, 114, 28, fill=accent, stroke=accent, rx=10))
        body.append(svg_text(x + 77, y0 + 203, badge, 12, fill="#ffffff", weight="700", anchor="middle"))

    body.append(svg_rect(36, 386, 1148, 176, fill="#ffffff"))
    body.append(svg_text(56, 420, "Log excerpt", 18, weight="700"))
    lines = [
        "[mixed_atmr_consensus] a=0x00000001 b=0x00000002 sum=0x00000003",
        "[mixed_atmr_lane2_fault] voted_out=0x00000003",
        "[fatmr_lane2_fault] voted_out=0x00000003",
        "[double_fault_limit] lane0/lane1 -> 0xdeadbeef, voted_out=0xdeadbeef",
        "ATMR fault injection test passed.",
    ]
    for i, line in enumerate(lines):
        body.append(svg_text(72, 456 + i * 24, line, 12, fill="#334155"))

    body.append(svg_rect(36, 592, 1148, 92, fill="#ffffff"))
    body.append(svg_text(56, 624, "Reliability interpretation", 18, weight="700"))
    body.append(svg_text(56, 652, "Current RTL has already demonstrated single-fault masking at the voter-input level, but it should still be described as a single-fault-tolerant design rather than a full multi-fault solution.", 12, fill="#334155"))
    return write_svg("ch5_fault_injection_summary.svg", wrap_svg(1220, 712, body))


def main() -> None:
    ensure_dirs()

    custom_svgs = [
        build_mode_switch_summary(),
        build_seta_unit_validation(),
        build_atmr_unit_validation(),
        build_fault_injection_summary(),
    ]
    for path in custom_svgs:
        render_svg_to_png(path, PNG_DIR / (path.stem + ".png"))

    existing = [
        ROOT / "Documents" / "bishe" / "visualizations_seta" / "seta_bubble_sort_focus.svg",
        ROOT / "Documents" / "bishe" / "visualizations_seta" / "seta_image_tradeoff.svg",
        ROOT / "Documents" / "bishe" / "visualizations_seta" / "seta_image_output_compare.svg",
        ROOT / "Documents" / "bishe" / "visualizations_seta" / "seta_trigger_sweep_tradeoff.svg",
        ROOT / "Documents" / "bishe" / "visualizations_seta" / "seta_phoenix_progress_gap.svg",
    ]
    for src in existing:
        export_existing_svg(src)

    manifest = {
        "custom": [p.name for p in custom_svgs],
        "exported_existing": [p.name for p in existing],
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote chapter-5 visualizations to {OUT_DIR}")


if __name__ == "__main__":
    main()
