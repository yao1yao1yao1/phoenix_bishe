# SHA-MUL Error-Tolerance Benchmark Flow

This directory evaluates the active approximate multiplier paths integrated in
`Modules/Multiplier_Unit.v`: the original phoeniX approximate multiplier and the
Threshold Half-fill SHA-MUL baseline. LPQ-SHA-MUL is kept only as an archived
historical RTL experiment and is not included in future default comparisons.

The current SHA-MUL RTL uses the fixed low-part representative:

```text
L_rep = {L[7], (L[6:0] >= 7'd16), 6'b000000}
```

Archived LPQ-SHA-MUL preserved low values and quantized higher low-byte values:

```text
L_rep = L                      if L < 16
L_rep = {L[7:4], 4'b0000}      if L >= 16
```

CSR mapping:

```text
mulcsr=0x00000000: exact
mulcsr=0x00000001: original phoeniX approximate multiplier
mulcsr=0x00000003: Threshold Half-fill SHA-MUL
mulcsr=0x00000005: archived LPQ-SHA-MUL, excluded from default benchmarks
mulcsr=0x00000007: reserved, exact fallback
```

The Python model in this directory evaluates unsigned low-32-bit `MUL` behavior.
`MULH`, `MULHU`, and `MULHSU` remain exact in the RTL and are covered by
`Modules/Multiplier_Unit_SHA_Testbench.v`.

## Quick Start

Install Python dependencies first:

```bash
python3 -m pip install -r experiments/mul_eval/requirements.txt
```

