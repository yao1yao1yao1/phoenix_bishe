`timescale 1 ns / 1 ns
`include "seta_adder_aw8_t7_half_fill.v"
`include "seta_adder_aw8_t7_half_fill_search.v"

module SETA_AW8_T7_Half_Fill_Search_Testbench;

    localparam integer RANDOM_CASES = 10000;

    reg  [31:0] a;
    reg  [31:0] b;
    reg         cin;

    wire [31:0] search_sum;
    wire        search_cout;
    wire [31:0] keep_low_sum;
    wire        keep_low_cout;

    reg [31:0] lfsr_a;
    reg [31:0] lfsr_b;
    integer    random_index;

    seta_adder_aw8_t7_half_fill_search dut
    (
        .a      (   a           ),
        .b      (   b           ),
        .cin    (   cin         ),
        .sum    (   search_sum  ),
        .cout   (   search_cout )
    );

    seta_adder_aw8_t7_half_fill keep_low_variant
    (
        .a      (   a              ),
        .b      (   b              ),
        .cin    (   cin            ),
        .sum    (   keep_low_sum   ),
        .cout   (   keep_low_cout  )
    );

    function [32:0] reference_model_search;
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
            low_sum_ref = trigger_ref ? {approx_base_ref[7], 1'b1, 6'b000000} : approx_base_ref;
            high_cin_ref = trigger_ref | carry_in;
            high_sum_ref = {1'b0, lhs[31:8]} + {1'b0, rhs[31:8]} + {24'd0, high_cin_ref};
            reference_model_search = {high_sum_ref[24], high_sum_ref[23:0], low_sum_ref};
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
        reg   [32:0]  expected_value;
        begin
            a = lhs;
            b = rhs;
            cin = carry_in;
            #1;

            expected_value = reference_model_search(lhs, rhs, carry_in);

            if ((^search_sum === 1'bx) || (search_cout === 1'bx))
            begin
                $display("ERROR: %0s produced X/Z in search DUT output. sum=0x%08h cout=%b", scenario_name, search_sum, search_cout);
                $finish_and_return(1);
            end

            if ((^keep_low_sum === 1'bx) || (keep_low_cout === 1'bx))
            begin
                $display("ERROR: %0s produced X/Z in keep-low DUT output. sum=0x%08h cout=%b", scenario_name, keep_low_sum, keep_low_cout);
                $finish_and_return(1);
            end

            if ({search_cout, search_sum} !== expected_value)
            begin
                $display("ERROR: %0s mismatch. expected={cout,sum}=0x%09h actual=0x%09h",
                         scenario_name,
                         expected_value,
                         {search_cout, search_sum});
                $finish_and_return(1);
            end
        end
    endtask

    task show_case;
        input [255:0] scenario_name;
        begin
            $display("SETA_HF_SEARCH case=%0s a=0x%08h b=0x%08h cin=%0d trigger=%0d approx_base=0x%02h high_cin=%0d search_sum=0x%08h search_cout=%0d keep_low_sum=0x%08h keep_low_cout=%0d",
                     scenario_name,
                     a,
                     b,
                     cin,
                     dut.trigger,
                     dut.approx_base,
                     dut.high_cin,
                     search_sum,
                     search_cout,
                     keep_low_sum,
                     keep_low_cout);
        end
    endtask

    initial
    begin
        $dumpfile("SETA_AW8_T7_Half_Fill_Search_Testbench.vcd");
        $dumpvars(0, SETA_AW8_T7_Half_Fill_Search_Testbench);

        a = 32'd0;
        b = 32'd0;
        cin = 1'b0;

        check_reference_match("trigger_miss_or", 32'h0000_0012, 32'h0000_0021, 1'b0);
        show_case("trigger_miss_or");
        expect_true("trigger_miss keeps OR base", search_sum[7:0] == (8'h12 | 8'h21));

        check_reference_match("trigger_hit_9f", 32'h0000_009F, 32'h0000_0080, 1'b0);
        show_case("trigger_hit_9f");
        expect_true("trigger_hit_9f approx_base should be 0x9F", dut.approx_base == 8'h9F);
        expect_true("trigger_hit_9f search low should be 0xC0", search_sum[7:0] == 8'hC0);
        expect_true("trigger_hit_9f search low must not be 0xDF", search_sum[7:0] != 8'hDF);
        expect_true("trigger_hit_9f search low must not be 0xFF", search_sum[7:0] != 8'hFF);
        expect_true("trigger_hit_9f search low must not be 0x9F", search_sum[7:0] != 8'h9F);
        expect_true("trigger_hit_9f keep-low variant should differ", keep_low_sum[7:0] == 8'hDF);

        check_reference_match("trigger_hit_bf", 32'h0000_00BF, 32'h0000_0080, 1'b0);
        show_case("trigger_hit_bf");
        expect_true("trigger_hit_bf approx_base should be 0xBF", dut.approx_base == 8'hBF);
        expect_true("trigger_hit_bf search low should be 0xC0", search_sum[7:0] == 8'hC0);
        expect_true("trigger_hit_bf must not look like fill1", search_sum[7:0] != 8'hFF);
        expect_true("trigger_hit_bf must not keep OR base", search_sum[7:0] != 8'hBF);

        check_reference_match("high_cin_trigger", 32'h0000_0080, 32'h0000_0080, 1'b0);
        show_case("high_cin_trigger");
        expect_true("high_cin_trigger should assert trigger", dut.trigger == 1'b1);
        expect_true("high_cin_trigger should use high_cin=1", dut.high_cin == 1'b1);
        expect_true("high_cin_trigger full result should be 0x000001C0", search_sum == 32'h0000_01C0 && search_cout == 1'b0);

        check_reference_match("sub_like_cin", 32'h0000_0000, 32'hFFFF_FFFF, 1'b1);
        show_case("sub_like_cin");
        expect_true("sub_like_cin should remain fully known", ((^search_sum) !== 1'bx) && (search_cout !== 1'bx));

        lfsr_a = 32'h1357_9BDF;
        lfsr_b = 32'h2468_ACE1;
        for (random_index = 0; random_index < RANDOM_CASES; random_index = random_index + 1)
        begin
            lfsr_a = next_lfsr(lfsr_a);
            lfsr_b = next_lfsr(lfsr_b);
            check_reference_match("random", lfsr_a, lfsr_b, lfsr_a[0] ^ lfsr_b[0]);
        end
        $display("SETA_HF_SEARCH random_cases_passed=%0d", RANDOM_CASES);

        $display("SETA AW8 T7 half-fill search test passed.");
        $finish;
    end

endmodule
