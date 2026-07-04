# SETA 性能进展与误差对比说明

## 1. 文档目的

本文档面向“参考论文 + 当前 Phoenix 集成结果”的联合汇报，目标是回答下面三个问题：

1. 参考论文《Approximate adder design with simplified lower-part approximation》时，`SETA` 的核心性能收益是什么。
2. 当前 `phoeniX` 集成 `SETA` 后，已经实测到哪些进展。
3. 当前版本是否已经在 `Phoenix` 上复现了论文中强调的“性能提升 + 误差缩小”，如果没有，差距主要在哪里。


## 2. 数据来源

本次说明基于以下资料生成：

1. 论文 PDF：
   [Approximate adder design with simplified lower-part approximation.pdf](</home/zyao/phoeniX-main/Documents/bishe/Approximate adder design with simplified lower-part approximation.pdf>)
2. 当前 Phoenix SETA 对比数据：
   [seta_visualization_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_visualization_data.json)
3. 当前 RTL：
   [Arithmetic_Logic_Unit.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:421)
4. 当前主机侧 SETA 评估模型：
   [evaluate_seta_comparison.py](/home/zyao/phoeniX-main/evaluate_seta_comparison.py:46)
5. 本次新增可视化脚本：
   [generate_seta_paper_progress_visualizations.py](/home/zyao/phoeniX-main/generate_seta_paper_progress_visualizations.py)


## 3. 新增可视化结果

本次新增两张图和一份数据文件：

1. [seta_paper_reference_tradeoff.svg](visualizations_seta/seta_paper_reference_tradeoff.svg)
2. [seta_phoenix_progress_gap.svg](visualizations_seta/seta_phoenix_progress_gap.svg)
3. [seta_paper_progress_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_paper_progress_data.json)
4. [seta_revision_logic_compare.svg](visualizations_seta/seta_revision_logic_compare.svg)
5. [seta_revision_error_compare.svg](visualizations_seta/seta_revision_error_compare.svg)
6. [seta_revision_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_revision_data.json)
7. [seta_trigger_sweep_tradeoff.svg](visualizations_seta/seta_trigger_sweep_tradeoff.svg)
8. [seta_trigger_sweep_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_trigger_sweep_data.json)

它们与之前已有的图配合使用：

1. [seta_regression_enablement.svg](visualizations_seta/seta_regression_enablement.svg)
2. [seta_bubble_sort_focus.svg](visualizations_seta/seta_bubble_sort_focus.svg)
3. [seta_image_tradeoff.svg](visualizations_seta/seta_image_tradeoff.svg)
4. [seta_image_output_compare.svg](visualizations_seta/seta_image_output_compare.svg)


## 4. 参考论文里，SETA 的性能收益是什么

根据本地 PDF 的 Table I 和 Table II，论文强调的收益主要是**硬件级收益**，不是程序 cycle 加速。可归纳为：

1. `SETA` 相比精确 `RCA`，目标是显著降低面积、功耗和延迟。
2. `SETA` 相比旧的近似加法器，目标是取得更好的能效折中。
3. 在误差方面，论文给出的口径是“精度仍可接受”，不是“误差消失”。

基于本地 PDF 中 Table II 的**打印数值**直接计算，可得到：

1. `SETA vs RCA`
   面积约降低 `40.02%`
   延迟约降低 `52.51%`
   功耗约降低 `47.69%`
2. `SETA vs ETAI`
   面积约降低 `12.96%`
   功耗约降低 `8.66%`
   延迟表中相同，均为 `0.85 ns`
   `NMED` 稍高，约增加 `2.55%`
3. `Table I` 显示在论文测试配置下，`i = 7` 的 `PNP` 最低，因此被视为最优功耗-精度折中点。

这部分对应图：

1. [seta_paper_reference_tradeoff.svg](visualizations_seta/seta_paper_reference_tradeoff.svg)


## 5. 当前 Phoenix 上已经实测到的进展

### 5.1 已经实现的进展：程序级稳定性

这部分是当前仓库已经实测到、可以直接站住脚的进展：

