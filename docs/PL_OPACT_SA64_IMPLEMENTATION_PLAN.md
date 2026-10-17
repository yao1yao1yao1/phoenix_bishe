# PL-OPACT-SA64 V0.1 Implementation Plan

Target design:

```text
PL-OPACT-SA64
= Precision-Level OPACT-based Semantic-Aware 64-bit Approximate Multiplier
```

This document is the required pre-implementation analysis for adding PL-OPACT-SA64 to the current phoeniX RISC-V approximate-computing platform. No RTL implementation changes are made in this step.

## 1. Scope And Ground Rules

The requested design is not a standalone multiplier demo. It must be integrated into the existing `Multiplier_Unit` path and preserve the RV32M architectural semantics of:

```text
MUL
MULH
MULHSU
MULHU
```

The first implementation priority is:

```text
Correctness > Compatibility > Testability > Modularity > Approximation quality > Optimization
```

The initial success criterion is to establish a configurable experiment framework with exact correctness and clean evaluation hooks. Full OPACT ILP allocation, operand-aware truncation, dynamic compensation, and synthesis PPA are future work unless explicitly implemented later.

## 2. Current Multiplier Hierarchy

The active multiplier implementation is concentrated in:

```text
Modules/Multiplier_Unit.v
Modules/Multiplier_Unit_SHA_Testbench.v
Modules/Multiplier_Unit_MulCompare_Testbench.v
experiments/mul_eval/
```

Current `Multiplier_Unit` exposes:

```verilog
input  wire        clk
input  wire [6:0]  opcode
input  wire [6:0]  funct7
input  wire [2:0]  funct3
input  wire [31:0] control_status_register
input  wire [31:0] rs1
input  wire [31:0] rs2
output             multiplier_unit_busy
output reg  [31:0] multiplier_unit_output
```

Internally it creates four multiplier circuit slots:

```text
multiplier_0: Approximate_Accuracy_Controllable_Multiplier
multiplier_1: sha_mul
multiplier_2: lpq_sha_mul
multiplier_3: phx_sap_gc_mul
```

Important current source locations:

| Function | RTL location |
|---|---|
| RV32M decode and exact reference product | `Modules/Multiplier_Unit.v:132` |
| circuit select task | `Modules/Multiplier_Unit.v:173` |
| input isolation and multiplier accuracy | `Modules/Multiplier_Unit.v:306` |
| result mux | `Modules/Multiplier_Unit.v:315` |
| Original Approx MUL instantiation | `Modules/Multiplier_Unit.v:340` |
| SHA-MUL instantiation | `Modules/Multiplier_Unit.v:362` |
| LPQ-SHA-MUL instantiation | `Modules/Multiplier_Unit.v:383` |
| PHX-SAP-GC instantiation | `Modules/Multiplier_Unit.v:405` |

## 3. Current 32x32 / 16x16 / 8x8 Implementation

### 3.1 Original Approx MUL

The phoeniX native approximate multiplier is:

```text
Approximate_Accuracy_Controllable_Multiplier
```

It is a recursive block multiplier:

```text
32x32
  -> four 16x16 blocks:
       LOWxLOW, HIGHxLOW, LOWxHIGH, HIGHxHIGH
  -> each 16x16 block uses four 8x8 blocks:
       LOWxLOW, HIGHxLOW, LOWxHIGH, HIGHxHIGH
```

At the 32-bit level:

```verilog
Result =
    {32'b0, P00}
  + {16'b0, P01, 16'b0}
  + {16'b0, P10, 16'b0}
  + {P11, 32'b0};
```

The top-level 32-bit Original Approx MUL passes the external `Er` field only into the lowest 16x16 submultiplier:

```text
P00 = Operand_1[15:0]  x Operand_2[15:0]  uses Er
P01 = Operand_1[31:16] x Operand_2[15:0]  uses 7'b1111111
P10 = Operand_1[15:0]  x Operand_2[31:16] uses 7'b1111111
P11 = Operand_1[31:16] x Operand_2[31:16] uses 7'b1111111
```

