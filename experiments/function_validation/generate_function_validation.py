#!/usr/bin/env python3
"""Run RTL function-validation benches and generate summary CSV, figures, and report."""

from __future__ import annotations

import csv
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "function_validation" / "results"
FIGURES_DIR = ROOT / "experiments" / "function_validation" / "figures"
REPORT_PATH = ROOT / "experiments" / "function_validation" / "function_validation_report.md"
SUMMARY_CSV = RESULTS_DIR / "function_validation_summary.csv"

FONT_REGULAR_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
]
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
]

GROUP_ORDER = [
    "CSR配置与模式切换",
    "运算单元功能验证",
    "ATMR故障屏蔽功能",
]

COLOR_PASS = "#5b9bd5"
COLOR_FAIL = "#ed7d31"
COLOR_SKIP = "#a5a5a5"
COLOR_GRID = "#d9e2f3"
COLOR_TEXT = "#1f2937"
COLOR_HEADER = "#ddebf7"
COLOR_MATRIX_PASS = "#9dc3e6"
COLOR_MATRIX_FAIL = "#f4b183"
COLOR_MATRIX_SKIP = "#d9d9d9"
COLOR_MATRIX_BLANK = "#f8f9fb"


@dataclass
class BenchRun:
    run_id: str
    label: str
    command: str
    expected_token: str
    log_path: Path


@dataclass
class BenchResult:
    run_id: str
    label: str
    command: str
    exit_code: int
    stdout: str
    expected_token_found: bool
    status: str
    log_path: Path


@dataclass
class ValidationRow:
    test_group: str
    test_name: str
    csr_config: str
    mode: str
    target_module: str
    expected_behavior: str
    bench_run_id: str
    pass_markers: tuple[str, ...] = ()
    fail_markers: tuple[str, ...] = ()
    notes: str = ""


def ensure_dirs() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = FONT_BOLD_CANDIDATES if bold else FONT_REGULAR_CANDIDATES
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    if hasattr(draw, "multiline_textbbox"):
        bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=4)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    lines = text.split("\n")
    widths = []
    heights = []
    for line in lines:
        width, height = draw.textsize(line, font=font)
        widths.append(width)
        heights.append(height)
    return max(widths or [0]), sum(heights) + max(0, len(lines) - 1) * 4


def draw_box(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float, float, float],
    fill: str,
    outline: str | None = None,
    radius: int = 0,
) -> None:
    if hasattr(draw, "rounded_rectangle") and radius > 0:
        draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline)
    else:
        draw.rectangle(xy, fill=fill, outline=outline)


def run_bench(run: BenchRun) -> BenchResult:
    completed = subprocess.run(
        run.command,
        shell=True,
        cwd=str(ROOT),
        text=True,
        capture_output=True,
    )
    stdout = completed.stdout + completed.stderr
    run.log_path.write_text(stdout)
    token_found = run.expected_token in stdout
    status = "PASS" if completed.returncode == 0 and token_found else "FAIL"
    return BenchResult(
        run_id=run.run_id,
        label=run.label,
        command=run.command,
        exit_code=completed.returncode,
        stdout=stdout,
        expected_token_found=token_found,
        status=status,
        log_path=run.log_path,
    )


def build_runs() -> list[BenchRun]:
    return [
        BenchRun(
            run_id="alu_seta_base",
            label="ALU SETA-Base integration",
            command="iverilog -IModules -o /tmp/alu_seta_tb.vvp Modules/Arithmetic_Logic_Unit_SETA_Testbench.v && vvp /tmp/alu_seta_tb.vvp",
            expected_token="SETA integration test passed.",
            log_path=RESULTS_DIR / "alu_seta_base.log",
        ),
        BenchRun(
            run_id="seta_hf_search_standalone",
            label="SETA-HF-Search standalone module",
            command="iverilog -IModules -o /tmp/seta_aw8_hf_search_tb.vvp Modules/SETA_AW8_T7_Half_Fill_Search_Testbench.v && vvp /tmp/seta_aw8_hf_search_tb.vvp",
            expected_token="SETA AW8 T7 half-fill search test passed.",
            log_path=RESULTS_DIR / "seta_hf_search_standalone.log",
        ),
        BenchRun(
            run_id="alu_seta_hf_search",
            label="ALU SETA-HF-Search integration",
            command="iverilog -DUSE_SETA_HF_SEARCH -IModules -o /tmp/alu_seta_hf_search_tb.vvp Modules/Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.v && vvp /tmp/alu_seta_hf_search_tb.vvp",
            expected_token="SETA-HF-Search ALU integration test passed.",
            log_path=RESULTS_DIR / "alu_seta_hf_search.log",
        ),
        BenchRun(
            run_id="alu_atmr",
            label="ALU ATMR integration",
            command="iverilog -IModules -o /tmp/alu_atmr_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v && vvp /tmp/alu_atmr_tb.vvp",
            expected_token="ATMR integration test passed.",
            log_path=RESULTS_DIR / "alu_atmr.log",
        ),
        BenchRun(
            run_id="alu_atmr_fault",
            label="ALU ATMR fault injection",
            command="iverilog -IModules -o /tmp/alu_atmr_fault_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v && vvp /tmp/alu_atmr_fault_tb.vvp",
            expected_token="ATMR fault injection test passed.",
            log_path=RESULTS_DIR / "alu_atmr_fault.log",
        ),
    ]


