# full_32bit_voter 精确 Lane 离群保护修复说明

## 1. 问题说明
`full_32bit_voter` / `atmr_majority_voter` 原始策略在 `1` 条精确 lane + `2` 条近似 lane 的 ATMR 结构中默认把精确 lane 当作最终可信出口。

风险点在于：

1. 当系统里只存在一条精确 lane 时，这条 lane 可能本身发生瞬态故障。
2. 如果两条近似 lane 彼此支持，而精确 lane 得不到任何支持，那么继续无条件回退到精确 lane 会形成单点故障源。
3. `strict` 模式下原逻辑会直接回退 reference lane，因此这个风险最明显。

当前主路径 voter 没有独立 `fault_flag` 输出，因此本次修复采用：

1. 在 `atmr_majority_voter` 内部新增 `exact_lane_outlier_internal`
2. 通过 `decision_type` 体现“改走 median3”这一行为
3. 在 testbench 中通过层次引用观察内部 outlier 标志

## 2. 修复思路
只在“单精确 lane”场景启用 outlier 保护：

1. 先复用已有的 `diff_01/diff_02/diff_12`
2. 继续复用已有的 `agree_01/agree_02/agree_12`
3. 当 lone accurate lane 不被另外两路支持，但另外两路彼此 `full-close` 时，将该 accurate lane 判定为疑似离群

保护动作分两处：

1. `strict` 回退前检查
2. 最终 `accurate lane fallback` 前检查

若命中 outlier：

1. 不再回退到故障精确 lane
2. 改为输出 `median3(lane0, lane1, lane2)`
3. `decision_type` 记为 `full_median_fallback`

## 3. 修复公式
`full-close` 定义保持不变：

```text
close_01 = diff_01 <= agreement_threshold
close_02 = diff_02 <= agreement_threshold
close_12 = diff_12 <= agreement_threshold
```

单精确 lane 判断：

```text
single_exact_lane_0 = lane_0_uses_accurate && !lane_1_uses_accurate && !lane_2_uses_accurate
single_exact_lane_1 = !lane_0_uses_accurate && lane_1_uses_accurate && !lane_2_uses_accurate
single_exact_lane_2 = !lane_0_uses_accurate && !lane_1_uses_accurate && lane_2_uses_accurate
```

精确 lane 离群判定：

```text
exact_lane_outlier =
    (single_exact_lane_0 && !close_01 && !close_02 &&  close_12)
 || (single_exact_lane_1 && !close_01 && !close_12 &&  close_02)
 || (single_exact_lane_2 && !close_02 && !close_12 &&  close_01)
```

## 4. 修复后行为
### 4.1 strict 路径
原逻辑：

```text
no exact majority && strict=1 -> reference_lane
```

修复后：

```text
no exact majority && strict=1 && reference lane is exact outlier -> median3
otherwise -> reference_lane
```

### 4.2 最终精确 lane 回退
原逻辑：

```text
no majority / no effective agreement / has accurate lane -> accurate lane fallback
```

修复后：

```text
has accurate lane && !exact_lane_outlier -> accurate lane fallback
has accurate lane &&  exact_lane_outlier -> median3
```

说明：

1. `exact majority` 优先级完全保留
2. `agreement_threshold` 含义不变
3. 只有“另外两条 lane 彼此 close”时才判定 outlier，不会误伤三路完全无关的情况

## 5. 验证结果
新增 testbench：

- [atmr_majority_voter_exact_outlier_tb.v](/home/zyao/phoeniX-main/Modules/atmr_majority_voter_exact_outlier_tb.v)

运行命令：

```bash
iverilog -IModules -o /tmp/atmr_exact_outlier_tb.vvp Modules/atmr_majority_voter_exact_outlier_tb.v
vvp /tmp/atmr_exact_outlier_tb.vvp
```

覆盖结果：

1. Case 1：两条精确 lane 完整多数，保持原行为
2. Case 2：单精确 lane 被一条近似 lane 支持，保持 reference agreement 行为
3. Case 3：精确 lane 高侧离群，`exact_lane_outlier=1`，输出 `median3`
4. Case 4：精确 lane 低侧离群，`exact_lane_outlier=1`，输出 `median3`
5. Case 5：`strict=1` 且 reference lane 是故障精确 lane，不再回退该 lane，改为 `median3`
6. Case 6：三路都不 close，不误判 `exact_lane_outlier`
7. Case 7：两条精确 lane + 一条近似 lane，多数逻辑不受影响
8. 额外 Case 8：`segmented_voter_enable=1` 且 segmented pair 不成立，但 full-close pair 支持 lone accurate outlier，最终准确回退被保护并改为 `median3`

所有 case 通过后打印：

```text
ATMR EXACT LANE OUTLIER FIX TEST PASSED
```

## 6. 论文表述建议
可以表述为：

“为避免在单精确 lane 混合 ATMR 结构中将故障精确 lane 误当作最终可信输出，本文在 full 32-bit voter 中补充了 exact-lane outlier 保护。当 lone accurate lane 既不被另外两条 lane 支持，而另外两条近似 lane 又在 full-close 阈值内彼此支持时，voter 将该 accurate lane 判定为疑似离群，并禁止 strict/reference/final accurate fallback 回退到该 lane，改用三路 signed median 输出。该修复保留了 full voter 的完整多数优先与 reference 机制，同时降低了精确 lane 成为单点故障源的风险。”