At the 16-bit level the same pattern repeats: only the lowest 8x8 submultiplier receives `Er`; other subblocks receive `7'b1111111`.

The 8x8 multiplier uses:

```text
PP_Generation
ATC_8
ATC_4
iCAC
Half_Adder_Mul
Full_Adder_Mul
Error_Configurable_Full_Adder_Mul
```

This means the existing reusable primitives are mostly exact/approximate adders and approximate tree compressors, not a generic column-mask compressor framework.

### 3.2 Existing SHA-MUL / LPQ-SHA-MUL

`sha_mul` and `lpq_sha_mul` are both operand low-byte representative-value schemes:

```text
A = A_H * 2^8 + A_L
B = B_H * 2^8 + B_L
```

They compute:

```text
(A_H * B_H) << 16
+ (A_H * B_L_rep) << 8
+ (B_H * A_L_rep) << 8
+ (A_L_rep * B_L_rep)
```

They currently use behavioral `*` operators internally. They are useful for comparison and historical baselines, but not ideal as PL-OPACT-SA64 structural foundations.

### 3.3 Existing PHX-SAP-GC

The current repository also contains `phx_sap_gc_mul`. It is a previous prototype that implements:

```text
low32 column-only calculation
G_Control from control_status_register[7:3]
A_Control from control_status_register[12:8]
Round_Enable from control_status_register[13]
```

Current limitation: it is a behavior-level column-count model using loops and functions. It is good for error-model validation, but not suitable for final Yosys generic-gate area comparison because synthesis may expand it into mux-heavy logic rather than the intended compressor tree.

## 4. Current RV32M Instruction Data Paths

`Multiplier_Unit` decodes instructions using:

```verilog
case ({funct7, funct3, opcode})
```

The relevant macros are defined in `Modules/Defines.v`:

```text
OP      = 7'b0110011
MULDIV  = 7'b0000001
MUL     = 3'b000
MULH    = 3'b001
MULHSU  = 3'b010
MULHU   = 3'b011
```

### 4.1 MUL

Current behavior:

```verilog
input_1 = $signed(operand_1);
input_2 = $signed(operand_2);
exact_product_result = {32'b0, operand_1} * {32'b0, operand_2};
multiplier_unit_output = result[31:0];
select_multiplier_path(1'b1);
```

Important point: although `input_1` and `input_2` are assigned through `$signed`, the exact fallback product for low32 is unsigned zero-extended. This is acceptable for `MUL` because the low 32 bits of signed and unsigned 32x32 multiplication are identical modulo `2^32`.

`select_multiplier_path(1'b1)` allows approximate SHA/LPQ/PHX-SAP-GC paths.

### 4.2 MULH

Current behavior:

```verilog
input_1 = $signed(operand_1);
input_2 = $signed(operand_2);
exact_product_result =
    $signed({{32{operand_1[31]}}, operand_1})
  * $signed({{32{operand_2[31]}}, operand_2});
multiplier_unit_output = result >>> 32;
select_multiplier_path(1'b0);
```

`select_multiplier_path(1'b0)` prevents current SHA/LPQ/PHX-SAP-GC approximate paths from being selected. If `control_status_register[0] = 1` and a disallowed circuit is requested, the result mux is forced back to exact.

### 4.3 MULHSU

Current behavior:

```verilog
input_1 = $signed(operand_1);
input_2 = operand_2;
exact_product_result =
    $signed({{32{operand_1[31]}}, operand_1})
  * $signed({32'b0, operand_2});
multiplier_unit_output = result >>> 32;
select_multiplier_path(1'b0);
```

The exact fallback uses signed-extended `rs1` and zero-extended `rs2`.

### 4.4 MULHU

Current behavior:

```verilog
input_1 = operand_1;
input_2 = operand_2;
exact_product_result = {32'b0, operand_1} * {32'b0, operand_2};
multiplier_unit_output = result >> 32;
select_multiplier_path(1'b0);
```

