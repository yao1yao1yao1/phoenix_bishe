`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_ATMR_Testbench;

    reg  [ 6 : 0] opcode;
    reg  [ 2 : 0] funct3;
    reg  [ 6 : 0] funct7;
    reg  [31 : 0] control_status_register;
    reg  [31 : 0] rs1;
    reg  [31 : 0] rs2;
    reg  [31 : 0] immediate;

    wire [31 : 0] alu_output;
    wire [31 : 0] segmented_vote_output;
    wire [2  : 0] segmented_decision_type;
    wire          segmented_high_equal_01;
    wire          segmented_high_equal_02;
    wire          segmented_high_equal_12;
    wire [7  : 0] segmented_low_diff_01;
    wire [7  : 0] segmented_low_diff_02;
    wire [7  : 0] segmented_low_diff_12;
    wire          segmented_seg_agree_01;
    wire          segmented_seg_agree_02;
    wire          segmented_seg_agree_12;
    wire [31 : 0] light_wrap_vote_output;
    wire [2  : 0] light_wrap_decision_type;
    wire          light_wrap_high_equal_01;
    wire          light_wrap_high_equal_02;
    wire          light_wrap_high_equal_12;
    wire [7  : 0] light_wrap_low_diff_01;
    wire [7  : 0] light_wrap_low_diff_02;
    wire [7  : 0] light_wrap_low_diff_12;
    wire          light_wrap_seg_agree_01;
    wire          light_wrap_seg_agree_02;
    wire          light_wrap_seg_agree_12;

    reg [31 : 0] segmented_lane_0_result;
    reg [31 : 0] segmented_lane_1_result;
    reg [31 : 0] segmented_lane_2_result;
    reg          segmented_lane_0_uses_accurate;
    reg          segmented_lane_1_uses_accurate;
    reg          segmented_lane_2_uses_accurate;
    reg [1  : 0] segmented_reference_select;
    reg          segmented_strict_compare_only;
    reg [7  : 0] segmented_full_threshold;
    reg          segmented_voter_enable;
    reg [7  : 0] segmented_low_threshold;

    localparam [1 : 0] ATMR_LANE_ACCURATE = 2'b00;
    localparam [1 : 0] ATMR_LANE_CSA      = 2'b01;
    localparam [1 : 0] ATMR_LANE_SETA     = 2'b10;

    localparam [31 : 0] TEST_A    = 32'h0000_FFFF;
    localparam [31 : 0] TEST_B    = 32'h0000_0001;
    localparam [31 : 0] EXACT_SUM = 32'h0001_0000;

    reg [31 : 0] mixed_majority_csr;
    reg [31 : 0] threshold_csr;
    reg [31 : 0] segmented_csr;
    reg [31 : 0] strict_csr;
    reg [31 : 0] fatmr_csr;

    reg          threshold_case_found;
    reg [31 : 0] threshold_case_a;
    reg [31 : 0] threshold_case_b;
    reg          segmented_case_found;
    reg [31 : 0] segmented_case_a;
    reg [31 : 0] segmented_case_b;

    Arithmetic_Logic_Unit
    #(
        .GENERATE_CIRCUIT_1(1),
        .GENERATE_CIRCUIT_2(1),
        .GENERATE_CIRCUIT_3(1)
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

    atmr_majority_voter
    #(
        .WIDTH(32)
    )
    segmented_voter_dut
    (
        .lane_0_result           (   segmented_lane_0_result          ),
        .lane_1_result           (   segmented_lane_1_result          ),
        .lane_2_result           (   segmented_lane_2_result          ),
        .lane_0_uses_accurate    (   segmented_lane_0_uses_accurate   ),
        .lane_1_uses_accurate    (   segmented_lane_1_uses_accurate   ),
        .lane_2_uses_accurate    (   segmented_lane_2_uses_accurate   ),
        .reference_select        (   segmented_reference_select       ),
        .strict_compare_only     (   segmented_strict_compare_only    ),
        .agreement_threshold     (   segmented_full_threshold         ),
        .segmented_voter_enable  (   segmented_voter_enable           ),
        .low_agreement_threshold (   segmented_low_threshold          ),
        .vote_result             (   segmented_vote_output            ),
        .decision_type           (   segmented_decision_type          ),
        .high_equal_01           (   segmented_high_equal_01          ),
        .high_equal_02           (   segmented_high_equal_02          ),
        .high_equal_12           (   segmented_high_equal_12          ),
        .low_diff_01             (   segmented_low_diff_01            ),
        .low_diff_02             (   segmented_low_diff_02            ),
        .low_diff_12             (   segmented_low_diff_12            ),
        .seg_agree_01            (   segmented_seg_agree_01           ),
        .seg_agree_02            (   segmented_seg_agree_02           ),
        .seg_agree_12            (   segmented_seg_agree_12           )
    );

    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b1)
    )
    light_wrap_voter_dut
    (
        .lane_0_result           (   segmented_lane_0_result          ),
        .lane_1_result           (   segmented_lane_1_result          ),
        .lane_2_result           (   segmented_lane_2_result          ),
        .lane_0_uses_accurate    (   segmented_lane_0_uses_accurate   ),
        .lane_1_uses_accurate    (   segmented_lane_1_uses_accurate   ),
        .lane_2_uses_accurate    (   segmented_lane_2_uses_accurate   ),
        .reference_select        (   segmented_reference_select       ),
        .strict_compare_only     (   segmented_strict_compare_only    ),
        .agreement_threshold     (   segmented_full_threshold         ),
        .segmented_voter_enable  (   segmented_voter_enable           ),
        .low_agreement_threshold (   segmented_low_threshold          ),
        .vote_result             (   light_wrap_vote_output           ),
        .decision_type           (   light_wrap_decision_type         ),
        .high_equal_01           (   light_wrap_high_equal_01         ),
        .high_equal_02           (   light_wrap_high_equal_02         ),
        .high_equal_12           (   light_wrap_high_equal_12         ),
        .low_diff_01             (   light_wrap_low_diff_01           ),
        .low_diff_02             (   light_wrap_low_diff_02           ),
        .low_diff_12             (   light_wrap_low_diff_12           ),
        .seg_agree_01            (   light_wrap_seg_agree_01          ),
        .seg_agree_02            (   light_wrap_seg_agree_02          ),
        .seg_agree_12            (   light_wrap_seg_agree_12          )
    );

    function [31 : 0] build_atmr_csr;
        input [1 : 0] lane_0_select;
        input [1 : 0] lane_1_select;
        input [1 : 0] lane_2_select;
        input [1 : 0] reference_select;
        input         strict_compare_only;
        input [7 : 0] agreement_threshold;
        input [7 : 0] csa_error_control;
        begin
            build_atmr_csr = 32'd0;
            build_atmr_csr[0]       = 1'b1;
            build_atmr_csr[2 : 1]   = 2'b10;
            build_atmr_csr[4 : 3]   = lane_0_select;
            build_atmr_csr[6 : 5]   = lane_1_select;
            build_atmr_csr[8 : 7]   = lane_2_select;
            build_atmr_csr[10 : 9]  = reference_select;
            build_atmr_csr[11]      = strict_compare_only;
            build_atmr_csr[23 : 16] = agreement_threshold;
            build_atmr_csr[31 : 24] = csa_error_control;
        end
    endfunction

    function [32 : 0] abs_diff32;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        reg signed [32 : 0] delta;
        begin
            delta = {lhs[31], lhs} - {rhs[31], rhs};
            if (delta < 0)
                abs_diff32 = -delta;
            else
                abs_diff32 = delta;
        end
    endfunction

    function [255 : 0] decision_name;
        input [2 : 0] decision_type;
        begin
            case (decision_type)
                3'd0: decision_name = "exact_majority";
                3'd1: decision_name = "strict_reference_fallback";
                3'd2: decision_name = "full_reference_agreement";
                3'd3: decision_name = "full_median_fallback";
                3'd4: decision_name = "segmented_reference_agreement";
                3'd5: decision_name = "segmented_median_fallback";
                3'd6: decision_name = "exact_lane_fallback";
                default: decision_name = "f_atmr_median_fallback";
            endcase
        end
    endfunction

    function decision_has_fault;
        input [2 : 0] decision_type_value;
        begin
            case (decision_type_value)
                3'd0,
                3'd2,
                3'd4:
                    decision_has_fault = 1'b0;
                default:
                    decision_has_fault = 1'b1;
            endcase
        end
    endfunction

    task apply_add_vector;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        input [31 : 0] csr_value;
        begin
            rs1 = lhs;
            rs2 = rhs;
            control_status_register = csr_value;
            #1;
        end
    endtask

    task show_atmr_integration_state;
        input [511 : 0] scenario_name;
        begin
            $display("ATMR_DEBUG scenario=%0s csr=0x%08h ref_sel=%0d strict=%0d seg=%0d threshold=%0d lane0=0x%08h lane1=0x%08h lane2=0x%08h exact_majority_hit=%0d reference_pair_agrees=%0d effective_reference_pair_agrees=%0d effective_any_pair_agrees=%0d median=0x%08h vote=0x%08h decision=%0s fault_flag=%0d exact_lane_outlier=%0d",
                     scenario_name,
                     control_status_register,
                     dut.atmr_reference_select,
                     dut.atmr_strict_compare_only,
                     dut.atmr_segmented_voter_enable,
                     dut.atmr_threshold,
                     dut.atmr_lane_0_result,
                     dut.atmr_lane_1_result,
                     dut.atmr_lane_2_result,
                     dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3.atmr_voter_circuit.exact_majority_hit,
                     dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3.atmr_voter_circuit.reference_pair_agrees,
                     dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3.atmr_voter_circuit.effective_reference_pair_agrees,
                     dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3.atmr_voter_circuit.effective_any_pair_agrees,
                     dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3.atmr_voter_circuit.median_result,
                     alu_output,
                     decision_name(dut.atmr_voter_decision_type),
                     decision_has_fault(dut.atmr_voter_decision_type),
                     dut.Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3.atmr_voter_circuit.exact_lane_outlier_internal);
        end
    endtask

    task expect_equal;
        input [511 : 0] scenario_name;
        input [31 : 0] actual_value;
        input [31 : 0] expected_value;
        begin
            if (actual_value !== expected_value)
            begin
                $display("ERROR: %0s expected 0x%08h, got 0x%08h", scenario_name, expected_value, actual_value);
                $finish_and_return(1);
            end
        end
    endtask

    task expect_true;
        input [511 : 0] scenario_name;
        input           condition;
        begin
            if (!condition)
            begin
                $display("ERROR: %0s", scenario_name);
                $finish_and_return(1);
            end
        end
    endtask

    task run_segmented_voter_case;
        input [511 : 0] scenario_name;
        input           enable_segmented;
        input           strict_compare_only;
        input [31 : 0]  lane_0_value;
        input [31 : 0]  lane_1_value;
        input [31 : 0]  lane_2_value;
        input           lane_0_accurate;
        input           lane_1_accurate;
        input           lane_2_accurate;
        input [1  : 0]  reference_select;
        input [7  : 0]  full_threshold;
        input [7  : 0]  low_threshold;
        input [31 : 0]  expected_output;
        input [2  : 0]  expected_decision_type;
        begin
            segmented_voter_enable = enable_segmented;
            segmented_strict_compare_only = strict_compare_only;
            segmented_lane_0_result = lane_0_value;
            segmented_lane_1_result = lane_1_value;
            segmented_lane_2_result = lane_2_value;
            segmented_lane_0_uses_accurate = lane_0_accurate;
            segmented_lane_1_uses_accurate = lane_1_accurate;
            segmented_lane_2_uses_accurate = lane_2_accurate;
            segmented_reference_select = reference_select;
            segmented_full_threshold = full_threshold;
            segmented_low_threshold = low_threshold;
            #1;

            $display("[%0s] voter_mode=%0s lane0=0x%08h lane1=0x%08h lane2=0x%08h high_eq=%0d/%0d/%0d low_diff=%0d/%0d/%0d seg_agree=%0d/%0d/%0d decision=%0s output=0x%08h",
                     scenario_name,
                     enable_segmented ? "segmented_voter" : "full_32bit_voter",
                     segmented_lane_0_result,
                     segmented_lane_1_result,
                     segmented_lane_2_result,
                     segmented_high_equal_01,
                     segmented_high_equal_02,
                     segmented_high_equal_12,
                     segmented_low_diff_01,
                     segmented_low_diff_02,
                     segmented_low_diff_12,
                     segmented_seg_agree_01,
                     segmented_seg_agree_02,
                     segmented_seg_agree_12,
                     decision_name(segmented_decision_type),
                     segmented_vote_output);

            expect_equal(scenario_name, segmented_vote_output, expected_output);
            if (segmented_decision_type !== expected_decision_type)
            begin
                $display("ERROR: %0s expected decision %0s, got %0s",
                         scenario_name,
                         decision_name(expected_decision_type),
                         decision_name(segmented_decision_type));
                $finish_and_return(1);
            end
        end
    endtask

    task run_light_wrap_voter_case;
        input [511 : 0] scenario_name;
        input           strict_compare_only;
        input [31 : 0]  lane_0_value;
        input [31 : 0]  lane_1_value;
        input [31 : 0]  lane_2_value;
        input           lane_0_accurate;
        input           lane_1_accurate;
        input           lane_2_accurate;
        input [1  : 0]  reference_select;
        input [7  : 0]  low_threshold;
        input [31 : 0]  expected_output;
        input [2  : 0]  expected_decision_type;
        input           expected_light_agree_01;
        begin
            segmented_voter_enable = 1'b1;
            segmented_strict_compare_only = strict_compare_only;
            segmented_lane_0_result = lane_0_value;
            segmented_lane_1_result = lane_1_value;
            segmented_lane_2_result = lane_2_value;
            segmented_lane_0_uses_accurate = lane_0_accurate;
            segmented_lane_1_uses_accurate = lane_1_accurate;
            segmented_lane_2_uses_accurate = lane_2_accurate;
            segmented_reference_select = reference_select;
            segmented_full_threshold = 8'd0;
            segmented_low_threshold = low_threshold;
            #1;

            $display("[%0s] voter_mode=seg_high_adj_wrap_light lane0=0x%08h lane1=0x%08h lane2=0x%08h high_eq=%0d/%0d/%0d low_diff=%0d/%0d/%0d seg_agree=%0d/%0d/%0d decision=%0s output=0x%08h",
                     scenario_name,
                     segmented_lane_0_result,
                     segmented_lane_1_result,
                     segmented_lane_2_result,
                     light_wrap_high_equal_01,
                     light_wrap_high_equal_02,
                     light_wrap_high_equal_12,
                     light_wrap_low_diff_01,
                     light_wrap_low_diff_02,
                     light_wrap_low_diff_12,
                     light_wrap_seg_agree_01,
                     light_wrap_seg_agree_02,
                     light_wrap_seg_agree_12,
                     decision_name(light_wrap_decision_type),
                     light_wrap_vote_output);

            expect_equal(scenario_name, light_wrap_vote_output, expected_output);
            if (light_wrap_decision_type !== expected_decision_type)
            begin
                $display("ERROR: %0s expected decision %0s, got %0s",
                         scenario_name,
                         decision_name(expected_decision_type),
                         decision_name(light_wrap_decision_type));
                $finish_and_return(1);
            end
            if (light_wrap_seg_agree_01 !== expected_light_agree_01)
            begin
                $display("ERROR: %0s expected light seg_agree_01=%0d, got %0d",
                         scenario_name,
                         expected_light_agree_01,
                         light_wrap_seg_agree_01);
                $finish_and_return(1);
            end
        end
    endtask

    task find_threshold_reference_case;
        input  [31 : 0] csr_value;
        input  [7  : 0] threshold_value;
        output          found;
        output [31 : 0] found_a;
        output [31 : 0] found_b;
        integer lhs_candidate;
        integer rhs_candidate;
        reg [32 : 0] threshold_ext;
        reg [32 : 0] diff_01;
        reg [32 : 0] diff_02;
        reg [32 : 0] diff_12;
        begin : threshold_search_block
            found = 1'b0;
            found_a = 32'd0;
            found_b = 32'd0;
            threshold_ext = {25'd0, threshold_value};

            for (lhs_candidate = 0; lhs_candidate < 1024; lhs_candidate = lhs_candidate + 1)
            begin
                for (rhs_candidate = 0; rhs_candidate < 1024; rhs_candidate = rhs_candidate + 1)
                begin
                    apply_add_vector(lhs_candidate, rhs_candidate, csr_value);

                    diff_01 = abs_diff32(dut.atmr_lane_0_result, dut.atmr_lane_1_result);
                    diff_02 = abs_diff32(dut.atmr_lane_0_result, dut.atmr_lane_2_result);
                    diff_12 = abs_diff32(dut.atmr_lane_1_result, dut.atmr_lane_2_result);

                    if ((dut.atmr_lane_0_result != dut.atmr_lane_1_result) &&
                        (dut.atmr_lane_0_result != dut.atmr_lane_2_result) &&
                        (dut.atmr_lane_1_result != dut.atmr_lane_2_result) &&
                        ((diff_01 <= threshold_ext) || (diff_02 <= threshold_ext)) &&
                        (alu_output == dut.atmr_lane_0_result))
                    begin
                        found = 1'b1;
                        found_a = lhs_candidate;
                        found_b = rhs_candidate;
                        disable threshold_search_block;
                    end
                end
            end
        end
    endtask

    task find_segmented_reference_case;
        input  [31 : 0] csr_value;
        output          found;
        output [31 : 0] found_a;
        output [31 : 0] found_b;
        integer lhs_candidate;
        integer rhs_candidate;
        begin : segmented_search_block
            found = 1'b0;
            found_a = 32'd0;
            found_b = 32'd0;

            for (lhs_candidate = 0; lhs_candidate < 512; lhs_candidate = lhs_candidate + 1)
            begin
                for (rhs_candidate = 0; rhs_candidate < 512; rhs_candidate = rhs_candidate + 1)
                begin
                    apply_add_vector(lhs_candidate, rhs_candidate, csr_value);
                    if ((dut.atmr_voter_decision_type == 3'd4) &&
                        (alu_output == dut.atmr_lane_0_result) &&
                        ((dut.atmr_voter_seg_agree_01 == 1'b1) ||
                         (dut.atmr_voter_seg_agree_02 == 1'b1)))
                    begin
                        found = 1'b1;
                        found_a = lhs_candidate;
                        found_b = rhs_candidate;
                        disable segmented_search_block;
                    end
                end
            end
        end
    endtask

    initial
    begin
        $dumpfile("Arithmetic_Logic_Unit_ATMR_Testbench.vcd");
        $dumpvars(0, Arithmetic_Logic_Unit_ATMR_Testbench);

        opcode    = `OP;
        funct3    = `ADDSUB;
        funct7    = `ADD;
        rs1       = 32'd0;
        rs2       = 32'd0;
        immediate = 32'd0;
        control_status_register = 32'd0;

        run_segmented_voter_case(
            "segmented_exact_majority_priority",
            1'b1,
            1'b0,
            32'h0000_0123,
            32'h0000_0123,
            32'h0000_012A,
            1'b1,
            1'b1,
            1'b0,
            2'b11,
            8'd0,
            8'd8,
            32'h0000_0123,
            3'd0
        );

        run_segmented_voter_case(
            "segmented_high_equal_low_close_reference",
            1'b1,
            1'b0,
            32'h0000_0120,
            32'h0000_0125,
            32'h0000_0180,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd0,
            8'd8,
            32'h0000_0120,
            3'd4
        );

        run_segmented_voter_case(
            "segmented_high_equal_low_not_close",
            1'b1,
            1'b0,
            32'h0000_0100,
            32'h0000_01FF,
            32'h0000_0200,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd0,
            8'd8,
            32'h0000_0100,
            3'd6
        );

        run_segmented_voter_case(
            "segmented_reject_low_only_match",
            1'b1,
            1'b0,
            32'h0000_0103,
            32'h0000_0203,
            32'h0000_0104,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd0,
            8'd8,
            32'h0000_0103,
            3'd4
        );
        expect_true("segmented low-only match must not create seg_agree_01", !segmented_seg_agree_01);

        run_segmented_voter_case(
            "segmented_cross_boundary_pair_rejected",
            1'b1,
            1'b0,
            32'h0000_0100,
            32'h0000_00FF,
            32'h0000_0101,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd0,
            8'd8,
            32'h0000_0100,
            3'd4
        );
        expect_true("segmented cross-boundary pair must reject lane0/lane1 high mismatch", !segmented_seg_agree_01);

        run_light_wrap_voter_case(
            "light_wrap_original_segmented_accept",
            1'b0,
            32'h0000_0120,
            32'h0000_0125,
            32'h0000_0180,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0120,
            3'd4,
            1'b1
        );

        run_light_wrap_voter_case(
            "light_wrap_low_over_threshold_reject",
            1'b0,
            32'h0000_0100,
            32'h0000_01FF,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0100,
            3'd6,
            1'b0
        );

        run_light_wrap_voter_case(
            "light_wrap_cross_boundary_accept",
            1'b0,
            32'h0000_0100,
            32'h0000_00FF,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0100,
            3'd4,
            1'b1
        );
        expect_true("original segmented must still reject cross-boundary lane0/lane1",
                    !segmented_seg_agree_01 && light_wrap_seg_agree_01);

        run_light_wrap_voter_case(
            "light_wrap_cross_boundary_reverse_accept",
            1'b0,
            32'h0000_00FF,
            32'h0000_0100,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_00FF,
            3'd4,
            1'b1
        );

        run_light_wrap_voter_case(
            "light_wrap_adjacent_non_boundary_reject",
            1'b0,
            32'h0000_0100,
            32'h0000_0000,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0100,
            3'd6,
            1'b0
        );

        run_light_wrap_voter_case(
            "light_wrap_high_large_diff_reject",
            1'b0,
            32'h0000_0103,
            32'h0000_0403,
            32'h0000_0120,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0103,
            3'd6,
            1'b0
        );

        run_light_wrap_voter_case(
            "light_wrap_adjacent_low_not_boundary_reject",
            1'b0,
            32'h0000_0180,
            32'h0000_0080,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0180,
            3'd6,
            1'b0
        );

        run_light_wrap_voter_case(
            "light_wrap_strict_reference_fallback",
            1'b1,
            32'h0000_0100,
            32'h0000_00FF,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0100,
            3'd1,
            1'b1
        );

        run_segmented_voter_case(
            "segmented_strict_reference_fallback",
            1'b1,
            1'b1,
            32'h0000_0120,
            32'h0000_0125,
            32'h0000_0180,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd0,
            8'd8,
            32'h0000_0120,
            3'd1
        );

        run_segmented_voter_case(
            "segmented_f_atmr_median_from_nonref_agreement",
            1'b1,
            1'b0,
            32'h0000_0120,
            32'h0000_0125,
            32'h0000_0300,
            1'b0,
            1'b0,
            1'b0,
            2'b10,
            8'd0,
            8'd8,
            32'h0000_0125,
            3'd5
        );

        run_segmented_voter_case(
            "segmented_f_atmr_no_agreement_median",
            1'b1,
            1'b0,
            32'h0000_0100,
            32'h0000_02FF,
            32'h0000_0300,
            1'b0,
            1'b0,
            1'b0,
            2'b00,
            8'd0,
            8'd8,
            32'h0000_02FF,
            3'd7
        );

        run_segmented_voter_case(
            "full_32bit_voter_compatibility",
            1'b0,
            1'b0,
            32'h0000_0120,
            32'h0000_0125,
            32'h0000_0180,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            8'd8,
            32'h0000_0120,
            3'd2
        );

        mixed_majority_csr = build_atmr_csr(
            ATMR_LANE_ACCURATE,
            ATMR_LANE_ACCURATE,
            ATMR_LANE_SETA,
            2'b11,
            1'b0,
            8'd4,
            8'h00
        );

        threshold_csr = build_atmr_csr(
            ATMR_LANE_ACCURATE,
            ATMR_LANE_CSA,
            ATMR_LANE_SETA,
            2'b11,
            1'b0,
            8'd8,
            8'h00
        );
        segmented_csr = threshold_csr;
        segmented_csr[12] = 1'b1;
        segmented_csr[15 : 13] = 3'b000; // low threshold defaults to 8

        strict_csr = build_atmr_csr(
            ATMR_LANE_ACCURATE,
            ATMR_LANE_CSA,
            ATMR_LANE_SETA,
            2'b11,
            1'b1,
            8'd0,
            8'h00
        );

        fatmr_csr = build_atmr_csr(
            ATMR_LANE_SETA,
            ATMR_LANE_CSA,
            ATMR_LANE_SETA,
            2'b00,
            1'b0,
            8'd0,
            8'h00
        );

        // 基础精确路径
        apply_add_vector(TEST_A, TEST_B, 32'h0000_0000);
        show_atmr_integration_state("accurate_mode_baseline");
        expect_equal("accurate mode should still produce the exact sum", alu_output, EXACT_SUM);

        // 一个精确 + 一个精确 + 一个近似：直接形成精确多数表决
        apply_add_vector(TEST_A, TEST_B, mixed_majority_csr);
        show_atmr_integration_state("atmr_two_accurate_one_seta");
        expect_equal("ATMR exact-majority output", alu_output, EXACT_SUM);
        expect_true("ATMR mixed-majority should keep lane0 accurate", dut.atmr_lane_0_result == EXACT_SUM);
        expect_true("ATMR mixed-majority should keep lane1 accurate", dut.atmr_lane_1_result == EXACT_SUM);
        expect_true("ATMR mixed-majority should show a differing SETA lane", dut.atmr_lane_2_result != EXACT_SUM);

        // 搜索一个能触发阈值投票的向量：无精确多数，但参考精确 lane 与另一条路径落在阈值内。
        find_threshold_reference_case(threshold_csr, 8'd8, threshold_case_found, threshold_case_a, threshold_case_b);
        expect_true("failed to find a threshold-aware ATMR test vector", threshold_case_found);

        apply_add_vector(threshold_case_a, threshold_case_b, threshold_csr);
        show_atmr_integration_state("atmr_one_accurate_csa_seta_threshold");
        expect_true("threshold-aware case should avoid exact majority",
                    (dut.atmr_lane_0_result != dut.atmr_lane_1_result) &&
                    (dut.atmr_lane_0_result != dut.atmr_lane_2_result) &&
                    (dut.atmr_lane_1_result != dut.atmr_lane_2_result));
        expect_equal("threshold-aware voter should keep the accurate reference lane",
                     alu_output,
                     dut.atmr_lane_0_result);

        // CSR 接入验证：启用 segmented voter 后，可通过高位一致 + 低位阈值触发参考 lane 表决。
        find_segmented_reference_case(segmented_csr, segmented_case_found, segmented_case_a, segmented_case_b);
        expect_true("failed to find a segmented-voter CSR test vector", segmented_case_found);
        apply_add_vector(segmented_case_a, segmented_case_b, segmented_csr);
        show_atmr_integration_state("segmented_voter_csr_reference_agreement");
        expect_equal("segmented voter should keep the accurate reference lane",
                     alu_output,
                     dut.atmr_lane_0_result);
        expect_true("segmented voter should report segmented reference agreement",
                    dut.atmr_voter_decision_type == 3'd4);
        $display("[segmented_csr_reference_agreement] a=0x%08h b=0x%08h lane0=0x%08h lane1=0x%08h lane2=0x%08h high_eq=%0d/%0d/%0d low_diff=%0d/%0d/%0d seg_agree=%0d/%0d/%0d output=0x%08h",
                 segmented_case_a,
                 segmented_case_b,
                 dut.atmr_lane_0_result,
                 dut.atmr_lane_1_result,
                 dut.atmr_lane_2_result,
                 dut.atmr_voter_high_equal_01,
                 dut.atmr_voter_high_equal_02,
                 dut.atmr_voter_high_equal_12,
                 dut.atmr_voter_low_diff_01,
                 dut.atmr_voter_low_diff_02,
                 dut.atmr_voter_low_diff_12,
                 dut.atmr_voter_seg_agree_01,
                 dut.atmr_voter_seg_agree_02,
                 dut.atmr_voter_seg_agree_12,
                 alu_output);

        // strict 模式下不允许阈值近似一致，未形成精确多数时直接回退到参考 lane。
        apply_add_vector(threshold_case_a, threshold_case_b, strict_csr);
        show_atmr_integration_state("strict_reference_fallback");
        expect_true("strict ATMR case should still avoid exact majority",
                    (dut.atmr_lane_0_result != dut.atmr_lane_1_result) &&
                    (dut.atmr_lane_0_result != dut.atmr_lane_2_result) &&
                    (dut.atmr_lane_1_result != dut.atmr_lane_2_result));
        expect_equal("strict ATMR voter should fall back to the accurate reference lane",
                     alu_output,
                     dut.atmr_lane_0_result);

        // F-ATMR：三路都选择近似单元，其中两路 SETA 形成近似多数。
        apply_add_vector(TEST_A, TEST_B, fatmr_csr);
        show_atmr_integration_state("fatmr_seta_csa_seta");
        expect_true("F-ATMR should not expose an accurate lane",
                    !dut.atmr_lane_0_uses_accurate &&
                    !dut.atmr_lane_1_uses_accurate &&
                    !dut.atmr_lane_2_uses_accurate);
        expect_true("F-ATMR should form a SETA majority", dut.atmr_lane_0_result == dut.atmr_lane_2_result);
        expect_equal("F-ATMR voter should output the approximate SETA majority",
                     alu_output,
                     dut.atmr_lane_0_result);

        $display("ATMR integration test passed.");
        $finish_and_return(0);
    end
endmodule
