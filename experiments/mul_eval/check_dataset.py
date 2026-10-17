#!/usr/bin/env python3
"""Check whether an image dataset directory contains usable image files."""

import argparse
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def main():
    parser = argparse.ArgumentParser(description="Check image dataset availability.")
    parser.add_argument("--dataset", default="datasets/USC-SIPI")
    args = parser.parse_args()

    dataset = ROOT / args.dataset
    files = []
    if dataset.exists():
        files = sorted(p for p in dataset.rglob("*") if p.suffix.lower() in EXTS)

    if files:
        print("Dataset OK: %s (%d images)" % (dataset.relative_to(ROOT), len(files)))
        return 0

    print("Dataset MISSING/EMPTY: %s" % dataset.relative_to(ROOT))
    print("The benchmark will use synthetic_fallback images if allowed by the caller.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
