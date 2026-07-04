`include "Arithmetic_Logic_Unit.v"

module full_only_voter
(
    input  wire [31 : 0] lane_0_result,
    input  wire [31 : 0] lane_1_result,
    input  wire [31 : 0] lane_2_result,
    input  wire [2  : 0] lane_uses_accurate,
    input  wire [1  : 0] reference_select,
    input  wire          strict_compare_only,
    input  wire [7  : 0] agreement_threshold,
    output wire [31 : 0] vote_result
);
    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b0)
    )
    voter
    (
        .lane_0_result           (lane_0_result),
        .lane_1_result           (lane_1_result),
        .lane_2_result           (lane_2_result),
        .lane_0_uses_accurate    (lane_uses_accurate[0]),
        .lane_1_uses_accurate    (lane_uses_accurate[1]),
        .lane_2_uses_accurate    (lane_uses_accurate[2]),
        .reference_select        (reference_select),
        .strict_compare_only     (strict_compare_only),
        .agreement_threshold     (agreement_threshold),
        .segmented_voter_enable  (1'b0),
        .low_agreement_threshold (8'd8),
        .vote_result             (vote_result),
        .decision_type           (),
        .high_equal_01           (),
        .high_equal_02           (),
        .high_equal_12           (),
        .low_diff_01             (),
        .low_diff_02             (),
        .low_diff_12             (),
        .seg_agree_01            (),
        .seg_agree_02            (),
        .seg_agree_12            ()
    );
endmodule

module seg_original_only_voter
(
    input  wire [31 : 0] lane_0_result,
    input  wire [31 : 0] lane_1_result,
    input  wire [31 : 0] lane_2_result,
    input  wire [2  : 0] lane_uses_accurate,
    input  wire [1  : 0] reference_select,
    input  wire          strict_compare_only,
    output wire [31 : 0] vote_result
);
    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b0)
    )
    voter
    (
        .lane_0_result           (lane_0_result),
        .lane_1_result           (lane_1_result),
        .lane_2_result           (lane_2_result),
        .lane_0_uses_accurate    (lane_uses_accurate[0]),
        .lane_1_uses_accurate    (lane_uses_accurate[1]),
        .lane_2_uses_accurate    (lane_uses_accurate[2]),
        .reference_select        (reference_select),
        .strict_compare_only     (strict_compare_only),
        .agreement_threshold     (8'd8),
        .segmented_voter_enable  (1'b1),
        .low_agreement_threshold (8'd8),
        .vote_result             (vote_result),
        .decision_type           (),
        .high_equal_01           (),
        .high_equal_02           (),
        .high_equal_12           (),
        .low_diff_01             (),
        .low_diff_02             (),
        .low_diff_12             (),
        .seg_agree_01            (),
        .seg_agree_02            (),
        .seg_agree_12            ()
    );
endmodule

module seg_high_adj_wrap_light_only_voter
(
    input  wire [31 : 0] lane_0_result,
    input  wire [31 : 0] lane_1_result,
    input  wire [31 : 0] lane_2_result,
    input  wire [2  : 0] lane_uses_accurate,
    input  wire [1  : 0] reference_select,
    input  wire          strict_compare_only,
    output wire [31 : 0] vote_result
);
    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b1)
    )
    voter
    (
        .lane_0_result           (lane_0_result),
        .lane_1_result           (lane_1_result),
        .lane_2_result           (lane_2_result),
        .lane_0_uses_accurate    (lane_uses_accurate[0]),
        .lane_1_uses_accurate    (lane_uses_accurate[1]),
        .lane_2_uses_accurate    (lane_uses_accurate[2]),
        .reference_select        (reference_select),
        .strict_compare_only     (strict_compare_only),
        .agreement_threshold     (8'd8),
        .segmented_voter_enable  (1'b1),
        .low_agreement_threshold (8'd8),
        .vote_result             (vote_result),
        .decision_type           (),
        .high_equal_01           (),
        .high_equal_02           (),
        .high_equal_12           (),
        .low_diff_01             (),
        .low_diff_02             (),
        .low_diff_12             (),
        .seg_agree_01            (),
        .seg_agree_02            (),
        .seg_agree_12            ()
    );
endmodule
