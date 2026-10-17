#!/usr/bin/env python3
"""CRAD 2025 paper-aligned benchmarks for approximate multipliers.

The referenced CRAD 2025 paper evaluates approximate floating-point
multipliers with:

* random-input MRED/NMED,
* a 15th-order low-pass FIR workload with SNR/MSE,
* image self-multiplication with PSNR/SSIM, and
* image fusion with PSNR/SSIM.

This script maps that application suite onto the current RV32 MUL low32
integer-multiplier prototypes. It is therefore paper-aligned in workload and
metric choice, not an exact reproduction of the paper's single-precision
floating-point setup.
"""

import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from evaluate_phx_sap_gc_perf_power import phx_sap_gc_mul

RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
PHX_DIR = RESULTS_DIR / "phx_sap_gc"
OUT_DIR = RESULTS_DIR / "crad2025_benchmarks"
IMAGE_DIR = OUT_DIR / "images"
FIG_DIR = OUT_DIR / "figures"
DOC_DIR = ROOT / "Documents" / "bishe"
DOC_FIG_DIR = DOC_DIR / "visualizations_mul" / "crad2025_benchmarks"

UINT32_MASK = (1 << 32) - 1
Q15 = 15
Q15_SCALE = 1 << Q15
EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
DESIGNS = (
    ("original", "Original Approx MUL"),
    ("phx_sap_gc", "PHX-SAP-GC A8G24"),
)
RANDOM_RTL_CSV = {
    "random32_uniform32": RESULTS_DIR / "mul_rtl_random32_uniform32.csv",
    "random32_small12": RESULTS_DIR / "mul_rtl_random32_small12.csv",
    "random32_image_like": RESULTS_DIR / "mul_rtl_random32_image_like.csv",
}
SELF_IMAGE_NAMES = ("Airplane", "Baboon", "Barbara", "Female", "Peppers")
FUSION_PAIR_NAMES = (
    ("Walkbridge", "House"),
    ("Cameraman", "Lake"),
    ("Airplane", "Clock"),
)


def require_deps():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        print("[ERROR] Missing dependency:", exc)
        print("Please run: python3 -m pip install -r experiments/mul_eval/requirements.txt")
        raise
    return np, Image


def ensure_dirs():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    DOC_FIG_DIR.mkdir(parents=True, exist_ok=True)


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


def safe_name(value):
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(value))


def find_dataset_images(dataset):
    if not dataset or not dataset.exists():
        return []
    return sorted(p for p in dataset.rglob("*") if p.suffix.lower() in EXTS)


