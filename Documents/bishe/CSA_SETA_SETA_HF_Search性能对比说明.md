# CSA aggressive、SETA-Base 与 SETA-HF-Search 性能对比说明

## 1. 实验目的

本实验围绕 phoeniX 平台中的三类代表性近似加法器进行统一图像 workload 对比：

- `CSA aggressive`
- `SETA-Base`
- `SETA-HF-Search`

对比目标是回答两个核心问题：

1. `SETA-HF-Search` 相比原始 `SETA-Base` 是否具有改进意义；
2. `SETA-HF-Search` 是否适合作为论文中的固定 SETA 优化实现，以及它相对 `CSA aggressive` 的真实定位应如何表述。

## 2. 三种方案定义

### CSA aggressive

- 表示 phoeniX 原有 CSA 近似加法器的激进配置；
- 作为本文单路近似加法器的强基线；
- 在当前图像评估脚本中复用既有 `csa_aggressive` 模式。

### SETA-Base

- 表示原始 `SETA / fill1` 版本；
- 低位基础逻辑为 `OR`；
- `trigger = a[7] & b[7]`；
- `trigger=1` 时对低位执行原始 `fill1`；
- 用作本文的原始 SETA 参考实现。

### SETA-HF-Search

- 表示与 AW>=8 搜索报告完全对齐的固定结构 SETA 变体；
- 对应 RTL 文件 [seta_adder_aw8_t7_half_fill_search.v](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill_search.v:1)；
- 对应 Python 模型 [seta_aw8_t7_half_fill_search_model.py](/home/zyao/phoeniX-main/experiments/image_benchmarks/seta_aw8_t7_half_fill_search_model.py:1)；
- 其低位规则为：

```text
approx_base = a[7:0] | b[7:0]
trigger = a[7] & b[7]

trigger = 0 -> low_sum = approx_base
trigger = 1 -> low_sum = {approx_base[7], 1'b1, 6'b000000}
```

也即 Python 中：

```python
if trigger:
    low_sum = (approx_base & 0x80) | 0x40
else:
    low_sum = approx_base
```

本文建议将该结构命名为：

- `SETA-HF-Search`
- 或在实现细节中补充别名 `SETA-HF-Z6`

## 3. 实验设置

- benchmark 数量：`7`
- 图像集合：当前 phoeniX 图像评估流程中的 `9` 张 synthetic image
- 总 case 数：`63 = 7 benchmarks × 9 images`
- workload 包括：
  - `3x3 Box Blur`
  - `3x3 Gaussian Blur`
  - `Sobel Edge Detection`
  - `Thresholding`
  - `Laplacian Filter`
  - `3x3 Sharpening`
  - `5x5 Sharpening`
- 评估口径：host-side Python model
- RTL 对齐性：
  - `SETA-HF-Search` Python 模型已通过自测；
  - `SETA_HF_Search` Verilog testbench 已通过；
  - 图像评估中的 `SETA-HF-Search` 与 AW>=8 search reference 已确认完全一致。

本次专用脚本为：

- [compare_csa_seta_hf_search.py](/home/zyao/phoeniX-main/experiments/image_benchmarks/compare_csa_seta_hf_search.py:1)

运行命令：

```bash
python3 -m py_compile experiments/image_benchmarks/compare_csa_seta_hf_search.py
python3 experiments/image_benchmarks/compare_csa_seta_hf_search.py
python3 experiments/image_benchmarks/seta_aw8_t7_half_fill_search_model.py
iverilog -IModules -o /tmp/seta_aw8_hf_search_tb.vvp Modules/SETA_AW8_T7_Half_Fill_Search_Testbench.v
vvp /tmp/seta_aw8_hf_search_tb.vvp
```

## 4. 全局结果表

结果汇总来自：

- [csa_seta_hf_search_summary.csv](/home/zyao/phoeniX-main/experiments/image_benchmarks/results/csa_seta_hf_search_summary.csv:1)

