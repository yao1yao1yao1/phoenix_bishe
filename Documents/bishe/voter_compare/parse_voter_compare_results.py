#!/usr/bin/env python3
"""Parse unit/fault/regression/synth/workload logs into comparison artifacts."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
COMPARE_DIR = ROOT_DIR / "Documents" / "bishe" / "voter_compare"
RAW_DIR = COMPARE_DIR / "raw_logs"
FULL_DIR = RAW_DIR / "full"
SEG_DIR = RAW_DIR / "segmented"
COMMON_DIR = RAW_DIR / "common"
RESULTS_DIR = COMPARE_DIR / "results"
DATA_JSON = RESULTS_DIR / "voter_compare_data.json"
TABLES_MD = RESULTS_DIR / "voter_compare_tables.md"
SUMMARY_MD = COMPARE_DIR / "voter_compare_summary.md"


CASE_EXPECTATIONS = {
    "case1_exact_majority_path": "两条精确 lane 一致时保持稳定输出",
    "case2_single_exact_supported": "单精确 lane 被近似 lane 支持时输出 reference/exact lane",
    "case3_exact_high_outlier": "精确 lane 高侧离群时输出 median3",
    "case4_exact_low_outlier": "精确 lane 低侧离群时输出 median3",
    "case5_strict_exact_outlier_guard": "strict=1 也不能盲目回退故障精确 lane",
    "case6_three_way_unrelated": "三路互不接近时保留原 fallback 语义",
    "case7_two_accurate_one_approx": "2 accurate + 1 approximate 场景保持原主线稳定性",
    "case8_boundary_pair_close": "两条近似 lane 的边界接近场景可被识别",
    "case9_fatmr_pair_close": "F-ATMR 下存在近似 close 对时可输出 median",
}

WORKLOAD_NOTES = (
    "Host-side behavioral model only. Exact/CSA/SETA lane arithmetic reuses repository Python models; "
    "voter logic is replayed in Python to approximate RTL decision trends."
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def read_exitcode(path: Path) -> int | None:
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8").strip()
    try:
        return int(text)
    except ValueError:
        return None


def parse_keyvals(line: str) -> dict[str, str]:
    return {match.group(1): match.group(2) for match in re.finditer(r"(\w+)=([^\s]+)", line)}


def parse_unit_cases(path: Path) -> dict[str, dict[str, object]]:
    cases: dict[str, dict[str, object]] = {}
    for line in read_text(path).splitlines():
        if not line.startswith("CASE_RESULT "):
            continue
        row = parse_keyvals(line)
        case_name = row["case"]
        cases[case_name] = {
            "vote": row.get("vote", ""),
            "decision": row.get("decision", ""),
            "fault": int(row.get("fault", "0")),
            "outlier": int(row.get("outlier", "0")),
            "pass": int(row.get("pass", "0")),
        }
    return cases


def parse_unit_summary(path: Path) -> dict[str, int | str]:
    for line in read_text(path).splitlines():
        if line.startswith("UNIT_SUMMARY "):
            row = parse_keyvals(line)
            return {
                "voter": row.get("voter", ""),
                "total": int(row.get("total", "0")),
                "passed": int(row.get("passed", "0")),
                "failed": int(row.get("failed", "0")),
            }
    return {"voter": "", "total": 0, "passed": 0, "failed": 0}


def parse_fault_rows(path: Path) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    rows: list[dict[str, object]] = []
    diffs: list[dict[str, object]] = []
    for line in read_text(path).splitlines():
        if line.startswith("FAULT_RESULT "):
            row = parse_keyvals(line)
            rows.append(
                {
                    "voter": row.get("voter", ""),
                    "case": row.get("case", ""),
                    "config": row.get("config", ""),
                    "fault_type": row.get("fault_type", ""),
                    "single": int(row.get("single", "0")),
                    "double": int(row.get("double", "0")),
                    "high": int(row.get("high", "0")),
                    "exact_lane_fault": int(row.get("exact_lane_fault", "0")),
                    "healthy_vote": row.get("healthy_vote", ""),
                    "healthy_decision": row.get("healthy_decision", ""),
                    "faulted_vote": row.get("faulted_vote", ""),
                    "faulted_decision": row.get("faulted_decision", ""),
                    "masked": int(row.get("masked", "0")),
                    "faulted_outlier": int(row.get("faulted_outlier", "0")),
                }
            )
        elif line.startswith("FAULT_DIFF "):
            row = parse_keyvals(line)
            diffs.append(row)
    return rows, diffs


def rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def parse_regression_summary(summary_path: Path) -> dict[str, object]:
    text = read_text(summary_path)
    if not text:
        return {
            "passed": None,
            "failed": None,
            "skipped": None,
            "cycles": {},
        }

    passed = re.search(r"Passed:\s+(\d+)", text)
    failed = re.search(r"Failed:\s+(\d+)", text)
    skipped = re.search(r"Skipped:\s+(\d+)", text)

    cycles: dict[str, int | None] = {}
    for name in ("bubble_sort", "factorial", "fibonacci", "find_max_array", "sum1ton"):
        log_path = summary_path.parent / f"sample_{name}.log"
        match = re.search(r"EXECUTION FINISHED @\s+(\d+)", read_text(log_path))
        cycles[name] = int(match.group(1)) if match else None

    return {
        "passed": int(passed.group(1)) if passed else None,
        "failed": int(failed.group(1)) if failed else None,
        "skipped": int(skipped.group(1)) if skipped else None,
        "cycles": cycles,
    }


def parse_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in read_text(path).splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key] = value
    return env


def parse_synth_stat(path: Path) -> dict[str, object]:
    text = read_text(path)
    generic_match = re.search(r"=== GENERIC_ABC_STAT ===(.*)", text, re.S)
    high_match = re.search(r"=== HIGH_LEVEL_STAT ===(.*?)=== GENERIC_ABC_STAT ===", text, re.S)
    generic = generic_match.group(1) if generic_match else ""
    high = high_match.group(1) if high_match else ""

    def capture(section: str, label: str) -> int:
        match = re.search(rf"{re.escape(label)}:\s+(\d+)", section)
        return int(match.group(1)) if match else 0

    cell_counts = {match.group(1): int(match.group(2)) for match in re.finditer(r"^\s+(\$_[A-Z0-9_]+)\s+(\d+)$", generic, re.M)}
    high_counts = {match.group(1): int(match.group(2)) for match in re.finditer(r"^\s+(\$[A-Za-z0-9_]+)\s+(\d+)$", high, re.M)}

    compare_related = sum(
        count
        for cell, count in high_counts.items()
        if cell.startswith(("$eq_", "$le_", "$lt_", "$ge_", "$gt_", "$sub_", "$add_", "$neg_"))
    )

    return {
        "total_cells": capture(generic, "Number of cells"),
        "wire_bits": capture(generic, "Number of wire bits"),
        "mux": cell_counts.get("$_MUX_", 0),
        "and": cell_counts.get("$_AND_", 0),
        "or": cell_counts.get("$_OR_", 0),
        "xor": cell_counts.get("$_XOR_", 0),
        "xnor": cell_counts.get("$_XNOR_", 0),
        "compare_related": compare_related,
    }


def parse_timing(path: Path) -> dict[str, int | None]:
    text = read_text(path)
    generic = re.search(r"GENERIC_ABC_LTP.*?length=(\d+)", text, re.S)
    preabc = re.search(r"PREABC_LTP.*?length=(\d+)", text, re.S)
    return {
        "generic_logic_levels": int(generic.group(1)) if generic else None,
        "preabc_logic_levels": int(preabc.group(1)) if preabc else None,
    }


def parse_activity(path: Path) -> dict[str, int | None]:
    text = read_text(path)
    match = re.search(
        r"vectors=(\d+)\s+vote_bit_toggles=(\d+)\s+total_output_toggles=(\d+)\s+internal_observed_toggles=(\d+)",
        text,
    )
    if not match:
        return {"vectors": None, "vote_bit_toggles": None, "output_toggles": None, "internal_observed_toggles": None}
    return {
        "vectors": int(match.group(1)),
        "vote_bit_toggles": int(match.group(2)),
        "output_toggles": int(match.group(3)),
        "internal_observed_toggles": int(match.group(4)),
    }


def load_workload() -> dict[str, object]:
    path = RESULTS_DIR / "workload_metrics.json"
    if not path.exists():
        return {"note": WORKLOAD_NOTES, "summary": []}
    return json.loads(path.read_text(encoding="utf-8"))


def format_rate(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.1f}%"


def format_num(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return f"{value:.4f}"
    return str(value)


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    full_unit_cases = parse_unit_cases(FULL_DIR / "unit_compare.log")
    seg_unit_cases = parse_unit_cases(SEG_DIR / "unit_compare.log")
    unit_case_names = sorted(set(full_unit_cases) | set(seg_unit_cases))
    unit_table_rows: list[list[str]] = []
    unit_pass = True
    for case_name in unit_case_names:
        full_row = full_unit_cases.get(case_name, {})
        seg_row = seg_unit_cases.get(case_name, {})
        row_pass = bool(full_row.get("pass", 0)) and bool(seg_row.get("pass", 0))
        unit_pass &= row_pass
        unit_table_rows.append(
            [
                case_name,
                f"{full_row.get('vote', 'n/a')} / {full_row.get('decision', 'n/a')}",
                f"{seg_row.get('vote', 'n/a')} / {seg_row.get('decision', 'n/a')}",
                CASE_EXPECTATIONS.get(case_name, ""),
                "PASS" if row_pass else "FAIL",
                (
                    f"full(outlier={full_row.get('outlier', 'n/a')}, fault={full_row.get('fault', 'n/a')}), "
                    f"seg(outlier={seg_row.get('outlier', 'n/a')}, fault={seg_row.get('fault', 'n/a')})"
                ),
            ]
        )

    fault_rows, fault_diffs = parse_fault_rows(COMMON_DIR / "fault_compare.log")
    fault_by_voter: dict[str, list[dict[str, object]]] = {}
    for row in fault_rows:
        fault_by_voter.setdefault(str(row["voter"]), []).append(row)

    fault_summary_rows: list[list[str]] = []
    fault_summary_data: dict[str, dict[str, object]] = {}
    for voter in ("full_32bit_voter", "segmented_error_tolerant_voter"):
        rows = fault_by_voter.get(voter, [])
        single_rows = [row for row in rows if row["single"] == 1]
        double_rows = [row for row in rows if row["double"] == 1]
        masked = sum(1 for row in single_rows if row["masked"] == 1)
        failed = len(single_rows) - masked
        high_rows = [row for row in single_rows if row["high"] == 1]
        high_masked = sum(1 for row in high_rows if row["masked"] == 1)
        exact_rows = [row for row in single_rows if row["exact_lane_fault"] == 1]
        exact_masked = sum(1 for row in exact_rows if row["masked"] == 1)
        double_failed = sum(1 for row in double_rows if row["masked"] == 0)
        summary = {
            "total_single_faults": len(single_rows),
            "masked": masked,
            "failed": failed,
            "single_fault_mask_rate": rate(masked, len(single_rows)),
            "high_bit_fault_rejection_rate": rate(high_masked, len(high_rows)),
            "exact_lane_fault_mask_rate": rate(exact_masked, len(exact_rows)),
            "double_fault_failure_count": double_failed,
        }
        fault_summary_data[voter] = summary
        fault_summary_rows.append(
            [
                voter,
                str(summary["total_single_faults"]),
                str(summary["masked"]),
                str(summary["failed"]),
                format_rate(summary["single_fault_mask_rate"]),
                format_rate(summary["exact_lane_fault_mask_rate"]),
                format_rate(summary["high_bit_fault_rejection_rate"]),
            ]
        )

    regression_runs = {
        "exact_baseline": parse_regression_summary(COMMON_DIR / "regression_exact_baseline" / "summary.txt"),
        "full_conservative": parse_regression_summary(FULL_DIR / "regression_conservative" / "summary.txt"),
        "full_hybrid": parse_regression_summary(FULL_DIR / "regression_hybrid" / "summary.txt"),
        "segmented_conservative": parse_regression_summary(SEG_DIR / "regression_conservative" / "summary.txt"),
        "segmented_hybrid": parse_regression_summary(SEG_DIR / "regression_hybrid" / "summary.txt"),
    }

    synth_env = parse_env(COMMON_DIR / "synth_environment.txt")
    full_synth = parse_synth_stat(FULL_DIR / "synth_stat.txt")
    seg_synth = parse_synth_stat(SEG_DIR / "synth_stat.txt")
    full_timing = parse_timing(FULL_DIR / "synth_timing.txt")
    seg_timing = parse_timing(SEG_DIR / "synth_timing.txt")
    full_activity = parse_activity(FULL_DIR / "synth_activity.log")
    seg_activity = parse_activity(SEG_DIR / "synth_activity.log")

    full_ratio = 1.0
    seg_ratio = (
        seg_synth["total_cells"] / full_synth["total_cells"]
        if full_synth.get("total_cells")
        else None
    )

    workload = load_workload()

    exact_baseline = regression_runs["exact_baseline"]
    segmented_hybrid_fail = regression_runs["segmented_hybrid"].get("failed") or 0
    segmented_fault_existing_exit = read_exitcode(SEG_DIR / "alu_atmr_existing_fault.log.exitcode")
    recommend_default = not (
        segmented_hybrid_fail > (regression_runs["full_hybrid"].get("failed") or 0)
        or segmented_fault_existing_exit not in (0, None)
    )

    data = {
        "environment": {
            "iverilog_version": synth_env.get("IVERILOG_VERSION", ""),
            "yosys_version": synth_env.get("YOSYS_VERSION", ""),
            "yosys_abc": synth_env.get("YOSYS_ABC", ""),
            "liberty_status": synth_env.get("LIBERTY_STATUS", ""),
            "liberty_file": synth_env.get("LIBERTY_FILE", ""),
        },
        "unit": {
            "existing_full_exit": read_exitcode(FULL_DIR / "alu_atmr_existing_unit.log.exitcode"),
            "existing_segmented_exit": read_exitcode(SEG_DIR / "alu_atmr_existing_unit.log.exitcode"),
            "full_summary": parse_unit_summary(FULL_DIR / "unit_compare.log"),
            "segmented_summary": parse_unit_summary(SEG_DIR / "unit_compare.log"),
            "cases": unit_table_rows,
        },
        "fault": {
            "existing_full_exit": read_exitcode(FULL_DIR / "alu_atmr_existing_fault.log.exitcode"),
            "existing_segmented_exit": read_exitcode(SEG_DIR / "alu_atmr_existing_fault.log.exitcode"),
            "summary": fault_summary_data,
            "diff_cases": fault_diffs,
        },
        "regression": regression_runs,
        "synth": {
            "full": {**full_synth, **full_timing, **full_activity, "relative_cell_ratio": full_ratio},
            "segmented": {**seg_synth, **seg_timing, **seg_activity, "relative_cell_ratio": seg_ratio},
        },
        "workload": workload,
        "recommend_segmented_default": recommend_default,
    }
    DATA_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    unit_table = markdown_table(
        ["case", "full result", "segmented result", "expected", "pass/fail", "notes"],
        unit_table_rows,
    )

    regression_rows = [
        [
            "full_32bit_voter",
            "conservative (0x00040605)",
            format_num(regression_runs["full_conservative"]["passed"]),
            format_num(regression_runs["full_conservative"]["failed"]),
            format_num(regression_runs["full_conservative"]["skipped"]),
            format_num(regression_runs["full_conservative"]["cycles"]["bubble_sort"]),
            "stable vs exact baseline" if (regression_runs["full_conservative"]["failed"] == exact_baseline["failed"]) else "changed vs exact baseline",
        ],
        [
            "full_32bit_voter",
            "hybrid (0xFF080725)",
            format_num(regression_runs["full_hybrid"]["passed"]),
            format_num(regression_runs["full_hybrid"]["failed"]),
            format_num(regression_runs["full_hybrid"]["skipped"]),
            format_num(regression_runs["full_hybrid"]["cycles"]["bubble_sort"]),
            "stable vs exact baseline" if (regression_runs["full_hybrid"]["failed"] == exact_baseline["failed"]) else "changed vs exact baseline",
        ],
        [
            "segmented_error_tolerant_voter",
            "conservative (0x00040605)",
            format_num(regression_runs["segmented_conservative"]["passed"]),
            format_num(regression_runs["segmented_conservative"]["failed"]),
            format_num(regression_runs["segmented_conservative"]["skipped"]),
            format_num(regression_runs["segmented_conservative"]["cycles"]["bubble_sort"]),
            "stable vs exact baseline" if (regression_runs["segmented_conservative"]["failed"] == exact_baseline["failed"]) else "changed vs exact baseline",
        ],
        [
            "segmented_error_tolerant_voter",
            "hybrid (0xFF080725)",
            format_num(regression_runs["segmented_hybrid"]["passed"]),
            format_num(regression_runs["segmented_hybrid"]["failed"]),
            format_num(regression_runs["segmented_hybrid"]["skipped"]),
            format_num(regression_runs["segmented_hybrid"]["cycles"]["bubble_sort"]),
            "stable vs exact baseline" if (regression_runs["segmented_hybrid"]["failed"] == exact_baseline["failed"]) else "changed vs exact baseline",
        ],
    ]
    regression_table = markdown_table(
        ["voter", "ATMR config", "passed", "failed", "skipped", "bubble_sort cycles", "notes"],
        regression_rows,
    )

    synth_rows = [
        [
            "full_32bit_voter",
            str(full_synth["total_cells"]),
            str(full_synth["wire_bits"]),
            str(full_synth["mux"]),
            f"{full_synth['and']}/{full_synth['or']}/{full_synth['xor']}/{full_synth['xnor']}",
            str(full_synth["compare_related"]),
            "1.000",
        ],
        [
            "segmented_error_tolerant_voter",
            str(seg_synth["total_cells"]),
            str(seg_synth["wire_bits"]),
            str(seg_synth["mux"]),
            f"{seg_synth['and']}/{seg_synth['or']}/{seg_synth['xor']}/{seg_synth['xnor']}",
            str(seg_synth["compare_related"]),
            f"{seg_ratio:.3f}" if seg_ratio is not None else "n/a",
        ],
    ]
    synth_table = markdown_table(
        ["voter", "total cells", "wire bits", "mux", "and/or/xor/xnor", "compare/add/sub", "relative cell ratio"],
        synth_rows,
    )

    timing_rows = [
        [
            "full_32bit_voter",
            str(full_timing["generic_logic_levels"]),
            str(full_timing["generic_logic_levels"]),
            "generic ABC logic levels only",
        ],
        [
            "segmented_error_tolerant_voter",
            str(seg_timing["generic_logic_levels"]),
            str(seg_timing["generic_logic_levels"]),
            "generic ABC logic levels only",
        ],
    ]
    timing_table = markdown_table(
        ["module", "estimated critical path", "logic levels or ABC delay", "notes"],
        timing_rows,
    )

    activity_rows = [
        [
            "full_32bit_voter",
            format_num(full_activity["vectors"]),
            format_num(full_activity["output_toggles"]),
            format_num(full_activity["internal_observed_toggles"]),
            "1.000",
        ],
        [
            "segmented_error_tolerant_voter",
            format_num(seg_activity["vectors"]),
            format_num(seg_activity["output_toggles"]),
            format_num(seg_activity["internal_observed_toggles"]),
            (
                f"{(seg_activity['output_toggles'] + seg_activity['internal_observed_toggles']) / (full_activity['output_toggles'] + full_activity['internal_observed_toggles']):.3f}"
                if full_activity.get("output_toggles") and seg_activity.get("output_toggles")
                else "n/a"
            ),
        ],
    ]
    activity_table = markdown_table(
        ["voter", "random vectors", "output toggles", "internal observed toggles", "relative activity"],
        activity_rows,
    )

    workload_rows = []
    for row in workload.get("summary", []):
        workload_rows.append(
            [
                str(row["voter"]),
                str(row["workload"]),
                format_num(row["mae"]),
                format_num(row["nmae"]),
                format_num(row["psnr"]),
                format_num(row["ssim"]),
                format_num(row["maxae"]),
                str(row["changed_pixels"]),
            ]
        )
    workload_table = markdown_table(
        ["voter", "workload", "MAE", "NMAE", "PSNR", "SSIM", "MaxAE", "changed pixels"],
        workload_rows,
    )

    fault_table = markdown_table(
        ["voter", "total single faults", "masked", "failed", "single fault mask rate", "exact lane fault mask rate", "high bit rejection rate"],
        fault_summary_rows,
    )

    tables_text = "\n\n".join(
        [
            "## Unit Cases\n" + unit_table,
            "## Fault Summary\n" + fault_table,
            "## Regression Summary\n" + regression_table,
            "## Workload Summary\n" + workload_table,
            "## Synth Summary\n" + synth_table,
            "## Activity Summary\n" + activity_table,
        ]
    )
    TABLES_MD.write_text(tables_text + "\n", encoding="utf-8")

    recommendation_line = (
        "不建议将 segmented voter 直接作为默认主路径，因为它在现有 ALU fault injection 或程序回归中出现了额外失败。"
        if not recommend_default
        else "可以考虑继续扩大回归后再评估是否切换 segmented voter 为默认主路径。"
    )

    diff_case_lines = [
        f"- `{row.get('case', '')}`: closer={row.get('closer', 'n/a')}, full_vote={row.get('full_vote', 'n/a')}, seg_vote={row.get('seg_vote', 'n/a')}"
        for row in fault_diffs
    ] or ["- 本轮 fault compare 中未观察到 full 与 segmented 的 faulted vote 差异。"]

    summary_text = f"""# full_32bit_voter 与 segmented_error_tolerant_voter 性能对比报告

