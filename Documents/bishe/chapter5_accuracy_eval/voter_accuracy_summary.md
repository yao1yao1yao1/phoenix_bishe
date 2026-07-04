# full_32bit_voter 与 segmented_error_tolerant_voter 输出误差评估报告

## 1. 实验目的

本实验用于比较 `full_32bit_voter` 与 `segmented_error_tolerant_voter` 在相同输入分布下的输出误差趋势，重点观察 exact-lane-outlier、boundary-close 与 pairwise disagreement 对最终投票结果的影响。

## 2. 方法说明

- `full_32bit_voter`：保持完整 `32` 位多数优先与阈值比较语义，在 `reference pair agrees` 时优先输出参考 lane，在其余场景下根据中位值或回退策略决策。
- `segmented_error_tolerant_voter`：使用高位段一致、低位接近与 `boundary_12` 规则，在 approximate lanes 的 boundary-close 情况下更容易转入结构感知判决。
- 本实验统一采用 `healthy_out = r0`，并将 `r0` 视为精确参考 lane。
- 重要限制：本节结果是 `host-side behavioral model, not RTL simulation`。

## 3. 输入场景

- 样本数：`10000`
- 固定随机种子：`0x1BADF00D`
- 阈值设置：`full_threshold=8`、`t_low=8`、`t_wrap=8`、`low_width=8`
- 场景：
  - `r0-r1 close`
  - `r0-r2 close`
  - `r1-r2 close / r0 outlier`
  - `r1-r2 boundary close`
  - `fully unrelated random`

## 4. 结果表

| Voter | MAE | NMAE | MaxAE | Error_Rate | exact_lane_outlier_hits | boundary_hits | win_cases | lose_cases | same_output_cases | tie_cases | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| full_32bit_voter | 11877.168600 | 0.000002765369 | 262055 | 0.288000 | 2597 | 0 | 1120 | 0 | 8880 | 0 | host-side behavioral model, not RTL simulation; healthy_out=r0; samples=10000; seed=0x1BADF00D. |
| segmented_error_tolerant_voter | 26630.655900 | 0.000006200433 | 262055 | 0.400000 | 4000 | 2020 | 0 | 1120 | 8880 | 0 | host-side behavioral model, not RTL simulation; healthy_out=r0; samples=10000; seed=0x1BADF00D. |

## 5. 差异 case 分析

- 两个 voter 输出完全相同的 case 数：`8880`
- 两个 voter 输出不同的 case 数：`1120`
- `full_32bit_voter` 更接近 `healthy_out` 的 case 数：`1120`
- `segmented_error_tolerant_voter` 更接近 `healthy_out` 的 case 数：`0`
- 输出不同但绝对误差相同的 `tie_cases`：`0`
- 分场景摘要：
- `r0-r1 close`: full_MAE=`0.000`，segmented_MAE=`0.000`，different_output_cases=`0`，full_better=`0`，segmented_better=`0`。
- `r0-r2 close`: full_MAE=`0.000`，segmented_MAE=`0.000`，different_output_cases=`0`，full_better=`0`，segmented_better=`0`。
- `r1-r2 close / r0 outlier`: full_MAE=`525.197`，segmented_MAE=`525.197`，different_output_cases=`0`，full_better=`0`，segmented_better=`0`。
- `r1-r2 boundary close`: full_MAE=`58860.645`，segmented_MAE=`132628.082`，different_output_cases=`1120`，full_better=`1120`，segmented_better=`0`。
- `fully unrelated random`: full_MAE=`0.000`，segmented_MAE=`0.000`，different_output_cases=`0`，full_better=`0`，segmented_better=`0`。

## 6. 限制说明

- 本实验是 `host-side behavioral model, not RTL simulation`，不是 `RTL` 实测。
- 这里比较的是固定输入分布下的输出误差趋势，不能直接替代后续故障注入、时序、面积或整机程序级实验。
- `boundary_hits` 只对 `segmented_error_tolerant_voter` 有定义；`full_32bit_voter` 该字段固定为 `0`。

## 7. 论文可用结论段

在基于 10000 组伪随机输入的 host-side behavioral model 评估中，`full_32bit_voter` 的 `MAE=11877.169`，低于 `segmented_error_tolerant_voter` 的 `MAE=26630.656`。 两种 voter 共有 `8880` 个 case 输出完全一致，另有 `1120` 个 case 输出不同，其中 `full_32bit_voter` 更优 `1120` 个，`segmented_error_tolerant_voter` 更优 `0` 个。与此同时，`segmented_error_tolerant_voter` 在本轮评估中记录到 `boundary_hits=2020`，说明其会以不同方式接受 approximate lane 的 boundary-close 结果。因此，可以谨慎写入论文的结论是：`full_32bit_voter` 与 `segmented_error_tolerant_voter` 的输出差异进一步说明，不同投票策略对近似 lane 结果的接受方式不同，后续需要结合可靠性实验和硬件开销共同确定默认表决器策略。需要强调的是，本节结果基于 `host-side behavioral model, not RTL simulation`，而非 RTL 实测。
