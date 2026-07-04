`timescale 1 ns / 1 ns

module full_32bit_voter_for_synth #(
    parameter WIDTH = 32,
    parameter LOW_WIDTH = 8
)(
    input  wire [WIDTH-1:0]           r0,
    input  wire [WIDTH-1:0]           r1,
    input  wire [WIDTH-1:0]           r2,
    input  wire [LOW_WIDTH-1:0]       t_low,
    input  wire [LOW_WIDTH-1:0]       t_wrap,
    input  wire                       strict,
    input  wire [1:0]                 ref_sel,
    output reg  [WIDTH-1:0]           vote,
    output reg                        fault_flag,
    output reg                        exact_lane_outlier,
    output wire                       seg_01,
    output wire                       seg_02,
    output wire                       seg_12,
    output wire                       boundary_12
);

    function [WIDTH:0] signed_abs_diff;
        input [WIDTH-1:0] lhs;
        input [WIDTH-1:0] rhs;
        reg signed [WIDTH:0] lhs_ext;
        reg signed [WIDTH:0] rhs_ext;
        reg signed [WIDTH:0] delta;
        begin
            lhs_ext = {lhs[WIDTH-1], lhs};
            rhs_ext = {rhs[WIDTH-1], rhs};
            delta = lhs_ext - rhs_ext;
            signed_abs_diff = delta[WIDTH] ? -delta : delta;
        end
    endfunction

    function [WIDTH-1:0] median3_signed;
        input [WIDTH-1:0] a;
        input [WIDTH-1:0] b;
        input [WIDTH-1:0] c;
        begin
            if ((($signed(a) <= $signed(b)) && ($signed(b) <= $signed(c))) ||
                (($signed(c) <= $signed(b)) && ($signed(b) <= $signed(a))))
                median3_signed = b;
            else if ((($signed(b) <= $signed(a)) && ($signed(a) <= $signed(c))) ||
                     (($signed(c) <= $signed(a)) && ($signed(a) <= $signed(b))))
                median3_signed = a;
            else
                median3_signed = c;
        end
    endfunction

    reg  [WIDTH-1:0] reference_lane;
    wire exact_majority_01;
    wire exact_majority_02;
    wire exact_majority_12;
    wire exact_majority_hit;
    wire [WIDTH-1:0] exact_majority_result;

    wire [WIDTH:0] diff_01;
    wire [WIDTH:0] diff_02;
    wire [WIDTH:0] diff_12;
    wire [WIDTH:0] threshold_ext;
    wire agree_01;
    wire agree_02;
    wire agree_12;
    wire any_pair_agrees;
    wire reference_pair_agrees;
    wire [WIDTH-1:0] median_result;
    wire exact_lane_supported;
    wire exact_lane_outlier_internal;

    assign exact_majority_01 = (r0 == r1);
    assign exact_majority_02 = (r0 == r2);
    assign exact_majority_12 = (r1 == r2);
    assign exact_majority_hit = exact_majority_01 || exact_majority_02 || exact_majority_12;
    assign exact_majority_result = (exact_majority_01 || exact_majority_02) ? r0 : r1;

    assign diff_01 = signed_abs_diff(r0, r1);
    assign diff_02 = signed_abs_diff(r0, r2);
    assign diff_12 = signed_abs_diff(r1, r2);
    assign threshold_ext = {{(WIDTH - LOW_WIDTH + 1){1'b0}}, t_low};

    assign agree_01 = diff_01 <= threshold_ext;
    assign agree_02 = diff_02 <= threshold_ext;
    assign agree_12 = diff_12 <= threshold_ext;
    assign any_pair_agrees = agree_01 || agree_02 || agree_12;

    assign median_result = median3_signed(r0, r1, r2);

    assign seg_01 = agree_01;
    assign seg_02 = agree_02;
    assign seg_12 = agree_12;
    assign boundary_12 = 1'b0;

    assign exact_lane_supported = exact_majority_01 || exact_majority_02 || agree_01 || agree_02;
    assign exact_lane_outlier_internal = !agree_01 && !agree_02 && agree_12;

    always @(*)
    begin
        case (ref_sel)
            2'b01: reference_lane = r1;
            2'b10: reference_lane = r2;
            default: reference_lane = r0;
        endcase
    end

    assign reference_pair_agrees = (ref_sel == 2'b01) ? (agree_01 || agree_12) :
                                   (ref_sel == 2'b10) ? (agree_02 || agree_12) :
                                                        (agree_01 || agree_02);

    always @(*)
    begin
        if (exact_majority_hit)
            vote = exact_majority_result;
        else if (strict)
            vote = exact_lane_outlier_internal ? median_result : reference_lane;
        else if (reference_pair_agrees)
            vote = reference_lane;
        else if (any_pair_agrees)
            vote = median_result;
        else
            vote = exact_lane_outlier_internal ? median_result : r0;

        fault_flag = !exact_lane_supported;
        exact_lane_outlier = exact_lane_outlier_internal;
    end

    // Keep the interface aligned with the segmented voter; the full voter does
    // not use wrap-distance logic.
    wire [LOW_WIDTH-1:0] unused_t_wrap = t_wrap;

endmodule
