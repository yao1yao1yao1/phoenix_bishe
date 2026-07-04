`timescale 1 ns / 1 ns
`include "segmented_error_tolerant_voter.v"

module segmented_error_tolerant_voter_activity_tb;

    localparam WIDTH = 32;
    localparam LOW_WIDTH = 8;
    localparam integer RANDOM_VECTORS = 10000;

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

    reg  [WIDTH-1:0]     prev_vote;
    reg                  prev_fault_flag;
    reg                  prev_exact_lane_outlier;
    reg                  prev_seg_01;
    reg                  prev_seg_02;
    reg                  prev_seg_12;
    reg                  prev_boundary_12;
    reg                  initialized;
    reg  [31:0]          prng_state;

    integer              i;
    integer              summary_fd;
    integer              vote_bit_toggles;
    integer              vote_word_toggles;
    integer              fault_flag_toggles;
    integer              exact_lane_outlier_toggles;
    integer              seg_01_toggles;
    integer              seg_02_toggles;
    integer              seg_12_toggles;
    integer              boundary_12_toggles;
    integer              total_output_toggles;
    integer              internal_observed_toggles;

    segmented_error_tolerant_voter
    #(
        .WIDTH(WIDTH),
        .LOW_WIDTH(LOW_WIDTH)
    )
    dut
    (
        .r0                (r0),
        .r1                (r1),
        .r2                (r2),
        .t_low             (t_low),
        .t_wrap            (t_wrap),
        .strict            (strict),
        .ref_sel           (ref_sel),
        .vote              (vote),
        .fault_flag        (fault_flag),
        .exact_lane_outlier(exact_lane_outlier),
        .seg_01            (seg_01),
        .seg_02            (seg_02),
        .seg_12            (seg_12),
        .boundary_12       (boundary_12)
    );

    function [31:0] xorshift32;
        input [31:0] state;
        reg   [31:0] x;
        begin
            x = state;
            x = x ^ (x << 13);
            x = x ^ (x >> 17);
            x = x ^ (x << 5);
            xorshift32 = x;
        end
    endfunction

    function integer popcount32;
        input [31:0] value;
        integer bit_index;
        begin
            popcount32 = 0;
            for (bit_index = 0; bit_index < 32; bit_index = bit_index + 1)
                popcount32 = popcount32 + value[bit_index];
        end
    endfunction

    task drive_vector;
        input integer index;
        reg [31:0] base_value;
        reg [31:0] far_value;
        reg [7:0]  delta_a;
        reg [7:0]  delta_b;
        reg [23:0] high_part;
        begin
            prng_state = xorshift32(prng_state);
            base_value = prng_state;
            prng_state = xorshift32(prng_state);
            far_value = prng_state ^ 32'h13579bdf;
            prng_state = xorshift32(prng_state);
            delta_a = prng_state[2:0];
            prng_state = xorshift32(prng_state);
            delta_b = prng_state[2:0];
            prng_state = xorshift32(prng_state);
            high_part = prng_state[31:8];

            case (index % 5)
                0:
                begin
                    r0 = base_value;
                    r1 = base_value + {24'd0, delta_a};
                    r2 = far_value;
                end
                1:
                begin
                    r0 = base_value;
                    r1 = far_value;
                    r2 = base_value - {24'd0, delta_a};
                end
                2:
                begin
                    r0 = far_value;
                    r1 = base_value;
                    r2 = base_value + {24'd0, delta_b};
                end
                3:
                begin
                    r0 = far_value;
                    r1 = {high_part, 8'hfc + delta_a[1:0]};
                    r2 = {high_part + 24'd1, delta_b};
                end
                default:
                begin
                    r0 = base_value;
                    r1 = far_value;
                    prng_state = xorshift32(prng_state);
                    r2 = prng_state;
                end
            endcase
        end
    endtask

    task accumulate_toggles;
        begin
            if (initialized)
            begin
                vote_bit_toggles = vote_bit_toggles + popcount32(vote ^ prev_vote);
                vote_word_toggles = vote_word_toggles + (vote != prev_vote);
                fault_flag_toggles = fault_flag_toggles + (fault_flag ^ prev_fault_flag);
                exact_lane_outlier_toggles = exact_lane_outlier_toggles + (exact_lane_outlier ^ prev_exact_lane_outlier);
                seg_01_toggles = seg_01_toggles + (seg_01 ^ prev_seg_01);
                seg_02_toggles = seg_02_toggles + (seg_02 ^ prev_seg_02);
                seg_12_toggles = seg_12_toggles + (seg_12 ^ prev_seg_12);
                boundary_12_toggles = boundary_12_toggles + (boundary_12 ^ prev_boundary_12);
            end

            prev_vote = vote;
            prev_fault_flag = fault_flag;
            prev_exact_lane_outlier = exact_lane_outlier;
            prev_seg_01 = seg_01;
            prev_seg_02 = seg_02;
            prev_seg_12 = seg_12;
            prev_boundary_12 = boundary_12;
            initialized = 1'b1;
        end
    endtask

    initial
    begin
        $dumpfile("Documents/bishe/voter_synth_compare/voter_synth_raw/segmented_error_tolerant_voter_activity.vcd");
        $dumpvars(0, segmented_error_tolerant_voter_activity_tb);

        r0 = {WIDTH{1'b0}};
        r1 = {WIDTH{1'b0}};
        r2 = {WIDTH{1'b0}};
        t_low = 8'd8;
        t_wrap = 8'd8;
        strict = 1'b0;
        ref_sel = 2'b00;

        prev_vote = {WIDTH{1'b0}};
        prev_fault_flag = 1'b0;
        prev_exact_lane_outlier = 1'b0;
        prev_seg_01 = 1'b0;
        prev_seg_02 = 1'b0;
        prev_seg_12 = 1'b0;
        prev_boundary_12 = 1'b0;
        initialized = 1'b0;
        prng_state = 32'h1badf00d;

        vote_bit_toggles = 0;
        vote_word_toggles = 0;
        fault_flag_toggles = 0;
        exact_lane_outlier_toggles = 0;
        seg_01_toggles = 0;
        seg_02_toggles = 0;
        seg_12_toggles = 0;
        boundary_12_toggles = 0;

        #1;
        accumulate_toggles();

        for (i = 0; i < RANDOM_VECTORS; i = i + 1)
        begin
            drive_vector(i);
            #1;
            accumulate_toggles();
        end

        total_output_toggles = vote_bit_toggles + fault_flag_toggles;
        internal_observed_toggles = exact_lane_outlier_toggles +
                                     seg_01_toggles +
                                     seg_02_toggles +
                                     seg_12_toggles +
                                     boundary_12_toggles;

        summary_fd = $fopen("Documents/bishe/voter_synth_compare/voter_synth_raw/segmented_error_tolerant_voter_activity.txt", "w");
        $fwrite(summary_fd, "module=segmented_error_tolerant_voter\n");
        $fwrite(summary_fd, "vectors=%0d\n", RANDOM_VECTORS);
        $fwrite(summary_fd, "strict=%0d\n", strict);
        $fwrite(summary_fd, "ref_sel=%0d\n", ref_sel);
        $fwrite(summary_fd, "t_low=%0d\n", t_low);
        $fwrite(summary_fd, "t_wrap=%0d\n", t_wrap);
        $fwrite(summary_fd, "vote_bit_toggles=%0d\n", vote_bit_toggles);
        $fwrite(summary_fd, "vote_word_toggles=%0d\n", vote_word_toggles);
        $fwrite(summary_fd, "fault_flag_toggles=%0d\n", fault_flag_toggles);
        $fwrite(summary_fd, "exact_lane_outlier_toggles=%0d\n", exact_lane_outlier_toggles);
        $fwrite(summary_fd, "seg_01_toggles=%0d\n", seg_01_toggles);
        $fwrite(summary_fd, "seg_02_toggles=%0d\n", seg_02_toggles);
        $fwrite(summary_fd, "seg_12_toggles=%0d\n", seg_12_toggles);
        $fwrite(summary_fd, "boundary_12_toggles=%0d\n", boundary_12_toggles);
        $fwrite(summary_fd, "total_output_toggles=%0d\n", total_output_toggles);
        $fwrite(summary_fd, "internal_observed_toggles=%0d\n", internal_observed_toggles);
        $fclose(summary_fd);

        $display("SEGMENTED_VOTER_ACTIVITY vectors=%0d vote_bit_toggles=%0d total_output_toggles=%0d internal_observed_toggles=%0d",
                 RANDOM_VECTORS, vote_bit_toggles, total_output_toggles, internal_observed_toggles);
        $finish;
    end

endmodule
