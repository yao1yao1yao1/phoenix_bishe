`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"
`include "seta_adder_aw8_optimized.v"

module SETA_AW8_Optimized_Testbench;

    localparam integer ORIGINAL_APPROX_WIDTH = 8;
    localparam integer ORIGINAL_TRIGGER_BIT  = 7;

    localparam integer OPT_APPROX_WIDTH = 8;
    localparam integer OPT_TRIGGER_BIT  = 7;
    localparam integer OPT_FILL_MODE    = 3;
    localparam integer OPT_LOW_MODE     = 0;
    localparam integer OPT_XOR_WIDTH    = 0;
    localparam integer OPT_COMPENSATION = 0;

    localparam integer RANDOM_CASES = 10000;

    reg  [31 : 0] a;
    reg  [31 : 0] b;

    wire [31 : 0] exact_sum;
    wire [31 : 0] csa_aggressive_sum;
    wire [31 : 0] original_seta_sum;
    wire [31 : 0] optimized_seta_sum;

    integer case_count;
    integer stats_case_count;
    integer optimized_better_than_original_count;
    integer optimized_better_than_csa_count;

    reg [63 : 0] total_abs_err_original;
    reg [63 : 0] total_abs_err_csa;
    reg [63 : 0] total_abs_err_optimized;
    reg signed [63 : 0] total_signed_err_original;
    reg signed [63 : 0] total_signed_err_csa;
    reg signed [63 : 0] total_signed_err_optimized;
    reg [63 : 0] max_abs_err_original;
    reg [63 : 0] max_abs_err_csa;
    reg [63 : 0] max_abs_err_optimized;

    accurate_adder
    #(
        .WIDTH(32)
    )
    exact_adder_circuit
    (
        .a      (   a           ),
        .b      (   b           ),
        .c_in   (   1'b0        ),
        .sum    (   exact_sum   )
    );

    approx_adder
    #(
        .WIDTH(32),
        .APPROX_WIDTH(8)
    )
    csa_aggressive_adder_circuit
    (
        .er     (   8'h00               ),
        .a      (   a                   ),
        .b      (   b                   ),
        .c_in   (   1'b0                ),
        .sum    (   csa_aggressive_sum  )
    );

    seta_adder
    #(
        .WIDTH(32),
        .APPROX_WIDTH(ORIGINAL_APPROX_WIDTH),
        .TRIGGER_BIT(ORIGINAL_TRIGGER_BIT)
    )
    original_seta_adder_circuit
    (
        .a      (   a                   ),
        .b      (   b                   ),
        .sum    (   original_seta_sum   )
    );

    seta_adder_aw8_optimized
    #(
        .WIDTH(32),
        .APPROX_WIDTH(OPT_APPROX_WIDTH),
        .TRIGGER_BIT(OPT_TRIGGER_BIT),
        .FILL_MODE(OPT_FILL_MODE),
        .LOW_MODE(OPT_LOW_MODE),
        .XOR_WIDTH(OPT_XOR_WIDTH),
        .COMPENSATION(OPT_COMPENSATION)
    )
    optimized_seta_adder_circuit
    (
        .a      (   a                   ),
        .b      (   b                   ),
        .sum    (   optimized_seta_sum  )
    );

    function signed [63 : 0] sign_extend32;
        input [31 : 0] value;
        begin
            sign_extend32 = {{32{value[31]}}, value};
        end
    endfunction

    function [63 : 0] signed_abs_diff32;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        reg signed [63 : 0] delta;
        begin
            delta = sign_extend32(lhs) - sign_extend32(rhs);
            signed_abs_diff32 = delta[63] ? -delta : delta;
        end
    endfunction

    function signed [63 : 0] signed_diff32;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        begin
            signed_diff32 = sign_extend32(lhs) - sign_extend32(rhs);
        end
    endfunction

    function [31 : 0] next_lfsr;
        input [31 : 0] current_state;
        begin
            next_lfsr = {current_state[30 : 0], current_state[31] ^ current_state[21] ^ current_state[1] ^ current_state[0]};
        end
    endfunction

    function [31 : 0] sign_extend_16b;
        input [15 : 0] value;
        begin
            sign_extend_16b = {{16{value[15]}}, value};
        end
    endfunction

    task record_case;
        input [255 : 0] case_name;
        input [31 : 0]  lhs;
        input [31 : 0]  rhs;
        input           include_in_stats;
        reg   [63 : 0]  err_original;
        reg   [63 : 0]  err_csa;
        reg   [63 : 0]  err_optimized;
        reg signed [63 : 0] bias_original;
        reg signed [63 : 0] bias_csa;
        reg signed [63 : 0] bias_optimized;
        begin
            a = lhs;
            b = rhs;
            #1;

            err_original = signed_abs_diff32(original_seta_sum, exact_sum);
            err_csa = signed_abs_diff32(csa_aggressive_sum, exact_sum);
            err_optimized = signed_abs_diff32(optimized_seta_sum, exact_sum);

            bias_original = signed_diff32(original_seta_sum, exact_sum);
            bias_csa = signed_diff32(csa_aggressive_sum, exact_sum);
            bias_optimized = signed_diff32(optimized_seta_sum, exact_sum);

            case_count = case_count + 1;
            if (include_in_stats)
            begin
                stats_case_count = stats_case_count + 1;
                total_abs_err_original = total_abs_err_original + err_original;
                total_abs_err_csa = total_abs_err_csa + err_csa;
                total_abs_err_optimized = total_abs_err_optimized + err_optimized;
                total_signed_err_original = total_signed_err_original + bias_original;
                total_signed_err_csa = total_signed_err_csa + bias_csa;
                total_signed_err_optimized = total_signed_err_optimized + bias_optimized;

                if (err_original > max_abs_err_original)
                    max_abs_err_original = err_original;
                if (err_csa > max_abs_err_csa)
                    max_abs_err_csa = err_csa;
                if (err_optimized > max_abs_err_optimized)
                    max_abs_err_optimized = err_optimized;

                if (err_optimized <= err_original)
                    optimized_better_than_original_count = optimized_better_than_original_count + 1;
                if (err_optimized <= err_csa)
                    optimized_better_than_csa_count = optimized_better_than_csa_count + 1;
            end

            if (case_count <= 12)
            begin
                $display("[%0s] a=0x%08h b=0x%08h exact=0x%08h csa=0x%08h orig=0x%08h opt=0x%08h | absErr(csa/orig/opt)=%0d/%0d/%0d",
                         case_name,
                         lhs,
                         rhs,
                         exact_sum,
                         csa_aggressive_sum,
                         original_seta_sum,
                         optimized_seta_sum,
                         err_csa,
                         err_original,
                         err_optimized);
            end
        end
    endtask

    integer random_index;
    reg [31 : 0] lfsr_a;
    reg [31 : 0] lfsr_b;

    initial
    begin
        $dumpfile("SETA_AW8_Optimized_Testbench.vcd");
        $dumpvars(0, SETA_AW8_Optimized_Testbench);

        case_count = 0;
        stats_case_count = 0;
        optimized_better_than_original_count = 0;
        optimized_better_than_csa_count = 0;
        total_abs_err_original = 64'd0;
        total_abs_err_csa = 64'd0;
        total_abs_err_optimized = 64'd0;
        total_signed_err_original = 64'sd0;
        total_signed_err_csa = 64'sd0;
        total_signed_err_optimized = 64'sd0;
        max_abs_err_original = 64'd0;
        max_abs_err_csa = 64'd0;
        max_abs_err_optimized = 64'd0;

        $display("SETA AW>=8 optimized testbench");
        $display("  Selected parameters: AW=%0d T=%0d FILL_MODE=%0d LOW_MODE=%0d XOR_WIDTH=%0d COMPENSATION=%0d",
                 OPT_APPROX_WIDTH,
                 OPT_TRIGGER_BIT,
                 OPT_FILL_MODE,
                 OPT_LOW_MODE,
                 OPT_XOR_WIDTH,
                 OPT_COMPENSATION);

        record_case("boundary_ff_plus_1", 32'h0000_00FF, 32'h0000_0001, 1'b0);
        record_case("boundary_7f_plus_1", 32'h0000_007F, 32'h0000_0001, 1'b0);
        record_case("boundary_ffff_plus_1", 32'h0000_FFFF, 32'h0000_0001, 1'b0);
        record_case("boundary_wraparound", 32'hFFFF_FFFF, 32'h0000_0001, 1'b0);
        record_case("boundary_signed_overflow", 32'h7FFF_FFFF, 32'h0000_0001, 1'b0);

        lfsr_a = 32'h1357_9BDF;
        lfsr_b = 32'h2468_ACE1;
        for (random_index = 0; random_index < RANDOM_CASES; random_index = random_index + 1)
        begin
            lfsr_a = next_lfsr(lfsr_a);
            lfsr_b = next_lfsr(lfsr_b);
            record_case("random_image_like",
                        sign_extend_16b(lfsr_a[15 : 0]),
                        sign_extend_16b(lfsr_b[15 : 0]),
                        1'b1);
        end

        $display("");
        $display("Summary");
        $display("  Cases checked = %0d", case_count);
        $display("  Statistical cases = %0d", stats_case_count);
        $display("  Original SETA  : MAE=%0f MaxAE=%0d MeanBias=%0f",
                 total_abs_err_original * 1.0 / stats_case_count,
                 max_abs_err_original,
                 total_signed_err_original * 1.0 / stats_case_count);
        $display("  CSA aggressive : MAE=%0f MaxAE=%0d MeanBias=%0f",
                 total_abs_err_csa * 1.0 / stats_case_count,
                 max_abs_err_csa,
                 total_signed_err_csa * 1.0 / stats_case_count);
        $display("  Optimized SETA : MAE=%0f MaxAE=%0d MeanBias=%0f",
                 total_abs_err_optimized * 1.0 / stats_case_count,
                 max_abs_err_optimized,
                 total_signed_err_optimized * 1.0 / stats_case_count);
        $display("  Optimized <= Original count = %0d / %0d", optimized_better_than_original_count, stats_case_count);
        $display("  Optimized <= CSA count      = %0d / %0d", optimized_better_than_csa_count, stats_case_count);
        $display("  MAE improvement vs Original = %0f%%",
                 100.0 * (1.0 - (total_abs_err_optimized * 1.0 / ((total_abs_err_original == 0) ? 1.0 : total_abs_err_original))));
        $display("  MAE improvement vs CSA      = %0f%%",
                 100.0 * (1.0 - (total_abs_err_optimized * 1.0 / ((total_abs_err_csa == 0) ? 1.0 : total_abs_err_csa))));

        $finish_and_return(0);
    end
endmodule
