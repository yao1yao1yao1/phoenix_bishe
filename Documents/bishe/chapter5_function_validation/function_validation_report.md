# 5.2 功能验证实验报告

## 1. 实验目的

本节面向第 5 章“支持动态模式切换的近似三模冗余计算架构设计与实现”的功能验证需求，重点验证以下内容：

- CSR 控制机制是否能够正确选择精确模式、单路近似模式与 ATMR 模式；
- 各算术模块与 voter 模块在 RTL 层面的功能正确性；
- ATMR 关键决策路径与单 lane 故障屏蔽能力是否满足预期。

## 2. 测试环境

- 仓库路径：`/home/zyao/phoeniX-main`
- iverilog 版本：`Icarus Verilog version 13.0 (stable) (v13_0)`
- vvp 版本：`Icarus Verilog runtime version 13.0 (stable) (v13_0)`
- Python 版本：`Python 3.8.10`
- 操作系统信息：`Linux-5.15.0-139-generic-x86_64-with-glibc2.29`
- 运行时间：`2026-05-06 18:58:15 PDT` 到 `2026-05-06 19:04:46 PDT`，持续约 `0:06:31.120317`
- 报告生成时间：`2026-05-06 19:14:47 PDT`

## 3. CSR 配置与模式切换说明

根据 `Modules/Arithmetic_Logic_Unit.v` 的控制逻辑，ALU 与 ATMR 相关 CSR 位域可以概括为：

- `CSR[0]`：近似模式总开关。为 `0` 时强制走精确加法路径；为 `1` 时由 `CSR[2:1]` 继续选择近似电路。
- `CSR[2:1]`：加法器/执行框架选择。
  - `00`：CSA approximate adder；
  - `01`：circuit 2（默认 build 为 SETA-Base；在 `USE_SETA_AW8_T7_HALF_FILL` 宏下变为 SETA-HF；在 `USE_SETA_HF_SEARCH` 宏下变为 SETA-HF-Search）；
  - `10`：ATMR（三 lane + voter）；
  - `11`：`opt_seta_result`，本轮不作为第 5.2 节主验证对象。
- `CSR[4:3] / [6:5] / [8:7]`：ATMR lane0 / lane1 / lane2 的单 lane 选择。
- `CSR[10:9]`：ATMR reference lane 选择；`2'b11` 表示自动选择精确 lane。
- `CSR[11]`：strict compare only 开关。
- `CSR[12]`：ATMR segmented/original voter 使能。`0` 表示 full_32bit_voter / `atmr_majority_voter` 的 full-threshold 路径，`1` 表示 segmented/original 路径。
- `CSR[23:16]`：ATMR agreement threshold。
- `CSR[31:24]`：ATMR 中 CSA lane 的误差控制字段。

需要说明的是，`segmented_error_tolerant_voter` 在当前仓库中作为独立模块进行功能验证，并不是默认 ALU build 下由 `alucsr` 直接选择的执行路径，因此在本节中单独列入“独立验证模块”。

## 4. 各 testbench 运行结果

