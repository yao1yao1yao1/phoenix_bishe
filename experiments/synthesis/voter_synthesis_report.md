# Voter 综合对比实验报告

## 1. 实验目的

本实验对 `ATMR` 中三类 standalone voter 进行综合对比：

1. `full_32bit_voter`
2. `seg_original`
3. `seg_high_adj_wrap_light`

目标是比较不同 voter 的逻辑规模 proxy，观察 segmented voter 是否具备相对 full voter 的低开销潜力，并为论文中的面积、关键路径趋势和功耗趋势分析提供可复现实验依据。

## 2. 综合环境

| 项目 | 结果 |
| --- | --- |
| `yosys -V` | `Yosys 0.9 (git sha1 1979e0b)` |
| `apt` | 可用：`/usr/bin/apt` |
| `yosys-abc` | 可用：`/usr/bin/yosys-abc` |
| 工艺库 | 未使用 |
| 主流程 | `synth -noabc` + `stat -width` |
| 可选流程 | `abc -g AND,OR,XOR,XNOR,MUX` + `stat -width` |

说明：

1. 本次结果未绑定标准单元库，因此属于 generic logic proxy。
2. `ABC` 结果可用于补充 generic gate mapping 视角，但仍不等同于真实后端面积/时序/功耗。
3. 未进行真实 STA、功耗仿真或工艺映射。

## 3. 模块说明

### 3.1 full_32bit_voter

文件：`experiments/synthesis/voter_full_32bit_standalone.v`

保留完整 ATMR full voter 关键行为：

1. 完整 `32` 位精确多数优先。
2. `strict=1` 时回退参考 lane。
3. `strict=0` 时使用完整 `32` 位有符号差值绝对值进行 close 判断。
4. 参考 lane close 时输出参考 lane。
5. 非参考 close 时输出 signed median。
6. 无 close 时回退精确 lane 或 `F-ATMR` median。

### 3.2 seg_original

文件：`experiments/synthesis/voter_seg_original_standalone.v`

分段一致定义为：

```text
high_equal = R_i[31:8] == R_j[31:8]
low_diff_raw = abs_unsigned(R_i[7:0] - R_j[7:0])
seg_agree = high_equal && low_diff_raw <= 8
```

该 standalone 不包含：

1. 完整 `32` 位 `full_diff`
2. 完整 `32` 位 `full_close`
3. `guard_for_full`
4. `hybrid_guarded`
5. `high_adjacent wrap`

说明：为了统一对比接口，模块保留了 `agreement_threshold` 输入端口，但内部 segmented 判定仍固定使用 `8` 作为低位阈值。

### 3.3 seg_high_adj_wrap_light

文件：`experiments/synthesis/voter_seg_light_wrap_standalone.v`

`seg_agree_light` 定义为：

```text
(high_equal && low_diff_raw <= 8)
||
(high_adjacent && low_diff_wrap <= 8 && boundary_direction_ok)
```

其特征为：

1. 允许高位 `[31:8]` 相邻。
2. 使用低 `8` 位环形距离 `low_diff_wrap`。
3. 使用 `boundary_direction_ok` 约束跨边界方向。
4. `high_diff > 1` 会被拒绝。

该 standalone 明确不包含：

1. 完整 `32` 位 `full_diff`
2. 完整 `32` 位 `full_close`
3. `guard_for_full`
4. `hybrid_guarded`

## 4. 综合脚本与输出

本次实验使用以下文件：

1. `experiments/synthesis/voter_full_32bit_standalone.v`
2. `experiments/synthesis/voter_seg_original_standalone.v`
3. `experiments/synthesis/voter_seg_light_wrap_standalone.v`
4. `experiments/synthesis/voter_compare_top.v`
5. `experiments/synthesis/voter_area_compare.ys`
6. `experiments/synthesis/run_voter_synthesis.sh`
7. `experiments/synthesis/parse_voter_synthesis.py`

一键执行命令：

```bash
bash experiments/synthesis/run_voter_synthesis.sh
```

主要输出：

