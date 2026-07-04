# full_32bit_voter 与 segmented_error_tolerant_voter 性能对比报告

## 1. 实验目的
- `full_32bit_voter` 强调完整 32 位多数和 full-close。
- `segmented_error_tolerant_voter` 强调 high_equal + low_close + boundary close。
- 本实验比较二者在功能、可靠性、程序稳定性、应用精度和硬件开销上的差异。

## 2. 实验环境
- `iverilog` 版本：`Icarus Verilog version 13.0 (stable) (v13_0)`
- `yosys` 版本：`Yosys 0.9 (git sha1 1979e0b)`
- `yosys-abc`：`/usr/bin/yosys-abc`
- liberty 状态：`found_unusable`
- 测试平台：`phoeniX` 仓库本地仿真环境
- 使用 CSR 配置：`0x00040605`、`0xFF080725`
- 使用阈值：`agreement_threshold = 8`，segmented `t_low/t_wrap = 8`

## 3. Voter 接入方式
- 使用 `USE_SEGMENTED_ET_VOTER` 宏在 `Arithmetic_Logic_Unit.v` 的 ATMR voter 实例化点切换主路径。
- 默认宏关闭，保持 `atmr_majority_voter` 为主路径。
- `segmented_error_tolerant_voter` 通过 `atmr_segmented_et_voter_wrapper` 接入，统一 `vote_result`、`decision_type` 和 debug 信号。
- wrapper 在 `1 accurate + 2 approximate` 的主目标场景下复用 segmented core；对多精确 lane / F-ATMR 场景补充了对齐 glue logic，并在报告中单独标注。

## 4. 单元级功能对比
| case | full result | segmented result | expected | pass/fail | notes |
| --- | --- | --- | --- | --- | --- |
| case1_exact_majority_path | 0x00000100 / exact_majority | 0x00000100 / segmented_reference_agreement | 两条精确 lane 一致时保持稳定输出 | PASS | full(outlier=0, fault=0), seg(outlier=0, fault=0) |
| case2_single_exact_supported | 0x00000200 / full_reference_agreement | 0x00000200 / segmented_reference_agreement | 单精确 lane 被近似 lane 支持时输出 reference/exact lane | PASS | full(outlier=0, fault=0), seg(outlier=0, fault=0) |
| case3_exact_high_outlier | 0x00000209 / full_median_fallback | 0x00000209 / segmented_median_fallback | 精确 lane 高侧离群时输出 median3 | PASS | full(outlier=1, fault=1), seg(outlier=1, fault=1) |
| case4_exact_low_outlier | 0x00000205 / full_median_fallback | 0x00000205 / segmented_median_fallback | 精确 lane 低侧离群时输出 median3 | PASS | full(outlier=1, fault=1), seg(outlier=1, fault=1) |
| case5_strict_exact_outlier_guard | 0x00000209 / full_median_fallback | 0x00000209 / segmented_median_fallback | strict=1 也不能盲目回退故障精确 lane | PASS | full(outlier=1, fault=1), seg(outlier=1, fault=1) |
| case6_three_way_unrelated | 0x00000100 / accurate_lane_fallback | 0x00000100 / accurate_lane_fallback | 三路互不接近时保留原 fallback 语义 | PASS | full(outlier=0, fault=1), seg(outlier=0, fault=1) |
| case7_two_accurate_one_approx | 0x00000300 / exact_majority | 0x00000300 / segmented_reference_agreement | 2 accurate + 1 approximate 场景保持原主线稳定性 | PASS | full(outlier=0, fault=0), seg(outlier=0, fault=0) |
| case8_boundary_pair_close | 0x00000202 / full_median_fallback | 0x00000202 / segmented_median_fallback | 两条近似 lane 的边界接近场景可被识别 | PASS | full(outlier=1, fault=1), seg(outlier=1, fault=1) |
| case9_fatmr_pair_close | 0x00000209 / full_median_fallback | 0x00000209 / segmented_median_fallback | F-ATMR 下存在近似 close 对时可输出 median | PASS | full(outlier=0, fault=1), seg(outlier=0, fault=1) |

补充：
- 现有 `Arithmetic_Logic_Unit_ATMR_Testbench.v` 在 full 和 segmented 宏下都可通过。
- full 的 standalone exact-outlier fix testbench 通过；segmented 的 standalone core testbench 通过。

## 5. 故障注入可靠性对比
| voter | total single faults | masked | failed | single fault mask rate | exact lane fault mask rate | high bit rejection rate |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | 11 | 8 | 3 | 72.7% | 0.0% | 66.7% |
| segmented_error_tolerant_voter | 11 | 8 | 3 | 72.7% | 0.0% | 66.7% |

