#!/usr/bin/env python3

import json
import math
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
COMPARE_DIR = ROOT / "Documents" / "bishe" / "voter_synth_compare"
RAW_DIR = COMPARE_DIR / "voter_synth_raw"
SUMMARY_PATH = COMPARE_DIR / "voter_synth_summary.md"

MODULES = {
    "full_32bit_voter": {
        "label": "full_32bit_voter",
        "stat": RAW_DIR / "full_32bit_voter_stat.txt",
        "timing": RAW_DIR / "full_32bit_voter_timing.txt",
        "activity": RAW_DIR / "full_32bit_voter_activity.txt",
        "json": RAW_DIR / "full_32bit_voter_generic_abc.json",
        "top": "full_32bit_voter_for_synth",
    },
    "segmented_error_tolerant_voter": {
        "label": "segmented_error_tolerant_voter",
        "stat": RAW_DIR / "segmented_error_tolerant_voter_stat.txt",
        "timing": RAW_DIR / "segmented_error_tolerant_voter_timing.txt",
        "activity": RAW_DIR / "segmented_error_tolerant_voter_activity.txt",
        "json": RAW_DIR / "segmented_error_tolerant_voter_generic_abc.json",
        "top": "segmented_error_tolerant_voter",
    },
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def parse_env(path: Path) -> dict:
    data = {}
    for line in read_text(path).splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip()
    return data


def split_sections(text: str) -> dict:
    allowed_labels = {
        "HIGH_LEVEL_STAT",
        "GENERIC_ABC_STAT",
        "PREABC_LTP",
        "GENERIC_ABC_LTP",
        "NOTE",
    }
    sections = {}
    current = None
    buf = []
    for line in text.splitlines():
        if line.startswith("=== ") and line.endswith(" ==="):
            label = line[4:-4].strip()
            if label in allowed_labels:
                if current is not None:
                    sections[current] = "\n".join(buf).strip()
                current = label
                buf = []
            elif current is not None:
                buf.append(line)
        else:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def parse_stat_block(block: str) -> dict:
    info = {
        "wire_bits": None,
        "cells": None,
        "area": None,
        "cell_types": {},
    }
    for line in block.splitlines():
        line = line.rstrip()
        match = re.search(r"Number of wire bits:\s+(\d+)", line)
        if match:
            info["wire_bits"] = int(match.group(1))
            continue
        match = re.search(r"Number of cells:\s+(\d+)", line)
        if match:
            info["cells"] = int(match.group(1))
            continue
        match = re.search(r"Chip area for module.*:\s+([0-9.]+)", line)
        if match:
            info["area"] = float(match.group(1))
            continue
        match = re.match(r"\s+(\S+)\s+(\d+)\s*$", line)
        if match and not match.group(1).startswith("Number"):
            info["cell_types"][match.group(1)] = int(match.group(2))
    return info


def parse_activity(path: Path) -> dict:
    data = {}
    for line in read_text(path).splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key.strip()] = int(value.strip()) if value.strip().isdigit() else value.strip()
    return data


def parse_json_levels(path: Path, top: str) -> dict:
    if not path.exists():
        return {"logic_levels": None, "critical_outputs": []}

    data = json.loads(path.read_text(encoding="utf-8"))
    mod = data["modules"][top]
    cells = mod.get("cells", {})
    ports = mod.get("ports", {})

    bit_drivers = {}
    for cell_name, cell in cells.items():
        for port_name, direction in cell.get("port_directions", {}).items():
            if direction != "output":
                continue
            for bit in cell.get("connections", {}).get(port_name, []):
                if isinstance(bit, int):
                    bit_drivers[bit] = cell_name

    cell_inputs = {}
    for cell_name, cell in cells.items():
        inputs = []
        for port_name, direction in cell.get("port_directions", {}).items():
            if direction == "input":
                inputs.extend(cell.get("connections", {}).get(port_name, []))
        cell_inputs[cell_name] = inputs

    cache = {}

    def level(cell_name: str) -> int:
        if cell_name in cache:
            return cache[cell_name]
        drivers = []
        for bit in cell_inputs[cell_name]:
            if isinstance(bit, int) and bit in bit_drivers:
                drivers.append(level(bit_drivers[bit]))
        cache[cell_name] = (max(drivers) if drivers else 0) + 1
        return cache[cell_name]

    critical_outputs = []
    max_out_level = 0
    for port_name, port in ports.items():
        if port.get("direction") != "output":
            continue
        out_level = 0
        for bit in port.get("bits", []):
            if isinstance(bit, int) and bit in bit_drivers:
                out_level = max(out_level, level(bit_drivers[bit]))
        if out_level > max_out_level:
            max_out_level = out_level
            critical_outputs = [port_name]
        elif out_level == max_out_level and out_level != 0:
            critical_outputs.append(port_name)

    return {
        "logic_levels": max_out_level or None,
        "critical_outputs": critical_outputs,
    }


