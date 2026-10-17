#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

python3 experiments/mul_eval/check_dataset.py --dataset datasets/USC-SIPI || true

python3 experiments/mul_eval/evaluate_paper_sharpening.py \
  --dataset datasets/USC-SIPI \
  --max-images "${PAPER_SHARPENING_MAX_IMAGES:-8}" \
  --size "${PAPER_SHARPENING_SIZE:-512}" \
  --kernel "${PAPER_SHARPENING_KERNEL:-standard_sharpen_5x5}"

python3 experiments/mul_eval/generate_paper_sharpening_visualizations.py

echo "Paper-style sharpening benchmark complete."
echo "Results: experiments/mul_eval/results/paper_sharpening/"
echo "Figures: Documents/bishe/visualizations_mul/paper_sharpening/"
