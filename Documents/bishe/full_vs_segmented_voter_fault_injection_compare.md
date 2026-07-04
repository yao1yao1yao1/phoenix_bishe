# Full vs Segmented Voter Fault Injection Compare

## 1. 实验目的

本文比较 `full_32bit_voter` 与 `segmented_voter_original` 在 ATMR 输出级瞬态故障下的行为差异，重点回答以下问题：

1. 两类 voter 在低位小扰动、低位大扰动、高位单 bit 故障、跨 `bit7/bit8` 边界小差异等场景下的屏蔽率是否存在差异。
2. `segmented_voter_original` 是否能通过 `high_equal && low_close` 的结构判定提升高位故障拒绝安全性。
3. `segmented_voter_original` 是否会因为高位严格一致约束而引入边界小差异误拒绝。

本实验的目标不是证明 segmented voter 在无故障图像质量上优于 full voter，而是定量分析其作为“结构感知安全策略”的行为边界。

## 2. 两种 Voter 定义

### 2.1 full_32bit_voter

- 完整 `32` 位精确多数优先。
- `strict=0` 时使用完整 `32` 位数值差：
  `full_close(i,j) = abs_signed(R_i - R_j) <= agreement_threshold`
- 若参考 lane 与其他 lane 构成 `full_close`，则输出参考 lane。
- 若非参考 lane 构成 `full_close`，则输出三路 signed median。
- 若无 close，则回退 accurate lane 或 F-ATMR median。

本实验固定 `agreement_threshold = 8`。

### 2.2 segmented_voter_original

- 完整 `32` 位精确多数优先。
- `strict=0` 时采用分段一致关系：
  `high_equal(i,j) = R_i[31:8] == R_j[31:8]`
  `low_close(i,j) = abs_unsigned(R_i[7:0] - R_j[7:0]) <= T_low`
  `seg_agree(i,j) = high_equal(i,j) && low_close(i,j)`
- 本实验固定 `T_low = 8`。
- 不启用 high-adjacent wrap、guard-for-full、hybrid-guarded、boundary-close 等扩展机制。

因此，`segmented_voter_original` 的关键特征是：

- 对低 8 位小误差宽容；
- 对高位 `[31:8]` 不一致保守拒绝；
- 不会退化为 low-only 或 high-only voter。

## 3. 故障模型

### 3.1 注入位置

- 故障注入在三条 lane 的组合输出进入 voter 之前进行。
- 故障类型为输出级单周期瞬态故障。
- 不覆盖寄存器状态故障、跨周期传播故障和存储器故障。

### 3.2 lane 组合

实验 testbench 直接驱动 voter 输入结果值与 `lane*_uses_accurate` 标志，因此比较的是 voter 判决逻辑本身，而不是不同近似加法器内部电路故障传播。

覆盖三类配置：

1. `tmr_exact`
   - 三条 lane 都标记为 accurate；
   - 用于验证传统 TMR 单 lane 故障边界。

2. `hybrid_atmr`
   - `lane0` 为 accurate reference；
   - `lane1` 与 reference 保持小偏差；
   - `lane2` 为较大偏差近似 lane；
   - 用于模拟“精确 + 近似 + 近似”的论文主线模式。

3. `f_atmr`
   - 无 accurate lane；
   - 观察无精确 lane 时的 reference/median fallback 行为。

### 3.3 故障类型

主实验对两类 voter 使用同一组故障集合：

1. `low_small`
   - 低位小故障；
   - 高位不变，低位差值不超过 `8`。

2. `low_large`
   - 低位大故障；
   - 高位不变，低位差值大于 `8`。

3. `high_bit`
   - 高位单 bit 故障；
   - 覆盖 bit `[8]`、`[12]`、`[16]`、`[24]`、`[31]` 等位置。

4. `low_same_high_diff`
   - 低位相同但高位不同；
   - 验证“不能只比较低位”。

5. `high_same_low_large`
   - 高位相同但低位大偏差；
   - 验证“不能只比较高位”。

6. `boundary_small_diff`
   - 跨 `bit7/bit8` 边界的小完整数值差异；
   - 例如 `0x00000100` 与 `0x000000FF`。

7. `double_same_wrong`
   - 双 lane 同时同向错误；
   - 作为超出单故障假设的负对照。

## 4. 实验设置

- Verilog testbench：
  [Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_Testbench.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_Testbench.v:1)
- 解析脚本：
  [parse_voter_fault_compare.py](/home/zyao/phoeniX-main/experiments/fault_injection/parse_voter_fault_compare.py:1)
- `strict_compare_only = 0`
- `reference_select = accurate lane / lane0`
- `agreement_threshold = 8`
- `T_low = 8`
- 总故障场景数：
  每类 voter `137` 个场景，共 `274` 条明细记录。

