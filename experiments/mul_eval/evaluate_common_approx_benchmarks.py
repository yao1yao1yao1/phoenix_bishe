#!/usr/bin/env python3
"""Common approximate-multiplier benchmarks with image-processing workloads.

This script collects a compact benchmark suite for comparing Original Approx
MUL and PHX-SAP-GC. Device-level rows reuse the existing PHX-SAP-GC comparison
CSV when available, while image workloads are regenerated from multiplier LUTs.
"""

import argparse
import csv
import json
import math
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
PHX_DIR = RESULTS_DIR / "phx_sap_gc"
OUT_DIR = RESULTS_DIR / "common_approx_benchmarks"
IMAGE_DIR = OUT_DIR / "images"
FIG_DIR = OUT_DIR / "figures"
DOC_DIR = ROOT / "Documents" / "bishe"
DOC_FIG_DIR = DOC_DIR / "visualizations_mul" / "common_approx_benchmarks"

UINT32_MASK = (1 << 32) - 1
EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
DESIGNS = (
    ("original", "Original Approx MUL"),
    ("phx_sap_gc", "PHX-SAP-GC A8G24"),
)


def require_deps():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        print("[ERROR] Missing image benchmark dependency:", exc)
        print("Please run: python3 -m pip install -r experiments/mul_eval/requirements.txt")
        raise
    return np, Image


def ensure_dirs():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    DOC_FIG_DIR.mkdir(parents=True, exist_ok=True)


def safe_name(value):
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(value))


def find_dataset_images(dataset, max_images):
    if not dataset or not dataset.exists():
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


def write_coeff_vectors(coeffs):
    pairs = [(pixel, coeff) for pixel in range(256) for coeff in sorted(set(coeffs)) if coeff != 0]
    vector_path = OUT_DIR / "image_mul_pairs.hex"
    with vector_path.open("w", encoding="utf-8") as f:
        for a, b in pairs:
            f.write("%08x %08x\n" % (a, b))
    return vector_path, pairs


def compile_testbench():
    vvp_path = OUT_DIR / "common_mul_compare_tb.vvp"
    subprocess.check_call([
        "iverilog",
        "-IModules",
        "-o",
        str(vvp_path),
        "Modules/Multiplier_Unit_MulCompare_Testbench.v",
    ], cwd=str(ROOT))
    return vvp_path


def export_mul_lookup(coeffs):
    vector_path, _pairs = write_coeff_vectors(coeffs)
    rtl_csv = OUT_DIR / "image_mul_lookup.csv"
    vvp_path = compile_testbench()
    subprocess.check_call([
        "vvp",
        str(vvp_path),
        "+VECTORS=%s" % vector_path.relative_to(ROOT),
        "+OUT=%s" % rtl_csv.relative_to(ROOT),
        "+ORIG_ER=0",
    ], cwd=str(ROOT))

    lookup = {"exact": {}, "original": {}, "phx_sap_gc": {}}
    with rtl_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("status", "OK") != "OK":
                raise RuntimeError("RTL lookup reported %s at index %s" % (row.get("status"), row.get("index")))
            key = (int(row["a"], 16), int(row["b"], 16))
            lookup["exact"][key] = int(row["exact32"])
            lookup["original"][key] = int(row["original32"])
            lookup["phx_sap_gc"][key] = int(row["phx_sap_gc32"])
    return lookup, rtl_csv


def build_lut_arrays(lookup, coeffs, np):
    arrays = {}
    for design, table in lookup.items():
        arrays[design] = {}
        for coeff in sorted(set(coeffs)):
            if coeff == 0:
                arrays[design][coeff] = np.zeros(256, dtype=np.int64)
                continue
            arr = np.zeros(256, dtype=np.int64)
            for pixel in range(256):
                arr[pixel] = int(table[(pixel, coeff)])
            arrays[design][coeff] = arr
    return arrays


def pad(image, radius, np):
    return np.pad(image, ((radius, radius), (radius, radius)), mode="edge")


