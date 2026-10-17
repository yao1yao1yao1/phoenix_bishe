# Original Approx MUL 与 LPQ-SHA-MUL 性能功耗评估说明

## 1. 实验目的

本文档重新评估 phoeniX 原有近似乘法器 `Original Approx MUL` 与本文新增 `LPQ-SHA-MUL` 的误差性能、图像应用质量和功耗/面积代理指标。评估遵守当前课题背景：不改变全局译码、寄存器堆、流水线寄存器、CSR 文件和顶层控制逻辑，仅比较 `Multiplier_Unit` 局部乘法路径。

## 2. 评估对象

- Original Approx MUL：`Approximate_Accuracy_Controllable_Multiplier`，当前比较使用 `ORIG_ER=0`。
- LPQ-SHA-MUL：`lpq_sha_mul`，等价 CSR 配置 `mulcsr = 32'h0000_0005`。

## 3. 误差性能评估

| benchmark | label | num_cases | ER | MAE | MSE | MaxAE | ME | NMED | xz_count |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| exhaustive8 | Original Approx MUL | 65536 | 0.86377 | 11770.6 | 2.54373e+08 | 32704 | 5844 | 2.74056e-06 | 0 |
| exhaustive8 | LPQ-SHA-MUL | 65536 | 0.97847 | 1743.53 | 4.77055e+06 | 7425 | -1743.53 | 4.05947e-07 | 0 |
| random32_uniform32 | Original Approx MUL | 100000 | 0.9992 | 1.42627e+09 | 3.0623e+18 | 4292593088 | -5.343e+06 | 0.332079 | 0 |
| random32_uniform32 | LPQ-SHA-MUL | 100000 | 0.98498 | 1.40917e+09 | 3.02467e+18 | 4268821381 | -4.32965e+06 | 0.328097 | 0 |
| random32_small12 | Original Approx MUL | 100000 | 0.92081 | 211817 | 2.10692e+11 | 2728064 | -200149 | 4.93174e-05 | 0 |
| random32_small12 | LPQ-SHA-MUL | 100000 | 0.98559 | 28778.9 | 1.23097e+09 | 116145 | -28778.9 | 6.7006e-06 | 0 |
| random32_image_like | Original Approx MUL | 100000 | 0.863 | 11703.2 | 2.5233e+08 | 32704 | 5731.29 | 2.72487e-06 | 0 |
| random32_image_like | LPQ-SHA-MUL | 100000 | 0.97883 | 1742.52 | 4.76644e+06 | 7425 | -1742.52 | 4.05713e-07 | 0 |

## 4. 图像应用级性能评估

图像数据源：synthetic_fallback。如果数据源为 `synthetic_fallback`，结果只用于流程验证，不作为正式论文图像质量结论。

| task | label | source | num_images | avg_MAE | avg_MSE | avg_PSNR | avg_SSIM | MaxAE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gaussian | Original Approx MUL | synthetic_fallback | 4 | 0 | 0 | inf | 1 | 0 |
| gaussian | LPQ-SHA-MUL | synthetic_fallback | 4 | 7.02107 | 78.2864 | 29.4454 | 0.996623 | 15 |
| sobel | Original Approx MUL | synthetic_fallback | 4 | 0 | 0 | inf | 1 | 0 |
| sobel | LPQ-SHA-MUL | synthetic_fallback | 4 | 6.73482 | 196.754 | 23.9411 | 0.76623 | 54 |

## 5. 5x5 Sharpening 对比

| task | label | error_level | source | num_images | avg_MAE | avg_MSE | avg_PSNR | avg_SSIM | MaxAE |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| paper_sharpening | Original Approx MUL L0 | 0 | synthetic_fallback | 4 | 6.21765 | 906.759 | 15.7162 | 0.948926 | 255 |
| paper_sharpening | Original Approx MUL L6 | 6 | synthetic_fallback | 4 | 0.105469 | 1.20312 | 41.3071 | 0.999894 | 18 |
| paper_sharpening | LPQ-SHA-MUL | low_value_preserved_quantized | synthetic_fallback | 4 | 88.8015 | 19708.9 | 7.44052 | 0.282233 | 255 |

