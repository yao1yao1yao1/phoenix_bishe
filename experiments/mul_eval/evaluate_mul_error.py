#!/usr/bin/env python3
"""Device-level error benchmarks for the active SHA-MUL model."""

import argparse
import csv
import json
import math
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
SUMMARY_PATH = RESULTS_DIR / "mul_error_summary.json"
UINT32_MAX = (1 << 32) - 1


def exact_mul(a, b):
    return (a * b) & UINT32_MAX


def low_rep(l):
    return ((l >> 7) << 7) | ((1 if (l & 0x7F) >= 16 else 0) << 6)


def sha_product(a, b, rep_func):
    a &= UINT32_MAX
    b &= UINT32_MAX

    a_h = a >> 8
    a_l = a & 0xFF
    b_h = b >> 8
    b_l = b & 0xFF

    a_l_rep = rep_func(a_l)
    b_l_rep = rep_func(b_l)

    p_sha = ((a_h * b_h) << 16)
    p_sha += ((a_h * b_l_rep) << 8)
    p_sha += ((b_h * a_l_rep) << 8)
    p_sha += (a_l_rep * b_l_rep)
    return p_sha & UINT32_MAX


def threshold_sha_mul(a, b):
    return sha_product(a, b, low_rep)


def original_approx_mul(_a, _b):
    """phoeniX original approximate multiplier is RTL-only in this benchmark."""
    return None


class Metrics:
    def __init__(self):
        self.count = 0
        self.error_count = 0
        self.abs_sum = 0
        self.sq_sum = 0
        self.err_sum = 0
        self.max_abs = 0
        self.pos = 0
        self.neg = 0
        self.zero = 0

    def update(self, error):
        abs_error = abs(error)
        self.count += 1
        self.abs_sum += abs_error
        self.sq_sum += error * error
        self.err_sum += error
        if abs_error > self.max_abs:
            self.max_abs = abs_error
        if error > 0:
            self.pos += 1
            self.error_count += 1
        elif error < 0:
            self.neg += 1
            self.error_count += 1
        else:
            self.zero += 1

    def as_dict(self):
        if self.count == 0:
            return {
                "num_cases": 0,
                "ER": 0.0,
                "MAE": 0.0,
                "MSE": 0.0,
                "MaxAE": 0,
                "ME": 0.0,
                "NMED": 0.0,
                "positive_error_ratio": 0.0,
                "negative_error_ratio": 0.0,
                "zero_error_ratio": 0.0,
            }

        mae = self.abs_sum / self.count
        return {
            "num_cases": self.count,
            "ER": self.error_count / self.count,
            "MAE": mae,
            "MSE": self.sq_sum / self.count,
            "MaxAE": self.max_abs,
            "ME": self.err_sum / self.count,
            "NMED": mae / UINT32_MAX,
            "positive_error_ratio": self.pos / self.count,
            "negative_error_ratio": self.neg / self.count,
            "zero_error_ratio": self.zero / self.count,
            "original_approx_multiplier": "use_parse_mul_rtl_results_for_original",
        }


def load_summary():
    if SUMMARY_PATH.exists():
        with SUMMARY_PATH.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_summary(summary):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with SUMMARY_PATH.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True)
        f.write("\n")


def write_error_distribution_png(csv_path):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    buckets = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            abs_error = int(row.get("threshold_abs_error", row.get("abs_error", 0)))
            if abs_error == 0:
                bucket = "0"
            else:
                bucket = "2^%d" % int(math.log(abs_error, 2))
            buckets[bucket] = buckets.get(bucket, 0) + 1

    labels = list(buckets.keys())
    values = [buckets[k] for k in labels]
    out_path = RESULTS_DIR / "error_distribution.png"

    plt.figure(figsize=(9, 4))
    plt.bar(labels, values)
    plt.xlabel("absolute error bucket")
    plt.ylabel("count")
    plt.title("SHA-MUL absolute error distribution")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(out_path, dpi=150)
    plt.close()
    return out_path


def run_exhaustive8():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / "mul_error_exhaustive8.csv"
    metrics = {"threshold_sha": Metrics()}

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["benchmark", "a", "b", "exact", "threshold_sha", "threshold_error", "threshold_abs_error"])
        for a in range(256):
            for b in range(256):
                exact = exact_mul(a, b)
                threshold = threshold_sha_mul(a, b)
                threshold_error = threshold - exact
                metrics["threshold_sha"].update(threshold_error)
                writer.writerow(["exhaustive8", a, b, exact, threshold, threshold_error, abs(threshold_error)])

    summary = load_summary()
    summary["exhaustive8"] = {design: metric.as_dict() for design, metric in metrics.items()}
    save_summary(summary)
    write_error_distribution_png(csv_path)
    return csv_path


def random_pair(rng, dist):
    if dist == "uniform32":
        return rng.getrandbits(32), rng.getrandbits(32)
    if dist == "small12":
        return rng.randrange(0, 4096), rng.randrange(0, 4096)
    if dist == "image_like":
        return rng.randrange(0, 256), rng.randrange(0, 256)
    raise ValueError("unsupported dist: %s" % dist)


def run_random32(num_samples, seed, dist):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / "mul_error_random32.csv"
    dists = ["uniform32", "small12", "image_like"] if dist == "all" else [dist]
    summary = load_summary()

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["benchmark", "dist", "index", "a", "b", "exact", "threshold_sha", "threshold_error", "threshold_abs_error"])

        for dist_name in dists:
            rng = random.Random(seed + sum(ord(ch) for ch in dist_name))
            metrics = {"threshold_sha": Metrics()}
            for index in range(num_samples):
                a, b = random_pair(rng, dist_name)
                exact = exact_mul(a, b)
                threshold = threshold_sha_mul(a, b)
                threshold_error = threshold - exact
                metrics["threshold_sha"].update(threshold_error)
                writer.writerow(["random32", dist_name, index, a, b, exact, threshold, threshold_error, abs(threshold_error)])

            summary["random32_%s" % dist_name] = {design: metric.as_dict() for design, metric in metrics.items()}

    save_summary(summary)
    return csv_path


def main():
    parser = argparse.ArgumentParser(description="Evaluate SHA-MUL device-level error.")
    parser.add_argument("--mode", choices=["exhaustive8", "random32"], required=True)
    parser.add_argument("--num-samples", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--dist", choices=["uniform32", "small12", "image_like", "all"], default="all")
    args = parser.parse_args()

    if args.mode == "exhaustive8":
        path = run_exhaustive8()
    else:
        path = run_random32(args.num_samples, args.seed, args.dist)

    print("Wrote %s" % path.relative_to(ROOT))
    print("Updated %s" % SUMMARY_PATH.relative_to(ROOT))


if __name__ == "__main__":
    main()
