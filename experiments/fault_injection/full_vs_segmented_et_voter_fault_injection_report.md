# full_32bit_voter 与 segmented_error_tolerant_voter 故障注入对比报告

## 1. 实验目的

本实验用于比较 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 在多类 lane 输出级瞬态故障下的可靠性表现，重点观察单 lane 低位扰动、高位故障、边界小差异、精确 lane 离群以及双 lane 同错负对照场景下的屏蔽与误判行为。

## 2. 故障注入模型

故障注入位置位于三条 lane 输出进入 voter 之前，具体通过 compare fault testbench 对 `lane_0_result`、`lane_1_result`、`lane_2_result` 直接施加 fault vector。单故障模型覆盖低位小扰动、低位大偏差、高位翻转、低位相同但高位不同、边界小差异以及精确 lane 离群；`double_lane_same_fault` 仅作为负对照，不计入单故障 masking rate 主结论。

## 3. lane 组合

- `exact_tmr`：`lane0=accurate, lane1=accurate, lane2=accurate`。
- `hybrid_atmr`：`lane0=accurate, lane1=CSA-like approximate, lane2=SETA-like approximate`。
- `f_atmr`：`lane0/lane1/lane2` 均视为近似 lane，用于观察无精确 lane 时的多数/中值边界。

## 4. 两种 voter 定义

- `full_32bit_voter`：完整 32 位 majority / full-close / median 路径，带 exact-lane-outlier 修复后保护。
- `segmented_error_tolerant_voter`：本节只使用 `Modules/segmented_error_tolerant_voter.v` 对应的结构语义，通过 `atmr_segmented_et_voter_wrapper` 在 compare testbench 中接入 ATMR lane 配置；其判决强调 `seg_agree`、`boundary_seg_agree` 与 `exact_lane_outlier`。
- 本实验未使用 `segmented_voter_original`，也未使用 `guard_for_full`、`light_wrap`、`high_close`、`hybrid_guarded` 等旧分段增强变体。

## 5. 故障注入结果总表

| voter | lane_config | total_cases | masked_cases | failed_cases | masking_rate | high_fault_rejection_rate | false_accept_rate | false_reject_rate | exact_lane_outlier_detection_rate | double_fault_failed_cases |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | all_configs | 143 | 143 | 0 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 1.000000 | 3 |
| full_32bit_voter | exact_tmr | 55 | 55 | 0 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 0.000000 | 1 |
| full_32bit_voter | hybrid_atmr | 46 | 46 | 0 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 1.000000 | 1 |
| full_32bit_voter | f_atmr | 42 | 42 | 0 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 0.000000 | 1 |
| segmented_error_tolerant_voter | all_configs | 143 | 133 | 10 | 0.930070 | 0.977778 | 0.013986 | 0.055944 | 1.000000 | 3 |
| segmented_error_tolerant_voter | exact_tmr | 55 | 45 | 10 | 0.818182 | 0.941176 | 0.036364 | 0.145455 | 0.000000 | 1 |
| segmented_error_tolerant_voter | hybrid_atmr | 46 | 46 | 0 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 1.000000 | 1 |
| segmented_error_tolerant_voter | f_atmr | 42 | 42 | 0 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 0.000000 | 1 |

## 6. 分故障类型分析

| voter | fault_type | total_cases | masked_cases | failed_cases | masking_rate | notes |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | low_small_fault | 56 | 56 | 0 | 1.000000 |  |
| full_32bit_voter | low_large_fault | 28 | 28 | 0 | 1.000000 |  |
| full_32bit_voter | high_bit_fault | 35 | 35 | 0 | 1.000000 |  |
| full_32bit_voter | low_same_high_diff | 10 | 10 | 0 | 1.000000 |  |
| full_32bit_voter | high_same_low_large | 6 | 6 | 0 | 1.000000 |  |
| full_32bit_voter | boundary_small_diff | 4 | 4 | 0 | 1.000000 | boundary_12 counts are reported from structural boundary hits |
| full_32bit_voter | exact_lane_high_outlier | 2 | 2 | 0 | 1.000000 |  |
| full_32bit_voter | exact_lane_low_outlier | 2 | 2 | 0 | 1.000000 |  |
| full_32bit_voter | double_lane_same_fault | 3 | 0 | 3 | 0.000000 | negative control; excluded from single-fault masking-rate headline |
| segmented_error_tolerant_voter | low_small_fault | 56 | 48 | 8 | 0.857143 |  |
| segmented_error_tolerant_voter | low_large_fault | 28 | 27 | 1 | 0.964286 |  |
| segmented_error_tolerant_voter | high_bit_fault | 35 | 34 | 1 | 0.971429 |  |
| segmented_error_tolerant_voter | low_same_high_diff | 10 | 10 | 0 | 1.000000 |  |
| segmented_error_tolerant_voter | high_same_low_large | 6 | 6 | 0 | 1.000000 |  |
| segmented_error_tolerant_voter | boundary_small_diff | 4 | 4 | 0 | 1.000000 | boundary_12 counts are reported from structural boundary hits |
| segmented_error_tolerant_voter | exact_lane_high_outlier | 2 | 2 | 0 | 1.000000 |  |
| segmented_error_tolerant_voter | exact_lane_low_outlier | 2 | 2 | 0 | 1.000000 |  |
| segmented_error_tolerant_voter | double_lane_same_fault | 3 | 0 | 3 | 0.000000 | negative control; excluded from single-fault masking-rate headline |

