#!/usr/bin/env python3
"""Generate figures for the paper-style sharpening benchmark."""

import csv
import json
import math
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results" / "paper_sharpening"
FIG_DIR = RESULTS_DIR / "figures"
IMAGE_DIR = RESULTS_DIR / "images"
DOC_DIR = ROOT / "Documents" / "bishe" / "visualizations_mul" / "paper_sharpening"

ORIGINAL_ORDER = ["6", "5", "4", "3", "2", "1", "0"]
PAPER_DEFAULT = {
    "6": 46.32,
    "5": 43.99,
    "4": 41.78,
    "3": 37.51,
    "2": 31.27,
    "1": 26.52,
    "0": 21.82,
}


def load_csv(path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def finite(values):
    return [v for v in values if not math.isinf(v)]


def to_float(value):
    if value == "inf":
        return float("inf")
    return float(value)


def aggregate(rows):
    groups = {}
    for row in rows:
        if row["design"] == "exact":
            continue
        key = (row["design"], row["error_level"], row["er_bits"])
        groups.setdefault(key, []).append(row)
    out = {}
    for key, items in groups.items():
        psnr = finite([to_float(item["PSNR"]) for item in items])
        out[key] = {
            "MSE": sum(float(item["MSE"]) for item in items) / len(items),
            "PSNR": float("inf") if not psnr else sum(psnr) / len(psnr),
            "MAE": sum(float(item["MAE"]) for item in items) / len(items),
            "MaxAE": max(float(item["MaxAE"]) for item in items),
            "SSIM": sum(float(item["SSIM"]) for item in items) / len(items),
        }
    return out


def save_fig(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    DOC_DIR.mkdir(parents=True, exist_ok=True)
    svg = FIG_DIR / ("%s.svg" % name)
    png = FIG_DIR / ("%s.png" % name)
    doc_svg = DOC_DIR / svg.name
    doc_png = DOC_DIR / png.name
    fig.savefig(svg, bbox_inches="tight")
    fig.savefig(png, dpi=150, bbox_inches="tight")
    shutil.copy2(svg, doc_svg)
    shutil.copy2(png, doc_png)
    return svg, png


def main():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg

    summary_csv = RESULTS_DIR / "paper_sharpening_summary.csv"
    summary_json = RESULTS_DIR / "paper_sharpening_summary.json"
    rows = load_csv(summary_csv)
    meta = json.loads(summary_json.read_text(encoding="utf-8")) if summary_json.exists() else {}
    agg = aggregate(rows)

    original_psnr = [agg.get(("original", level, {
        "6": "0x7E", "5": "0x7C", "4": "0x78", "3": "0x70", "2": "0x60", "1": "0x40", "0": "0x00",
    }[level]), {}).get("PSNR", 0.0) for level in ORIGINAL_ORDER]
    threshold_psnr = agg.get(("threshold_sha", "fixed_threshold_half_fill", "mulcsr=0x00000003"), {}).get("PSNR", 0.0)
    lpq_psnr = agg.get(("lpq_sha", "low_value_preserved_quantized", "mulcsr=0x00000005"), {}).get("PSNR", 0.0)

    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(ORIGINAL_ORDER, original_psnr, marker="o", label="Local Original Approx MUL")
    ax.plot(ORIGINAL_ORDER, [PAPER_DEFAULT[level] for level in ORIGINAL_ORDER], marker="x", linestyle="--", label="Paper default reference")
    ax.axhline(threshold_psnr, linestyle=":", label="Local Threshold SHA-MUL")
    ax.axhline(lpq_psnr, linestyle="-.", label="Local LPQ-SHA-MUL")
    ax.set_title("Paper-style sharpening PSNR by error level")
    ax.set_xlabel("Original Approx MUL Error Level")
    ax.set_ylabel("Average PSNR (dB)")
    ax.grid(alpha=0.25)
    ax.legend()
    save_fig(fig, "paper_sharpening_psnr_by_error_level")
    plt.close(fig)

    x_labels = ["orig L%s" % level for level in ORIGINAL_ORDER] + ["Threshold SHA", "LPQ-SHA"]
    mse = [agg.get(("original", level, {
        "6": "0x7E", "5": "0x7C", "4": "0x78", "3": "0x70", "2": "0x60", "1": "0x40", "0": "0x00",
    }[level]), {}).get("MSE", 0.0) for level in ORIGINAL_ORDER]
    mae = [agg.get(("original", level, {
        "6": "0x7E", "5": "0x7C", "4": "0x78", "3": "0x70", "2": "0x60", "1": "0x40", "0": "0x00",
    }[level]), {}).get("MAE", 0.0) for level in ORIGINAL_ORDER]
    maxae = [agg.get(("original", level, {
        "6": "0x7E", "5": "0x7C", "4": "0x78", "3": "0x70", "2": "0x60", "1": "0x40", "0": "0x00",
    }[level]), {}).get("MaxAE", 0.0) for level in ORIGINAL_ORDER]
    mse.append(agg.get(("threshold_sha", "fixed_threshold_half_fill", "mulcsr=0x00000003"), {}).get("MSE", 0.0))
    mae.append(agg.get(("threshold_sha", "fixed_threshold_half_fill", "mulcsr=0x00000003"), {}).get("MAE", 0.0))
    maxae.append(agg.get(("threshold_sha", "fixed_threshold_half_fill", "mulcsr=0x00000003"), {}).get("MaxAE", 0.0))
    mse.append(agg.get(("lpq_sha", "low_value_preserved_quantized", "mulcsr=0x00000005"), {}).get("MSE", 0.0))
    mae.append(agg.get(("lpq_sha", "low_value_preserved_quantized", "mulcsr=0x00000005"), {}).get("MAE", 0.0))
    maxae.append(agg.get(("lpq_sha", "low_value_preserved_quantized", "mulcsr=0x00000005"), {}).get("MaxAE", 0.0))

    fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True)
    for ax, values, title in zip(axes, [mse, mae, maxae], ["MSE", "MAE", "MaxAE"]):
        ax.bar(range(len(x_labels)), values)
        if max(values) > 0:
            ax.set_yscale("log")
        ax.set_ylabel(title)
        ax.grid(axis="y", alpha=0.25)
    axes[0].set_title("Paper-style sharpening error metrics")
    axes[-1].set_xticks(range(len(x_labels)))
    axes[-1].set_xticklabels(x_labels, rotation=25, ha="right")
    save_fig(fig, "paper_sharpening_error_metrics")
    plt.close(fig)

    image_names = sorted(set(row["image"] for row in rows))
    if image_names:
        name = image_names[0]
        paths = [
            ("%s_input.png" % name, "input"),
            ("%s_exact.png" % name, "exact"),
            ("%s_original_level6.png" % name, "original L6"),
            ("%s_original_level0.png" % name, "original L0"),
            ("%s_threshold_sha.png" % name, "Threshold SHA"),
            ("%s_lpq_sha.png" % name, "LPQ-SHA"),
        ]
        fig, axes = plt.subplots(2, 3, figsize=(11, 7))
        for ax, (filename, title) in zip(axes.flatten(), paths):
            path = IMAGE_DIR / filename
            ax.imshow(mpimg.imread(path), cmap="gray")
            ax.set_title(title)
            ax.axis("off")
        fig.suptitle("Paper-style sharpening output examples: %s" % name)
        save_fig(fig, "paper_sharpening_image_examples")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 5))
    paper_values = [PAPER_DEFAULT[level] for level in ORIGINAL_ORDER]
    local_values = original_psnr
    idx = range(len(ORIGINAL_ORDER))
    width = 0.36
    ax.bar([i - width / 2 for i in idx], paper_values, width, label="Paper Table V default")
    ax.bar([i + width / 2 for i in idx], local_values, width, label="Local Original Approx MUL")
    ax.axhline(threshold_psnr, linestyle=":", label="Local Threshold SHA-MUL")
    ax.axhline(lpq_psnr, linestyle="-.", label="Local LPQ-SHA-MUL")
    ax.set_xticks(list(idx))
    ax.set_xticklabels(["Level %s" % level for level in ORIGINAL_ORDER], rotation=20, ha="right")
    ax.set_ylabel("Average PSNR (dB)")
    ax.set_title("Paper reference PSNR vs local method-level reproduction")
    ax.text(0.01, -0.22, "Note: image set and exact 5x5 kernel may differ; this is method-level alignment, not exact reproduction.", transform=ax.transAxes, fontsize=9)
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    save_fig(fig, "paper_reference_psnr_compare")
    plt.close(fig)

    print("Wrote figures under %s" % FIG_DIR.relative_to(ROOT))
    print("Copied figures to %s" % DOC_DIR.relative_to(ROOT))
    if meta:
        print("Source: %s, images: %s, size: %s" % (meta.get("source"), meta.get("num_images"), meta.get("size")))


if __name__ == "__main__":
    main()
