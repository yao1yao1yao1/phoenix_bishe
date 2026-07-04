#!/usr/bin/env python3
"""Parse Yosys stat output for standalone ATMR voter synthesis."""

from __future__ import annotations

import csv
import re
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = SCRIPT_DIR / "results"

COUNT_KEYS = (
    "number_of_wires",
    "number_of_wire_bits",
    "number_of_public_wires",
    "number_of_public_wire_bits",
    "number_of_memories",
    "number_of_memory_bits",
    "number_of_processes",
    "number_of_cells",
)

PREFERRED_CELL_TYPES = (
    "$_AND_",
    "$_ANDNOT_",
    "$_OR_",
    "$_ORNOT_",
    "$_XOR_",
    "$_XNOR_",
    "$_MUX_",
    "$_NOT_",
    "$_NAND_",
    "$_NOR_",
    "$add",
    "$sub",
    "$lt",
    "$le",
    "$eq",
    "$ne",
    "$mux",
    "$logic_and",
    "$logic_or",
)

STAT_SUITES = {
    "generic": {
        "outputs": (
            RESULTS_DIR / "voter_synthesis_summary.csv",
            RESULTS_DIR / "voter_synthesis_summary.md",
        ),
        "stats": {
            "full_32bit_voter": RESULTS_DIR / "full_32bit_stat.txt",
            "seg_original": RESULTS_DIR / "seg_original_stat.txt",
            "seg_high_adj_wrap_light": RESULTS_DIR / "seg_light_wrap_stat.txt",
        },
    },
    "abc_generic_gate": {
        "outputs": (
            RESULTS_DIR / "voter_synthesis_summary_abc.csv",
            RESULTS_DIR / "voter_synthesis_summary_abc.md",
        ),
        "stats": {
            "full_32bit_voter": RESULTS_DIR / "full_32bit_abc_stat.txt",
            "seg_original": RESULTS_DIR / "seg_original_abc_stat.txt",
            "seg_high_adj_wrap_light": RESULTS_DIR / "seg_light_wrap_abc_stat.txt",
        },
    },
}


def normalize_key(raw: str) -> str:
    return raw.strip().lower().replace(" ", "_")


def safe_cell_name(cell_type: str) -> str:
    return "cell_" + cell_type.replace("$", "").replace("\\", "").replace(".", "_")


def parse_stat_file(path: Path) -> tuple[dict[str, int], dict[str, int]]:
    counts: dict[str, int] = {key: 0 for key in COUNT_KEYS}
    cells: dict[str, int] = {}
    if not path.exists():
        return counts, cells

    count_re = re.compile(r"^\s*Number of ([A-Za-z ]+):\s+([0-9]+)\s*$")
    cell_re = re.compile(r"^\s+(\$?\S+)\s+([0-9]+)\s*$")
    in_cell_section = False

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        count_match = count_re.match(line)
        if count_match:
            key = normalize_key("number of " + count_match.group(1))
            if key in counts:
                counts[key] = int(count_match.group(2))
            in_cell_section = key == "number_of_cells"
            continue

        if in_cell_section:
            cell_match = cell_re.match(line)
            if cell_match:
                cell_type = cell_match.group(1)
                cells[cell_type] = cells.get(cell_type, 0) + int(cell_match.group(2))
            elif line.strip() == "" or line.lstrip().startswith("==="):
                in_cell_section = False

    return counts, cells


def collect_rows(
    stat_files: dict[str, Path],
) -> tuple[list[dict[str, int | str | float]], list[str], list[Path], list[str]]:
    parsed: list[tuple[str, dict[str, int], dict[str, int]]] = []
    all_cell_types: set[str] = set(PREFERRED_CELL_TYPES)
    missing_files: list[Path] = []

    for module_name, path in stat_files.items():
        if not path.exists():
            missing_files.append(path)
        counts, cells = parse_stat_file(path)
        parsed.append((module_name, counts, cells))
        all_cell_types.update(cells)

    sorted_cell_types = list(PREFERRED_CELL_TYPES) + sorted(all_cell_types.difference(PREFERRED_CELL_TYPES))
    full_cells = next((counts["number_of_cells"] for name, counts, _ in parsed if name == "full_32bit_voter"), 0)

    fieldnames = [
        "module",
        *COUNT_KEYS,
        *[safe_cell_name(cell_type) for cell_type in sorted_cell_types],
        "relative_cell_ratio_vs_full",
    ]

    rows: list[dict[str, int | str | float]] = []
    for module_name, counts, cells in parsed:
        row: dict[str, int | str | float] = {"module": module_name}
        row.update(counts)
        for cell_type in sorted_cell_types:
            row[safe_cell_name(cell_type)] = cells.get(cell_type, 0)
        row["relative_cell_ratio_vs_full"] = (
            counts["number_of_cells"] / full_cells if full_cells else 0.0
        )
        rows.append(row)

    return rows, fieldnames, missing_files, sorted_cell_types


def write_csv(
    output_path: Path,
    rows: list[dict[str, int | str | float]],
    fieldnames: list[str],
) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def cell_value(row: dict[str, int | str | float], cell_name: str) -> int:
    return int(row.get(cell_name, 0))


def write_markdown(
    output_path: Path,
    title: str,
    rows: list[dict[str, int | str | float]],
    missing_files: list[Path],
) -> None:
    headers = [
        "module",
        "total cells",
        "wire bits",
        "mux",
        "and/andnot",
        "or/ornot",
        "xor/xnor",
        "not",
        "add/sub",
        "compare",
        "ratio vs full",
    ]

    lines = [
        f"# {title}",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]

    for row in rows:
        and_count = cell_value(row, "cell__AND_") + cell_value(row, "cell__ANDNOT_")
        or_count = cell_value(row, "cell__OR_") + cell_value(row, "cell__ORNOT_")
        xor_count = cell_value(row, "cell__XOR_") + cell_value(row, "cell__XNOR_")
        add_sub = cell_value(row, "cell_add") + cell_value(row, "cell_sub")
        compare = (
            cell_value(row, "cell_lt")
            + cell_value(row, "cell_le")
            + cell_value(row, "cell_eq")
            + cell_value(row, "cell_ne")
        )
        ratio = float(row.get("relative_cell_ratio_vs_full", 0.0))
        values = [
            str(row["module"]),
            str(row["number_of_cells"]),
            str(row["number_of_wire_bits"]),
            str(cell_value(row, "cell__MUX_") + cell_value(row, "cell_mux")),
            str(and_count),
            str(or_count),
            str(xor_count),
            str(cell_value(row, "cell__NOT_")),
            str(add_sub),
            str(compare),
            f"{ratio:.3f}" if ratio else "n/a",
        ]
        lines.append("| " + " | ".join(values) + " |")

    if missing_files:
        lines.extend(
            [
                "",
                "## Missing Inputs",
                "",
                "The following stat files were not found, so zero placeholders may appear above:",
                "",
                *[f"- `{item}`" for item in missing_files],
            ]
        )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    for suite_name, suite in STAT_SUITES.items():
        rows, fieldnames, missing_files, _ = collect_rows(suite["stats"])
        csv_path, md_path = suite["outputs"]
        write_csv(csv_path, rows, fieldnames)
        write_markdown(md_path, f"Voter Synthesis Summary ({suite_name})", rows, missing_files)
        print(f"Wrote {csv_path}")
        print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
