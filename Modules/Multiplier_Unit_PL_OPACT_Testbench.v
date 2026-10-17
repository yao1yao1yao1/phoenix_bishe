`timescale 1 ns / 1 ns
`include "pl_opact_sa64.v"

module Multiplier_Unit_PL_OPACT_Testbench;

    reg clk;
    reg enable;
    reg low32_mode;
    reg [1 : 0] profile;
    reg [4 : 0] approx_width;
    reg [4 : 0] guard_width;
    reg [1 : 0] compensation_mode;
    reg [31 : 0] operand_1;
    reg [31 : 0] operand_2;

    wire [63 : 0] result;
    wire busy;

    integer random_index;
    reg [63 : 0] exact_full;

    pl_opact_sa64 dut
    (
        .clk(clk),
        .enable(enable),
        .Low32_Mode(low32_mode),
        .Profile(profile),
        .Approx_Width(approx_width),
        .Guard_Width(guard_width),
        .Compensation_Mode(compensation_mode),
        .Operand_1(operand_1),
        .Operand_2(operand_2),
        .Result(result),
        .Busy(busy)
    );

    initial
    begin
        clk = 1'b0;
        forever #5 clk = ~clk;
    end

    task run_exact_case;
        input [31 : 0] case_a;
        input [31 : 0] case_b;
        begin
            enable = 1'b1;
            profile = 2'b00;
            approx_width = 5'd0;
            guard_width = 5'd0;
            compensation_mode = 2'b00;
            operand_1 = case_a;
            operand_2 = case_b;
            exact_full = {32'b0, case_a} * {32'b0, case_b};

            low32_mode = 1'b0;
            #1;
            if (result !== exact_full)
            begin
                $display("ERROR: PL-OPACT full64 exact mismatch a=0x%08h b=0x%08h expected=0x%016h observed=0x%016h", case_a, case_b, exact_full, result);
                $finish_and_return(1);
            end

            low32_mode = 1'b1;
            #1;
            if (result !== {32'b0, exact_full[31 : 0]})
            begin
                $display("ERROR: PL-OPACT low32 exact mismatch a=0x%08h b=0x%08h expected=0x%016h observed=0x%016h", case_a, case_b, {32'b0, exact_full[31 : 0]}, result);
                $finish_and_return(1);
            end

            if (((^result) === 1'bx) || (busy !== 1'b0))
            begin
                $display("ERROR: PL-OPACT exact output contains x/z or busy mismatch.");
                $finish_and_return(1);
            end
        end
    endtask

    task run_approx_case;
        input [1 : 0] case_profile;
        input [31 : 0] case_a;
        input [31 : 0] case_b;
        begin
            enable = 1'b1;
            low32_mode = 1'b1;
            profile = case_profile;
            approx_width = 5'd0;
            guard_width = 5'd0;
            compensation_mode = 2'b00;
            operand_1 = case_a;
            operand_2 = case_b;
            #1;

            if (((^result) === 1'bx) || (busy !== 1'b0))
            begin
                $display("ERROR: PL-OPACT approximate profile output contains x/z or busy mismatch.");
                $finish_and_return(1);
            end

            if (result[63 : 32] !== 32'b0)
            begin
                $display("ERROR: PL-OPACT low32 mode should clear high32.");
                $finish_and_return(1);
            end
        end
    endtask

    initial
    begin
        enable = 1'b0;
        low32_mode = 1'b0;
        profile = 2'b00;
        approx_width = 5'd0;
        guard_width = 5'd0;
        compensation_mode = 2'b00;
        operand_1 = 32'b0;
        operand_2 = 32'b0;

        repeat (2) @(posedge clk);

        run_exact_case(32'h0000_0000, 32'h0000_0000);
        run_exact_case(32'h0000_0001, 32'h0000_0001);
        run_exact_case(32'h0000_00ff, 32'h0000_00ff);
        run_exact_case(32'h0001_0000, 32'h0001_0000);
        run_exact_case(32'h1234_5678, 32'h0000_0013);
        run_exact_case(32'hffff_ffff, 32'hffff_ffff);

        for (random_index = 0; random_index < 200; random_index = random_index + 1)
            run_exact_case($random, $random);

        run_approx_case(2'b01, 32'h1234_5678, 32'h0000_0013);
        run_approx_case(2'b10, 32'h89ab_cdef, 32'h7654_3210);
        run_approx_case(2'b11, 32'hffff_ffff, 32'h0000_ffff);

        enable = 1'b0;
        #1;
        if ((result !== 64'b0) || (busy !== 1'b0))
        begin
            $display("ERROR: PL-OPACT disabled output mismatch.");
            $finish_and_return(1);
        end

        $display("Multiplier_Unit_PL_OPACT_Testbench passed.");
        $finish;
    end

endmodule
