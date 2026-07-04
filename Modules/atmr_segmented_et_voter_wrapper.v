`timescale 1 ns / 1 ns
`include "segmented_error_tolerant_voter.v"

module atmr_segmented_et_voter_wrapper
#(
    parameter WIDTH = 32,
    parameter LOW_WIDTH = 8
)
(
    input   wire [WIDTH - 1 : 0]    lane_0_result,
    input   wire [WIDTH - 1 : 0]    lane_1_result,
    input   wire [WIDTH - 1 : 0]    lane_2_result,
    input   wire                    lane_0_uses_accurate,
    input   wire                    lane_1_uses_accurate,
    input   wire                    lane_2_uses_accurate,
    input   wire [1  : 0]           reference_select,
    input   wire                    strict_compare_only,
    input   wire [7  : 0]           agreement_threshold,
    input   wire                    segmented_voter_enable,
    input   wire [7  : 0]           low_agreement_threshold,

    output  wire [WIDTH - 1 : 0]    vote_result,
    output  wire [2  : 0]           decision_type,
    output  wire                    high_equal_01,
    output  wire                    high_equal_02,
    output  wire                    high_equal_12,
    output  wire [7  : 0]           low_diff_01,
    output  wire [7  : 0]           low_diff_02,
    output  wire [7  : 0]           low_diff_12,
    output  wire                    seg_agree_01,
    output  wire                    seg_agree_02,
    output  wire                    seg_agree_12,
    output  wire                    fault_flag,
    output  wire                    exact_lane_outlier,
    output  wire                    boundary_12
);

    localparam [2 : 0] VOTER_DECISION_EXACT_MAJORITY                 = 3'd0;
    localparam [2 : 0] VOTER_DECISION_STRICT_REFERENCE_FALLBACK      = 3'd1;
    localparam [2 : 0] VOTER_DECISION_FULL_REFERENCE_AGREEMENT       = 3'd2;
    localparam [2 : 0] VOTER_DECISION_FULL_MEDIAN_FALLBACK           = 3'd3;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT  = 3'd4;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK      = 3'd5;
    localparam [2 : 0] VOTER_DECISION_ACCURATE_LANE_FALLBACK         = 3'd6;
    localparam [2 : 0] VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK         = 3'd7;
    localparam integer HIGH_WIDTH = WIDTH - LOW_WIDTH;

    function [LOW_WIDTH : 0] abs_low_diff;
        input [LOW_WIDTH - 1 : 0] lhs;
        input [LOW_WIDTH - 1 : 0] rhs;
        begin
            if (lhs >= rhs)
                abs_low_diff = {1'b0, lhs} - {1'b0, rhs};
            else
                abs_low_diff = {1'b0, rhs} - {1'b0, lhs};
        end
    endfunction

    function [HIGH_WIDTH : 0] abs_high_diff;
        input [HIGH_WIDTH - 1 : 0] lhs;
        input [HIGH_WIDTH - 1 : 0] rhs;
        begin
            if (lhs >= rhs)
                abs_high_diff = {1'b0, lhs} - {1'b0, rhs};
            else
                abs_high_diff = {1'b0, rhs} - {1'b0, lhs};
        end
    endfunction

    function [LOW_WIDTH : 0] wrap_low_diff;
        input [LOW_WIDTH - 1 : 0] lhs;
        input [LOW_WIDTH - 1 : 0] rhs;
        reg   [LOW_WIDTH : 0] direct_diff;
        reg   [LOW_WIDTH : 0] wrapped_diff;
        begin
            direct_diff = abs_low_diff(lhs, rhs);
            wrapped_diff = ({1'b1, {LOW_WIDTH{1'b0}}} - direct_diff);
            if (direct_diff <= wrapped_diff)
                wrap_low_diff = direct_diff;
            else
                wrap_low_diff = wrapped_diff;
        end
    endfunction

    function [WIDTH - 1 : 0] signed_median3;
        input [WIDTH - 1 : 0] a;
        input [WIDTH - 1 : 0] b;
        input [WIDTH - 1 : 0] c;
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

    function [1 : 0] remap_reference_index;
        input [1 : 0] original_index;
        input         exact_is_lane_1;
        input         exact_is_lane_2;
        begin
            if (exact_is_lane_1)
            begin
                case (original_index)
                    2'd0: remap_reference_index = 2'd1;
                    2'd1: remap_reference_index = 2'd0;
                    default: remap_reference_index = 2'd2;
                endcase
            end
            else if (exact_is_lane_2)
            begin
                case (original_index)
                    2'd0: remap_reference_index = 2'd1;
                    2'd1: remap_reference_index = 2'd2;
                    default: remap_reference_index = 2'd0;
                endcase
            end
            else
            begin
                remap_reference_index = original_index;
            end
        end
    endfunction

    wire [LOW_WIDTH - 1 : 0] seg_threshold;
    wire [WIDTH - 1 : 0] reference_result;
    wire [WIDTH - 1 : 0] accurate_fallback_result;
    wire [WIDTH - 1 : 0] median_result;
    wire [1 : 0]         auto_reference_index;
    wire [1 : 0]         effective_reference_index;
    wire                 any_accurate_lane;
    wire                 single_exact_lane_0;
    wire                 single_exact_lane_1;
    wire                 single_exact_lane_2;
    wire                 single_exact_lane;
    wire                 multiple_accurate_lanes;

    wire [HIGH_WIDTH - 1 : 0] high_0;
    wire [HIGH_WIDTH - 1 : 0] high_1;
    wire [HIGH_WIDTH - 1 : 0] high_2;
    wire [LOW_WIDTH - 1 : 0]  low_0;
    wire [LOW_WIDTH - 1 : 0]  low_1;
    wire [LOW_WIDTH - 1 : 0]  low_2;

    wire [LOW_WIDTH : 0] low_diff_01_ext;
    wire [LOW_WIDTH : 0] low_diff_02_ext;
    wire [LOW_WIDTH : 0] low_diff_12_ext;
    wire [LOW_WIDTH : 0] low_wrap_01;
    wire [LOW_WIDTH : 0] low_wrap_02;
    wire [LOW_WIDTH : 0] low_wrap_12;
    wire [HIGH_WIDTH : 0] high_diff_01;
    wire [HIGH_WIDTH : 0] high_diff_02;
    wire [HIGH_WIDTH : 0] high_diff_12;

    wire boundary_01;
    wire boundary_02;
    wire any_boundary_agree;
    wire any_segmented_pair_agrees;
    wire any_structural_pair_agrees;
    wire structural_reference_agrees;
    wire exact_lane_outlier_internal;

    reg  [WIDTH - 1 : 0] canonical_r0;
    reg  [WIDTH - 1 : 0] canonical_r1;
    reg  [WIDTH - 1 : 0] canonical_r2;
    reg  [1 : 0]         canonical_ref_sel;

    wire [WIDTH - 1 : 0] canonical_vote;
    wire                 canonical_fault_flag;
    wire                 canonical_exact_lane_outlier;
    wire                 canonical_seg_01;
    wire                 canonical_seg_02;
    wire                 canonical_seg_12;
    wire                 canonical_boundary_12;

    reg  [WIDTH - 1 : 0] vote_result_reg;
    reg  [2 : 0]         decision_type_reg;
    reg                  fault_flag_reg;
    reg                  exact_lane_outlier_reg;

    assign seg_threshold = (agreement_threshold != 8'd0) ? agreement_threshold[LOW_WIDTH - 1 : 0] :
                           low_agreement_threshold[LOW_WIDTH - 1 : 0];

    assign any_accurate_lane = lane_0_uses_accurate || lane_1_uses_accurate || lane_2_uses_accurate;
    assign single_exact_lane_0 = lane_0_uses_accurate && !lane_1_uses_accurate && !lane_2_uses_accurate;
    assign single_exact_lane_1 = !lane_0_uses_accurate && lane_1_uses_accurate && !lane_2_uses_accurate;
    assign single_exact_lane_2 = !lane_0_uses_accurate && !lane_1_uses_accurate && lane_2_uses_accurate;
    assign single_exact_lane = single_exact_lane_0 || single_exact_lane_1 || single_exact_lane_2;
    assign multiple_accurate_lanes = any_accurate_lane && !single_exact_lane;

    assign auto_reference_index = lane_0_uses_accurate ? 2'd0 :
                                  lane_1_uses_accurate ? 2'd1 :
                                  lane_2_uses_accurate ? 2'd2 :
                                                          2'd0;
    assign effective_reference_index = (reference_select == 2'b11) ? auto_reference_index : reference_select;

    assign reference_result = (effective_reference_index == 2'd1) ? lane_1_result :
                              (effective_reference_index == 2'd2) ? lane_2_result :
                                                                     lane_0_result;
    assign accurate_fallback_result = lane_0_uses_accurate ? lane_0_result :
                                      lane_1_uses_accurate ? lane_1_result :
                                      lane_2_uses_accurate ? lane_2_result :
                                                              lane_0_result;
    assign median_result = signed_median3(lane_0_result, lane_1_result, lane_2_result);

    assign high_0 = lane_0_result[WIDTH - 1 : LOW_WIDTH];
    assign high_1 = lane_1_result[WIDTH - 1 : LOW_WIDTH];
    assign high_2 = lane_2_result[WIDTH - 1 : LOW_WIDTH];
    assign low_0 = lane_0_result[LOW_WIDTH - 1 : 0];
    assign low_1 = lane_1_result[LOW_WIDTH - 1 : 0];
    assign low_2 = lane_2_result[LOW_WIDTH - 1 : 0];

    assign high_equal_01 = (high_0 == high_1);
    assign high_equal_02 = (high_0 == high_2);
    assign high_equal_12 = (high_1 == high_2);

    assign low_diff_01_ext = abs_low_diff(low_0, low_1);
    assign low_diff_02_ext = abs_low_diff(low_0, low_2);
    assign low_diff_12_ext = abs_low_diff(low_1, low_2);
    assign low_diff_01 = low_diff_01_ext[LOW_WIDTH - 1 : 0];
    assign low_diff_02 = low_diff_02_ext[LOW_WIDTH - 1 : 0];
    assign low_diff_12 = low_diff_12_ext[LOW_WIDTH - 1 : 0];

    assign high_diff_01 = abs_high_diff(high_0, high_1);
    assign high_diff_02 = abs_high_diff(high_0, high_2);
    assign high_diff_12 = abs_high_diff(high_1, high_2);
    assign low_wrap_01 = wrap_low_diff(low_0, low_1);
    assign low_wrap_02 = wrap_low_diff(low_0, low_2);
    assign low_wrap_12 = wrap_low_diff(low_1, low_2);

    assign seg_agree_01 = high_equal_01 && (low_diff_01_ext <= {1'b0, seg_threshold});
    assign seg_agree_02 = high_equal_02 && (low_diff_02_ext <= {1'b0, seg_threshold});
    assign seg_agree_12 = high_equal_12 && (low_diff_12_ext <= {1'b0, seg_threshold});

    assign boundary_01 = (high_diff_01 <= {{HIGH_WIDTH{1'b0}}, 1'b1}) &&
                         (low_wrap_01 <= {1'b0, seg_threshold});
    assign boundary_02 = (high_diff_02 <= {{HIGH_WIDTH{1'b0}}, 1'b1}) &&
                         (low_wrap_02 <= {1'b0, seg_threshold});
    assign boundary_12 = (high_diff_12 <= {{HIGH_WIDTH{1'b0}}, 1'b1}) &&
                         (low_wrap_12 <= {1'b0, seg_threshold});

    assign any_boundary_agree = boundary_01 || boundary_02 || boundary_12;
    assign any_segmented_pair_agrees = seg_agree_01 || seg_agree_02 || seg_agree_12;
    assign any_structural_pair_agrees = any_segmented_pair_agrees || any_boundary_agree;

    assign structural_reference_agrees = (effective_reference_index == 2'd1) ?
                                         (seg_agree_01 || seg_agree_12 || boundary_01 || boundary_12) :
                                         (effective_reference_index == 2'd2) ?
                                         (seg_agree_02 || seg_agree_12 || boundary_02 || boundary_12) :
                                         (seg_agree_01 || seg_agree_02 || boundary_01 || boundary_02);

    assign exact_lane_outlier_internal =
        (single_exact_lane_0 && !seg_agree_01 && !seg_agree_02 && (seg_agree_12 || boundary_12)) ||
        (single_exact_lane_1 && !seg_agree_01 && !seg_agree_12 && (seg_agree_02 || boundary_02)) ||
        (single_exact_lane_2 && !seg_agree_02 && !seg_agree_12 && (seg_agree_01 || boundary_01));

    always @(*)
    begin
        if (single_exact_lane_1)
        begin
            canonical_r0 = lane_1_result;
            canonical_r1 = lane_0_result;
            canonical_r2 = lane_2_result;
            canonical_ref_sel = remap_reference_index(effective_reference_index, 1'b1, 1'b0);
        end
        else if (single_exact_lane_2)
        begin
            canonical_r0 = lane_2_result;
            canonical_r1 = lane_0_result;
            canonical_r2 = lane_1_result;
            canonical_ref_sel = remap_reference_index(effective_reference_index, 1'b0, 1'b1);
        end
        else
        begin
            canonical_r0 = lane_0_result;
            canonical_r1 = lane_1_result;
            canonical_r2 = lane_2_result;
            canonical_ref_sel = effective_reference_index;
        end
    end

    segmented_error_tolerant_voter
    #(
        .WIDTH(WIDTH),
        .LOW_WIDTH(LOW_WIDTH)
    )
    canonical_segmented_voter
    (
        .r0                (   canonical_r0                 ),
        .r1                (   canonical_r1                 ),
        .r2                (   canonical_r2                 ),
        .t_low             (   seg_threshold                ),
        .t_wrap            (   seg_threshold                ),
        .strict            (   strict_compare_only          ),
        .ref_sel           (   canonical_ref_sel            ),
        .vote              (   canonical_vote               ),
        .fault_flag        (   canonical_fault_flag         ),
        .exact_lane_outlier(   canonical_exact_lane_outlier ),
        .seg_01            (   canonical_seg_01             ),
        .seg_02            (   canonical_seg_02             ),
        .seg_12            (   canonical_seg_12             ),
        .boundary_12       (   canonical_boundary_12        )
    );

    always @(*)
    begin
        vote_result_reg = canonical_vote;
        decision_type_reg = VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT;
        fault_flag_reg = canonical_fault_flag;
        exact_lane_outlier_reg = exact_lane_outlier_internal;

        if (single_exact_lane)
        begin
            vote_result_reg = canonical_vote;
            fault_flag_reg = canonical_fault_flag;
            exact_lane_outlier_reg = exact_lane_outlier_internal || canonical_exact_lane_outlier;

            if (canonical_seg_01 || canonical_seg_02)
                decision_type_reg = VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT;
            else if (canonical_seg_12 || canonical_boundary_12 || exact_lane_outlier_reg)
                decision_type_reg = VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK;
            else if (strict_compare_only)
                decision_type_reg = VOTER_DECISION_STRICT_REFERENCE_FALLBACK;
            else
                decision_type_reg = VOTER_DECISION_ACCURATE_LANE_FALLBACK;
        end
        else if (!any_accurate_lane)
        begin
            if (structural_reference_agrees)
            begin
                vote_result_reg = reference_result;
                decision_type_reg = VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT;
                fault_flag_reg = 1'b0;
            end
            else if (any_structural_pair_agrees)
            begin
                vote_result_reg = median_result;
                decision_type_reg = VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK;
                fault_flag_reg = 1'b1;
            end
            else if (strict_compare_only)
            begin
                vote_result_reg = reference_result;
                decision_type_reg = VOTER_DECISION_STRICT_REFERENCE_FALLBACK;
                fault_flag_reg = 1'b1;
            end
            else
            begin
                vote_result_reg = median_result;
                decision_type_reg = VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK;
                fault_flag_reg = 1'b1;
            end
            exact_lane_outlier_reg = 1'b0;
        end
        else
        begin
            if (structural_reference_agrees)
            begin
                vote_result_reg = reference_result;
                decision_type_reg = VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT;
                fault_flag_reg = 1'b0;
            end
            else if (any_structural_pair_agrees)
            begin
                vote_result_reg = median_result;
                decision_type_reg = VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK;
                fault_flag_reg = 1'b1;
            end
            else if (strict_compare_only)
            begin
                vote_result_reg = reference_result;
                decision_type_reg = VOTER_DECISION_STRICT_REFERENCE_FALLBACK;
                fault_flag_reg = 1'b1;
            end
            else
            begin
                vote_result_reg = accurate_fallback_result;
                decision_type_reg = VOTER_DECISION_ACCURATE_LANE_FALLBACK;
                fault_flag_reg = 1'b1;
            end
            exact_lane_outlier_reg = 1'b0;
        end
    end

    assign vote_result = vote_result_reg;
    assign decision_type = decision_type_reg;
    assign fault_flag = fault_flag_reg;
    assign exact_lane_outlier = exact_lane_outlier_reg;

endmodule
