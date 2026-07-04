# ATMR架构与投票器设计说明

## 1. 实现目标与开题报告对应关系

结合《开题报告周瑶251023.docx》中对 ATMR 的要求，本次在 `phoeniX` 的 `ALU` 中完成了以下实现：

1. 在 `Arithmetic_Logic_Unit` 内新增 `ATMR` 模式，支持三路加法单元并行工作。
2. 为三条冗余 lane 分别提供可配置的电路选择能力，支持 `accurate`、`CSA`、`SETA` 三类加法路径。
3. 新增可配置多数表决器，在“精确多数优先”的基础上，引入“阈值内一致”的近似投票机制。
4. 通过 `alucsr` 的保留位与误差控制位完成 ATMR 模式切换、lane 选择、参考 lane 选择、strict 模式和阈值设置。
5. 保留原有单路精确 / CSA / SETA 选择方式，保证旧路径不回归。

这对应开题报告中以下几项关键要求：

1. 在执行引擎特别是 `ALU` 中集成 `ATMR` 架构。
2. 设计“可处理近似结果”的多数表决器。
3. 利用 `alucsr` 的 `Custom Field` 与 `Error Control Bits` 完成运行时配置。
4. 支持“一个精确加法器 + 两个近似加法器”以及 “F-ATMR（三个近似模块）” 两类实验形态。


## 2. RTL 修改位置

本次实现的核心文件如下：

1. `Modules/Arithmetic_Logic_Unit.v`
2. `Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v`
3. `phoeniX.v`
4. `Modules/README.md`

其中：

1. `Arithmetic_Logic_Unit.v` 中新增了 `ALU_CIRCUIT_ATMR`、`atmr_adder_lane` 和 `atmr_majority_voter`。
2. `phoeniX.v` 中默认打开了 ALU 的 `GENERATE_CIRCUIT_2` 与 `GENERATE_CIRCUIT_3`，使 `SETA` 与 `ATMR` 在整机顶层真正可用。
3. `Arithmetic_Logic_Unit_ATMR_Testbench.v` 用于验证 ATMR 的混合精确/近似表决、strict 模式与 F-ATMR 形式。


## 3. ATMR 微架构

### 3.1 数据通路

`ATMR` 模式由 `alucsr[2:1] = 2'b10` 使能。进入该模式后，`ADD/ADDI/SUB` 的输入会同时送入 3 条冗余 lane：

1. `lane 0`
2. `lane 1`
3. `lane 2`

每条 lane 都由 `atmr_adder_lane` 封装，并可独立选择以下电路：

1. `00`：精确加法器 `accurate_adder`
2. `01`：原有 `CSA` 近似加法器
3. `10`：`SETA` 近似加法器
4. `11`：保留，当前回退到精确加法器

其中 `SETA` lane 复用单路 `SETA` 的最终实现参数：论文对低位检测位 `i = 3~7` 的系统分析表明 `i = 7` 时 `PNP` 最优，因此当前单路 `SETA` 与 `ATMR` 中的 `SETA` lane 都固定采用 `i = 7`。

对 `SUB` 指令，仍沿用原有 `~operand_2 + c_in` 的处理方式，因此 `ATMR` 与原 ALU 的 `ADD/SUB` 编码兼容。

### 3.2 门控策略

为了避免三路冗余结构在非 `ATMR` 模式下持续翻转：

1. 单路 `accurate / CSA / SETA` 仍按原逻辑输入门控。
2. `ATMR` 三条 lane 只有在 `adder_enable && approximate_mode && alucsr[2:1] == 2'b10` 时才接收真实输入。
3. 其他情况下 `ATMR` lane 输入被置零。


## 4. 投票器设计

### 4.1 设计原则

`atmr_majority_voter` 的设计遵循开题报告中的两个核心思想：

1. 优先屏蔽单模块错误或单模块近似偏差。
2. 当不存在精确相等的多数时，允许通过“阈值内一致”来识别接近的结果。

