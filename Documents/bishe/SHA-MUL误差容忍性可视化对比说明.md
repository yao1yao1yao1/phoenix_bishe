# SHA-MUL 误差容忍性可视化对比说明

## 1. 可视化目的

本报告将乘法器误差容忍性评估结果整理为论文可引用图表，重点对比 `Original Approx MUL` 与当前有效 SHA-MUL 设计在器件级误差、误差方向、图像任务质量和程序稳定性上的表现。LPQ-SHA-MUL 作为历史归档设计，不再进入后续默认可视化比较。

## 2. 数据来源

- `experiments/mul_eval/results/mul_error_compare_summary.csv`
- `experiments/mul_eval/results/mul_error_compare_summary.json`
- `experiments/mul_eval/results/image_gaussian_summary.csv`
- `experiments/mul_eval/results/image_sobel_summary.csv`
- `experiments/mul_eval/results/program_stability_summary.csv`

检测到的器件级 design：Original Approx MUL, Threshold Half-fill SHA-MUL

## 3. 图表文件列表

- `experiments/mul_eval/results/figures/mul_error_metrics_compare.svg`
- `Documents/bishe/visualizations_mul/mul_error_metrics_compare.svg`
- `experiments/mul_eval/results/figures/mul_error_metrics_compare.png`
- `Documents/bishe/visualizations_mul/mul_error_metrics_compare.png`
- `experiments/mul_eval/results/figures/mul_nmed_compare.svg`
- `Documents/bishe/visualizations_mul/mul_nmed_compare.svg`
- `experiments/mul_eval/results/figures/mul_nmed_compare.png`
- `Documents/bishe/visualizations_mul/mul_nmed_compare.png`
- `experiments/mul_eval/results/figures/mul_error_sign_ratio.svg`
- `Documents/bishe/visualizations_mul/mul_error_sign_ratio.svg`
- `experiments/mul_eval/results/figures/mul_error_sign_ratio.png`
- `Documents/bishe/visualizations_mul/mul_error_sign_ratio.png`
- `experiments/mul_eval/results/figures/mul_image_quality_compare.svg`
- `Documents/bishe/visualizations_mul/mul_image_quality_compare.svg`
- `experiments/mul_eval/results/figures/mul_image_quality_compare.png`
- `Documents/bishe/visualizations_mul/mul_image_quality_compare.png`
- `experiments/mul_eval/results/figures/mul_program_stability_matrix.svg`
- `Documents/bishe/visualizations_mul/mul_program_stability_matrix.svg`
- `experiments/mul_eval/results/figures/mul_program_stability_matrix.png`
- `Documents/bishe/visualizations_mul/mul_program_stability_matrix.png`

## 4. 器件级误差对比说明

Original Approx MUL 与 Threshold Half-fill SHA-MUL 已具有同输入统计结果，可进行直接误差对比。LPQ-SHA-MUL 已归档，不再作为后续默认比较对象。

生成图：

- `mul_error_metrics_compare.svg/png`
- `mul_nmed_compare.svg/png`

## 5. NMED 对比说明

NMED 图用于展示不同输入分布下的归一化平均误差。若 Original 与 SHA-MUL 均存在同 benchmark 行，则该图可直接用于横向比较；若某设计缺失，则只能作为已有数据展示。

## 6. 误差方向比例说明

`mul_error_sign_ratio.svg/png` 展示 positive、negative、zero 三类误差比例，用于观察近似误差偏正、偏负或是否相对均衡。

## 7. 图像任务质量对比说明

图像 benchmark 存在 OK 行，可比较图像任务质量指标。

图像数据源：synthetic_fallback

| task | design | avg_MAE | avg_PSNR | avg_SSIM | MaxAE |
| --- | --- | --- | --- | --- | --- |
| gaussian | Original Approx MUL | 0 | inf | 1 | 0 |
| gaussian | Threshold Half-fill SHA-MUL | 127.32 | 4.32226 | 8.89352e-06 | 255 |
| sobel | Original Approx MUL | 0 | inf | 1 | 0 |
| sobel | Threshold Half-fill SHA-MUL | 91.9147 | 11.5305 | 0.0101784 | 255 |

如果图像任务为 `SKIPPED`，报告不作“应用级质量可接受”的结论。

## 8. 程序稳定性说明

exact 模式在当前仿真环境下均 TIMEOUT，程序稳定性对比未形成有效结论。

程序稳定性图以矩阵形式展示 exact 与 sha_mul 模式下的状态，不把 exact 模式同样出现的问题归因于 SHA-MUL。

## 9. 当前数据缺失项与局限性

- 暂无脚本级 warning。

## 10. 可写入论文的结论建议

- 器件级统计支持二者在相同输入集合上的直接误差对比。
- 图像 benchmark 当前使用 synthetic fallback，只能说明流程已跑通；正式应用级结论仍建议使用 USC-SIPI 或 Kodak 图像集补充。
- 当前 synthetic 图像结果中 SHA-MUL 的 PSNR/SSIM 较低，不宜直接声称图像应用级误差已经可接受。
- 由于 exact 模式也 TIMEOUT，不应归因于 SHA-MUL 导致程序失败。
