# Function Validation Tables

## Testbench Results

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

## Summary Rows

| test_group | test_name | csr_config | mode | target_module | status | notes |
| --- | --- | --- | --- | --- | --- | --- |
| CSR Mode Switch | Accurate mode | 0x00000000 | Accurate | accurate adder | PASS | Observed in alu_seta_tb.log, alu_seta_hf_search_tb.log, and alu_seta_hf_mode_tb.log. |
| CSR Mode Switch | CSA mode | 0x00000001 | CSA | CSA approximate adder | PASS | Observed in the default ALU testbench and both macro-selected ALU integration runs. |
| CSR Mode Switch | SETA mode | 0x00000003 | SETA | SETA-Base | PASS | Observed in alu_seta_tb.log with the trigger_i7 case. |
| CSR Mode Switch | SETA-HF mode | 0x00000003 + USE_SETA_AW8_T7_HALF_FILL | SETA-HF | SETA-HF | PASS | Validated with the supplementary alu_seta_hf_mode_tb.log; direct module behavior is also covered in seta_aw8_hf_tb.log. |
| CSR Mode Switch | SETA-HF-Search mode | 0x00000003 + USE_SETA_HF_SEARCH | SETA-HF-Search | SETA-HF-Search | PASS | Validated with alu_seta_hf_search_tb.log and the standalone search regression. |
| CSR Mode Switch | ATMR mode | 0x00040705 / 0x00080725 | ATMR | atmr_adder_lane + atmr_majority_voter | PASS | Observed in alu_atmr_tb.log via ATMR_DEBUG scenario=atmr_two_accurate_one_seta and atmr_one_accurate_csa_seta_threshold. |
| CSR Mode Switch | full_32bit_voter / atmr_majority_voter | ATMR with segmented_voter_enable=0 | Full voter | atmr_majority_voter | PASS | Covered by full_voter_outlier_tb.log and the full_32bit_voter_compatibility case in alu_atmr_tb.log. |
| CSR Mode Switch | segmented_voter_original | ATMR with segmented_voter_enable=1 | Segmented/original voter | atmr_majority_voter | PASS | Covered by segmented_* and light_wrap_* cases in alu_atmr_tb.log. |
| CSR Mode Switch | segmented_error_tolerant_voter standalone | N/A | Standalone voter | segmented_error_tolerant_voter | PASS | Covered by segmented_voter_tb.log; this module is not directly selected by the ALU CSR in the default build. |
| Arithmetic Unit | accurate adder | 0x00000000 | Accurate | accurate adder | PASS | Default and macro-selected ALU integration logs all show alu=0x00010000 for 0xFFFF + 1. |
| Arithmetic Unit | CSA approximate adder | 0x00000001 | CSA | CSA | PASS | Observed as approx=0x0001000e in ALU logs. |
| Arithmetic Unit | SETA-Base | 0x00000003 | SETA | SETA-Base | PASS | Default ALU log reports seta=0x0000ffff and trigger case output 0x000001ff. |
| Arithmetic Unit | SETA-HF | N/A / 0x00000003 + USE_SETA_AW8_T7_HALF_FILL | SETA-HF | SETA-HF | PASS | Covered by seta_aw8_hf_tb.log and supplementary alu_seta_hf_mode_tb.log. |
| Arithmetic Unit | SETA-HF-Search | N/A / 0x00000003 + USE_SETA_HF_SEARCH | SETA-HF-Search | SETA-HF-Search | PASS | Covered by seta_aw8_hf_search_tb.log and alu_seta_hf_search_tb.log. |
| Arithmetic Unit | atmr_adder_lane | 0x00040705 / 0x00080725 / 0x00000135 | ATMR / F-ATMR | atmr_adder_lane | PASS | Observed in ATMR_DEBUG lane0/lane1/lane2 results for default and HF macro ATMR runs. |
| Arithmetic Unit | atmr_majority_voter | N/A | Full voter | atmr_majority_voter | PASS | Covered by atmr_majority_voter_exact_outlier_tb.v and Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench.v. |
| Arithmetic Unit | segmented_error_tolerant_voter | N/A | Segmented ET standalone | segmented_error_tolerant_voter | PASS | Covered by segmented_voter_tb.log with the required PASS banner. |
| ATMR Voter | ATMR 2 accurate + 1 SETA | 0x00040705 | ATMR | atmr_majority_voter | PASS | Observed in alu_atmr_tb.log and alu_atmr_hf_tb.log via scenario=atmr_two_accurate_one_seta. |
| ATMR Voter | ATMR 1 accurate + CSA + SETA-HF | 0x00080725 + USE_SETA_AW8_T7_HALF_FILL | ATMR | atmr_majority_voter | PASS | Backed by supplementary alu_atmr_hf_tb.log plus the ALU-level half-fill mode sanity run. |
| ATMR Voter | F-ATMR | 0x00000135 | F-ATMR | atmr_majority_voter | PASS | Observed in alu_atmr_tb.log scenario=fatmr_seta_csa_seta and compare case9_fatmr_pair_close. |
| ATMR Voter | exact majority | N/A | Full / segmented voter | atmr_majority_voter | PASS | Observed in exact-outlier regression cases 1 and 7, compare cases 1 and 7, and ATMR_DEBUG exact-majority logs. |
| ATMR Voter | strict fallback | 0x00000f25 / strict=1 | Strict | atmr_majority_voter | PASS | Observed in alu_atmr_tb.log scenario=strict_reference_fallback and compare case5_strict_exact_outlier_guard. |
| ATMR Voter | reference fallback | 0x00080725 / ref_sel=3 | Reference fallback | atmr_majority_voter | PASS | Observed in ATMR_DEBUG scenario=atmr_one_accurate_csa_seta_threshold and compare case2_single_exact_supported. |
| ATMR Voter | median fallback | N/A | Median fallback | atmr_majority_voter | PASS | Observed in compare cases 3, 4, 5, 8, 9 and exact-outlier cases 3, 4, 5, 8. |
| ATMR Voter | accurate fallback | N/A | Accurate fallback | atmr_majority_voter | PASS | Observed in compare case6_three_way_unrelated and exact-outlier case6_all_far_apart_no_false_outlier. |
| ATMR Voter | exact_lane_outlier | N/A | Outlier guard | atmr_majority_voter | PASS | Observed in exact-outlier cases 3, 4, 5, 8; compare cases 3, 4, 5, 8; segmented_voter_tb case3/case4/case7/case8. |
| Fault Injection | single lane fault masking (triple accurate) | 0x00000605 | TMR baseline | atmr_majority_voter | PASS | Observed in alu_atmr_fault_tb.log scenarios triple_accurate_lane0_fault / lane1_fault / lane2_fault. |
| Fault Injection | single lane fault masking (mixed ATMR) | 0xff080725 | Mixed ATMR | atmr_majority_voter | PASS | Observed in mixed_atmr_lane0_fault / lane1_fault / lane2_fault. |
| Fault Injection | single lane fault masking (F-ATMR) | 0xff080135 | F-ATMR | atmr_majority_voter | PASS | Observed in fatmr_lane0_fault / lane1_fault / lane2_fault. |
| Segmented Voter | segmented reference agreement | N/A | Segmented voter | segmented_error_tolerant_voter | PASS | Observed in segmented_voter_tb case1/case2 and in alu_atmr_tb segmented_reference_agreement cases. |
| Segmented Voter | segmented strict fallback | N/A | Strict | segmented_error_tolerant_voter | PASS | Observed in segmented_voter_tb case5 and in alu_atmr_tb segmented_strict_reference_fallback. |
| Segmented Voter | segmented boundary tolerance | N/A | Boundary tolerance | segmented_error_tolerant_voter | PASS | Observed in segmented_voter_tb case4 plus multiple light_wrap boundary cases in alu_atmr_tb.log. |
| Segmented Voter | segmented exact-lane-outlier masking | N/A | Median fallback | segmented_error_tolerant_voter | PASS | Observed in segmented_voter_tb case3, case7, and case8. |