从 `all_configs` 汇总结果看，`full_32bit_voter` 在本轮 143 个单故障 case 中实现了 `100.000000%` 的 masking rate，而 `segmented_error_tolerant_voter` 的单故障 masking rate 为 `0.930070`。差距主要集中在 `exact_tmr` 组的 `lane0` 参考路径场景：当 lane0 被注入 `low_small_fault` 时，segmented wrapper 会沿结构参考路径输出 faulted lane0，形成 8 个 `false_reject`；在 `low_large_fault` 与 `high_bit_fault` 的 lane0 参考场景中，还出现了 2 个 `false_accept`。

### 6.1 low_small_fault

- `full_32bit_voter` 的 `low_small_fault_masking_rate = 1.000000`。
- `segmented_error_tolerant_voter` 的 `low_small_fault_masking_rate = 0.857143`。
- 失败样本全部来自 `exact_tmr + lane0 fault`，说明当前 segmented wrapper 在“reference lane 同时又是故障 lane”时，会把结构接近误判成可直接接受的参考结果。

### 6.2 low_large_fault

- `full_32bit_voter` 的 `low_large_fault_rejection_rate = 1.000000`。
- `segmented_error_tolerant_voter` 的 `low_large_fault_rejection_rate = 0.964286`。
- `segmented_error_tolerant_voter` 大多数情况下能拒绝低位大偏差，但在 `exact_tmr` 的 lane0 参考路径上仍出现 1 个误接受案例。

### 6.3 high_bit_fault 与 low_same_high_diff

- `full_32bit_voter` 的 `high_fault_rejection_rate = 1.000000`。
- `segmented_error_tolerant_voter` 的 `high_fault_rejection_rate = 0.977778`。
- 对于大多数高位不一致场景，segmented 结构判据能够正确拒绝高位异常；但同样在 `exact_tmr` 的 lane0 参考路径上存在 1 个 `high_bit_fault` 被 faulted lane0 拉偏的案例，因此不能将其简单描述为“总是优于 full voter 的高位保护方案”。

### 6.4 boundary_small_diff

- 两类 voter 的 `boundary_small_diff_accept_rate` 均为 `1.000000`。
- 两类 voter 的 `boundary_12_hit_count` 均为 `4`。
- 该结果说明，在本轮边界小差异向量下，full voter 的 full-threshold 路径和 segmented voter 的 boundary-aware 结构路径都能接受跨 bit[7]/bit[8] 边界但整体差值很小的结果。

### 6.5 exact_lane_high_outlier / exact_lane_low_outlier

- 两类 voter 的 `exact_lane_outlier_detection_rate` 均为 `1.000000`。
- 两类 voter 的 `exact_lane_fault_mask_rate` 均为 `1.000000`。
- 在本轮 4 个精确 lane 离群 case 中，两类 voter 都成功触发 outlier 检测并回到近似 pair 支持的中值/邻近结果，没有回退到故障精确 lane。

### 6.6 double_lane_same_fault

- `double_lane_same_fault` 的 3 组负对照在两类 voter 上均全部失败，符合多数表决理论边界，也不被解释为设计失败。

### 6.7 失败样例摘录

| case_id | lane_config | fault_type | fault_lane | healthy_out | voted_out | decision_type | false_accept | false_reject | notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x00000121 | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 4 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x00000122 | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 7 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x00000124 | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 10 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x00000128 | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 13 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x0000011F | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 16 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x0000011E | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 19 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x0000011C | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 22 | exact_tmr | low_small_fault | lane0 | 0x00000120 | 0x00000118 | segmented_agree | 0 | 1 | false reject; reference-selected lane0 dominated output |
| 66 | exact_tmr | low_large_fault | lane0 | 0x00000100 | 0x000001FF | segmented_agree | 1 | 0 | false accept; reference-selected lane0 dominated output |
| 85 | exact_tmr | high_bit_fault | lane0 | 0x00000123 | 0x00000023 | segmented_agree | 1 | 0 | false accept; reference-selected lane0 dominated output |

## 7. full_32bit_voter 优势

- 本轮 compare suite 中，`full_32bit_voter` 在全部 143 个单故障 case 上实现了 `100%` 屏蔽率，表现出对完整数值小差异的较强宽容性。
- `full_close` 路径在 `hybrid_atmr` 与 `f_atmr` 中覆盖度较高，适合整体数值接近但不必严格按位一致的场景。
- 在 exact-lane-outlier 修复已经存在的前提下，full voter 没有出现回退故障精确 lane 的问题。

## 8. segmented_error_tolerant_voter 优势