def build_rows() -> list[ValidationRow]:
    return [
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="CSR切换精确模式",
            csr_config="0x00000000",
            mode="accurate",
            target_module="Arithmetic_Logic_Unit / accurate_adder",
            expected_behavior="CSR[0]=0 时 ADD 路径选择精确加法器。",
            bench_run_id="alu_seta_base",
            pass_markers=("[accurate_adder]",),
            notes="由 Arithmetic_Logic_Unit_SETA_Testbench 直接打印并校验。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="CSR切换单路CSA模式",
            csr_config="0x00000001",
            mode="single_csa",
            target_module="Arithmetic_Logic_Unit / approx_adder",
            expected_behavior="CSR[2:0]=001 时选择单路 CSA 近似加法器。",
            bench_run_id="alu_seta_base",
            pass_markers=("[approx_csa]",),
            notes="使用仓库当前 phoeniX CSA 路径。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="CSR切换单路SETA-Base模式",
            csr_config="0x00000003",
            mode="single_seta_base",
            target_module="Arithmetic_Logic_Unit / seta_adder",
            expected_behavior="CSR[2:0]=011 时选择原始 SETA-Base 路径。",
            bench_run_id="alu_seta_base",
            pass_markers=("[seta_adder]", "[seta_trigger_i7]"),
            notes="覆盖 i=7 trigger 与 lower-fill 行为。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="CSR切换单路SETA-HF-Search模式",
            csr_config="0x00000003 + USE_SETA_HF_SEARCH",
            mode="single_seta_hf_search",
            target_module="Arithmetic_Logic_Unit / seta_adder_aw8_t7_half_fill_search",
            expected_behavior="在启用 USE_SETA_HF_SEARCH 宏后，CSR[2:0]=011 选择 SETA-HF-Search。",
            bench_run_id="alu_seta_hf_search",
            pass_markers=("[seta_hf_search]", "[seta_hf_search_trigger]"),
            notes="该模式由编译宏切换到 search 对齐版本，默认仓库行为不受影响。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="CSR切换ATMR模式",
            csr_config="mixed_majority_csr (2 accurate + 1 SETA)",
            mode="atmr",
            target_module="Arithmetic_Logic_Unit / atmr_adder_lane",
            expected_behavior="CSR[2:1]=10 时进入 ATMR 三路加法与投票路径。",
            bench_run_id="alu_atmr",
            notes="ATMR integration test 内部检查 mixed_majority_csr 场景。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="ATMR full_32bit_voter路径切换",
            csr_config="threshold_csr (segmented_voter_enable=0)",
            mode="atmr_full_voter",
            target_module="atmr_majority_voter",
            expected_behavior="ATMR 中 segmented_voter_enable=0 时走 full_32bit_voter。",
            bench_run_id="alu_atmr",
            pass_markers=("[full_32bit_voter_compatibility]",),
            notes="输出应进入 full_reference_agreement 路径。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="ATMR segmented_voter_original路径切换",
            csr_config="segmented_csr (segmented_voter_enable=1)",
            mode="atmr_segmented_voter",
            target_module="atmr_majority_voter",
            expected_behavior="ATMR 中 segmented_voter_enable=1 时启用 segmented_voter_original。",
            bench_run_id="alu_atmr",
            pass_markers=("[segmented_csr_reference_agreement]",),
            notes="低位阈值固定为 T_low=8。"
        ),
        ValidationRow(
            test_group="CSR配置与模式切换",
            test_name="ATMR strict模式切换",
            csr_config="strict_csr",
            mode="atmr_strict",
            target_module="atmr_majority_voter",
            expected_behavior="ATMR strict=1 时未形成精确多数则直接回退参考 lane。",
            bench_run_id="alu_atmr",
            pass_markers=("[segmented_strict_reference_fallback]",),
            notes="对应 decision_type = strict_reference_fallback。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="accurate adder功能正确",
            csr_config="0x00000000",
            mode="accurate",
            target_module="accurate_adder",
            expected_behavior="精确加法器输出与 32 位标准加法一致。",
            bench_run_id="alu_seta_base",
            pass_markers=("[accurate_adder]",),
            notes="使用 0xFFFF + 0x1 基本向量。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="CSA approximate adder功能可选通",
            csr_config="0x00000001",
            mode="single_csa",
            target_module="approx_adder",
            expected_behavior="CSA 模式被 ALU 正确选通并输出近似结果。",
            bench_run_id="alu_seta_base",
            pass_markers=("[approx_csa]",),
            notes="验证单路近似模式选路正确。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="SETA-Base功能正确",
            csr_config="0x00000003",
            mode="single_seta_base",
            target_module="seta_adder",
            expected_behavior="原始 SETA-Base 在 ALU 中被正确选通，并通过 i=7 触发测试。",
            bench_run_id="alu_seta_base",
            pass_markers=("[seta_adder]", "[seta_trigger_i7]"),
            notes="触发后输出 0x000001FF。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="SETA-HF-Search固定模块功能正确",
            csr_config="standalone + random 10000",
            mode="seta_hf_search",
            target_module="seta_adder_aw8_t7_half_fill_search",
            expected_behavior="SETA-HF-Search standalone 模块与 reference model 完全一致。",
            bench_run_id="seta_hf_search_standalone",
            notes="覆盖 trigger=0、trigger=1、high_cin 与 10000 组随机输入。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="SETA-HF-Search ALU集成功能正确",
            csr_config="0x00000003 + USE_SETA_HF_SEARCH",
            mode="single_seta_hf_search",
            target_module="Arithmetic_Logic_Unit / seta_adder_aw8_t7_half_fill_search",
            expected_behavior="SETA-HF-Search 在 ALU 电路 2 槽位中可被正确调用。",
            bench_run_id="alu_seta_hf_search",
            pass_markers=("[seta_hf_search]", "[seta_hf_search_trigger]"),
            notes="触发向量 0x80 + 0x80 输出 0x000001C0。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="atmr_adder_lane功能正确",
            csr_config="mixed_majority_csr / fatmr_csr",
            mode="atmr",
            target_module="atmr_adder_lane",
            expected_behavior="ATMR 三路 lane 能按 CSR 生成 accurate/CSA/SETA 结果。",
            bench_run_id="alu_atmr",
            notes="ATMR integration test 内部覆盖 mixed_majority、threshold、fatmr 向量。"
        ),
        ValidationRow(
            test_group="运算单元功能验证",
            test_name="atmr_majority_voter功能正确",
            csr_config="manual voter cases",
            mode="full_and_segmented",
            target_module="atmr_majority_voter",
            expected_behavior="full_32bit_voter 与 segmented_voter_original 关键判决路径均被覆盖。",
            bench_run_id="alu_atmr",
            pass_markers=(
                "[segmented_exact_majority_priority]",
                "[segmented_high_equal_low_close_reference]",
                "[full_32bit_voter_compatibility]",
            ),
            notes="同时包含 strict、median 与 boundary reject 场景。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="2 accurate + 1 SETA 精确多数路径",
            csr_config="mixed_majority_csr",
            mode="atmr_exact_majority",
            target_module="Arithmetic_Logic_Unit / ATMR",
            expected_behavior="2 accurate + 1 SETA 时，ATMR 应输出精确多数值。",
            bench_run_id="alu_atmr",
            notes="由 ATMR integration test 内部精确多数检查覆盖。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="1 accurate + CSA + SETA-HF/SETA 参考lane回退",
            csr_config="threshold_csr / segmented_csr",
            mode="atmr_reference_fallback",
            target_module="atmr_majority_voter",
            expected_behavior="无精确多数但参考 lane 与另一 lane 近似一致时，应回退参考 lane。",
            bench_run_id="alu_atmr",
            pass_markers=("[segmented_csr_reference_agreement]", "[full_32bit_voter_compatibility]"),
            notes="同时覆盖 full voter 与 segmented voter 的 reference agreement。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="F-ATMR中位值回退路径",
            csr_config="fatmr_csr",
            mode="f_atmr_median_fallback",
            target_module="atmr_majority_voter",
            expected_behavior="无 accurate lane 时应覆盖 approximate majority 与 median fallback。",
            bench_run_id="alu_atmr",
            pass_markers=("[segmented_f_atmr_median_from_nonref_agreement]", "[segmented_f_atmr_no_agreement_median]"),
            notes="验证 F-ATMR 下的非参考一致与无一致两条路径。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="ATMR strict模式回退路径",
            csr_config="strict_csr",
            mode="strict_reference_fallback",
            target_module="atmr_majority_voter",
            expected_behavior="strict 模式下不允许容差一致，直接回退参考 lane。",
            bench_run_id="alu_atmr",
            pass_markers=("[segmented_strict_reference_fallback]",),
            notes="decision_type 应为 strict_reference_fallback。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="TMR exact单lane故障屏蔽",
            csr_config="triple_accurate_csr",
            mode="fault_mask_tmr_exact",
            target_module="Arithmetic_Logic_Unit / ATMR",
            expected_behavior="三路 accurate 时，单 lane 输出级故障不应破坏最终表决结果。",
            bench_run_id="alu_atmr_fault",
            pass_markers=("[triple_accurate_lane0_fault]", "[triple_accurate_lane1_fault]", "[triple_accurate_lane2_fault]"),
            notes="覆盖 3 个 lane 的单点输出故障。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="Hybrid ATMR单lane故障屏蔽",
            csr_config="mixed_atmr_csr",
            mode="fault_mask_hybrid_atmr",
            target_module="Arithmetic_Logic_Unit / ATMR",
            expected_behavior="1 accurate + 近似 lane 组合下，单 lane 输出级故障应被屏蔽。",
            bench_run_id="alu_atmr_fault",
            pass_markers=("[mixed_atmr_lane0_fault]", "[mixed_atmr_lane1_fault]", "[mixed_atmr_lane2_fault]"),
            notes="以 consensus vector 为基础验证 3 个 lane。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="F-ATMR单lane故障屏蔽",
            csr_config="fatmr_csr",
            mode="fault_mask_f_atmr",
            target_module="Arithmetic_Logic_Unit / ATMR",
            expected_behavior="F-ATMR 近似三路在共识向量下仍可屏蔽单 lane 瞬态故障。",
            bench_run_id="alu_atmr_fault",
            pass_markers=("[fatmr_lane0_fault]", "[fatmr_lane1_fault]", "[fatmr_lane2_fault]"),
            notes="说明无 accurate lane 时仍具备单点 fault masking。"
        ),
        ValidationRow(
            test_group="ATMR故障屏蔽功能",
            test_name="双lane同错极限负对照",
            csr_config="double_fault_limit",
            mode="beyond_single_fault_assumption",
            target_module="Arithmetic_Logic_Unit / ATMR",
            expected_behavior="双 lane 同时同向错误属于多数表决边界，应作为负对照保留。",
            bench_run_id="alu_atmr_fault",
            pass_markers=("[triple_accurate_double_fault_limit]",),
            notes="该项 PASS 表示负对照被成功观测，而非表示系统可屏蔽双故障。"
        ),
    ]


