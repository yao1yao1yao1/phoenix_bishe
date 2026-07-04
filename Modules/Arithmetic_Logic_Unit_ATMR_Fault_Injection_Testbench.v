`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench;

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

    reg [31 : 0] triple_accurate_csr;
    reg [31 : 0] mixed_atmr_csr;
    reg [31 : 0] fatmr_csr;

    reg          mixed_vector_found;
    reg [31 : 0] mixed_vector_a;
    reg [31 : 0] mixed_vector_b;

    reg          fatmr_vector_found;
    reg [31 : 0] fatmr_vector_a;
    reg [31 : 0] fatmr_vector_b;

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
    segmented_fault_voter_dut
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
    light_wrap_fault_voter_dut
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

    task show_fault_injection_state;
        input [511 : 0] scenario_name;
        begin
            $display("ATMR_FAULT_DEBUG scenario=%0s csr=0x%08h ref_sel=%0d strict=%0d seg=%0d threshold=%0d lane0=0x%08h lane1=0x%08h lane2=0x%08h exact_majority_hit=%0d reference_pair_agrees=%0d effective_reference_pair_agrees=%0d effective_any_pair_agrees=%0d median=0x%08h vote=0x%08h decision=%0s fault_flag=%0d exact_lane_outlier=%0d",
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

    task run_segmented_fault_case;
        input [511 : 0] scenario_name;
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
        begin
            segmented_voter_enable = 1'b1;
            segmented_strict_compare_only = 1'b0;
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

            $display("[%0s] voter_mode=segmented_voter lane0=0x%08h lane1=0x%08h lane2=0x%08h high_eq=%0d/%0d/%0d low_diff=%0d/%0d/%0d seg_agree=%0d/%0d/%0d decision=%0s output=0x%08h",
                     scenario_name,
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

    task run_light_wrap_fault_case;
        input [511 : 0] scenario_name;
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
            segmented_strict_compare_only = 1'b0;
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

    task find_consensus_vector;
        input  [511 : 0] scenario_name;
        input  [31 : 0] csr_value;
        output          found;
        output [31 : 0] found_a;
        output [31 : 0] found_b;
        integer lhs_candidate;
        integer rhs_candidate;
        reg [31 : 0] exact_sum;
        begin : consensus_search_block
            found = 1'b0;
            found_a = 32'd0;
            found_b = 32'd0;

            for (lhs_candidate = 1; lhs_candidate < 256; lhs_candidate = lhs_candidate + 1)
            begin
                for (rhs_candidate = 1; rhs_candidate < 256; rhs_candidate = rhs_candidate + 1)
                begin
                    apply_add_vector(lhs_candidate, rhs_candidate, csr_value);
                    exact_sum = lhs_candidate + rhs_candidate;

                    if ((dut.atmr_lane_0_result == exact_sum) &&
                        (dut.atmr_lane_1_result == exact_sum) &&
                        (dut.atmr_lane_2_result == exact_sum) &&
                        (alu_output == exact_sum))
                    begin
                        found = 1'b1;
                        found_a = lhs_candidate;
                        found_b = rhs_candidate;
                        $display("[%0s] consensus vector found: a=0x%08h b=0x%08h sum=0x%08h",
                                 scenario_name, found_a, found_b, exact_sum);
                        disable consensus_search_block;
                    end
                end
            end
        end
    endtask

    task inject_single_lane_fault_and_expect_masking;
        input [511 : 0] scenario_name;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        input [31 : 0] csr_value;
        input integer  lane_index;
        input [31 : 0] fault_mask;
        reg   [31 : 0] expected_sum;
        reg   [31 : 0] healthy_lane_result;
        reg   [31 : 0] forced_lane_result;
        begin
            apply_add_vector(lhs, rhs, csr_value);
            expected_sum = lhs + rhs;

            case (lane_index)
                0:
                begin
                    healthy_lane_result = dut.atmr_lane_0_result;
                    forced_lane_result = healthy_lane_result ^ fault_mask;
                    force dut.atmr_lane_0_result = forced_lane_result;
                end
                1:
                begin
                    healthy_lane_result = dut.atmr_lane_1_result;
                    forced_lane_result = healthy_lane_result ^ fault_mask;
                    force dut.atmr_lane_1_result = forced_lane_result;
                end
                2:
                begin
                    healthy_lane_result = dut.atmr_lane_2_result;
                    forced_lane_result = healthy_lane_result ^ fault_mask;
                    force dut.atmr_lane_2_result = forced_lane_result;
                end
                default:
                begin
                    $display("ERROR: %0s invalid lane index %0d", scenario_name, lane_index);
                    $finish_and_return(1);
                end
            endcase

            #1;

            show_fault_injection_state(scenario_name);

            case (lane_index)
                0: expect_true("fault injection on lane0 did not change the lane result",
                               dut.atmr_lane_0_result !== healthy_lane_result);
                1: expect_true("fault injection on lane1 did not change the lane result",
                               dut.atmr_lane_1_result !== healthy_lane_result);
                2: expect_true("fault injection on lane2 did not change the lane result",
                               dut.atmr_lane_2_result !== healthy_lane_result);
            endcase

            $display("[%0s] lane=%0d fault_mask=0x%08h healthy_out=0x%08h voted_out=0x%08h",
                     scenario_name, lane_index, fault_mask, healthy_lane_result, alu_output);

            expect_equal(scenario_name, alu_output, expected_sum);

            case (lane_index)
                0: release dut.atmr_lane_0_result;
                1: release dut.atmr_lane_1_result;
                2: release dut.atmr_lane_2_result;
            endcase

            #1;
            expect_equal("ATMR output should recover after releasing the injected fault", alu_output, expected_sum);
        end
    endtask

    task inject_double_lane_fault_and_expect_failure;
        input [511 : 0] scenario_name;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        input [31 : 0] csr_value;
        input [31 : 0] forced_wrong_value;
        reg   [31 : 0] expected_sum;
        begin
            apply_add_vector(lhs, rhs, csr_value);
            expected_sum = lhs + rhs;

            force dut.atmr_lane_0_result = forced_wrong_value;
            force dut.atmr_lane_1_result = forced_wrong_value;
            #1;

            show_fault_injection_state(scenario_name);

            $display("[%0s] double fault forced lane0/lane1 to 0x%08h, voted_out=0x%08h",
                     scenario_name, forced_wrong_value, alu_output);

            expect_true("double-lane fault should break the single-fault masking guarantee",
                        alu_output !== expected_sum);

            release dut.atmr_lane_0_result;
            release dut.atmr_lane_1_result;
            #1;
            expect_equal("ATMR output should recover after releasing the double fault", alu_output, expected_sum);
        end
    endtask

    initial
    begin
        $dumpfile("Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.vcd");
        $dumpvars(0, Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench);

        opcode    = `OP;
        funct3    = `ADDSUB;
        funct7    = `ADD;
        rs1       = 32'd0;
        rs2       = 32'd0;
        immediate = 32'd0;
        control_status_register = 32'd0;

        triple_accurate_csr = build_atmr_csr(
            ATMR_LANE_ACCURATE,
            ATMR_LANE_ACCURATE,
            ATMR_LANE_ACCURATE,
            2'b11,
            1'b0,
            8'd0,
            8'h00
        );

        mixed_atmr_csr = build_atmr_csr(
            ATMR_LANE_ACCURATE,
            ATMR_LANE_CSA,
            ATMR_LANE_SETA,
            2'b11,
            1'b0,
            8'd8,
            8'hFF
        );

        fatmr_csr = build_atmr_csr(
            ATMR_LANE_SETA,
            ATMR_LANE_CSA,
            ATMR_LANE_SETA,
            2'b00,
            1'b0,
            8'd8,
            8'hFF
        );

        run_segmented_fault_case(
            "segmented_high_bit_fault_rejected",
            32'h0000_0123,
            32'h0001_0123,
            32'h0000_0130,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0123,
            3'd6
        );
        expect_true("segmented high-bit fault must not form low-only agreement",
                    !segmented_seg_agree_01);

        run_segmented_fault_case(
            "segmented_low_bit_fault_tolerated",
            32'h0000_0120,
            32'h0000_0128,
            32'h0000_0180,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0120,
            3'd4
        );

        run_segmented_fault_case(
            "segmented_low_bit_fault_over_threshold",
            32'h0000_0120,
            32'h0000_0130,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0120,
            3'd6
        );

        run_light_wrap_fault_case(
            "light_wrap_low_bit_fault_tolerated",
            32'h0000_0120,
            32'h0000_0128,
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

        run_light_wrap_fault_case(
            "light_wrap_low_bit_fault_over_threshold",
            32'h0000_0120,
            32'h0000_0130,
            32'h0000_0300,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0120,
            3'd6,
            1'b0
        );

        run_light_wrap_fault_case(
            "light_wrap_high_bit_fault_rejected",
            32'h0000_0123,
            32'h0004_0123,
            32'h0000_0130,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0000_0123,
            3'd6,
            1'b0
        );

        run_light_wrap_fault_case(
            "light_wrap_boundary_small_deviation_tolerated",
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
        expect_true("original segmented must reject boundary-small lane0/lane1 pair",
                    !segmented_seg_agree_01 && light_wrap_seg_agree_01);

        run_light_wrap_fault_case(
            "light_wrap_adjacent_non_boundary_fault_rejected",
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

        run_segmented_fault_case(
            "segmented_double_lane_high_fault_limit",
            32'h0000_0123,
            32'h0002_0123,
            32'h0002_0123,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            32'h0002_0123,
            3'd0
        );
        expect_true("double-lane high fault is a negative control beyond single-fault masking",
                    segmented_vote_output !== 32'h0000_0123);

        // TMR 基线：三个精确 lane，单路故障应完全被屏蔽。
        inject_single_lane_fault_and_expect_masking("triple_accurate_lane0_fault",
                                                    32'h0000_0015,
                                                    32'h0000_0022,
                                                    triple_accurate_csr,
                                                    0,
                                                    32'h0000_0040);
        inject_single_lane_fault_and_expect_masking("triple_accurate_lane1_fault",
                                                    32'h0000_0015,
                                                    32'h0000_0022,
                                                    triple_accurate_csr,
                                                    1,
                                                    32'h0000_0800);
        inject_single_lane_fault_and_expect_masking("triple_accurate_lane2_fault",
                                                    32'h0000_0015,
                                                    32'h0000_0022,
                                                    triple_accurate_csr,
                                                    2,
                                                    32'h0400_0000);

        // ATMR：一个精确 + 两个近似，在满足“至多一个模块偏离精确值”的安全向量上验证单故障可屏蔽。
        find_consensus_vector("mixed_atmr_consensus", mixed_atmr_csr, mixed_vector_found, mixed_vector_a, mixed_vector_b);
        expect_true("failed to find a consensus vector for mixed ATMR fault injection", mixed_vector_found);

        inject_single_lane_fault_and_expect_masking("mixed_atmr_lane0_fault",
                                                    mixed_vector_a,
                                                    mixed_vector_b,
                                                    mixed_atmr_csr,
                                                    0,
                                                    32'h0000_0100);
        inject_single_lane_fault_and_expect_masking("mixed_atmr_lane1_fault",
                                                    mixed_vector_a,
                                                    mixed_vector_b,
                                                    mixed_atmr_csr,
                                                    1,
                                                    32'h0001_0000);
        inject_single_lane_fault_and_expect_masking("mixed_atmr_lane2_fault",
                                                    mixed_vector_a,
                                                    mixed_vector_b,
                                                    mixed_atmr_csr,
                                                    2,
                                                    32'h1000_0000);

        // F-ATMR：三个近似 lane，只要健康输出形成多数，也能屏蔽单 lane 瞬态故障。
        find_consensus_vector("fatmr_consensus", fatmr_csr, fatmr_vector_found, fatmr_vector_a, fatmr_vector_b);
        expect_true("failed to find a consensus vector for F-ATMR fault injection", fatmr_vector_found);

        inject_single_lane_fault_and_expect_masking("fatmr_lane0_fault",
                                                    fatmr_vector_a,
                                                    fatmr_vector_b,
                                                    fatmr_csr,
                                                    0,
                                                    32'h0000_0004);
        inject_single_lane_fault_and_expect_masking("fatmr_lane1_fault",
                                                    fatmr_vector_a,
                                                    fatmr_vector_b,
                                                    fatmr_csr,
                                                    1,
                                                    32'h0000_0400);
        inject_single_lane_fault_and_expect_masking("fatmr_lane2_fault",
                                                    fatmr_vector_a,
                                                    fatmr_vector_b,
                                                    fatmr_csr,
                                                    2,
                                                    32'h0080_0000);

        // 负对照：两条 lane 同时被注入相同错误时，不再满足单故障屏蔽假设。
        inject_double_lane_fault_and_expect_failure("triple_accurate_double_fault_limit",
                                                    32'h0000_0015,
                                                    32'h0000_0022,
                                                    triple_accurate_csr,
                                                    32'hDEAD_BEEF);

        $display("ATMR fault injection test passed.");
        $finish_and_return(0);
    end
endmodule