- 该 voter 的结构语义更贴近“高位精确、低位近似”的近似加法器输出关系，尤其适合讨论 `seg_agree` 与 `boundary_seg_agree` 对结构安全性的影响。
- 在 `boundary_small_diff` 与 `exact_lane_outlier` 场景下，segmented 路径与 full voter 一样实现了全部 case 的正确接受/屏蔽，说明边界环绕接近与精确 lane 离群保护机制是有效的。
- 对于 `low_same_high_diff` 这类“低位接近但高位不一致”的场景，本轮结果没有出现 segmented 额外失守，说明结构一致性判据本身具备防止高位故障被低位相似掩盖的潜力。

## 9. segmented_error_tolerant_voter 代价与边界

- 当前 compare suite 也清楚暴露了 segmented wrapper 的代价：当 `reference_select` 指向 lane0 且 lane0 本身发生低位小扰动或部分大扰动时，结构参考路径可能把故障 lane 当作可接受结果，导致 `false_reject` 与 `false_accept`。
- 因此，`segmented_error_tolerant_voter` 更适合被理解为“结构感知型安全增强策略”，而不是在所有 workload 与所有参考策略下都优于 full voter 的默认替代品。
- 其最终可靠性仍然依赖 `T_low`、boundary 判据、reference lane 策略以及 lane 角色配置。

## 10. 双 lane 同错边界

- `double_lane_same_fault` 在两类 voter 上均无法保证屏蔽，这与多数表决理论边界一致。
- 该现象用于说明单故障假设的适用范围，不作为本设计失败的结论依据。

## 11. 图表说明

1. `voter_fault_masking_rate_by_type.png`：展示各 fault_type 的 masking rate；主结论使用单故障 fault_type，双故障作为负对照单独阅读。
2. `voter_high_fault_rejection_rate.png`：比较高位故障拒绝率。
3. `voter_low_fault_behavior.png`：比较 low_small_fault 的容忍能力与 low_large_fault 的拒绝能力。
4. `voter_boundary_behavior.png`：比较 boundary_small_diff 接受率与 boundary_12 结构命中次数。
5. `voter_false_accept_false_reject.png`：比较 false accept / false reject 率。
6. `voter_decision_type_distribution.png`：展示两类 voter 的决策路径分布。
7. `voter_exact_lane_outlier_detection.png`：比较 exact_lane_outlier 检测率与 corresponding mask rate。
8. `voter_fault_reliability_dashboard.png`：把关键指标拼接为论文汇报用综合面板。

## 12. 论文可用结论段

故障注入结果表明，在本轮 compare suite 中，`full_32bit_voter` 与 `segmented_error_tolerant_voter` 均能在多数单 lane 低位扰动、高位故障、边界小差异和精确 lane 离群场景下实现有效判决，其中 full voter 在 143 个单故障 case 上保持了 100% 的屏蔽率。相比之下，segmented_error_tolerant_voter 的结构判据能够体现高位一致、低位接近及边界环绕接近等关系，并在 exact_lane_outlier 场景下成功避免回退故障精确 lane；但在当前 reference lane 策略下，其在 exact TMR 的 lane0 参考路径上仍出现了低位小扰动的误拒绝以及少量低位大偏差、高位故障的误接受。因此，segmented_error_tolerant_voter 更适合作为一种结构感知型安全增强表决策略，用于强调高位保护、边界接近识别和精确 lane 离群检测，而不是在所有配置下简单替代 full_32bit_voter 的默认最优方案。

## 附：总体决策分布

| voter | decision_type | count | ratio |
| --- | --- | --- | --- |
| full_32bit_voter | exact_majority | 58 | 0.397260 |
| full_32bit_voter | full_close | 82 | 0.561644 |
| full_32bit_voter | segmented_agree | 0 | 0.000000 |
| full_32bit_voter | boundary_agree | 0 | 0.000000 |
| full_32bit_voter | exact_lane_outlier_median | 5 | 0.034247 |
| full_32bit_voter | reference_fallback | 0 | 0.000000 |
| full_32bit_voter | accurate_fallback | 0 | 0.000000 |
| full_32bit_voter | median_fallback | 1 | 0.006849 |
| full_32bit_voter | failure | 0 | 0.000000 |
| full_32bit_voter | unknown | 0 | 0.000000 |
| segmented_error_tolerant_voter | exact_majority | 0 | 0.000000 |
| segmented_error_tolerant_voter | full_close | 0 | 0.000000 |
| segmented_error_tolerant_voter | segmented_agree | 137 | 0.938356 |
| segmented_error_tolerant_voter | boundary_agree | 3 | 0.020548 |
| segmented_error_tolerant_voter | exact_lane_outlier_median | 6 | 0.041096 |
| segmented_error_tolerant_voter | reference_fallback | 0 | 0.000000 |
| segmented_error_tolerant_voter | accurate_fallback | 0 | 0.000000 |
| segmented_error_tolerant_voter | median_fallback | 0 | 0.000000 |
| segmented_error_tolerant_voter | failure | 0 | 0.000000 |
| segmented_error_tolerant_voter | unknown | 0 | 0.000000 |
