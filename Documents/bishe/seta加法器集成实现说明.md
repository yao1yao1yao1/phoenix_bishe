# SETA加法器集成实现说明

## 1. 本次实现目标

根据 [seta加法器集成.md](/home/zyao/phoeniX-main/seta加法器集成.md) 的要求，已在 `phoeniX` 的 `Arithmetic_Logic_Unit` 内部完成以下扩展：

1. 保留原有精确加法路径。
2. 保留原有近似加法器 CSA 路径。
3. 新增 `SETA` 近似加法器路径。
4. 通过 `alucsr` 在运行时完成加法器切换。
5. 对未选中的加法器进行输入门控，降低无效翻转。


## 2. CSR 选择规则

当前 `alucsr` 的加法器选择规则为：

1. `alucsr[0] = 0`：强制使用精确加法器
2. `alucsr[0] = 1 && alucsr[2:1] = 2'b00`：使用原近似加法器 CSA
3. `alucsr[0] = 1 && alucsr[2:1] = 2'b01`：使用 SETA 加法器
4. `alucsr[0] = 1 && alucsr[2:1] = 2'b10`：进入 ATMR 三路冗余加法模式
5. `alucsr[0] = 1 && alucsr[2:1] = 2'b11`：保留编码，当前回退到精确加法器


## 3. 代码修改位置

主要修改文件：

1. [Arithmetic_Logic_Unit.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v)
2. [Arithmetic_Logic_Unit_SETA_Testbench.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit_SETA_Testbench.v)


## 4. SETA 模块实现说明

新增模块名：

1. `seta_adder`

参数：

1. `WIDTH`
2. `APPROX_WIDTH`
3. `TRIGGER_BIT`

实现策略如下：

1. 低位近似区默认采用 `OR` 运算。
2. 论文对低位检测比特 `i = 3~7` 做了系统性分析，并指出 `i = 7` 时功耗-NMED 乘积 `PNP` 最优，因此本文最终实现固定采用 `TRIGGER_BIT = 7`。
3. 若该触发位满足 `A[i] = B[i] = 1`，则 `i` 以下的更低位统一灌成 `1`。
4. 触发位的 `AND` 检测结果作为高位精确区的简化进位估计。
5. 高位区使用精确加法。

该实现现在更贴近论文《Approximate adder design with simplified lower-part approximation》中“单触发位 `i`”的 SETA 结构，不再使用旧版本里“对所有更高位做 OR 归约”的 lower-fill 生成方式；同时单路 `SETA` 与 `ATMR` 中复用的 `SETA` lane 都统一采用最终参数 `i = 7`。


## 5. 低功耗门控策略

为了避免三个加法器同时翻转，ALU 内部新增了：

1. `accurate_enable`
2. `approx_enable`
3. `seta_enable`

当某条路径未被选中时，其输入会被强制置零，因此不会持续响应 `adder_input_1/2` 的变化。


## 6. 验证方式

新增独立 testbench：

1. [Arithmetic_Logic_Unit_SETA_Testbench.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit_SETA_Testbench.v)

覆盖场景：

1. `alucsr = 0`：精确加法
2. `alucsr = 1, select = 00`：原近似加法器 CSA
3. `alucsr = 1, select = 01`：SETA 加法器

测试输入：

1. `a = 32'h0000FFFF`
2. `b = 32'h00000001`

其中：

1. 精确结果应为 `32'h00010000`
2. `SETA` 在该输入上会表现出低位近似误差
3. 由于 `bit[7]` 不会触发进位预测，该向量仍能清楚展示论文式 `i = 7` SETA 的近似特征
4. testbench 还额外加入了 `a = 0x80, b = 0x80` 的触发向量，用于直接验证最终设计参数 `i = 7` 的 lower-fill 与 carry-estimate 行为

运行命令：

```bash
iverilog -IModules -o /tmp/seta_tb.vvp Modules/Arithmetic_Logic_Unit_SETA_Testbench.v
vvp /tmp/seta_tb.vvp
```

波形文件：

1. `Arithmetic_Logic_Unit_SETA_Testbench.vcd`

波形中建议重点观察：

1. `control_status_register[2:0]`
2. `dut.accurate_result`
3. `dut.approx_result`
4. `dut.seta_result`
5. `alu_output`
6. `dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.trigger_pair_detect`
7. `dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.lower_fill_mask`