运行命令：

```bash
iverilog -IModules -o /tmp/alu_atmr_voter_fault_compare_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_Testbench.v
vvp /tmp/alu_atmr_voter_fault_compare_tb.vvp

python3 -m py_compile experiments/fault_injection/parse_voter_fault_compare.py
python3 experiments/fault_injection/parse_voter_fault_compare.py
```

结果文件：

- 明细：
  [voter_fault_compare_detail.csv](/home/zyao/phoeniX-main/experiments/fault_injection/results/voter_fault_compare_detail.csv:1)
- 汇总：
  [voter_fault_compare_summary.csv](/home/zyao/phoeniX-main/experiments/fault_injection/results/voter_fault_compare_summary.csv:1)
- 按故障类型：
  [voter_fault_compare_by_fault_type.csv](/home/zyao/phoeniX-main/experiments/fault_injection/results/voter_fault_compare_by_fault_type.csv:1)
- 图表：
  [voter_fault_masking_rate.png](/home/zyao/phoeniX-main/experiments/fault_injection/figures/voter_fault_masking_rate.png)
  [voter_high_fault_rejection_rate.png](/home/zyao/phoeniX-main/experiments/fault_injection/figures/voter_high_fault_rejection_rate.png)
  [voter_low_fault_behavior.png](/home/zyao/phoeniX-main/experiments/fault_injection/figures/voter_low_fault_behavior.png)
  [voter_decision_type_distribution.png](/home/zyao/phoeniX-main/experiments/fault_injection/figures/voter_decision_type_distribution.png)
  [voter_false_accept_reject.png](/home/zyao/phoeniX-main/experiments/fault_injection/figures/voter_false_accept_reject.png)

## 5. 结果表

### 5.1 全局结果

| voter | total_cases | masked_cases | masking_rate | high_fault_rejection_rate | low_small_masking_rate | low_large_rejection_rate | boundary_small_accept_rate | false_accept_rate | false_reject_rate | fallback_to_reference | fallback_to_accurate | fallback_to_median | exact_majority | agreement_count |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| full_32bit_voter | 137 | 119 | 86.86% | 100.00% | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% | 60 | 15 | 13 | 49 | 50 full_close |
| segmented_voter_original | 137 | 119 | 86.86% | 100.00% | 100.00% | 100.00% | 0.00% | 0.00% | 13.87% | 53 | 19 | 16 | 49 | 31 seg_agree |

### 5.2 按故障类型结果

| fault_type | full masking_rate | segmented masking_rate | full pair_accept_rate | segmented pair_accept_rate | segmented false_reject_rate | 说明 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| low_small | 100.00% | 100.00% | 100.00% | 100.00% | 0.00% | 两者都容忍低位小差异 |
| low_large | 83.33% | 83.33% | 0.00% | 0.00% | 0.00% | 两者都拒绝低位大偏差 |
| high_bit | 90.00% | 90.00% | 0.00% | 0.00% | 0.00% | 当前阈值下两者都拒绝高位单 bit 故障 |
| low_same_high_diff | 84.62% | 84.62% | 0.00% | 0.00% | 0.00% | 两者都不会让“低位相同”掩盖 256 级高位错误 |
| high_same_low_large | 84.62% | 84.62% | 0.00% | 0.00% | 0.00% | segmented 没有退化为 high-only voter |
| boundary_small_diff | 100.00% | 100.00% | 100.00% | 0.00% | 100.00% | full 接受 `0x100` vs `0x0FF`，segmented 全部拒绝 |
| double_same_wrong | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 双 lane 同错时两者都失效 |

## 6. 结果分析

### 6.1 两者在单 lane 低位小故障上都较稳

在 `low_small` 故障下，两类 voter 的屏蔽率都达到 `100%`。这说明当高位保持一致、低位偏差落在阈值内时：

- `full_32bit_voter` 的完整数值 close 判定可以正常容忍；
- `segmented_voter_original` 的 `high_equal && low_close` 同样能够接受这类局部低位扰动。

因此，segmented voter 的“高位严格约束”并不会破坏它对低位近似区小误差的容忍能力。

### 6.2 在当前 `agreement_threshold=8` 下，两者都能拒绝被测高位故障

本次高位相关故障包括 `high_bit` 和 `low_same_high_diff`。统计结果显示两类 voter 的 `high_fault_rejection_rate` 都为 `100%`。这说明在当前阈值设置下：

- 高位单 bit 翻转产生的完整数值差通常远大于 `8`；
- 因此即使 full voter 不显式检查 `high_equal`，也会因 `full_diff > threshold` 而拒绝；
- segmented voter 则通过 `high_equal = 0` 直接拒绝。