1. `SETA` 模式下，`alucsr=0x3` 时 ALU 近似是真正开启的。
2. 在把 RTL 修正为论文式单触发位 `i = 7` 后，`SETA` 模式仍保持：
   `Passed: 7`
   `Failed: 0`
3. 代表性程序 `bubble_sort` 在：
   `exact` 下正常结束，`37818 cycles`
   `SETA` 下正常结束，`37818 cycles`
4. 相比旧的激进 `CSA (alucsr=0x1)`，`SETA` 更稳定，因为激进 `CSA` 下 `bubble_sort` 会超时。

这说明当前 Phoenix 集成 `SETA` 后最明确的收益是：

1. **ALU 近似真正开启后，程序仍能稳定运行**
2. **SETA 比旧的激进 CSA 更适合作为当前仓库中的运行时近似 ALU 路径**

这部分对应图：

1. [seta_phoenix_progress_gap.svg](visualizations_seta/seta_phoenix_progress_gap.svg)
2. [seta_regression_enablement.svg](visualizations_seta/seta_regression_enablement.svg)
3. [seta_bubble_sort_focus.svg](visualizations_seta/seta_bubble_sort_focus.svg)
4. [seta_revision_logic_compare.svg](visualizations_seta/seta_revision_logic_compare.svg)


### 5.2 目前没有实测到的进展：程序执行周期提升

当前仓库的数据**没有显示出程序运行周期缩短**。相反，现有 sample/user 程序中：

1. `exact` 与 `SETA` 的回归执行周期保持一致
2. 例如 `bubble_sort` 在两种模式下都是 `37818 cycles`

因此，本次汇报中“性能提升”应优先表述为：

1. 硬件级潜在收益：来自论文
2. 系统级已实现收益：来自 Phoenix 当前实测的可运行性提升

不建议把当前结果表述成：

1. “SETA 已在 Phoenix 上带来了程序加速”

因为这一步目前没有实测证据支持。


## 6. 当前 Phoenix 上，误差有没有缩小

### 6.1 对图像 blur workload 而言，修正为论文式 `i = 7` 后仍没有看到误差缩小

当前 `Phoenix` 的主机侧图像评估结果显示：

1. 旧版 `SETA`（修改前）
   `MAE = 42.168`
   `NMAE = 16.53%`
   `Changed = 100.00%`
2. 修正版 `SETA`（论文式 `i = 7`）
   `MAE = 42.168`
   `NMAE = 16.53%`
   `Changed = 100.00%`
3. `CSA aggressive (0x1)`
   `MAE = 25.831`
   `NMAE = 10.13%`
   `Changed = 99.48%`

也就是说，若以当前 blur workload 为基准：

1. 修正版 `SETA` 相比旧版 `SETA` 没有在这组 blur workload 上带来可观测误差变化
2. 相比旧激进 `CSA`，当前 `SETA` 仍然没有取得更小的图像误差
3. 当前这组图像 workload 对 `SETA` 的这次结构修正并不敏感

这部分对应图：

1. [seta_phoenix_progress_gap.svg](visualizations_seta/seta_phoenix_progress_gap.svg)
2. [seta_image_tradeoff.svg](visualizations_seta/seta_image_tradeoff.svg)
3. [seta_image_output_compare.svg](visualizations_seta/seta_image_output_compare.svg)
4. [seta_revision_error_compare.svg](visualizations_seta/seta_revision_error_compare.svg)


### 6.2 把 RTL 修正到论文式触发逻辑后，剩余差距在哪里

这里有一个重要技术点，需要明确说明：

1. 论文中的 SETA 是一个**参考结构**
2. 当前 Phoenix RTL 现在已经修正为**单触发位 `i = 7`** 的 lower-fill 逻辑
3. 因此，之前“RTL 结构不一致”这一层差距已经明显缩小

从代码可以看到：

1. 当前 RTL 在 [Arithmetic_Logic_Unit.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:439) 到 [Arithmetic_Logic_Unit.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:456) 中，
   已经改为仅检查一个触发位 `TRIGGER_BIT`。