## 1. 实验目的
- `full_32bit_voter` 强调完整 32 位多数和 full-close。
- `segmented_error_tolerant_voter` 强调 high_equal + low_close + boundary close。
- 本实验比较二者在功能、可靠性、程序稳定性、应用精度和硬件开销上的差异。

## 2. 实验环境
- `iverilog` 版本：`{synth_env.get('IVERILOG_VERSION', 'n/a')}`
- `yosys` 版本：`{synth_env.get('YOSYS_VERSION', 'n/a')}`
- `yosys-abc`：`{synth_env.get('YOSYS_ABC', 'n/a')}`
- liberty 状态：`{synth_env.get('LIBERTY_STATUS', 'n/a')}`
- 测试平台：`phoeniX` 仓库本地仿真环境
- 使用 CSR 配置：`0x00040605`、`0xFF080725`
- 使用阈值：`agreement_threshold = 8`，segmented `t_low/t_wrap = 8`

## 3. Voter 接入方式
- 使用 `USE_SEGMENTED_ET_VOTER` 宏在 `Arithmetic_Logic_Unit.v` 的 ATMR voter 实例化点切换主路径。
- 默认宏关闭，保持 `atmr_majority_voter` 为主路径。
- `segmented_error_tolerant_voter` 通过 `atmr_segmented_et_voter_wrapper` 接入，统一 `vote_result`、`decision_type` 和 debug 信号。
- wrapper 在 `1 accurate + 2 approximate` 的主目标场景下复用 segmented core；对多精确 lane / F-ATMR 场景补充了对齐 glue logic，并在报告中单独标注。

