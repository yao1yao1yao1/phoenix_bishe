#!/usr/bin/env python3
"""Paper-style 5x5 image sharpening benchmark for multiplier comparison."""

import argparse
import csv
import json
import math
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results" / "paper_sharpening"
IMAGE_DIR = RESULTS_DIR / "images"
DOC_IMAGE_DIR = ROOT / "Documents" / "bishe" / "visualizations_mul" / "paper_sharpening" / "images"
DOC_REPORT = ROOT / "Documents" / "bishe" / "SHA-MUL论文图像Benchmark对比说明.md"
EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

ORIGINAL_LEVELS = [
    ("level6", "6", 0x7E),
    ("level5", "5", 0x7C),
    ("level4", "4", 0x78),
    ("level3", "3", 0x70),
    ("level2", "2", 0x60),
    ("level1", "1", 0x40),
    ("level0", "0", 0x00),
]

PAPER_PSNR = {
    "Paper Default Error Level 6": 46.32,
    "Paper Default Error Level 5": 43.99,
    "Paper Default Error Level 4": 41.78,
    "Paper Default Error Level 3": 37.51,
    "Paper Default Error Level 2": 31.27,
    "Paper Default Error Level 1": 26.52,
    "Paper Default Error Level 0": 21.82,
    "Paper AxRM1": 48.62,
    "Paper AxRM2": 32.31,
    "Paper AxRM3": 22.51,
    "Paper Ax8-1": 53.68,
    "Paper Ax8-2": 23.54,
}


def require_deps():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        print("[ERROR] Missing image benchmark dependency:", exc)
        print("Please run:")
        print("  python3 -m pip install -r experiments/mul_eval/requirements.txt")
        raise
    return np, Image


def kernel_by_name(name):
    if name == "standard_sharpen_5x5":
        return [
            [0, 0, -1, 0, 0],
            [0, -1, -2, -1, 0],
            [-1, -2, 17, -2, -1],
            [0, -1, -2, -1, 0],
            [0, 0, -1, 0, 0],
        ]
    if name == "strong_sharpen_5x5":
        return [
            [-1, -1, -1, -1, -1],
            [-1, 2, 2, 2, -1],
            [-1, 2, 9, 2, -1],
            [-1, 2, 2, 2, -1],
            [-1, -1, -1, -1, -1],
        ]
    raise ValueError("unsupported kernel: %s" % name)


def safe_name(value):
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(value))


def find_dataset_images(dataset, max_images):
    if not dataset.exists():
        return []
    files = sorted(p for p in dataset.rglob("*") if p.suffix.lower() in EXTS)
    return files[:max_images]


