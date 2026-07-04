`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_ATMR_Voter_Compare_Testbench;

    localparam [2 : 0] VOTER_DECISION_EXACT_MAJORITY                 = 3'd0;
    localparam [2 : 0] VOTER_DECISION_STRICT_REFERENCE_FALLBACK      = 3'd1;
    localparam [2 : 0] VOTER_DECISION_FULL_REFERENCE_AGREEMENT       = 3'd2;
    localparam [2 : 0] VOTER_DECISION_FULL_MEDIAN_FALLBACK           = 3'd3;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT  = 3'd4;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK      = 3'd5;
    localparam [2 : 0] VOTER_DECISION_ACCURATE_LANE_FALLBACK         = 3'd6;
    localparam [2 : 0] VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK         = 3'd7;

    reg  [31 : 0] lane_0_result;
    reg  [31 : 0] lane_1_result;
    reg  [31 : 0] lane_2_result;
    reg           lane_0_uses_accurate;
    reg           lane_1_uses_accurate;
    reg           lane_2_uses_accurate;
    reg  [1  : 0] reference_select;
    reg           strict_compare_only;
    reg  [7  : 0] agreement_threshold;
    reg           segmented_voter_enable;
    reg  [7  : 0] low_agreement_threshold;

    wire [31 : 0] vote_result;
    wire [2  : 0] decision_type;
    wire          high_equal_01;
    wire          high_equal_02;
    wire          high_equal_12;
    wire [7  : 0] low_diff_01;
    wire [7  : 0] low_diff_02;
    wire [7  : 0] low_diff_12;
    wire          seg_agree_01;
    wire          seg_agree_02;
    wire          seg_agree_12;

`ifdef USE_SEGMENTED_ET_VOTER
    wire          fault_flag;
    wire          exact_lane_outlier;
    wire          boundary_12;
`else
    wire          fault_flag;
    wire          exact_lane_outlier;
    wire          boundary_12;
`endif

    integer total_cases;
    integer passed_cases;

    function [255 : 0] voter_name;
        input dummy;
        begin
`ifdef USE_SEGMENTED_ET_VOTER
            voter_name = "segmented_error_tolerant_voter";
`else
            voter_name = "full_32bit_voter";