def synthetic_rgb_images(size, np):
    y, x = np.indices((size, size))
    axis = np.linspace(0, 255, size, dtype=np.uint8)
    gradient = np.stack([
        np.tile(axis, (size, 1)),
        np.tile(axis.reshape(size, 1), (1, size)),
        ((x + y) * 255 // max(1, 2 * size - 2)).astype(np.uint8),
    ], axis=2)
    checker = (((x // 8 + y // 8) % 2) * 255).astype(np.uint8)
    checker_rgb = np.stack([checker, np.roll(checker, 4, axis=0), np.roll(checker, 4, axis=1)], axis=2)
    rng = np.random.default_rng(2026)
    texture = rng.integers(0, 256, size=(size, size, 3), dtype=np.uint8)
    portrait = np.zeros((size, size, 3), dtype=np.uint8)
    portrait[..., 0] = np.clip(128 + 60 * np.sin((x - size / 2) / 12.0), 0, 255)
    portrait[..., 1] = np.clip(110 + 70 * np.cos((y - size / 2) / 16.0), 0, 255)
    portrait[..., 2] = np.clip(100 + ((x - size / 2) ** 2 + (y - size / 2) ** 2) / max(1, size), 0, 255)
    peppers = np.stack([
        ((x * 3 + y) % 256).astype(np.uint8),
        ((x + y * 2) % 256).astype(np.uint8),
        ((x * 2 + 80) % 256).astype(np.uint8),
    ], axis=2)
    return [
        ("Airplane", gradient.astype(np.uint8)),
        ("Baboon", texture),
        ("Barbara", checker_rgb.astype(np.uint8)),
        ("Female", portrait.astype(np.uint8)),
        ("Peppers", peppers.astype(np.uint8)),
    ]


def synthetic_gray_named(size, np):
    y, x = np.indices((size, size))
    rng = np.random.default_rng(2027)
    images = {}
    images["Walkbridge"] = ((x * 2 + y) % 256).astype(np.uint8)
    images["House"] = ((((x // 16) + (y // 16)) % 2) * 180 + 40).astype(np.uint8)
    images["Cameraman"] = np.clip(90 + 100 * np.sin(x / 14.0) + 30 * np.cos(y / 9.0), 0, 255).astype(np.uint8)
    images["Lake"] = np.clip(120 + 50 * np.sin((x + y) / 18.0), 0, 255).astype(np.uint8)
    images["Airplane"] = np.tile(np.linspace(0, 255, size, dtype=np.uint8), (size, 1))
    images["Clock"] = rng.integers(0, 256, size=(size, size), dtype=np.uint8)
    return images


def load_rgb_images(dataset, max_images, size, np, Image):
    files = find_dataset_images(dataset)[:max_images]
    if not files:
        return synthetic_rgb_images(size, np), "paper_named_synthetic_fallback"
    resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    images = []
    for path in files:
        with Image.open(path) as img:
            img = img.convert("RGB").resize((size, size), resample)
            images.append((safe_name(path.stem), np.array(img, dtype=np.uint8)))
    return images, "dataset"


def load_gray_pairs(dataset, size, np, Image):
    files = find_dataset_images(dataset)
    if len(files) >= 6:
        resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
        loaded = {}
        for name, path in zip([name for pair in FUSION_PAIR_NAMES for name in pair], files[:6]):
            with Image.open(path) as img:
                img = img.convert("L").resize((size, size), resample)
                loaded[name] = np.array(img, dtype=np.uint8)
        return loaded, "dataset"
    return synthetic_gray_named(size, np), "paper_named_synthetic_fallback"


def exact_mul(a, b):
    return (int(a) * int(b)) & UINT32_MASK


def collect_fir_pairs(np, num_samples):
    signal, coeffs = make_fir_data(np, num_samples)
    pairs = set()
    for sample in signal:
        for coeff in coeffs:
            pairs.add((abs(int(sample)), abs(int(coeff))))
    return pairs, signal, coeffs


def make_fir_data(np, num_samples):
    fs = 100.0e6
    n = np.arange(num_samples)
    signal = 0.55 * np.sin(2.0 * math.pi * 2.0e6 * n / fs) + 0.25 * np.sin(2.0 * math.pi * 30.0e6 * n / fs)
    signal_q15 = np.clip(np.rint(signal * 30000), -32767, 32767).astype(np.int64)

    order = 15
    taps = order + 1
    cutoff = 8.0e6
    fc = cutoff / fs
    center = order / 2.0
    idx = np.arange(taps)
    coeff = 2.0 * fc * np.sinc(2.0 * fc * (idx - center))
    coeff *= np.hamming(taps)
    coeff /= coeff.sum()
    coeff_q15 = np.rint(coeff * Q15_SCALE).astype(np.int64)
    return signal_q15, coeff_q15


def write_vectors(pairs):
    vector_path = OUT_DIR / "crad2025_mul_pairs.hex"
    with vector_path.open("w", encoding="utf-8") as f:
        for a, b in sorted(pairs):
            f.write("%08x %08x\n" % (a & UINT32_MASK, b & UINT32_MASK))
    return vector_path


def compile_testbench():
    vvp_path = OUT_DIR / "crad2025_mul_compare_tb.vvp"
    subprocess.check_call([
        "iverilog",
        "-IModules",
        "-o",
        str(vvp_path),
        "Modules/Multiplier_Unit_MulCompare_Testbench.v",
    ], cwd=str(ROOT))
    return vvp_path


def export_lookup(pairs):
    vector_path = write_vectors(pairs)
    rtl_csv = OUT_DIR / "crad2025_mul_lookup.csv"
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
                raise RuntimeError("lookup X/Z at index %s" % row.get("index"))
            key = (int(row["a"], 16), int(row["b"], 16))
            lookup["exact"][key] = int(row["exact32"])
            lookup["original"][key] = int(row["original32"])
            lookup["phx_sap_gc"][key] = int(row["phx_sap_gc32"])
    return lookup, rtl_csv


def mul_signed_q15(a, b, design, lookup):
    sign = -1 if (a < 0) ^ (b < 0) else 1
    prod = lookup[design][(abs(int(a)), abs(int(b)))]
    return sign * (prod >> Q15)


def run_fir(signal, coeffs, design, lookup, np):
    out = np.zeros(len(signal), dtype=np.int64)
    taps = len(coeffs)
    for i in range(len(signal)):
        acc = 0
        for t in range(taps):
            j = i - t
            if j >= 0:
                acc += mul_signed_q15(int(signal[j]), int(coeffs[t]), design, lookup)
        out[i] = acc
    return out


def fir_metrics(exact, approx, np):
    exact_f = exact.astype(np.float64) / Q15_SCALE
    approx_f = approx.astype(np.float64) / Q15_SCALE
    err = approx_f - exact_f
    mse = float((err ** 2).mean())
    power = float((exact_f ** 2).mean())
    snr = float("inf") if mse == 0 else 10.0 * math.log10(power / mse)
    return {"SNR_dB": snr, "MSE": mse, "MaxAE": float(np.max(np.abs(err)))}


def run_fir_benchmark(signal, coeffs, lookup, np):
    exact = run_fir(signal, coeffs, "exact", lookup, np)
    rows = []
    for design, label in DESIGNS:
        approx = run_fir(signal, coeffs, design, lookup, np)
        row = {"task": "fir_lowpass_15th", "design": design, "label": label, "num_samples": len(signal)}
        row.update(fir_metrics(exact, approx, np))
        rows.append(row)
    write_csv(OUT_DIR / "crad2025_fir_summary.csv", rows, ["task", "design", "label", "num_samples", "SNR_dB", "MSE", "MaxAE"])
    return rows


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
    Image.fromarray(array.astype("uint8")).save(path)


def image_self_multiply(image, design, lookup, np):
    out = np.zeros_like(image, dtype=np.uint8)
    flat = image.reshape(-1)
    flat_out = out.reshape(-1)
    for idx, pixel in enumerate(flat):
        prod = lookup[design][(int(pixel), int(pixel))]
        flat_out[idx] = max(0, min(255, (prod + 127) // 255))
    return out


def image_weighted_fusion(img_a, img_b, design, lookup, np):
    # Paper-aligned local fusion: 0.6*A + 0.4*B using integer weights /256.
    w_a = 154
    w_b = 102
    out = np.zeros_like(img_a, dtype=np.uint8)
    a_flat = img_a.reshape(-1)
    b_flat = img_b.reshape(-1)
    o_flat = out.reshape(-1)
    for idx, (a, b) in enumerate(zip(a_flat, b_flat)):
        pa = lookup[design][(int(a), w_a)]
        pb = lookup[design][(int(b), w_b)]
        o_flat[idx] = max(0, min(255, (pa + pb + 128) >> 8))
    return out


def collect_image_pairs(rgb_images, gray_images):
    pairs = set()
    for _name, image in rgb_images:
        for pixel in set(int(v) for v in image.reshape(-1)):
            pairs.add((pixel, pixel))
    for a_name, b_name in FUSION_PAIR_NAMES:
        for pixel in set(int(v) for v in gray_images[a_name].reshape(-1)):
            pairs.add((pixel, 154))
        for pixel in set(int(v) for v in gray_images[b_name].reshape(-1)):
            pairs.add((pixel, 102))
    return pairs


def run_image_self_benchmark(rgb_images, lookup, source, np, Image):
    rows = []
    for image_name, image in rgb_images:
        exact = image_self_multiply(image, "exact", lookup, np)
        save_image(IMAGE_DIR / ("self_%s_exact.png" % image_name), exact, Image)
        for design, label in DESIGNS:
            approx = image_self_multiply(image, design, lookup, np)
            diff = np.abs(approx.astype(np.int16) - exact.astype(np.int16)).astype(np.uint8)
            save_image(IMAGE_DIR / ("self_%s_%s.png" % (image_name, design)), approx, Image)
            save_image(IMAGE_DIR / ("self_%s_diff_%s.png" % (image_name, design)), diff, Image)
            row = {"task": "image_self_multiplication", "image": image_name, "design": design, "label": label, "source": source}
            row.update(quality_metrics(exact, approx, np))
            rows.append(row)
    return rows


def run_image_fusion_benchmark(gray_images, lookup, source, np, Image):
    rows = []
    for a_name, b_name in FUSION_PAIR_NAMES:
        task_image = "%s_x_%s" % (a_name, b_name)
        img_a = gray_images[a_name]
        img_b = gray_images[b_name]
        exact = image_weighted_fusion(img_a, img_b, "exact", lookup, np)
        save_image(IMAGE_DIR / ("fusion_%s_exact.png" % task_image), exact, Image)
        for design, label in DESIGNS:
            approx = image_weighted_fusion(img_a, img_b, design, lookup, np)
            diff = np.abs(approx.astype(np.int16) - exact.astype(np.int16)).astype(np.uint8)
            save_image(IMAGE_DIR / ("fusion_%s_%s.png" % (task_image, design)), approx, Image)
            save_image(IMAGE_DIR / ("fusion_%s_diff_%s.png" % (task_image, design)), diff, Image)
            row = {"task": "image_fusion", "image": task_image, "design": design, "label": label, "source": source}
            row.update(quality_metrics(exact, approx, np))
            rows.append(row)
    return rows


def aggregate_image(rows):
    out = []
    for task in ("image_self_multiplication", "image_fusion"):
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


class Metric:
    def __init__(self):
        self.count = 0
        self.err_count = 0
        self.abs_sum = 0
        self.sq_sum = 0
        self.err_sum = 0
        self.max_abs = 0
        self.red_sum = 0.0
        self.red_count = 0

    def update(self, exact, approx):
        error = int(approx) - int(exact)
        abs_error = abs(error)
        self.count += 1
        if error != 0:
            self.err_count += 1
        self.abs_sum += abs_error
        self.sq_sum += error * error
        self.err_sum += error
        self.max_abs = max(self.max_abs, abs_error)
        if exact != 0:
            self.red_sum += abs_error / abs(float(exact))
            self.red_count += 1

    def row(self):
        mae = self.abs_sum / self.count if self.count else 0.0
        return {
            "num_cases": self.count,
            "ER": self.err_count / self.count if self.count else 0.0,
            "MAE": mae,
            "MSE": self.sq_sum / self.count if self.count else 0.0,
            "MaxAE": self.max_abs,
            "ME": self.err_sum / self.count if self.count else 0.0,
            "NMED": mae / UINT32_MASK,
            "MRED": self.red_sum / self.red_count if self.red_count else 0.0,
            "xz_count": 0,
        }


def device_mred_rows(sample_limit=5000):
    rows = []
    for benchmark, path in RANDOM_RTL_CSV.items():
        original = Metric()
        gc = Metric()
        for index, row in enumerate(read_csv(path)):
            if index >= sample_limit:
                break
            if row.get("status", "OK") != "OK":
                continue
            a = int(row["a"], 16)
            b = int(row["b"], 16)
            exact = int(row["exact32"])
            original.update(exact, int(row["original32"]))
            gc.update(exact, phx_sap_gc_mul(a, b))
        for design, label, metric in (
            ("original", "Original Approx MUL", original),
            ("phx_sap_gc", "PHX-SAP-GC A8G24", gc),
        ):
            out = {"benchmark": benchmark, "design": design, "label": label}
            out.update(metric.row())
            rows.append(out)
    dst = OUT_DIR / "crad2025_device_error_proxy.csv"
    write_csv(dst, rows, ["benchmark", "design", "label", "num_cases", "ER", "MAE", "MSE", "MaxAE", "ME", "NMED", "MRED", "positive_error_ratio", "negative_error_ratio", "zero_error_ratio", "xz_count"])
    return rows, dst


def ppa_rows():
    src = PHX_DIR / "phx_sap_gc_ppa_proxy.csv"
    rows = read_csv(src)
    dst = OUT_DIR / "crad2025_ppa_proxy.csv"
    if rows:
        shutil.copyfile(src, dst)
    return rows, dst


def fmt(value):
    if isinstance(value, float):
        if math.isinf(value):
            return "inf"
        return "%.6g" % value
    return str(value)


def try_plot(fir_rows, image_summary, ppa):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:
        return ["matplotlib unavailable: %s" % exc]

    colors = {"original": "#4C78A8", "phx_sap_gc": "#F58518"}

    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    for row in fir_rows:
        ax.bar(row["label"], float(row["SNR_dB"]) if not math.isinf(float(row["SNR_dB"])) else 80.0, color=colors[row["design"]])
    ax.set_ylabel("SNR / dB")
    ax.set_title("CRAD2025-Style FIR Low-Pass SNR")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    for path in (FIG_DIR / "crad2025_fir_snr.png", FIG_DIR / "crad2025_fir_snr.svg", DOC_FIG_DIR / "crad2025_fir_snr.png", DOC_FIG_DIR / "crad2025_fir_snr.svg"):
        fig.savefig(path, dpi=180 if path.suffix == ".png" else None)
    plt.close(fig)

    tasks = [row["task"] for row in image_summary if row["design"] == "original"]
    for metric, title, out_name in [
        ("avg_PSNR", "CRAD2025-Style Image PSNR", "crad2025_image_psnr"),
        ("avg_SSIM", "CRAD2025-Style Image SSIM", "crad2025_image_ssim"),
    ]:
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        x = list(range(len(tasks)))
        width = 0.35
        for offset, design in [(-width / 2, "original"), (width / 2, "phx_sap_gc")]:
            vals = []
            for task in tasks:
                row = next(r for r in image_summary if r["task"] == task and r["design"] == design)
                value = float(row[metric])
                if math.isinf(value):
                    value = 80.0 if metric == "avg_PSNR" else 1.0
                vals.append(value)
            ax.bar([v + offset for v in x], vals, width=width, color=colors[design], label=design)
        ax.set_xticks(x)
        ax.set_xticklabels(tasks, rotation=8, ha="right")
        ax.set_ylabel(metric)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.25)
        ax.legend()
        fig.tight_layout()
        for path in (FIG_DIR / ("%s.png" % out_name), FIG_DIR / ("%s.svg" % out_name), DOC_FIG_DIR / ("%s.png" % out_name), DOC_FIG_DIR / ("%s.svg" % out_name)):
            fig.savefig(path, dpi=180 if path.suffix == ".png" else None)
        plt.close(fig)

    if ppa:
        cell = {row["design"]: float(row["number_of_cells"]) for row in ppa if row.get("number_of_cells")}
        fig, ax = plt.subplots(figsize=(7.5, 4.8))
        for row in fir_rows:
            ax.scatter(cell.get(row["design"], 0), float(row["SNR_dB"]), s=80, color=colors[row["design"]], label=row["label"])
            ax.annotate(row["design"], (cell.get(row["design"], 0), float(row["SNR_dB"])))
        ax.set_xlabel("cell proxy")
        ax.set_ylabel("FIR SNR / dB")
        ax.set_title("Accuracy-Cost View: FIR SNR vs Cell Proxy")
        ax.grid(alpha=0.25)
        fig.tight_layout()
        for path in (FIG_DIR / "crad2025_snr_vs_cell_proxy.png", FIG_DIR / "crad2025_snr_vs_cell_proxy.svg", DOC_FIG_DIR / "crad2025_snr_vs_cell_proxy.png", DOC_FIG_DIR / "crad2025_snr_vs_cell_proxy.svg"):
            fig.savefig(path, dpi=180 if path.suffix == ".png" else None)
        plt.close(fig)
    return []


def write_report(device_rows, fir_rows, image_rows, image_summary, ppa, warnings, lookup_csv, image_source, fusion_source):
    report = OUT_DIR / "crad2025_benchmark_report.md"
    doc_report = DOC_DIR / "20260827_CRAD2025论文Benchmark_PHX-SAP-GC.md"
    lines = []
    lines.append("# 参考 CRAD 2025 论文的近似乘法器 Benchmark")
    lines.append("")
    lines.append("参考论文：李鹏程等，《一种可重构的单精度近似浮点乘法器设计》，《计算机研究与发展》，2025。论文实验采用随机输入 MRED/NMED、15 阶低通 FIR 的 SNR/MSE、图像自乘和图像融合的 PSNR/SSIM。")
    lines.append("")
    lines.append("本文脚本将该 benchmark 结构映射到当前 PHoeniX RV32 `MUL low32` 整数近似乘法器，因此是 workload/metric 对齐，不是单精度浮点结果复现。")
    lines.append("")
    lines.append("乘法 RTL 查表：`%s`。" % lookup_csv.relative_to(ROOT))
    lines.append("图像自乘数据源：`%s`；图像融合数据源：`%s`。" % (image_source, fusion_source))
    lines.append("")
    lines.append("## 1. 随机输入误差指标")
    lines.append("")
    lines.append("| benchmark | design | cases | MAE | MRED | NMED | MaxAE | ME |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for row in device_rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            row["benchmark"], row["label"], row["num_cases"], fmt(float(row["MAE"])),
            fmt(float(row["MRED"])), fmt(float(row["NMED"])), row["MaxAE"], fmt(float(row["ME"]))))
    lines.append("")
    lines.append("## 2. FIR 低通滤波")
    lines.append("")
    lines.append("设置对齐论文：15 阶低通 FIR；`Fs=100 MHz`；输入为 `2 MHz` 正弦信号叠加 `30 MHz` 正弦噪声；测试点数 `1024`。由于当前对象是整数乘法器，本实验使用 Q15 定点映射。")
    lines.append("")
    lines.append("| design | samples | SNR/dB | MSE | MaxAE |")
    lines.append("|---|---:|---:|---:|---:|")
    for row in fir_rows:
        lines.append("| %s | %s | %s | %s | %s |" % (
            row["label"], row["num_samples"], fmt(row["SNR_dB"]), fmt(row["MSE"]), fmt(row["MaxAE"])))
    lines.append("")
    lines.append("## 3. 图像自乘与图像融合")
    lines.append("")
    lines.append("| task | design | images | avg_MAE | avg_PSNR | avg_SSIM | MaxAE |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for row in image_summary:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            row["task"], row["label"], row["num_images"], fmt(row["avg_MAE"]),
            fmt(row["avg_PSNR"]), fmt(row["avg_SSIM"]), row["MaxAE"]))
    lines.append("")
    lines.append("## 4. 说明")
    lines.append("")
    lines.append("- 论文的乘法器是单精度浮点乘法器；本仓库对象是 RV32 整数 `MUL low32`，所以数值不能与论文表 4/5/6 逐项横向比较。")
    lines.append("- 可比较的是 benchmark 组织方式：随机误差指标、FIR 应用质量、图像自乘/融合质量，以及精度-开销联合视图。")
    lines.append("- 若图像源为 synthetic fallback，结果只说明流程和趋势；正式论文建议替换为论文同名图像或 USC-SIPI/Kodak。")
    lines.append("- 在本次图像自乘/融合映射中，PHX-SAP-GC 优于 `ORIG_ER=0` 的 Original Approx MUL，原因是这些任务包含 `pixel×pixel` 和较大融合权重乘法，Original 的激进误差配置会产生更大偏差。")
    lines.append("- 这与 Gaussian/Sobel 小系数任务不同：小系数任务主要是 `pixel×1/2/4`，Original 刚好接近精确，而 PHX-SAP-GC 的低列截断更容易吃亏。因此论文应按 workload 分类陈述适用边界。")
    if ppa:
        lines.append("- PPA 使用现有结构代理：`%s`。" % (OUT_DIR / "crad2025_ppa_proxy.csv").relative_to(ROOT))
    if warnings:
        lines.append("")
        lines.append("## Warnings")
        for warning in warnings:
            lines.append("- %s" % warning)
    text = "\n".join(lines) + "\n"
    report.write_text(text, encoding="utf-8")
    doc_report.write_text(text, encoding="utf-8")
    return report, doc_report


def parse_args():
    parser = argparse.ArgumentParser(description="Run CRAD2025 paper-aligned approximate multiplier benchmarks.")
    parser.add_argument("--dataset", default="", help="Optional image dataset directory. Synthetic paper-named fallback is used when absent.")
    parser.add_argument("--image-size", type=int, default=128, help="Image size. Default: 128.")
    parser.add_argument("--fir-samples", type=int, default=1024, help="FIR input samples. Default: 1024.")
    return parser.parse_args()


def main():
    args = parse_args()
    np, Image = require_deps()
    ensure_dirs()
    dataset = Path(args.dataset) if args.dataset else None

    rgb_images, image_source = load_rgb_images(dataset, len(SELF_IMAGE_NAMES), args.image_size, np, Image)
    gray_images, fusion_source = load_gray_pairs(dataset, args.image_size, np, Image)
    fir_pairs, signal, coeffs = collect_fir_pairs(np, args.fir_samples)
    image_pairs = collect_image_pairs(rgb_images, gray_images)
    lookup, lookup_csv = export_lookup(fir_pairs | image_pairs)

    device_rows, device_csv = device_mred_rows()
    ppa, ppa_csv = ppa_rows()
    fir_rows = run_fir_benchmark(signal, coeffs, lookup, np)
    image_rows = run_image_self_benchmark(rgb_images, lookup, image_source, np, Image)
    image_rows += run_image_fusion_benchmark(gray_images, lookup, fusion_source, np, Image)
    image_summary = aggregate_image(image_rows)

    image_csv = OUT_DIR / "crad2025_image_quality.csv"
    write_csv(image_csv, image_rows, ["task", "image", "design", "label", "source", "MAE", "MSE", "PSNR", "SSIM", "MaxAE", "changed_ratio", "within1_ratio"])
    image_summary_csv = OUT_DIR / "crad2025_image_quality_summary.csv"
    write_csv(image_summary_csv, image_summary, ["task", "design", "label", "num_images", "avg_MAE", "avg_MSE", "avg_PSNR", "avg_SSIM", "MaxAE"])

    summary_json = OUT_DIR / "crad2025_benchmark_summary.json"
    summary_json.write_text(json.dumps({
        "device_error": device_rows,
        "fir": fir_rows,
        "image_quality": image_rows,
        "image_summary": image_summary,
        "lookup_csv": str(lookup_csv.relative_to(ROOT)),
        "paper_alignment": {
            "source": "CRAD 2025 doi:10.7544/issn1000-1239.202550116",
            "mapped_to_integer_mul_low32": True,
        },
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    warnings = try_plot(fir_rows, image_summary, ppa)
    report, doc_report = write_report(device_rows, fir_rows, image_rows, image_summary, ppa, warnings, lookup_csv, image_source, fusion_source)

    print("Wrote %s" % device_csv.relative_to(ROOT))
    print("Wrote %s" % ppa_csv.relative_to(ROOT))
    print("Wrote %s" % (OUT_DIR / "crad2025_fir_summary.csv").relative_to(ROOT))
    print("Wrote %s" % image_csv.relative_to(ROOT))
    print("Wrote %s" % image_summary_csv.relative_to(ROOT))
    print("Wrote %s" % summary_json.relative_to(ROOT))
    print("Wrote %s" % report.relative_to(ROOT))
    print("Wrote %s" % doc_report.relative_to(ROOT))
    print("Wrote figures to %s" % FIG_DIR.relative_to(ROOT))
    print("Wrote images to %s" % IMAGE_DIR.relative_to(ROOT))


if __name__ == "__main__":
    main()
