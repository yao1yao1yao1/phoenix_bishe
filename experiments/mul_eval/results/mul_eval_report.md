# SHA-MUL 误差容忍性 Benchmark 评估说明

## 1. 实验目的

本实验用于评估当前有效的 Threshold Half-fill SHA-MUL 在器件级与应用级工作负载下的误差容忍性，并验证其接入 phoeniX 乘法单元后不会破坏基础程序执行流程。

## 2. Benchmark 选择原因

- Exhaustive 8-bit multiplication 覆盖图像像素常见范围内的全部输入组合。
- Random 32-bit multiplication 刻画全 32 位、小数值、图像类三种输入分布。
- Gaussian Blur 和 Sobel Edge Detection 分别代表平滑滤波与边缘检测两类图像误差容忍工作负载。
- 程序稳定性测试用于确认 exact 与 SHA-MUL 模式均能完成处理器级仿真流程。

## 3. 评估对象

- Exact Multiplier：Python 中的精确低 32 位无符号乘法模型。
- Original Approximate Multiplier：通过 `Multiplier_Unit_MulCompare_Testbench.v` 直接导出 RTL 结果，避免手写不准确的 Python 模型。
- Threshold Half-fill SHA-MUL：与当前 RTL 一致，低位代表值为 `{L[7], (L[6:0] >= 7'd16), 6'b000000}`。
- LPQ-SHA-MUL：历史归档设计。该方案仅针对小系数卷积核修补误差，不具备通用近似乘法器定位，且 cell count 未显著减少；后续默认 benchmark 不再将其作为比较对象。

## 4. 误差指标定义

- ER：错误率，近似乘法结果与 exact 不一致的比例。
- MAE：平均绝对误差。
- MSE：均方误差。
- MaxAE：最大绝对误差。
- ME：平均有符号误差，`approx - exact`。
- NMED：`MAE / (2^32 - 1)`。
- PSNR/SSIM：图像质量指标；SSIM 为全图简化实现。

## 5. Exhaustive 8-bit 结果摘要

| Benchmark | Design | Cases | ER | MAE | MSE | MaxAE | ME | NMED | +Err | -Err | Zero |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| exhaustive8 | Original Approx MUL | 65536 | 0.86377 | 11770.6 | 2.54373e+08 | 32704 | 5844 | 2.74056e-06 | 0.470886 | 0.392883 | 0.13623 |
| exhaustive8 | Threshold Half-fill SHA-MUL | 65536 | 0.992065 | 4841.76 | 4.29563e+07 | 28161 | -1856.25 | 1.12731e-06 | 0.375397 | 0.616669 | 0.00793457 |

## 6. Random 32-bit 结果摘要

| Benchmark | Design | Cases | ER | MAE | MSE | MaxAE | ME | NMED | +Err | -Err | Zero |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| random32_uniform32 | Original Approx MUL | 100000 | 0.9992 | 1.42627e+09 | 3.0623e+18 | 4292593088 | -5.343e+06 | 0.332079 | 0.49561 | 0.50359 | 0.0008 |
| random32_uniform32 | Threshold Half-fill SHA-MUL | 100000 | 0.99978 | 1.43111e+09 | 3.07732e+18 | 4289503160 | 1.93972e+06 | 0.333207 | 0.50144 | 0.49834 | 0.00022 |
| random32_small12 | Original Approx MUL | 100000 | 0.92081 | 211817 | 2.10692e+11 | 2728064 | -200149 | 4.93174e-05 | 0.30984 | 0.61097 | 0.07919 |
| random32_small12 | Threshold Half-fill SHA-MUL | 100000 | 0.9993 | 81334.6 | 1.12551e+10 | 483346 | -30853.7 | 1.89372e-05 | 0.37945 | 0.61985 | 0.0007 |
| random32_image_like | Original Approx MUL | 100000 | 0.863 | 11703.2 | 2.5233e+08 | 32704 | 5731.29 | 2.72487e-06 | 0.46725 | 0.39575 | 0.137 |
| random32_image_like | Threshold Half-fill SHA-MUL | 100000 | 0.99203 | 4833.58 | 4.26967e+07 | 28161 | -1845.4 | 1.1254e-06 | 0.37663 | 0.6154 | 0.00797 |

## 7. Gaussian Blur 结果摘要

当前图像依赖：numpy/Pillow/matplotlib detected。Gaussian Blur 完成状态：OK。

| Task | Image | Design | MAE | MSE | PSNR | SSIM | MaxAE | Changed | Within-1 | Status | Notes |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| gaussian | gradient | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| gaussian | gradient | Threshold Half-fill SHA-MUL | 127 | 21590 | 4.78828 | 4.27287e-06 | 254 | 0.992188 | 0.0078125 | OK |  |
| gaussian | checkerboard | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| gaussian | checkerboard | Threshold Half-fill SHA-MUL | 127.252 | 28059 | 3.65008 | 1.96997e-06 | 255 | 0.747986 | 0.252014 | OK |  |
| gaussian | noise | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| gaussian | noise | Threshold Half-fill SHA-MUL | 127.536 | 17045.7 | 5.81466 | 2.78799e-05 | 221 | 1 | 0 | OK |  |
| gaussian | simple_edge | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| gaussian | simple_edge | Threshold Half-fill SHA-MUL | 127.492 | 32320.5 | 3.03602 | 1.45134e-06 | 255 | 0.507812 | 0.492188 | OK |  |