def fmt_ratio(value: float) -> str:
    if value is None:
        return "n/a"
    return f"{value:.3f}"


def sum_matching(cell_types: dict, patterns) -> int:
    total = 0
    for name, count in cell_types.items():
        if any(pattern in name for pattern in patterns):
            total += count
    return total


def sum_exact(cell_types: dict, names) -> int:
    return sum(cell_types.get(name, 0) for name in names)


def percent_delta(base: float, new: float) -> str:
    if not base:
        return "n/a"
    return f"{((new / base) - 1.0) * 100.0:+.2f}%"


def build_module_summary(label: str, info: dict) -> dict:
    stat_sections = split_sections(read_text(info["stat"]))
    high = parse_stat_block(stat_sections.get("HIGH_LEVEL_STAT", ""))
    generic = parse_stat_block(stat_sections.get("GENERIC_ABC_STAT", ""))
    timing_sections = split_sections(read_text(info["timing"]))
    activity = parse_activity(info["activity"])
    levels = parse_json_levels(info["json"], info["top"])

    generic_cells = generic["cell_types"]
    high_cells = high["cell_types"]
    mux_count = sum_exact(generic_cells, ["$_MUX_"])
    and_or_xor_xnor = {
        "and": sum_exact(generic_cells, ["$_AND_"]),
        "or": sum_exact(generic_cells, ["$_OR_"]),
        "xor": sum_exact(generic_cells, ["$_XOR_"]),
        "xnor": sum_exact(generic_cells, ["$_XNOR_"]),
    }
    compare_related = sum_matching(high_cells, ["$eq", "$ne", "$lt", "$le", "$gt", "$ge", "$sub", "$add", "$neg"])
    activity_proxy = None
    if generic.get("cells") is not None and activity:
        observed = activity.get("total_output_toggles", 0) + activity.get("internal_observed_toggles", 0)
        activity_proxy = observed * generic["cells"]

    return {
        "label": label,
        "high": high,
        "generic": generic,
        "timing_sections": timing_sections,
        "activity": activity,
        "logic_levels": levels["logic_levels"],
        "critical_outputs": levels["critical_outputs"],
        "mux_count": mux_count,
        "and_or_xor_xnor": and_or_xor_xnor,
        "compare_related": compare_related,
        "activity_proxy": activity_proxy,
    }


