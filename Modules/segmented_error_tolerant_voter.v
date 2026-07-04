`timescale 1 ns / 1 ns

module segmented_error_tolerant_voter #(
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

    localparam integer HIGH_WIDTH = WIDTH - LOW_WIDTH;

    wire [HIGH_WIDTH-1:0] high_0;
    wire [HIGH_WIDTH-1:0] high_1;
    wire [HIGH_WIDTH-1:0] high_2;
    wire [LOW_WIDTH-1:0]  low_0;
    wire [LOW_WIDTH-1:0]  low_1;
    wire [LOW_WIDTH-1:0]  low_2;

    wire [LOW_WIDTH:0]    low_diff_01;
    wire [LOW_WIDTH:0]    low_diff_02;
    wire [LOW_WIDTH:0]    low_diff_12;
    wire [LOW_WIDTH:0]    low_wrap_diff_12;
    wire [HIGH_WIDTH:0]   high_diff_12;

    wire                  high_equal_01;
    wire                  high_equal_02;
    wire                  high_equal_12;
    wire                  high_adjacent_12;

    reg  [WIDTH-1:0]      reference_lane;

    assign high_0 = r0[WIDTH-1:LOW_WIDTH];
    assign high_1 = r1[WIDTH-1:LOW_WIDTH];
    assign high_2 = r2[WIDTH-1:LOW_WIDTH];

    assign low_0 = r0[LOW_WIDTH-1:0];
    assign low_1 = r1[LOW_WIDTH-1:0];
    assign low_2 = r2[LOW_WIDTH-1:0];

    assign high_equal_01 = (high_0 == high_1);
    assign high_equal_02 = (high_0 == high_2);
    assign high_equal_12 = (high_1 == high_2);

    assign low_diff_01 = abs_low_diff(low_0, low_1);
    assign low_diff_02 = abs_low_diff(low_0, low_2);
    assign low_diff_12 = abs_low_diff(low_1, low_2);
    assign high_diff_12 = abs_high_diff(high_1, high_2);
    assign low_wrap_diff_12 = wrap_low_diff(low_1, low_2);

    assign seg_01 = high_equal_01 && (low_diff_01 <= {1'b0, t_low});
    assign seg_02 = high_equal_02 && (low_diff_02 <= {1'b0, t_low});
    assign seg_12 = high_equal_12 && (low_diff_12 <= {1'b0, t_low});

    assign high_adjacent_12 = (high_diff_12 <= {{HIGH_WIDTH{1'b0}}, 1'b1});
    assign boundary_12 = high_adjacent_12 && (low_wrap_diff_12 <= {1'b0, t_wrap});

    function [LOW_WIDTH:0] abs_low_diff;
        input [LOW_WIDTH-1:0] lhs;
        input [LOW_WIDTH-1:0] rhs;
        begin
            if (lhs >= rhs)
                abs_low_diff = {1'b0, lhs} - {1'b0, rhs};
            else
                abs_low_diff = {1'b0, rhs} - {1'b0, lhs};
        end
    endfunction

    function [HIGH_WIDTH:0] abs_high_diff;
        input [HIGH_WIDTH-1:0] lhs;
        input [HIGH_WIDTH-1:0] rhs;
        begin
            if (lhs >= rhs)
                abs_high_diff = {1'b0, lhs} - {1'b0, rhs};
            else
                abs_high_diff = {1'b0, rhs} - {1'b0, lhs};
        end
    endfunction

    function [LOW_WIDTH:0] wrap_low_diff;
        input [LOW_WIDTH-1:0] lhs;
        input [LOW_WIDTH-1:0] rhs;
        reg   [LOW_WIDTH:0] direct_diff;
        reg   [LOW_WIDTH:0] wrapped_diff;
        begin
            direct_diff = abs_low_diff(lhs, rhs);
            wrapped_diff = ({1'b1, {LOW_WIDTH{1'b0}}} - direct_diff);
            if (direct_diff <= wrapped_diff)
                wrap_low_diff = direct_diff;
            else
                wrap_low_diff = wrapped_diff;
        end
    endfunction

    function [WIDTH-1:0] median3_signed;
        input [WIDTH-1:0] a;
        input [WIDTH-1:0] b;
        input [WIDTH-1:0] c;
        begin
            if (($signed(a) >= $signed(b) && $signed(a) <= $signed(c)) ||
                ($signed(a) <= $signed(b) && $signed(a) >= $signed(c)))
                median3_signed = a;
            else if (($signed(b) >= $signed(a) && $signed(b) <= $signed(c)) ||
                     ($signed(b) <= $signed(a) && $signed(b) >= $signed(c)))
                median3_signed = b;
            else
                median3_signed = c;
        end
    endfunction

    always @(*)
    begin
        case (ref_sel)
            2'b01: reference_lane = r1;
            2'b10: reference_lane = r2;
            default: reference_lane = r0;
        endcase
    end

    always @(*)
    begin
        vote = r0;
        fault_flag = 1'b0;
        exact_lane_outlier = 1'b0;

        if (seg_01 || seg_02)
        begin
            vote = r0;
            fault_flag = 1'b0;
            exact_lane_outlier = 1'b0;
        end
        else if (seg_12)
        begin
            vote = median3_signed(r0, r1, r2);
            fault_flag = 1'b1;
            exact_lane_outlier = 1'b1;
        end
        else if (boundary_12)
        begin
            vote = median3_signed(r0, r1, r2);
            fault_flag = 1'b1;
            exact_lane_outlier = 1'b1;
        end
        else if (strict)
        begin
            vote = reference_lane;
            fault_flag = 1'b1;
            exact_lane_outlier = 1'b0;
        end
        else
        begin
            vote = r0;
            fault_flag = 1'b1;
            exact_lane_outlier = 1'b0;
        end
    end

endmodule
