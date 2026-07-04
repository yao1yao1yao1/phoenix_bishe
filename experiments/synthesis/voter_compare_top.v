module voter_compare_top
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
    output wire [31 : 0] full_vote_result,
    output wire [31 : 0] seg_original_vote_result,
    output wire [31 : 0] seg_light_wrap_vote_result
);

    voter_full_32bit_standalone full_voter
    (
        .lane0_result(lane0_result),
        .lane1_result(lane1_result),
        .lane2_result(lane2_result),
        .lane0_uses_accurate(lane0_uses_accurate),
        .lane1_uses_accurate(lane1_uses_accurate),
        .lane2_uses_accurate(lane2_uses_accurate),
        .reference_select(reference_select),
        .strict_compare_only(strict_compare_only),
        .agreement_threshold(agreement_threshold),
        .vote_result(full_vote_result)
    );

    voter_seg_original_standalone seg_original_voter
    (
        .lane0_result(lane0_result),
        .lane1_result(lane1_result),
        .lane2_result(lane2_result),
        .lane0_uses_accurate(lane0_uses_accurate),
        .lane1_uses_accurate(lane1_uses_accurate),
        .lane2_uses_accurate(lane2_uses_accurate),
        .reference_select(reference_select),
        .strict_compare_only(strict_compare_only),
        .agreement_threshold(agreement_threshold),
        .vote_result(seg_original_vote_result)
    );

    voter_seg_light_wrap_standalone seg_light_wrap_voter
    (
        .lane0_result(lane0_result),
        .lane1_result(lane1_result),
        .lane2_result(lane2_result),
        .lane0_uses_accurate(lane0_uses_accurate),
        .lane1_uses_accurate(lane1_uses_accurate),
        .lane2_uses_accurate(lane2_uses_accurate),
        .reference_select(reference_select),
        .strict_compare_only(strict_compare_only),
        .agreement_threshold(agreement_threshold),
        .vote_result(seg_light_wrap_vote_result)
    );

endmodule