def synthetic_images(size, np):
    axis = np.linspace(0, 255, size, dtype=np.uint8)
    gradient = np.tile(axis, (size, 1))
    checker = (((np.indices((size, size)).sum(axis=0) // 16) % 2) * 255).astype(np.uint8)
    rng = np.random.default_rng(2026)
    noise = rng.integers(0, 256, size=(size, size), dtype=np.uint8)
    edge = np.zeros((size, size), dtype=np.uint8)
    edge[:, size // 2 :] = 255
    return [
        ("gradient", gradient),
        ("checkerboard", checker),
        ("noise", noise),
        ("simple_edge", edge),
    ]


def load_images(dataset, max_images, size, np, Image):
    files = find_dataset_images(dataset, max_images)
    if not files:
        return synthetic_images(size, np), "synthetic_fallback"

    source = "USC-SIPI" if "USC-SIPI" in dataset.parts else "dataset"
    resample_bilinear = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    images = []
    for path in files:
        with Image.open(path) as img:
            img = img.convert("L").resize((size, size), resample_bilinear)
            images.append((safe_name(path.stem), np.array(img, dtype=np.uint8)))
    return images, source


def write_vectors(kernel):
    coeffs = sorted(set(abs(v) for row in kernel for v in row))
    pairs = [(pixel, coeff) for pixel in range(256) for coeff in coeffs]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    vector_path = RESULTS_DIR / "sharpening_mul_vectors.hex"
    with vector_path.open("w", encoding="utf-8") as f:
        for a, b in pairs:
            f.write("%08x %08x\n" % (a, b))
    return vector_path, pairs


def compile_testbench():
    vvp_path = RESULTS_DIR / "paper_sharpening_mul_compare_tb.vvp"
    subprocess.check_call([
        "iverilog",
        "-IModules",
        "-o",
        str(vvp_path),
        "Modules/Multiplier_Unit_MulCompare_Testbench.v",
    ], cwd=str(ROOT))
    return vvp_path


def parse_rtl_csv(path):
    rows = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("status") != "OK":
                raise RuntimeError("RTL lookup reported %s at index %s" % (row.get("status"), row.get("index")))
            key = (int(row["a"], 16), int(row["b"], 16))
            rows[key] = {
                "exact": int(row["exact32"]),
                "original": int(row["original32"]),
                "threshold_sha": int(row.get("threshold_sha32", row.get("sha32"))),
                "lpq_sha": int(row["lpq_sha32"]),
            }
    return rows


def export_mul_lookup(vector_path):
    lookup_csv = RESULTS_DIR / "sharpening_mul_lookup.csv"
    vvp_path = compile_testbench()
    level_lookups = {}
    threshold_lookup = None
    lpq_lookup = None

    for level_key, _level, er_bits in ORIGINAL_LEVELS:
        rtl_csv = RESULTS_DIR / ("sharpening_mul_lookup_%s.csv" % level_key)
        subprocess.check_call([
            "vvp",
            str(vvp_path),
            "+VECTORS=%s" % vector_path.relative_to(ROOT),
            "+OUT=%s" % rtl_csv.relative_to(ROOT),
            "+ORIG_ER=%d" % er_bits,
        ], cwd=str(ROOT))
        parsed = parse_rtl_csv(rtl_csv)
        level_lookups[level_key] = {key: value["original"] for key, value in parsed.items()}
        if threshold_lookup is None:
            threshold_lookup = {key: value["threshold_sha"] for key, value in parsed.items()}
            lpq_lookup = {key: value["lpq_sha"] for key, value in parsed.items()}

    exact_lookup = {key: (key[0] * key[1]) & 0xFFFFFFFF for key in threshold_lookup}
    with lookup_csv.open("w", encoding="utf-8", newline="") as f:
        fields = ["a", "b", "exact32"] + ["original_%s" % item[0] for item in ORIGINAL_LEVELS] + ["threshold_sha32", "lpq_sha32"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for key in sorted(exact_lookup):
            row = {"a": key[0], "b": key[1], "exact32": exact_lookup[key], "threshold_sha32": threshold_lookup[key], "lpq_sha32": lpq_lookup[key]}
            for level_key, _level, _er_bits in ORIGINAL_LEVELS:
                row["original_%s" % level_key] = level_lookups[level_key][key]
            writer.writerow(row)
    return lookup_csv, exact_lookup, level_lookups, threshold_lookup, lpq_lookup


def build_lut_arrays(lookups, coeffs, np):
    arrays = {}
    for name, lookup in lookups.items():
        arrays[name] = {}
        for coeff in coeffs:
            arr = np.zeros(256, dtype=np.int64)
            for pixel in range(256):
                arr[pixel] = int(lookup[(pixel, coeff)])
            arrays[name][coeff] = arr
    return arrays


def convolve_sharpen(image, kernel, lut_by_coeff, np):
    padded = np.pad(image, ((2, 2), (2, 2)), mode="edge")
    height, width = image.shape
    acc = np.zeros((height, width), dtype=np.int64)
    for ky in range(5):
        for kx in range(5):
            coeff = int(kernel[ky][kx])
            if coeff == 0:
                continue
            coeff_abs = abs(coeff)
            window = padded[ky : ky + height, kx : kx + width]
            prod = lut_by_coeff[coeff_abs][window]
            if coeff > 0:
                acc += prod
            else:
                acc -= prod
    return np.clip(acc, 0, 255).astype(np.uint8)


def simple_ssim(a, b, np):
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu_a = a.mean()
    mu_b = b.mean()
    var_a = ((a - mu_a) ** 2).mean()
    var_b = ((b - mu_b) ** 2).mean()
    cov = ((a - mu_a) * (b - mu_b)).mean()
    denom = ((mu_a * mu_a) + (mu_b * mu_b) + c1) * (var_a + var_b + c2)
    if denom == 0:
        return 1.0
    return float(((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / denom)


def quality_metrics(exact, approx, np):
    diff = approx.astype(np.int32) - exact.astype(np.int32)
    abs_diff = np.abs(diff)
    mse = float((diff.astype(np.float64) ** 2).mean())
    psnr = float("inf") if mse == 0 else 10.0 * math.log10((255.0 * 255.0) / mse)
    return {
        "MSE": mse,
        "PSNR": psnr,
        "MAE": float(abs_diff.mean()),
        "MaxAE": int(abs_diff.max()),
        "SSIM": simple_ssim(exact, approx, np),
        "changed_ratio": float((abs_diff > 0).mean()),
        "within1_ratio": float((abs_diff <= 1).mean()),
    }


def save_image(path, array, Image):
    Image.fromarray(array.astype("uint8"), mode="L").save(path)


def save_diff(path, exact, approx, np, Image):
    diff = np.abs(approx.astype(np.int16) - exact.astype(np.int16)).astype(np.float64)
    if diff.max() > 0:
        diff = (diff / diff.max()) * 255.0
    save_image(path, diff.astype(np.uint8), Image)


def fmt(value):
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return "%.6g" % value
    return str(value)


def aggregate(rows):
    out = []
    groups = {}
    for row in rows:
        if row["design"] == "exact":
            continue
        key = (row["design"], row["error_level"], row["er_bits"])
        groups.setdefault(key, []).append(row)
    for (design, error_level, er_bits), items in groups.items():
        psnr_values = []
        for item in items:
            value = item["PSNR"]
            if isinstance(value, str) and value == "inf":
                continue
            value = float(value)
            if not math.isinf(value):
                psnr_values.append(value)
        out.append({
            "design": design,
            "error_level": error_level,
            "er_bits": er_bits,
            "num_images": len(items),
            "avg_MSE": sum(float(item["MSE"]) for item in items) / len(items),
            "avg_PSNR": float("inf") if not psnr_values else sum(psnr_values) / len(psnr_values),
            "avg_MAE": sum(float(item["MAE"]) for item in items) / len(items),
            "MaxAE": max(int(item["MaxAE"]) for item in items),
            "avg_SSIM": sum(float(item["SSIM"]) for item in items) / len(items),
            "avg_changed_ratio": sum(float(item["changed_ratio"]) for item in items) / len(items),
            "avg_within1_ratio": sum(float(item["within1_ratio"]) for item in items) / len(items),
        })
    return out


def markdown_table(rows, fields):
    lines = ["| " + " | ".join(fields) + " |", "| " + " | ".join(["---"] * len(fields)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(fmt(row.get(field, "")) for field in fields) + " |")
    return "\n".join(lines)


def write_report(args, source, num_images, summary_rows, aggregate_rows, kernel):
    report_path = RESULTS_DIR / "paper_sharpening_report.md"
    paper_rows = [{"paper_item": key, "PSNR_dB": value} for key, value in PAPER_PSNR.items()]
    fields = ["design", "error_level", "er_bits", "num_images", "avg_MSE", "avg_PSNR", "avg_MAE", "MaxAE", "avg_SSIM"]
    psnr_by_design = {(row["design"], str(row["error_level"])): row["avg_PSNR"] for row in aggregate_rows}
    threshold_psnr = psnr_by_design.get(("threshold_sha", "fixed_threshold_half_fill"))
    lpq_psnr = psnr_by_design.get(("lpq_sha", "low_value_preserved_quantized"))
    original_level6_psnr = psnr_by_design.get(("original", "6"))
    original_level0_psnr = psnr_by_design.get(("original", "0"))
    if threshold_psnr is not None and lpq_psnr is not None:
        local_conclusion = "本地结果中，Threshold SHA-MUL 平均 PSNR 为 %.4g dB，LPQ-SHA-MUL 平均 PSNR 为 %.4g dB。LPQ 通过保留 1/2/4 等小卷积系数乘积，主要用于改善 Threshold Half-fill 在图像卷积 workload 中的质量；是否优于 Original Approx MUL level 6/0 仍需结合完整表格判断。" % (
            threshold_psnr,
            lpq_psnr,
        )
    elif threshold_psnr is not None and original_level6_psnr is not None and threshold_psnr < original_level6_psnr:
        local_conclusion = "本地 synthetic fallback 结果中，Threshold SHA-MUL 平均 PSNR 为 %.4g dB，低于 Original Approx MUL level 6 的 %.4g dB，也低于 level 0 的 %.4g dB；因此当前结果不支持 Threshold SHA-MUL 在该 5x5 sharpening benchmark 下优于原有乘法器。" % (
            threshold_psnr,
            original_level6_psnr,
            original_level0_psnr if original_level0_psnr is not None else float("nan"),
        )
    else:
        local_conclusion = "本地结果需要结合完整表格判断 SHA-MUL 与 Original Approx MUL 的相对质量。"
    content = """# SHA-MUL 论文图像 Benchmark 对比说明

## 1. 实验目的

本实验按照 phoeniX 原论文的图像质量评估思路，建立 5x5 image sharpening benchmark，对比论文默认 error-configurable multiplier、本文阈值 Half-fill SHA-MUL 与 LPQ-SHA-MUL。

## 2. 与 phoeniX 原论文评估流程的对应关系

- 使用 image sharpening 图像处理应用。
- 输入统一为 {size}x{size} 8-bit grayscale image。
- 只近似卷积中的 multiplication，累加、符号处理、裁剪等操作保持精确。
- 使用 MSE 和 PSNR 作为论文对齐指标，同时补充 MAE、MaxAE、SSIM、Changed Pixel Ratio 和 Within-1-LSB Ratio。

## 3. 输入图像与 kernel 设置

- 数据源：{source}
- 图像数量：{num_images}
- 边界处理：replicate padding
- kernel：{kernel_name}

The paper uses a 5x5 sharpening kernel from its reference [19]. Since the exact coefficients of that referenced kernel are not included in the current repository, this experiment uses a fixed reproducible 5x5 sharpening kernel for method-level reproduction.

```text
{kernel_text}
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

{aggregate_table}

完整逐图结果见 `paper_sharpening_summary.csv`。

## 8. 与论文 Table V/Table VI 的参考对照

这些数值是论文中在其图像与流程下报告的参考结果。本仓库重新实验使用的图像和 kernel 可能不完全一致，因此这是 method-level reproduction and comparison，不是 exact reproduction。

{paper_table}

## 9. 可视化图表路径

- `experiments/mul_eval/results/paper_sharpening/figures/paper_sharpening_psnr_by_error_level.svg`
- `experiments/mul_eval/results/paper_sharpening/figures/paper_sharpening_error_metrics.svg`
- `experiments/mul_eval/results/paper_sharpening/figures/paper_sharpening_image_examples.svg`
- `experiments/mul_eval/results/paper_sharpening/figures/paper_reference_psnr_compare.svg`
- `Documents/bishe/visualizations_mul/paper_sharpening/`

## 10. 结论与局限性

按照 phoeniX 原论文的图像处理评估流程，本文在 5x5 image sharpening benchmark 中仅对卷积乘法引入近似，加法、减法和裁剪等操作保持精确。实验结果表明，Original Approx MUL 随 error level 改变表现出可配置的图像质量变化；Threshold Half-fill SHA-MUL 的代表值集合较少，会将 1/2/4 映射为 0，并将 17 映射为 64，因此不适合小卷积系数 workload。LPQ-SHA-MUL 通过低值保真和高值量化，将 1/2/4 保留为原值，并将 17 量化为 16，从结构上降低了小系数卷积中的近似误差。需要指出的是，该实验属于方法级对齐复现，由于输入图像和具体 kernel 可能与原论文不同，因此不能直接等价替代原论文 Table V/Table VI，但可以用于比较本文 SHA-MUL 与 phoeniX 默认近似乘法器在同一图像 workload 下的相对质量。

若 `source = synthetic_fallback`，该结果只用于验证流程，不作为正式论文结论；正式 benchmark 建议替换为 USC-SIPI 或 Kodak 图像集。若 LPQ-SHA-MUL 仍明显低于 Original Approx MUL level 6，则说明还需要 small-coefficient bypass、系数感知代表值或 shift-add 稀疏实现继续优化。

{local_conclusion}
""".format(
        size=args.size,
        source=source,
        num_images=num_images,
        kernel_name=args.kernel,
        kernel_text="\n".join(" ".join("%3d" % v for v in row) for row in kernel),
        aggregate_table=markdown_table(aggregate_rows, fields),
        paper_table=markdown_table(paper_rows, ["paper_item", "PSNR_dB"]),
        local_conclusion=local_conclusion,
    )
    report_path.write_text(content, encoding="utf-8")
    DOC_REPORT.parent.mkdir(parents=True, exist_ok=True)
    DOC_REPORT.write_text(content, encoding="utf-8")
    return report_path


def main():
    parser = argparse.ArgumentParser(description="Evaluate paper-style 5x5 sharpening with RTL multiplier lookups.")
    parser.add_argument("--dataset", default="datasets/USC-SIPI")
    parser.add_argument("--max-images", type=int, default=8)
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--kernel", choices=["standard_sharpen_5x5", "strong_sharpen_5x5"], default="standard_sharpen_5x5")
    args = parser.parse_args()

    np, Image = require_deps()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    DOC_IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    kernel = kernel_by_name(args.kernel)
    images, source = load_images(ROOT / args.dataset, args.max_images, args.size, np, Image)
    vector_path, _pairs = write_vectors(kernel)
    lookup_csv, exact_lookup, level_lookups, threshold_lookup, lpq_lookup = export_mul_lookup(vector_path)

    coeffs = sorted(set(abs(v) for row in kernel for v in row))
    lookups = {
        "exact": exact_lookup,
        "threshold_sha": threshold_lookup,
        "lpq_sha": lpq_lookup,
    }
    for level_key, _level, _er_bits in ORIGINAL_LEVELS:
        lookups["original_%s" % level_key] = level_lookups[level_key]
    lut_arrays = build_lut_arrays(lookups, coeffs, np)

    rows = []
    for image_name, image in images:
        exact = convolve_sharpen(image, kernel, lut_arrays["exact"], np)
        save_image(IMAGE_DIR / ("%s_input.png" % image_name), image, Image)
        save_image(IMAGE_DIR / ("%s_exact.png" % image_name), exact, Image)
        for path in [IMAGE_DIR / ("%s_input.png" % image_name), IMAGE_DIR / ("%s_exact.png" % image_name)]:
            shutil.copy2(path, DOC_IMAGE_DIR / path.name)

        rows.append({
            "task": "paper_sharpening",
            "image": image_name,
            "source": source,
            "design": "exact",
            "error_level": "exact",
            "er_bits": "0x00",
            "width": args.size,
            "height": args.size,
            "MSE": 0.0,
            "PSNR": "inf",
            "MAE": 0.0,
            "MaxAE": 0,
            "SSIM": 1.0,
            "changed_ratio": 0.0,
            "within1_ratio": 1.0,
            "status": "OK",
            "notes": "",
        })

        for level_key, level, er_bits in ORIGINAL_LEVELS:
            design_key = "original_%s" % level_key
            approx = convolve_sharpen(image, kernel, lut_arrays[design_key], np)
            out_name = "%s_original_%s.png" % (image_name, level_key)
            save_image(IMAGE_DIR / out_name, approx, Image)
            shutil.copy2(IMAGE_DIR / out_name, DOC_IMAGE_DIR / out_name)
            if level_key in ("level6", "level0"):
                diff_name = "%s_diff_original_%s.png" % (image_name, level_key)
                save_diff(IMAGE_DIR / diff_name, exact, approx, np, Image)
                shutil.copy2(IMAGE_DIR / diff_name, DOC_IMAGE_DIR / diff_name)
            metrics = quality_metrics(exact, approx, np)
            row = {
                "task": "paper_sharpening",
                "image": image_name,
                "source": source,
                "design": "original",
                "error_level": level,
                "er_bits": "0x%02X" % er_bits,
                "width": args.size,
                "height": args.size,
                "status": "OK",
                "notes": "",
            }
            row.update(metrics)
            rows.append(row)

        for design_key, error_level, er_bits, out_suffix in (
            ("threshold_sha", "fixed_threshold_half_fill", "mulcsr=0x00000003", "threshold_sha"),
            ("lpq_sha", "low_value_preserved_quantized", "mulcsr=0x00000005", "lpq_sha"),
        ):
            approx = convolve_sharpen(image, kernel, lut_arrays[design_key], np)
            save_image(IMAGE_DIR / ("%s_%s.png" % (image_name, out_suffix)), approx, Image)
            save_diff(IMAGE_DIR / ("%s_diff_%s.png" % (image_name, out_suffix)), exact, approx, np, Image)
            shutil.copy2(IMAGE_DIR / ("%s_%s.png" % (image_name, out_suffix)), DOC_IMAGE_DIR / ("%s_%s.png" % (image_name, out_suffix)))
            shutil.copy2(IMAGE_DIR / ("%s_diff_%s.png" % (image_name, out_suffix)), DOC_IMAGE_DIR / ("%s_diff_%s.png" % (image_name, out_suffix)))
            metrics = quality_metrics(exact, approx, np)
            row = {
                "task": "paper_sharpening",
                "image": image_name,
                "source": source,
                "design": design_key,
                "error_level": error_level,
                "er_bits": er_bits,
                "width": args.size,
                "height": args.size,
                "status": "OK",
                "notes": "",
            }
            row.update(metrics)
            rows.append(row)

    summary_csv = RESULTS_DIR / "paper_sharpening_summary.csv"
    fields = ["task", "image", "source", "design", "error_level", "er_bits", "width", "height", "MSE", "PSNR", "MAE", "MaxAE", "SSIM", "changed_ratio", "within1_ratio", "status", "notes"]
    with summary_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    aggregate_rows = aggregate(rows)
    summary_json = RESULTS_DIR / "paper_sharpening_summary.json"
    summary_json.write_text(json.dumps({
        "source": source,
        "num_images": len(images),
        "size": args.size,
        "kernel": args.kernel,
        "kernel_coefficients": kernel,
        "mul_lookup_csv": str(lookup_csv.relative_to(ROOT)),
        "aggregate": aggregate_rows,
        "paper_reference_psnr": PAPER_PSNR,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    report = write_report(args, source, len(images), rows, aggregate_rows, kernel)
    print("Wrote %s" % summary_csv.relative_to(ROOT))
    print("Wrote %s" % summary_json.relative_to(ROOT))
    print("Wrote %s" % report.relative_to(ROOT))
    print("Wrote %s" % DOC_REPORT.relative_to(ROOT))
    print("Image source: %s" % source)


if __name__ == "__main__":
    main()
