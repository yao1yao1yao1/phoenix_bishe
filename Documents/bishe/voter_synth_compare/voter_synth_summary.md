# full_32bit_voter 与 segmented_error_tolerant_voter 综合对比报告

## 1. 对比目标
比较 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 的独立综合开销。

- `full_32bit_voter` 使用完整 32 位等值/全宽差值判断。
- `segmented_error_tolerant_voter` 使用高位段一致 + 低位阈值 + 边界分段一致。
- 目标是评估分段表决器是否降低硬件开销，以及边界判断与中位值回退是否带来额外成本。

## 2. 综合环境
- `yosys` 版本：`Yosys 0.9 (git sha1 1979e0b)`
- `yosys-abc` 可用性：`/usr/bin/yosys-abc`
- `iverilog` 版本：`Icarus Verilog version 13.0 (stable) (v13_0)`
- liberty 搜索结果：环境中发现了 `.lib` 文件，但仅包含触发器或缺少组合逻辑面积信息，因此未作为可用标准单元库使用。
- 使用脚本：
  - [synth_full_32bit_voter.ys](/home/zyao/phoeniX-main/Documents/bishe/voter_synth_compare/synth_full_32bit_voter.ys)
  - [synth_segmented_voter.ys](/home/zyao/phoeniX-main/Documents/bishe/voter_synth_compare/synth_segmented_voter.ys)
  - [run_voter_synth_compare.sh](/home/zyao/phoeniX-main/Documents/bishe/voter_synth_compare/run_voter_synth_compare.sh)
- top module：
  - `full_32bit_voter_for_synth`
  - `segmented_error_tolerant_voter`

当前环境未找到标准单元库，因此无法得到真实工艺下的面积/延迟/功耗，只能给出 generic cell count、逻辑层级和 ABC 估计延迟趋势。

## 3. 模块接口与可比性说明
- `segmented_error_tolerant_voter` 直接使用现有接口：`r0/r1/r2/t_low/t_wrap/strict/ref_sel -> vote/fault_flag/exact_lane_outlier/seg_* / boundary_12`。
- 新增 [full_32bit_voter_for_synth.v](/home/zyao/phoeniX-main/Modules/full_32bit_voter_for_synth.v) 作为独立综合 wrapper，保持与 segmented 基本一致的顶层端口，不修改现有 `ATMR/SETA/CSA` 主路径。
- `full_32bit_voter_for_synth` 的核心投票决策仍保持 full 32-bit ATMR voter 语义：完整精确多数优先、32 位差值阈值判断、reference fallback、median fallback。
- 为了接口对齐，`full_32bit_voter_for_synth` 接收 `t_wrap` 但不参与核心判决；`boundary_12` 固定为 `0`，仅作为对齐观测口。
- `full_32bit_voter_for_synth` 中的 `seg_01/seg_02/seg_12` 复用为 full-width pair agreement 观测信号，用于活动统计，不改变核心 vote 决策。

## 4. 面积/逻辑规模对比
下表中的 `total cells` 与 `wire bits` 来自 generic ABC 映射后的 `stat`；`compare/sub/add related cells` 来自同一模块在 ABC 前的高层 `stat -width`。

| module | total cells | wire bits | mux count | and/or/xor/xnor count | compare/sub/add related cells | relative cell ratio |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| `full_32bit_voter` | 1993 | 2154 | 178 | A:707 / O:682 / X:88 / XN:131 | 20 | 1.000 |
| `segmented_error_tolerant_voter` | 1608 | 1819 | 164 | A:618 / O:547 / X:36 / XN:57 | 32 | 0.807 |

高层 cell 观察：

| module | high-level cell examples |
| --- | --- |
| `full_32bit_voter` | $eq_2:2, $eq_32:3, $le_32:6, $le_33:3, $logic_and_1:6, $logic_not_1:3, $logic_or_1:10, $mux_1:2, $mux_32:9, $mux_33:3, $neg_33:3, $pmux_32:1 |
| `segmented_error_tolerant_voter` | $eq_2:2, $eq_24:3, $ge_24:1, $ge_32:4, $ge_8:3, $le_25:1, $le_32:4, $le_9:5, $logic_and_1:8, $logic_or_1:3, $mux_1:4, $mux_25:1 |

## 5. 时序/关键路径对比
当前没有真实 STA 与 liberty delay，因此以下结果只给出 generic gate-level 逻辑层级趋势。

| module | estimated critical path | logic levels or ABC delay | notes |
| --- | --- | ---: | --- |
| `full_32bit_voter` | full-width abs-diff / compare -> agreement select -> vote mux | 85 | critical outputs: vote |
| `segmented_error_tolerant_voter` | high-equal / low-diff / wrap-diff / boundary check -> median/reference fallback mux | 40 | critical outputs: vote |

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
| `full_32bit_voter` | 10000 | 163901 | 16001 | 1.000 |
| `segmented_error_tolerant_voter` | 10000 | 163901 | 19846 | 0.824 |

活动 proxy 说明：
- 这里使用 `(total_output_toggles + internal_observed_toggles) * generic_total_cells` 作为相对动态切换强度参考。
- 对应 VCD 文件：
  - [full_32bit_voter_activity.vcd](/home/zyao/phoeniX-main/Documents/bishe/voter_synth_compare/voter_synth_raw/full_32bit_voter_activity.vcd)
  - [segmented_error_tolerant_voter_activity.vcd](/home/zyao/phoeniX-main/Documents/bishe/voter_synth_compare/voter_synth_raw/segmented_error_tolerant_voter_activity.vcd)

## 7. 结果分析
- `segmented_error_tolerant_voter` 的 generic ABC cell 数为 `1608`，低于 `full_32bit_voter` 的 `1993`，相对比例为 `0.807`。
- segmented 方案在高层单元统计里表现出更多比较/差值相关节点，说明 `boundary_12`、`abs_high_diff`、`wrap_low_diff` 一类边界逻辑确实带来了附加成本。
- segmented 仍然额外引入了 `low_diff`、`low_wrap_diff`、`high_adjacent_12` 和 `median3_signed` 路径，因此并不是所有 cell 家族都会同步下降。

## 8. 结论
- 本次 generic synthesis 结果支持如下表述：分段表决器在保持 ATMR 误差容忍判据的同时，相对 full 32-bit voter 降低了表决逻辑规模。
- 由于当前环境没有可用标准单元库和真实功耗流，本报告中的 timing 与 activity 只代表相同工具、相同激励下的相对趋势，不应直接解释为工艺级面积、ns 延迟或 mW 功耗。