## CSR Mode Coverage Matrix

| CSR 配置 | Accurate | CSA | SETA | SETA-HF | SETA-HF-Search | ATMR | Full Voter | Segmented Original | F-ATMR | Standalone Seg-ET |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0x00000000 | PASS | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP |
| 0x00000001 | SKIP | PASS | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP |
| 0x00000003 (default) | SKIP | SKIP | PASS | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP |
| 0x00000003 + USE_SETA_AW8_T7_HALF_FILL | SKIP | SKIP | SKIP | PASS | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP |
| 0x00000003 + USE_SETA_HF_SEARCH | SKIP | SKIP | SKIP | SKIP | PASS | SKIP | SKIP | SKIP | SKIP | SKIP |
| 0x00040705 | SKIP | SKIP | SKIP | SKIP | SKIP | PASS | SKIP | SKIP | SKIP | SKIP |
| 0x00080725 | SKIP | SKIP | SKIP | SKIP | SKIP | PASS | PASS | SKIP | SKIP | SKIP |
| 0x00081725 | SKIP | SKIP | SKIP | SKIP | SKIP | PASS | SKIP | PASS | SKIP | SKIP |
| 0x00000F25 | SKIP | SKIP | SKIP | SKIP | SKIP | PASS | PASS | SKIP | SKIP | SKIP |
| 0x00000135 | SKIP | SKIP | SKIP | SKIP | SKIP | PASS | SKIP | SKIP | PASS | SKIP |
| N/A | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | SKIP | PASS |

## Module Status

| 模块 | 状态 |
| --- | --- |
| accurate adder | PASS |
| CSA | PASS |
| SETA-Base | PASS |
| SETA-HF | PASS |
| SETA-HF-Search | PASS |
| atmr_adder_lane | PASS |
| atmr_majority_voter | PASS |
| segmented_error_tolerant_voter | PASS |

## ATMR Decision Paths

| 路径 | 覆盖状态 | 证据 |
| --- | --- | --- |
| exact majority | PASS | full_voter_outlier_tb.log: case1/case7; alu_atmr_tb.log: atmr_two_accurate_one_seta |
| reference fallback | PASS | alu_atmr_tb.log: atmr_one_accurate_csa_seta_threshold; full_voter_outlier_tb.log: case2 |
| strict fallback | PASS | alu_atmr_tb.log: strict_reference_fallback |
| median fallback | PASS | full_voter_outlier_tb.log: case3/case4/case5/case8/case9 |
| accurate fallback | PASS | full_voter_outlier_tb.log: case6 |
| exact_lane_outlier | PASS | full_voter_outlier_tb.log: case3/case4/case5/case8; segmented_voter_tb.log: case3/case4/case7/case8 |
| single lane fault masking | PASS | alu_atmr_fault_tb.log: triple_accurate_*, mixed_atmr_*, fatmr_* |