2. 当前主机侧评估模型在 [evaluate_seta_comparison.py](/home/zyao/phoeniX-main/evaluate_seta_comparison.py:70) 到 [evaluate_seta_comparison.py](/home/zyao/phoeniX-main/evaluate_seta_comparison.py:88) 中，
   也已经镜像为同样的单触发位实现。

因此，现在更准确的说法是：

1. Phoenix 当前已经完成了“按论文式 `i = 7` 触发规则重写 SETA lower-fill 逻辑”这一步。
2. 但**结构对齐并没有自动带来当前 workload 上的误差缩小**。
3. 当前剩余差距已经从“逻辑形状是否一致”转移到了“在 Phoenix 具体 workload 上，如何继续优化误差表现”。

另外，本次新增的穷举 `8-bit` 加法对比还显示：

1. 修改前旧版 `SETA` 的 `MAE ≈ 51.180`
2. 修改后论文式 `SETA` 的 `MAE ≈ 55.813`
3. `Within 1 LSB` 也从约 `15.02%` 降到约 `13.35%`
4. 但 `|mean bias|` 从约 `12.820` 降到约 `8.188`

这说明：

1. 修正版 `SETA` 在“平均偏置靠近 0”这件事上是更好的
2. 但在当前穷举加法误差的 `MAE` 和 `Within 1 LSB` 指标上并没有更优
3. 所以这一步更像是**结构校正**，而不是**误差优化完成**

这部分对应图：

1. [seta_phoenix_progress_gap.svg](visualizations_seta/seta_phoenix_progress_gap.svg)
2. [seta_revision_logic_compare.svg](visualizations_seta/seta_revision_logic_compare.svg)
3. [seta_revision_error_compare.svg](visualizations_seta/seta_revision_error_compare.svg)


## 7. 汇报时建议如何表述

推荐使用下面这段话：

“参考 SETA 原始论文，其主要优势首先体现在面积、功耗、延迟和能效等硬件级指标上，并在可接受误差范围内维持较好的输出质量。当前 Phoenix 已经进一步把 SETA lower-fill 逻辑修正为更贴近论文的单触发位 `i = 7` 结构，并在此基础上保持了现有 7 个 sample/user 程序稳定通过，代表性程序 bubble_sort 的完成周期仍与精确模式一致，均为 `37818`。这说明本次取得的实质进展有两点：第一，SETA 的 RTL 结构更接近论文；第二，近似 ALU 模式下的平台可运行性依然稳定。需要如实说明的是，这次结构修正尚未在当前图像 blur workload 和穷举 8-bit 加法指标上带来统一的误差缩小，因此它更适合被表述为‘结构校正与平台稳定性保持’，而不是‘误差优化已经完成’。” 


## 8. 一个需要在答辩时主动说明的小问题

本地 PDF 的摘要/结论中给出的百分比，与 Table II 打印出来的数值直接换算后**并不完全一致**。例如：

1. 摘要写到 `area` 和 `power` 分别降低 `67%`、`91%`
2. 但用本地 PDF 的 Table II 数值直接计算，对 `RCA` 的下降约为 `40.02%`、`47.69%`

因此本次新增图表采用的是：

1. 具体柱状图：使用本地 PDF Table I / Table II 的打印数值
2. 文字说明：保留论文摘要里的结论作为参考，但不把它直接当作本地数值图的换算结果

这样在汇报时更稳妥，也更容易回答老师追问。


## 9. 误差优化可以怎么实现，延迟优化如何体现

这次补充的 `trigger sweep` 已经给出一个很直接的答案：

1. **误差优化是可以实现的**
2. 但论文最终设计参数的选择，不能只看单一 workload，而要结合硬件级折中指标

新增图：

1. [seta_trigger_sweep_tradeoff.svg](visualizations_seta/seta_trigger_sweep_tradeoff.svg)

新增数据：

1. [seta_trigger_sweep_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_trigger_sweep_data.json)

### 9.1 当前 sweep 的结论

我们对 `TRIGGER_BIT = 7, 6, 5, 4, 3` 做了扫描，结果显示：

1. 在当前 `16x16 blur` workload 上，
   `i = 4` 的 `blur MAE = 37.831`
   优于当前论文式默认 `i = 7` 的 `blur MAE = 42.168`
