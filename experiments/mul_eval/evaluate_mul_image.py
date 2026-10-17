#!/usr/bin/env python3
"""Image workload benchmarks for active SHA-MUL designs."""

import argparse
import csv
import math
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
IMAGE_DIR = RESULTS_DIR / "images"
UINT32_MAX = (1 << 32) - 1


def require_image_deps():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        print("[ERROR] Missing image benchmark dependency:", exc)
        print("Please run:")
        print("  python3 -m pip install -r experiments/mul_eval/requirements.txt")
        raise
    return np, Image


def write_skipped_csv(task, reason, source="dependency_missing"):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / ("image_%s_summary.csv" % task)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        fields = ["task", "image", "design", "source", "width", "height", "MAE", "MSE", "PSNR", "SSIM", "MaxAE", "changed_ratio", "within1_ratio", "status", "notes"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerow({
            "task": task,
            "image": "dependency_check",
            "design": "original",
            "source": source,
            "width": 0,
            "height": 0,
            "MAE": "",
            "MSE": "",
            "PSNR": "",
            "SSIM": "",
            "MaxAE": "",
            "changed_ratio": "",
            "within1_ratio": "",
            "status": "SKIPPED",
            "notes": reason,
        })
        writer.writerow({
            "task": task,
            "image": "dependency_check",
            "design": "threshold_sha",
            "source": source,
            "width": 0,
            "height": 0,
            "MAE": "",
            "MSE": "",
            "PSNR": "",
            "SSIM": "",
            "MaxAE": "",
            "changed_ratio": "",
            "within1_ratio": "",
            "status": "SKIPPED",
            "notes": reason,
        })
    print("Wrote %s" % csv_path.relative_to(ROOT))
    print("Image benchmark skipped: %s" % reason)
    return csv_path


def low_rep(l):
    return ((l >> 7) << 7) | ((1 if (l & 0x7F) >= 16 else 0) << 6)


def exact_mul(a, b):
    return (int(a) * int(b)) & UINT32_MAX


def sha_mul(a, b):
    a = int(a) & UINT32_MAX
    b = int(b) & UINT32_MAX

    a_h = a >> 8
    a_l = a & 0xFF
    b_h = b >> 8
    b_l = b & 0xFF

    a_l_rep = low_rep(a_l)
    b_l_rep = low_rep(b_l)

    p_sha = ((a_h * b_h) << 16)
    p_sha += ((a_h * b_l_rep) << 8)
    p_sha += ((b_h * a_l_rep) << 8)
    p_sha += (a_l_rep * b_l_rep)
    return p_sha & UINT32_MAX


def safe_name(path_or_name):
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(path_or_name))


def find_dataset_images(dataset, max_images):
    if not dataset or not dataset.exists():
        return []
    exts = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
    files = [p for p in dataset.rglob("*") if p.suffix.lower() in exts]
    files.sort()
    return files[:max_images]


