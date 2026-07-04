# phoeniX Progress Report

## 1. Work Scope

This document summarizes the recent phoeniX local debugging and evaluation work. It is intended for progress reporting, and focuses on:

1. Fixing the issue where locally rebuilt sample programs could hang during simulation.
2. Building a repeatable regression script with per-test logs.
3. Adding a controllable exact/approximate execution-mode mechanism.
4. Evaluating whether ALU approximation is acceptable for image-processing-style workloads.


## 2. Problem Background

During local use of `make sample project=...`, the rebuilt firmware could compile successfully but the simulation would stall or never reach `--> EXECUTION FINISHED <--`.

The key observation was:

1. Bundled prebuilt simulation for some flows could run normally.
2. Locally rebuilt firmware for the same workload could become stuck.
3. The issue was therefore not only in the C sample itself, but in the local RTL/testbench simulation path.


## 3. Root Cause and Fix Summary

### 3.1 Main root cause

The most important root cause was data-bus contention in the testbench.

In the original flow, the testbench continuously drove `data_memory_interface_data`, while the DUT also drove that same `inout` bus during `STORE`. This could corrupt writeback data into `X`, which later polluted stack data, return addresses, and finally the program counter.

The fix was applied in [phoeniX_Testbench.v](/home/zyao/phoeniX-main/phoeniX_Testbench.v), so that:

1. The testbench only drives the data-memory bus during `READ`.
2. The bus is released to `Z` during `WRITE` and idle cycles.

This removed the bus fight and allowed locally rebuilt sample programs to finish correctly.

### 3.2 Stability fixes applied around the same time

To make local rebuilds more robust, several simulation-stability fixes were also applied:

1. Enabled the M-extension in the testbench simulation path for RV32IM sample/code flows.
2. Added safer reset values in pipeline transition registers.
3. Replaced multiple internal `Z` defaults with `0` defaults in modules where high-impedance values were polluting logic.
4. Fixed a load-use hazard expression precedence issue.
5. Added safer tie-offs when optional multiplier/divider hardware is not generated.

These changes were not the only root cause, but they were important to stop early `X` propagation and improve repeatability.


## 4. Validation Result

After the fixes:

1. `make sample project=factorial` completed successfully.
2. `make sample project=find_max_array` completed successfully.
3. Batch regression in both exact-mode and approximate-mode profiles completed with `Passed: 7, Failed: 0, Skipped: 1`.

Representative regression summaries:

1. Exact-mode summary: [summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
2. Approximate-mode summary: [summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)

Representative per-test log:

1. [sample_find_max_array.log](/home/zyao/phoeniX-main/test_logs/20260417_071933/sample_find_max_array.log)


## 5. Regression Script and Logging

### 5.1 Batch execution script

A batch regression script was added:

1. [run_all_tests.sh](/home/zyao/phoeniX-main/run_all_tests.sh)

Its responsibilities are:

1. Automatically discover runnable sample and user-code projects.
2. Run them with timeout protection.
3. Save one log file per test case.
4. Generate a `summary.txt` report for each run.
5. Record execution mode and CSR configuration in both the summary and each per-test log.

### 5.2 Logging behavior

The generated logs are stored under `test_logs/<timestamp>/`.

Each run directory contains:

1. Per-program logs such as `sample_bubble_sort.log`
2. A run summary `summary.txt`

The log header records:

1. Which test was executed
2. Whether the run used `exact` or `approx`
3. The startup CSR initialization values
4. The exact `make` command used

### 5.3 Note on waveform size

During debugging, `phoeniX.vcd` once grew to approximately `126G`. This is an important reporting note:

1. Waveform dumping is useful for root-cause analysis.
2. But long-running simulations with full VCD dumping can quickly consume disk space.
3. In normal regression, logs are lightweight, but VCD files must be managed carefully.


## 6. Exact and Approximate Mode Mechanism

### 6.1 Control method

The flow now supports startup-time configuration of:

1. `alucsr`
2. `mulcsr`
3. `divcsr`

The mechanism is implemented by combining:

1. [Makefile](/home/zyao/phoeniX-main/Makefile)
2. [start.s](/home/zyao/phoeniX-main/Firmware/start.s)

At program startup, the boot code writes the selected CSR values before entering user code.

### 6.2 Available profiles

The regression script currently supports:

1. `exact`
2. `approx`

Current default meanings are:

1. `exact`: `alucsr=0`, `mulcsr=0`, `divcsr=0`
2. `approx`: `alucsr=0`, `mulcsr=1`, `divcsr=1`

The current default approximate profile intentionally keeps ALU exact, because ALU approximation affects address calculation, stack adjustment, loop control, and other control-sensitive paths.

Users can still override the values explicitly with:

1. `--alucsr`
2. `--mulcsr`
3. `--divcsr`

Example:

```bash
./run_all_tests.sh --mode approx --alucsr 1
./run_all_tests.sh --alucsr 0x1 --mulcsr 1 --divcsr 1
```


## 7. Can ALU Approximation Be Used for Image Processing?

### 7.1 Short answer

Yes, ALU approximation can be considered for image-processing-style workloads, but only in tolerant scenarios and only after measurement.

It is more suitable for:

1. Blur or smoothing
2. Some low-level preprocessing
3. Workloads where small pixel-value disturbances are visually or algorithmically tolerable

It is much less suitable for:

1. Control-heavy program sections
2. Address and pointer calculations
3. Measurement-oriented image tasks
4. Pipelines where downstream sensitivity is high

### 7.2 Important practical constraint

An on-core evaluator was drafted in:

1. [image_eval_draft.c](/home/zyao/phoeniX-main/Software/User_Codes/image_approx_eval/image_eval_draft.c)

However, in RTL simulation this style of workload is too slow when `alucsr` is toggled around many fine-grained arithmetic operations. Therefore this draft was intentionally kept out of the automatic regression sweep.

To keep the evaluation practical, a host-side fast evaluator was created:

1. [evaluate_image_approx.py](/home/zyao/phoeniX-main/evaluate_image_approx.py)

Its output was saved as:

1. [image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log)


## 8. Image Approximation Evaluation Method

The host-side evaluator models the ALU approximate adder behavior and compares approximate output against exact output for a synthetic grayscale image workload.

Current evaluation setup:

1. Input image: `16x16` synthetic grayscale pattern
2. Kernel: `3x3 box blur`
3. Output pixels: `196`

Metrics used:

1. `MAE` (mean absolute error)
2. `NMAE` (normalized mean absolute error)
3. `MaxAE` (maximum absolute error)
4. `Changed pixels`
5. `Pixels within 1 LSB`

Acceptance thresholds used in this demo:

1. `MAE <= 0.900`
2. `NMAE <= 0.35%`
3. `MaxAE <= 6`
4. `Changed pixels <= 55.00%`


## 9. Image Approximation Evaluation Result

Measured results from [image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log):

### 9.1 Aggressive profile

Configuration:

1. `alucsr = 0x001`

Result:

1. `MAE = 25.831`
2. `NMAE = 10.13%`
3. `MaxAE = 91`
4. `Changed pixels = 99.48%`
5. Verdict: `REJECT`

Interpretation:

1. Error is too large.
2. Nearly all output pixels changed.
3. This profile is not acceptable for the tested blur workload.

### 9.2 Medium profile

Configuration:

1. `alucsr = 0x0f9`

Result:

1. `MAE = 20.974`
2. `NMAE = 8.22%`
3. `MaxAE = 89`
4. `Changed pixels = 80.61%`
5. Verdict: `REJECT`

Interpretation:

1. The error remains too large for visually mild preprocessing.
2. This profile is also not acceptable for the tested blur workload.

### 9.3 Conservative profile

Configuration:

1. `alucsr = 0x7f9`

Result:

1. `MAE = 0.000`
2. `NMAE = 0.00%`
3. `MaxAE = 0`
4. `Changed pixels = 0.00%`
5. Verdict: `ACCEPT`

Interpretation:

1. This conservative setting behaves equivalently to the exact reference on the tested workload.
2. It is acceptable, but the benefit is also correspondingly small.


## 10. Final Technical Conclusion

For the currently tested blur-style image-processing workload:

1. ALU approximation is possible in principle.
2. Aggressive and medium ALU approximation settings are not acceptable.
3. Only a very conservative ALU setting is acceptable in this test.

Therefore, the practical conclusion is:

1. ALU approximation should not be enabled blindly for image-processing code.
2. It should be evaluated workload by workload.
3. For phoeniX at the current stage, MUL/DIV approximation is easier to deploy safely in automated flows.
4. ALU approximation is better treated as an experimental, profile-driven optimization, especially for tolerant preprocessing kernels.


## 11. Deliverables Produced

Key deliverables relevant for reporting are:

1. Batch regression script: [run_all_tests.sh](/home/zyao/phoeniX-main/run_all_tests.sh)
2. Startup CSR injection: [start.s](/home/zyao/phoeniX-main/Firmware/start.s)
3. Build-time CSR parameter flow: [Makefile](/home/zyao/phoeniX-main/Makefile)
4. Host-side image evaluation script: [evaluate_image_approx.py](/home/zyao/phoeniX-main/evaluate_image_approx.py)
5. On-core evaluation draft: [image_eval_draft.c](/home/zyao/phoeniX-main/Software/User_Codes/image_approx_eval/image_eval_draft.c)
6. Exact-mode regression summary: [summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
7. Approximate-mode regression summary: [summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)
8. Host-side image evaluation log: [image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log)


## 12. Collaboration Convention for Future Tasks

To support later reporting work, the following convention is adopted from this point onward:

1. Code changes should include necessary comments when the logic is not self-evident.
2. Each substantial task should be accompanied by a short explanation document or report-style summary.
3. Test and evaluation results should be saved to log files whenever practical.
4. Result logs should clearly indicate execution mode and important configuration values.

This convention is intended to make future debugging, review, and presentation work easier.
