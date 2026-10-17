`timescale 1 ns / 1 ns
`include "Multiplier_Unit.v"

module Multiplier_Unit_SHA_Testbench;

    localparam [31 : 0] CSR_EXACT  = 32'h0000_0000;
    localparam [31 : 0] CSR_SHA    = 32'h0000_0003;
    localparam [31 : 0] CSR_LPQ    = 32'h0000_0005;
    localparam [31 : 0] CSR_GC     = 32'h0000_0007;
    localparam [31 : 0] CSR_PL_EXACT    = 32'h0000_4007;
    localparam [31 : 0] CSR_PL_BALANCED = 32'h0002_4007;
    localparam [31 : 0] CSR_ADV_RESERVED = 32'h0000_8007;

    reg clk;
    reg [ 6 : 0] opcode;
    reg [ 6 : 0] funct7;
    reg [ 2 : 0] funct3;
    reg [31 : 0] control_status_register;
    reg [31 : 0] rs1;
    reg [31 : 0] rs2;

    wire multiplier_unit_busy;
    wire [31 : 0] multiplier_unit_output;

    Multiplier_Unit
    #(
        .GENERATE_CIRCUIT_1(1),
        .GENERATE_CIRCUIT_2(1),
        .GENERATE_CIRCUIT_3(1),
        .GENERATE_CIRCUIT_4(1)
    )
    dut
    (
        .clk(clk),
        .opcode(opcode),
        .funct7(funct7),
        .funct3(funct3),
        .control_status_register(control_status_register),
        .rs1(rs1),
        .rs2(rs2),
        .multiplier_unit_busy(multiplier_unit_busy),
        .multiplier_unit_output(multiplier_unit_output)
    );

    initial
    begin
        clk = 1'b0;
        forever #5 clk = ~clk;
    end

    task run_mul_mode;
        input [31 : 0] csr_value;
        input [31 : 0] operand_a;
        input [31 : 0] operand_b;
        output [31 : 0] observed;
        begin
            opcode = 7'b0000000;
            funct7 = 7'b0000000;
            funct3 = 3'b000;
            rs1 = 32'b0;
            rs2 = 32'b0;
            control_status_register = 32'h0000_0000;
            repeat (2) @(posedge clk);
            wait (dut.reset_enable_signals === 1'b0);

            opcode = `OP;
            funct7 = `MULDIV;
            funct3 = `MUL;
            rs1 = operand_a;
            rs2 = operand_b;
            control_status_register = csr_value;
            #1;
            observed = multiplier_unit_output;
        end
    endtask

    task run_vector;
        input [255 : 0] case_name;
        input [31 : 0] operand_a;
        input [31 : 0] operand_b;
        reg [31 : 0] exact_out;
        reg [31 : 0] sha_out;
        reg [31 : 0] lpq_out;
        reg [31 : 0] gc_out;
        reg [31 : 0] pl_exact_out;
        reg [31 : 0] pl_balanced_out;
        reg [63 : 0] exact_full;
        reg signed [63 : 0] error_value;
        reg signed [63 : 0] lpq_error_value;
        reg signed [63 : 0] gc_error_value;
        reg signed [63 : 0] pl_balanced_error_value;
        begin
            exact_full = {32'b0, operand_a} * {32'b0, operand_b};

            run_mul_mode(CSR_EXACT, operand_a, operand_b, exact_out);
            run_mul_mode(CSR_SHA,   operand_a, operand_b, sha_out);
            run_mul_mode(CSR_LPQ,   operand_a, operand_b, lpq_out);
            run_mul_mode(CSR_GC,    operand_a, operand_b, gc_out);
            run_mul_mode(CSR_PL_EXACT, operand_a, operand_b, pl_exact_out);
            run_mul_mode(CSR_PL_BALANCED, operand_a, operand_b, pl_balanced_out);

            error_value = {32'b0, sha_out} - {32'b0, exact_out};
            lpq_error_value = {32'b0, lpq_out} - {32'b0, exact_out};
            gc_error_value = {32'b0, gc_out} - {32'b0, exact_out};
            pl_balanced_error_value = {32'b0, pl_balanced_out} - {32'b0, exact_out};

            $display("%0s", case_name);
            $display("  rs1=0x%08h rs2=0x%08h", operand_a, operand_b);
            $display("  exact32=0x%08h threshold_sha32=0x%08h lpq_sha32=0x%08h phx_sap_gc32=0x%08h pl_exact32=0x%08h pl_balanced32=0x%08h threshold_error=%0d lpq_error=%0d gc_error=%0d pl_balanced_error=%0d",
                     exact_out, sha_out, lpq_out, gc_out, pl_exact_out, pl_balanced_out,
                     error_value, lpq_error_value, gc_error_value, pl_balanced_error_value);

            if (exact_out !== exact_full[31 : 0])
            begin
                $display("ERROR: exact mode mismatch, expected low32=0x%08h", exact_full[31 : 0]);
                $finish;
            end

            if ((^exact_out) === 1'bx)
            begin
                $display("ERROR: exact output contains x/z bits.");
                $finish;
            end

            if ((^sha_out) === 1'bx)
            begin
                $display("ERROR: SHA-Mul output contains x/z bits.");
                $finish;
            end

            if ((^lpq_out) === 1'bx)
            begin
                $display("ERROR: LPQ-SHA-Mul output contains x/z bits.");
                $finish;
            end

            if ((^gc_out) === 1'bx)
            begin
                $display("ERROR: PHX-SAP-GC output contains x/z bits.");
                $finish;
            end

            if ((^pl_exact_out) === 1'bx)
            begin
                $display("ERROR: PL-OPACT exact-profile output contains x/z bits.");
                $finish;
            end

            if ((^pl_balanced_out) === 1'bx)
            begin
                $display("ERROR: PL-OPACT balanced-profile output contains x/z bits.");
                $finish;
            end

            if (pl_exact_out !== exact_out)
            begin
                $display("ERROR: PL-OPACT exact profile mismatch, expected low32=0x%08h observed=0x%08h", exact_out, pl_exact_out);
                $finish;
            end

            if ((operand_a == 32'h0000_0003) && (operand_b == 32'h0000_0005) && (lpq_out !== exact_out))
            begin
                $display("ERROR: LPQ-SHA-Mul should preserve low-value 3*5 exactly.");
                $finish;
            end

            if ((operand_a == 32'h0000_0040) && (operand_b == 32'h0000_0040) && ((sha_out !== exact_out) || (lpq_out !== exact_out)))
            begin
                $display("ERROR: 64*64 should remain exact with threshold and LPQ SHA-Mul.");
                $finish;
            end
        end
    endtask

    task run_high_sha_selection_check;
        input [2 : 0] high_funct3;
        input [255 : 0] instr_name;
        input [31 : 0] csr_value;
        input [255 : 0] mode_name;
        input [31 : 0] expected_high;
        reg [31 : 0] observed_high;
        begin
            opcode = 7'b0000000;
            funct7 = 7'b0000000;
            funct3 = 3'b000;
            rs1 = 32'b0;
            rs2 = 32'b0;
            control_status_register = 32'h0000_0000;
            repeat (2) @(posedge clk);
            wait (dut.reset_enable_signals === 1'b0);

            opcode = `OP;
            funct7 = `MULDIV;
            funct3 = high_funct3;
            rs1 = 32'hFFFF_FFFF;
            rs2 = 32'h0000_0002;
            control_status_register = csr_value;
            #1;
            observed_high = multiplier_unit_output;
            $display("%0s with %0s select: high32=0x%08h expected=0x%08h", instr_name, mode_name, observed_high, expected_high);
            if ((^observed_high) === 1'bx)
            begin
                $display("ERROR: %0s output contains x/z bits in %0s mode.", instr_name, mode_name);
                $finish;
            end

            if (observed_high !== expected_high)
            begin
                $display("ERROR: %0s should stay exact when %0s is selected.", instr_name, mode_name);
                $finish;
            end
        end
    endtask

    task run_reserved_mode_check;
        input [31 : 0] csr_value;
        input [255 : 0] mode_name;
        reg [31 : 0] observed_low;
        reg [31 : 0] expected_low;
        begin
            expected_low = 32'h1234_5678 * 32'h0000_0013;
            run_mul_mode(csr_value, 32'h1234_5678, 32'h0000_0013, observed_low);
            $display("%0s reserved fallback: csr=0x%08h low32=0x%08h expected=0x%08h",
                     mode_name, csr_value, observed_low, expected_low);

            if ((^observed_low) === 1'bx)
            begin
                $display("ERROR: %0s reserved fallback contains x/z bits.", mode_name);
                $finish;
            end

            if (observed_low !== expected_low)
            begin
                $display("ERROR: %0s reserved fallback should use exact low32 result.", mode_name);
                $finish;
            end
        end
    endtask

    initial
    begin
        $dumpfile("Multiplier_Unit_SHA_Testbench.vcd");
        $dumpvars(0, Multiplier_Unit_SHA_Testbench);

        opcode = `OP;
        funct7 = `MULDIV;
        funct3 = `MUL;
        control_status_register = 32'h0000_0000;
        rs1 = 32'h0000_0000;
        rs2 = 32'h0000_0000;

        repeat (2) @(posedge clk);

        run_vector("case_1_x_1", 32'h0000_0001, 32'h0000_0001);
        run_vector("case_2_x_3", 32'h0000_0002, 32'h0000_0003);
        run_vector("case_3_x_5", 32'h0000_0003, 32'h0000_0005);
        run_vector("case_7_x_9", 32'h0000_0007, 32'h0000_0009);
        run_vector("case_15_x_15", 32'h0000_000f, 32'h0000_000f);
        run_vector("case_31_x_31", 32'h0000_001f, 32'h0000_001f);
        run_vector("case_63_x_63", 32'h0000_003f, 32'h0000_003f);
        run_vector("case_64_x_64", 32'h0000_0040, 32'h0000_0040);
        run_vector("case_127_x_127", 32'h0000_007f, 32'h0000_007f);
        run_vector("case_255_x_255", 32'h0000_00ff, 32'h0000_00ff);
        run_vector("case_0x00010000_x_0x00010000", 32'h0001_0000, 32'h0001_0000);
        run_vector("case_0x12345678_x_0x00000013", 32'h1234_5678, 32'h0000_0013);
        run_vector("case_0xFFFFFFFF_x_0x00000002", 32'hFFFF_FFFF, 32'h0000_0002);

        run_high_sha_selection_check(`MULH,   "MULH",   CSR_SHA, "Threshold SHA-MUL", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHSU, "MULHSU", CSR_SHA, "Threshold SHA-MUL", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHU,  "MULHU",  CSR_SHA, "Threshold SHA-MUL", 32'h0000_0001);
        run_high_sha_selection_check(`MULH,   "MULH",   CSR_LPQ, "LPQ-SHA-MUL", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHSU, "MULHSU", CSR_LPQ, "LPQ-SHA-MUL", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHU,  "MULHU",  CSR_LPQ, "LPQ-SHA-MUL", 32'h0000_0001);
        run_high_sha_selection_check(`MULH,   "MULH",   CSR_GC, "PHX-SAP-GC", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHSU, "MULHSU", CSR_GC, "PHX-SAP-GC", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHU,  "MULHU",  CSR_GC, "PHX-SAP-GC", 32'h0000_0001);
        run_high_sha_selection_check(`MULH,   "MULH",   CSR_PL_BALANCED, "PL-OPACT-SA64", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHSU, "MULHSU", CSR_PL_BALANCED, "PL-OPACT-SA64", 32'hFFFF_FFFF);
        run_high_sha_selection_check(`MULHU,  "MULHU",  CSR_PL_BALANCED, "PL-OPACT-SA64", 32'h0000_0001);
        run_reserved_mode_check(CSR_ADV_RESERVED, "advanced subdesign");

        $display("Multiplier_Unit SHA/LPQ/PHX-SAP-GC/PL-OPACT testbench passed.");
        $finish;
    end

endmodule
