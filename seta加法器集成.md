你是一名精通RISC-V处理器设计和Verilog的芯片架构工程师。 

我正在基于phoeniX RISC-V平台，对Arithmetic_Logic_Unit.v进行扩展，
目标是集成一个新的近似加法器SETA（Simplified Error Tolerant Adder），
并通过CSR控制实现以下功能：

1. 保留原有精确加法器（accurate adder）
2. 保留原有近似加法器（已有CSA）
3. 新增SETA加法器
4. 通过alucsr寄存器实现运行时切换

请基于phoeniX现有架构进行最小侵入式修改，保证：
- 不修改pipeline结构
- 不修改控制逻辑接口
- 仅在ALU内部扩展
请遵循phoeniX已有CSR设计规范：

alucsr字段定义如下：
- bit[0]：近似使能（1=approximate，0=accurate）
- bit[2:1]：电路选择（最多4个电路）

要求实现如下映射：

alucsr[0] = 0 → 强制使用精确加法器
alucsr[0] = 1 时：
    alucsr[2:1] = 00 → 原近似加法器（CSA）
    alucsr[2:1] = 01 → SETA加法器（新加）
    alucsr[2:1] = 10 → 保留
    alucsr[2:1] = 11 → 保留

请先实现一个独立的Verilog模块：

模块名：seta_adder
参数：
- WIDTH（默认32）
- APPROX_WIDTH（低位近似部分，例如8位）

接口：
input  [WIDTH-1:0] a
input  [WIDTH-1:0] b
output [WIDTH-1:0] sum

实现要求：
- 高位使用精确加法（Ripple Carry 或直接 +）
- 低位使用SETA近似逻辑（忽略进位或使用简化逻辑）
- 保证结构清晰，易于后续替换

请给出完整Verilog代码，并加中文注释说明：
- 哪部分是近似区
- 哪部分是精确区

请修改Arithmetic_Logic_Unit.v，实现以下功能：

1. 实例化三个加法器：
   - accurate_adder
   - approx_adder（已有）
   - seta_adder（新加）

2. 新增信号：
   wire [31:0] seta_result;

3. 在ALU内部增加多路选择逻辑：

伪代码如下：
if (alucsr[0] == 0)
    result = accurate_result;
else
    case(alucsr[2:1])
        2'b00: result = approx_result;
        2'b01: result = seta_result;
        default: result = accurate_result;
    endcase

4. 保持原有接口不变：
   alu_output 不变

5. 不允许修改：
   - opcode/funct3/funct7解析逻辑
   - pipeline接口
请额外优化设计：

- 对未选中的加法器增加“逻辑关闭”（通过enable信号控制输入为0）
- 避免所有加法器同时翻转，降低功耗

例如：
assign seta_enable = (alucsr[0] == 1 && alucsr[2:1] == 2'b01);

当未启用时输入置0
请生成一个简单testbench验证以下场景：

测试用例：

1. alucsr=0 → 精确加法
2. alucsr=1 + select=00 → 原近似
3. alucsr=1 + select=01 → SETA

输入：
a = 32'h0000FFFF
b = 32'h00000001

验证：
- 精确结果是否正确
- SETA低位是否存在误差

输出波形说明

代码要求：

- 使用Verilog-2001语法
- 所有信号命名清晰（snake_case）
- 所有模块加注释说明
- 不允许使用未定义信号
- 保证可综合（synthesizable）