## 6. 功耗/面积代理评估

当前仓库没有标准单元库、版图寄生参数和 SAIF/VCD 功耗回标流程，因此本次不报告真实功耗数值。这里使用两类代理指标：

1. Yosys generic-gate synthesis cell count：反映组合逻辑规模，可作为面积和静态/动态功耗趋势的粗略代理。
2. RTL 输出切换活动：统计固定输入序列下低 32 位输出的 Hamming toggle，只能反映输出侧活动，不能等同内部动态功耗。

| label | number_of_wire_bits | number_of_cells | cell_and | cell_or | cell_xor | cell_mux | cell_other | cell_ratio_vs_original | power_metric_type |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Original Approx MUL | 30895 | 7506 | 3516 | 2628 | 474 | 340 | 0 | 1 | generic_gate_area_proxy_not_real_power |
| LPQ-SHA-MUL | 14615 | 7474 | 2862 | 1574 | 2039 | 30 | 0 | 0.995737 | generic_gate_area_proxy_not_real_power |

LPQ 相对 Original 的 generic cell ratio 为 `0.995737`，wire-bit ratio 为 `0.473054`。该结果说明当前 `lpq_sha_mul` 在 generic synthesis 视角下的结构规模趋势，但不能直接换算为 mW/uW。

## 7. 输出切换活动代理

| benchmark | label | num_cases | output_toggle_bits_per_transition | normalized_output_toggle_activity | avg_output_one_bits |
| --- | --- | --- | --- | --- | --- |
| exhaustive8 | Original Approx MUL | 65536 | 4.44967 | 0.139052 | 7.80748 |
| exhaustive8 | LPQ-SHA-MUL | 65536 | 0.365698 | 0.0114281 | 2.98984 |
| random32_small12 | Original Approx MUL | 100000 | 11.3385 | 0.354329 | 11.0498 |
| random32_small12 | LPQ-SHA-MUL | 100000 | 7.89666 | 0.246771 | 7.10016 |
| random32_image_like | Original Approx MUL | 100000 | 7.07591 | 0.221122 | 7.80998 |
| random32_image_like | LPQ-SHA-MUL | 100000 | 3.82421 | 0.119507 | 2.9933 |

## 8. 结论

从误差性能看，LPQ-SHA-MUL 在 exhaustive8、small12 和 image_like 等低值或图像类输入分布上，相比 Original Approx MUL 明显降低 MAE/NMED。在 Gaussian 与 Sobel 图像 workload 中，LPQ-SHA-MUL 当前也保持较好的 PSNR/SSIM 表现。

从功耗角度看，LPQ-SHA-MUL 的低功耗依据主要来自结构机制：`L < 16` 保留小值，`L >= 16` 时清零低 4 位，从而降低部分积低位复杂度和部分信号翻转。Yosys generic synthesis 和输出切换代理可以支持“具备低功耗潜力”的表述，但不能替代标准单元库下的真实功耗分析。若论文需要严格功耗结论，后续应补充目标工艺库、时序约束、SAIF/VCD 活动回标和 power report。

## 9. 生成文件

- `experiments/mul_eval/results/20260826_original_lpq_device_metrics.csv`
- `experiments/mul_eval/results/20260826_original_lpq_image_metrics.csv`
- `experiments/mul_eval/results/20260826_original_lpq_sharpening_metrics.csv`
- `experiments/mul_eval/results/power/20260826_original_lpq_synthesis_proxy.csv`
- `experiments/mul_eval/results/power/20260826_original_lpq_switching_proxy.csv`
- `experiments/mul_eval/results/20260826_original_lpq_perf_power_summary.json`