For an isolated environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r experiments/mul_eval/requirements.txt
```

Run the full benchmark flow from the repository root:

```bash
bash experiments/mul_eval/run_mul_benchmarks.sh
```

Outputs are written to:

```text
experiments/mul_eval/results/
```

The full flow runs:

1. Exhaustive 8-bit multiplication.
2. Random 32-bit multiplication over `uniform32`, `small12`, and `image_like`.
3. RTL vector export for the original phoeniX approximate multiplier and
   Threshold SHA-MUL. Archived LPQ columns may exist in legacy RTL CSVs, but
   the default parser and reports ignore them.
4. Gaussian Blur image workload.
5. Sobel Edge Detection image workload.
6. Program stability probes using Dhrystone/sample programs when the RISC-V
   toolchain is available.
7. Markdown report generation.

To shorten random/image runs while checking the pipeline:

```bash
MUL_EVAL_RANDOM_SAMPLES=1000 MUL_EVAL_IMAGE_SIZE=64 bash experiments/mul_eval/run_mul_benchmarks.sh
```

To regenerate only the Markdown report or only the program stability CSV:

```bash
bash experiments/mul_eval/run_mul_benchmarks.sh --report-only
MUL_EVAL_PROGRAM_TIMEOUT=60 bash experiments/mul_eval/run_mul_benchmarks.sh --program-only
python3 experiments/mul_eval/generate_mul_visualizations.py
bash experiments/mul_eval/run_mul_benchmarks.sh --visual-only
```

## Individual Commands

Device-level exhaustive 8-bit:

```bash
python3 experiments/mul_eval/evaluate_mul_error.py --mode exhaustive8
python3 experiments/mul_eval/generate_mul_vectors.py --mode exhaustive8
iverilog -IModules -o /tmp/mul_compare_tb.vvp Modules/Multiplier_Unit_MulCompare_Testbench.v
vvp /tmp/mul_compare_tb.vvp +VECTORS=experiments/mul_eval/results/vectors_exhaustive8.hex +OUT=experiments/mul_eval/results/mul_rtl_exhaustive8.csv +ORIG_ER=0
python3 experiments/mul_eval/parse_mul_rtl_results.py --input experiments/mul_eval/results/mul_rtl_exhaustive8.csv --benchmark exhaustive8
```

Random 32-bit, all distributions:

```bash
python3 experiments/mul_eval/evaluate_mul_error.py --mode random32 --num-samples 100000 --seed 2026 --dist all
python3 experiments/mul_eval/generate_mul_vectors.py --mode random32 --num-samples 100000 --seed 2026 --dist all
```

Random 32-bit, one distribution:

```bash
python3 experiments/mul_eval/evaluate_mul_error.py --mode random32 --num-samples 100000 --seed 2026 --dist uniform32
python3 experiments/mul_eval/evaluate_mul_error.py --mode random32 --num-samples 100000 --seed 2026 --dist small12
python3 experiments/mul_eval/evaluate_mul_error.py --mode random32 --num-samples 100000 --seed 2026 --dist image_like
```

Gaussian Blur:

```bash
python3 experiments/mul_eval/evaluate_mul_image.py --task gaussian --dataset datasets/USC-SIPI --max-images 8 --size 128
```

Sobel Edge Detection:

```bash
python3 experiments/mul_eval/evaluate_mul_image.py --task sobel --dataset datasets/USC-SIPI --max-images 8 --size 128
```

Paper-style 5x5 image sharpening benchmark:

```bash
bash experiments/mul_eval/run_paper_sharpening_benchmark.sh
```

Equivalent manual flow:

```bash
python3 experiments/mul_eval/check_dataset.py --dataset datasets/USC-SIPI || true
python3 experiments/mul_eval/evaluate_paper_sharpening.py --dataset datasets/USC-SIPI --max-images 8 --size 512 --kernel standard_sharpen_5x5
python3 experiments/mul_eval/generate_paper_sharpening_visualizations.py
```

## Outputs

Expected output files:

```text
experiments/mul_eval/results/mul_error_exhaustive8.csv
experiments/mul_eval/results/mul_error_random32.csv
experiments/mul_eval/results/mul_error_summary.json
experiments/mul_eval/results/mul_error_compare_summary.json
experiments/mul_eval/results/mul_error_compare_summary.csv
experiments/mul_eval/results/mul_rtl_exhaustive8.csv
experiments/mul_eval/results/mul_rtl_random32_uniform32.csv
experiments/mul_eval/results/mul_rtl_random32_small12.csv
experiments/mul_eval/results/mul_rtl_random32_image_like.csv
experiments/mul_eval/results/image_gaussian_summary.csv
experiments/mul_eval/results/image_sobel_summary.csv
experiments/mul_eval/results/program_stability_summary.csv
experiments/mul_eval/results/mul_eval_report.md
experiments/mul_eval/results/mul_visualization_report.md
experiments/mul_eval/results/paper_sharpening/paper_sharpening_summary.csv
experiments/mul_eval/results/paper_sharpening/paper_sharpening_summary.json
experiments/mul_eval/results/paper_sharpening/paper_sharpening_report.md
```

Image outputs are written under:

```text
experiments/mul_eval/results/images/
```

Optional plots are generated when matplotlib is available:

```text
experiments/mul_eval/results/error_distribution.png
experiments/mul_eval/results/image_quality_summary.png
```

Multiplier comparison visualizations are written under both:

```text
experiments/mul_eval/results/figures/
Documents/bishe/visualizations_mul/
```

Paper-style sharpening visualizations are written under:

```text
experiments/mul_eval/results/paper_sharpening/figures/
Documents/bishe/visualizations_mul/paper_sharpening/
```

The visualization script writes SVG charts directly. PNG copies are generated
when a local SVG renderer such as `rsvg-convert`, ImageMagick, or Inkscape is
available; otherwise small PNG note placeholders are written and the report
records the limitation.

The same Markdown report is also copied to:

```text
Documents/bishe/SHA-MUL误差容忍性Benchmark评估说明.md
```

## Dataset Behavior

The image benchmark first searches the path passed by `--dataset` for
`.png/.jpg/.bmp/.tif` images. The default is:

```text
datasets/USC-SIPI
```

If no images are found, the script automatically uses synthetic fallback images:

- gradient
- checkerboard
- noise
- simple edge

The fallback is intended only to verify that the flow runs. Formal paper results
should use USC-SIPI or another public image dataset.

Images are converted to grayscale and resized to `size x size`. The convolution
implementation uses replicate padding.

## Program Stability

`run_mul_benchmarks.sh` probes Dhrystone when present and then falls back to
small sample programs such as `fibonacci`, `factorial`, `find_max_array`,
`sum1ton`, and `bubble_sort`. Each program/mode pair has an independent timeout
so a slow extended program does not invalidate shorter smoke tests. The probes
run when these commands are available:

```text
make timeout iverilog vvp python3 riscv64-unknown-elf-gcc
```

It runs two modes:

```text
exact:   alucsr=0, mulcsr=0,          divcsr=0
sha_mul: alucsr=0, mulcsr=0x00000003, divcsr=0
```

If the image dependencies are missing, the image scripts write `SKIPPED` rows to
the corresponding image summary CSVs only when `--allow-skip` is passed. By
default, missing image dependencies raise a clear error and the full benchmark
script stops before image evaluation. If the toolchain or sample programs are
unavailable, the script writes `SKIPPED` rows to `program_stability_summary.csv`
instead of failing the entire benchmark flow.

During program probes, the script redirects the default `phoeniX.vcd` dump to a
temporary `/tmp` sink using the existing `PHOENIX_VERILOG_DEFINES` Makefile
hook. This keeps benchmark runs from creating large waveform files by default.

## Original Approximate Multiplier

The exact multiplier and SHA-MUL Python models are still available for quick
device-level checks. The original phoeniX approximate multiplier is evaluated
through `Modules/Multiplier_Unit_MulCompare_Testbench.v`, which directly
instantiates:

```text
Approximate_Accuracy_Controllable_Multiplier
sha_mul
```

This avoids hand-writing an inaccurate Python model for the original multiplier.
The default original multiplier setting is `+ORIG_ER=0`, matching the aggressive
approximate configuration used for comparison. `+ORIG_ER=127` can be used later
as a sanity check.