def materialize_summary(rows: list[ValidationRow], bench_results: dict[str, BenchResult]) -> list[dict[str, object]]:
    summary_rows: list[dict[str, object]] = []
    for row in rows:
        bench_result = bench_results[row.bench_run_id]
        matched_markers = sum(1 for marker in row.pass_markers if marker in bench_result.stdout)
        missing_markers = [marker for marker in row.pass_markers if marker not in bench_result.stdout]
        fail_markers_hit = [marker for marker in row.fail_markers if marker in bench_result.stdout]

        if bench_result.status != "PASS":
            status = "FAIL"
            pass_count = 0
            fail_count = 1
            notes = f"{row.notes} Bench run failed: {bench_result.label}."
        elif fail_markers_hit:
            status = "FAIL"
            pass_count = 0
            fail_count = 1
            notes = f"{row.notes} Unexpected fail marker(s): {', '.join(fail_markers_hit)}."
        elif row.pass_markers and missing_markers:
            status = "FAIL"
            pass_count = matched_markers
            fail_count = len(missing_markers)
            notes = f"{row.notes} Missing marker(s): {', '.join(missing_markers)}."
        else:
            status = "PASS"
            pass_count = max(1, len(row.pass_markers))
            fail_count = 0
            notes = row.notes

        summary_rows.append(
            {
                "test_group": row.test_group,
                "test_name": row.test_name,
                "csr_config": row.csr_config,
                "mode": row.mode,
                "target_module": row.target_module,
                "expected_behavior": row.expected_behavior,
                "pass_count": pass_count,
                "fail_count": fail_count,
                "skip_count": 0,
                "status": status,
                "notes": notes,
            }
        )

    return summary_rows


