# SETA_AW8_T7_half_fill 固定模块实现说明

## 1. 为什么不直接使用 `seta_adder_optimized` 作为论文主实现

虽然仓库中已经存在可调参数版 [`seta_adder_optimized.v`](/home/zyao/phoeniX-main/Modules/seta_adder_optimized.v:1)，但它更适合做参数搜索和结构探索，不适合作为论文中的最终工程实现主模块，原因如下：

1. 参数较多，包括 `APPROX_WIDTH / TRIGGER_BIT / FILL_MODE / XOR_WIDTH / COMPENSATION`，论文表达复杂。
2. 读者不容易快速把握“最终到底实现的是哪一种 SETA 结构”。
3. 不利于做固定结构综合、固定结构验证和固定结构对比。
4. 作为工程实现候选，固定模块比“通用搜索器风格模块”更便于复现。

因此，本次新增一个独立、固定结构、可综合的模块 [`seta_adder_aw8_t7_half_fill.v`](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill.v:1)，专门对应论文里的工程候选点 `AW8_T7_half_fill`。

## 2. 为什么选择 `AW8_T7_half_fill`

当前 Python 搜索结果表明，在 `APPROX_WIDTH >= 8` 的约束下，`AW8_T7_half_fill` 是一个比较合适的硬件友好候选点。选择它的原因是：

1. 保持 `APPROX_WIDTH = 8`，没有把近似区缩小到偏离论文主线的 `AW < 8`。
2. 保持 `TRIGGER_BIT = 7`，与当前仓库已有的 SETA 主实现口径一致。
3. 使用 `half_fill`，避免 original `fill1` 触发后把低位大范围拉成 `1` 所带来的更强系统性偏置。
4. 低位基础逻辑仍是 `all_or`，硬件实现简单。
5. 不引入低位完整进位链。
6. 不引入运行时可调配置、复杂补偿、查表或乘法器。

因此，它更适合作为“在 `AW>=8` 约束下的固定结构 SETA 工程变体”来讨论，而不是继续把论文主实现建立在大量参数化选择之上。

## 3. 模块逻辑

新增模块接口为：

```verilog
module seta_adder_aw8_t7_half_fill (
    input  wire [31:0] a,
    input  wire [31:0] b,
    input  wire        cin,
    output wire [31:0] sum,
    output wire        cout
);
```

实现逻辑如下：

1. 低位近似区固定为 `bit[7:0]`。
2. 高位精确区固定为 `bit[31:8]`。
3. 低位基础输出采用：

```text
approx_base[k] = a[k] | b[k]
```

4. 触发位固定为 `T = 7`：

```text
trigger = a[7] & b[7]
```

5. `half_fill` 规则固定为：

```text
low_sum = approx_base
if (trigger) low_sum[6] = 1
```

也就是：

1. `bit[7]` 保持 `approx_base[7]`
2. 只有 `bit[6]` 被强制置 `1`
3. `bit[5:0]` 保持原始 `OR` 结果

6. 高位精确加法采用：

```text
high_sum = a[31:8] + b[31:8] + high_cin
```

7. 本次实现中：

```text
high_cin = trigger | cin
```

这样处理的原因是：

1. 低位近似区本身不进行完整进位传播。
2. `cin` 不能完全丢掉，否则 `SUB` 或 add-with-carry 风格输入会与 ALU 语义脱节。
3. 将 `cin` 合入高位边界估计，可以在不恢复低位完整 RCA 的前提下，让 `cin` 至少影响高位精确区。

8. 输出定义为：

```text
sum[7:0]   = low_sum
sum[31:8]  = high_sum[23:0]
cout       = high_sum[24]
```

## 4. 与 original SETA 的差别

当前仓库中的 original SETA 在 [`Arithmetic_Logic_Unit.v`](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:635) 中实现。它的核心特征是：

1. 低位基础逻辑为 `OR`
2. 触发位命中后，`TRIGGER_BIT` 以下更低位统一灌成 `1`
3. 高位使用触发位作为简化进位估计

而 `AW8_T7_half_fill` 的区别在于：

1. 触发后不再把 `bit[6:0]` 大范围灌成 `1`
2. 只把 `bit[6]` 单独拉高
3. 目标是减小 original `fill1` 风格 lower-fill 带来的强正偏置

因此它应被视为：

1. 基于 original SETA 的工程变体
2. 不是原论文中标准 SETA 的逐字复刻

## 5. 当前验证

本次新增了以下验证与对齐文件：

1. RTL 模块：
   [`seta_adder_aw8_t7_half_fill.v`](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill.v:1)
2. 独立 testbench：
   [`SETA_AW8_T7_Half_Fill_Testbench.v`](/home/zyao/phoeniX-main/Modules/SETA_AW8_T7_Half_Fill_Testbench.v:1)
3. Python 参考模型：
   [`seta_aw8_t7_half_fill_model.py`](/home/zyao/phoeniX-main/experiments/image_benchmarks/seta_aw8_t7_half_fill_model.py:1)

已完成的验证包括：

1. 基础功能测试
2. 触发位命中/未命中测试
3. 边界进位估计测试
4. `cin` 的 SUB-like 输入测试
5. `10000` 组随机输入与 testbench 内部 reference model 的逐项对齐
6. 与 original SETA 的随机统计对比
7. Python 模型自测

此外，ALU 侧还增加了最小侵入式宏接入：

1. 当不定义 `USE_SETA_AW8_T7_HALF_FILL` 时，单路 SETA 仍使用 original `seta_adder`
2. 当定义该宏时，ALU 的单路 SETA slot 会改为实例化固定模块

本次没有修改：

1. original `seta_adder`
2. `seta_adder_optimized`
3. ATMR voter 逻辑
4. segmented voter 逻辑

## 6. 是否接入 ALU

已接入，但采用最小侵入式宏控制，默认关闭。

接入位置在 [`Arithmetic_Logic_Unit.v`](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:358) 的 `Circuit 2`。

启用方式示例：

```bash
iverilog -DUSE_SETA_AW8_T7_HALF_FILL -IModules ...
```

默认不定义该宏时，原始行为保持不变，因此不会破坏现有单路 SETA 和 ATMR 回归。

## 7. 论文建议表述

建议在论文中这样表述：

> 本文在原始 SETA 结构基础上，进一步构建了一个固定参数、固定结构的工程变体 `AW8_T7_half_fill`。该变体保持低位近似区宽度为 8 bit，并固定使用触发位 `T=7`，在低位基础逻辑仍采用 `OR` 的前提下，将原始 SETA 触发后的强 lower-fill 简化为仅对 `bit[6]` 的稀疏填充，从而在不引入低位完整进位链的条件下，尝试减小原始 `fill1` 方案的系统性偏置。需要说明的是，`AW8_T7_half_fill` 应被视为面向本工程约束提出的 SETA 优化方向，而不应直接等同为原论文标准 SETA。当前实现的意义在于为 `AW>=8` 约束下的硬件友好 SETA 变体提供一个可综合、可验证、可接入 ALU 的固定候选点；其结果可用于支持“结构优化方向有效”这一结论，但不应直接宣称其已全面优于 `CSA aggressive`。