### 4.2 投票优先级

当前投票器的优先级如下：

1. 如果三路结果中有任意两路完全相等，则直接输出这一路的多数值。
2. 若开启 `strict` 模式，且没有形成精确多数，则直接回退到参考 lane。
3. 若未开启 `strict`，并且参考 lane 与其他任一路结果的差值不超过阈值，则输出参考 lane。
4. 若存在其他“阈值内接近”的结果对，但不包含参考 lane，则输出三路结果的有符号中位值，以压制离群值。
5. 若三路结果都不接近，但系统中仍存在精确 lane，则回退到精确 lane。
6. 若为 F-ATMR 且没有精确 lane，则回退到三路结果的中位值。

### 4.2.1 分段误差容忍表决扩展

在保留上述完整 `32` 位表决器的基础上，当前实现新增了可选 `segmented voter` 模式，主要面向 `SETA` 默认低 `8` 位近似、高 `[31:8]` 位精确的结构。

其一致性定义为：

1. `high_equal(i,j) = (R_i[31:8] == R_j[31:8])`
2. `low_close(i,j) = abs(R_i[7:0] - R_j[7:0]) <= T_low`
3. `seg_agree(i,j) = high_equal(i,j) && low_close(i,j)`

因此，分段表决器不会只因为低 `8` 位接近就接受两路结果；只要高位不一致，就优先回退参考 lane 或精确 lane。该扩展用于验证“低位误差可容忍、高位偏移需拒绝”的结构感知投票思想。`segmented_voter_enable = 0` 时，原完整 `32` 位 voter 行为保持不变。

后续曾探索 `boundary_close`、`hybrid_guarded` 和 `guard_for_full` 等优化分支，但最终论文主线回退到最简原始分段表决器。这样做的原因是：原始 segmented voter 最容易解释、组合逻辑最少，也更符合“低开销结构感知可选 voter”的定位。

在此基础上，当前工程还保留了一个低面积优先的探索参数 `ATMR_SEGMENTED_LIGHT_WRAP_ENABLE`。该参数不改变 CSR 编码，也不恢复完整 `32` 位差值兜底，只在高位相邻且低位处于 `0xFF/0x00` 边界窗口时接受跨段小误差，例如 `0x00000100` 与 `0x000000FF`。该探索用于说明原始分段表决器的可优化方向，默认 full voter 与原始 segmented voter 行为均保持不变。

### 4.3 参考 lane 与 strict 模式

投票器支持两类参考 lane 配置：

1. 显式选择 `lane 0 / lane 1 / lane 2`
2. 自动选择第一条精确 lane

其中：

1. `strict = 1` 适合做“保守可靠性”实验，即不允许使用阈值近似一致，只接受精确多数，否则回退参考 lane。
2. `strict = 0` 适合做“容错近似”实验，即允许参考 lane 与其他结果在阈值内视作“有效一致”。


## 5. CSR 位域定义

当 `alucsr[2:1] != 2'b10` 时，ALU 仍保持原有含义：

1. `alucsr = 0`：精确加法
2. `alucsr[0] = 1, alucsr[2:1] = 00`：单路 `CSA`
3. `alucsr[0] = 1, alucsr[2:1] = 01`：单路 `SETA`

当 `alucsr[2:1] = 2'b10` 时，位域重新解释为：

1. `alucsr[4:3]`：`lane 0` 电路选择
2. `alucsr[6:5]`：`lane 1` 电路选择
3. `alucsr[8:7]`：`lane 2` 电路选择
4. `alucsr[10:9]`：投票器参考 lane 选择，`11` 表示自动选择第一条精确 lane
5. `alucsr[11]`：`strict` 比较模式
6. `alucsr[12]`：分段表决器使能位，`0` 表示完整 `32` 位 voter，`1` 表示 segmented voter
7. `alucsr[15:13]`：分段低位阈值编码预留位，本文实验固定 `T_low = 8`
8. `alucsr[23:16]`：完整 `32` 位投票阈值
9. `alucsr[31:24]`：ATMR 中 `CSA` lane 共用的误差控制字段