| 方案 | MAE | PSNR | SSIM | MaxAE | case wins vs CSA | benchmark wins vs CSA |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CSA aggressive | 22.952 | 34.71 | 0.6887 | 107.57 | 63 / 63 | 7 / 7 |
| SETA-Base | 37.642 | 34.95 | 0.6971 | 107.41 | 39 / 63 | 3 / 7 |
| SETA-HF-Search | 35.981 | 30.04 | 0.7018 | 114.14 | 31 / 63 | 2 / 7 |

从全局指标可以直接看到：

- `SETA-HF-Search` 相比 `SETA-Base`：
  - `MAE` 从 `37.642` 降到 `35.981`
  - `SSIM` 从 `0.6971` 升到 `0.7018`
- 但同时：
  - `PSNR` 从 `34.95` 降到 `30.04`
  - `MaxAE` 从 `107.41` 升到 `114.14`

因此，`SETA-HF-Search` 并不是对 `SETA-Base` 的“全指标同时提升”，而是一个偏向 `MAE/SSIM` 改善、但在 `PSNR/MaxAE` 上存在代价的结构化优化。

## 5. Benchmark 级结果

benchmark 级结果来自：

- [csa_seta_hf_search_benchmark_summary.csv](/home/zyao/phoeniX-main/experiments/image_benchmarks/results/csa_seta_hf_search_benchmark_summary.csv:1)

| Benchmark | CSA aggressive MAE | SETA-Base MAE | SETA-HF-Search MAE | 结论 |
| --- | ---: | ---: | ---: | --- |
| 3x3 Box Blur | 17.776 | 30.135 | 30.603 | CSA aggressive 更强 |
| 3x3 Gaussian Blur | 8.532 | 8.278 | 8.740 | SETA-Base 略优于 CSA，SETA-HF-Search 略弱于 CSA |
| 3x3 Sharpening | 26.612 | 61.752 | 57.455 | CSA aggressive 更强，但 SETA-HF-Search 优于 SETA-Base |
| 5x5 Sharpening | 14.767 | 33.128 | 31.178 | CSA aggressive 更强，但 SETA-HF-Search 优于 SETA-Base |
| Sobel Edge Detection | 54.360 | 38.931 | 36.328 | SETA-HF-Search 最优 |
| Laplacian Filter | 38.617 | 91.270 | 87.561 | CSA aggressive 更强，但 SETA-HF-Search 优于 SETA-Base |
| Thresholding | 0.000 | 0.000 | 0.000 | 三者持平 |

可以据此归纳：

- `SETA-HF-Search` 相比 `SETA-Base` 的主要改善集中在：
  - `3x3 Sharpening`
  - `5x5 Sharpening`
  - `Sobel Edge Detection`
  - `Laplacian Filter`
- `SETA-HF-Search` 相比 `SETA-Base` 略有退化的 benchmark 是：
  - `3x3 Box Blur`
  - `3x3 Gaussian Blur`
- `SETA-HF-Search` 相比 `CSA aggressive` 在 benchmark 平均 `MAE` 上占优的只有：
  - `Sobel Edge Detection`
  - `Thresholding`

## 6. 结果分析

### 6.1 SETA-HF-Search 相比 SETA-Base 是否有改善

有改善，但不是全方位改善。

从全局指标看：

- `MAE` 改善约 `4.41%`
- `NMAE` 改善约 `4.41%`
- `MSE` 改善约 `14.72%`
- `SSIM` 提升约 `0.0048`

但同时：

- `PSNR` 降低约 `4.91 dB`
- `MaxAE` 上升约 `6.73`
- `within1_ratio` 下降

这说明 `trigger=1` 时将 `bit[5:0]` 清零，确实改变了原始 `fill1` 的误差形态。它在若干高频/有符号敏感 workload 上减轻了 `SETA-Base` 的平均误差，但也使误差分布更“尖锐”，从而拉低了 `PSNR` 并推高了 `MaxAE`。

### 6.2 为什么 SETA-HF-Search 的 MAE 更低，但 case wins 反而少于 SETA-Base

这是一个很重要的现象。

- `SETA-Base` 的 `case wins vs CSA = 39 / 63`
- `SETA-HF-Search` 的 `case wins vs CSA = 31 / 63`

但全局 `MAE` 却是 `SETA-HF-Search` 更低。

