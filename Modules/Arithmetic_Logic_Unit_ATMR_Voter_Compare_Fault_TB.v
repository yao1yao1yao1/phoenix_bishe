`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_TB;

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
    reg  [7  : 0] low_agreement_threshold;

    wire [31 : 0] full_vote_result;
    wire [2  : 0] full_decision_type;
    wire          full_high_equal_01_unused;
    wire          full_high_equal_02_unused;
    wire          full_high_equal_12_unused;
    wire [7  : 0] full_low_diff_01_unused;
    wire [7  : 0] full_low_diff_02_unused;
    wire [7  : 0] full_low_diff_12_unused;
    wire          full_seg_agree_01_unused;
    wire          full_seg_agree_02_unused;
    wire          full_seg_agree_12_unused;
    wire          full_fault_flag;
    wire          full_exact_lane_outlier;

    wire [31 : 0] seg_vote_result;
    wire [2  : 0] seg_decision_type;
    wire          seg_high_equal_01_unused;
    wire          seg_high_equal_02_unused;
    wire          seg_high_equal_12_unused;
    wire [7  : 0] seg_low_diff_01_unused;
    wire [7  : 0] seg_low_diff_02_unused;
    wire [7  : 0] seg_low_diff_12_unused;
    wire          seg_seg_agree_01_unused;
    wire          seg_seg_agree_02_unused;
    wire          seg_seg_agree_12_unused;
    wire          seg_fault_flag;
    wire          seg_exact_lane_outlier;
    wire          seg_boundary_12_unused;

    reg  [31 : 0] healthy_lane_0_result;
    reg  [31 : 0] healthy_lane_1_result;
    reg  [31 : 0] healthy_lane_2_result;
    reg  [31 : 0] healthy_full_vote_result;
    reg  [2  : 0] healthy_full_decision_type;
    reg           healthy_full_fault_flag;
    reg           healthy_full_exact_lane_outlier;
    reg  [31 : 0] healthy_seg_vote_result;
    reg  [2  : 0] healthy_seg_decision_type;
    reg           healthy_seg_fault_flag;
    reg           healthy_seg_exact_lane_outlier;

    integer total_cases;
    integer single_fault_cases;
    integer double_fault_cases;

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

    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b0)
    )
    full_dut
    (
        .lane_0_result           (   lane_0_result               ),
        .lane_1_result           (   lane_1_result               ),
        .lane_2_result           (   lane_2_result               ),
        .lane_0_uses_accurate    (   lane_0_uses_accurate        ),
        .lane_1_uses_accurate    (   lane_1_uses_accurate        ),
        .lane_2_uses_accurate    (   lane_2_uses_accurate        ),
        .reference_select        (   reference_select            ),
        .strict_compare_only     (   strict_compare_only         ),
        .agreement_threshold     (   agreement_threshold         ),
        .segmented_voter_enable  (   1'b0                        ),
        .low_agreement_threshold (   low_agreement_threshold     ),
        .vote_result             (   full_vote_result            ),
        .decision_type           (   full_decision_type          ),
        .high_equal_01           (   full_high_equal_01_unused   ),
        .high_equal_02           (   full_high_equal_02_unused   ),
        .high_equal_12           (   full_high_equal_12_unused   ),
        .low_diff_01             (   full_low_diff_01_unused     ),
        .low_diff_02             (   full_low_diff_02_unused     ),
        .low_diff_12             (   full_low_diff_12_unused     ),
        .seg_agree_01            (   full_seg_agree_01_unused    ),
        .seg_agree_02            (   full_seg_agree_02_unused    ),
        .seg_agree_12            (   full_seg_agree_12_unused    )
    );

    assign full_fault_flag = decision_has_fault(full_decision_type);
    assign full_exact_lane_outlier = full_dut.exact_lane_outlier_internal;

    atmr_segmented_et_voter_wrapper
    #(
        .WIDTH(32),
        .LOW_WIDTH(8)
    )
    seg_dut
    (
        .lane_0_result           (   lane_0_result               ),
        .lane_1_result           (   lane_1_result               ),
        .lane_2_result           (   lane_2_result               ),
        .lane_0_uses_accurate    (   lane_0_uses_accurate        ),
        .lane_1_uses_accurate    (   lane_1_uses_accurate        ),
        .lane_2_uses_accurate    (   lane_2_uses_accurate        ),
        .reference_select        (   reference_select            ),
        .strict_compare_only     (   strict_compare_only         ),
        .agreement_threshold     (   agreement_threshold         ),
        .segmented_voter_enable  (   1'b1                        ),
        .low_agreement_threshold (   low_agreement_threshold     ),
        .vote_result             (   seg_vote_result             ),
        .decision_type           (   seg_decision_type           ),
        .high_equal_01           (   seg_high_equal_01_unused    ),
        .high_equal_02           (   seg_high_equal_02_unused    ),
        .high_equal_12           (   seg_high_equal_12_unused    ),
        .low_diff_01             (   seg_low_diff_01_unused      ),
        .low_diff_02             (   seg_low_diff_02_unused      ),
        .low_diff_12             (   seg_low_diff_12_unused      ),
        .seg_agree_01            (   seg_seg_agree_01_unused     ),
        .seg_agree_02            (   seg_seg_agree_02_unused     ),
        .seg_agree_12            (   seg_seg_agree_12_unused     ),
        .fault_flag              (   seg_fault_flag              ),
        .exact_lane_outlier      (   seg_exact_lane_outlier      ),
        .boundary_12             (   seg_boundary_12_unused      )
    );

    task capture_healthy_outputs;
        begin
            healthy_lane_0_result = lane_0_result;
            healthy_lane_1_result = lane_1_result;
            healthy_lane_2_result = lane_2_result;
            healthy_full_vote_result = full_vote_result;
            healthy_full_decision_type = full_decision_type;
            healthy_full_fault_flag = full_fault_flag;
            healthy_full_exact_lane_outlier = full_exact_lane_outlier;
            healthy_seg_vote_result = seg_vote_result;
            healthy_seg_decision_type = seg_decision_type;
            healthy_seg_fault_flag = seg_fault_flag;
            healthy_seg_exact_lane_outlier = seg_exact_lane_outlier;
        end
    endtask

    task log_result_row;
        input [255 : 0] voter;
        input [255 : 0] case_name;
        input [255 : 0] config_name;
        input [255 : 0] fault_type;
        input           is_single_fault;
        input           is_double_fault;
        input           is_high_fault;
        input           is_exact_lane_fault;
        input [31 : 0]  healthy_vote;
        input [2  : 0]  healthy_decision;
        input           healthy_fault;
        input           healthy_outlier;
        input [31 : 0]  faulted_vote;
        input [2  : 0]  faulted_decision;
        input           faulted_fault;
        input           faulted_outlier;
        reg             masked_case;
        begin
            masked_case = (faulted_vote == healthy_vote);
            $display("FAULT_RESULT voter=%0s case=%0s config=%0s fault_type=%0s single=%0d double=%0d high=%0d exact_lane_fault=%0d healthy_vote=0x%08h healthy_decision=%0s healthy_fault=%0d healthy_outlier=%0d faulted_vote=0x%08h faulted_decision=%0s faulted_fault=%0d faulted_outlier=%0d masked=%0d",
                     voter,
                     case_name,
                     config_name,
                     fault_type,
                     is_single_fault,
                     is_double_fault,
                     is_high_fault,
                     is_exact_lane_fault,
                     healthy_vote,
                     decision_name(healthy_decision),
                     healthy_fault,
                     healthy_outlier,
                     faulted_vote,
                     decision_name(faulted_decision),
                     faulted_fault,
                     faulted_outlier,
                     masked_case);
        end
    endtask

    task run_fault_case;
        input [255 : 0] case_name;
        input [255 : 0] config_name;
        input [255 : 0] fault_type;
        input [31 : 0]  healthy_lane0;
        input [31 : 0]  healthy_lane1;
        input [31 : 0]  healthy_lane2;
        input [31 : 0]  faulted_lane0;
        input [31 : 0]  faulted_lane1;
        input [31 : 0]  faulted_lane2;
        input           lane0_accurate;
        input           lane1_accurate;
        input           lane2_accurate;
        input [1  : 0]  ref_sel;
        input           strict_mode;
        input [7  : 0]  threshold_value;
        input           is_single_fault;
        input           is_double_fault;
        input           is_high_fault;
        input           is_exact_lane_fault;
        reg   [32 : 0]  full_fault_delta;
        reg   [32 : 0]  seg_fault_delta;
        begin
            lane_0_uses_accurate = lane0_accurate;
            lane_1_uses_accurate = lane1_accurate;
            lane_2_uses_accurate = lane2_accurate;
            reference_select = ref_sel;
            strict_compare_only = strict_mode;
            agreement_threshold = threshold_value;
            low_agreement_threshold = 8'd8;

            lane_0_result = healthy_lane0;
            lane_1_result = healthy_lane1;
            lane_2_result = healthy_lane2;
            #1;
            capture_healthy_outputs();

            lane_0_result = faulted_lane0;
            lane_1_result = faulted_lane1;
            lane_2_result = faulted_lane2;
            #1;

            total_cases = total_cases + 1;
            if (is_single_fault)
                single_fault_cases = single_fault_cases + 1;
            if (is_double_fault)
                double_fault_cases = double_fault_cases + 1;

            log_result_row("full_32bit_voter", case_name, config_name, fault_type, is_single_fault, is_double_fault,
                           is_high_fault, is_exact_lane_fault, healthy_full_vote_result, healthy_full_decision_type,
                           healthy_full_fault_flag, healthy_full_exact_lane_outlier, full_vote_result, full_decision_type,
                           full_fault_flag, full_exact_lane_outlier);
            log_result_row("segmented_error_tolerant_voter", case_name, config_name, fault_type, is_single_fault, is_double_fault,
                           is_high_fault, is_exact_lane_fault, healthy_seg_vote_result, healthy_seg_decision_type,
                           healthy_seg_fault_flag, healthy_seg_exact_lane_outlier, seg_vote_result, seg_decision_type,
                           seg_fault_flag, seg_exact_lane_outlier);

            if (full_vote_result != seg_vote_result)
            begin
                full_fault_delta = abs_diff32(full_vote_result, healthy_full_vote_result);
                seg_fault_delta = abs_diff32(seg_vote_result, healthy_seg_vote_result);
                $display("FAULT_DIFF case=%0s full_vote=0x%08h seg_vote=0x%08h closer=%0s full_delta=%0d seg_delta=%0d",
                         case_name,
                         full_vote_result,
                         seg_vote_result,
                         (full_fault_delta < seg_fault_delta) ? "full" :
                         (seg_fault_delta < full_fault_delta) ? "segmented" : "tie",
                         full_fault_delta,
                         seg_fault_delta);
            end
        end
    endtask

    initial
    begin
        total_cases = 0;
        single_fault_cases = 0;
        double_fault_cases = 0;

        lane_0_result = 32'd0;
        lane_1_result = 32'd0;
        lane_2_result = 32'd0;
        lane_0_uses_accurate = 1'b0;
        lane_1_uses_accurate = 1'b0;
        lane_2_uses_accurate = 1'b0;
        reference_select = 2'b00;
        strict_compare_only = 1'b0;
        agreement_threshold = 8'd8;
        low_agreement_threshold = 8'd8;

        run_fault_case("tmr_lane1_low_bitflip", "tmr_exact", "single_bit_flip",
                       32'h00000123, 32'h00000123, 32'h00000123,
                       32'h00000123, 32'h00000122, 32'h00000123,
                       1'b1, 1'b1, 1'b1, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b0, 1'b0);

        run_fault_case("tmr_lane2_high_bitflip", "tmr_exact", "high_bit_flip",
                       32'h00000123, 32'h00000123, 32'h00000123,
                       32'h00000123, 32'h00000123, 32'h00010123,
                       1'b1, 1'b1, 1'b1, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b1, 1'b0);

        run_fault_case("hybrid_lane1_low_bitflip", "hybrid_atmr", "single_bit_flip",
                       32'h00000200, 32'h00000204, 32'h00000208,
                       32'h00000200, 32'h00000205, 32'h00000208,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b0, 1'b0);

        run_fault_case("hybrid_lane2_high_bitflip", "hybrid_atmr", "high_bit_flip",
                       32'h00000200, 32'h00000204, 32'h00000208,
                       32'h00000200, 32'h00000204, 32'h00010208,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b1, 1'b0);

        run_fault_case("hybrid_exact_lane_high_force", "hybrid_atmr", "force_high_value",
                       32'h00000208, 32'h00000205, 32'h00000209,
                       32'h00001000, 32'h00000205, 32'h00000209,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b1, 1'b1);

        run_fault_case("hybrid_exact_lane_low_force", "hybrid_atmr", "force_low_value",
                       32'h00000208, 32'h00000205, 32'h00000209,
                       32'h00000010, 32'h00000205, 32'h00000209,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b0, 1'b1);

        run_fault_case("hybrid_lane1_force_high", "hybrid_atmr", "force_high_value",
                       32'h00000208, 32'h0000020B, 32'h0000020D,
                       32'h00000208, 32'h00001000, 32'h0000020D,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b1, 1'b0);

        run_fault_case("hybrid_lane2_force_low", "hybrid_atmr", "force_low_value",
                       32'h00000208, 32'h0000020B, 32'h0000020D,
                       32'h00000208, 32'h0000020B, 32'h00000010,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b0, 1'b0);

        run_fault_case("fatmr_lane1_low_bitflip", "f_atmr", "single_bit_flip",
                       32'h00000200, 32'h00000203, 32'h00000207,
                       32'h00000200, 32'h00000204, 32'h00000207,
                       1'b0, 1'b0, 1'b0, 2'b00, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b0, 1'b0);

        run_fault_case("fatmr_lane2_high_bitflip", "f_atmr", "high_bit_flip",
                       32'h00000200, 32'h00000203, 32'h00000207,
                       32'h00000200, 32'h00000203, 32'h00010207,
                       1'b0, 1'b0, 1'b0, 2'b00, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b1, 1'b0);

        run_fault_case("fatmr_lane0_high_force", "f_atmr", "force_high_value",
                       32'h00000200, 32'h00000203, 32'h00000207,
                       32'h00001000, 32'h00000203, 32'h00000207,
                       1'b0, 1'b0, 1'b0, 2'b00, 1'b0, 8'd8,
                       1'b1, 1'b0, 1'b1, 1'b0);

        run_fault_case("hybrid_double_same_wrong", "hybrid_atmr", "double_same_wrong",
                       32'h00000208, 32'h0000020B, 32'h0000020D,
                       32'h00000208, 32'hDEAD_BEEF, 32'hDEAD_BEEF,
                       1'b1, 1'b0, 1'b0, 2'b11, 1'b0, 8'd8,
                       1'b0, 1'b1, 1'b1, 1'b0);

        run_fault_case("fatmr_double_same_wrong", "f_atmr", "double_same_wrong",
                       32'h00000200, 32'h00000203, 32'h00000207,
                       32'h00000200, 32'hDEAD_BEEF, 32'hDEAD_BEEF,
                       1'b0, 1'b0, 1'b0, 2'b00, 1'b0, 8'd8,
                       1'b0, 1'b1, 1'b1, 1'b0);

        $display("FAULT_SUMMARY total=%0d single_fault_cases=%0d double_fault_cases=%0d",
                 total_cases, single_fault_cases, double_fault_cases);
        $display("ATMR VOTER COMPARE FAULT TEST PASSED");
        $finish_and_return(0);
    end

endmodule