def gaussian(image, lut_by_coeff, np):
    kernel = ((1, 2, 1), (2, 4, 2), (1, 2, 1))
    padded = pad(image, 1, np)
    height, width = image.shape
    acc = np.zeros((height, width), dtype=np.int64)
    for ky in range(3):
        for kx in range(3):
            coeff = kernel[ky][kx]
            acc += lut_by_coeff[coeff][padded[ky : ky + height, kx : kx + width]]
    return np.clip(acc // 16, 0, 255).astype(np.uint8)


def sobel(image, lut_by_coeff, np):
    gx = ((-1, 0, 1), (-2, 0, 2), (-1, 0, 1))
    gy = ((-1, -2, -1), (0, 0, 0), (1, 2, 1))
    padded = pad(image, 1, np)
    height, width = image.shape
    sx = np.zeros((height, width), dtype=np.int64)
    sy = np.zeros((height, width), dtype=np.int64)
    for ky in range(3):
        for kx in range(3):
            window = padded[ky : ky + height, kx : kx + width]
            cx = gx[ky][kx]
            cy = gy[ky][kx]
            if cx > 0:
                sx += lut_by_coeff[cx][window]
            elif cx < 0:
                sx -= lut_by_coeff[-cx][window]
            if cy > 0:
                sy += lut_by_coeff[cy][window]
            elif cy < 0:
                sy -= lut_by_coeff[-cy][window]
    mag = np.rint(np.sqrt((sx.astype(np.float64) ** 2) + (sy.astype(np.float64) ** 2)))
    return np.clip(mag, 0, 255).astype(np.uint8)


def sharpen5x5(image, lut_by_coeff, np):
    kernel = (
        (0, 0, -1, 0, 0),
        (0, -1, -2, -1, 0),
        (-1, -2, 17, -2, -1),
        (0, -1, -2, -1, 0),
        (0, 0, -1, 0, 0),
    )
    padded = pad(image, 2, np)
    height, width = image.shape
    acc = np.zeros((height, width), dtype=np.int64)
    for ky in range(5):
        for kx in range(5):
            coeff = kernel[ky][kx]
            if coeff == 0:
                continue
            window = padded[ky : ky + height, kx : kx + width]
            prod = lut_by_coeff[abs(coeff)][window]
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
        "MAE": float(abs_diff.mean()),
        "MSE": mse,
        "PSNR": psnr,
        "SSIM": simple_ssim(exact, approx, np),
        "MaxAE": int(abs_diff.max()),
        "changed_ratio": float((abs_diff > 0).mean()),
        "within1_ratio": float((abs_diff <= 1).mean()),
    }


def save_image(path, array, Image):
    Image.fromarray(array.astype("uint8"), mode="L").save(path)


def run_image_benchmarks(args, np, Image):
    images, source = load_images(Path(args.dataset) if args.dataset else None, args.max_images, args.image_size, np, Image)
    coeffs = [1, 2, 4, 17]
    lookup, lookup_csv = export_mul_lookup(coeffs)
    luts = build_lut_arrays(lookup, coeffs, np)
    tasks = [
        ("gaussian", gaussian),
        ("sobel", sobel),
        ("sharpen5x5", sharpen5x5),
    ]

    rows = []
    for task_name, func in tasks:
        for image_name, image in images:
            exact = func(image, luts["exact"], np)
            save_image(IMAGE_DIR / ("%s_%s_exact.png" % (task_name, image_name)), exact, Image)
            for design, label in DESIGNS:
                approx = func(image, luts[design], np)
                diff = np.abs(approx.astype(np.int16) - exact.astype(np.int16)).astype(np.uint8)
                save_image(IMAGE_DIR / ("%s_%s_%s.png" % (task_name, image_name, design)), approx, Image)
                save_image(IMAGE_DIR / ("%s_%s_diff_%s.png" % (task_name, image_name, design)), diff, Image)
                row = {
                    "task": task_name,
                    "image": image_name,
                    "design": design,
                    "label": label,
                    "source": source,
                    "width": image.shape[1],
                    "height": image.shape[0],
                }
                row.update(quality_metrics(exact, approx, np))
                rows.append(row)

    csv_path = OUT_DIR / "common_image_quality.csv"
    fields = ["task", "image", "design", "label", "source", "width", "height", "MAE", "MSE", "PSNR", "SSIM", "MaxAE", "changed_ratio", "within1_ratio"]
    write_csv(csv_path, rows, fields)
    return rows, csv_path, lookup_csv, source, len(images)


def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def copy_device_results():
    src = PHX_DIR / "phx_sap_gc_device_error_compare.csv"
    dst = OUT_DIR / "common_device_error.csv"
    rows = read_csv(src)
    if rows:
        shutil.copyfile(src, dst)
    return rows, dst


def copy_proxy_results():
    copied = []
    for name in ("phx_sap_gc_switching_proxy.csv", "phx_sap_gc_ppa_proxy.csv"):
        src = PHX_DIR / name
        dst = OUT_DIR / ("common_" + name.replace("phx_sap_gc_", ""))
        if src.exists():
            shutil.copyfile(src, dst)
            copied.append(dst)
    return copied