`endif
        end
    endfunction

    function [255 : 0] decision_name;
        input [2 : 0] value;
        begin
            case (value)
                VOTER_DECISION_EXACT_MAJORITY:                decision_name = "exact_majority";
                VOTER_DECISION_STRICT_REFERENCE_FALLBACK:     decision_name = "strict_reference_fallback";
                VOTER_DECISION_FULL_REFERENCE_AGREEMENT:      decision_name = "full_reference_agreement";
                VOTER_DECISION_FULL_MEDIAN_FALLBACK:          decision_name = "full_median_fallback";
                VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT: decision_name = "segmented_reference_agreement";
                VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK:     decision_name = "segmented_median_fallback";
                VOTER_DECISION_ACCURATE_LANE_FALLBACK:        decision_name = "accurate_lane_fallback";
                default:                                      decision_name = "f_atmr_median_fallback";
            endcase
        end
    endfunction

    function [31 : 0] signed_median3;
        input [31 : 0] a;
        input [31 : 0] b;
        input [31 : 0] c;
        begin
            if (($signed(a) >= $signed(b) && $signed(a) <= $signed(c)) ||
                ($signed(a) <= $signed(b) && $signed(a) >= $signed(c)))
                signed_median3 = a;
            else if (($signed(b) >= $signed(a) && $signed(b) <= $signed(c)) ||
                     ($signed(b) <= $signed(a) && $signed(b) >= $signed(c)))
                signed_median3 = b;
            else
                signed_median3 = c;
        end
    endfunction

    function decision_has_fault;
        input [2 : 0] value;
        begin
            case (value)
                VOTER_DECISION_EXACT_MAJORITY,
                VOTER_DECISION_FULL_REFERENCE_AGREEMENT,
                VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT:
                    decision_has_fault = 1'b0;
                default:
                    decision_has_fault = 1'b1;
            endcase
        end
    endfunction

`ifdef USE_SEGMENTED_ET_VOTER
    atmr_segmented_et_voter_wrapper
    #(
        .WIDTH(32),
        .LOW_WIDTH(8)
    )
    dut
    (
        .lane_0_result           (   lane_0_result            ),
        .lane_1_result           (   lane_1_result            ),
        .lane_2_result           (   lane_2_result            ),
        .lane_0_uses_accurate    (   lane_0_uses_accurate     ),
        .lane_1_uses_accurate    (   lane_1_uses_accurate     ),
        .lane_2_uses_accurate    (   lane_2_uses_accurate     ),
        .reference_select        (   reference_select         ),
        .strict_compare_only     (   strict_compare_only      ),
        .agreement_threshold     (   agreement_threshold      ),
        .segmented_voter_enable  (   segmented_voter_enable   ),
        .low_agreement_threshold (   low_agreement_threshold  ),
        .vote_result             (   vote_result              ),
        .decision_type           (   decision_type            ),
        .high_equal_01           (   high_equal_01            ),
        .high_equal_02           (   high_equal_02            ),
        .high_equal_12           (   high_equal_12            ),
        .low_diff_01             (   low_diff_01              ),
        .low_diff_02             (   low_diff_02              ),
        .low_diff_12             (   low_diff_12              ),
        .seg_agree_01            (   seg_agree_01             ),
        .seg_agree_02            (   seg_agree_02             ),
        .seg_agree_12            (   seg_agree_12             ),
        .fault_flag              (   fault_flag               ),
        .exact_lane_outlier      (   exact_lane_outlier       ),
        .boundary_12             (   boundary_12              )
    );