The exact fallback uses unsigned multiplication.

## 5. Signedness Requirements For PL-OPACT-SA64

PL-OPACT-SA64 must not split signed operands into raw unsigned halves and recombine them unless the sign handling is mathematically proven.

For exact profile, the safest V0.1 approach is:

```text
Inside Multiplier_Unit:
  preserve the existing exact_product_result calculation for all four instructions.

Inside PL-OPACT-SA64:
  include instruction/funct3 input
  produce exact reference-compatible 64-bit output in PROFILE_EXACT
  for high-half instructions, use conservative exact/carry-guard semantics first.
```

Implementation options for later exact structural multiplication:

1. unsigned low32 decomposition for `MUL`, since low32 is sign-independent;
2. 64-bit sign-extended product reconstruction for `MULH` and `MULHSU`;
3. Baugh-Wooley signed partial products;
4. sign-magnitude preprocessing with final sign correction;
5. temporary exact fallback only for bring-up, explicitly marked as debug fallback.

The request forbids permanently making all `MULH*` instructions exact-only as the final PL-OPACT-SA64 solution. However, a temporary exact baseline step is acceptable in STEP 3/4 as long as it is documented and then replaced with carry-guard-aware approximate behavior.

## 6. Actual CSR Usage In Current RTL

Do not rely only on the header comment. The current effective usage in `Modules/Multiplier_Unit.v` is:

| CSR bits | Current effective use |
|---|---|
| `[0]` | approximate enable. `0` forces exact result via `multiplier_use_exact_result`. |
| `[2:1]` | circuit select. |
| `[9:3]` | Original Approx MUL `Er` field through `multiplier_accuracy`. |
| `[7:3]` | also used by current `phx_sap_gc_mul` as `G_Control`. This overlaps Original `Er`. |
| `[12:8]` | used by current `phx_sap_gc_mul` as `A_Control`. This overlaps bit `[9:8]` with Original `Er` if circuit 0 is selected. |
| `[13]` | used by current `phx_sap_gc_mul` as `Round_Enable`. |
| `[31:14]` | not currently used by `Multiplier_Unit` after existing PHX-SAP-GC changes. |

The CSR register file itself does not enforce subfield semantics. `Modules/Control_Status_Register_File.v` stores and returns the complete 32-bit `mulcsr_reg`. Reset value is `32'd0`.

CSR addresses in `Modules/Defines.v`:

```text
alucsr = 12'h800
mulcsr = 12'h801
divcsr = 12'h802
```

## 7. Current Circuit Select Mapping

Based on current RTL source:

| `mulcsr[0]` | `mulcsr[2:1]` | Current path |
|---:|---:|---|
| `0` | any | exact fallback result |
| `1` | `00` | `multiplier_0`: Original Approx MUL |
| `1` | `01` | `multiplier_1`: `sha_mul`, only for `MUL`; high-half falls back exact |
| `1` | `10` | `multiplier_2`: `lpq_sha_mul`, only for `MUL`; high-half falls back exact |
| `1` | `11` | `multiplier_3`: `phx_sap_gc_mul`, only for `MUL`; high-half falls back exact |

Important top-level mismatch:

```verilog
phoeniX.v currently instantiates Multiplier_Unit with:
GENERATE_CIRCUIT_1 = 0
GENERATE_CIRCUIT_2 = 1
GENERATE_CIRCUIT_3 = 0
GENERATE_CIRCUIT_4 = 0
```

So the module defaults and the full-core instantiation are not the same. The dedicated multiplier testbench enables all four slots, but the processor top currently enables only circuit 2. This must be resolved before claiming full-core PL-OPACT-SA64 availability.

## 8. Available Slot And CSR Conflict Analysis

The original request suggests using `GENERATE_CIRCUIT_3` or another free slot. In the current local tree:

```text
Circuit 2'b11 is already used by PHX-SAP-GC in Modules/Multiplier_Unit.v.
Circuit 2'b10 is occupied by LPQ-SHA-MUL when GENERATE_CIRCUIT_3=1.
Circuit 2'b01 is occupied by SHA-MUL.
Circuit 2'b00 is Original Approx MUL.
```

Therefore there is no clean unused 2-bit circuit slot in the current local RTL.

Recommended compatibility choices:

1. Keep all existing slot meanings in `Multiplier_Unit.v` for now.
2. For PL-OPACT-SA64 development, instantiate it under `2'b11` only if PHX-SAP-GC is demoted to an ablation module or moved behind a PL-OPACT submode.
3. Prefer a local PL-OPACT submode under circuit `2'b11`, for example:

```text
mulcsr[0]    = 1
mulcsr[2:1]  = 2'b11  -> advanced research multiplier slot
mulcsr[15:14]= 2'b00  -> PHX-SAP-GC legacy/default
mulcsr[15:14]= 2'b01  -> PL-OPACT-SA64
```

But this conflicts with the earlier PHX-SAP-GC use of `[13]` only, leaving `[15:14]` available. It does not disturb Original `Er=[9:3]`, SHA, or LPQ.

Alternative:

```text
Replace PHX-SAP-GC in circuit 2'b11 with PL-OPACT-SA64
```

This is simpler but would break existing PHX-SAP-GC benchmark scripts and reports. It is not recommended unless the user explicitly agrees that PHX-SAP-GC is retired.

## 9. Proposed PL-OPACT-SA64 CSR Mapping

Because current `Multiplier_Unit` already uses `[9:3]` for Original `Er`, and current PHX-SAP-GC uses `[7:3]`, `[12:8]`, `[13]`, PL-OPACT should avoid silently reinterpreting those fields when other circuits are selected.

Proposed mapping for `mulcsr[2:1] = 2'b11` advanced slot:

| Bits | Proposed PL-OPACT meaning | Notes |
|---|---|---|
| `[0]` | approximate enable | existing convention |
| `[2:1]` | circuit select = `2'b11` | advanced multiplier slot |
| `[15:14]` | advanced subdesign select | `00=PHX-SAP-GC`, `01=PL-OPACT-SA64`, others reserved |
| `[17:16]` | requested profile | `00=EXACT`, `01=SAFE`, `10=BALANCED`, `11=AGGRESSIVE` |
| `[22:18]` | approximate width | optional, default by profile if zero |
| `[27:23]` | guard width | optional, default by profile if zero |
| `[29:28]` | compensation mode | `00=COMP_NONE`, `01=COMP_FIXED`, others reserved |
| `[31:30]` | ablation mode / future | can encode semantic pruning, approx compressor, compensation toggles if not using parameters |

Recommended localparams in `Multiplier_Unit.v` or a future included definition file:

```verilog
localparam [1:0] MUL_CIRCUIT_ORIGINAL = 2'b00;
localparam [1:0] MUL_CIRCUIT_SHA      = 2'b01;
localparam [1:0] MUL_CIRCUIT_LPQ      = 2'b10;
localparam [1:0] MUL_CIRCUIT_ADVANCED = 2'b11;

localparam [1:0] MUL_ADV_PHX_SAP_GC   = 2'b00;
localparam [1:0] MUL_ADV_PL_OPACT     = 2'b01;
```

The implementation should avoid repeated magic bit indexes across files.

## 10. Proposed PL-OPACT-SA64 Architecture

Preserve the phoeniX block multiplier idea:

```text
A = AH * 2^16 + AL
B = BH * 2^16 + BL

P00 = AL * BL
P01 = AL * BH
P10 = AH * BL
P11 = AH * BH

P = P00 + (P01 << 16) + (P10 << 16) + (P11 << 32)
```

### 10.1 Instruction-Aware Semantic Pruning

For `MUL`, only `P[31:0]` is architecturally visible:

```text
MUL low32 =
    P00
  + ((P01[15:0] + P10[15:0]) << 16)
  mod 2^32
```

