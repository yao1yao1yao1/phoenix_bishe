#!/usr/bin/env python3
"""Parse RTL-exported multiplier comparison CSVs and summarize errors."""

import argparse
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"
SUMMARY_JSON = RESULTS_DIR / "mul_error_compare_summary.json"
SUMMARY_CSV = RESULTS_DIR / "mul_error_compare_summary.csv"
UINT32_MAX = (1 << 32) - 1
DESIGN_ORDER = ("original", "threshold_sha")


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
        self.xz = 0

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
                "xz_count": self.xz,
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
            "xz_count": self.xz,
        }


def load_summary():
    if SUMMARY_JSON.exists():
        return json.loads(SUMMARY_JSON.read_text(encoding="utf-8"))
    return {}


def save_summary(summary):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with SUMMARY_CSV.open("w", encoding="utf-8", newline="") as f:
        fields = [
            "benchmark",
            "design",
            "num_cases",
            "ER",
            "MAE",
            "MSE",
            "MaxAE",
            "ME",
            "NMED",
            "positive_error_ratio",
            "negative_error_ratio",
            "zero_error_ratio",
            "xz_count",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for benchmark in sorted(summary):
            for design in DESIGN_ORDER:
                if design not in summary[benchmark]:
                    continue
                row = {"benchmark": benchmark, "design": design}
                row.update(summary[benchmark][design])
                writer.writerow(row)


def parse_int(value):
    value = value.strip()
    if value.lower().startswith("0x"):
        return int(value, 16)
    if any(ch in "abcdefABCDEF" for ch in value):
        return int(value, 16)
    return int(value, 10)


def parse_file(path, benchmark):
    metrics = {design: Metrics() for design in DESIGN_ORDER}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            status = row.get("status", "OK")
            if status != "OK":
                for design in DESIGN_ORDER:
                    metrics[design].xz += 1
                continue

            original_error = parse_int(row["original_error"])
            threshold_sha_error = parse_int(row.get("threshold_sha_error", row.get("sha_error", "0")))
            metrics["original"].update(original_error)
            metrics["threshold_sha"].update(threshold_sha_error)
    summary = load_summary()
    summary[benchmark] = {}
    for design in DESIGN_ORDER:
        if metrics[design].count or metrics[design].xz:
            summary[benchmark][design] = metrics[design].as_dict()
    save_summary(summary)
    print("Updated %s" % SUMMARY_JSON.relative_to(ROOT))
    print("Updated %s" % SUMMARY_CSV.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser(description="Summarize RTL multiplier comparison CSV.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--benchmark", required=True)
    args = parser.parse_args()
    parse_file(ROOT / args.input, args.benchmark)


if __name__ == "__main__":
    main()
