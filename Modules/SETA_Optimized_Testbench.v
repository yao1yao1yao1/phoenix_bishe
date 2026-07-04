`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module SETA_Optimized_Testbench;

    localparam integer ORIGINAL_APPROX_WIDTH = 8;
    localparam integer ORIGINAL_TRIGGER_BIT  = 7;
    localparam integer ORIGINAL_FILL_MODE    = 0;
    localparam integer ORIGINAL_XOR_WIDTH    = 0;
    localparam integer ORIGINAL_COMPENSATION = 0;

    localparam integer OPT_APPROX_WIDTH = 4;
    localparam integer OPT_TRIGGER_BIT  = 3;
    localparam integer OPT_FILL_MODE    = 2;
    localparam integer OPT_XOR_WIDTH    = 0;
    localparam integer OPT_COMPENSATION = 0;

    reg  [31 : 0] a;
    reg  [31 : 0] b;

    reg  [ 6 : 0] opcode;
    reg  [ 2 : 0] funct3;
    reg  [ 6 : 0] funct7;
    reg  [31 : 0] control_status_register;
    reg  [31 : 0] immediate;

    wire [31 : 0] exact_sum;
    wire [31 : 0] csa_aggressive_sum;
    wire [31 : 0] original_seta_sum;
    wire [31 : 0] optimized_seta_sum;
    wire [31 : 0] alu_output_opt_seta;

    integer case_count;
    integer better_than_csa_count;
    integer better_than_original_count;
    reg [63 : 0] total_abs_err_csa;
    reg [63 : 0] total_abs_err_original;
    reg [63 : 0] total_abs_err_optimized;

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

    seta_adder_optimized
    #(
        .WIDTH(32),
        .APPROX_WIDTH(OPT_APPROX_WIDTH),
        .TRIGGER_BIT(OPT_TRIGGER_BIT),
        .FILL_MODE(OPT_FILL_MODE),
        .XOR_WIDTH(OPT_XOR_WIDTH),
        .COMPENSATION(OPT_COMPENSATION)
    )
    optimized_seta_adder_circuit
    (
        .a      (   a                   ),
        .b      (   b                   ),
        .sum    (   optimized_seta_sum  )
    );

    Arithmetic_Logic_Unit
    #(
        .GENERATE_CIRCUIT_1(1),
        .GENERATE_CIRCUIT_2(1),
        .GENERATE_CIRCUIT_3(0),
        .GENERATE_CIRCUIT_4(1),
        .SETA_TRIGGER_BIT(7),
        .OPT_SETA_APPROX_WIDTH(OPT_APPROX_WIDTH),
        .OPT_SETA_TRIGGER_BIT(OPT_TRIGGER_BIT),
        .OPT_SETA_FILL_MODE(OPT_FILL_MODE),
        .OPT_SETA_XOR_WIDTH(OPT_XOR_WIDTH),
        .OPT_SETA_COMPENSATION(OPT_COMPENSATION)
    )
    alu_opt_seta_dut
    (
        .opcode                 (   opcode                   ),
        .funct3                 (   funct3                   ),
        .funct7                 (   funct7                   ),
        .control_status_register(   control_status_register  ),
        .rs1                    (   a                        ),
        .rs2                    (   b                        ),
        .immediate              (   immediate                ),
        .alu_output             (   alu_output_opt_seta      )
    );

    function [31 : 0] seta_model;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        input integer approx_width;
        input integer trigger_bit;
        input integer fill_mode;
        input integer xor_width;
        input integer compensation;
        integer bit_index;
        reg [31 : 0] lower_part;
        reg [31 : 0] upper_part;
        reg [31 : 0] raw_sum;
        reg base_bit;
        reg sum_bit;
        reg trigger_detect;
        reg signed [32 : 0] compensated_sum;
        begin
            trigger_detect = lhs[trigger_bit] & rhs[trigger_bit];
            lower_part = 32'd0;

            for (bit_index = 0; bit_index < approx_width; bit_index = bit_index + 1)
            begin
                base_bit = (bit_index < xor_width) ? (lhs[bit_index] ^ rhs[bit_index]) : (lhs[bit_index] | rhs[bit_index]);
                if (trigger_detect && (bit_index < trigger_bit))
                begin
                    case (fill_mode)
                        0:
                            sum_bit = 1'b1;
                        1:
                            sum_bit = base_bit;
                        2:
                            sum_bit = 1'b0;
                        3:
                            sum_bit = (bit_index == (trigger_bit - 1));
                        default:
                            sum_bit = base_bit;
                    endcase
                end
                else
                begin
                    sum_bit = base_bit;
                end
                lower_part[bit_index] = sum_bit;
            end

            upper_part = (((lhs >> approx_width) + (rhs >> approx_width) + trigger_detect) << approx_width);
            raw_sum = lower_part | upper_part;
            compensated_sum = {raw_sum[31], raw_sum} + compensation;
            seta_model = compensated_sum[31 : 0];
        end
    endfunction

    function [31 : 0] signed_abs_diff32;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        reg signed [32 : 0] lhs_ext;
        reg signed [32 : 0] rhs_ext;
        reg signed [32 : 0] delta;
        begin
            lhs_ext = {lhs[31], lhs};
            rhs_ext = {rhs[31], rhs};
            delta = lhs_ext - rhs_ext;
            signed_abs_diff32 = delta[32] ? -delta : delta;
        end
    endfunction

    function [31 : 0] next_lfsr;
        input [31 : 0] current_state;
        begin
            next_lfsr = {current_state[30 : 0], current_state[31] ^ current_state[21] ^ current_state[1] ^ current_state[0]};
        end
    endfunction

    task check_case;
        input [255 : 0] case_name;
        input [31 : 0]  lhs;
        input [31 : 0]  rhs;
        reg   [31 : 0]  exact_expected;
        reg   [31 : 0]  original_expected;
        reg   [31 : 0]  optimized_expected;
        reg   [31 : 0]  err_csa;
        reg   [31 : 0]  err_original;
        reg   [31 : 0]  err_optimized;
        begin
            a = lhs;
            b = rhs;
            #1;

            exact_expected = lhs + rhs;
            original_expected = seta_model(lhs, rhs, ORIGINAL_APPROX_WIDTH, ORIGINAL_TRIGGER_BIT, ORIGINAL_FILL_MODE, ORIGINAL_XOR_WIDTH, ORIGINAL_COMPENSATION);
            optimized_expected = seta_model(lhs, rhs, OPT_APPROX_WIDTH, OPT_TRIGGER_BIT, OPT_FILL_MODE, OPT_XOR_WIDTH, OPT_COMPENSATION);

            if (exact_sum !== exact_expected)
            begin
                $display("ERROR: exact adder mismatch in %0s. expected=0x%08h actual=0x%08h",
                         case_name,
                         exact_expected,
                         exact_sum);
                $finish_and_return(1);
            end

            if (original_seta_sum !== original_expected)
            begin
                $display("ERROR: original SETA model mismatch in %0s. expected=0x%08h actual=0x%08h",
                         case_name,
                         original_expected,
                         original_seta_sum);
                $finish_and_return(1);
            end

            if (optimized_seta_sum !== optimized_expected)
            begin
                $display("ERROR: optimized SETA model mismatch in %0s. expected=0x%08h actual=0x%08h",
                         case_name,
                         optimized_expected,
                         optimized_seta_sum);
                $finish_and_return(1);
            end

            if (alu_output_opt_seta !== optimized_seta_sum)
            begin
                $display("ERROR: ALU optimized SETA slot mismatch in %0s. expected=0x%08h actual=0x%08h",
                         case_name,
                         optimized_seta_sum,
                         alu_output_opt_seta);
                $finish_and_return(1);
            end

            err_csa = signed_abs_diff32(csa_aggressive_sum, exact_sum);
            err_original = signed_abs_diff32(original_seta_sum, exact_sum);
            err_optimized = signed_abs_diff32(optimized_seta_sum, exact_sum);

            total_abs_err_csa = total_abs_err_csa + err_csa;
            total_abs_err_original = total_abs_err_original + err_original;
            total_abs_err_optimized = total_abs_err_optimized + err_optimized;
            case_count = case_count + 1;
            if (err_optimized <= err_csa)
            begin
                better_than_csa_count = better_than_csa_count + 1;
            end
            if (err_optimized <= err_original)
            begin
                better_than_original_count = better_than_original_count + 1;
            end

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
    endtask

    reg [31 : 0] lfsr_state;
    integer random_index;

    initial
    begin
        opcode = `OP;
        funct3 = `ADDSUB;
        funct7 = `ADD;
        immediate = 32'd0;
        control_status_register = 32'h0000_0007;

        a = 32'd0;
        b = 32'd0;
        case_count = 0;
        better_than_csa_count = 0;
        better_than_original_count = 0;
        total_abs_err_csa = 64'd0;
        total_abs_err_original = 64'd0;
        total_abs_err_optimized = 64'd0;
        lfsr_state = 32'h1ACE_B00C;

        $dumpfile("SETA_Optimized_Testbench.vcd");
        $dumpvars(0, SETA_Optimized_Testbench);

        $display("SETA optimized testbench");
        $display("  Selected optimized parameters: APPROX_WIDTH=%0d TRIGGER_BIT=%0d FILL_MODE=%0d XOR_WIDTH=%0d COMPENSATION=%0d",
                 OPT_APPROX_WIDTH,
                 OPT_TRIGGER_BIT,
                 OPT_FILL_MODE,
                 OPT_XOR_WIDTH,
                 OPT_COMPENSATION);
        $display("  ALU optimized slot CSR selector: 0x0000_0007");
        $display("");

        // Boundary and trigger-focused vectors
        check_case("zero_zero",              32'h0000_0000, 32'h0000_0000);
        check_case("one_zero",               32'h0000_0001, 32'h0000_0000);
        check_case("bit3_trigger",           32'h0000_0008, 32'h0000_0008);
        check_case("bit2_no_trigger",        32'h0000_0004, 32'h0000_0004);
        check_case("mixed_low_bits",         32'h0000_000F, 32'h0000_0001);
        check_case("carry_into_high",        32'h0000_00FF, 32'h0000_0001);
        check_case("paper_original_trigger", 32'h0000_0080, 32'h0000_0080);
        check_case("midrange_positive",      32'h0000_FF00, 32'h0000_00F0);
        check_case("signed_like_values",     32'h7FFF_FFF0, 32'h0000_0020);
        check_case("wraparound_case",        32'hFFFF_FFFF, 32'h0000_0001);
        check_case("sparse_bits",            32'h1010_1010, 32'h0101_0101);
        check_case("dense_bits",             32'h0F0F_0F0F, 32'h00FF_00FF);

        // Deterministic random vectors
        for (random_index = 0; random_index < 200; random_index = random_index + 1)
        begin
            lfsr_state = next_lfsr(lfsr_state);
            a = lfsr_state;
            lfsr_state = next_lfsr(lfsr_state);
            b = lfsr_state;
            check_case("random", a, b);
        end

        $display("");
        $display("Random + boundary summary");
        $display("  Cases checked = %0d", case_count);
        $display("  Avg abs error x1000 (CSA aggressive) = %0d", (total_abs_err_csa * 1000) / case_count);
        $display("  Avg abs error x1000 (Original SETA) = %0d", (total_abs_err_original * 1000) / case_count);
        $display("  Avg abs error x1000 (Optimized SETA) = %0d", (total_abs_err_optimized * 1000) / case_count);
        $display("  Optimized <= CSA aggressive count = %0d / %0d", better_than_csa_count, case_count);
        $display("  Optimized <= Original SETA count = %0d / %0d", better_than_original_count, case_count);
        $display("SETA optimized testbench passed.");
        $finish_and_return(0);
    end
endmodule
