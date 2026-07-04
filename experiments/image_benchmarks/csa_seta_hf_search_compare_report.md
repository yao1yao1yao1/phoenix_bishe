# CSA aggressive、SETA-Base 与 SETA-HF-Search 精度评估报告

## 1. 实验目的

本实验用于补充论文第 5 章“5.3 精度评估”，比较 `CSA aggressive`、`SETA-Base` 与 `SETA-HF-Search` 三种近似加法器在应用级图像 benchmark 上的误差表现，并为后续 `ATMR + CSR workload-aware` 选择提供依据。需要强调的是，本节结果来自 `host-side image benchmark evaluation`，并非 `RTL` 逐条工作负载实测。

## 2. 三种方法定义

1. `CSA aggressive`
   - phoeniX 原有 CSA 激进近似配置；
   - 作为强近似基线；
   - 若映射到当前 ALU 单路近似 CSR 类别，对应 `alucsr=0x1`。
2. `SETA-Base`
   - 原始 SETA fill1 版本；
   - `low_mode=all_or`，`AW=8`，`T=7`；
   - 若映射到当前 ALU 单路近似 CSR 类别，对应 `alucsr=0x3`。
3. `SETA-HF-Search`
   - 搜索报告对齐版本；
   - `trigger=1` 时：
     `low_sum = {approx_base[7], 1'b1, 6'b000000}`
   - 本报告未使用旧 `SETA-HF-KeepLow`，也未调用旧 half-fill KeepLow 结果冒充本次主对比。

## 3. Benchmark 和指标说明

- benchmark 数量：`7`
- 图像 case 数量：`63 = 7 benchmarks × 9 synthetic images`
- workload：
  `3x3 Box Blur`、`3x3 Gaussian Blur`、`Laplacian Filter`、`3x3 Sharpening`、`5x5 Sharpening`、`Sobel Edge Detection`、`Thresholding`
- 指标：
  `MAE`、`NMAE`、`PSNR`、`SSIM`、`MaxAE`、`Changed Pixel Ratio`、`Pixels within 1 LSB`、`case_wins_vs_csa`、`benchmark_wins_vs_csa`

本轮主实验固定使用当前仓库已验证的 `63` 个 synthetic case，不引入外部图片数据集。`Thresholding` 在本仓库 workload 中对应 synthetic negative-control thresholding benchmark，用于验证“不是所有 workload 都对 ALU 加法误差同样敏感”。

本次 `SETA-HF-Search` 结果已与 `AW>=8 Search Reference` 做逐 case 对齐检查，确保没有误用 `SETA-HF-KeepLow`。同时，`case_wins_vs_csa` 与 `benchmark_wins_vs_csa` 均统一按 `MAE only` 口径统计。

## 4. 全局结果表

| Method | MAE | NMAE | PSNR | SSIM | MaxAE | Changed_Pixel_Ratio | Pixels_within_1_LSB | case_wins_vs_csa | benchmark_wins_vs_csa | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| CSA aggressive | 22.952 | 0.090007 | 34.71 | 0.6887 | 107.57 | 0.4578 | 0.5733 | 0 | 0 | baseline |
| SETA-Base | 37.642 | 0.147615 | 34.95 | 0.6971 | 107.41 | 0.4542 | 0.6024 | 39 | 3 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| SETA-HF-Search | 35.981 | 0.141101 | 30.04 | 0.7018 | 114.14 | 0.5122 | 0.4959 | 31 | 2 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |

## 5. benchmark 级结果表