## 8. Sobel Edge Detection 结果摘要

当前图像数据源：synthetic_fallback。Sobel Edge Detection 完成状态：OK。

| Task | Image | Design | MAE | MSE | PSNR | SSIM | MaxAE | Changed | Within-1 | Status | Notes |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| sobel | gradient | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| sobel | gradient | Threshold Half-fill SHA-MUL | 15.9375 | 254.75 | 24.0697 | 0.0246468 | 20 | 1 | 0 | OK |  |
| sobel | checkerboard | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| sobel | checkerboard | Threshold Half-fill SHA-MUL | 126.504 | 32258.5 | 3.04436 | 1.45702e-06 | 255 | 0.496094 | 0.503906 | OK |  |
| sobel | noise | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| sobel | noise | Threshold Half-fill SHA-MUL | 221.233 | 52295.2 | 0.946187 | 2.28001e-06 | 255 | 1 | 0 | OK |  |
| sobel | simple_edge | Original Approx MUL | 0 | 0 | inf | 1 | 0 | 0 | 1 | OK |  |
| sobel | simple_edge | Threshold Half-fill SHA-MUL | 3.98438 | 1016.02 | 18.0618 | 0.0160631 | 255 | 0.015625 | 0.984375 | OK |  |

## 9. 程序稳定性测试摘要

| Program | Mode | alucsr | mulcsr | divcsr | Status | Cycles | Notes |
|---|---|---:|---:|---:|---|---:|---|
| dhrystone | exact | 0 | 0 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/exact_dhrystone.log |
| dhrystone | sha_mul | 0 | 0x00000003 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/sha_mul_dhrystone.log |
| sample:fibonacci | exact | 0 | 0 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/exact_sample_fibonacci.log |
| sample:fibonacci | sha_mul | 0 | 0x00000003 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/sha_mul_sample_fibonacci.log |
| sample:factorial | exact | 0 | 0 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/exact_sample_factorial.log |
| sample:factorial | sha_mul | 0 | 0x00000003 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/sha_mul_sample_factorial.log |
| sample:find_max_array | exact | 0 | 0 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/exact_sample_find_max_array.log |
| sample:find_max_array | sha_mul | 0 | 0x00000003 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/sha_mul_sample_find_max_array.log |
| sample:sum1ton | exact | 0 | 0 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/exact_sample_sum1ton.log |
| sample:sum1ton | sha_mul | 0 | 0x00000003 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/sha_mul_sample_sum1ton.log |
| sample:bubble_sort | exact | 0 | 0 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/exact_sample_bubble_sort.log |
| sample:bubble_sort | sha_mul | 0 | 0x00000003 | 0 | TIMEOUT |  | timed out after 5s; log=experiments/mul_eval/results/program_logs/sha_mul_sample_bubble_sort.log |

## 10. 结论与局限性

本实验用于评估当前有效 SHA-MUL 设计在器件级与应用级工作负载下的误差容忍性。器件级实验用于刻画近似乘法器的误差分布，图像类实验用于判断误差在滤波与边缘检测任务中的应用质量影响，程序稳定性实验用于验证 SHA-MUL 接入后是否破坏处理器级执行流程。若图像 PSNR/SSIM 仍处于可接受范围，且程序稳定性测试通过，则可以说明该近似乘法器适合用于图像类误差容忍工作负载；但对于控制敏感或要求精确乘法结果的程序，仍应保持精确模式。

当前图像数据源：synthetic_fallback。图像 benchmark 已在 synthetic fallback 上跑通，但该结果主要用于验证流程；当前 SHA-MUL 的 synthetic 图像 PSNR/SSIM 较低，正式应用级误差容忍性结论仍建议使用 USC-SIPI 或 Kodak 图像集补充。 如果未使用 USC-SIPI，synthetic fallback 仅用于验证流程可运行，正式论文实验建议替换为 USC-SIPI 或其他公开图像库。器件级 Original Approximate Multiplier 已通过 RTL testbench 纳入统计；图像 benchmark 也设计为通过 RTL 乘法查表获得 original、threshold_sha 两路结果。Threshold Half-fill SHA-MUL 的代表值集合较少，会将 1/2/4 映射为 0，并将 17 映射为 64；该结论将作为后续 PHX-SAP-T8/PHX-SAP-C12 等结构级近似乘法器改进的基线。若图像依赖缺失或程序仿真超时，则不能据此判断应用级质量或处理器级稳定性。
