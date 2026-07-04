`timescale 1 ns / 1 ns
`include "segmented_error_tolerant_voter.v"

module segmented_error_tolerant_voter_tb;

    localparam WIDTH = 32;
    localparam LOW_WIDTH = 8;

    reg  [WIDTH-1:0]     r0;
    reg  [WIDTH-1:0]     r1;
    reg  [WIDTH-1:0]     r2;
    reg  [LOW_WIDTH-1:0] t_low;
    reg  [LOW_WIDTH-1:0] t_wrap;
    reg                  strict;
    reg  [1:0]           ref_sel;

    wire [WIDTH-1:0]     vote;
    wire                 fault_flag;
    wire                 exact_lane_outlier;
    wire                 seg_01;
    wire                 seg_02;
    wire                 seg_12;
    wire                 boundary_12;

    reg  [WIDTH-1:0]     expected_vote;

    segmented_error_tolerant_voter
    #(
        .WIDTH(WIDTH),
        .LOW_WIDTH(LOW_WIDTH)
    )
    dut
    (
        .r0                (   r0                  ),
        .r1                (   r1                  ),
        .r2                (   r2                  ),
        .t_low             (   t_low               ),
        .t_wrap            (   t_wrap              ),
        .strict            (   strict              ),
        .ref_sel           (   ref_sel             ),
        .vote              (   vote                ),
        .fault_flag        (   fault_flag          ),
        .exact_lane_outlier(   exact_lane_outlier  ),
        .seg_01            (   seg_01              ),
        .seg_02            (   seg_02              ),
        .seg_12            (   seg_12              ),
        .boundary_12       (   boundary_12         )
    );

    function [WIDTH-1:0] median3_signed_ref;
        input [WIDTH-1:0] a;
        input [WIDTH-1:0] b;
        input [WIDTH-1:0] c;
        begin
            if (($signed(a) >= $signed(b) && $signed(a) <= $signed(c)) ||
                ($signed(a) <= $signed(b) && $signed(a) >= $signed(c)))
                median3_signed_ref = a;
            else if (($signed(b) >= $signed(a) && $signed(b) <= $signed(c)) ||
                     ($signed(b) <= $signed(a) && $signed(b) >= $signed(c)))
                median3_signed_ref = b;
            else
                median3_signed_ref = c;
        end
    endfunction

    task show_case;
        input [255:0] case_name;
        begin
            $display("[%0s] r0=0x%08h r1=0x%08h r2=0x%08h seg01=%0d seg02=%0d seg12=%0d boundary12=%0d vote=0x%08h fault=%0d outlier=%0d",
                     case_name, r0, r1, r2, seg_01, seg_02, seg_12, boundary_12, vote, fault_flag, exact_lane_outlier);
        end
    endtask

    task check_true;
        input [255:0] case_name;
        input [255:0] message;
        input         condition;
        begin
            if (!condition)
            begin
                $display("FAIL: %0s -- %0s", case_name, message);
                $finish_and_return(1);
            end
        end
    endtask

    initial
    begin
        $dumpfile("segmented_error_tolerant_voter_tb.vcd");
        $dumpvars(0, segmented_error_tolerant_voter_tb);

        t_low  = 8'd8;
        t_wrap = 8'd8;
        strict = 1'b0;
        ref_sel = 2'b00;

        // Case 1
        r0 = 32'h00000105; r1 = 32'h00000108; r2 = 32'h00001000; #1;
        show_case("case1_r0_r1_segmented_agree");
        check_true("case1", "seg_01 should be 1", seg_01 == 1'b1);
        check_true("case1", "vote should return r0", vote == r0);
        check_true("case1", "fault_flag should be 0", fault_flag == 1'b0);
        check_true("case1", "outlier should be 0", exact_lane_outlier == 1'b0);

        // Case 2
        r0 = 32'h00000210; r1 = 32'h00002000; r2 = 32'h00000215; #1;
        show_case("case2_r0_r2_segmented_agree");
        check_true("case2", "seg_02 should be 1", seg_02 == 1'b1);
        check_true("case2", "vote should return r0", vote == r0);
        check_true("case2", "fault_flag should be 0", fault_flag == 1'b0);

        // Case 3
        r0 = 32'h00001000; r1 = 32'h00000205; r2 = 32'h00000209; #1;
        expected_vote = median3_signed_ref(r0, r1, r2);
        show_case("case3_exact_lane_outlier_segmented");
        check_true("case3", "seg_12 should be 1", seg_12 == 1'b1);
        check_true("case3", "outlier should be 1", exact_lane_outlier == 1'b1);
        check_true("case3", "vote should equal median3", vote == expected_vote);
        check_true("case3", "fault_flag should be 1", fault_flag == 1'b1);

        // Case 4
        r0 = 32'h00001000; r1 = 32'h000001FE; r2 = 32'h00000203; #1;
        expected_vote = median3_signed_ref(r0, r1, r2);
        show_case("case4_boundary_segmented_agree");
        check_true("case4", "boundary_12 should be 1", boundary_12 == 1'b1);
        check_true("case4", "outlier should be 1", exact_lane_outlier == 1'b1);
        check_true("case4", "vote should equal median3", vote == expected_vote);
        check_true("case4", "fault_flag should be 1", fault_flag == 1'b1);

        // Case 5
        strict = 1'b1;
        ref_sel = 2'b00;
        r0 = 32'h00000100; r1 = 32'h00000340; r2 = 32'h00000580; #1;
        show_case("case5_strict_reference_fallback");
        check_true("case5", "vote should fallback to r0", vote == r0);
        check_true("case5", "fault_flag should be 1", fault_flag == 1'b1);
        check_true("case5", "outlier should be 0", exact_lane_outlier == 1'b0);

        // Case 6
        strict = 1'b0;
        ref_sel = 2'b00;
        r0 = 32'h00000100; r1 = 32'h00000340; r2 = 32'h00000580; #1;
        show_case("case6_non_strict_exact_lane_fallback");
        check_true("case6", "vote should fallback to r0", vote == r0);
        check_true("case6", "fault_flag should be 1", fault_flag == 1'b1);
        check_true("case6", "outlier should be 0", exact_lane_outlier == 1'b0);

        // Case 7
        r0 = 32'h00000010; r1 = 32'h00000205; r2 = 32'h00000209; #1;
        expected_vote = median3_signed_ref(r0, r1, r2);
        show_case("case7_exact_lane_low_side_outlier");
        check_true("case7", "seg_12 should be 1", seg_12 == 1'b1);
        check_true("case7", "outlier should be 1", exact_lane_outlier == 1'b1);
        check_true("case7", "vote should equal median3", vote == expected_vote);
        check_true("case7", "fault_flag should be 1", fault_flag == 1'b1);

        // Case 8
        r0 = 32'h00001000; r1 = 32'h00000205; r2 = 32'h00000209; #1;
        expected_vote = median3_signed_ref(r0, r1, r2);
        show_case("case8_exact_lane_high_side_outlier");
        check_true("case8", "seg_12 should be 1", seg_12 == 1'b1);
        check_true("case8", "outlier should be 1", exact_lane_outlier == 1'b1);
        check_true("case8", "vote should equal median3", vote == expected_vote);
        check_true("case8", "fault_flag should be 1", fault_flag == 1'b1);

        $display("SEGMENTED VOTER TEST PASSED");
        $finish;
    end

endmodule
