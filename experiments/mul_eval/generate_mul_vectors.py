#!/usr/bin/env python3
"""Generate multiplication vector files for RTL-based MUL comparison."""

import argparse
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "experiments" / "mul_eval" / "results"


def write_vectors(path, pairs):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for a, b in pairs:
            f.write("%08x %08x\n" % (a & 0xFFFFFFFF, b & 0xFFFFFFFF))
            count += 1
    print("Wrote %s (%d vectors)" % (path.relative_to(ROOT), count))


def exhaustive8_pairs():
    for a in range(256):
        for b in range(256):
            yield a, b


def random_pairs(num_samples, seed, dist):
    rng = random.Random(seed + sum(ord(ch) for ch in dist))
    for _ in range(num_samples):
        if dist == "uniform32":
            yield rng.getrandbits(32), rng.getrandbits(32)
        elif dist == "small12":
            yield rng.randrange(0, 4096), rng.randrange(0, 4096)
        elif dist == "image_like":
            yield rng.randrange(0, 256), rng.randrange(0, 256)
        else:
            raise ValueError("unsupported dist: %s" % dist)


def main():
    parser = argparse.ArgumentParser(description="Generate SHA-MUL RTL comparison vectors.")
    parser.add_argument("--mode", choices=["exhaustive8", "random32"], required=True)
    parser.add_argument("--num-samples", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--dist", choices=["uniform32", "small12", "image_like", "all"], default="all")
    args = parser.parse_args()

    if args.mode == "exhaustive8":
        write_vectors(RESULTS_DIR / "vectors_exhaustive8.hex", exhaustive8_pairs())
        return

    dists = ["uniform32", "small12", "image_like"] if args.dist == "all" else [args.dist]
    for dist in dists:
        write_vectors(
            RESULTS_DIR / ("vectors_random32_%s.hex" % dist),
            random_pairs(args.num_samples, args.seed, dist),
        )


if __name__ == "__main__":
    main()