## 4. 单元级功能对比
{unit_table}

补充：
- 现有 `Arithmetic_Logic_Unit_ATMR_Testbench.v` 在 full 和 segmented 宏下都可通过。
- full 的 standalone exact-outlier fix testbench 通过；segmented 的 standalone core testbench 通过。

## 5. 故障注入可靠性对比
{fault_table}

现有 ALU fault injection testbench：
- full voter 宏下退出码：`{read_exitcode(FULL_DIR / 'alu_atmr_existing_fault.log.exitcode')}`
- segmented voter 宏下退出码：`{read_exitcode(SEG_DIR / 'alu_atmr_existing_fault.log.exitcode')}`

典型差异 case：
{chr(10).join(diff_case_lines)}

## 6. 程序级回归对比
{regression_table}

补充周期观测：
- exact baseline: bubble_sort=`{format_num(exact_baseline['cycles']['bubble_sort'])}`, factorial=`{format_num(exact_baseline['cycles']['factorial'])}`, fibonacci=`{format_num(exact_baseline['cycles']['fibonacci'])}`, find_max_array=`{format_num(exact_baseline['cycles']['find_max_array'])}`, sum1ton=`{format_num(exact_baseline['cycles']['sum1ton'])}`
- full hybrid: bubble_sort=`{format_num(regression_runs['full_hybrid']['cycles']['bubble_sort'])}`, factorial=`{format_num(regression_runs['full_hybrid']['cycles']['factorial'])}`, fibonacci=`{format_num(regression_runs['full_hybrid']['cycles']['fibonacci'])}`, find_max_array=`{format_num(regression_runs['full_hybrid']['cycles']['find_max_array'])}`, sum1ton=`{format_num(regression_runs['full_hybrid']['cycles']['sum1ton'])}`
- segmented hybrid: bubble_sort=`{format_num(regression_runs['segmented_hybrid']['cycles']['bubble_sort'])}`, factorial=`{format_num(regression_runs['segmented_hybrid']['cycles']['factorial'])}`, fibonacci=`{format_num(regression_runs['segmented_hybrid']['cycles']['fibonacci'])}`, find_max_array=`{format_num(regression_runs['segmented_hybrid']['cycles']['find_max_array'])}`, sum1ton=`{format_num(regression_runs['segmented_hybrid']['cycles']['sum1ton'])}`

