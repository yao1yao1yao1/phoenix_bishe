# Standalone Voter Synthesis Flow

This folder contains standalone synthesis collateral for comparing three ATMR voter implementations:

1. `voter_full_32bit_standalone`: full 32-bit threshold-aware voter.
2. `voter_seg_original_standalone`: original segmented voter using `[31:8]` equality and 8-bit low diff.
3. `voter_seg_light_wrap_standalone`: low-cost high-adjacent light-wrap segmented voter.

The flow intentionally does not synthesize the whole `Arithmetic_Logic_Unit`, because that would mix unrelated ALU datapath logic into the voter comparison.

## One-Command Run

From the repository root:

```bash
bash experiments/synthesis/run_voter_synthesis.sh
```

The script creates:

1. `experiments/synthesis/results/voter_synthesis.log`
2. `experiments/synthesis/results/full_32bit_stat.txt`
3. `experiments/synthesis/results/seg_original_stat.txt`
4. `experiments/synthesis/results/seg_light_wrap_stat.txt`
5. `experiments/synthesis/results/voter_synthesis_summary.csv`
6. `experiments/synthesis/results/voter_synthesis_summary.md`

If Yosys is installed somewhere outside `PATH`, run:

```bash
YOSYS_BIN=/path/to/yosys bash experiments/synthesis/run_voter_synthesis.sh
```

## Install Yosys

Ubuntu/Debian:

```bash
sudo apt update
sudo apt install -y yosys
```

If `sudo` is unavailable, install Yosys through your system package manager, Conda, or a local source build, then set `YOSYS_BIN`.

## Current Environment

In the current shell, `yosys` was not found and non-interactive `sudo` was unavailable, so the synthesis was not executed here. The scripts are ready for a machine with Yosys.

## Result Meaning

This flow uses generic Yosys synthesis without a process-specific technology library. The result is a logic-scale area proxy, not final silicon area, timing, or power. Real power analysis still requires a library, timing constraints, and switching activity such as SAIF/VCD.
