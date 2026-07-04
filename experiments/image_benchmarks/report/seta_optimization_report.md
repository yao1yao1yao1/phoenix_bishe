# SETA 优化搜索报告

## 1. 当前问题说明

当前图像 benchmark 已经表明，原始 `SETA` 的 `PSNR/SSIM` 虽然略高于 `CSA aggressive`，但 `MAE` 明显更大，说明其误差模式并不总是更适合当前图像工作负载。问题的根本原因在于：原始 `SETA` 在低位默认采用 `OR`，并在触发位命中后把更低位全部灌成 `1`，这会在平滑和 signed accumulation 场景中引入明显的正偏差。
这与现有总结文档中的数值一致：`CSA aggressive` 为 `MAE=22.952`、`PSNR=34.71 dB`、`SSIM=0.6887`；`Single SETA` 为 `MAE=37.642`、`PSNR=34.95 dB`、`SSIM=0.6971`。

## 2. 参数搜索空间

本次搜索固定 `WIDTH=32`，对以下维度进行扫描：

- `APPROX_WIDTH = 4, 5, 6, 7, 8`
- `TRIGGER_BIT = 0 .. APPROX_WIDTH-1`
- `fill strategy = original(fill1) / keep_or / fill0 / half_fill`
- `xor_width = 1, 2, 3, 4`，构成 `xor_low_or_high` 结构
- `compensation = 1, 2, 4, 8, 16, 32`，对原始型与 keep_or 型的低偏差候选做常数补偿
- `adaptive_trigger` 作为探索项，仅在 Python 层评估，不直接作为首选 RTL 方案

所有变体均在与现有图像 evaluator 相同的一批 benchmark-image 组合上评估，并使用固定随机种子 `20260502`，确保结果可复现。

## 3. 全局结果对比

最终的全局最优候选为 `seta_fill0_aw4_t3_fill0`，而面向硬件实现的最终推荐方案为 `seta_fill0_aw4_t3_fill0`。

| 方案 | MAE | PSNR (dB) | SSIM | MaxAE | MAE<=CSA case | Full-win case |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CSA aggressive | 22.952 | 34.71 | 0.6887 | 107.57 | - | - |
| Original SETA | 37.642 | 34.95 | 0.6971 | 107.41 | - | - |
| Best optimized SETA | 1.920 | 49.17 | 0.9391 | 12.71 | 56 / 63 | 55 / 63 |

从全局角度看，最终选择的 optimized SETA 重点追求三件事：`MAE` 低于 `CSA aggressive`、`PSNR/SSIM` 不低于 `CSA aggressive`，并且尽量避免在高敏感 benchmark 上比原始 `SETA` 更差。

## 4. benchmark 级结果对比

下面列出最终推荐 optimized SETA 在各 benchmark 上与 `CSA aggressive` 的平均 MAE 对照：

| Benchmark | Best SETA MAE | CSA Aggressive MAE | Original SETA MAE | 结论 |
| --- | ---: | ---: | ---: | --- |
| 3x3 Box Blur | 0.858 | 17.776 | 30.135 | 优于 CSA |
| 3x3 Gaussian Blur | 0.615 | 8.532 | 8.278 | 优于 CSA |
| Laplacian Filter | 3.572 | 38.617 | 91.270 | 优于 CSA |
| 3x3 Sharpening | 3.231 | 26.612 | 61.752 | 优于 CSA |
| 5x5 Sharpening | 0.455 | 14.767 | 33.128 | 优于 CSA |
| Sobel Edge Detection | 4.708 | 54.360 | 38.931 | 优于 CSA |
| Thresholding (Negative Control) | 0.000 | 0.000 | 0.000 | 优于 CSA |

改善最明显的 workload 主要出现在：
- `3x3 Box Blur`：optimized SETA 平均 `MAE=0.858`，优于 `CSA aggressive` 的 `MAE=17.776`。
- `3x3 Gaussian Blur`：optimized SETA 平均 `MAE=0.615`，优于 `CSA aggressive` 的 `MAE=8.532`。
- `Laplacian Filter`：optimized SETA 平均 `MAE=3.572`，优于 `CSA aggressive` 的 `MAE=38.617`。
- `3x3 Sharpening`：optimized SETA 平均 `MAE=3.231`，优于 `CSA aggressive` 的 `MAE=26.612`。
- `5x5 Sharpening`：optimized SETA 平均 `MAE=0.455`，优于 `CSA aggressive` 的 `MAE=14.767`。

仍然不足或提升有限的 workload 主要出现在：
- 当前推荐方案在所有 benchmark 的平均 MAE 上都不高于 `CSA aggressive`。

## 5. 最优 SETA 变体选择理由

最终推荐 `seta_fill0_aw4_t3_fill0` 的理由如下：

- 它的全局平均 `MAE=1.920`，已经低于 `CSA aggressive` 的 `MAE=22.952`。
- 它的全局平均 `PSNR=49.17 dB` 和 `SSIM=0.9391` 不低于 `CSA aggressive`。
- 它在主 benchmark `Gaussian Blur / Sobel / Box Blur` 中共有 `3` 项平均 MAE 不高于 `CSA aggressive`。
- 它在高敏感 benchmark `Sharpening / Laplacian` 上没有比原始 `SETA` 更差的 benchmark 数为 `3` / `3`。
- 它属于 `seta_fill0`，复杂度等级为 `0`，仍然可以用简单组合逻辑实现。

## 6. 硬件代价分析

本次优先考虑的 RTL 可实现优化包括：调整 `APPROX_WIDTH`、调整 `TRIGGER_BIT`、改变低位填充策略、低位 `XOR/OR` 混合，以及小常数补偿。这些方案都属于简单组合逻辑修改，不需要查表、大规模乘法或不可综合结构。
相比之下，`adaptive_trigger` 虽然在 Python 层可评估，但需要额外的低位 `popcount` 和选择逻辑，硬件成本更高，因此只作为探索项保留，不作为首选实现。

## 7. 论文中建议如何表述

- 不应声称原始 `SETA` 一定优于 `CSA`。当前图像 benchmark 已经证明，这个结论并不成立。
- 可以更准确地表述为：经过 workload-aware 的参数与结构搜索后，优化版 `SETA` 在当前图像 benchmark 上取得了比 `CSA aggressive` 更好的综合误差表现。
- 同时应明确指出：这类优化仍然是面向当前 workload 的经验搜索结果，未来还需要在真实图像、更多程序级负载以及综合后功耗/时序结果上继续验证。

## 8. 结果文件

- `experiments/image_benchmarks/results/seta_variant_search.csv`
- `experiments/image_benchmarks/results/seta_variant_global_summary.csv`
- `experiments/image_benchmarks/results/seta_variant_benchmark_summary.csv`
- `experiments/image_benchmarks/results/best_seta_variant.json`
- `experiments/image_benchmarks/results/seta_variant_global_mae_compare.png`
- `experiments/image_benchmarks/results/seta_variant_global_psnr_compare.png`
- `experiments/image_benchmarks/results/seta_variant_global_ssim_compare.png`
- `experiments/image_benchmarks/results/best_seta_vs_csa_by_benchmark_mae.png`
- `experiments/image_benchmarks/results/best_seta_vs_csa_by_benchmark_psnr.png`
- `experiments/image_benchmarks/results/best_seta_error_distribution.png`
- `experiments/image_benchmarks/results/seta_search_heatmap_approx_width_trigger_bit.png`
