# 近似乘法器通用 Benchmark：Original Approx MUL vs PHX-SAP-GC

本报告选取近似乘法器论文中常用的器件级误差指标，并加入图像处理 workload，用于评估 `PHX-SAP-GC A8G24` 相对 `Original Approx MUL` 的误差、切换活动和应用级影响。

## Benchmark 选择

| 类别 | benchmark | 用途 |
|---|---|---|
| 器件级 | exhaustive8 | 8-bit x 8-bit 全空间，覆盖像素/小系数乘法 |
| 器件级 | random32_uniform32 | 32-bit 均匀随机输入，压力测试通用误差 |
| 器件级 | random32_small12 | 12-bit 小整数输入，观察低列截断边界 |
| 器件级 | random32_image_like | 图像像素类输入分布 |
| 图像处理 | Gaussian Blur | 平滑滤波，系数小且误差可容忍 |
| 图像处理 | Sobel Edge Detection | 边缘检测，乘加后非线性幅值输出 |
| 图像处理 | 5x5 Sharpening | 锐化增强，含正负系数和较大中心系数 17 |

图像数据源：`synthetic_fallback`，图像数量：`4`。乘法查表：`experiments/mul_eval/results/common_approx_benchmarks/image_mul_lookup.csv`。

## 器件级误差

| benchmark | design | cases | ER | MAE | NMED | MaxAE | ME |
|---|---:|---:|---:|---:|---:|---:|---:|
| exhaustive8 | Original Approx MUL | 65536 | 0.86377 | 11770.6 | 2.74056e-06 | 32704 | 5844 |
| exhaustive8 | PHX-SAP-GC A8G24 | 65536 | 0.982498 | 1411.25 | 3.28582e-07 | 9369 | -1411.25 |
| random32_uniform32 | Original Approx MUL | 5000 | 0.9994 | 1.43913e+09 | 0.335073 | 4225748992 | 1.14104e+07 |
| random32_uniform32 | PHX-SAP-GC A8G24 | 5000 | 0.9986 | 2.46533e+07 | 0.00574004 | 4290172467 | -2.42204e+06 |
| random32_small12 | Original Approx MUL | 5000 | 0.9212 | 207219 | 4.82469e-05 | 2539776 | -195613 |
| random32_small12 | PHX-SAP-GC A8G24 | 5000 | 0.9924 | 256699 | 5.97674e-05 | 2192777 | -256699 |
| random32_image_like | Original Approx MUL | 5000 | 0.8684 | 11741 | 2.73367e-06 | 32704 | 5472.61 |
| random32_image_like | PHX-SAP-GC A8G24 | 5000 | 0.983 | 1462.33 | 3.40475e-07 | 9301 | -1462.33 |

## 图像处理汇总

| task | design | images | avg_MAE | avg_PSNR | avg_SSIM | MaxAE |
|---|---:|---:|---:|---:|---:|---:|
| gaussian | Original Approx MUL | 4 | 0 | inf | 1 | 0 |
| gaussian | PHX-SAP-GC A8G24 | 4 | 71.3014 | 9.39372 | 0.590056 | 143 |
| sharpen5x5 | Original Approx MUL | 4 | 5.05371 | 16.3129 | 0.958467 | 255 |
| sharpen5x5 | PHX-SAP-GC A8G24 | 4 | 48.1447 | 5.38555 | 0.693439 | 255 |
| sobel | Original Approx MUL | 4 | 0 | inf | 1 | 0 |
| sobel | PHX-SAP-GC A8G24 | 4 | 29.653 | 11.1939 | 0.438908 | 255 |

## 说明

- 器件级结果来自 `phx_sap_gc_device_error_compare.csv`，随机分布使用同一批采样输入。
- 图像 benchmark 使用 RTL 乘法查表，随后在 Python 中执行滤波/边缘检测/锐化流程。
- 若数据源为 `synthetic_fallback`，结果用于验证流程和趋势；正式论文建议替换为 USC-SIPI、Kodak 或同等级公开图像集。
- `small12` 和小系数图像任务会暴露 PHX-SAP-GC 低列截断负偏置，是后续 `G=4` 或边界补偿消融实验的重点。
- 已同步输出切换/PPA 代理 CSV：experiments/mul_eval/results/common_approx_benchmarks/common_switching_proxy.csv, experiments/mul_eval/results/common_approx_benchmarks/common_ppa_proxy.csv。