def write_summary_csv(summary_rows: list[dict[str, object]]) -> None:
    fieldnames = [
        "test_group",
        "test_name",
        "csr_config",
        "mode",
        "target_module",
        "expected_behavior",
        "pass_count",
        "fail_count",
        "skip_count",
        "status",
        "notes",
    ]
    with SUMMARY_CSV.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)


def new_canvas(title: str, subtitle: str, width: int = 1440, height: int = 860) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (width, height), "#ffffff")
    draw = ImageDraw.Draw(image)
    title_font = load_font(30, bold=True)
    subtitle_font = load_font(18)
    draw.text((44, 28), title, font=title_font, fill=COLOR_TEXT)
    draw.text((44, 72), subtitle, font=subtitle_font, fill="#5b6475")
    return image, draw


def draw_axes(draw: ImageDraw.ImageDraw, left: int, top: int, right: int, bottom: int, y_ticks: int, y_max: float, percent: bool = False) -> None:
    tick_font = load_font(14)
    draw.line((left, top, left, bottom), fill="#7f8ea3", width=2)
    draw.line((left, bottom, right, bottom), fill="#7f8ea3", width=2)
    height = bottom - top
    for tick_index in range(y_ticks + 1):
        value = y_max * tick_index / y_ticks
        y = bottom - height * tick_index / y_ticks
        draw.line((left, y, right, y), fill=COLOR_GRID, width=1)
        label = f"{value:.0f}%" if percent else f"{value:.0f}"
        label_w, label_h = text_size(draw, label, tick_font)
        draw.text((left - label_w - 12, y - label_h / 2), label, font=tick_font, fill="#667085")