def main() -> None:
    env = parse_env(RAW_DIR / "environment.txt")
    module_data = {
        key: build_module_summary(meta["label"], meta)
        for key, meta in MODULES.items()
    }

    full = module_data["full_32bit_voter"]
    seg = module_data["segmented_error_tolerant_voter"]
    full_cells = full["generic"].get("cells") or 0
    seg_cells = seg["generic"].get("cells") or 0
    full_proxy = full["activity_proxy"] or 0
    seg_proxy = seg["activity_proxy"] or 0
    liberty_note = env.get("LIBERTY_STATUS", "not_checked")
    liberty_path = env.get("LIBERTY_FILE", "")
    liberty_comment = "未找到可用于组合逻辑映射的标准单元 liberty。"
    if liberty_note == "found_unusable":
        liberty_comment = (
            "环境中发现了 `.lib` 文件，但仅包含触发器或缺少组合逻辑面积信息，"
            "因此未作为可用标准单元库使用。"
        )
    elif liberty_note == "found_usable":
        liberty_comment = f"使用的 liberty 文件：`{liberty_path}`。"

    full_ratio = (seg_cells / full_cells) if full_cells else None
    activity_ratio = (seg_proxy / full_proxy) if full_proxy else None

    analysis_lines = []
    if full_cells and seg_cells:
        if seg_cells < full_cells:
            analysis_lines.append(
                f"- `segmented_error_tolerant_voter` 的 generic ABC cell 数为 `{seg_cells}`，"
                f"低于 `full_32bit_voter` 的 `{full_cells}`，相对比例为 `{full_ratio:.3f}`。"
            )
        else:
            analysis_lines.append(
                f"- `segmented_error_tolerant_voter` 的 generic ABC cell 数为 `{seg_cells}`，"
                f"不低于 `full_32bit_voter` 的 `{full_cells}`，相对比例为 `{full_ratio:.3f}`。"
            )
    if seg["compare_related"] > full["compare_related"]:
        analysis_lines.append(
            "- segmented 方案在高层单元统计里表现出更多比较/差值相关节点，"
            "说明 `boundary_12`、`abs_high_diff`、`wrap_low_diff` 一类边界逻辑确实带来了附加成本。"
        )
    else:
        analysis_lines.append(
            "- full voter 保留了 32 位全宽差值与比较链路，而 segmented 把高位比较收缩到 `[31:8]`，"
            "低位误差判断收缩到 8 位阈值窗口，这是它能压低逻辑规模的主要原因。"
        )
    analysis_lines.append(
        "- segmented 仍然额外引入了 `low_diff`、`low_wrap_diff`、`high_adjacent_12` 和 `median3_signed` 路径，"
        "因此并不是所有 cell 家族都会同步下降。"
    )

    conclusion = []
    if full_cells and seg_cells and seg_cells < full_cells:
        conclusion.append(
            "- 本次 generic synthesis 结果支持如下表述：分段表决器在保持 ATMR 误差容忍判据的同时，"
            "相对 full 32-bit voter 降低了表决逻辑规模。"
        )
    else:
        conclusion.append(
            "- 本次结果更适合写成：边界分段一致与中位值回退增强了可靠性与异常判别能力，"
            "但不一定带来绝对面积下降，后续仍可通过参数裁剪或关闭 boundary logic 继续压缩。"
        )
    conclusion.append(
        "- 由于当前环境没有可用标准单元库和真实功耗流，本报告中的 timing 与 activity 只代表相同工具、"
        "相同激励下的相对趋势，不应直接解释为工艺级面积、ns 延迟或 mW 功耗。"
    )

    report = f"""# full_32bit_voter 与 segmented_error_tolerant_voter 综合对比报告

## 1. 对比目标
比较 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 的独立综合开销。

- `full_32bit_voter` 使用完整 32 位等值/全宽差值判断。
- `segmented_error_tolerant_voter` 使用高位段一致 + 低位阈值 + 边界分段一致。
- 目标是评估分段表决器是否降低硬件开销，以及边界判断与中位值回退是否带来额外成本。

## 2. 综合环境
- `yosys` 版本：`{env.get("YOSYS_VERSION", "unknown")}`
- `yosys-abc` 可用性：`{env.get("YOSYS_ABC", "unknown")}`
- `iverilog` 版本：`{env.get("IVERILOG_VERSION", "unknown")}`
- liberty 搜索结果：{liberty_comment}
- 使用脚本：
  - [synth_full_32bit_voter.ys]({COMPARE_DIR / "synth_full_32bit_voter.ys"})
  - [synth_segmented_voter.ys]({COMPARE_DIR / "synth_segmented_voter.ys"})
  - [run_voter_synth_compare.sh]({COMPARE_DIR / "run_voter_synth_compare.sh"})
- top module：
  - `full_32bit_voter_for_synth`
  - `segmented_error_tolerant_voter`

当前环境未找到标准单元库，因此无法得到真实工艺下的面积/延迟/功耗，只能给出 generic cell count、逻辑层级和 ABC 估计延迟趋势。

## 3. 模块接口与可比性说明
- `segmented_error_tolerant_voter` 直接使用现有接口：`r0/r1/r2/t_low/t_wrap/strict/ref_sel -> vote/fault_flag/exact_lane_outlier/seg_* / boundary_12`。
- 新增 [full_32bit_voter_for_synth.v]({ROOT / "Modules" / "full_32bit_voter_for_synth.v"}) 作为独立综合 wrapper，保持与 segmented 基本一致的顶层端口，不修改现有 `ATMR/SETA/CSA` 主路径。
- `full_32bit_voter_for_synth` 的核心投票决策仍保持 full 32-bit ATMR voter 语义：完整精确多数优先、32 位差值阈值判断、reference fallback、median fallback。
- 为了接口对齐，`full_32bit_voter_for_synth` 接收 `t_wrap` 但不参与核心判决；`boundary_12` 固定为 `0`，仅作为对齐观测口。
- `full_32bit_voter_for_synth` 中的 `seg_01/seg_02/seg_12` 复用为 full-width pair agreement 观测信号，用于活动统计，不改变核心 vote 决策。

## 4. 面积/逻辑规模对比
下表中的 `total cells` 与 `wire bits` 来自 generic ABC 映射后的 `stat`；`compare/sub/add related cells` 来自同一模块在 ABC 前的高层 `stat -width`。

| module | total cells | wire bits | mux count | and/or/xor/xnor count | compare/sub/add related cells | relative cell ratio |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| `full_32bit_voter` | {full["generic"].get("cells", "n/a")} | {full["generic"].get("wire_bits", "n/a")} | {full["mux_count"]} | A:{full["and_or_xor_xnor"]["and"]} / O:{full["and_or_xor_xnor"]["or"]} / X:{full["and_or_xor_xnor"]["xor"]} / XN:{full["and_or_xor_xnor"]["xnor"]} | {full["compare_related"]} | 1.000 |
| `segmented_error_tolerant_voter` | {seg["generic"].get("cells", "n/a")} | {seg["generic"].get("wire_bits", "n/a")} | {seg["mux_count"]} | A:{seg["and_or_xor_xnor"]["and"]} / O:{seg["and_or_xor_xnor"]["or"]} / X:{seg["and_or_xor_xnor"]["xor"]} / XN:{seg["and_or_xor_xnor"]["xnor"]} | {seg["compare_related"]} | {fmt_ratio(full_ratio)} |

高层 cell 观察：

| module | high-level cell examples |
| --- | --- |
| `full_32bit_voter` | {", ".join(f"{k}:{v}" for k, v in sorted(full["high"]["cell_types"].items())[:12]) or "n/a"} |
| `segmented_error_tolerant_voter` | {", ".join(f"{k}:{v}" for k, v in sorted(seg["high"]["cell_types"].items())[:12]) or "n/a"} |

## 5. 时序/关键路径对比
当前没有真实 STA 与 liberty delay，因此以下结果只给出 generic gate-level 逻辑层级趋势。

| module | estimated critical path | logic levels or ABC delay | notes |
| --- | --- | ---: | --- |
| `full_32bit_voter` | full-width abs-diff / compare -> agreement select -> vote mux | {full["logic_levels"] or "n/a"} | critical outputs: {", ".join(full["critical_outputs"]) or "n/a"} |
| `segmented_error_tolerant_voter` | high-equal / low-diff / wrap-diff / boundary check -> median/reference fallback mux | {seg["logic_levels"] or "n/a"} | critical outputs: {", ".join(seg["critical_outputs"]) or "n/a"} |

如果没有真实 timing，请说明只能给出 generic delay trend。当前即属于该情况。

## 6. 功耗/切换活动近似对比
该部分不是绝对功耗，仅用于相同激励下的动态切换趋势参考。

随机激励设置：
- 随机向量数：`10000`
- `strict = 0`
- `ref_sel = 2'b00`
- `t_low = 8`
- `t_wrap = 8`
- 两个 testbench 使用相同 `xorshift32` 初始种子 `32'h1badf00d`，并按 5 类伪随机场景混合激励：
  `r0-r1 close`、`r0-r2 close`、`r1-r2 close / r0 outlier`、`r1-r2 boundary close`、`fully unrelated random`。

| module | random vectors | output toggles | internal observed toggles | relative activity |
| --- | ---: | ---: | ---: | ---: |
| `full_32bit_voter` | {full["activity"].get("vectors", "n/a")} | {full["activity"].get("total_output_toggles", "n/a")} | {full["activity"].get("internal_observed_toggles", "n/a")} | 1.000 |
| `segmented_error_tolerant_voter` | {seg["activity"].get("vectors", "n/a")} | {seg["activity"].get("total_output_toggles", "n/a")} | {seg["activity"].get("internal_observed_toggles", "n/a")} | {fmt_ratio(activity_ratio)} |

活动 proxy 说明：
- 这里使用 `(total_output_toggles + internal_observed_toggles) * generic_total_cells` 作为相对动态切换强度参考。
- 对应 VCD 文件：
  - [full_32bit_voter_activity.vcd]({RAW_DIR / "full_32bit_voter_activity.vcd"})
  - [segmented_error_tolerant_voter_activity.vcd]({RAW_DIR / "segmented_error_tolerant_voter_activity.vcd"})

## 7. 结果分析
{chr(10).join(analysis_lines)}

## 8. 结论
{chr(10).join(conclusion)}
"""

    SUMMARY_PATH.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