这意味着：

- `SETA-HF-Search` 并不是在更多 case 上“小幅赢过” CSA；
- 它更像是在部分 case 上改善更明显，从而拉低了整体平均 `MAE`；
- 同时在另一些 case 上，尤其是 blur 类 workload，它比 `SETA-Base` 更容易输给 `CSA aggressive`。

换句话说，`SETA-HF-Search` 的收益具有更强的 workload 选择性。

### 6.3 为什么 SETA-HF-Search 的 SSIM 更高，但 PSNR 更低

`SSIM` 和 `PSNR` 强调的误差特征不同：

- `PSNR` 更敏感于较大的平方误差；
- `SSIM` 更关注结构相似性。

当前结果说明：

- `SETA-HF-Search` 在结构保持层面有一定优势；
- 但其清零式 `half_fill` 在某些位置会引入更强的局部振幅偏差；
- 因此会出现 `SSIM` 提升而 `PSNR` 下降的情况。

### 6.4 SETA-HF-Search 是否全面优于 CSA aggressive

没有。

必须如实表述：

- `CSA aggressive` 在全局 `MAE` 上明显更强；
- `CSA aggressive` 在全局 `PSNR` 上也更强；
- `SETA-HF-Search` 在全局 `SSIM` 上更高；
- `SETA-HF-Search` 在 `Sobel` 等特定 benchmark 上更有竞争力；
- 但它并不能被描述为“全面优于 CSA aggressive”。

因此，`SETA-HF-Search` 的价值不应定位为“新的单路最优近似加法器”，而应定位为：

- 一个固定结构、易复现、与 AW>=8 搜索模型一致的 SETA 优化版本；
- 一个相较 `SETA-Base` 更有工程意义的候选 SETA lane；
- 一个适合在 ATMR 中与其他 lane 组合使用的近似路径。

## 7. 论文建议表述

建议在论文中使用如下口径：

- `CSA aggressive` 是单路强近似基线；
- `SETA-Base` 是原始 SETA 的参考实现；
- `SETA-HF-Search` 是与 AW>=8 搜索模型一致的固定结构 SETA 优化版本；
- `SETA-HF-Search` 的主要价值不是全面超过 `CSA aggressive`，而是在保持 `AW=8`、结构清晰和硬件友好前提下，对 `SETA-Base` 的误差模式进行可解释优化；
- 该结果进一步说明，单路近似加法器本身具有明显 workload 相关性，因此需要 `ATMR` 与 `CSR` 动态模式切换机制来获得更稳定的系统级收益。

特别是对于论文第 5 章，建议明确写出：

1. `SETA-HF-Search` 相比 `SETA-Base` 在 `MAE` 和 `SSIM` 上具有一定改善；
2. `SETA-HF-Search` 并未在所有指标和所有 workload 上超过 `CSA aggressive`；
3. `SETA-HF-Search` 更适合作为 `ATMR` 中的一条结构清晰、可综合、可建模的 SETA 近似 lane；
4. `CSA aggressive` 与 `SETA-HF-Search` 的差异正好支撑了 workload-aware 模式切换的必要性。

## 8. 论文可直接引用的结论

可直接采用如下正式表述：

> 实验结果表明，SETA-HF-Search 相比 SETA-Base 在 MAE 和 SSIM 上具有一定改善，说明在保持 AW=8 和低位 OR 近似主结构不变的前提下，触发后将低 6 位清零的 half-fill 策略能够缓解原始 fill1 结构的部分误差偏置。然而，与 CSA aggressive 相比，SETA-HF-Search 并未在所有指标和所有 workload 上取得优势。CSA aggressive 在全局 MAE 和 PSNR 上仍然更优，而 SETA-HF-Search 在 SSIM 和部分 benchmark，尤其是 Sobel 边缘检测类 workload 上表现出一定竞争力。因此，本文不将 SETA-HF-Search 描述为单路最优近似加法器，而是将其作为结构清晰、可综合、与 AW>=8 搜索模型一致的 SETA 优化 lane，并通过后续 ATMR 投票机制与 CSR 动态模式选择进一步提升整体稳定性与适配性。
