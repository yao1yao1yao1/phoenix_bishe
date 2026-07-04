`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_SETA_HF_Search_Testbench;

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
    localparam [31 : 0] TRIGGER_TEST_SEARCH_SUM = 32'h0000_01C0;

    task expect_equal;
        input [255 : 0] scenario_name;
        input [31 : 0]  actual_value;
        input [31 : 0]  expected_value;
        begin
            if (actual_value !== expected_value)
            begin
                $display("ERROR: %0s expected 0x%08h, got 0x%08h", scenario_name, expected_value, actual_value);
                $finish_and_return(1);
            end
        end
    endtask

    task expect_true;
        input [255 : 0] scenario_name;
        input           condition;
        begin
            if (!condition)
            begin
                $display("ERROR: %0s", scenario_name);
                $finish_and_return(1);
            end
        end
    endtask

    initial
    begin
        $dumpfile("Arithmetic_Logic_Unit_SETA_HF_Search_Testbench.vcd");
        $dumpvars(0, Arithmetic_Logic_Unit_SETA_HF_Search_Testbench);

        opcode   = `OP;
        funct3   = `ADDSUB;
        funct7   = `ADD;
        rs1      = TEST_A;
        rs2      = TEST_B;
        immediate = 32'd0;

        control_status_register = 32'h0000_0000;
        #1;
        $display("[accurate_adder] csr=0x%08h accurate=0x%08h approx=0x%08h seta_hf=0x%08h alu=0x%08h",
                 control_status_register,
                 dut.accurate_result,
                 dut.approx_result,
                 dut.seta_result,
                 alu_output);
        expect_equal("accurate_adder exact path", alu_output, EXACT_SUM);

        control_status_register = 32'h0000_0001;
        #1;
        $display("[approx_csa] csr=0x%08h accurate=0x%08h approx=0x%08h seta_hf=0x%08h alu=0x%08h",
                 control_status_register,
                 dut.accurate_result,
                 dut.approx_result,
                 dut.seta_result,
                 alu_output);
        expect_true("approx_csa should drive approx result onto alu_output", alu_output == dut.approx_result);

        control_status_register = 32'h0000_0003;
        #1;
        $display("[seta_hf_search] csr=0x%08h accurate=0x%08h approx=0x%08h seta_hf=0x%08h alu=0x%08h",
                 control_status_register,
                 dut.accurate_result,
                 dut.approx_result,
                 dut.seta_result,
                 alu_output);
        expect_true("seta_hf_search should drive SETA-HF result onto alu_output", alu_output == dut.seta_result);
        expect_true("seta_hf_search should differ from exact for the selected vector", alu_output != EXACT_SUM);

        rs1 = TRIGGER_TEST_A;
        rs2 = TRIGGER_TEST_B;
        control_status_register = 32'h0000_0003;
        #1;
        $display("[seta_hf_search_trigger] csr=0x%08h trigger=%0d approx_base=0x%02h high_cin=%0d seta_hf=0x%08h alu=0x%08h",
                 control_status_register,
                 dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.trigger,
                 dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.approx_base,
                 dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.high_cin,
                 dut.seta_result,
                 alu_output);
        expect_true("SETA-HF-Search trigger should assert at bit7", dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2.seta_adder_circuit.trigger == 1'b1);
        expect_equal("SETA-HF-Search trigger behavior", alu_output, TRIGGER_TEST_SEARCH_SUM);

        $display("SETA-HF-Search ALU integration test passed.");
        $finish_and_return(0);
    end
endmodule
