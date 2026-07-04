# 5.4.1 故障注入模型

## 1. 故障注入位置

本实验在 ATMR 三条 lane 的组合输出进入 voter 之前进行故障注入，注入对象为 `lane_0_result`、`lane_1_result`、`lane_2_result` 或等价组合结果信号。注入位置位于 lane 内部加法器之后、voter 之前，因此模拟的是组合输出级瞬态故障，而不是修改 lane 内部加法器结构。

## 2. 注入方式

本轮对比 testbench 采用结果值直接替换的 host-side fault vector 方式，对两类 voter 施加完全相同的 healthy lane 值、faulty lane 值、lane 配置和阈值设置。该方式等效于在 voter 输入端实施 `force/release` 风格的瞬态扰动，但不改变核心 RTL 功能逻辑。

## 3. 故障类型定义

| 故障类型 | 注入位置 | 注入方式 | 目标 | 是否属于设计边界 |
| --- | --- | --- | --- | --- |
| low_small_fault | lane result output before voter | single-lane value perturbation: +/-1, +/-2, +/-4, +/-8 | check tolerance to low-byte small perturbations under equal high bits | No |
| low_large_fault | lane result output before voter | single-lane low-byte jump: 32, 64, 128, 255 | check rejection of large low-byte deviations | No |
| high_bit_fault | lane result output before voter | single-lane flip at bit[8]/[12]/[16]/[24]/[31] | check rejection of high-bit or upper-byte corruption | No |
| low_same_high_diff | lane result output before voter | same or close low byte with mismatched high byte | check whether low-byte similarity can incorrectly hide high-byte errors | No |
| high_same_low_large | lane result output before voter | same high byte with large low-byte deviation | check rejection of low-byte large bias under matched high bits | No |
| boundary_small_diff | lane result output before voter | cross bit[7]/bit[8] boundary but keep full-value difference small | check boundary_seg_agree style acceptance for wrap-around close values | No |
| exact_lane_high_outlier / exact_lane_low_outlier | accurate lane result before voter | force accurate lane to high-side or low-side outlier while approximate pair stays close | check exact_lane_outlier protection and median fallback behavior | No |
| double_lane_same_fault | two lane results before voter | inject same wrong value into two lanes | negative control for majority-voting theoretical boundary | Yes |

## 4. 单故障与双故障口径

本文设计目标主要针对单 lane 故障屏蔽，因此 `low_small_fault`、`low_large_fault`、`high_bit_fault`、`low_same_high_diff`、`high_same_low_large`、`boundary_small_diff` 以及 `exact_lane_high_outlier` / `exact_lane_low_outlier` 均纳入单故障主结论。`double_lane_same_fault` 仅作为负对照和理论边界说明，不计入单故障屏蔽率主结论，也不被解释为设计失败。

## 5. 论文可用表述

在可靠性评估中，本文将故障注入位置设置在 ATMR 三条 lane 的输出进入 voter 之前，以模拟组合输出级瞬态故障。实验采用单 lane 故障为主、双 lane 同错为负对照的注入模型，并分别覆盖低位小扰动、低位大偏差、高位翻转、低位相同但高位不同、跨 bit[7]/bit[8] 边界小差异以及精确 lane 离群等场景。该建模方式能够在不修改核心 RTL 功能逻辑的前提下，对 voter 的单故障屏蔽能力、结构感知判决能力及其理论边界进行对比分析。
