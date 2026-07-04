# phoeniX测例可视化说明

## 1. 文档目的

本说明文档用于将当前已经完成的 `phoeniX` 测例评估结果转化为便于汇报展示的图形材料，重点覆盖两部分内容：

1. 现有回归测例在精确模式与近似模式下的运行情况。
2. 图像处理类测例在 ALU 近似配置下的误差指标与输出差异。

本次可视化直接基于仓库中已经保留的日志文件生成，不引入额外手工整理数据。


## 2. 数据来源

本次图表使用的数据来自以下文件：

1. 精确模式回归汇总：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
2. 近似模式回归汇总：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)
3. 图像近似评估日志：[image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log)
4. 图像评估脚本：[evaluate_image_approx.py](/home/zyao/phoeniX-main/evaluate_image_approx.py)
5. 可视化生成脚本：[generate_test_visualizations.py](/home/zyao/phoeniX-main/generate_test_visualizations.py)


## 3. 与论文评测思路的对应关系

论文 [A_Reconfigurable_Approximate_Computing_RISC-V_Platform_for_Fault-Tolerant_Applications.pdf](/home/zyao/phoeniX-main/Documents/bishe/A_Reconfigurable_Approximate_Computing_RISC-V_Platform_for_Fault-Tolerant_Applications.pdf) 在图像处理场景下强调的是**应用级输出质量评估**，例如通过 `MSE` 与 `PSNR` 来判断图像质量是否仍然可接受。

当前本地 ALU 近似评估虽然没有直接采用 `PSNR`，但评测思路是一致的，都是从“最终应用输出是否仍然可接受”来判断近似配置是否可用。当前使用的本地指标包括：

1. `MAE`：平均绝对误差
2. `NMAE`：归一化平均绝对误差
3. `MaxAE`：最大绝对误差
4. `Changed pixels`：发生变化的像素比例
5. `Pixels within 1 LSB`：误差不超过 1 个灰度级的像素比例

其中前四项用于判定是否通过当前阈值，最后一项用于补充说明结果与精确模式的接近程度。


## 4. 生成的可视化文件

生成后的图表位于：

1. [Documents/bishe/visualizations/regression_mode_matrix.svg](visualizations/regression_mode_matrix.svg)
2. [Documents/bishe/visualizations/regression_cycles.svg](visualizations/regression_cycles.svg)
3. [Documents/bishe/visualizations/image_metrics_dashboard.svg](visualizations/image_metrics_dashboard.svg)
4. [Documents/bishe/visualizations/image_outputs.svg](visualizations/image_outputs.svg)
5. [Documents/bishe/visualizations/visualization_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations/visualization_data.json)


## 5. 图表说明

### 5.1 回归状态矩阵

图表：

![Regression Matrix](visualizations/regression_mode_matrix.svg)

用途：

1. 展示现有 sample 与 user 测例在 `exact` 与 `approx` 两种模式下的通过情况。
2. 明确指出当前保留的 7 个可运行测例在两种模式下均通过。
3. 显示 `user/fibonacci_assembly` 被跳过的原因是缺少标准入口文件，而不是运行失败。

适合汇报时说明：

1. 模式切换机制已经加入自动化流程。
2. 当前安全近似模式不会破坏现有回归正确性。

### 5.2 执行周期对比

图表：

![Regression Cycles](visualizations/regression_cycles.svg)

用途：

1. 对比各测例在精确模式和当前近似模式下的执行周期。
2. 说明当前保留的近似模式配置下，各测例周期保持一致。

适合汇报时说明：

1. 当前默认近似模式保持 `alucsr=0`，只启用 `mulcsr/divcsr` 的近似配置。
2. 因此在这组控制敏感、规模较小的测例上，没有观察到执行周期变化。
3. 这说明当前近似模式的目标更偏向“安全引入近似能力”，而不是在这一组样例上追求立刻可见的性能变化。

### 5.3 图像误差指标面板

图表：

![Image Metrics Dashboard](visualizations/image_metrics_dashboard.svg)

用途：

1. 逐项展示 `MAE`、`NMAE`、`MaxAE`、`Changed pixels` 与 `Pixels within 1 LSB`。
2. 用阈值线直观判断不同 `alucsr` 配置是否超限。
3. 形成“哪种配置可以接受，哪种配置不能接受”的可视化证据。

适合汇报时说明：

1. 激进配置 `0x001` 和中等配置 `0x0f9` 在多个指标上明显超过阈值。
2. 保守配置 `0x7f9` 与精确结果一致，因此能够通过。
3. 当前结论不是“ALU 绝对不能近似”，而是“ALU 近似必须按 workload 和误差阈值进行验证”。

### 5.4 图像输出与误差热图

图表：

![Image Outputs](visualizations/image_outputs.svg)

用途：

1. 展示输入图像、精确 blur 输出、三种 ALU 配置下的近似输出。
2. 通过绝对误差热图显示误差集中区域和误差强度。
3. 将“数字指标超限”转化为“视觉上可以看到的问题”。

适合汇报时说明：

1. 激进和中等配置不只是指标变差，图像输出本身也出现了明显偏移。
2. 保守配置的误差热图为零，说明它在该测例上与精确结果一致。


## 6. 当前可直接汇报的结论

基于当前图表，可以直接归纳出以下结论：

1. 现有保留回归测例在精确模式和当前安全近似模式下都能稳定通过。
2. 当前默认近似模式没有破坏功能正确性，也没有在这组样例上引入额外执行周期变化。
3. 对图像模糊类 workload 而言，激进和中等强度的 `alucsr` 配置会导致不可接受的图像误差。
4. 只有非常保守的 `alucsr` 配置才能保持与精确模式一致的输出。
5. 因此当前更适合优先采用 `MUL/DIV` 近似，而将 `ALU` 近似作为实验性、按 workload 调参的优化方向。


## 7. 复现方式

如果后续日志更新，需要重新生成图表，可以在仓库根目录执行：

```bash
python3 generate_test_visualizations.py
```

如果要替换输入日志目录，也可以显式指定：

```bash
python3 generate_test_visualizations.py \
  --exact-dir test_logs/20260417_071933 \
  --approx-dir test_logs/20260417_071106 \
  --image-log test_logs/manual/image_approx_eval_host.log
```
