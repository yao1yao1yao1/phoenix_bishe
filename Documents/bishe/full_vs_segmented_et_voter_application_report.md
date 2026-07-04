# `full_32bit_voter` 与 `segmented_error_tolerant_voter` 应用级评估汇报

## 1. 文档目的

本文档用于汇报 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 在图像 workload 下的应用级表现差异，重点回答以下问题：

1. 在与 `experiments/image_benchmarks/segmented_voter_low_cost_wrap.py` 一致的应用口径下，两类 voter 的图像质量谁更稳。
2. `segmented_error_tolerant_voter` 的 `boundary close` 与 `exact-lane-outlier` 机制，是否会在真实 workload 中明显改变输出。
3. 当前是否适合将 `segmented_error_tolerant_voter` 直接描述为默认主路径替代方案。


## 2. 评估入口与实验配置

本次新增应用级评估脚本：

1. [full_vs_segmented_et_voter_compare.py](/home/zyao/phoeniX-main/experiments/image_benchmarks/full_vs_segmented_et_voter_compare.py:1)

运行命令：

```bash
python3 experiments/image_benchmarks/full_vs_segmented_et_voter_compare.py
```

本轮实际使用的配置如下：

1. 评估日期：`2026-05-06`
2. 图像集合：默认 synthetic grayscale 图像
3. synthetic 尺寸：`16,32,64`
4. 图像类型：`gradient`、`checkerboard`、`random_noise`
5. benchmark 数量：`7`
6. 总 case 数量：`63`
7. lane 组合：`lane0=exact`、`lane1=CSA(error_control=0x00)`、`lane2=SETA`
8. `full_threshold = 8`
9. `t_low = 8`
10. `t_wrap = 8`
11. `low_width = 8`

需要特别说明：

1. 本轮结果是 **host-side behavioral model**，用于趋势评估，不是 RTL 上逐像素长时实测。
2. 本轮没有额外加载 `datasets/` 下的真实图像，因此结果反映的是 synthetic workload 口径。
3. `segmented_error_tolerant_voter` 的应用模型对齐的是其 standalone core 语义，即当前重点场景为 `1 accurate + 2 approximate`。


## 3. 输出文件

本次评估已生成如下文件：

1. [full_vs_segmented_et_voter_detail.csv](/home/zyao/phoeniX-main/experiments/image_benchmarks/results/full_vs_segmented_et_voter_detail.csv:1)
2. [full_vs_segmented_et_voter_summary.csv](/home/zyao/phoeniX-main/experiments/image_benchmarks/results/full_vs_segmented_et_voter_summary.csv:1)
3. [full_vs_segmented_et_voter_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/full_vs_segmented_et_voter_mae.png)
4. [full_vs_segmented_et_voter_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/full_vs_segmented_et_voter_psnr.png)
5. [full_vs_segmented_et_voter_fault.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/full_vs_segmented_et_voter_fault.png)
6. [full_vs_segmented_et_voter_boundary.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/full_vs_segmented_et_voter_boundary.png)


## 4. 全局结果总表

在全部 `63` 个 benchmark-image case 上，汇总结果如下：

| voter | MAE | PSNR/dB | SSIM | 单故障屏蔽率 | reference 决策占比 | median 决策占比 | fallback 决策占比 | boundary 触发占比 | 相对 full 输出一致率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `full_32bit_voter` | 1.4870 | 55.07 | 0.9204 | 0.6914 | 0.8333 | 0.0132 | 0.1535 | 0.0000 | 1.0000 |
| `segmented_error_tolerant_voter` | 1.5796 | 52.63 | 0.9191 | 0.6819 | 0.8090 | 0.0304 | 0.1606 | 0.003456 | 0.9499 |

从全局结果可以直接得到三点结论：

1. `full_32bit_voter` 的图像质量整体更稳，`MAE` 更低、`PSNR` 更高、`SSIM` 也略优。
2. `segmented_error_tolerant_voter` 没有在本轮应用级评估中超过 full voter，且单故障屏蔽率也略低。
3. `segmented_error_tolerant_voter` 与 full voter 的逐像素输出总体仍有 `94.99%` 一致，说明它不是“完全不同的结果”，而是只在部分结构敏感场景下出现可见偏离。


## 5. 按 workload 的质量对比

按 benchmark 聚合后，结果如下：

| workload | full MAE | segmented ET MAE | full PSNR/dB | segmented ET PSNR/dB | full SSIM | segmented ET SSIM | segmented ET 相对 full 一致率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `box_blur_3x3` | 0.5334 | 0.5992 | 53.91 | 53.57 | 0.9935 | 0.9924 | 0.9795 |
| `gaussian_blur_3x3` | 0.4355 | 0.4447 | 55.27 | 55.21 | 0.9941 | 0.9941 | 0.9865 |
| `sharpening_3x3` | 1.3467 | 1.4424 | 45.96 | 45.67 | 0.9072 | 0.9051 | 0.9947 |
| `sharpening_5x5` | 0.4025 | 0.4405 | 63.52 | 63.11 | 0.9985 | 0.9984 | 0.9976 |
| `sobel_edge` | 5.8087 | 5.9607 | 41.76 | 34.76 | 0.7423 | 0.7411 | 0.8588 |
| `laplacian_filter` | 1.8821 | 2.1699 | 45.04 | 36.09 | 0.8072 | 0.8025 | 0.8323 |
| `thresholding` | 0.0000 | 0.0000 | 80.00 | 80.00 | 1.0000 | 1.0000 | 1.0000 |