| 验证项 | testbench | 命令 | 预期结果 | 实际结果 | 状态 | notes |
| --- | --- | --- | --- | --- | --- | --- |
| SETA / CSA / accurate ALU selection | Arithmetic_Logic_Unit_SETA_Testbench.v | iverilog -IModules -o /tmp/alu_seta_tb.vvp Modules/Arithmetic_Logic_Unit_SETA_Testbench.v && vvp /tmp/alu_seta_tb.vvp | Accurate / CSA / SETA paths are selected correctly; trigger bit i=7 is observable. | PASS token 'SETA integration test passed.' found; log contains accurate_adder, approx_csa, seta_adder, seta_trigger_i7. | PASS | Covers CSR=0x0, 0x1, 0x3 on the default ALU build. |
| SETA-HF-Search direct module | SETA_AW8_T7_Half_Fill_Search_Testbench.v | iverilog -IModules -o /tmp/seta_aw8_hf_search_tb.vvp Modules/SETA_AW8_T7_Half_Fill_Search_Testbench.v && vvp /tmp/seta_aw8_hf_search_tb.vvp | Deterministic trigger cases plus randomized regression should match the search reference model. | PASS token 'SETA AW8 T7 half-fill search test passed.' found; log reports 5 deterministic cases and random_cases_passed=10000. | PASS | Standalone module validation for the AW8_T7 half-fill-search / Z6 variant. |
| ATMR integrated ALU / voter flow | Arithmetic_Logic_Unit_ATMR_Testbench.v | iverilog -IModules -o /tmp/alu_atmr_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v && vvp /tmp/alu_atmr_tb.vvp | ATMR exact-majority, segmented, strict, F-ATMR, and integration debug signals should be exercised. | PASS token 'ATMR integration test passed.' found; log contains ATMR_DEBUG lines and segmented/full-voter case prints. | PASS | Default build uses the original SETA path for circuit 2; ATMR_DEBUG prints a derived fault_flag because the default ALU build does not expose a top-level fault_flag port. |
| ATMR fault injection | Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v | iverilog -IModules -o /tmp/alu_atmr_fault_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v && vvp /tmp/alu_atmr_fault_tb.vvp | Single-lane fault masking and the double-fault limit should be observable. | PASS token 'ATMR fault injection test passed.' found; log contains 9 single-lane ATMR_FAULT_DEBUG entries and one double-fault negative control. | PASS | Includes triple-accurate TMR, mixed ATMR, F-ATMR, and double-fault negative-control cases; ATMR_FAULT_DEBUG prints a derived fault_flag from decision_type. |
| Standalone segmented_error_tolerant_voter | segmented_error_tolerant_voter_tb.v | iverilog -IModules -o /tmp/seg_voter_tb.vvp Modules/segmented_error_tolerant_voter_tb.v && vvp /tmp/seg_voter_tb.vvp | Required PASS banner plus 8 standalone cases covering segmented agree / outlier / strict cases. | PASS token 'SEGMENTED VOTER TEST PASSED' found. | PASS | Required user-visible PASS string is present in the raw log. |
| Full voter exact-lane-outlier regression | atmr_majority_voter_exact_outlier_tb.v | iverilog -IModules -o /tmp/atmr_majority_voter_exact_outlier_tb.vvp Modules/atmr_majority_voter_exact_outlier_tb.v && vvp /tmp/atmr_majority_voter_exact_outlier_tb.vvp | 8 explicit cases for exact-majority, outlier, strict, and accurate-fallback behaviors. | PASS token 'ATMR EXACT LANE OUTLIER FIX TEST PASSED' found. | PASS | Stored together with the compare regression in full_voter_outlier_tb.log. |
| Full voter compare regression | Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench.v | iverilog -IModules -o /tmp/alu_atmr_voter_compare_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench.v && vvp /tmp/alu_atmr_voter_compare_tb.vvp | 9 case rows plus UNIT_SUMMARY for the full_32bit_voter path. | PASS token 'ATMR VOTER COMPARE UNIT TEST PASSED' found; UNIT_SUMMARY reports total=9 passed=9 failed=0. | PASS | A minimal Icarus-compatibility patch was applied to the testbench function signature; DUT logic was unchanged. |
| SETA-HF direct module (supplementary) | SETA_AW8_T7_Half_Fill_Testbench.v | iverilog -IModules -o /tmp/seta_aw8_hf_tb.vvp Modules/SETA_AW8_T7_Half_Fill_Testbench.v && vvp /tmp/seta_aw8_hf_tb.vvp | Half-fill deterministic trigger cases and randomized regression should pass. | PASS token 'SETA AW8 T7 half-fill test passed.' found; log reports 10000 random cases and summary statistics. | PASS | Used as a supplementary substitute to cover the fixed AW8_T7 half-fill module. |
| ALU-level SETA-HF-Search mode (supplementary) | Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.v | iverilog -DUSE_SETA_HF_SEARCH -IModules -o /tmp/alu_seta_hf_search_tb.vvp Modules/Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.v && vvp /tmp/alu_seta_hf_search_tb.vvp | Macro-selected ALU build should route CSR 0x3 through the SETA-HF-Search variant. | PASS token 'SETA-HF-Search ALU integration test passed.' found. | PASS | Supplementary macro-selected ALU regression for the USE_SETA_HF_SEARCH build. |
| ALU-level SETA-HF mode (supplementary substitute) | Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.v | iverilog -DUSE_SETA_AW8_T7_HALF_FILL -IModules -o /tmp/alu_seta_hf_mode_tb.vvp Modules/Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.v && vvp /tmp/alu_seta_hf_mode_tb.vvp | Macro-selected ALU build should route CSR 0x3 through the fixed AW8_T7 half-fill variant. | PASS token 'SETA-HF-Search ALU integration test passed.' found under the USE_SETA_AW8_T7_HALF_FILL build. | PASS | Existing ALU integration testbench was reused under a different compile macro; the raw log still carries the original print labels. |
| ATMR + SETA-HF mixed lane sanity (supplementary substitute) | Arithmetic_Logic_Unit_ATMR_Testbench.v | iverilog -DUSE_SETA_AW8_T7_HALF_FILL -IModules -o /tmp/alu_atmr_hf_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v && vvp /tmp/alu_atmr_hf_tb.vvp | ATMR lane-mix flow should still pass when circuit 2 is compiled as AW8_T7 half-fill. | PASS token 'ATMR integration test passed.' found in alu_atmr_hf_tb.log. | PASS | Supplementary macro-selected ATMR run to back the '1 accurate + CSA + SETA-HF' coverage claim. |

