# 第 5.3 节精度评估汇总

## 1. 近似加法器精度评估

本轮近似加法器部分固定使用当前仓库已验证的 `63` 个 synthetic benchmark-image case，结果来自 `host-side image benchmark evaluation`，不是 `RTL` 应用级逐 workload 实测。

| Method | MAE | NMAE | PSNR | SSIM | MaxAE | Changed_Pixel_Ratio | Pixels_within_1_LSB | case_wins_vs_csa | benchmark_wins_vs_csa | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| CSA aggressive | 22.951900 | 0.090007 | 34.712362 | 0.688680 | 107.571429 | 0.457779 | 0.573285 | 0 | 0 | baseline |
| SETA-Base | 37.641846 | 0.147615 | 34.951680 | 0.697056 | 107.412698 | 0.454245 | 0.602400 | 39 | 3 | host-side image benchmark evaluation, not RTL simulation; original fill1/all_or SETA baseline (AW=8, T=7); ALU single-path CSR class maps to alucsr=0x3. |
| SETA-HF-Search | 35.980659 | 0.141101 | 30.039253 | 0.701837 | 114.142857 | 0.512188 | 0.495927 | 31 | 2 | host-side image benchmark evaluation, not RTL simulation; search-aligned half-fill-Z6 model; trigger=1 => {approx_base[7], 1'b1, 6'b000000}; no KeepLow results used in the main comparison. |

## 2. 表决器输出误差评估

本轮表决器部分固定使用 `10000` 组伪随机输入，结果来自 `host-side behavioral model, not RTL simulation`。

| Voter | MAE | NMAE | MaxAE | Error_Rate | exact_lane_outlier_hits | boundary_hits | win_cases | lose_cases | same_output_cases | tie_cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| full_32bit_voter | 11877.168600 | 0.000002765369 | 262055 | 0.288000 | 2597 | 0 | 1120 | 0 | 8880 | 0 |
| segmented_error_tolerant_voter | 26630.655900 | 0.000006200433 | 262055 | 0.400000 | 4000 | 2020 | 0 | 1120 | 8880 | 0 |

补充统计：`different_output_cases=1120`，`same_output_cases=8880`。

## 3. 主要图表路径

- [csa_seta_hf_global_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_mae.png)
- [csa_seta_hf_global_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_psnr.png)
- [csa_seta_hf_global_ssim.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_ssim.png)
- [csa_seta_hf_global_maxae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_global_maxae.png)
- [csa_seta_hf_benchmark_mae.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_benchmark_mae.png)
- [csa_seta_hf_benchmark_psnr.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_benchmark_psnr.png)
- [csa_seta_hf_radar.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_radar.png)
- [csa_seta_hf_metric_heatmap.png](/home/zyao/phoeniX-main/experiments/image_benchmarks/figures/csa_seta_hf_metric_heatmap.png)
- [voter_accuracy_mae.png](/home/zyao/phoeniX-main/Documents/bishe/chapter5_accuracy_eval/voter_accuracy_mae.png)
- [voter_accuracy_diff_cases.png](/home/zyao/phoeniX-main/Documents/bishe/chapter5_accuracy_eval/voter_accuracy_diff_cases.png)
- [voter_outlier_boundary_hits.png](/home/zyao/phoeniX-main/Documents/bishe/chapter5_accuracy_eval/voter_outlier_boundary_hits.png)

## 4. 论文第 5.3 节可用总结

实验结果表明，`SETA-HF-Search` 相比 `SETA-Base` 在 `MAE` 和 `SSIM` 上具有一定改善：前者的全局 `MAE=35.980659`，低于 `SETA-Base` 的 `37.641846`；全局 `SSIM=0.701837`，高于 `SETA-Base` 的 `0.697056`。这说明 half-fill-Z6 策略能够缓解原始 fill1 结构的部分误差偏置。然而，`SETA-HF-Search` 并未全面超过 `CSA aggressive`。`CSA aggressive` 在全局 `MAE=22.951900` 和 `PSNR=34.712362` 上仍然更优，而 `SETA-HF-Search` 在 `SSIM=0.701837` 和部分 benchmark 上表现出一定竞争力。因此，本文不将 `SETA-HF-Search` 描述为单路最优近似加法器，而是将其作为结构清晰、可综合、与 `AW>=8` 搜索模型一致的 SETA 优化 lane，并通过后续 `ATMR` 投票和 `CSR` 动态选择机制提升整体稳定性。full_32bit_voter 与 segmented_error_tolerant_voter 的输出差异进一步说明，不同投票策略对近似 lane 结果的接受方式不同，后续需要结合可靠性实验和硬件开销共同确定默认表决器策略。 需要强调的是：近似加法器部分来自 `host-side image benchmark evaluation`，表决器部分来自 `host-side behavioral model, not RTL simulation`，二者都不应表述为 `RTL` 应用级实测。
