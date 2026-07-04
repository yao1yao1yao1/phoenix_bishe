module voter_seg_original_standalone
(
    input  wire [31 : 0] lane0_result,
    input  wire [31 : 0] lane1_result,
    input  wire [31 : 0] lane2_result,
    input  wire          lane0_uses_accurate,
    input  wire          lane1_uses_accurate,
    input  wire          lane2_uses_accurate,
    input  wire [1  : 0] reference_select,
    input  wire          strict_compare_only,
    input  wire [7  : 0] agreement_threshold,
    output wire [31 : 0] vote_result
);

    localparam [7 : 0] LOW_AGREEMENT_THRESHOLD = 8'd8;

    function [7 : 0] unsigned_abs_diff8;
        input [7 : 0] lhs;
        input [7 : 0] rhs;
        begin
            unsigned_abs_diff8 = (lhs >= rhs) ? (lhs - rhs) : (rhs - lhs);
        end
    endfunction

    function [31 : 0] signed_median3;
        input [31 : 0] value_a;
        input [31 : 0] value_b;
        input [31 : 0] value_c;
        begin
            if ((($signed(value_a) <= $signed(value_b)) && ($signed(value_b) <= $signed(value_c))) ||
                (($signed(value_c) <= $signed(value_b)) && ($signed(value_b) <= $signed(value_a))))
                signed_median3 = value_b;
            else if ((($signed(value_b) <= $signed(value_a)) && ($signed(value_a) <= $signed(value_c))) ||
                     (($signed(value_c) <= $signed(value_a)) && ($signed(value_a) <= $signed(value_b))))
                signed_median3 = value_a;
            else
                signed_median3 = value_c;
        end
    endfunction

    wire exact_majority_01 = (lane0_result == lane1_result);
    wire exact_majority_02 = (lane0_result == lane2_result);
    wire exact_majority_12 = (lane1_result == lane2_result);
    wire exact_majority_hit = exact_majority_01 || exact_majority_02 || exact_majority_12;
    wire [31 : 0] exact_majority_result = (exact_majority_01 || exact_majority_02) ? lane0_result : lane1_result;

    wire high_equal_01 = (lane0_result[31 : 8] == lane1_result[31 : 8]);
    wire high_equal_02 = (lane0_result[31 : 8] == lane2_result[31 : 8]);
    wire high_equal_12 = (lane1_result[31 : 8] == lane2_result[31 : 8]);

    wire [7 : 0] low_diff_01 = unsigned_abs_diff8(lane0_result[7 : 0], lane1_result[7 : 0]);
    wire [7 : 0] low_diff_02 = unsigned_abs_diff8(lane0_result[7 : 0], lane2_result[7 : 0]);
    wire [7 : 0] low_diff_12 = unsigned_abs_diff8(lane1_result[7 : 0], lane2_result[7 : 0]);

    wire seg_agree_01 = high_equal_01 && (low_diff_01 <= LOW_AGREEMENT_THRESHOLD);
    wire seg_agree_02 = high_equal_02 && (low_diff_02 <= LOW_AGREEMENT_THRESHOLD);
    wire seg_agree_12 = high_equal_12 && (low_diff_12 <= LOW_AGREEMENT_THRESHOLD);
    wire any_pair_agrees = seg_agree_01 || seg_agree_02 || seg_agree_12;

    wire any_accurate_lane = lane0_uses_accurate || lane1_uses_accurate || lane2_uses_accurate;
    wire [1 : 0] auto_reference_index = lane0_uses_accurate ? 2'd0 :
                                        lane1_uses_accurate ? 2'd1 :
                                        lane2_uses_accurate ? 2'd2 :
                                                              2'd0;
    wire [1 : 0] effective_reference_index = (reference_select == 2'b11) ? auto_reference_index : reference_select;

    wire [31 : 0] reference_result = (effective_reference_index == 2'd1) ? lane1_result :
                                     (effective_reference_index == 2'd2) ? lane2_result :
                                                                           lane0_result;

    wire [31 : 0] accurate_fallback_result = lane0_uses_accurate ? lane0_result :
                                             lane1_uses_accurate ? lane1_result :
                                             lane2_uses_accurate ? lane2_result :
                                                                   reference_result;

    wire reference_pair_agrees = (effective_reference_index == 2'd1) ? (seg_agree_01 || seg_agree_12) :
                                 (effective_reference_index == 2'd2) ? (seg_agree_02 || seg_agree_12) :
                                                                        (seg_agree_01 || seg_agree_02);

    wire [31 : 0] median_result = signed_median3(lane0_result, lane1_result, lane2_result);

    assign vote_result = exact_majority_hit     ? exact_majority_result   :
                         strict_compare_only    ? reference_result         :
                         reference_pair_agrees  ? reference_result         :
                         any_pair_agrees        ? median_result            :
                         any_accurate_lane      ? accurate_fallback_result :
                                                  median_result;

endmodule
