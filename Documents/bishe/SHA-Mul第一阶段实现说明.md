# SHA-Mul 第一阶段实现说明

## 1. 修改了哪些文件

- `Modules/Multiplier_Unit.v`
  - 在乘法单元内部新增 SHA-Mul 近似乘法路径。
  - 将原 `GENERATE_CIRCUIT_2` 槽位由 `sample_multiplier` 替换为 `sha_mul`。
  - 修正第二路乘法器结果、忙信号、使能信号不能继续连接到 0 号乘法器的问题。
  - 为 SHA-Mul 增加未选中输入门控，未选中时输入为 0、输出为确定 0。
  - 为准确模式、未实现槽位回退、以及 SHA 选择下的高位乘法指令增加精确结果旁路，避免未驱动路径产生 `x/z` 污染。

- `Modules/Multiplier_Unit_SHA_Testbench.v`
  - 新增 SHA-Mul 集成 testbench。
  - 覆盖指定 5 组输入，并打印 exact result、sha result、error。
  - 额外检查 `MULH`、`MULHSU`、`MULHU` 在 SHA-Mul 被选择时仍保持精确高 32 位结果。

- `Documents/bishe/SHA-Mul第一阶段实现说明.md`
  - 记录本阶段修改内容、CSR 配置、指令行为和验证命令。

## 2. 新增了哪些模块

- `sha_mul`
  - 位置：`Modules/Multiplier_Unit.v`
  - 含义：SETA-HF assisted approximate multiplier。
  - 接口：

```verilog
module sha_mul #(
    parameter WIDTH = 32,
    parameter K = 8
)(
    input  wire        clk,
    input  wire        enable,
    input  wire [31:0] Operand_1,
    input  wire [31:0] Operand_2,
    output reg  [63:0] Result,
    output reg         Busy
);
```

初版固定采用 `K = 8` 的低 8 位 half-fill。`enable = 0` 时 `Result = 64'b0`、`Busy = 1'b0`，不输出高阻态。

## 3. mulcsr 如何配置才能启用 SHA-Mul

启用 SHA-Mul 需要：

```text
mulcsr[0]   = 1'b1
mulcsr[2:1] = 2'b01
```

常用配置值为：

```text
mulcsr = 32'h0000_0003
```

保留配置：

- `mulcsr[0] = 0`：准确模式，使用精确结果。
- `mulcsr[0] = 1, mulcsr[2:1] = 2'b00`：保留原 `Approximate_Accuracy_Controllable_Multiplier` 作为 phoeniX 原始近似乘法器基线。
- `mulcsr[0] = 1, mulcsr[2:1] = 2'b10/2'b11`：ATMR 暂未实现，当前安全回退到精确结果，避免未生成路径污染输出。

## 4. 哪些指令走近似，哪些指令仍保持精确

- `MUL`：
  - 当 `mulcsr[0] = 1` 且 `mulcsr[2:1] = 2'b01` 时，低 32 位结果来自 SHA-Mul。

- `MULH`、`MULHU`、`MULHSU`：
  - 即使 `mulcsr` 选择 SHA-Mul，也保持精确乘法结果。
  - 这样避免高 32 位近似误差破坏 RISC-V M 扩展高位乘法语义。

## 5. 运行 testbench 的命令和预期输出说明

运行命令：

```bash
iverilog -IModules -o /tmp/mul_sha_tb.vvp Modules/Multiplier_Unit_SHA_Testbench.v
vvp /tmp/mul_sha_tb.vvp
```

预期输出包含 5 组 `MUL` 输入的对比信息：

```text
exact64=... exact32=... sha32=... error=...
```

当前仿真的典型输出特征：

- `3 * 5`：SHA-Mul 输出 `0x00001000`，与精确低 32 位 `0x0000000f` 存在误差。
- `0x00010000 * 0x00010000`：低 32 位同为 `0x00000000`。
- `0x000000FF * 0x000000FF`：SHA-Mul 输出 `0x00009000`，与精确低 32 位 `0x0000fe01` 存在误差。
- `0x12345678 * 0x00000013`：SHA-Mul 输出 `0x8d159000`，与精确低 32 位 `0x59e26ae8` 存在误差。
- `0xFFFFFFFF * 0x00000002`：SHA-Mul 输出 `0xfffff000`，与精确低 32 位 `0xfffffffe` 存在误差。

testbench 最后还会打印高位乘法精确性检查：

```text
MULH with SHA select: high32=0xffffffff expected=0xffffffff
MULHSU with SHA select: high32=0xffffffff expected=0xffffffff
MULHU with SHA select: high32=0x00000001 expected=0x00000001
Multiplier_Unit SHA-Mul testbench passed.
```