说明：

1. `ATMR` 相关 `CSR` 位域当前只配置 lane 类型、参考 lane 和阈值，不再单独暴露 `SETA` 的触发位。
2. 所有 `SETA` lane 默认共享论文最终采用的固定参数 `i = 7`，以保证单路 `SETA`、`ATMR` 和后续论文表述的一致性。
3. 分段表决器为可选扩展，默认关闭，因此不会影响既有完整 `32` 位 voter 回归结果。
4. 本论文实验固定 `T_low = 8`，不通过扫描低位阈值提升图像指标。

### 5.1 已验证的 CSR 示例

1. `0x00040605`
   含义：`ATMR`，`lane0=accurate`，`lane1=accurate`，`lane2=SETA`，自动参考精确 lane，阈值 `4`

2. `0xFF080725`
   含义：`ATMR`，`lane0=accurate`，`lane1=CSA`，`lane2=SETA`，自动参考精确 lane，阈值 `8`，`CSA` 使用保守误差控制 `0xFF`

3. `0x00080725`
   含义：`ATMR`，`lane0=accurate`，`lane1=CSA`，`lane2=SETA`，自动参考精确 lane，阈值 `8`，`CSA` 使用激进误差控制 `0x00`


## 6. 验证结果

### 6.1 单元级验证

新增 `Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v`，覆盖以下场景：

1. 精确模式输出正确。
2. `ATMR` 下 “2 路精确 + 1 路 SETA” 能形成精确多数表决。
3. `ATMR` 下 “1 路精确 + 1 路 CSA + 1 路 SETA” 能搜索到一个无精确多数但满足阈值参考投票的输入向量。
4. `strict` 模式下，无精确多数时回退到参考精确 lane。
5. `F-ATMR` 形式下，三路近似 lane 可以完成多数投票。

运行命令：

```bash
iverilog -IModules -o /tmp/alu_atmr_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v
vvp /tmp/alu_atmr_tb.vvp
```

结果：

```text
ATMR integration test passed.
```

波形文件：

1. `Arithmetic_Logic_Unit_ATMR_Testbench.vcd`

### 6.2 整机精确回归

在默认 `alucsr=0` 的情况下，整机回归保持不变：

1. 日志目录：`test_logs/20260418_atmr_exact/`
2. 汇总文件：`test_logs/20260418_atmr_exact/summary.txt`
3. 结果：`7 PASS / 0 FAIL / 2 SKIP`

说明：

1. 这证明即便顶层默认综合进 `SETA` 与 `ATMR` 电路，未启用时也不会破坏原始精确执行路径。

### 6.3 整机 ATMR 冒烟回归

使用 `alucsr = 0xFF080725` 的保守 ATMR 配置进行整机回归：

1. 日志目录：`test_logs/20260418_atmr_safe/`
2. 汇总文件：`test_logs/20260418_atmr_safe/summary.txt`
3. 结果：`7 PASS / 0 FAIL / 2 SKIP`

这说明：

1. `ATMR` 模式已经不仅存在于独立 testbench 中，而是已经真正接入了整机 `phoeniX` 顶层。
2. “`1` 路精确 + `CSA(保守)` + `SETA` + 阈值投票”的组合可以在当前程序集上维持稳定执行。

### 6.4 单程序对照

对 `bubble_sort` 程序进行单独验证时：

1. `alucsr = 0x00040605`（`2` 路精确 + `1` 路 SETA）可正常完成。
2. `alucsr = 0xFF080725`（`1` 路精确 + `CSA(保守)` + `SETA`）可正常完成。
3. 两种配置下都在 `37820` 周期完成排序并输出正确结果。

与此前精确路径 `37818` 周期相比：

