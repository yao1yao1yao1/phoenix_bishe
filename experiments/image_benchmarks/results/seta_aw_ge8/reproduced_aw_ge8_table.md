# AW>=8 表格复现结果

## 全局对比

| 方案 | AW | Fill | Low mode | Comp | MAE | PSNR (dB) | SSIM | MaxAE | MAE win cases | Benchmark wins |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CSA aggressive | - | - | - | - | 22.952 | 34.71 | 0.6887 | 107.57 | - | - |
| Original SETA | 8 | fill1 | all_or | 0 | 37.642 | 34.95 | 0.6971 | 107.41 | - | - |
| Selected AW>=8 SETA | 8 | half_fill | all_or | 0 | 35.981 | 30.04 | 0.7018 | 114.14 | 31 / 63 | 2 / 7 |

## Benchmark 级对比

| Benchmark | Selected MAE | CSA MAE | Original SETA MAE | 结论 |
| --- | ---: | ---: | ---: | --- |
| 3x3 Box Blur | 30.603 | 17.776 | 30.135 | 劣于 CSA |
| 3x3 Gaussian Blur | 8.740 | 8.532 | 8.278 | 劣于 CSA |
| 3x3 Sharpening | 57.455 | 26.612 | 61.752 | 劣于 CSA |
| 5x5 Sharpening | 31.178 | 14.767 | 33.128 | 劣于 CSA |
| Sobel Edge Detection | 36.328 | 54.360 | 38.931 | 优于 CSA |
| Laplacian Filter | 87.561 | 38.617 | 91.270 | 劣于 CSA |
| Thresholding (Negative Control) | 0.000 | 0.000 | 0.000 | 优于 CSA |