## 5. 功能覆盖情况

- 1. CSR 模式切换：PASS。`CSR[0]` 与 `CSR[2:1]` 已分别覆盖精确、CSA、SETA、宏选择的 SETA-HF、宏选择的 SETA-HF-Search、ATMR、full voter、segmented/original voter 路径；`segmented_error_tolerant_voter` 作为独立模块单独验证。
- 2. accurate / CSA / SETA / SETA-HF 运算单元选择：PASS。默认 ALU、`USE_SETA_HF_SEARCH` 宏、`USE_SETA_AW8_T7_HALF_FILL` 宏以及两个独立模块 testbench 的结果一致支持该结论。
- 3. ATMR 三 lane 数据通路：PASS。默认 build 和 `USE_SETA_AW8_T7_HALF_FILL` build 均完成三 lane 集成运行。
- 4. full_32bit_voter / atmr_majority_voter：PASS。exact-outlier regression 与 compare regression 均通过。
- 5. segmented_error_tolerant_voter：PASS。独立 testbench 输出包含 `vote/fault_flag/exact_lane_outlier`，且打印了必需的 `SEGMENTED VOTER TEST PASSED`。
- 6. exact majority：PASS。full voter compare 和 exact-outlier regression 均覆盖。
- 7. strict fallback：PASS。默认 ATMR 集成、segmented voter 集成和 full voter compare 均覆盖。
- 8. reference fallback：PASS。默认 ATMR 集成与 full voter compare case2 覆盖。
- 9. median fallback：PASS。full voter compare case3/case4/case5/case8/case9、segmented voter 与 standalone segmented ET voter 均覆盖。
- 10. exact_lane_outlier：PASS。full voter、segmented voter、standalone segmented ET voter 均观察到 outlier=1 的场景。
- 11. 单 lane 故障屏蔽：PASS。TMR、混合 ATMR、F-ATMR 三类故障注入均验证单 lane fault masking；双故障负对照按预期失效。

## 6. 失败或跳过项说明

本轮最终统计中无剩余 FAIL 或 SKIP 项。需要单独说明的是，`Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench.v` 初始存在 Icarus 13.0 不接受的零参数 function，因此仅对 testbench 做了兼容性修正（增加 dummy 输入端口），未改动任何 DUT/RTL 功能逻辑。

## 7. 可视化结果说明

本轮生成的 4 张图表如下：

1. `function_validation_pass_fail_bar.png`：按测试组统计 PASS / FAIL / SKIP 数量，本轮所有正式统计项均为 PASS。
2. `csr_mode_coverage_matrix.png`：给出 CSR 配置与模式覆盖矩阵，直观展示默认 build、HF 宏 build、HF-Search 宏 build、ATMR 参数组合与独立 voter 模块之间的覆盖关系。
3. `module_validation_status.png`：汇总 accurate adder、CSA、SETA-Base、SETA-HF、SETA-HF-Search、atmr_adder_lane、atmr_majority_voter、segmented_error_tolerant_voter 的状态。
4. `atmr_decision_path_coverage.png`：总结 exact majority、reference fallback、strict fallback、median fallback、accurate fallback、exact_lane_outlier 与 single lane fault masking 是否覆盖。

图文件路径：

- `experiments/function_validation/figures/function_validation_pass_fail_bar.png`
- `experiments/function_validation/figures/csr_mode_coverage_matrix.png`
- `experiments/function_validation/figures/module_validation_status.png`
- `experiments/function_validation/figures/atmr_decision_path_coverage.png`

## 8. 论文可用结论段

功能验证结果表明，在现有 testbench 与补充的轻量替代验证条件下，本文设计的 CSR 控制机制能够正确区分精确模式、CSA、SETA、SETA-HF、SETA-HF-Search 与 ATMR 相关执行模式；accurate adder、CSA、SETA-Base、SETA-HF、SETA-HF-Search 以及 ATMR 三 lane 数据通路均能按配置完成正确运算。对于投票决策部分，full_32bit_voter 与 segmented/original voter 路径均覆盖了精确多数、参考 lane 回退、strict 回退、中位值回退、accurate fallback 与 exact_lane_outlier 防护等关键分支；在故障注入实验中，TMR、混合 ATMR 和 F-ATMR 场景下的单 lane 故障均被正确屏蔽。因此，可以认为本文提出的动态模式切换执行框架已在 RTL 层面完成第 5.2 节所需的关键功能验证。同时，SETA-HF 的 ALU 级覆盖依赖宏选择的补充 testbench 运行，后续仍建议补充独立命名的专用 testbench，以进一步增强论文复现实验的可追溯性。