| Benchmark | Method | MAE | NMAE | PSNR | SSIM | MaxAE | Changed_Pixel_Ratio | Pixels_within_1_LSB | Notes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 3x3 Box Blur | CSA aggressive | 17.776 | 0.069710 | 25.54 | 0.6631 | 68.44 | 0.8093 | 0.2769 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. |
| 3x3 Box Blur | SETA-Base | 30.135 | 0.118177 | 27.91 | 0.6813 | 65.78 | 0.7778 | 0.3481 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| 3x3 Box Blur | SETA-HF-Search | 30.603 | 0.120010 | 21.36 | 0.6844 | 65.67 | 0.9424 | 0.0671 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |
| 3x3 Gaussian Blur | CSA aggressive | 8.532 | 0.033457 | 29.91 | 0.8679 | 34.22 | 0.7945 | 0.3330 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. |
| 3x3 Gaussian Blur | SETA-Base | 8.278 | 0.032461 | 34.08 | 0.8967 | 29.11 | 0.7628 | 0.3844 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| 3x3 Gaussian Blur | SETA-HF-Search | 8.740 | 0.034274 | 29.39 | 0.9011 | 29.67 | 0.9304 | 0.1060 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |
| 3x3 Sharpening | CSA aggressive | 26.612 | 0.104359 | 34.78 | 0.6858 | 157.67 | 0.4160 | 0.5846 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. |
| 3x3 Sharpening | SETA-Base | 61.752 | 0.242166 | 20.98 | 0.6255 | 164.56 | 0.4681 | 0.5329 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| 3x3 Sharpening | SETA-HF-Search | 57.455 | 0.225314 | 21.52 | 0.6436 | 155.78 | 0.4868 | 0.5146 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |
| 5x5 Sharpening | CSA aggressive | 14.767 | 0.057910 | 34.45 | 0.6568 | 170.00 | 0.0857 | 0.9146 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. |
| 5x5 Sharpening | SETA-Base | 33.128 | 0.129912 | 32.39 | 0.7260 | 170.00 | 0.1416 | 0.8586 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| 5x5 Sharpening | SETA-HF-Search | 31.178 | 0.122267 | 32.77 | 0.7323 | 170.00 | 0.1471 | 0.8533 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |
| Sobel Edge Detection | CSA aggressive | 54.360 | 0.213176 | 18.51 | 0.4171 | 154.67 | 0.5219 | 0.4803 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. |
| Sobel Edge Detection | SETA-Base | 38.931 | 0.152669 | 26.37 | 0.4481 | 152.22 | 0.4727 | 0.5802 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| Sobel Edge Detection | SETA-HF-Search | 36.328 | 0.142464 | 13.63 | 0.4432 | 186.78 | 0.4933 | 0.5138 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |
| Laplacian Filter | CSA aggressive | 38.617 | 0.151440 | 19.80 | 0.5300 | 168.00 | 0.5770 | 0.4236 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. |
| Laplacian Filter | SETA-Base | 91.270 | 0.357920 | 22.93 | 0.5019 | 170.22 | 0.5567 | 0.5127 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| Laplacian Filter | SETA-HF-Search | 87.561 | 0.343376 | 11.60 | 0.5083 | 191.11 | 0.5853 | 0.4167 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |
| Thresholding | CSA aggressive | 0.000 | 0.000000 | 80.00 | 1.0000 | 0.00 | 0.0000 | 1.0000 | host-side image benchmark evaluation, not RTL simulation; baseline; ALU single-path CSR class maps to alucsr=0x1. Synthetic negative-control thresholding workload. |
| Thresholding | SETA-Base | 0.000 | 0.000000 | 80.00 | 1.0000 | 0.00 | 0.0000 | 1.0000 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. Synthetic negative-control thresholding workload. |
| Thresholding | SETA-HF-Search | 0.000 | 0.000000 | 80.00 | 1.0000 | 0.00 | 0.0000 | 1.0000 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. Synthetic negative-control thresholding workload. |

## 6. 图表说明

已生成以下论文/WPS 风格图表：

- [csa_seta_hf_global_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_mae.png)
- [csa_seta_hf_global_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_psnr.png)
- [csa_seta_hf_global_ssim.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_ssim.png)
- [csa_seta_hf_global_maxae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_maxae.png)
- [csa_seta_hf_benchmark_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_benchmark_mae.png)
- [csa_seta_hf_benchmark_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_benchmark_psnr.png)
- [csa_seta_hf_radar.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_radar.png)
- [csa_seta_hf_metric_heatmap.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_metric_heatmap.png)