1. 当前 ATMR 保护逻辑引入了极小的运行时扰动。
2. 这种扰动没有影响程序结果正确性。

### 6.5 故障注入验证

为了验证 `ATMR` 是否真正具备单模块故障屏蔽能力，本次新增了：

1. `Modules/Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v`

该 testbench 采用的故障模型是：

1. 在 `ATMR` 三条 lane 的输出线上，使用 `force/release` 注入单次瞬态位翻转。
2. 故障位置位于投票器输入端之前，因此可以直接观察投票器对单 lane 错误的屏蔽能力。
3. 这属于组合输出级的瞬态故障注入，适合验证多数表决和阈值投票本身是否有效。

运行命令：

```bash
iverilog -IModules -o /tmp/alu_atmr_fault_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v
vvp /tmp/alu_atmr_fault_tb.vvp
```

结果摘要如下：

1. `3` 个精确 lane 的基线 `TMR` 场景下，分别对 `lane0/lane1/lane2` 注入单路位翻转，最终投票结果均保持正确。
2. `1` 个精确 lane + `CSA` + `SETA` 的 `ATMR` 场景下，自动搜索到安全共识向量 `a = 1, b = 2`，对任意单 lane 注入位翻转后，最终投票结果仍保持精确值 `3`。
3. `F-ATMR` 场景下，自动搜索到共识向量 `a = 1, b = 2`，三路近似 lane 中任意一路发生瞬态位翻转时，多数投票仍输出精确值 `3`。
4. 负对照实验中，对两条 lane 同时注入相同错误值，投票结果被拉到错误值，说明当前验证确实能区分“单故障可屏蔽”和“双故障超出设计假设”两类情况。

testbench 的输出结论为：

```text
ATMR fault injection test passed.
```

波形文件：

1. `Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.vcd`

这一组结果说明：

1. 目前实现的 `ATMR` 投票器已经可以有效屏蔽单 lane 瞬态输出故障。
2. 在“一个精确 + 两个近似”与 `F-ATMR` 两类结构下，只要健康输出形成多数，故障注入后的最终结果仍可保持正确。
3. 当前验证同时说明系统的容错边界仍然遵循经典多数表决假设，即不能保证屏蔽双 lane 同时故障。


## 7. 当前结论

目前已经完成了 ATMR 的第一版可运行实现，具备以下意义：

1. 从“单个可切换近似加法器”扩展到了“三路冗余 + 投票器”的架构级实现。
2. `alucsr` 现在已经能表达精确模式、单路近似模式和 `ATMR` 模式。
3. 投票器已经具备“精确多数”“strict 回退”“阈值感知”三类决策路径。
4. 已完成单 lane 故障注入验证，并确认投票器能够屏蔽单模块瞬态错误。
5. 已能支持后续更深入的 PSNR/应用级质量评估以及 F-ATMR 进一步实验。

同时也要注意：

1. 若 `CSA` 误差控制过于激进，例如 `0x00080725` 这类配置，整机程序的稳定性会显著下降。
2. 当前故障注入验证的是“组合输出级单 lane 瞬态错误”，还没有覆盖时序单元、状态保持节点或跨周期故障传播。
3. 因此后续做可靠性/性能实验时，建议把“lane 组合”和“误差控制强度”分开扫描，而不是只调阈值。


## 8. 后续建议

下一步最值得继续做的三件事是：

1. 将现有单 lane 软错误注入扩展成批量扫描，统计不同 lane 组合和故障位位置下的屏蔽率。
2. 将故障注入从输出线扩展到寄存器/状态节点，进一步逼近真实 `SEU` 场景。
3. 为 `ATMR` 输出补充应用级指标，如图像滤波 PSNR、误差热图和程序完成率。
4. 将 `CSA` 与 `SETA` 的误差模型做更系统的组合扫描，筛选“稳定性更高”的 `1 精确 + 2 近似` 配置。
