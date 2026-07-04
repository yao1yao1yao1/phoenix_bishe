## Unit Cases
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

## Fault Summary
| voter | total single faults | masked | failed | single fault mask rate | exact lane fault mask rate | high bit rejection rate |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | 11 | 8 | 3 | 72.7% | 0.0% | 66.7% |
| segmented_error_tolerant_voter | 11 | 8 | 3 | 72.7% | 0.0% | 66.7% |

## Regression Summary
| voter | ATMR config | passed | failed | skipped | bubble_sort cycles | notes |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | conservative (0x00040605) | 7 | 0 | 2 | 37820 | stable vs exact baseline |
| full_32bit_voter | hybrid (0xFF080725) | 7 | 0 | 2 | 37820 | stable vs exact baseline |
| segmented_error_tolerant_voter | conservative (0x00040605) | 7 | 0 | 2 | 37820 | stable vs exact baseline |
| segmented_error_tolerant_voter | hybrid (0xFF080725) | 7 | 0 | 2 | 37820 | stable vs exact baseline |

## Workload Summary
| voter | workload | MAE | NMAE | PSNR | SSIM | MaxAE | changed pixels |
| --- | --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | box_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| full_32bit_voter | gaussian_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| full_32bit_voter | sobel_edge | 77.3932 | 0.3035 | 7.7603 | 0.0708 | 255 | 421 |
| segmented_error_tolerant_voter | box_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| segmented_error_tolerant_voter | gaussian_blur_3x3 | 0.0000 | 0.0000 | inf | 1.0000 | 0 | 0 |
| segmented_error_tolerant_voter | sobel_edge | 77.3932 | 0.3035 | 7.7603 | 0.0708 | 255 | 421 |

## Synth Summary
| voter | total cells | wire bits | mux | and/or/xor/xnor | compare/add/sub | relative cell ratio |
| --- | --- | --- | --- | --- | --- | --- |
| full_32bit_voter | 1993 | 2154 | 178 | 707/682/88/131 | 20 | 1.000 |
| segmented_error_tolerant_voter | 1608 | 1819 | 164 | 618/547/36/57 | 32 | 0.807 |

## Activity Summary
| voter | random vectors | output toggles | internal observed toggles | relative activity |
| --- | --- | --- | --- | --- |
| full_32bit_voter | 10000 | 163901 | 16001 | 1.000 |
| segmented_error_tolerant_voter | 10000 | 163901 | 19846 | 1.021 |