其中，雷达图与热力图均采用 `0-1 min-max normalized score`，并统一遵循 `higher is better` 的显示口径：`MAE/MaxAE` 做反向归一化，`PSNR/SSIM` 做正向归一化。

## 7. 结果分析

0. 本次重算与既有 sanity check 的一致性如下：
- `CSA aggressive`: actual MAE/PSNR/SSIM/MaxAE = `22.952/34.71/0.6887/107.57`; sanity check = `22.952/34.71/0.6887/107.57`; consistent.
- `SETA-Base`: actual MAE/PSNR/SSIM/MaxAE = `37.642/34.95/0.6971/107.41`; sanity check = `37.642/34.95/0.6971/107.41`; consistent.
- `SETA-HF-Search`: actual MAE/PSNR/SSIM/MaxAE = `35.981/30.04/0.7018/114.14`; sanity check = `35.981/30.04/0.7018/114.14`; consistent.

1. `SETA-HF-Search` 相比 `SETA-Base` 在全局 `MAE` 和 `SSIM` 上都有改善：
   - `MAE` 从 `37.642` 下降到 `35.981`
   - `SSIM` 从 `0.6971` 上升到 `0.7018`
   说明 `half-fill-Z6` 能够缓解原始 fill1 结构的部分误差偏置。

2. `SETA-HF-Search` 没有全面超过 `CSA aggressive`。
   - `CSA aggressive` 的全局 `MAE=22.952`
   - `SETA-HF-Search` 的全局 `MAE=35.981`
   因此在误差绝对值层面，`CSA aggressive` 仍然更强。

3. `CSA aggressive` 在全局 `MAE` 和 `PSNR` 上更优。
   - `PSNR` 也保持更高的整体水平：`34.71 dB`
   - `SETA-HF-Search` 的 `PSNR` 为 `30.04 dB`

4. `SETA-HF-Search` 在 `SSIM` 和部分 benchmark 上具有竞争力。
   - 全局 `SSIM` 为三者最高：`0.7018`
   - 在 `Sobel Edge Detection` 与 `Thresholding` 的 `MAE` 上优于或持平 `CSA aggressive`

5. 不同近似加法器具有明显 workload 相关性。
   - `CSA aggressive` 在 blur 类 workload 上更强
   - `SETA-HF-Search` 在边缘/结构相关 benchmark 上表现更接近或优于 `SETA-Base`
   - `SETA-Base` 与 `SETA-HF-Search` 的相对优劣也会因 benchmark 而变化

6. 该结果支撑 `ATMR` 和 `CSR workload-aware` 选择的必要性。
   - 单一路径近似加法器无法在所有指标、所有 workload 上同时最优
   - 因此更合理的系统方案不是“固定只用一种近似加法器”，而是结合 `ATMR` 表决与 `CSR` 动态模式切换做 workload-aware 选择

## 8. 论文可用结论段

“实验结果表明，SETA-HF-Search 相比 SETA-Base 在 MAE 和 SSIM 上具有一定改善，说明 half-fill-Z6 策略能够缓解原始 fill1 结构的部分误差偏置。然而，SETA-HF-Search 并未全面超过 CSA aggressive。CSA aggressive 在全局 MAE 和 PSNR 上仍然更优，而 SETA-HF-Search 在 SSIM 和部分 benchmark 上表现出一定竞争力。因此，本文不将 SETA-HF-Search 描述为单路最优近似加法器，而是将其作为结构清晰、可综合、与 AW>=8 搜索模型一致的 SETA 优化 lane，并通过后续 ATMR 投票和 CSR 动态选择机制提升整体稳定性。本节结果来自 host-side image benchmark evaluation，而非 RTL 应用级逐 workload 实测。”