def aggregate_image_rows(rows):
    out = []
    for task in sorted(set(row["task"] for row in rows)):
        for design, label in DESIGNS:
            selected = [row for row in rows if row["task"] == task and row["design"] == design]
            if not selected:
                continue
            def avg(key):
                vals = [float(row[key]) for row in selected if str(row[key]) != "inf"]
                return float("inf") if not vals else sum(vals) / len(vals)
            out.append({
                "task": task,
                "design": design,
                "label": label,
                "num_images": len(selected),
                "avg_MAE": avg("MAE"),
                "avg_MSE": avg("MSE"),
                "avg_PSNR": avg("PSNR"),
                "avg_SSIM": avg("SSIM"),
                "MaxAE": max(int(row["MaxAE"]) for row in selected),
            })
    return out


def fmt(value):
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return "%.6g" % value
    return str(value)


def try_plot(device_rows, image_summary):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return ["matplotlib unavailable: %s" % exc]

    colors = {"original": "#4C78A8", "phx_sap_gc": "#F58518"}

    if device_rows:
        benches = []
        for row in device_rows:
            if row["benchmark"] not in benches:
                benches.append(row["benchmark"])
        fig, ax = plt.subplots(figsize=(10, 4.8))
        x = list(range(len(benches)))
        width = 0.35
        for offset, design in [(-width / 2, "original"), (width / 2, "phx_sap_gc")]:
            vals = []
            for bench in benches:
                row = next((r for r in device_rows if r["benchmark"] == bench and r["design"] == design), None)
                vals.append(float(row["NMED"]) if row else 0.0)
            ax.bar([v + offset for v in x], vals, width=width, color=colors[design], label=design)
        ax.set_xticks(x)
        ax.set_xticklabels(benches, rotation=15, ha="right")
        ax.set_yscale("log")
        ax.set_ylabel("NMED")
        ax.set_title("Device-Level Common Benchmark NMED")
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        fig.tight_layout()
        for path in (FIG_DIR / "common_device_nmed.png", FIG_DIR / "common_device_nmed.svg", DOC_FIG_DIR / "common_device_nmed.png", DOC_FIG_DIR / "common_device_nmed.svg"):
            fig.savefig(path, dpi=180 if path.suffix == ".png" else None)
        plt.close(fig)

    tasks = sorted(set(row["task"] for row in image_summary))
    for metric, ylabel, out_name in [("avg_MAE", "Average MAE", "common_image_mae"), ("avg_PSNR", "Average PSNR", "common_image_psnr"), ("avg_SSIM", "Average SSIM", "common_image_ssim")]:
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        x = list(range(len(tasks)))
        width = 0.35
        for offset, design in [(-width / 2, "original"), (width / 2, "phx_sap_gc")]:
            vals = []
            for task in tasks:
                row = next((r for r in image_summary if r["task"] == task and r["design"] == design), None)
                value = float(row[metric]) if row else 0.0
                if math.isinf(value):
                    value = 80.0 if metric == "avg_PSNR" else value
                vals.append(value)
            ax.bar([v + offset for v in x], vals, width=width, color=colors[design], label=design)
        ax.set_xticks(x)
        ax.set_xticklabels(tasks, rotation=10, ha="right")
        ax.set_ylabel(ylabel)
        ax.set_title("Image Processing Benchmark %s" % ylabel)
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        fig.tight_layout()
        for path in (FIG_DIR / ("%s.png" % out_name), FIG_DIR / ("%s.svg" % out_name), DOC_FIG_DIR / ("%s.png" % out_name), DOC_FIG_DIR / ("%s.svg" % out_name)):
            fig.savefig(path, dpi=180 if path.suffix == ".png" else None)
        plt.close(fig)
    return []