2. 但在穷举 `8-bit` 加法上，
   `i = 7` 的 `exhaustive MAE = 55.813`
   反而优于 `i = 4` 的 `exhaustive MAE = 90.813`

这说明：

1. 单一应用 workload 上的最小误差点，不一定等于论文所追求的硬件级最优折中点
2. 如果同时考虑论文 Table I 给出的 `PNP` 指标和当前穷举 `8-bit` 加法结果，则 `i = 7` 仍然是更稳妥的最终实现选择

因此，当前更合理的工程结论是：

1. `trigger sweep` 作为**参数敏感性分析**保留，用于解释不同 `i` 的误差差异
2. 论文正文和 RTL 最终实现统一采用 `SETA_TRIGGER_BIT = 7`
3. 其他 `i` 值保留为分析对照，不作为最终集成配置

### 9.2 延迟优化怎么体现

对于当前这版单触发位 SETA，延迟优化不应该用“程序 cycle 是否缩短”来体现，而应该用**组合逻辑复杂度降低**来体现。

当前 RTL 仍保留 `SETA_TRIGGER_BIT` 参数入口，便于复现实验中的 sweep；但整机默认配置和本文最终设计口径都固定为 `i = 7`：

1. [Arithmetic_Logic_Unit.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:49)

延迟优化主要体现在下面这些结构性指标上：

1. `lower-fill` 的生成不再需要“对所有更高位做 OR 归约”
2. 现在只检查一个触发位 `i`
3. 因此组合逻辑深度更浅、扇出目标更少、路径更短、布线压力更小

当前前后对比里可以直接引用的数字是：

1. 旧版 `SETA`
   `total fill sources = 28`
   `OR2 equivalent = 21`
   `fill logic depth est. = 3`
2. 修正版论文式 `SETA`
   `total fill sources = 7`
   `OR2 equivalent = 0`
   `fill logic depth est. = 1`

如果把 sweep 结果作为分析补充，延迟侧还可以看：

1. `fill fanout targets`
2. 例如：
   `i = 7` 时 fanout target = `7`
   `i = 4` 时 fanout target = `4`
   `i = 3` 时 fanout target = `3`

这意味着：

1. `i` 越小，要被统一灌 `1` 的目标位数越少
2. 从实现角度看，lower-fill 的分发负担会继续减轻
3. 但论文最终没有单独以 fanout 最小为准，而是综合功耗与 `NMED`，最终选择了 `i = 7`
4. 所以**本文的最终设计参数仍固定为 `i = 7`，延迟优化主要体现在单触发位 lower-fill 网络本身的结构简化**

### 9.3 最适合现在汇报的说法

可以直接这样表述：

“论文对 SETA 的低位检测位 `i = 3~7` 做了系统分析，结果显示 `i = 7` 时功耗-NMED 乘积 `PNP` 最优，因此本文将 `i = 7` 确定为最终设计参数，并据此统一了单路 `SETA` 与 `ATMR` 中 `SETA` lane 的实现。补充的 trigger sweep 主要作为敏感性分析使用，用来说明不同 workload 下误差表现的变化趋势，而不是推翻最终参数选择。另一方面，SETA 的延迟优化不应只看程序 cycle，而应看 lower-fill 控制网络的结构简化。当前 Phoenix 已经把原来需要多位 OR 归约的 lower-fill 逻辑收敛成单触发位结构，并显著降低了 fill-source 数量、OR2 等效逻辑和估算逻辑深度，这才是 SETA 延迟优化在当前实现中的主要体现。” 


## 10. 复现方法

重新生成这次新增的论文参考图：

```bash
python3 generate_seta_paper_progress_visualizations.py
python3 generate_seta_revision_visualizations.py
python3 evaluate_seta_trigger_sweep.py
python3 generate_seta_trigger_sweep_visualizations.py
```

如果要同步刷新之前已有的 SETA 对比图：

```bash
python3 evaluate_seta_comparison.py
python3 generate_seta_comparison_visualizations.py
python3 generate_seta_paper_progress_visualizations.py
python3 generate_seta_revision_visualizations.py
```