`else
    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b0)
    )
    dut
    (
        .lane_0_result           (   lane_0_result            ),
        .lane_1_result           (   lane_1_result            ),
        .lane_2_result           (   lane_2_result            ),
        .lane_0_uses_accurate    (   lane_0_uses_accurate     ),
        .lane_1_uses_accurate    (   lane_1_uses_accurate     ),
        .lane_2_uses_accurate    (   lane_2_uses_accurate     ),
        .reference_select        (   reference_select         ),
        .strict_compare_only     (   strict_compare_only      ),
        .agreement_threshold     (   agreement_threshold      ),
        .segmented_voter_enable  (   segmented_voter_enable   ),
        .low_agreement_threshold (   low_agreement_threshold  ),
        .vote_result             (   vote_result              ),
        .decision_type           (   decision_type            ),
        .high_equal_01           (   high_equal_01            ),
        .high_equal_02           (   high_equal_02            ),
        .high_equal_12           (   high_equal_12            ),
        .low_diff_01             (   low_diff_01              ),
        .low_diff_02             (   low_diff_02              ),
        .low_diff_12             (   low_diff_12              ),
        .seg_agree_01            (   seg_agree_01             ),
        .seg_agree_02            (   seg_agree_02             ),
        .seg_agree_12            (   seg_agree_12             )
    );

    assign fault_flag = decision_has_fault(decision_type);
    assign exact_lane_outlier = dut.exact_lane_outlier_internal;
    assign boundary_12 = 1'b0;
`endif

    task expect_true;
        input [511 : 0] scenario_name;
        input [511 : 0] message;
        input           condition;
        begin
            if (!condition)
            begin
                $display("FAIL: %0s -- %0s", scenario_name, message);
                $finish_and_return(1);
            end
        end
    endtask

    task run_case;
        input [255 : 0] case_name;
        input [31 : 0]  lane0_value;
        input [31 : 0]  lane1_value;
        input [31 : 0]  lane2_value;
        input           lane0_accurate;
        input           lane1_accurate;
        input           lane2_accurate;
        input [1  : 0]  ref_sel;
        input           strict_mode;
        input [7  : 0]  full_threshold;
        input [31 : 0]  expected_vote;
        input [2  : 0]  expected_decision;
        input           expected_fault;
        input           expected_outlier;
        input [255 : 0] notes;
        begin
            lane_0_result = lane0_value;
            lane_1_result = lane1_value;
            lane_2_result = lane2_value;
            lane_0_uses_accurate = lane0_accurate;
            lane_1_uses_accurate = lane1_accurate;
            lane_2_uses_accurate = lane2_accurate;
            reference_select = ref_sel;
            strict_compare_only = strict_mode;
            agreement_threshold = full_threshold;
            segmented_voter_enable = 1'b0;
            low_agreement_threshold = 8'd8;
            #1;

            total_cases = total_cases + 1;

            expect_true(case_name, "unexpected vote_result", vote_result === expected_vote);
            expect_true(case_name, "unexpected decision_type", decision_type === expected_decision);
            expect_true(case_name, "unexpected fault_flag", fault_flag === expected_fault);
            expect_true(case_name, "unexpected exact_lane_outlier", exact_lane_outlier === expected_outlier);

            passed_cases = passed_cases + 1;
            $display("CASE_RESULT voter=%0s case=%0s pass=1 vote=0x%08h decision=%0s fault=%0d outlier=%0d high_eq=%0d/%0d/%0d low_diff=%0d/%0d/%0d seg=%0d/%0d/%0d boundary12=%0d notes=%0s",
                     voter_name(1'b0),
                     case_name,
                     vote_result,
                     decision_name(decision_type),
                     fault_flag,
                     exact_lane_outlier,
                     high_equal_01,
                     high_equal_02,
                     high_equal_12,
                     low_diff_01,
                     low_diff_02,
                     low_diff_12,
                     seg_agree_01,
                     seg_agree_02,
                     seg_agree_12,
                     boundary_12,
                     notes);
        end
    endtask

    initial
    begin
        total_cases = 0;
        passed_cases = 0;

        lane_0_result = 32'd0;
        lane_1_result = 32'd0;
        lane_2_result = 32'd0;
        lane_0_uses_accurate = 1'b0;
        lane_1_uses_accurate = 1'b0;
        lane_2_uses_accurate = 1'b0;
        reference_select = 2'b00;
        strict_compare_only = 1'b0;
        agreement_threshold = 8'd8;
        segmented_voter_enable = 1'b0;
        low_agreement_threshold = 8'd8;

`ifdef USE_SEGMENTED_ET_VOTER
        run_case("case1_exact_majority_path", 32'h00000100, 32'h00000100, 32'h00000108, 1'b1, 1'b1, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000100, VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT, 1'b0, 1'b0, "two accurate lanes agree; segmented path returns reference by seg_01");
        run_case("case2_single_exact_supported", 32'h00000200, 32'h00000204, 32'h00001000, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000200, VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT, 1'b0, 1'b0, "single exact lane supported by one approximate lane");
        run_case("case3_exact_high_outlier", 32'h00001000, 32'h00000205, 32'h00000209, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000209, VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK, 1'b1, 1'b1, "exact lane high-side outlier, approximate pair supports each other");
        run_case("case4_exact_low_outlier", 32'h00000010, 32'h00000205, 32'h00000209, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000205, VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK, 1'b1, 1'b1, "exact lane low-side outlier, approximate pair supports each other");
        run_case("case5_strict_exact_outlier_guard", 32'h00001000, 32'h00000205, 32'h00000209, 1'b1, 1'b0, 1'b0, 2'b11, 1'b1, 8'd8,
                 32'h00000209, VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK, 1'b1, 1'b1, "strict mode still blocks lone exact outlier");
        run_case("case6_three_way_unrelated", 32'h00000100, 32'h00000400, 32'h00000800, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000100, VOTER_DECISION_ACCURATE_LANE_FALLBACK, 1'b1, 1'b0, "no pair agrees; wrapper falls back to exact lane");
        run_case("case7_two_accurate_one_approx", 32'h00000300, 32'h00000300, 32'h00000308, 1'b1, 1'b1, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000300, VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT, 1'b0, 1'b0, "conservative ATMR path remains stable");
        run_case("case8_boundary_pair_close", 32'h00001000, 32'h000001FB, 32'h00000202, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000202, VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK, 1'b1, 1'b1, "r1/r2 boundary-near structural agreement");
        run_case("case9_fatmr_pair_close", 32'h00001000, 32'h00000205, 32'h00000209, 1'b0, 1'b0, 1'b0, 2'b00, 1'b0, 8'd8,
                 32'h00000209, VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK, 1'b1, 1'b0, "F-ATMR uses median when only approximate pair agrees");
`else
        run_case("case1_exact_majority_path", 32'h00000100, 32'h00000100, 32'h00000108, 1'b1, 1'b1, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000100, VOTER_DECISION_EXACT_MAJORITY, 1'b0, 1'b0, "full voter keeps exact majority priority");
        run_case("case2_single_exact_supported", 32'h00000200, 32'h00000204, 32'h00001000, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000200, VOTER_DECISION_FULL_REFERENCE_AGREEMENT, 1'b0, 1'b0, "single exact lane supported by one approximate lane");
        run_case("case3_exact_high_outlier", 32'h00001000, 32'h00000205, 32'h00000209, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000209, VOTER_DECISION_FULL_MEDIAN_FALLBACK, 1'b1, 1'b1, "exact lane high-side outlier, approximate pair supports each other");
        run_case("case4_exact_low_outlier", 32'h00000010, 32'h00000205, 32'h00000209, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000205, VOTER_DECISION_FULL_MEDIAN_FALLBACK, 1'b1, 1'b1, "exact lane low-side outlier, approximate pair supports each other");
        run_case("case5_strict_exact_outlier_guard", 32'h00001000, 32'h00000205, 32'h00000209, 1'b1, 1'b0, 1'b0, 2'b11, 1'b1, 8'd8,
                 32'h00000209, VOTER_DECISION_FULL_MEDIAN_FALLBACK, 1'b1, 1'b1, "strict mode no longer trusts a lone exact outlier");
        run_case("case6_three_way_unrelated", 32'h00000100, 32'h00000400, 32'h00000800, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000100, VOTER_DECISION_ACCURATE_LANE_FALLBACK, 1'b1, 1'b0, "no pair agrees; full voter falls back to exact lane");
        run_case("case7_two_accurate_one_approx", 32'h00000300, 32'h00000300, 32'h00000308, 1'b1, 1'b1, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000300, VOTER_DECISION_EXACT_MAJORITY, 1'b0, 1'b0, "conservative ATMR path remains exact-majority dominated");
        run_case("case8_boundary_pair_close", 32'h00001000, 32'h000001FB, 32'h00000202, 1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                 32'h00000202, VOTER_DECISION_FULL_MEDIAN_FALLBACK, 1'b1, 1'b1, "full voter also sees a close approximate pair numerically");
        run_case("case9_fatmr_pair_close", 32'h00001000, 32'h00000205, 32'h00000209, 1'b0, 1'b0, 1'b0, 2'b00, 1'b0, 8'd8,
                 32'h00000209, VOTER_DECISION_FULL_MEDIAN_FALLBACK, 1'b1, 1'b0, "F-ATMR uses median when only one approximate pair is close");
`endif

        $display("UNIT_SUMMARY voter=%0s total=%0d passed=%0d failed=%0d",
                 voter_name(1'b0), total_cases, passed_cases, total_cases - passed_cases);
        $display("ATMR VOTER COMPARE UNIT TEST PASSED");
        $finish_and_return(0);
    end

endmodule
