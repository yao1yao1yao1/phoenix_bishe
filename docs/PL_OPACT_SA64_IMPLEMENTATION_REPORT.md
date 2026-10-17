# PL-OPACT-SA64 V0.1 Implementation Report

## 1. Implemented Scope

This V0.1 implementation adds a configurable PL-OPACT-SA64 prototype to the local phoeniX multiplier path.

The implementation focus is:

```text
functional integration
CSR-selectable profile interface
MUL low32 semantic pruning
exact-profile correctness
MULH/MULHSU/MULHU exact fallback through Multiplier_Unit
```

It is not yet the final compressor-tree netlist for area/power signoff.

## 2. CSR Mapping

The existing circuit select slot `mulcsr[2:1] = 2'b11` is kept as an advanced multiplier slot.

```text
mulcsr[0]     = 1
mulcsr[2:1]   = 2'b11
mulcsr[15:14] = 2'b00 -> PHX-SAP-GC legacy/default
mulcsr[15:14] = 2'b01 -> PL-OPACT-SA64
mulcsr[17:16] = PL-OPACT profile
```

Profile mapping:

```text
00 = EXACT
01 = SAFE
10 = BALANCED
11 = AGGRESSIVE
```

The old PHX-SAP-GC value `32'h0000_0007` is still valid because `mulcsr[15:14] = 2'b00`.

Example PL-OPACT values:

```text
PL-OPACT exact    : 32'h0000_4007
PL-OPACT balanced : 32'h0002_4007
```

Reserved advanced subdesign values such as `mulcsr[15:14] = 2'b10` fall back to exact multiplication.

## 3. RTL Files

New files:

```text
Modules/pl_opact_sa64.v
Modules/Multiplier_Unit_PL_OPACT_Testbench.v
docs/PL_OPACT_SA64_IMPLEMENTATION_REPORT.md
```

Modified files:

```text
Modules/Multiplier_Unit.v
Modules/Multiplier_Unit_SHA_Testbench.v
Modules/Multiplier_Unit_MulCompare_Testbench.v
experiments/mul_eval/mul_power_wrappers.v
```

## 4. V0.1 Datapath Behavior

`pl_opact_sa64` computes the product through bit-column partial-product counting.

For `Profile = EXACT`:

```text
all visible columns use exact partial-product counting
Low32_Mode=0 -> full 64-bit unsigned product
Low32_Mode=1 -> {32'b0, exact_low32}
```

For approximate profiles:

```text
low columns        -> truncated
middle columns     -> APP2-style approximate 4-input counting
guard/high columns -> exact counting
optional fixed compensation -> supported but disabled in current default tests
```

Default low32 policy:

```text
SAFE       : truncate columns 0..1, approximate below column 12, guard from column 16
BALANCED   : truncate columns 0..5, approximate below column 24, guard from column 24
AGGRESSIVE : truncate columns 0..9, approximate below column 28, guard from column 28
```

## 5. Verification Run

Commands run:

```text
iverilog -IModules -o /tmp/pl_opact_tb.vvp Modules/Multiplier_Unit_PL_OPACT_Testbench.v && vvp /tmp/pl_opact_tb.vvp
iverilog -IModules -o /tmp/mult_sha_tb.vvp Modules/Multiplier_Unit_SHA_Testbench.v && vvp /tmp/mult_sha_tb.vvp
iverilog -IModules -o /tmp/mul_compare_tb.vvp Modules/Multiplier_Unit_MulCompare_Testbench.v
bash -lc 'vvp /tmp/mul_compare_tb.vvp +VECTORS=<(sed -n "1,32p" experiments/mul_eval/results/vectors_random32_small12.hex) +OUT=/tmp/pl_opact_mul_compare_small12_sample.csv +ORIG_ER=0'
yosys -q -p "read_verilog -I Modules experiments/mul_eval/mul_power_wrappers.v; hierarchy -top pl_opact_sa64_balanced_power_top"
```

Observed result:

```text
PL-OPACT standalone testbench passed.
Multiplier_Unit SHA/LPQ/PHX-SAP-GC/PL-OPACT testbench passed.
CSV smoke test completed: cases=32, xz_count=0.
Yosys read_verilog + hierarchy passed for pl_opact_sa64_balanced_power_top.
```

## 6. Current Limitation

The V0.1 module is intentionally written as a column-level behavioral prototype. It is useful for correctness and benchmark plumbing, but full Yosys `proc; opt; stat` expands a very large number of process muxes and is too slow for clean generic-gate signoff.

The next RTL step should replace the column-counting functions with an explicit generate-based compressor tree:

```text
partial-product generation
column-local exact/approx compressors
carry-save reduction
final carry-propagate adder
```

Only after that replacement should generic cell count, mapped area, delay, and switching power be treated as formal PPA results.