1. `experiments/synthesis/results/voter_synthesis.log`
2. `experiments/synthesis/results/full_32bit_stat.txt`
3. `experiments/synthesis/results/seg_original_stat.txt`
4. `experiments/synthesis/results/seg_light_wrap_stat.txt`
5. `experiments/synthesis/results/voter_synthesis_summary.csv`
6. `experiments/synthesis/results/voter_synthesis_summary.md`
7. `experiments/synthesis/results/full_32bit_abc_stat.txt`
8. `experiments/synthesis/results/seg_original_abc_stat.txt`
9. `experiments/synthesis/results/seg_light_wrap_abc_stat.txt`
10. `experiments/synthesis/results/voter_synthesis_summary_abc.csv`
11. `experiments/synthesis/results/voter_synthesis_summary_abc.md`

## 5. 综合结果表

### 5.1 Generic synthesis (`synth -noabc`)

| module | total cells | wire bits | mux count | and family | or family | xor/xnor family | add/sub/compare related cells | relative cell ratio vs full |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `full_32bit_voter` | 2386 | 2972 | 522 | 847 | 319 | 424 | 0 | 1.000 |
| `seg_original` | 1512 | 1922 | 447 | 388 | 280 | 280 | 0 | 0.634 |
| `seg_high_adj_wrap_light` | 2422 | 3127 | 474 | 640 | 543 | 598 | 0 | 1.015 |

### 5.2 ABC generic-gate mapping (`abc -g AND,OR,XOR,XNOR,MUX`)

| module | total cells | wire bits | mux count | and family | or family | xor/xnor family | add/sub/compare related cells | relative cell ratio vs full |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `full_32bit_voter` | 2056 | 4296 | 207 | 724 | 711 | 246 | 0 | 1.000 |
| `seg_original` | 1472 | 2871 | 217 | 508 | 527 | 69 | 0 | 0.716 |
| `seg_high_adj_wrap_light` | 2133 | 4265 | 219 | 889 | 611 | 197 | 0 | 1.037 |

说明：

1. `synth` 之后算术/比较器已被映射为 generic gates，因此 `add/sub/compare related cells` 在最终 gate-level `stat` 中为 `0`。
2. 如果需要保留 `$add/$sub/$lt/$le/$eq` 等高层运算单元统计，需要在更早的中间表示阶段单独 `stat`。

## 6. 结果分析

### 6.1 是否明显低于 full voter

是。`seg_original` 在两组结果中都明显低于 `full_32bit_voter`：

1. generic flow：`1512` vs `2386`，相对降低 `36.63%`
2. ABC flow：`1472` vs `2056`，相对降低 `28.40%`

这与“高位等值 + 低位 `8` 位差值”避免完整 `32` 位差值链路的直觉一致。

### 6.2 seg_light_wrap 是否介于 full 与 seg_original 之间

不是。本次综合结果显示 `seg_high_adj_wrap_light` 略高于 `full_32bit_voter`：

1. generic flow：`2422` vs `2386`，比 full 高 `1.51%`
2. ABC flow：`2133` vs `2056`，比 full 高 `3.75%`

因此当前 standalone 结果不满足理论顺序：

```text
full > light_wrap > seg_original
```

实际观测到的顺序为：

```text
light_wrap >= full > seg_original
```

### 6.3 可能原因

若结果与直觉不一致，当前设计下较合理的解释包括：

1. 三个 standalone 都保留了完整的 exact-majority 优先和 signed median fallback，这部分公共逻辑本身就不小。
2. `seg_high_adj_wrap_light` 为了处理跨 `bit7/bit8` 边界的小误差，增加了三组高位相邻判断、三组低位 wrap、三组边界方向窗口判断，其额外判定网络没有被完整 `32` 位差值逻辑明显压过。
3. `full_32bit_voter` 中的差值/比较在 Yosys generic mapping 下被较有效地折叠成 `MUX/XOR/AND/OR` 网络，导致其 cell 数没有想象中高。
4. 当前没有工艺库，generic gate 数量只能反映一种逻辑规模 proxy，不保证与真实标准单元面积严格同序。