def draw_grouped_bar_chart(
    path: Path,
    title: str,
    subtitle: str,
    categories: list[str],
    series: list[tuple[str, list[float], str]],
    y_max: float,
    y_label: str,
    percent: bool = False,
) -> None:
    image, draw = new_canvas(title, subtitle)
    width, height = image.size
    left, top, right, bottom = 120, 160, width - 70, height - 170
    draw_axes(draw, left, top, right, bottom, y_ticks=5, y_max=y_max, percent=percent)

    cat_font = load_font(15)
    val_font = load_font(14)
    group_width = (right - left) / max(1, len(categories))
    bar_area = group_width * 0.68
    bar_width = bar_area / max(1, len(series))
    chart_height = bottom - top

    for cat_index, category in enumerate(categories):
        group_left = left + group_width * cat_index + (group_width - bar_area) / 2
        for series_index, (_, values, color) in enumerate(series):
            value = values[cat_index]
            bar_h = chart_height * (value / y_max if y_max else 0.0)
            x0 = group_left + series_index * bar_width + 6
            x1 = x0 + bar_width - 12
            y0 = bottom - bar_h
            draw_box(draw, (x0, y0, x1, bottom), fill=color, radius=8)
            value_label = f"{value:.1f}%" if percent else f"{value:.0f}"
            vw, vh = text_size(draw, value_label, val_font)
            draw.text((x0 + (x1 - x0 - vw) / 2, max(top + 6, y0 - vh - 4)), value_label, font=val_font, fill=COLOR_TEXT)
        tw, th = text_size(draw, category, cat_font)
        draw.multiline_text((left + group_width * cat_index + group_width / 2 - tw / 2, bottom + 18), category, font=cat_font, fill=COLOR_TEXT, spacing=4, align="center")

    legend_font = load_font(15)
    legend_y = height - 95
    legend_x = 120
    for idx, (label, _, color) in enumerate(series):
        x = legend_x + idx * 260
        draw_box(draw, (x, legend_y, x + 22, legend_y + 22), fill=color, radius=4)
        draw.text((x + 34, legend_y - 1), label, font=legend_font, fill=COLOR_TEXT)

    y_label_font = load_font(18, bold=True)
    label_img = Image.new("RGBA", (80, 240), (255, 255, 255, 0))
    label_draw = ImageDraw.Draw(label_img)
    label_draw.text((10, 100), y_label, font=y_label_font, fill=COLOR_TEXT)
    label_img = label_img.rotate(90, expand=True)
    image.paste(label_img, (20, top + (bottom - top - label_img.size[1]) // 2), label_img)
    image.save(path)


def draw_matrix(path: Path, summary_rows: list[dict[str, object]]) -> None:
    matrix_rows = [
        ("0x00000000", "accurate"),
        ("0x00000001", "single_csa"),
        ("0x00000003", "single_seta_base"),
        ("0x00000003 + USE_SETA_HF_SEARCH", "single_seta_hf_search"),
        ("mixed_majority_csr", "atmr"),
        ("threshold_csr", "atmr_full_voter"),
        ("segmented_csr", "atmr_segmented_voter"),
        ("strict_csr", "atmr_strict"),
        ("fatmr_csr", "f_atmr_median_fallback"),
    ]
    columns = [
        ("accurate", "精确"),
        ("single_csa", "CSA"),
        ("single_seta_base", "SETA-Base"),
        ("single_seta_hf_search", "SETA-HF-Search"),
        ("atmr", "ATMR"),
        ("atmr_full_voter", "full voter"),
        ("atmr_segmented_voter", "segmented voter"),
        ("atmr_strict", "strict"),
        ("f_atmr_median_fallback", "F-ATMR"),
    ]

    status_lookup = {(row["csr_config"], row["mode"]): row["status"] for row in summary_rows}
    image, draw = new_canvas(
        "CSR Mode Coverage Matrix",
        "Rows are CSR configurations; columns are mode/function points. PASS indicates the path is covered by an executed RTL bench.",
        width=1640,
        height=920,
    )
    header_font = load_font(16, bold=True)
    cell_font = load_font(14)
    left, top = 80, 170
    row_h = 68
    label_w = 280
    cell_w = 130

    draw_box(draw, (left, top, left + label_w, top + row_h), fill=COLOR_HEADER, outline=COLOR_GRID)
    draw.text((left + 20, top + 22), "CSR配置", font=header_font, fill=COLOR_TEXT)
    for col_index, (_, column_label) in enumerate(columns):
        x0 = left + label_w + col_index * cell_w
        draw_box(draw, (x0, top, x0 + cell_w, top + row_h), fill=COLOR_HEADER, outline=COLOR_GRID)
        tw, th = text_size(draw, column_label, header_font)
        draw.multiline_text((x0 + (cell_w - tw) / 2, top + (row_h - th) / 2), column_label, font=header_font, fill=COLOR_TEXT, spacing=4, align="center")

    for row_index, (csr_label, row_mode) in enumerate(matrix_rows):
        y0 = top + row_h + row_index * row_h
        draw_box(draw, (left, y0, left + label_w, y0 + row_h), fill="#ffffff", outline=COLOR_GRID)
        draw.multiline_text((left + 16, y0 + 16), csr_label, font=cell_font, fill=COLOR_TEXT, spacing=4)
        for col_index, (column_mode, _) in enumerate(columns):
            x0 = left + label_w + col_index * cell_w
            status = status_lookup.get((csr_label, column_mode), "")
            if status == "PASS":
                fill = COLOR_MATRIX_PASS
            elif status == "FAIL":
                fill = COLOR_MATRIX_FAIL
            elif status == "SKIP":
                fill = COLOR_MATRIX_SKIP
            else:
                fill = COLOR_MATRIX_BLANK
            draw_box(draw, (x0, y0, x0 + cell_w, y0 + row_h), fill=fill, outline=COLOR_GRID)
            label = status if status else "-"
            tw, th = text_size(draw, label, cell_font)
            draw.text((x0 + (cell_w - tw) / 2, y0 + (row_h - th) / 2), label, font=cell_font, fill=COLOR_TEXT)

    legend_y = top + row_h + len(matrix_rows) * row_h + 28
    legend_font = load_font(15)
    legend_items = [("PASS", COLOR_MATRIX_PASS), ("FAIL", COLOR_MATRIX_FAIL), ("N/A", COLOR_MATRIX_BLANK)]
    for idx, (label, color) in enumerate(legend_items):
        x = 100 + idx * 180
        draw_box(draw, (x, legend_y, x + 26, legend_y + 22), fill=color, outline=COLOR_GRID)
        draw.text((x + 38, legend_y - 1), label, font=legend_font, fill=COLOR_TEXT)

    image.save(path)


def draw_horizontal_module_chart(path: Path, summary_rows: list[dict[str, object]]) -> None:
    module_map = {
        "accurate_adder": ["accurate adder功能正确"],
        "CSA approx_adder": ["CSA approximate adder功能可选通"],
        "SETA-Base": ["SETA-Base功能正确"],
        "SETA-HF-Search": ["SETA-HF-Search固定模块功能正确", "SETA-HF-Search ALU集成功能正确"],
        "atmr_adder_lane": ["atmr_adder_lane功能正确"],
        "atmr_majority_voter": ["atmr_majority_voter功能正确"],
    }
    row_by_name = {row["test_name"]: row for row in summary_rows}
    labels = list(module_map.keys())
    values = []
    for label in labels:
        related = [row_by_name[name] for name in module_map[label]]
        pass_total = sum(int(row["pass_count"]) for row in related)
        fail_total = sum(int(row["fail_count"]) for row in related)
        values.append((pass_total, fail_total))

    image, draw = new_canvas(
        "Module Validation Status",
        "Horizontal bars summarize PASS coverage for the main ALU datapath modules and the ATMR voter.",
        width=1440,
        height=820,
    )
    label_font = load_font(18, bold=True)
    value_font = load_font(15)
    left, top, right = 270, 170, 1300
    row_h = 88
    max_pass = max((pass_total for pass_total, _ in values), default=1)
    draw.line((left, top - 16, left, top + len(labels) * row_h), fill="#7f8ea3", width=2)
    for idx, label in enumerate(labels):
        y = top + idx * row_h
        draw.text((40, y + 24), label, font=label_font, fill=COLOR_TEXT)
        pass_total, fail_total = values[idx]
        full_width = right - left
        bar_w = full_width * (pass_total / max_pass if max_pass else 0.0)
        draw_box(draw, (left, y + 14, right, y + 52), fill="#eef3f8", outline=COLOR_GRID, radius=8)
        draw_box(draw, (left, y + 14, left + bar_w, y + 52), fill=COLOR_PASS, radius=8)
        value_text = f"PASS {pass_total}, FAIL {fail_total}"
        draw.text((left + 14, y + 20), value_text, font=value_font, fill="#ffffff" if bar_w > 220 else COLOR_TEXT)
    image.save(path)


def draw_atmr_decision_path_chart(path: Path, summary_rows: list[dict[str, object]]) -> None:
    path_rows = {
        "Exact majority": ["2 accurate + 1 SETA 精确多数路径"],
        "Reference fallback": ["1 accurate + CSA + SETA-HF/SETA 参考lane回退"],
        "Strict fallback": ["ATMR strict模式回退路径"],
        "Median fallback": ["F-ATMR中位值回退路径"],
        "Single-lane mask": ["TMR exact单lane故障屏蔽", "Hybrid ATMR单lane故障屏蔽", "F-ATMR单lane故障屏蔽"],
        "Double-fault limit": ["双lane同错极限负对照"],
    }
    row_by_name = {row["test_name"]: row for row in summary_rows}
    labels = list(path_rows.keys())
    counts = []
    for label in labels:
        related = [row_by_name[name] for name in path_rows[label]]
        counts.append(sum(1 for row in related if row["status"] == "PASS"))

    draw_grouped_bar_chart(
        path,
        "ATMR Decision Path Coverage",
        "Coverage count for the key ATMR decision paths exercised by integration and fault-injection benches.",
        labels,
        [("Covered checks", counts, COLOR_PASS)],
        y_max=max(counts) + 1,
        y_label="Covered checks",
        percent=False,
    )


def generate_figures(summary_rows: list[dict[str, object]]) -> None:
    group_totals = defaultdict(lambda: {"PASS": 0, "FAIL": 0, "SKIP": 0})
    for row in summary_rows:
        group = row["test_group"]
        group_totals[group]["PASS"] += int(row["pass_count"])
        group_totals[group]["FAIL"] += int(row["fail_count"])
        group_totals[group]["SKIP"] += int(row["skip_count"])

    categories = GROUP_ORDER
    series = [
        ("PASS", [group_totals[group]["PASS"] for group in categories], COLOR_PASS),
        ("FAIL", [group_totals[group]["FAIL"] for group in categories], COLOR_FAIL),
        ("SKIP", [group_totals[group]["SKIP"] for group in categories], COLOR_SKIP),
    ]
    max_total = max(sum(group_totals[group][key] for key in ("PASS", "FAIL", "SKIP")) for group in categories) + 1
    draw_grouped_bar_chart(
        FIGURES_DIR / "function_validation_pass_fail_bar.png",
        "Function Validation PASS / FAIL Summary",
        "Grouped by CSR switching, module correctness, and ATMR fault-masking verification.",
        categories,
        series,
        y_max=max_total,
        y_label="Check count",
        percent=False,
    )
    draw_matrix(FIGURES_DIR / "csr_mode_coverage_matrix.png", summary_rows)
    draw_horizontal_module_chart(FIGURES_DIR / "module_validation_status.png", summary_rows)
    draw_atmr_decision_path_chart(FIGURES_DIR / "atmr_decision_path_coverage.png", summary_rows)


def build_report(summary_rows: list[dict[str, object]], bench_results: dict[str, BenchResult]) -> str:
    group_totals = defaultdict(lambda: {"PASS": 0, "FAIL": 0, "SKIP": 0})
    for row in summary_rows:
        group_totals[row["test_group"]]["PASS"] += int(row["pass_count"])
        group_totals[row["test_group"]]["FAIL"] += int(row["fail_count"])
        group_totals[row["test_group"]]["SKIP"] += int(row["skip_count"])

    failures = [row for row in summary_rows if row["status"] != "PASS"]
    bench_lines = []
    for run_id, bench_result in bench_results.items():
        bench_lines.append(
            f"| {bench_result.label} | `{bench_result.command}` | {bench_result.status} | exit={bench_result.exit_code}, token={'yes' if bench_result.expected_token_found else 'no'} | [log]({bench_result.log_path.as_posix()}) |"
        )

    summary_lines = []
    for group in GROUP_ORDER:
        summary_lines.append(
            f"| {group} | {group_totals[group]['PASS']} | {group_totals[group]['FAIL']} | {group_totals[group]['SKIP']} |"
        )

    coverage_rows = []
    for row in summary_rows:
        coverage_rows.append(
            f"| {row['test_group']} | {row['test_name']} | {row['csr_config']} | {row['mode']} | {row['target_module']} | {row['status']} | {row['notes']} |"
        )

    failure_section = "无失败或跳过项，所有功能验证条目均为 PASS。" if not failures else "\n".join(
        f"- {row['test_group']} / {row['test_name']} : {row['status']} ({row['notes']})" for row in failures
    )

    return f"""# Function Validation Report

## 1. 实验目的

本组实验用于支撑论文第 5 章“5.2 功能验证”，重点验证三类功能：

1. `alucsr` 是否能够正确切换精确模式、单路近似模式和 ATMR 模式。
2. 精确加法器、CSA、SETA-Base、SETA-HF-Search、ATMR lane 与 voter 是否在 RTL 层面功能正确。
3. ATMR 是否覆盖精确多数、reference fallback、strict fallback、median fallback 和单 lane 故障屏蔽等关键路径。

## 2. 测试环境

- 仓库路径：`/home/zyao/phoeniX-main`
- 仿真器：`iverilog` + `vvp`
- 功能验证脚本：
  [generate_function_validation.py](/home/zyao/phoeniX-main/experiments/function_validation/generate_function_validation.py:1)

### 2.1 已执行 testbench

| Testbench | Command | Status | Notes | Log |
| --- | --- | --- | --- | --- |
{chr(10).join(bench_lines)}

其中，`Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.v` 为本次补充的 ALU 级 SETA-HF-Search 集成验证，用于确认在 `USE_SETA_HF_SEARCH` 宏开启时，`CSR[2:0]=011` 能够正确选中 search 对齐版本。

## 3. CSR配置说明

- `0x00000000`：精确模式
- `0x00000001`：单路 CSA
- `0x00000003`：单路 SETA-Base
- `0x00000003 + USE_SETA_HF_SEARCH`：单路 SETA-HF-Search
- `mixed_majority_csr`：ATMR，`2 accurate + 1 SETA`
- `threshold_csr`：ATMR + full voter 容差路径
- `segmented_csr`：ATMR + segmented voter 容差路径
- `strict_csr`：ATMR strict 模式
- `fatmr_csr`：F-ATMR

## 4. 各 Testbench 结果

| 测试组 | PASS | FAIL | SKIP |
| --- | ---: | ---: | ---: |
{chr(10).join(summary_lines)}

## 5. 功能覆盖情况

| 测试组 | 测试项 | CSR配置 | 模式 | 目标模块 | 状态 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
{chr(10).join(coverage_rows)}

配套图表如下：

- [function_validation_pass_fail_bar.png](/home/zyao/phoeniX-main/experiments/function_validation/figures/function_validation_pass_fail_bar.png)
- [csr_mode_coverage_matrix.png](/home/zyao/phoeniX-main/experiments/function_validation/figures/csr_mode_coverage_matrix.png)
- [module_validation_status.png](/home/zyao/phoeniX-main/experiments/function_validation/figures/module_validation_status.png)
- [atmr_decision_path_coverage.png](/home/zyao/phoeniX-main/experiments/function_validation/figures/atmr_decision_path_coverage.png)

## 6. 是否存在失败或跳过

{failure_section}

## 7. 论文可用结论段

“功能验证结果表明，本文设计的 CSR 控制机制能够正确区分精确模式、单路近似模式和 ATMR 模式；SETA-HF、CSA 和精确加法器能够在 ALU 中按配置被正确选择；ATMR 表决器能够覆盖精确多数、参考 lane 回退、strict 模式和中位值回退等关键路径。上述结果说明，本文提出的动态模式切换执行框架在 RTL 层面具备功能正确性。”"""


def main() -> None:
    ensure_dirs()

    bench_results = {run.run_id: run_bench(run) for run in build_runs()}
    validation_rows = build_rows()
    summary_rows = materialize_summary(validation_rows, bench_results)

    write_summary_csv(summary_rows)
    generate_figures(summary_rows)
    REPORT_PATH.write_text(build_report(summary_rows, bench_results))

    print(f"Wrote summary CSV: {SUMMARY_CSV}")
    print(f"Wrote figures to: {FIGURES_DIR}")
    print(f"Wrote report: {REPORT_PATH}")


if __name__ == "__main__":
    main()
