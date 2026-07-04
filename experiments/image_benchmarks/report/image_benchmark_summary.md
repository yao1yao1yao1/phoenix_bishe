# 图像工作负载 benchmark 评估摘要

## 1. 为什么选择这些 benchmark

本次 benchmark 集同时覆盖了平滑、锐化、边缘提取和低加法敏感的负对照四类工作负载，目的是把“近似加法路径误差是否会被应用放大”这件事分层看清楚。`3x3 box blur` 和 `3x3 Gaussian blur` 代表正权重平滑卷积，适合观察重复累加误差；`3x3 sharpening` 和 `5x5 sharpening` 代表带符号系数的增强类卷积，更容易放大 signed accumulation 偏差；`Sobel` 和 `Laplacian` 代表边缘算子，会把局部高频误差直接放大到输出；`thresholding` 几乎不依赖累加，是故意选入的负对照，用来证明不是所有图像 workload 都会被 ALU 加法近似显著影响。

## 2. 哪些 benchmark 与 phoeniX 原论文对齐

与 phoeniX 原论文最直接对齐的是 `5x5 sharpening`、8-bit grayscale 图像输入，以及基于 `MSE/PSNR` 的质量评价方式。原论文重点考察的是 512×512 灰度图像上的 5×5 sharpening，并且把近似重点放在乘法路径；本次实现保留了同样的图像质量评价口径，但把近似重点切换到了 ALU 加法路径和 ATMR 投票路径，因此更适合当前处理器实现状态。
当前仓库的 `datasets/` 目录中尚未放入真实图像，因此这次报告的统计结果以 synthetic gradient / checkerboard / random noise 三类 16×16、32×32、64×64 图像为主；脚本本身已经支持从 `datasets/` 目录读取 PNG/PGM 图像，后续补充 Cameraman、Lena、Peppers、Baboon、Barbara、Boat 后即可扩展到更接近论文的数据集评估。

## 3. 哪些 benchmark 更适合评估 ALU 加法近似

从当前实现角度看，最适合评估 ALU 加法近似的是 `box blur`、`Gaussian blur`、`5x5 sharpening`、`Sobel` 和 `Laplacian`。原因在于这些 workload 都依赖大量逐像素累加，而本实验中乘法保持精确、近似仅作用于加法累加与 ATMR 表决。因此，这些算子能够更直接地把 `SETA/CSA/ATMR` 的差异投影到应用输出上。相比之下，`thresholding` 主要由比较与赋值构成，几乎不消耗 ALU 的近似累加能力，更适合作为对照而不是主 benchmark。

## 4. 哪些 benchmark 对误差更敏感

按当前图像集合统计，误差敏感度最高的 benchmark 依次为：
1. `Laplacian Filter`：平均敏感度分数 `43.923`
2. `Sobel Edge Detection`：平均敏感度分数 `33.033`
3. `3x3 Sharpening`：平均敏感度分数 `29.904`
4. `3x3 Box Blur`：平均敏感度分数 `16.148`

这些 benchmark 更敏感，通常意味着它们包含更深的累加链、更强的 signed kernel 响应，或者会把局部误差直接转换为明显的边缘/高频失真。另一方面，`thresholding` 在当前实现中几乎不受影响，符合负对照的预期。

## 5. 哪些模式质量最好

从平均 `PSNR/SSIM` 指标看，质量最好的模式并不意外地是 `exact`；在非精确模式中，通常最稳的是 `atmr_2e1s`、`csa_safe` 与 `atmr_ecs_safe`。其中 `atmr_2e1s` 的高质量有很强的结构性原因：两条精确 lane 会在表决器中形成精确多数，因此它更像是质量上界或“精确多数保护”基线，而不是依赖近似补偿意外获得的收益。`csa_safe` 和 `atmr_ecs_safe` 则反映出保守误差控制与参考 lane 投票在图像 workload 上的稳定性优势。

