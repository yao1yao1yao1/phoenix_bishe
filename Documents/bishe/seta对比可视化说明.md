# SETA对比可视化说明

## 1. 文档目的

本说明文档用于对比：

1. 之前已经生成的 phoeniX 可视化结果。
2. 新加入 `SETA` 加法器后重新运行得到的结果。

本次重点说明的问题不是“SETA 是否在所有指标上都优于旧方案”，而是：

1. `SETA` 在当前仓库里带来了什么新的实际能力。
2. 它相对于之前已可视化的结果，在哪些方面更有优势。
3. 它当前仍然存在哪些限制。


## 2. 本次新增数据来源

本次对比使用的最新数据来自以下文件：

1. 当前精确模式回归：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260418_005040/summary.txt)
2. 当前 SETA 回归（论文式 `i = 7` 修正版）：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260418_seta_i7/summary.txt)
3. 旧版激进 CSA 短跑回归：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260418_010258/summary.txt)
4. 当前 SETA 主机侧图像评估日志：[image_seta_comparison_i7.log](/home/zyao/phoeniX-main/test_logs/manual/image_seta_comparison_i7.log)

对比基线来自之前的可视化数据：

1. [visualization_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations/visualization_data.json)
2. [phoeniX_测例可视化说明.md](/home/zyao/phoeniX-main/Documents/bishe/phoeniX_测例可视化说明.md)


## 3. 新生成的可视化文件

本次新增图表位于：

1. [seta_regression_enablement.svg](visualizations_seta/seta_regression_enablement.svg)
2. [seta_bubble_sort_focus.svg](visualizations_seta/seta_bubble_sort_focus.svg)
3. [seta_image_tradeoff.svg](visualizations_seta/seta_image_tradeoff.svg)
4. [seta_image_output_compare.svg](visualizations_seta/seta_image_output_compare.svg)
5. [seta_visualization_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_visualization_data.json)

本次新增脚本为：

1. [evaluate_seta_comparison.py](/home/zyao/phoeniX-main/evaluate_seta_comparison.py)
2. [generate_seta_comparison_visualizations.py](/home/zyao/phoeniX-main/generate_seta_comparison_visualizations.py)


## 4. 与之前可视化结果相比，SETA 的主要优势

### 4.1 最大优势：可以在“ALU 近似真正开启”的情况下保持现有回归稳定

之前的“安全近似模式”虽然回归通过，但其核心特点是：

1. `alucsr = 0`
2. 也就是说 ALU 实际上仍然保持精确

因此，之前的可视化结果更多说明：

1. 平台支持近似模式框架
2. 但并没有真正验证“开启 ALU 近似后还能否稳定运行”

加入 `SETA` 后，本次重新跑出的结果表明：

1. `alucsr = 0x3` 时，现有保留回归依然是 `Passed: 7, Failed: 0`
2. 这意味着平台第一次在**ALU 近似实际开启**的情况下，仍然保持了当前这组 sample/user 程序的稳定通过

这一点是相对于之前可视化结果最关键的新增优势。

### 4.2 相对于旧版激进 CSA，SETA 的程序级稳定性明显更好

本次又补跑了一轮旧版激进 `CSA` 配置：

1. `alucsr = 0x1`

结果显示：

1. `bubble_sort` 在该配置下超时，未能完成

而对比之下：

1. `SETA (alucsr = 0x3)` 下 `bubble_sort` 可以正常结束
2. 其完成周期与精确模式一致，均为 `37818`

这说明在当前仓库实现里，`SETA` 相比旧版激进 `CSA` 的现实优势是：

1. 更适合作为“真正打开 ALU 近似”时的可运行方案
2. 更适合作为第二条可切换近似加法路径集成到现有平台里

### 4.3 平台能力层面的优势：增加了第二种 ALU 近似电路选项

加入 `SETA` 后，平台现在具备：

1. 精确加法器
2. 原有 `CSA` 近似加法器
3. 新的 `SETA` 加法器
4. 运行时通过 `alucsr` 切换

因此它的优势不只是“某个数值更好”，而是：

1. ALU 近似路径从单一方案变成了可比较、可选择、可扩展的多电路框架
2. 后续可以基于不同 workload 选择更合适的近似电路


## 5. 本次对比中需要如实说明的限制

### 5.1 在当前图像模糊 workload 上，SETA 的图像误差并没有优于之前的 CSA 结果

根据 [image_seta_comparison_i7.log](/home/zyao/phoeniX-main/test_logs/manual/image_seta_comparison_i7.log)：

1. `SETA` 的 `MAE = 42.168`
2. `NMAE = 16.53%`
3. `Changed pixels = 100.00%`

而之前可视化中的激进 `CSA` 为：

1. `MAE = 25.831`
2. `NMAE = 10.13%`
3. `Changed pixels = 99.48%`

也就是说，在当前这组 `16x16` 合成图像 + `3x3 blur` 的主机侧评测中：

1. `SETA` 没有表现出比旧版 `CSA` 更好的图像质量

### 5.2 因此，SETA 当前的优势不是“图像质量更好”，而是“程序级稳定性更强”

这点在汇报中应明确区分：

1. 图像质量维度：当前 `SETA` 不占优
2. 程序稳定性维度：当前 `SETA` 明显优于旧版激进 `CSA`
3. 平台扩展性维度：`SETA` 让 ALU 近似从单一路径变成多路径可选


## 6. 适合汇报时直接使用的结论

可以直接用下面这段作为汇报表述：

“与之前的可视化结果相比，SETA 集成后的最大优势，不是当前图像模糊测试中的误差更小，而是它使 phoeniX 平台能够在真正开启 ALU 近似的情况下，依然保持现有 sample 和 user 程序回归通过。此前的安全近似模式虽然可以通过回归，但实际上 `alucsr=0`，ALU 仍然保持精确；而本次 `SETA` 配置 `alucsr=0x3` 下，保留回归仍然达到 7 项通过，说明 SETA 在程序级稳定性上更适合作为运行时可切换的近似 ALU 路径。进一步与旧版激进 CSA 对比，SETA 能让代表性程序 bubble_sort 正常结束，而激进 CSA 会超时，因此 SETA 当前最现实的优势是提升了 ALU 近似模式下的平台可运行性与设计空间。” 


## 7. 复现方式

重新生成本次对比图表，可执行：

```bash
python3 evaluate_seta_comparison.py > test_logs/manual/image_seta_comparison_i7.log
python3 generate_seta_comparison_visualizations.py
```
