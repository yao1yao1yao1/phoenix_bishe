`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module atmr_majority_voter_exact_outlier_tb;

    localparam [2 : 0] VOTER_DECISION_EXACT_MAJORITY                = 3'd0;
    localparam [2 : 0] VOTER_DECISION_FULL_REFERENCE_AGREEMENT      = 3'd2;
    localparam [2 : 0] VOTER_DECISION_FULL_MEDIAN_FALLBACK          = 3'd3;
    localparam [2 : 0] VOTER_DECISION_ACCURATE_LANE_FALLBACK        = 3'd6;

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

    atmr_majority_voter
    #(
        .WIDTH(32)
    )
    dut
    (
        .lane_0_result           (lane_0_result),
        .lane_1_result           (lane_1_result),
        .lane_2_result           (lane_2_result),
        .lane_0_uses_accurate    (lane_0_uses_accurate),
        .lane_1_uses_accurate    (lane_1_uses_accurate),
        .lane_2_uses_accurate    (lane_2_uses_accurate),
        .reference_select        (reference_select),
        .strict_compare_only     (strict_compare_only),
        .agreement_threshold     (agreement_threshold),
        .segmented_voter_enable  (segmented_voter_enable),
        .low_agreement_threshold (low_agreement_threshold),
        .vote_result             (vote_result),
        .decision_type           (decision_type),
        .high_equal_01           (high_equal_01),
        .high_equal_02           (high_equal_02),
        .high_equal_12           (high_equal_12),
        .low_diff_01             (low_diff_01),
        .low_diff_02             (low_diff_02),
        .low_diff_12             (low_diff_12),
        .seg_agree_01            (seg_agree_01),
        .seg_agree_02            (seg_agree_02),
        .seg_agree_12            (seg_agree_12)
    );

    function [31 : 0] median3_signed_ref;
        input [31 : 0] a;
        input [31 : 0] b;
        input [31 : 0] c;
        begin
            if ((($signed(a) <= $signed(b)) && ($signed(b) <= $signed(c))) ||
                (($signed(c) <= $signed(b)) && ($signed(b) <= $signed(a))))
                median3_signed_ref = b;
            else if ((($signed(b) <= $signed(a)) && ($signed(a) <= $signed(c))) ||
                     (($signed(c) <= $signed(a)) && ($signed(a) <= $signed(b))))
                median3_signed_ref = a;
            else
                median3_signed_ref = c;
        end
    endfunction

    function [255 : 0] decision_name;
        input [2 : 0] decision_type_value;
        begin
            case (decision_type_value)
                3'd0: decision_name = "exact_majority";
                3'd1: decision_name = "strict_reference_fallback";
                3'd2: decision_name = "full_reference_agreement";
                3'd3: decision_name = "full_median_fallback";
                3'd4: decision_name = "segmented_reference_agreement";
                3'd5: decision_name = "segmented_median_fallback";
                3'd6: decision_name = "accurate_lane_fallback";
                default: decision_name = "f_atmr_median_fallback";
            endcase
        end
    endfunction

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

    task expect_equal32;
        input [511 : 0] scenario_name;
        input [31 : 0]  actual_value;
        input [31 : 0]  expected_value;
        begin
            if (actual_value !== expected_value)
            begin
                $display("ERROR: %0s expected 0x%08h, got 0x%08h", scenario_name, expected_value, actual_value);
                $finish_and_return(1);
            end
        end
    endtask

    task expect_equal1;
        input [511 : 0] scenario_name;
        input           actual_value;
        input           expected_value;
        begin
            if (actual_value !== expected_value)
            begin
                $display("ERROR: %0s expected %0d, got %0d", scenario_name, expected_value, actual_value);
                $finish_and_return(1);
            end
        end
    endtask

    task expect_equal3;
        input [511 : 0] scenario_name;
        input [2  : 0]  actual_value;
        input [2  : 0]  expected_value;
        begin
            if (actual_value !== expected_value)
            begin
                $display("ERROR: %0s expected decision %0s, got %0s",
                         scenario_name, decision_name(expected_value), decision_name(actual_value));
                $finish_and_return(1);
            end
        end
    endtask

    task run_case;
        input [511 : 0] scenario_name;
        input           enable_segmented;
        input           strict_mode;
        input [31 : 0]  lane0_value;
        input [31 : 0]  lane1_value;
        input [31 : 0]  lane2_value;
        input           lane0_accurate;
        input           lane1_accurate;
        input           lane2_accurate;
        input [1  : 0]  ref_select_value;
        input [7  : 0]  full_threshold_value;
        input [7  : 0]  low_threshold_value;
        input [31 : 0]  expected_vote;
        input [2  : 0]  expected_decision;
        input           expected_close_01;
        input           expected_close_02;
        input           expected_close_12;
        input           expected_exact_lane_outlier;
        begin
            segmented_voter_enable = enable_segmented;
            strict_compare_only = strict_mode;
            lane_0_result = lane0_value;
            lane_1_result = lane1_value;
            lane_2_result = lane2_value;
            lane_0_uses_accurate = lane0_accurate;
            lane_1_uses_accurate = lane1_accurate;
            lane_2_uses_accurate = lane2_accurate;
            reference_select = ref_select_value;
            agreement_threshold = full_threshold_value;
            low_agreement_threshold = low_threshold_value;
            #1;

            $display("[%0s] seg=%0d strict=%0d ref_sel=%0d lane0=0x%08h lane1=0x%08h lane2=0x%08h close=%0d/%0d/%0d outlier=%0d decision=%0s vote=0x%08h",
                     scenario_name,
                     segmented_voter_enable,
                     strict_compare_only,
                     reference_select,
                     lane_0_result,
                     lane_1_result,
                     lane_2_result,
                     dut.agree_01,
                     dut.agree_02,
                     dut.agree_12,
                     dut.exact_lane_outlier_internal,
                     decision_name(decision_type),
                     vote_result);

            expect_equal32({scenario_name, " vote"}, vote_result, expected_vote);
            expect_equal3({scenario_name, " decision"}, decision_type, expected_decision);
            expect_equal1({scenario_name, " close_01"}, dut.agree_01, expected_close_01);
            expect_equal1({scenario_name, " close_02"}, dut.agree_02, expected_close_02);
            expect_equal1({scenario_name, " close_12"}, dut.agree_12, expected_close_12);
            expect_equal1({scenario_name, " exact_lane_outlier"}, dut.exact_lane_outlier_internal, expected_exact_lane_outlier);
        end
    endtask

    initial
    begin
        $dumpfile("atmr_majority_voter_exact_outlier_tb.vcd");
        $dumpvars(0, atmr_majority_voter_exact_outlier_tb);

        run_case(
            "case1_exact_majority_unchanged",
            1'b0,
            1'b0,
            32'h0000_0100,
            32'h0000_0100,
            32'h0000_0108,
            1'b1,
            1'b1,
            1'b0,
            2'b00,
            8'd8,
            8'd8,
            32'h0000_0100,
            VOTER_DECISION_EXACT_MAJORITY,
            1'b1,
            1'b1,
            1'b1,
            1'b0
        );

        run_case(
            "case2_single_exact_supported",
            1'b0,
            1'b0,
            32'h0000_0200,
            32'h0000_0204,
            32'h0000_1000,
            1'b1,
            1'b0,
            1'b0,
            2'b11,
            8'd8,
            8'd8,
            32'h0000_0200,
            VOTER_DECISION_FULL_REFERENCE_AGREEMENT,
            1'b1,
            1'b0,
            1'b0,
            1'b0
        );

        run_case(
            "case3_exact_lane_high_side_outlier",
            1'b0,
            1'b0,
            32'h0000_1000,
            32'h0000_0205,
            32'h0000_0209,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            8'd8,
            32'h0000_0209,
            VOTER_DECISION_FULL_MEDIAN_FALLBACK,
            1'b0,
            1'b0,
            1'b1,
            1'b1
        );

        run_case(
            "case4_exact_lane_low_side_outlier",
            1'b0,
            1'b0,
            32'h0000_0010,
            32'h0000_0205,
            32'h0000_0209,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            8'd8,
            32'h0000_0205,
            VOTER_DECISION_FULL_MEDIAN_FALLBACK,
            1'b0,
            1'b0,
            1'b1,
            1'b1
        );

        run_case(
            "case5_strict_blocks_faulty_exact_reference",
            1'b0,
            1'b1,
            32'h0000_1000,
            32'h0000_0205,
            32'h0000_0209,
            1'b1,
            1'b0,
            1'b0,
            2'b11,
            8'd8,
            8'd8,
            32'h0000_0209,
            VOTER_DECISION_FULL_MEDIAN_FALLBACK,
            1'b0,
            1'b0,
            1'b1,
            1'b1
        );
        expect_true("case5 strict path should mark reference lane as exact outlier",
                    dut.reference_lane_is_exact_outlier);

        run_case(
            "case6_all_far_apart_no_false_outlier",
            1'b0,
            1'b0,
            32'h0000_0100,
            32'h0000_0400,
            32'h0000_0800,
            1'b1,
            1'b0,
            1'b0,
            2'b11,
            8'd8,
            8'd8,
            32'h0000_0100,
            VOTER_DECISION_ACCURATE_LANE_FALLBACK,
            1'b0,
            1'b0,
            1'b0,
            1'b0
        );

        run_case(
            "case7_two_exact_lanes_keep_majority",
            1'b0,
            1'b0,
            32'h0000_0300,
            32'h0000_0300,
            32'h0000_0308,
            1'b1,
            1'b1,
            1'b0,
            2'b11,
            8'd8,
            8'd8,
            32'h0000_0300,
            VOTER_DECISION_EXACT_MAJORITY,
            1'b1,
            1'b1,
            1'b1,
            1'b0
        );

        run_case(
            "case8_segmented_mode_guard_blocks_exact_fallback",
            1'b1,
            1'b0,
            32'h0000_1000,
            32'h0000_00ff,
            32'h0000_0101,
            1'b1,
            1'b0,
            1'b0,
            2'b00,
            8'd8,
            8'd8,
            median3_signed_ref(32'h0000_1000, 32'h0000_00ff, 32'h0000_0101),
            VOTER_DECISION_FULL_MEDIAN_FALLBACK,
            1'b0,
            1'b0,
            1'b1,
            1'b1
        );
        expect_true("case8 segmented original pair should stay structurally rejected", !seg_agree_12);
        expect_true("case8 segmented mode should bypass effective segmented agreement", !dut.effective_any_pair_agrees);

        $display("ATMR EXACT LANE OUTLIER FIX TEST PASSED");
        $finish_and_return(0);
    end

endmodule