现有 ALU fault injection testbench：
- full voter 宏下退出码：`0`
- segmented voter 宏下退出码：`1`

典型差异 case：
- 本轮 fault compare 中未观察到 full 与 segmented 的 faulted vote 差异。

## 6. 程序级回归对比
| voter | ATMR config | passed | failed | skipped | bubble_sort cycles | notes |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | conservative (0x00040605) | 7 | 0 | 2 | 37820 | stable vs exact baseline |
| full_32bit_voter | hybrid (0xFF080725) | 7 | 0 | 2 | 37820 | stable vs exact baseline |
| segmented_error_tolerant_voter | conservative (0x00040605) | 7 | 0 | 2 | 37820 | stable vs exact baseline |
| segmented_error_tolerant_voter | hybrid (0xFF080725) | 7 | 0 | 2 | 37820 | stable vs exact baseline |

补充周期观测：
- exact baseline: bubble_sort=`37818`, factorial=`12944`, fibonacci=`11858`, find_max_array=`8986`, sum1ton=`14264`
- full hybrid: bubble_sort=`37820`, factorial=`12946`, fibonacci=`11860`, find_max_array=`8988`, sum1ton=`14266`
- segmented hybrid: bubble_sort=`37820`, factorial=`12946`, fibonacci=`11860`, find_max_array=`8988`, sum1ton=`14266`

## 7. 应用级精度对比
| voter | workload | MAE | NMAE | PSNR | SSIM | MaxAE | changed pixels |
| --- | --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | box_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| full_32bit_voter | gaussian_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| full_32bit_voter | sobel_edge | 77.3932 | 0.3035 | 7.7603 | 0.0708 | 255 | 421 |
| segmented_error_tolerant_voter | box_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| segmented_error_tolerant_voter | gaussian_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| segmented_error_tolerant_voter | sobel_edge | 77.3932 | 0.3035 | 7.7603 | 0.0708 | 255 | 421 |

说明：
- Host-side behavioral model only. Exact/CSA/SETA lane arithmetic reuses repository Python models, while voter logic is replayed in Python to approximate RTL decision trends.
- 本轮 workload 使用 `lane0 exact + lane1 CSA-safe + lane2 SETA`、`threshold=8`、`ref=auto`、`strict=0`。

## 8. 综合与硬件开销对比
| voter | total cells | wire bits | mux | and/or/xor/xnor | compare/add/sub | relative cell ratio |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | 1993 | 2154 | 178 | 707/682/88/131 | 20 | 1.000 |
| segmented_error_tolerant_voter | 1608 | 1819 | 164 | 618/547/36/57 | 32 | 0.807 |

## 9. 切换活动趋势对比
| voter | random vectors | output toggles | internal observed toggles | relative activity |
| --- | --- | --- | --- | --- |
| full_32bit_voter | 10000 | 163901 | 16001 | 1.000 |
| segmented_error_tolerant_voter | 10000 | 163901 | 19846 | 1.021 |

说明：该部分不是绝对功耗，仅用于相同激励下的动态切换趋势参考。

## 10. 结果讨论
1. `full_32bit_voter` 的优势是保留传统 TMR 的完整多数语义，和现有 ALU / fault injection / regression 口径兼容；修复 exact lane outlier 后，混合 ATMR 下不再盲目回退 lone exact lane。
2. `segmented_error_tolerant_voter` 的优势是更贴近高位精确、低位近似的结构，且能显式表达 boundary close 与 exact lane outlier。
3. 从综合结果看，segmented core 的 generic cell count 低于 full voter；但内部观测活动更高，说明 boundary/median 相关控制逻辑切换更频繁。
4. 从系统结果看，是否适合作为默认主路径要以 ALU fault injection 和 sample/user regression 为准，而不能只看 standalone unit test 或单独综合。

## 11. 论文结论建议
- 可写入论文的稳妥表述是：`full_32bit_voter` 仍更适合作为当前论文主线的稳定实现，因为它与已有系统实验口径最一致；`segmented_error_tolerant_voter` 更适合作为结构感知增强方案和对照实验，用于展示 boundary close 与 exact-lane-outlier 保护的扩展能力。
- `segmented_error_tolerant_voter` 在 standalone 功能与 generic synthesis 上展现出可研究价值，但是否直接替换默认主路径，应以更大规模 regression/fault sweep 结果为准。
- activity 结果只能解释为相同激励下的切换趋势，不能当作绝对功耗。
- workload 结果来自 host-side behavioral model，只能作为趋势参考，不能当作 RTL 应用级实测。

结论建议：
- 不建议将 segmented voter 直接作为默认主路径，因为它在现有 ALU fault injection 或程序回归中出现了额外失败。