def synthetic_images(size, np):
    axis = np.linspace(0, 255, size, dtype=np.uint8)
    gradient = np.tile(axis, (size, 1))
    checker = (((np.indices((size, size)).sum(axis=0) // 8) % 2) * 255).astype(np.uint8)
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

    images = []
    if "USC-SIPI" in dataset.parts:
        source = "USC-SIPI"
    else:
        source = "dataset"
    resample_bilinear = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    for path in files:
        with Image.open(path) as img:
            img = img.convert("L").resize((size, size), resample_bilinear)
            images.append((path.stem, np.array(img, dtype=np.uint8)))
    return images, source


def pad_replicate(image, np):
    return np.pad(image, ((1, 1), (1, 1)), mode="edge")


def gaussian(image, mul_func, np):
    kernel = ((1, 2, 1), (2, 4, 2), (1, 2, 1))
    padded = pad_replicate(image, np)
    height, width = image.shape
    out = np.zeros((height, width), dtype=np.uint8)

    for y in range(height):
        for x in range(width):
            total = 0
            for ky in range(3):
                for kx in range(3):
                    total += mul_func(int(padded[y + ky, x + kx]), kernel[ky][kx])
            out[y, x] = max(0, min(255, total // 16))
    return out


def sobel(image, mul_func, np):
    gx = ((-1, 0, 1), (-2, 0, 2), (-1, 0, 1))
    gy = ((-1, -2, -1), (0, 0, 0), (1, 2, 1))
    padded = pad_replicate(image, np)
    height, width = image.shape
    out = np.zeros((height, width), dtype=np.uint8)

    for y in range(height):
        for x in range(width):
            sx = 0
            sy = 0
            for ky in range(3):
                for kx in range(3):
                    pixel = int(padded[y + ky, x + kx])
                    coeff_x = gx[ky][kx]
                    coeff_y = gy[ky][kx]
                    if coeff_x > 0:
                        sx += mul_func(pixel, coeff_x)
                    elif coeff_x < 0:
                        sx -= mul_func(pixel, -coeff_x)
                    if coeff_y > 0:
                        sy += mul_func(pixel, coeff_y)
                    elif coeff_y < 0:
                        sy -= mul_func(pixel, -coeff_y)
            mag = int(round(math.sqrt((sx * sx) + (sy * sy))))
            out[y, x] = max(0, min(255, mag))
    return out


def task_coefficients(task):
    if task == "gaussian":
        return [1, 2, 4]
    return [1, 2]


def collect_unique_pairs(images, task):
    coeffs = task_coefficients(task)
    pairs = set()
    for _name, image in images:
        for pixel in set(int(v) for v in image.flatten()):
            for coeff in coeffs:
                pairs.add((pixel, coeff))
    return sorted(pairs)


def export_rtl_lookup(task, images):
    pairs = collect_unique_pairs(images, task)
    vector_path = RESULTS_DIR / ("image_%s_mul_pairs.hex" % task)
    rtl_csv_path = RESULTS_DIR / ("image_%s_mul_pairs_rtl.csv" % task)
    vvp_path = RESULTS_DIR / ("mul_compare_%s_tb.vvp" % task)

    with vector_path.open("w", encoding="utf-8") as f:
        for a, b in pairs:
            f.write("%08x %08x\n" % (a, b))

    subprocess.check_call([
        "iverilog",
        "-IModules",
        "-o",
        str(vvp_path),
        "Modules/Multiplier_Unit_MulCompare_Testbench.v",
    ], cwd=str(ROOT))

    subprocess.check_call([
        "vvp",
        str(vvp_path),
        "+VECTORS=%s" % vector_path.relative_to(ROOT),
        "+OUT=%s" % rtl_csv_path.relative_to(ROOT),
        "+ORIG_ER=0",
    ], cwd=str(ROOT))

    original = {}
    threshold_sha = {}
    with rtl_csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("status", "OK") != "OK":
                raise RuntimeError("RTL compare reported %s for image pair index %s" % (row.get("status"), row.get("index")))
            key = (int(row["a"], 16), int(row["b"], 16))
            original[key] = int(row["original32"])
            threshold_sha[key] = int(row.get("threshold_sha32", row.get("sha32")))
    return original, threshold_sha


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
    if mse == 0:
        psnr = float("inf")
    else:
        psnr = 20.0 * math.log10(255.0 / math.sqrt(mse))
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


def run_task(task, dataset, max_images, size, allow_skip):
    try:
        np, Image = require_image_deps()
    except ImportError as exc:
        if allow_skip:
            return write_skipped_csv(task, str(exc).replace("\n", " "), "dependency_missing")
        raise
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    images, source = load_images(dataset, max_images, size, np, Image)
    csv_path = RESULTS_DIR / ("image_%s_summary.csv" % task)
    process = gaussian if task == "gaussian" else sobel
    try:
        original_lookup, threshold_lookup = export_rtl_lookup(task, images)
    except Exception as exc:
        if allow_skip:
            return write_skipped_csv(task, "RTL image multiplication lookup failed: %s" % exc, "rtl_lookup_failed")
        raise

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        fields = ["task", "image", "design", "source", "width", "height", "MAE", "MSE", "PSNR", "SSIM", "MaxAE", "changed_ratio", "within1_ratio", "status", "notes"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()

        for name, image in images:
            exact = process(image, exact_mul, np)
            original = process(image, lambda a, b: original_lookup[(int(a), int(b))], np)
            threshold_sha = process(image, lambda a, b: threshold_lookup[(int(a), int(b))], np)
            diff_original = np.abs(original.astype(np.int16) - exact.astype(np.int16)).astype(np.uint8)
            diff_threshold = np.abs(threshold_sha.astype(np.int16) - exact.astype(np.int16)).astype(np.uint8)
            image_name = safe_name(name)

            save_image(IMAGE_DIR / ("%s_%s_exact.png" % (task, image_name)), exact, Image)
            save_image(IMAGE_DIR / ("%s_%s_original.png" % (task, image_name)), original, Image)
            save_image(IMAGE_DIR / ("%s_%s_threshold_sha.png" % (task, image_name)), threshold_sha, Image)
            save_image(IMAGE_DIR / ("%s_%s_diff_original.png" % (task, image_name)), diff_original, Image)
            save_image(IMAGE_DIR / ("%s_%s_diff_threshold_sha.png" % (task, image_name)), diff_threshold, Image)

            for design, approx in (("original", original), ("threshold_sha", threshold_sha)):
                metrics = quality_metrics(exact, approx, np)
                row = {
                    "task": task,
                    "image": image_name,
                    "design": design,
                    "source": source,
                    "width": exact.shape[1],
                    "height": exact.shape[0],
                    "status": "OK",
                    "notes": "",
                }
                row.update(metrics)
                writer.writerow(row)

    maybe_write_quality_plot()
    print("Wrote %s" % csv_path.relative_to(ROOT))
    print("Image source: %s" % source)
    return csv_path


def maybe_write_quality_plot():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    rows = []
    for name in ("image_gaussian_summary.csv", "image_sobel_summary.csv"):
        path = RESULTS_DIR / name
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("status") != "OK" or not row.get("MAE"):
                    continue
                rows.append(row)
    if not rows:
        return None

    labels = ["%s:%s" % (row["task"], row["image"]) for row in rows]
    maes = [float(row["MAE"]) for row in rows]
    out_path = RESULTS_DIR / "image_quality_summary.png"
    plt.figure(figsize=(10, 4))
    plt.bar(labels, maes)
    plt.ylabel("MAE")
    plt.xticks(rotation=45, ha="right")
    plt.title("SHA-MUL image workload MAE")
    plt.tight_layout()
    plt.savefig(out_path, dpi=150)
    plt.close()
    return out_path


def main():
    parser = argparse.ArgumentParser(description="Evaluate SHA-MUL on image workloads.")
    parser.add_argument("--task", choices=["gaussian", "sobel"], required=True)
    parser.add_argument("--dataset", default="datasets/USC-SIPI")
    parser.add_argument("--max-images", type=int, default=8)
    parser.add_argument("--size", type=int, default=128)
    parser.add_argument("--allow-skip", action="store_true", help="write SKIPPED summary rows instead of failing when dependencies or RTL lookup are unavailable")
    args = parser.parse_args()

    run_task(args.task, ROOT / args.dataset, args.max_images, args.size, args.allow_skip)


if __name__ == "__main__":
    main()