按全局平均结果排序，最优的三个非精确工作点为：
1. `CSA Safe`：全局平均 `PSNR=80.00 dB`，`SSIM=1.0000`，`MAE=0.000`
2. `ATMR 2E1S`：全局平均 `PSNR=80.00 dB`，`SSIM=1.0000`，`MAE=0.000`
3. `ATMR E+CSA-safe+SETA`：全局平均 `PSNR=80.00 dB`，`SSIM=1.0000`，`MAE=0.000`

需要特别说明的是，在当前 63 个 synthetic benchmark-image 组合上，`csa_safe`、`atmr_2e1s` 与 `atmr_ecs_safe` 的输出都与 `exact` 完全一致。因此，这里的“质量最好”更准确地应理解为“在当前测试集上未观测到可见误差”，而不能直接外推为它们在更大分辨率、真实图像或更长累加链场景下一定始终无损。

## 6. 哪些模式会明显破坏图像质量

当前结果中，最容易明显破坏图像质量的模式通常是 `csa_aggressive`，其次是 `single_seta`，而 `atmr_ecs_aggressive` 的表现是否足够稳定，则取决于具体 workload。对于高频敏感算子，如 `Sobel`、`Laplacian` 和 `5x5 sharpening`，激进近似会把 signed accumulation 的偏差直接放大为强边缘或亮度异常，因此在 `MAE/MSE` 和 `PSNR/SSIM` 上都更容易出现显著退化。

按全局平均结果排序，最差的三个非精确工作点为：
1. `CSA Aggressive`：全局平均 `PSNR=34.71 dB`，`SSIM=0.6887`，`MAE=22.952`
2. `Single SETA`：全局平均 `PSNR=34.95 dB`，`SSIM=0.6971`，`MAE=37.642`
3. `ATMR E+CSA-aggr+SETA`：全局平均 `PSNR=55.07 dB`，`SSIM=0.9204`，`MAE=1.487`

## 7. 是否支持“ATMR 比单路近似更稳定”的结论

在当前图像集合上，以 `single_seta` 与 `atmr_ecs_safe` 做逐 case 对照时，共有 `63` / `63` 个 benchmark-image 组合满足“ATMR 的 MAE 不高于 SETA 且 PSNR 不低于 SETA”。这说明“ATMR 比单路近似更稳定”在当前结果中总体是成立的，但需要区分不同 ATMR 配置：`atmr_2e1s` 的稳定性主要来自两条精确 lane 形成多数，`atmr_ecs_safe` 则体现了 reference lane + threshold 机制在混合冗余中的实用性，而 `atmr_ecs_aggressive` 并不能保证在所有 workload 上都优于单路近似。
同时也要看到，这个 `63 / 63` 的结果部分来自当前 `atmr_ecs_safe` 在 synthetic 测试集上没有产生可见输出偏差，因此它更能说明“保守 ATMR 配置至少没有比单路 SETA 更差”，而不是证明任意 ATMR 配置都会稳定提升图像质量。

## 8. 是否可以声称 SETA 一定优于 CSA

不能。当前图像 workload 的结果并不支持“SETA 在所有图像任务上都优于 CSA”这样的表述。`csa_safe` 往往保持更高的 `PSNR/SSIM`，而 `csa_aggressive` 在部分 workload 上甚至可能比 `single_seta` 的 `MAE` 更低，但这并不意味着它在处理器级就更可用。更准确的结论是：`SETA` 提供了一条在程序级更易稳定启用的 ALU 近似路径，而图像质量是否优于某个具体 CSA 配置，仍然明显依赖 workload 类型和误差控制强度。

下面给出 single SETA 与 aggressive CSA 的 benchmark 级平均 MAE 对照：

