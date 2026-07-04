`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_SETA_Testbench;

    reg  [ 6 : 0] opcode;
    reg  [ 2 : 0] funct3;
    reg  [ 6 : 0] funct7;
    reg  [31 : 0] control_status_register;
    reg  [31 : 0] rs1;
    reg  [31 : 0] rs2;
    reg  [31 : 0] immediate;

    wire [31 : 0] alu_output;

    Arithmetic_Logic_Unit
    #(
        .GENERATE_CIRCUIT_1(1),
        .GENERATE_CIRCUIT_2(1),
        .SETA_TRIGGER_BIT(7)
    )
    dut
    (
        .opcode                 (   opcode                   ),
        .funct3                 (   funct3                   ),
        .funct7                 (   funct7                   ),
        .control_status_register(   control_status_register  ),
        .rs1                    (   rs1                      ),
        .rs2                    (   rs2                      ),
        .immediate              (   immediate                ),
        .alu_output             (   alu_output               )
    );

    localparam [31 : 0] TEST_A = 32'h0000_FFFF;
    localparam [31 : 0] TEST_B = 32'h0000_0001;
    localparam [31 : 0] EXACT_SUM = 32'h0001_0000;
    localparam [31 : 0] TRIGGER_TEST_A = 32'h0000_0080;
    localparam [31 : 0] TRIGGER_TEST_B = 32'h0000_0080;
    localparam [31 : 0] TRIGGER_TEST_SETA_SUM = 32'h0000_01FF;

    task run_mode_check;
        input [255 : 0] scenario_name;
        input [31 : 0] csr_value;
        input          must_match_exact;
        input          must_differ_from_exact;
        begin
            control_status_register = csr_value;
            #1;

            $display("[%0s] csr=0x%08h accurate=0x%08h approx=0x%08h seta=0x%08h alu=0x%08h",
                     scenario_name,
                     control_status_register,
                     dut.accurate_result,
                     dut.approx_result,
                     dut.seta_result,
                     alu_output);

            if (must_match_exact && (alu_output !== EXACT_SUM))
            begin
                $display("ERROR: %0s should match exact sum 0x%08h", scenario_name, EXACT_SUM);
                $finish_and_return(1);
            end

            if (must_differ_from_exact && (alu_output === EXACT_SUM))
            begin
                $display("ERROR: %0s should demonstrate approximation for the selected vector", scenario_name);
                $finish_and_return(1);
            end
        end
    endtask

    initial
    begin
        // 波形中重点关注以下信号：
        // 1. control_status_register[2:0]：模式与电路选择
        // 2. dut.accurate_result / dut.approx_result / dut.seta_result：三个加法器输出
        // 3. alu_output：最终多路选择结果
        $dumpfile("Arithmetic_Logic_Unit_SETA_Testbench.vcd");
        $dumpvars(0, Arithmetic_Logic_Unit_SETA_Testbench);

        opcode   = `OP;
        funct3   = `ADDSUB;
        funct7   = `ADD;
        rs1      = TEST_A;
        rs2      = TEST_B;
        immediate = 32'd0;

        run_mode_check("accurate_adder", 32'h0000_0000, 1'b1, 1'b0);
        if (dut.accurate_result !== EXACT_SUM)
        begin
            $display("ERROR: accurate_result internal path is incorrect in accurate mode.");
            $finish_and_return(1);
        end

        run_mode_check("approx_csa",     32'h0000_0001, 1'b0, 1'b0);
        run_mode_check("seta_adder",     32'h0000_0003, 1'b0, 1'b1);

        if (dut.seta_result === EXACT_SUM)
        begin
            $display("ERROR: seta_result did not show the expected low-part approximation.");
            $finish_and_return(1);
        end

        // 明确验证最终采用的触发位 i = 7：
        // 当 bit[7] 同时为 1 时，应触发 simplified carry estimate 和 lower-fill 行为。
        rs1 = TRIGGER_TEST_A;
        rs2 = TRIGGER_TEST_B;
        control_status_register = 32'h0000_0003;
        #1;

        $display("[seta_trigger_i7] csr=0x%08h trigger=%0d lower_fill=0x%02h seta=0x%08h alu=0x%08h",
                 control_status_register,
                 dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.trigger_pair_detect,
                 dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.lower_fill_mask,
                 dut.seta_result,
                 alu_output);

        if (dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.trigger_pair_detect !== 1'b1)
        begin
            $display("ERROR: SETA trigger bit i=7 was not detected as expected.");
            $finish_and_return(1);
        end

        if (dut.seta_result !== TRIGGER_TEST_SETA_SUM || alu_output !== TRIGGER_TEST_SETA_SUM)
        begin
            $display("ERROR: SETA i=7 trigger behavior mismatch. expected=0x%08h actual=0x%08h",
                     TRIGGER_TEST_SETA_SUM,
                     alu_output);
            $finish_and_return(1);
        end

        $display("SETA integration test passed.");
        $finish_and_return(0);
    end
endmodule