def write_report(device_rows, image_rows, image_summary, copied_proxy, warnings, source, num_images, lookup_csv):
    report = OUT_DIR / "common_approx_benchmark_report.md"
    doc_report = DOC_DIR / "20260827_近似乘法器通用Benchmark_PHX-SAP-GC.md"

    lines = []
    lines.append("# 近似乘法器通用 Benchmark：Original Approx MUL vs PHX-SAP-GC")
    lines.append("")
    lines.append("本报告选取近似乘法器论文中常用的器件级误差指标，并加入图像处理 workload，用于评估 `PHX-SAP-GC A8G24` 相对 `Original Approx MUL` 的误差、切换活动和应用级影响。")
    lines.append("")
    lines.append("## Benchmark 选择")
    lines.append("")
    lines.append("| 类别 | benchmark | 用途 |")
    lines.append("|---|---|---|")
    lines.append("| 器件级 | exhaustive8 | 8-bit x 8-bit 全空间，覆盖像素/小系数乘法 |")
    lines.append("| 器件级 | random32_uniform32 | 32-bit 均匀随机输入，压力测试通用误差 |")
    lines.append("| 器件级 | random32_small12 | 12-bit 小整数输入，观察低列截断边界 |")
    lines.append("| 器件级 | random32_image_like | 图像像素类输入分布 |")
    lines.append("| 图像处理 | Gaussian Blur | 平滑滤波，系数小且误差可容忍 |")
    lines.append("| 图像处理 | Sobel Edge Detection | 边缘检测，乘加后非线性幅值输出 |")
    lines.append("| 图像处理 | 5x5 Sharpening | 锐化增强，含正负系数和较大中心系数 17 |")
    lines.append("")
    lines.append("图像数据源：`%s`，图像数量：`%s`。乘法查表：`%s`。" % (source, num_images, lookup_csv.relative_to(ROOT)))
    lines.append("")
    lines.append("## 器件级误差")
    lines.append("")
    lines.append("| benchmark | design | cases | ER | MAE | NMED | MaxAE | ME |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for row in device_rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            row["benchmark"], row["label"], row["num_cases"], fmt(float(row["ER"])),
            fmt(float(row["MAE"])), fmt(float(row["NMED"])), row["MaxAE"], fmt(float(row["ME"]))))
    lines.append("")
    lines.append("## 图像处理汇总")
    lines.append("")
    lines.append("| task | design | images | avg_MAE | avg_PSNR | avg_SSIM | MaxAE |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for row in image_summary:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            row["task"], row["label"], row["num_images"], fmt(row["avg_MAE"]),
            fmt(row["avg_PSNR"]), fmt(row["avg_SSIM"]), row["MaxAE"]))
    lines.append("")
    lines.append("## 说明")
    lines.append("")
    lines.append("- 器件级结果来自 `phx_sap_gc_device_error_compare.csv`，随机分布使用同一批采样输入。")
    lines.append("- 图像 benchmark 使用 RTL 乘法查表，随后在 Python 中执行滤波/边缘检测/锐化流程。")
    lines.append("- 若数据源为 `synthetic_fallback`，结果用于验证流程和趋势；正式论文建议替换为 USC-SIPI、Kodak 或同等级公开图像集。")
    lines.append("- `small12` 和小系数图像任务会暴露 PHX-SAP-GC 低列截断负偏置，是后续 `G=4` 或边界补偿消融实验的重点。")
    if copied_proxy:
        lines.append("- 已同步输出切换/PPA 代理 CSV：%s。" % ", ".join(str(p.relative_to(ROOT)) for p in copied_proxy))
    if warnings:
        lines.append("")
        lines.append("## Warnings")
        for warning in warnings:
            lines.append("- %s" % warning)
    text = "\n".join(lines) + "\n"
    report.write_text(text, encoding="utf-8")
    doc_report.write_text(text, encoding="utf-8")
    return report, doc_report


def save_summary_json(device_rows, image_rows, image_summary, source, num_images):
    path = OUT_DIR / "common_approx_benchmark_summary.json"
    path.write_text(json.dumps({
        "device_error": device_rows,
        "image_quality": image_rows,
        "image_summary": image_summary,
        "image_source": source,
        "num_images": num_images,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def parse_args():
    parser = argparse.ArgumentParser(description="Run common approximate-multiplier benchmarks including image processing.")
    parser.add_argument("--dataset", default="", help="Optional image dataset directory. Uses synthetic fallback when absent.")
    parser.add_argument("--max-images", type=int, default=4, help="Max dataset images. Default: 4.")
    parser.add_argument("--image-size", type=int, default=128, help="Image resize dimension. Default: 128.")
    return parser.parse_args()


def main():
    args = parse_args()
    np, Image = require_deps()
    ensure_dirs()
    device_rows, device_csv = copy_device_results()
    copied_proxy = copy_proxy_results()
    image_rows, image_csv, lookup_csv, source, num_images = run_image_benchmarks(args, np, Image)
    image_summary = aggregate_image_rows(image_rows)
    summary_csv = OUT_DIR / "common_image_quality_summary.csv"
    write_csv(summary_csv, image_summary, ["task", "design", "label", "num_images", "avg_MAE", "avg_MSE", "avg_PSNR", "avg_SSIM", "MaxAE"])
    summary_json = save_summary_json(device_rows, image_rows, image_summary, source, num_images)
    warnings = try_plot(device_rows, image_summary)
    report, doc_report = write_report(device_rows, image_rows, image_summary, copied_proxy, warnings, source, num_images, lookup_csv)

    print("Wrote %s" % device_csv.relative_to(ROOT))
    print("Wrote %s" % image_csv.relative_to(ROOT))
    print("Wrote %s" % summary_csv.relative_to(ROOT))
    print("Wrote %s" % summary_json.relative_to(ROOT))
    print("Wrote %s" % report.relative_to(ROOT))
    print("Wrote %s" % doc_report.relative_to(ROOT))
    print("Wrote figures to %s" % FIG_DIR.relative_to(ROOT))
    print("Wrote images to %s" % IMAGE_DIR.relative_to(ROOT))


if __name__ == "__main__":
    main()