### 6.4 从论文角度如何解释

本次结果更适合支持以下表述：

1. `seg_original` 是当前三者中最明显的低开销候选。
2. `seg_high_adj_wrap_light` 在图像质量上优于 `seg_original`，但其边界修正逻辑并非“零成本”，当前 standalone cell proxy 甚至略高于 full voter。
3. 因此，`light_wrap` 更像是质量与结构复杂度之间的折中方案，而不是已经被综合证明的低面积方案。

## 7. 与图像评估结果结合

来自 `experiments/image_benchmarks/results/segmented_voter_low_cost_wrap_summary.csv` 的现有结果如下：

| voter | MAE | PSNR | SSIM | cost_score |
| --- | ---: | ---: | ---: | ---: |
| `full_32bit_voter` | 1.4870 | 55.07 | 0.9204 | 288 |
| `seg_original` | 1.5796 | 52.63 | 0.9191 | 120 |
| `seg_high_adj_wrap_light` | 1.5388 | 53.09 | 0.9196 | 192 |

结合图像质量与综合 proxy，可得到：

1. `full_32bit_voter` 图像质量最稳。
2. `seg_original` 逻辑规模最低，但质量相对最弱。
3. `seg_high_adj_wrap_light` 在不使用完整 `32` 位差值兜底的前提下，改善了 `seg_original` 对边界小误差的误拒绝，图像质量比 `seg_original` 更接近 full voter。
4. 但当前 standalone 综合并未显示 `seg_high_adj_wrap_light` 的 cell count 低于 full voter，因此不能把它直接描述为“更低面积”方案。

## 8. Critical Path Proxy

当前没有真实 timing report，因此只能给出理论关键路径 proxy：

| voter | critical path proxy |
| --- | --- |
| `full_32bit_voter` | `32` 位差值/绝对值/比较 + 结果选择 MUX |
| `seg_original` | `24` 位等值比较 + `8` 位低位差值比较 + 结果选择 MUX |
| `seg_high_adj_wrap_light` | `24` 位等值/相邻比较 + `8` 位 low wrap + boundary window compare + 结果选择 MUX |

不能将以上内容表述为真实时序结论。真实 timing 仍需工艺库、时序约束和 STA。

## 9. Power Proxy

当前没有真实功耗仿真，不能直接声称某一 voter 功耗一定更低。可使用的 proxy 包括：

1. total cell count
2. 逻辑深度趋势
3. 是否存在完整 `32` 位 carry/sub chain
4. 是否主要局限于 `8` 位 low diff 逻辑
5. high/low 分段逻辑是否具备门控潜力

论文中建议明确写明：

> 当前结果为逻辑规模 proxy，不等同于真实后端功耗。真实功耗需结合工艺库、时序约束和 SAIF/VCD 切换活动进行功耗分析。

## 10. 论文建议表述

可直接使用如下结论性表述：

> 为比较不同 ATMR voter 的硬件开销，本文将完整 `32` 位 voter、原始分段 voter 以及 high-adjacent light-wrap 分段 voter 分别拆分为 standalone 组合逻辑模块，并在 Yosys 环境下进行综合对比。结果显示，原始分段 voter 的逻辑规模明显低于完整 `32` 位 voter，表明“高位等值 + 低位 8 位差值”的分段判定具有较好的低开销潜力；与此同时，high-adjacent light-wrap voter 虽然在图像质量上优于原始分段 voter，但由于额外引入了高位相邻、低位环形距离和边界方向窗口等判定逻辑，其当前 standalone cell proxy 并未低于完整 `32` 位 voter。因而，full voter 仍可作为默认质量最稳方案，seg_original 可作为最低开销候选，而 seg_high_adj_wrap_light 更适合作为质量与结构复杂度之间的折中方案。需要指出的是，本文综合结果仍属于 generic logic proxy，功耗优势仍需后续结合工艺库、时序约束及 SAIF/VCD 切换活动进一步验证。