可以看出：

1. `thresholding` 完全不受两类 voter 差异影响，说明低加法密度负载本身不敏感。
2. `box_blur`、`gaussian_blur`、`sharpening` 这类平滑或中等强度卷积中，两类 voter 的差异存在，但整体不大。
3. 最大差异出现在 `sobel_edge` 与 `laplacian_filter`，说明高频、边缘、符号变化更剧烈的 workload 更容易放大分段 voter 的结构性判决差异。
4. `laplacian_filter` 的相对 full 一致率只有 `0.8323`，`sobel_edge` 也只有 `0.8588`，这两类 workload 是当前最值得单独展示的反例。


## 6. 决策路径统计解读

`segmented_error_tolerant_voter` 在 workload 中的判决比例大致为：

1. `reference`：`80.90%`
2. `median`：`3.04%`
3. `fallback`：`16.06%`
4. `boundary`：`0.3456%`

对应地，`full_32bit_voter` 为：

1. `reference`：`83.33%`
2. `median`：`1.32%`
3. `fallback`：`15.35%`

这说明：

1. `segmented_error_tolerant_voter` 更少把结果直接判为“reference supported”。
2. 它更频繁进入 `median fallback`，这与其更保守的结构一致性约束一致。
3. `boundary` 机制在真实 workload 中确实被触发了，但触发占比很低，只占全部加法投票的 `0.3456%`。
4. 因此，当前应用级差异并不是因为 `boundary close` 被大量使用，而主要是因为 segmented voter 整体更容易拒绝 full-close 但非 segmented-close 的 pair。

按 workload 看，`segmented_error_tolerant_voter` 的 `boundary` 触发占比主要集中在：

1. `gaussian_blur_3x3`：`0.005849`
2. `sharpening_5x5`：`0.004648`
3. `box_blur_3x3`：`0.004299`

而 `sobel_edge` 与 `laplacian_filter` 的主要差异，更大程度来自 `reference` 支持减少和 `median/fallback` 路径增加，而不是单纯来自 `boundary`。


## 7. 汇报结论

基于本轮应用级评估，建议汇报时使用如下结论：

1. 在当前 `lane0 exact + lane1 CSA(0x00) + lane2 SETA`、阈值均为 `8` 的配置下，`full_32bit_voter` 仍然是图像质量和故障屏蔽表现更稳的方案。
2. `segmented_error_tolerant_voter` 的价值不在于“默认质量更优”，而在于它显式表达了 `high_equal + low_close + boundary close + exact-lane-outlier` 这一结构感知判决机制。
3. 从应用输出看，`segmented_error_tolerant_voter` 与 full voter 仍保持了约 `94.99%` 的逐像素一致，但在边缘类 workload 中会表现出更明显的保守性。
4. 因此，`segmented_error_tolerant_voter` 更适合作为结构感知增强方案和研究对照组，而不是当前论文主线中的默认替换路径。


## 8. 适合答辩或汇报时直接口述的表述

可直接使用如下表述：

“我们补充完成了 `full_32bit_voter` 和 `segmented_error_tolerant_voter` 的应用级图像 workload 对比评估，并专门对齐了 `segmented_voter_low_cost_wrap.py` 的实验口径。在默认 `1` 条精确 lane、`1` 条 `CSA` lane 和 `1` 条 `SETA` lane 的配置下，`full_32bit_voter` 在全局 `MAE`、`PSNR` 和单故障屏蔽率上都略优于 `segmented_error_tolerant_voter`。后者的输出与 full voter 仍有约 `95%` 的像素一致，但在 `sobel` 和 `laplacian` 这类边缘类 workload 上差异更明显。这说明 segmented ET voter 的主要价值不是默认图像质量最优，而是提供一种更强调高位一致、低位接近和边界接近的结构感知投票机制，因此更适合作为扩展研究方案和对照实验。”


## 9. 后续建议

如果后续希望把这部分写进论文或继续扩展实验，建议按以下顺序推进：

1. 增加 `datasets/` 下的真实灰度图像，再复跑同一脚本，补充“synthetic + real image”双口径结果。
2. 把 `CSA(error_control=0xFF)` 的保守配置也补跑一轮，与 `0x00` 形成对照。
3. 若要证明 segmented ET voter 的系统价值，应继续结合 fault injection、program regression 和 standalone synthesis 一起讨论，而不能只看图像质量。
4. 若要证明其面积/功耗潜力，应以 standalone voter 的综合结果作为主证据，应用级质量结果只作为功能趋势补充。