Therefore:

```text
P00           calculate
P01[15:0]     calculate
P10[15:0]     calculate
P01[31:16]    prune / disable
P10[31:16]    prune / disable
P11            prune / disable
```

This must be implemented structurally if possible:

1. remove unused subblocks by generate conditions;
2. operand-isolate disabled subblocks;
3. keep output values deterministic when disabled;
4. report which pruning is structural deletion and which is only gating.

### 10.2 High-Half Instructions

For:

```text
MULH
MULHU
MULHSU
```

do not apply the aggressive `MUL` pruning because carry from bit 31 into bit 32 affects the visible result. V0.1 should use:

```text
Approximate Low Region
+ Exact Carry Guard around bit31/bit32
+ Exact High Region
```

The effective profile must be instruction-aware:

```text
requested_profile
  -> Instruction Semantic Controller
  -> effective_profile
```

Recommended first policy:

| Instruction | Requested profile | Effective profile |
|---|---|---|
| `MUL` | any | requested profile |
| `MULH/MULHU/MULHSU` | `EXACT` | `EXACT` |
| `MULH/MULHU/MULHSU` | `SAFE` | `SAFE` |
| `MULH/MULHU/MULHSU` | `BALANCED` | clamp to `SAFE` |
| `MULH/MULHU/MULHSU` | `AGGRESSIVE` | clamp to `SAFE` |

This is conservative and can be relaxed only after BCER and high-half error analysis.

### 10.3 Approximate Compressor Abstraction

Create standalone primitives:

```text
Modules/pl_opact_compressor42_exact.v
Modules/pl_opact_compressor42_approx.v
```

The multiplier must select approximate vs exact compressors through an allocation mask:

```text
approx_mask[column]
```

Do not scatter approximate compressor equations across the multiplier top. This keeps V0.1 compatible with future Python/ILP OPACT allocation.

V0.1 can use fixed allocation profiles:

| Profile | Approximation policy |
|---|---|
| `PROFILE_EXACT` | all exact compressors |
| `PROFILE_SAFE` | low columns approximate, carry guard exact |
| `PROFILE_BALANCED` | larger low/middle approximate region, high exact |
| `PROFILE_AGGRESSIVE` | widest approximate region for `MUL`, still guard high-half instructions |

### 10.4 Carry Guard

Carry guard must cover bit31/bit32 boundary for high-half instructions.

Requirements:

1. no truncation through the bit31/bit32 boundary;
2. no approximate compressor in the guard region;
3. preserve carry into bit32;
4. expose verification-only carry mismatch if practical, but do not alter architectural output just for testing.

### 10.5 Error Compensation

Add a separate module:

```text
Modules/pl_opact_compensation.v
```

V0.1 modes:

```text
COMP_NONE
COMP_FIXED
```

Default constants:

```text
C_SAFE       = 0
C_BALANCED   = 0
C_AGGRESSIVE = 0
```

The design should support:

```text
P_approx_comp = P_approx + C_profile
```

Do not claim optimized compensation until a Python search script estimates:

```text
C_opt ~= -round(E[P_approx - P_exact])
```

## 11. Files To Modify

Planned RTL modifications after this plan is accepted:

| File | Planned change |
|---|---|
| `Modules/Multiplier_Unit.v` | add PL-OPACT control decode, subdesign select, optional instantiation under advanced slot, result mux integration |
| `Modules/Multiplier_Unit_SHA_Testbench.v` | extend mode checks for PL-OPACT exact and approximate profiles |
| `Modules/Multiplier_Unit_MulCompare_Testbench.v` | add PL-OPACT CSV columns for approximate metrics |
| `experiments/mul_eval/mul_power_wrappers.v` | add PL-OPACT synthesis wrapper after structural RTL exists |

Avoid modifying:

```text
Instruction_Decoder.v
Register file
Pipeline registers
Control_Status_Register_File.v
phoeniX top-level control behavior
```