也就是说，在本次阈值设定下，segmented voter 的结构性高位保护没有转化为更高的单故障屏蔽率差异，但其拒绝依据更加显式、更加结构感知。

### 6.3 segmented voter 的核心差异出现在跨边界小差异场景

最能区分两者的场景是 `boundary_small_diff`，即类似 `0x00000100` 与 `0x000000FF` 的完整差值仅为 `1`，但高位 `[31:8]` 不一致的情形。

结果显示：

- `full_32bit_voter`
  - `boundary_small_diff_accept_rate = 100%`
  - 认为这类 pair 是数值上足够 close 的。
- `segmented_voter_original`
  - `boundary_small_diff_accept_rate = 0%`
  - `boundary false_reject_rate = 100%`
  - 因为 `high_equal = 0`，全部拒绝这类 pair。

因此，`segmented_voter_original` 的价值并不是“默认质量更优”，而是：

- 它不会让跨高位边界的结果在仅凭小数值差时被当作同段一致；
- 但代价是会误拒绝一部分数值上确实接近的边界情况。

这正是“结构安全性更保守”与“边界误拒绝更明显”之间的折中。

### 6.4 segmented voter 不会退化为 low-only 或 high-only voter

实验中的两类专门对照说明：

1. `low_same_high_diff`
   - 低位完全相同，但高位不同；
   - segmented voter 全部拒绝，说明它不会被低位相同误导。

2. `high_same_low_large`
   - 高位相同，但低位偏差达到 `255`；
   - segmented voter 也全部拒绝，说明它没有退化为只看高位的 high-only 结构。

这验证了 `seg_agree = high_equal && low_close` 的双约束确实在发挥作用。

### 6.5 双 lane 同错仍然是两类 voter 的共同边界

在 `double_same_wrong` 负对照中，两类 voter 的屏蔽率都为 `0%`。这是因为：

- 两条故障 lane 形成错误多数；
- voter 会把该错误多数当作一致结果；
- 这已经超出单故障多数表决的理论保护边界。

因此，segmented voter 并不能突破多数表决对“双 lane 同时同向错误”的基本限制。

### 6.6 fallback 路径分布反映了 segmented voter 更保守

总体上，两者的输出正确率相同，但 decision path 有明显差异：

- `full_32bit_voter`
  - `fallback_to_reference = 60`
  - `fallback_to_accurate = 15`
  - `fallback_to_median = 13`
  - `full_close_count = 50`

- `segmented_voter_original`
  - `fallback_to_reference = 53`
  - `fallback_to_accurate = 19`
  - `fallback_to_median = 16`
  - `seg_agree_count = 31`

这说明 segmented voter 更少把 faulted pair 判定为一致，因此更多地回退到 accurate lane 或 median。这种行为不是性能优势，而是更保守的安全策略。

## 7. 论文建议表述

建议在论文中如实描述为：

1. `full_32bit_voter` 在完整数值小差异上更宽容，尤其会接受跨 `bit7/bit8` 边界但数值差很小的结果。
2. `segmented_voter_original` 对高位 `[31:8]` 不一致更保守，能够显式防止低位相同或低位接近掩盖高位错误。
3. 在当前 `agreement_threshold=8` 的设置下，两类 voter 对被测高位单故障都表现出 `100%` 的拒绝率，因此 segmented voter 的优势更多体现为结构判定方式而非更高的总体单故障屏蔽率。
4. `segmented_voter_original` 会对 `0x00000100` 与 `0x000000FF` 这类边界小差异产生系统性误拒绝，因此不宜写成默认质量最优方案。
5. 双 lane 同时同向错误时，两类 voter 都可能被错误多数拉偏，这符合多数表决的理论边界。

## 8. 论文可直接使用的结论段

“故障注入结果表明，`full_32bit_voter` 与 `segmented_voter_original` 在多数单 lane 低位扰动场景下均保持了较高的屏蔽能力。在本实验采用的 `agreement_threshold=8` 与 `T_low=8` 设置下，两类 voter 对被测高位单故障均实现了完全拒绝，因此 segmented voter 的主要差异不表现为更高的总体单故障屏蔽率，而表现为更强的结构感知判定机制。具体而言，`segmented_voter_original` 通过 `high_equal && low_close` 明确要求高位 `[31:8]` 一致，从而能够避免低位相同或低位接近掩盖高位错误；但同时，它也会拒绝部分完整数值差很小却跨越 `bit7/bit8` 边界的结果，例如 `0x00000100` 与 `0x000000FF`。因此，分段 voter 更适合作为面向低位近似结构的保守安全型投票策略，而不应直接描述为默认质量最优方案。对于双 lane 同时同向错误，两类 voter 均可能被错误多数拉偏，这仍然是多数表决机制的理论边界。” 
