# Image Benchmarks

主机侧图像 workload 质量评估入口：

```bash
python3 experiments/image_benchmarks/image_workload_quality_eval.py
```

可选参数：

```bash
python3 experiments/image_benchmarks/image_workload_quality_eval.py \
  --synthetic-sizes 16,32,64 \
  --dataset-dir datasets \
  --dataset-max-dim 128
```

说明：

- 默认生成 `gradient`、`checkerboard`、`random_noise` 三类 synthetic grayscale 图像。
- 若 `datasets/` 中存在 `png/pgm/jpg/bmp/tiff` 图像，脚本会递归读取并统一转换为 8-bit grayscale。
- 输出指标位于 `results/image_quality_metrics.csv` 与 `results/image_quality_metrics.json`。
- 图表位于 `results/charts/`，代表性输出和误差热图位于 `results/representatives/`。
- 中文摘要报告位于 `report/image_benchmark_summary.md`。

Voter 应用级对比入口：

```bash
python3 experiments/image_benchmarks/full_vs_segmented_et_voter_compare.py
```

说明：

- 评估对象为 `full_32bit_voter` 与 `segmented_error_tolerant_voter`。
- 默认 lane 组合为 `lane0=exact`、`lane1=CSA(error_control=0x00)`、`lane2=SETA`。
- 输出位于 `results/full_vs_segmented_et_voter_detail.csv` 与 `results/full_vs_segmented_et_voter_summary.csv`。
- 图表位于 `figures/full_vs_segmented_et_voter_*.png`。