| Benchmark | Single SETA MAE | CSA Aggressive MAE | 结论 |
| --- | ---: | ---: | --- |
| 3x3 Box Blur | 30.135 | 17.776 | CSA aggressive 更低 |
| 3x3 Gaussian Blur | 8.278 | 8.532 | SETA 更低 |
| 3x3 Sharpening | 61.752 | 26.612 | CSA aggressive 更低 |
| 5x5 Sharpening | 33.128 | 14.767 | CSA aggressive 更低 |
| Sobel Edge Detection | 38.931 | 54.360 | SETA 更低 |
| Laplacian Filter | 91.270 | 38.617 | CSA aggressive 更低 |
| Thresholding (Negative Control) | 0.000 | 0.000 | 两者接近 |

## 9. 输出文件与图表

- 指标 CSV: `experiments/image_benchmarks/results/image_quality_metrics.csv`
- 指标 JSON: `experiments/image_benchmarks/results/image_quality_metrics.json`

每个 benchmark 的 `MAE / PSNR / SSIM` 柱状图已经写入 `results/charts/`，若本机具备 `librsvg` 则会同步导出 `png`；代表性输出与误差热图写入 `results/representatives/`。示例：
- `3x3 Box Blur`：图表 `experiments/image_benchmarks/results/charts/box_blur_3x3_mae.svg`, `experiments/image_benchmarks/results/charts/box_blur_3x3_psnr.svg`, `experiments/image_benchmarks/results/charts/box_blur_3x3_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/box_blur_3x3_representative_compare.png`, `experiments/image_benchmarks/results/representatives/box_blur_3x3_error_heatmap.png`
- `3x3 Gaussian Blur`：图表 `experiments/image_benchmarks/results/charts/gaussian_blur_3x3_mae.svg`, `experiments/image_benchmarks/results/charts/gaussian_blur_3x3_psnr.svg`, `experiments/image_benchmarks/results/charts/gaussian_blur_3x3_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/gaussian_blur_3x3_representative_compare.png`, `experiments/image_benchmarks/results/representatives/gaussian_blur_3x3_error_heatmap.png`
- `3x3 Sharpening`：图表 `experiments/image_benchmarks/results/charts/sharpening_3x3_mae.svg`, `experiments/image_benchmarks/results/charts/sharpening_3x3_psnr.svg`, `experiments/image_benchmarks/results/charts/sharpening_3x3_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/sharpening_3x3_representative_compare.png`, `experiments/image_benchmarks/results/representatives/sharpening_3x3_error_heatmap.png`
- `5x5 Sharpening`：图表 `experiments/image_benchmarks/results/charts/sharpening_5x5_mae.svg`, `experiments/image_benchmarks/results/charts/sharpening_5x5_psnr.svg`, `experiments/image_benchmarks/results/charts/sharpening_5x5_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/sharpening_5x5_representative_compare.png`, `experiments/image_benchmarks/results/representatives/sharpening_5x5_error_heatmap.png`
- `Sobel Edge Detection`：图表 `experiments/image_benchmarks/results/charts/sobel_edge_mae.svg`, `experiments/image_benchmarks/results/charts/sobel_edge_psnr.svg`, `experiments/image_benchmarks/results/charts/sobel_edge_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/sobel_edge_representative_compare.png`, `experiments/image_benchmarks/results/representatives/sobel_edge_error_heatmap.png`
- `Laplacian Filter`：图表 `experiments/image_benchmarks/results/charts/laplacian_filter_mae.svg`, `experiments/image_benchmarks/results/charts/laplacian_filter_psnr.svg`, `experiments/image_benchmarks/results/charts/laplacian_filter_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/laplacian_filter_representative_compare.png`, `experiments/image_benchmarks/results/representatives/laplacian_filter_error_heatmap.png`
- `Thresholding (Negative Control)`：图表 `experiments/image_benchmarks/results/charts/thresholding_mae.svg`, `experiments/image_benchmarks/results/charts/thresholding_psnr.svg`, `experiments/image_benchmarks/results/charts/thresholding_ssim.svg`；图像 `experiments/image_benchmarks/results/representatives/thresholding_representative_compare.png`, `experiments/image_benchmarks/results/representatives/thresholding_error_heatmap.png`
