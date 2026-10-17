# 参考 CRAD 2025 论文的近似乘法器 Benchmark

参考论文：李鹏程等，《一种可重构的单精度近似浮点乘法器设计》，《计算机研究与发展》，2025。论文实验采用随机输入 MRED/NMED、15 阶低通 FIR 的 SNR/MSE、图像自乘和图像融合的 PSNR/SSIM。

本文脚本将该 benchmark 结构映射到当前 PHoeniX RV32 `MUL low32` 整数近似乘法器，因此是 workload/metric 对齐，不是单精度浮点结果复现。

乘法 RTL 查表：`experiments/mul_eval/results/crad2025_benchmarks/crad2025_mul_lookup.csv`。
图像自乘数据源：`paper_named_synthetic_fallback`；图像融合数据源：`paper_named_synthetic_fallback`。

## 1. 随机输入误差指标

| benchmark | design | cases | MAE | MRED | NMED | MaxAE | ME |
|---|---:|---:|---:|---:|---:|---:|---:|
| random32_uniform32 | Original Approx MUL | 5000 | 1.43913e+09 | 4.01339 | 0.335073 | 4225748992 | 1.14104e+07 |
| random32_uniform32 | PHX-SAP-GC A8G24 | 5000 | 2.46533e+07 | 4.11824 | 0.00574004 | 4290172467 | -2.42204e+06 |
| random32_small12 | Original Approx MUL | 5000 | 207219 | 0.0628997 | 4.82469e-05 | 2539776 | -195613 |
| random32_small12 | PHX-SAP-GC A8G24 | 5000 | 256699 | 0.054827 | 5.97674e-05 | 2192777 | -256699 |
| random32_image_like | Original Approx MUL | 5000 | 11741 | 1.10513 | 2.73367e-06 | 32704 | 5472.61 |
| random32_image_like | PHX-SAP-GC A8G24 | 5000 | 1462.33 | 0.146482 | 3.40475e-07 | 9301 | -1462.33 |

## 2. FIR 低通滤波

设置对齐论文：15 阶低通 FIR；`Fs=100 MHz`；输入为 `2 MHz` 正弦信号叠加 `30 MHz` 正弦噪声；测试点数 `1024`。由于当前对象是整数乘法器，本实验使用 Q15 定点映射。

| design | samples | SNR/dB | MSE | MaxAE |
|---|---:|---:|---:|---:|
| Original Approx MUL | 1024 | 24.5472 | 0.000413053 | 0.0343628 |
| PHX-SAP-GC A8G24 | 1024 | 30.9784 | 9.39471e-05 | 0.0205383 |

## 3. 图像自乘与图像融合

| task | design | images | avg_MAE | avg_PSNR | avg_SSIM | MaxAE |
|---|---:|---:|---:|---:|---:|---:|
| image_self_multiplication | Original Approx MUL | 5 | 46.7684 | 12.0843 | 0.615851 | 127 |
| image_self_multiplication | PHX-SAP-GC A8G24 | 5 | 9.26982 | 25.9604 | 0.981094 | 35 |
| image_fusion | Original Approx MUL | 3 | 65.615 | 10.3191 | 0.534578 | 222 |
| image_fusion | PHX-SAP-GC A8G24 | 3 | 7.59583 | 28.9573 | 0.992636 | 27 |

## 4. 说明

- 论文的乘法器是单精度浮点乘法器；本仓库对象是 RV32 整数 `MUL low32`，所以数值不能与论文表 4/5/6 逐项横向比较。
- 可比较的是 benchmark 组织方式：随机误差指标、FIR 应用质量、图像自乘/融合质量，以及精度-开销联合视图。
- 若图像源为 synthetic fallback，结果只说明流程和趋势；正式论文建议替换为论文同名图像或 USC-SIPI/Kodak。
- 在本次图像自乘/融合映射中，PHX-SAP-GC 优于 `ORIG_ER=0` 的 Original Approx MUL，原因是这些任务包含 `pixel×pixel` 和较大融合权重乘法，Original 的激进误差配置会产生更大偏差。
- 这与 Gaussian/Sobel 小系数任务不同：小系数任务主要是 `pixel×1/2/4`，Original 刚好接近精确，而 PHX-SAP-GC 的低列截断更容易吃亏。因此论文应按 workload 分类陈述适用边界。
- PPA 使用现有结构代理：`experiments/mul_eval/results/crad2025_benchmarks/crad2025_ppa_proxy.csv`。
