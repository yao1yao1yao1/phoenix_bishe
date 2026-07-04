module voter_full_32bit_standalone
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

    function [32 : 0] signed_abs_diff32;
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

    wire [32 : 0] diff_01 = signed_abs_diff32(lane0_result, lane1_result);
    wire [32 : 0] diff_02 = signed_abs_diff32(lane0_result, lane2_result);
    wire [32 : 0] diff_12 = signed_abs_diff32(lane1_result, lane2_result);
    wire [32 : 0] threshold_ext = {25'd0, agreement_threshold};

    wire agree_01 = diff_01 <= threshold_ext;
    wire agree_02 = diff_02 <= threshold_ext;
    wire agree_12 = diff_12 <= threshold_ext;
    wire any_pair_agrees = agree_01 || agree_02 || agree_12;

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

    wire reference_pair_agrees = (effective_reference_index == 2'd1) ? (agree_01 || agree_12) :
                                 (effective_reference_index == 2'd2) ? (agree_02 || agree_12) :
                                                                        (agree_01 || agree_02);

    wire [31 : 0] median_result = signed_median3(lane0_result, lane1_result, lane2_result);

    assign vote_result = exact_majority_hit     ? exact_majority_result   :
                         strict_compare_only    ? reference_result         :
                         reference_pair_agrees  ? reference_result         :
                         any_pair_agrees        ? median_result            :
                         any_accurate_lane      ? accurate_fallback_result :
                                                  median_result;

endmodule