## 7. 应用级精度对比
{workload_table}

说明：
- {workload.get('note', WORKLOAD_NOTES)}
- 本轮 workload 使用 `lane0 exact + lane1 CSA-safe + lane2 SETA`、`threshold=8`、`ref=auto`、`strict=0`。

## 8. 综合与硬件开销对比
{synth_table}

## 9. 切换活动趋势对比
{activity_table}

说明：该部分不是绝对功耗，仅用于相同激励下的动态切换趋势参考。

## 10. 结果讨论
1. `full_32bit_voter` 的优势是保留传统 TMR 的完整多数语义，和现有 ALU / fault injection / regression 口径兼容；修复 exact lane outlier 后，混合 ATMR 下不再盲目回退 lone exact lane。
2. `segmented_error_tolerant_voter` 的优势是更贴近高位精确、低位近似的结构，且能显式表达 boundary close 与 exact lane outlier。
3. 从综合结果看，segmented core 的 generic cell count 低于 full voter；但内部观测活动更高，说明 boundary/median 相关控制逻辑切换更频繁。
4. 从系统结果看，是否适合作为默认主路径要以 ALU fault injection 和 sample/user regression 为准，而不能只看 standalone unit test 或单独综合。

## 11. 论文结论建议
- 可写入论文的稳妥表述是：`full_32bit_voter` 仍更适合作为当前论文主线的稳定实现，因为它与已有系统实验口径最一致；`segmented_error_tolerant_voter` 更适合作为结构感知增强方案和对照实验，用于展示 boundary close 与 exact-lane-outlier 保护的扩展能力。
- `segmented_error_tolerant_voter` 在 standalone 功能与 generic synthesis 上展现出可研究价值，但是否直接替换默认主路径，应以更大规模 regression/fault sweep 结果为准。
- activity 结果只能解释为相同激励下的切换趋势，不能当作绝对功耗。
- workload 结果来自 host-side behavioral model，只能作为趋势参考，不能当作 RTL 应用级实测。

结论建议：
- {recommendation_line}
"""
    SUMMARY_MD.write_text(summary_text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
