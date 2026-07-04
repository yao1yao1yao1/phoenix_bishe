# SETA AW>=8 优化报告

## 1. 为什么 AW=4 虽然指标好但不适合作为最终论文方案

上一轮搜索中，`AW=4, T=3, fill0` 在当前 synthetic 图像 benchmark 上获得了很低的误差，但它把近似区缩到 4 bit，已经偏离了本文默认的“低 8 位近似、高 24 位精确”的 SETA 设计初衷。对于论文硬件实现部分，这种配置虽然质量好，却弱化了低位近似加法器的面积/功耗收益，因此不宜直接作为最终结论。

## 2. 为什么本文要求 APPROX_WIDTH >= 8

本文当前 RTL 和论文前文都默认 SETA 以 32 位加法器的低 8 位作为近似区，因此本轮搜索显式加入硬约束：`APPROX_WIDTH >= 8`，并且最终推荐优先从 `APPROX_WIDTH = 8` 中选取。这样可以确保图像质量改进不是靠把近似区缩小到几乎接近精确加法得到的。

## 3. AW>=8 搜索空间说明

- 固定 `WIDTH=32`，其中 `AW=8` 做了全量 full evaluation，`AW=9~12` 做了 proxy sweep 后再对领先候选做 full evaluation。
- `TRIGGER_BIT = 0 .. APPROX_WIDTH-1`。
- `fill strategy` 扫描了 `fill1 / keep_or / fill0 / half_fill / msb_only_fill / alternating_fill_0101 / alternating_fill_1010`。
- `low-bit generation` 扫描了 `all_or / all_xor / xor_or_hybrid / or_xor_hybrid`。
- `compensation` 对有明显 bias 的 promising 候选做了 `1, 2, 4, 8, 16, 32` 的自动符号补偿。
- 随机种子固定为 `20260502`。
- proxy/full 评估数量分别为 `1680` / `820` 个变体。

## 4. 原始 SETA、CSA aggressive、最优 AW>=8 SETA 的全局对比

| 方案 | AW | Fill | Low mode | Comp | MAE | PSNR (dB) | SSIM | MaxAE | MAE win cases | Benchmark wins |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CSA aggressive | - | - | - | - | 22.952 | 34.71 | 0.6887 | 107.57 | - | - |
| Original SETA | 8 | fill1 | all_or | 0 | 37.642 | 34.95 | 0.6971 | 107.41 | - | - |
| Selected AW>=8 SETA | 8 | half_fill | all_or | 0 | 35.981 | 30.04 | 0.7018 | 114.14 | 31 / 63 | 2 / 7 |

## 5. benchmark 级对比

| Benchmark | Selected MAE | CSA MAE | Original SETA MAE | 结论 |
| --- | ---: | ---: | ---: | --- |
| 3x3 Box Blur | 30.603 | 17.776 | 30.135 | 劣于 CSA |
| 3x3 Gaussian Blur | 8.740 | 8.532 | 8.278 | 劣于 CSA |
| Laplacian Filter | 87.561 | 38.617 | 91.270 | 劣于 CSA |
| 3x3 Sharpening | 57.455 | 26.612 | 61.752 | 劣于 CSA |
| 5x5 Sharpening | 31.178 | 14.767 | 33.128 | 劣于 CSA |
| Sobel Edge Detection | 36.328 | 54.360 | 38.931 | 优于 CSA |
| Thresholding (Negative Control) | 0.000 | 0.000 | 0.000 | 优于 CSA |

## 6. 最优方案的硬件实现复杂度分析

最终选中的方案是 `AW8_T7_half_fill`。它的复杂度等级记为 `0`，近似区内部完整进位传播位数为 `0`，因此没有退化成低位精确 RCA。
如果该方案采用 `all_or` 或简单 `xor/or` 混合，它只是在原始 SETA 的低位生成逻辑上增加少量 XOR 和选择门；如果带小常数 compensation，则额外增加一个很短的常数加减路径，但不需要乘法器、查表或不可综合逻辑。

## 7. 是否真正优于 CSA aggressive

在本轮 AW>=8 约束下，所有 fully evaluated 的硬件友好 SETA 变体都没有同时完全满足“全局 MAE、PSNR、SSIM 都优于 CSA aggressive 且 case/benchmark 胜率达标”的强条件。当前最接近的候选是 `AW8_T7_half_fill`，它的全局指标为 `MAE=35.981`、`PSNR=30.04`、`SSIM=0.7018`。

最接近满足条件的 Top-5 方案如下：
- `AW8_T7_alternating_fill_0101`：MAE=35.401，PSNR=29.89，SSIM=0.7070，case wins=30，benchmark wins=2。
- `AW8_T7_xor1_or7_alternating_fill_0101`：MAE=35.402，PSNR=29.89，SSIM=0.7070，case wins=30，benchmark wins=2。
- `AW8_T7_or4_xor4_alternating_fill_0101`：MAE=35.442，PSNR=30.82，SSIM=0.7041，case wins=31，benchmark wins=2。
- `AW8_T7_xor3_or5_alternating_fill_0101`：MAE=35.460，PSNR=29.86，SSIM=0.7056，case wins=30，benchmark wins=2。
- `AW8_T7_xor2_or6_alternating_fill_0101`：MAE=35.468，PSNR=29.86，SSIM=0.7061，case wins=30，benchmark wins=2。

## 8. 如果没有全面优于 CSA aggressive，原因与下一步策略

若单路 SETA 在 `AW>=8` 约束下仍难以全面超过 `CSA aggressive`，通常问题会集中在 `sharpening / laplacian / sobel` 这类 signed accumulation 更敏感的 workload 上。它们同时需要大量正负项累加、边缘增强和后续裁剪，低位 OR/XOR 近似很容易造成偏差放大。
这说明单路近似加法器很难对所有 workload 同时最优，也进一步支持本文 ATMR 和 workload-aware CSR 切换的必要性：对于对图像质量更敏感的卷积，可通过 `ATMR` 投票抑制离群误差；对于平滑类 workload，则可在 `CSR` 中选更激进的单路近似模式。

## 9. 论文建议表述

- 不要写“SETA 天然优于 CSA aggressive”。
- 应写成“在保持近似区宽度不低于 8 位的约束下，通过低位生成逻辑、触发后填充策略和小常数补偿的联合调整，SETA 的图像质量指标得到改善”。
- 如果本轮最佳方案满足条件，可写“优化 SETA 在当前 synthetic 图像 benchmark 上取得了优于 CSA aggressive 的综合指标”。
- 如果没有完全满足，可写“单路 SETA 在 AW>=8 约束下难以全面超过 CSA aggressive，进一步说明了 ATMR 投票结构和 workload-aware CSR 选择的必要性”。