The processor top `phoeniX.v` may need only a parameter enable adjustment for full-core experiments. This should be isolated and documented.

## 12. Files To Add

Recommended new files:

| File | Purpose |
|---|---|
| `Modules/pl_opact_sa64.v` | top PL-OPACT-SA64 multiplier |
| `Modules/pl_opact_16x16.v` | reusable 16x16 block or exact/approx block wrapper |
| `Modules/pl_opact_compressor42_exact.v` | exact 4:2 compressor primitive |
| `Modules/pl_opact_compressor42_approx.v` | approximate 4:2 compressor primitive |
| `Modules/pl_opact_compensation.v` | compensation module |
| `Modules/Multiplier_Unit_PL_OPACT_Testbench.v` | four-instruction exact and approximate RTL testbench |
| `scripts/pl_opact_eval.py` | CSV metric calculator |
| `scripts/pl_opact_generate_vectors.py` | deterministic corner/random vector generator if needed |
| `results/pl_opact_summary.csv` | generated summary output |
| `docs/PL_OPACT_SA64_IMPLEMENTATION_REPORT.md` | final implementation report after tests |

If this repository prefers experiment-local scripts, `scripts/pl_opact_eval.py` can be placed under:

```text
experiments/mul_eval/pl_opact_eval.py
```

but the request explicitly names `scripts/pl_opact_eval.py`, so that path should be used unless the user chooses otherwise.

## 13. Test Plan

### 13.1 Exact Mode Correctness

Required instructions:

```text
MUL
MULH
MULHSU
MULHU
```

Exact profile must be bit-exact against Verilog/reference multiplication.

Corner vectors:

```text
0
1
-1 / 0xffffffff
INT_MAX / 0x7fffffff
INT_MIN / 0x80000000
power of two
alternating bits 0x55555555 / 0xaaaaaaaa
```

Random tests:

```text
10000 vectors per instruction minimum
100000 if runtime is acceptable
```

Required exact result:

```text
error_count = 0
xz_count = 0
```

### 13.2 Approximate Mode Metrics

Profiles:

```text
SAFE
BALANCED
AGGRESSIVE
```

Metrics per instruction, not merged:

```text
ER
MAE
MED
NMED
MRED
WCE
Mean Error / Bias
```

### 13.3 Boundary Carry Error Rate

For high-half instructions:

```text
MULH
MULHSU
MULHU
```

Compute:

```text
BCER = count(approx_carry32 != exact_carry32) / total
```

If internal carry32 is not architecturally exposed, compute it in the testbench/reference model or expose a verification-only signal guarded by simulation-only code. Do not change final architectural output for testing.

### 13.4 Ablation Modes

RTL or parameters must support:

```text
Exact
A only: semantic pruning only
B only: approximate compressor only
A+B
A+B+Compensation
```

Recommended parameters:

```verilog
parameter ENABLE_SEMANTIC_PRUNING = 1
parameter ENABLE_APPROX_COMPRESSOR = 1
parameter ENABLE_COMPENSATION = 1
parameter ENABLE_CARRY_GUARD = 1
```

## 14. Python Evaluation Plan

Create:

```text
scripts/pl_opact_eval.py
```

Input CSV schema:

```text
instruction,
operand_a,
operand_b,
exact_result,
approx_result,
profile,
exact_carry32,
approx_carry32
```

Required outputs:

```text
results/pl_opact_summary.csv
```

Grouped by:

```text
MUL
MULH
MULHSU
MULHU
profile
ablation mode
```

Required metrics:

```text
ER
MAE
MED
NMED
MRED
WCE
Mean Error
Bias
BCER if carry fields exist
```

## 15. Reusable Components

Potentially reusable:

| Existing module/script | Reuse |
|---|---|
| `Multiplier_Unit` circuit-slot machinery | integration and result mux pattern |
| `Full_Adder_Mul` / `Half_Adder_Mul` | exact compressor/CPA building blocks |
| `Error_Configurable_Full_Adder_Mul` | reference for approximate primitive style |
| `ATC_8`, `ATC_4`, `iCAC` | reference approximate compression concepts |
| `Multiplier_Unit_SHA_Testbench` | instruction fallback test structure |
| `Multiplier_Unit_MulCompare_Testbench` | CSV export pattern |
| `experiments/mul_eval/parse_mul_rtl_results.py` | metric aggregation style |
| `experiments/mul_eval/evaluate_phx_sap_gc_perf_power.py` | PHX-SAP-GC comparison and plotting patterns |

Not directly reusable as final PL-OPACT core:

```text
sha_mul
lpq_sha_mul
phx_sap_gc_mul behavior-level column loops
```

These are useful baselines and models, but PL-OPACT-SA64 should use explicit structural compressor modules.

## 16. Potential Risks

1. **Circuit slot conflict**: current local RTL already uses `mulcsr[2:1]=2'b11` for PHX-SAP-GC. PL-OPACT needs either a subdesign selector or explicit replacement decision.
2. **Top-level parameter mismatch**: `phoeniX.v` currently disables circuits 1, 3, and 4 in the full-core instantiation while dedicated testbenches enable them. Full-core availability must be confirmed.
3. **CSR overlap**: Original Approx MUL uses `[9:3]` as `Er`; PHX-SAP-GC uses `[7:3]`, `[12:8]`, `[13]`. PL-OPACT must avoid ambiguous reuse without circuit/subdesign gating.
4. **Signed high-half correctness**: `MULH/MULHSU` cannot be implemented by naive unsigned 16-bit block recombination.
5. **Carry32 boundary**: any high-half approximation that corrupts carry into bit32 may break high-half semantics or produce high BCER.
6. **Behavioral `*` temptation**: exact bring-up may use reference multiplication, but final synthesizable approximate core must not hide a new full `*` multiplier in the approximate datapath.
7. **Busy/enable protocol**: existing modules mostly behave combinationally with `Busy=0`, while top-level `multiplier_unit_busy` and `state_machine_enable` have unusual reset/input-latch behavior. Do not change timing before understanding full pipeline effects.
8. **Yosys area validity**: current behavior-level PHX-SAP-GC produced misleading synthesis risk. PL-OPACT must use structural RTL before claiming area/power.
9. **Ablation complexity**: supporting semantic pruning, compressor approximation, carry guard, and compensation independently can create many configurations; test matrix must stay scripted.
10. **Benchmark interpretation**: CRAD 2025 benchmark is for single-precision floating-point multipliers. Applying its FIR/image self-multiply/image-fusion suite to RV32 integer `MUL low32` is workload/metric alignment, not numerical reproduction.

## 17. Recommended Implementation Sequence

Follow the requested sequence strictly:

1. Analyze repository and write this plan.
2. Review/approve circuit slot and CSR subfield mapping.
3. Add exact PL-OPACT-SA64 baseline with profile decode.
4. Run exact tests for `MUL/MULH/MULHSU/MULHU`.
5. Implement `MUL` semantic pruning.
6. Add compressor abstraction and fixed allocation mask.
7. Add high-half carry guard and profile clamp.
8. Add compensation interface with default zero constants.
9. Run approximate random simulation.
10. Generate evaluation CSV and plots.
11. Write `docs/PL_OPACT_SA64_IMPLEMENTATION_REPORT.md`.

## 18. Immediate Recommendation Before Coding

Before implementing, decide one integration policy:

```text
Option A: use mulcsr[2:1]=2'b11 as an advanced slot and add subdesign select [15:14].
          This preserves PHX-SAP-GC and adds PL-OPACT-SA64 cleanly.

Option B: replace PHX-SAP-GC in circuit 2'b11 with PL-OPACT-SA64.
          This is simpler but breaks existing PHX-SAP-GC reports/scripts.
```

Recommended choice: **Option A**.

It maintains backward compatibility with the current PHX-SAP-GC work while allowing PL-OPACT-SA64 to become the new advanced design under the same research slot.

