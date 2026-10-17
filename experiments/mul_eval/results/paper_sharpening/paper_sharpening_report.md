# SHA-MUL 论文图像 Benchmark 对比说明

## 1. 实验目的

本实验按照 phoeniX 原论文的图像质量评估思路，建立 5x5 image sharpening benchmark，对比论文默认 error-configurable multiplier、本文阈值 Half-fill SHA-MUL 与 LPQ-SHA-MUL。

## 2. 与 phoeniX 原论文评估流程的对应关系

- 使用 image sharpening 图像处理应用。
- 输入统一为 512x512 8-bit grayscale image。
- 只近似卷积中的 multiplication，累加、符号处理、裁剪等操作保持精确。
- 使用 MSE 和 PSNR 作为论文对齐指标，同时补充 MAE、MaxAE、SSIM、Changed Pixel Ratio 和 Within-1-LSB Ratio。

## 3. 输入图像与 kernel 设置

- 数据源：synthetic_fallback
- 图像数量：4
- 边界处理：replicate padding
- kernel：standard_sharpen_5x5

The paper uses a 5x5 sharpening kernel from its reference [19]. Since the exact coefficients of that referenced kernel are not included in the current repository, this experiment uses a fixed reproducible 5x5 sharpening kernel for method-level reproduction.

```text
  0   0  -1   0   0
  0  -1  -2  -1   0
 -1  -2  17  -2  -1
  0  -1  -2  -1   0
  0   0  -1   0   0
```

## 4. 乘法器对比对象

- Exact Multiplier：作为参考输出。
- Original Approx MUL：通过 RTL testbench 在 error level 6 到 0 下导出乘法查表。
- Threshold Half-fill SHA-MUL：使用当前 RTL `sha_mul`，等价配置 `mulcsr = 32'h0000_0003`。
- LPQ-SHA-MUL：使用当前 RTL `lpq_sha_mul`，低值保真、高值 16 粒度量化，等价配置 `mulcsr = 32'h0000_0005`。

## 5. Original multiplier error level 配置

| Error Level | CSR error bits |
|---|---|
| 6 | 0x7E |
| 5 | 0x7C |
| 4 | 0x78 |
| 3 | 0x70 |
| 2 | 0x60 |
| 1 | 0x40 |
| 0 | 0x00 |

## 6. MSE/PSNR 计算方法

PSNR = `10 * log10(255^2 / MSE)`。若 MSE 为 0，则 PSNR 记为 `inf`。

## 7. 本地实验结果表格

| design | error_level | er_bits | num_images | avg_MSE | avg_PSNR | avg_MAE | MaxAE | avg_SSIM |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| original | 6 | 0x7E | 4 | 1.20312 | 41.3071 | 0.105469 | 18 | 0.999894 |
| original | 5 | 0x7C | 4 | 55.3834 | 31.0512 | 0.986164 | 64 | 0.995447 |
| original | 4 | 0x78 | 4 | 343.18 | 22.3629 | 3.00864 | 192 | 0.974208 |
| original | 3 | 0x70 | 4 | 706.276 | 17.4011 | 5.12358 | 255 | 0.954979 |
| original | 2 | 0x60 | 4 | 896.16 | 15.7874 | 6.18625 | 255 | 0.94926 |
| original | 1 | 0x40 | 4 | 906.759 | 15.7162 | 6.21765 | 255 | 0.948926 |
| original | 0 | 0x00 | 4 | 906.759 | 15.7162 | 6.21765 | 255 | 0.948926 |
| threshold_sha | fixed_threshold_half_fill | mulcsr=0x00000003 | 4 | 11428.9 | 4.64474 | 56.0165 | 255 | 0.631386 |
| lpq_sha | low_value_preserved_quantized | mulcsr=0x00000005 | 4 | 19708.9 | 7.44052 | 88.8015 | 255 | 0.282233 |

完整逐图结果见 `paper_sharpening_summary.csv`。

## 8. 与论文 Table V/Table VI 的参考对照

这些数值是论文中在其图像与流程下报告的参考结果。本仓库重新实验使用的图像和 kernel 可能不完全一致，因此这是 method-level reproduction and comparison，不是 exact reproduction。

| paper_item | PSNR_dB |
| --- | --- |
| Paper Default Error Level 6 | 46.32 |
| Paper Default Error Level 5 | 43.99 |
| Paper Default Error Level 4 | 41.78 |
| Paper Default Error Level 3 | 37.51 |
| Paper Default Error Level 2 | 31.27 |
| Paper Default Error Level 1 | 26.52 |
| Paper Default Error Level 0 | 21.82 |
| Paper AxRM1 | 48.62 |
| Paper AxRM2 | 32.31 |
| Paper AxRM3 | 22.51 |
| Paper Ax8-1 | 53.68 |
| Paper Ax8-2 | 23.54 |

## 9. 可视化图表路径

- `experiments/mul_eval/results/paper_sharpening/figures/paper_sharpening_psnr_by_error_level.svg`
- `experiments/mul_eval/results/paper_sharpening/figures/paper_sharpening_error_metrics.svg`
- `experiments/mul_eval/results/paper_sharpening/figures/paper_sharpening_image_examples.svg`
- `experiments/mul_eval/results/paper_sharpening/figures/paper_reference_psnr_compare.svg`
- `Documents/bishe/visualizations_mul/paper_sharpening/`

## 10. 结论与局限性

按照 phoeniX 原论文的图像处理评估流程，本文在 5x5 image sharpening benchmark 中仅对卷积乘法引入近似，加法、减法和裁剪等操作保持精确。实验结果表明，Original Approx MUL 随 error level 改变表现出可配置的图像质量变化；Threshold Half-fill SHA-MUL 的代表值集合较少，会将 1/2/4 映射为 0，并将 17 映射为 64，因此不适合小卷积系数 workload。LPQ-SHA-MUL 通过低值保真和高值量化，将 1/2/4 保留为原值，并将 17 量化为 16，从结构上降低了小系数卷积中的近似误差。需要指出的是，该实验属于方法级对齐复现，由于输入图像和具体 kernel 可能与原论文不同，因此不能直接等价替代原论文 Table V/Table VI，但可以用于比较本文 SHA-MUL 与 phoeniX 默认近似乘法器在同一图像 workload 下的相对质量。

若 `source = synthetic_fallback`，该结果只用于验证流程，不作为正式论文结论；正式 benchmark 建议替换为 USC-SIPI 或 Kodak 图像集。若 LPQ-SHA-MUL 仍明显低于 Original Approx MUL level 6，则说明还需要 small-coefficient bypass、系数感知代表值或 shift-add 稀疏实现继续优化。

本地结果中，Threshold SHA-MUL 平均 PSNR 为 4.645 dB，LPQ-SHA-MUL 平均 PSNR 为 7.441 dB。LPQ 通过保留 1/2/4 等小卷积系数乘积，主要用于改善 Threshold Half-fill 在图像卷积 workload 中的质量；是否优于 Original Approx MUL level 6/0 仍需结合完整表格判断。
