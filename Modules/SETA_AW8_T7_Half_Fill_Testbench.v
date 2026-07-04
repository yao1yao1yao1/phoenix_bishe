`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module SETA_AW8_T7_Half_Fill_Testbench;

    localparam integer RANDOM_CASES = 10000;

    reg  [31:0] a;
    reg  [31:0] b;
    reg         cin;

    wire [31:0] sum;
    wire        cout;
    wire [31:0] exact_sum;
    wire [31:0] original_seta_sum;
    wire [31:0] original_seta_b_input;

    integer case_count;
    integer stats_case_count;
    integer random_index;

    reg [63:0] total_abs_err_original;
    reg [63:0] total_abs_err_half_fill;
    reg [63:0] max_abs_err_original;
    reg [63:0] max_abs_err_half_fill;
    reg signed [63:0] total_signed_err_original;
    reg signed [63:0] total_signed_err_half_fill;

    reg [31:0] lfsr_a;
    reg [31:0] lfsr_b;

    assign original_seta_b_input = b + {31'd0, cin};

    accurate_adder
    #(
        .WIDTH(32)
    )
    exact_adder_circuit
    (
        .a      (   a           ),
        .b      (   b           ),
        .c_in   (   cin         ),
        .sum    (   exact_sum   )
    );

    seta_adder
    #(
        .WIDTH(32),
        .APPROX_WIDTH(8),
        .TRIGGER_BIT(7)
    )
    original_seta_adder_circuit
    (
        .a      (   a                   ),
        .b      (   original_seta_b_input ),
        .sum    (   original_seta_sum   )
    );

    seta_adder_aw8_t7_half_fill dut
    (
        .a      (   a       ),
        .b      (   b       ),
        .cin    (   cin     ),
        .sum    (   sum     ),
        .cout   (   cout    )
    );

    function [32:0] reference_model_aw8_t7_half_fill;
        input [31:0] lhs;
        input [31:0] rhs;
        input        carry_in;
        reg   [7:0]  approx_base_ref;
        reg          trigger_ref;
        reg   [7:0]  low_sum_ref;
        reg          high_cin_ref;
        reg   [24:0] high_sum_ref;
        begin
            approx_base_ref = lhs[7:0] | rhs[7:0];
            trigger_ref = lhs[7] & rhs[7];
            low_sum_ref = {approx_base_ref[7], (approx_base_ref[6] | trigger_ref), approx_base_ref[5:0]};
            high_cin_ref = trigger_ref | carry_in;
            high_sum_ref = {1'b0, lhs[31:8]} + {1'b0, rhs[31:8]} + {24'd0, high_cin_ref};
            reference_model_aw8_t7_half_fill = {high_sum_ref[24], high_sum_ref[23:0], low_sum_ref};
        end
    endfunction

    function signed [63:0] sign_extend32;
        input [31:0] value;
        begin
            sign_extend32 = {{32{value[31]}}, value};
        end
    endfunction

    function [63:0] signed_abs_diff32;
        input [31:0] lhs;
        input [31:0] rhs;
        reg signed [63:0] delta;
        begin
            delta = sign_extend32(lhs) - sign_extend32(rhs);
            signed_abs_diff32 = delta[63] ? -delta : delta;
        end
    endfunction

    function signed [63:0] signed_diff32;
        input [31:0] lhs;
        input [31:0] rhs;
        begin
            signed_diff32 = sign_extend32(lhs) - sign_extend32(rhs);
        end
    endfunction

    function [31:0] next_lfsr;
        input [31:0] current_state;
        begin
            next_lfsr = {current_state[30:0], current_state[31] ^ current_state[21] ^ current_state[1] ^ current_state[0]};
        end
    endfunction

    task expect_true;
        input [255:0] scenario_name;
        input         condition;
        begin
            if (!condition)
            begin
                $display("ERROR: %0s", scenario_name);
                $finish_and_return(1);
            end
        end
    endtask

    task check_reference_match;
        input [255:0] scenario_name;
        input [31:0]  lhs;
        input [31:0]  rhs;
        input         carry_in;
        input         include_in_stats;
        input         verbose;
        reg   [32:0]  expected_value;
        reg   [63:0]  abs_err_original;
        reg   [63:0]  abs_err_half_fill;
        reg signed [63:0] bias_original;
        reg signed [63:0] bias_half_fill;
        begin
            a = lhs;
            b = rhs;
            cin = carry_in;
            #1;

            expected_value = reference_model_aw8_t7_half_fill(lhs, rhs, carry_in);
            case_count = case_count + 1;

            if ((^sum === 1'bx) || (cout === 1'bx))
            begin
                $display("ERROR: %0s produced X/Z in DUT output. sum=0x%08h cout=%b", scenario_name, sum, cout);
                $finish_and_return(1);
            end

            if ((^original_seta_sum) === 1'bx)
            begin
                $display("ERROR: %0s produced X/Z in original SETA output. sum=0x%08h", scenario_name, original_seta_sum);
                $finish_and_return(1);
            end

            if ({cout, sum} !== expected_value)
            begin
                $display("ERROR: %0s mismatch. expected={cout,sum}=0x%09h actual=0x%09h",
                         scenario_name,
                         expected_value,
                         {cout, sum});
                $finish_and_return(1);
            end

            if (verbose)
            begin
                $display("[%0s] a=0x%08h b=0x%08h cin=%0d exact=0x%08h orig=0x%08h half=0x%08h cout=%0d",
                         scenario_name,
                         lhs,
                         rhs,
                         carry_in,
                         exact_sum,
                         original_seta_sum,
                         sum,
                         cout);
            end

            if (include_in_stats)
            begin
                stats_case_count = stats_case_count + 1;
                abs_err_original = signed_abs_diff32(original_seta_sum, exact_sum);
                abs_err_half_fill = signed_abs_diff32(sum, exact_sum);
                bias_original = signed_diff32(original_seta_sum, exact_sum);
                bias_half_fill = signed_diff32(sum, exact_sum);

                total_abs_err_original = total_abs_err_original + abs_err_original;
                total_abs_err_half_fill = total_abs_err_half_fill + abs_err_half_fill;
                total_signed_err_original = total_signed_err_original + bias_original;
                total_signed_err_half_fill = total_signed_err_half_fill + bias_half_fill;

                if (abs_err_original > max_abs_err_original)
                    max_abs_err_original = abs_err_original;
                if (abs_err_half_fill > max_abs_err_half_fill)
                    max_abs_err_half_fill = abs_err_half_fill;
            end
        end
    endtask

    initial
    begin
        $dumpfile("SETA_AW8_T7_Half_Fill_Testbench.vcd");
        $dumpvars(0, SETA_AW8_T7_Half_Fill_Testbench);

        a = 32'd0;
        b = 32'd0;
        cin = 1'b0;
        case_count = 0;
        stats_case_count = 0;
        total_abs_err_original = 64'd0;
        total_abs_err_half_fill = 64'd0;
        max_abs_err_original = 64'd0;
        max_abs_err_half_fill = 64'd0;
        total_signed_err_original = 64'sd0;
        total_signed_err_half_fill = 64'sd0;

        check_reference_match("basic_or", 32'h0000_0001, 32'h0000_0002, 1'b0, 1'b0, 1'b1);
        expect_true("basic_or low output should be OR-based",
                    sum[7:0] == 8'h03);

        check_reference_match("trigger_miss", 32'h0000_0040, 32'h0000_0020, 1'b0, 1'b0, 1'b1);
        expect_true("trigger_miss should not assert trigger", dut.trigger == 1'b0);
        expect_true("trigger_miss low_sum should equal low OR",
                    sum[7:0] == 8'h60);
        expect_true("trigger_miss should not inject boundary carry", dut.high_cin == 1'b0);

        check_reference_match("trigger_hit", 32'h0000_0080, 32'h0000_0080, 1'b0, 1'b0, 1'b1);
        expect_true("trigger_hit should assert trigger", dut.trigger == 1'b1);
        expect_true("trigger_hit should force bit6 high", sum[6] == 1'b1);
        expect_true("trigger_hit must not fill bit[6:0] with all ones", sum[6:0] != 7'h7F);
        expect_true("trigger_hit should differ from original fill1 SETA", sum != original_seta_sum);
        expect_true("trigger_hit expected AW8_T7_half_fill boundary result",
                    sum == 32'h0000_01C0 && cout == 1'b0);

        check_reference_match("sub_like_cin", 32'h0000_0000, 32'hFFFF_FFFF, 1'b1, 1'b0, 1'b1);
        expect_true("sub_like_cin should remain stable and fully known",
                    ((^sum) !== 1'bx) && (cout !== 1'bx));

        lfsr_a = 32'h1357_9BDF;
        lfsr_b = 32'h2468_ACE1;
        for (random_index = 0; random_index < RANDOM_CASES; random_index = random_index + 1)
        begin
            lfsr_a = next_lfsr(lfsr_a);
            lfsr_b = next_lfsr(lfsr_b);
            check_reference_match("random", lfsr_a, lfsr_b, lfsr_a[0] ^ lfsr_b[0], 1'b1, 1'b0);
        end

        $display("");
        $display("Random statistics versus exact 32-bit add-with-cin");
        $display("  Cases = %0d", stats_case_count);
        $display("  Original SETA (ALU-style b+cin): MAE=%0f MaxAE=%0d MeanBias=%0f",
                 total_abs_err_original * 1.0 / stats_case_count,
                 max_abs_err_original,
                 total_signed_err_original * 1.0 / stats_case_count);
        $display("  AW8_T7_half_fill            : MAE=%0f MaxAE=%0d MeanBias=%0f",
                 total_abs_err_half_fill * 1.0 / stats_case_count,
                 max_abs_err_half_fill,
                 total_signed_err_half_fill * 1.0 / stats_case_count);

        $display("SETA AW8 T7 half-fill test passed.");
        $finish_and_return(0);
    end

endmodule
