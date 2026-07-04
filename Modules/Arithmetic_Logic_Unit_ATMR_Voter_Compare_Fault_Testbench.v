`timescale 1 ns / 1 ns
`include "Arithmetic_Logic_Unit.v"

module Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_Testbench;

    localparam [1 : 0] CONFIG_EXACT_TMR   = 2'd0;
    localparam [1 : 0] CONFIG_HYBRID_ATMR = 2'd1;
    localparam [1 : 0] CONFIG_F_ATMR      = 2'd2;

    localparam [3 : 0] FAULT_LOW_SMALL             = 4'd0;
    localparam [3 : 0] FAULT_LOW_LARGE             = 4'd1;
    localparam [3 : 0] FAULT_HIGH_BIT              = 4'd2;
    localparam [3 : 0] FAULT_LOW_SAME_HIGH_DIFF    = 4'd3;
    localparam [3 : 0] FAULT_HIGH_SAME_LOW_LARGE   = 4'd4;
    localparam [3 : 0] FAULT_BOUNDARY_SMALL_DIFF   = 4'd5;
    localparam [3 : 0] FAULT_EXACT_LANE_HIGH_OUTLIER = 4'd6;
    localparam [3 : 0] FAULT_EXACT_LANE_LOW_OUTLIER  = 4'd7;
    localparam [3 : 0] FAULT_DOUBLE_LANE_SAME_FAULT  = 4'd8;

    localparam [2 : 0] VOTER_DECISION_EXACT_MAJORITY                 = 3'd0;
    localparam [2 : 0] VOTER_DECISION_STRICT_REFERENCE_FALLBACK      = 3'd1;
    localparam [2 : 0] VOTER_DECISION_FULL_REFERENCE_AGREEMENT       = 3'd2;
    localparam [2 : 0] VOTER_DECISION_FULL_MEDIAN_FALLBACK           = 3'd3;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT  = 3'd4;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK      = 3'd5;
    localparam [2 : 0] VOTER_DECISION_ACCURATE_LANE_FALLBACK         = 3'd6;
    localparam [2 : 0] VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK         = 3'd7;

    localparam [7 : 0] FULL_THRESHOLD = 8'd8;
    localparam [7 : 0] LOW_THRESHOLD  = 8'd8;

    localparam [3 : 0] LANE_MASK_0    = 4'b0001;
    localparam [3 : 0] LANE_MASK_1    = 4'b0010;
    localparam [3 : 0] LANE_MASK_2    = 4'b0100;
    localparam [3 : 0] LANE_MASK_1_2  = 4'b0110;

    reg  [31 : 0] lane_0_result;
    reg  [31 : 0] lane_1_result;
    reg  [31 : 0] lane_2_result;
    reg           lane_0_uses_accurate;
    reg           lane_1_uses_accurate;
    reg           lane_2_uses_accurate;
    reg  [1  : 0] reference_select;
    reg           strict_compare_only;
    reg  [7  : 0] agreement_threshold;
    reg  [7  : 0] low_agreement_threshold;

    wire [31 : 0] full_vote_result;
    wire [2  : 0] full_decision_type;
    wire          full_high_equal_01_unused;
    wire          full_high_equal_02_unused;
    wire          full_high_equal_12_unused;
    wire [7  : 0] full_low_diff_01_unused;
    wire [7  : 0] full_low_diff_02_unused;
    wire [7  : 0] full_low_diff_12_unused;
    wire          full_seg_agree_01_unused;
    wire          full_seg_agree_02_unused;
    wire          full_seg_agree_12_unused;

    wire [31 : 0] seg_vote_result;
    wire [2  : 0] seg_decision_type;
    wire          seg_high_equal_01;
    wire          seg_high_equal_02;
    wire          seg_high_equal_12;
    wire [7  : 0] seg_low_diff_01;
    wire [7  : 0] seg_low_diff_02;
    wire [7  : 0] seg_low_diff_12;
    wire          seg_seg_agree_01;
    wire          seg_seg_agree_02;
    wire          seg_seg_agree_12;
    wire          seg_fault_flag;
    wire          seg_exact_lane_outlier;
    wire          seg_boundary_12;

    wire          full_fault_flag;
    wire          full_exact_lane_outlier;

    reg  [31 : 0] healthy_lane_0_result;
    reg  [31 : 0] healthy_lane_1_result;
    reg  [31 : 0] healthy_lane_2_result;
    reg  [31 : 0] healthy_full_vote_result;
    reg  [2  : 0] healthy_full_decision_type;
    reg  [31 : 0] healthy_seg_vote_result;
    reg  [2  : 0] healthy_seg_decision_type;

    integer case_id;
    integer config_index;
    integer lane_index;
    integer param_index;
    integer bit_index;

    reg [31 : 0] healthy_lane1_tmp;
    reg [31 : 0] healthy_lane2_tmp;
    reg [31 : 0] faulty_lane0_tmp;
    reg [31 : 0] faulty_lane1_tmp;
    reg [31 : 0] faulty_lane2_tmp;
    reg [31 : 0] alt_accept_out_tmp;
    reg [31 : 0] delta_base_tmp;
    integer      signed_delta_tmp;

    atmr_majority_voter
    #(
        .WIDTH(32),
        .SEGMENTED_LIGHT_WRAP_ENABLE(1'b0)
    )
    full_dut
    (
        .lane_0_result           (   lane_0_result               ),
        .lane_1_result           (   lane_1_result               ),
        .lane_2_result           (   lane_2_result               ),
        .lane_0_uses_accurate    (   lane_0_uses_accurate        ),
        .lane_1_uses_accurate    (   lane_1_uses_accurate        ),
        .lane_2_uses_accurate    (   lane_2_uses_accurate        ),
        .reference_select        (   reference_select            ),
        .strict_compare_only     (   strict_compare_only         ),
        .agreement_threshold     (   agreement_threshold         ),
        .segmented_voter_enable  (   1'b0                        ),
        .low_agreement_threshold (   low_agreement_threshold     ),
        .vote_result             (   full_vote_result            ),
        .decision_type           (   full_decision_type          ),
        .high_equal_01           (   full_high_equal_01_unused   ),
        .high_equal_02           (   full_high_equal_02_unused   ),
        .high_equal_12           (   full_high_equal_12_unused   ),
        .low_diff_01             (   full_low_diff_01_unused     ),
        .low_diff_02             (   full_low_diff_02_unused     ),
        .low_diff_12             (   full_low_diff_12_unused     ),
        .seg_agree_01            (   full_seg_agree_01_unused    ),
        .seg_agree_02            (   full_seg_agree_02_unused    ),
        .seg_agree_12            (   full_seg_agree_12_unused    )
    );

    assign full_fault_flag = decision_has_fault(full_decision_type);
    assign full_exact_lane_outlier = full_dut.exact_lane_outlier_internal;

    atmr_segmented_et_voter_wrapper
    #(
        .WIDTH(32),
        .LOW_WIDTH(8)
    )
    seg_dut
    (
        .lane_0_result           (   lane_0_result               ),
        .lane_1_result           (   lane_1_result               ),
        .lane_2_result           (   lane_2_result               ),
        .lane_0_uses_accurate    (   lane_0_uses_accurate        ),
        .lane_1_uses_accurate    (   lane_1_uses_accurate        ),
        .lane_2_uses_accurate    (   lane_2_uses_accurate        ),
        .reference_select        (   reference_select            ),
        .strict_compare_only     (   strict_compare_only         ),
        .agreement_threshold     (   agreement_threshold         ),
        .segmented_voter_enable  (   1'b1                        ),
        .low_agreement_threshold (   low_agreement_threshold     ),
        .vote_result             (   seg_vote_result             ),
        .decision_type           (   seg_decision_type           ),
        .high_equal_01           (   seg_high_equal_01           ),
        .high_equal_02           (   seg_high_equal_02           ),
        .high_equal_12           (   seg_high_equal_12           ),
        .low_diff_01             (   seg_low_diff_01             ),
        .low_diff_02             (   seg_low_diff_02             ),
        .low_diff_12             (   seg_low_diff_12             ),
        .seg_agree_01            (   seg_seg_agree_01            ),
        .seg_agree_02            (   seg_seg_agree_02            ),
        .seg_agree_12            (   seg_seg_agree_12            ),
        .fault_flag              (   seg_fault_flag              ),
        .exact_lane_outlier      (   seg_exact_lane_outlier      ),
        .boundary_12             (   seg_boundary_12             )
    );

    function [255 : 0] config_name;
        input [1 : 0] config_id;
        begin
            case (config_id)
                CONFIG_EXACT_TMR:   config_name = "exact_tmr";
                CONFIG_HYBRID_ATMR: config_name = "hybrid_atmr";
                default:            config_name = "f_atmr";
            endcase
        end
    endfunction

    function [255 : 0] fault_name;
        input [3 : 0] fault_id;
        begin
            case (fault_id)
                FAULT_LOW_SMALL:               fault_name = "low_small_fault";
                FAULT_LOW_LARGE:               fault_name = "low_large_fault";
                FAULT_HIGH_BIT:                fault_name = "high_bit_fault";
                FAULT_LOW_SAME_HIGH_DIFF:      fault_name = "low_same_high_diff";
                FAULT_HIGH_SAME_LOW_LARGE:     fault_name = "high_same_low_large";
                FAULT_BOUNDARY_SMALL_DIFF:     fault_name = "boundary_small_diff";
                FAULT_EXACT_LANE_HIGH_OUTLIER: fault_name = "exact_lane_high_outlier";
                FAULT_EXACT_LANE_LOW_OUTLIER:  fault_name = "exact_lane_low_outlier";
                default:                       fault_name = "double_lane_same_fault";
            endcase
        end
    endfunction

    function [255 : 0] voter_name;
        input is_segmented;
        begin
            voter_name = is_segmented ? "segmented_error_tolerant_voter" : "full_32bit_voter";
        end
    endfunction

    function [255 : 0] lane_name;
        input [3 : 0] lane_mask;
        begin
            case (lane_mask)
                LANE_MASK_0:   lane_name = "lane0";
                LANE_MASK_1:   lane_name = "lane1";
                LANE_MASK_2:   lane_name = "lane2";
                LANE_MASK_1_2: lane_name = "lane1+lane2";
                default:       lane_name = "unknown";
            endcase
        end
    endfunction

    function [255 : 0] decision_name;
        input [2 : 0] decision_value;
        begin
            case (decision_value)
                VOTER_DECISION_EXACT_MAJORITY:                decision_name = "exact_majority";
                VOTER_DECISION_STRICT_REFERENCE_FALLBACK:     decision_name = "strict_reference_fallback";
                VOTER_DECISION_FULL_REFERENCE_AGREEMENT:      decision_name = "full_reference_agreement";
                VOTER_DECISION_FULL_MEDIAN_FALLBACK:          decision_name = "full_median_fallback";
                VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT: decision_name = "segmented_reference_agreement";
                VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK:     decision_name = "segmented_median_fallback";
                VOTER_DECISION_ACCURATE_LANE_FALLBACK:        decision_name = "accurate_lane_fallback";
                default:                                      decision_name = "f_atmr_median_fallback";
            endcase
        end
    endfunction

    function decision_has_fault;
        input [2 : 0] decision_value;
        begin
            case (decision_value)
                VOTER_DECISION_EXACT_MAJORITY,
                VOTER_DECISION_FULL_REFERENCE_AGREEMENT,
                VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT:
                    decision_has_fault = 1'b0;
                default:
                    decision_has_fault = 1'b1;
            endcase
        end
    endfunction

    function [31 : 0] add_signed_delta;
        input [31 : 0] base_value;
        input integer  signed_delta;
        reg signed [32 : 0] tmp;
        begin
            tmp = $signed({1'b0, base_value}) + signed_delta;
            add_signed_delta = tmp[31 : 0];
        end
    endfunction

    function [31 : 0] median3_signed_ref;
        input [31 : 0] a;
        input [31 : 0] b;
        input [31 : 0] c;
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

    task expect_true;
        input [511 : 0] scenario_name;
        input           condition;
        begin
            if (!condition)
            begin
                $display("ERROR,%0s", scenario_name);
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
                $display("ERROR,%0s,expected=0x%08h,actual=0x%08h", scenario_name, expected_value, actual_value);
                $finish_and_return(1);
            end
        end
    endtask

    task apply_config;
        input [1 : 0] config_id;
        begin
            strict_compare_only = 1'b0;
            agreement_threshold = FULL_THRESHOLD;
            low_agreement_threshold = LOW_THRESHOLD;
            case (config_id)
                CONFIG_EXACT_TMR:
                begin
                    lane_0_uses_accurate = 1'b1;
                    lane_1_uses_accurate = 1'b1;
                    lane_2_uses_accurate = 1'b1;
                    reference_select = 2'b11;
                end
                CONFIG_HYBRID_ATMR:
                begin
                    lane_0_uses_accurate = 1'b1;
                    lane_1_uses_accurate = 1'b0;
                    lane_2_uses_accurate = 1'b0;
                    reference_select = 2'b11;
                end
                default:
                begin
                    lane_0_uses_accurate = 1'b0;
                    lane_1_uses_accurate = 1'b0;
                    lane_2_uses_accurate = 1'b0;
                    reference_select = 2'b00;
                end
            endcase
        end
    endtask

    task capture_healthy_outputs;
        begin
            healthy_lane_0_result = lane_0_result;
            healthy_lane_1_result = lane_1_result;
            healthy_lane_2_result = lane_2_result;
            healthy_full_vote_result = full_vote_result;
            healthy_full_decision_type = full_decision_type;
            healthy_seg_vote_result = seg_vote_result;
            healthy_seg_decision_type = seg_decision_type;
        end
    endtask

    task log_detail_row;
        input [1  : 0] config_id;
        input [3  : 0] fault_id;
        input integer  fault_param;
        input [3  : 0] fault_lane_mask;
        input          accept_alt_valid;
        input [31 : 0] accept_alt_out;
        input          pair_should_accept;
        input          should_mask;
        input          is_high_fault;
        input          is_low_small_fault;
        input          is_low_large_fault;
        input          is_boundary_small_diff;
        input          is_exact_lane_outlier_case;
        input          is_double_fault_case;
        input          is_segmented;
        reg   [31 : 0] voted_out;
        reg   [2  : 0] faulted_decision_type_value;
        reg   [2  : 0] healthy_decision_type_value;
        reg            fault_flag_value;
        reg            exact_lane_outlier_value;
        reg            masked_case;
        reg            false_accept_case;
        reg            false_reject_case;
        reg            reference_fallback_case;
        reg            accurate_fallback_case;
        reg            median_fallback_case;
        reg            exact_majority_case;
        begin
            if (is_segmented)
            begin
                voted_out = seg_vote_result;
                faulted_decision_type_value = seg_decision_type;
                healthy_decision_type_value = healthy_seg_decision_type;
                fault_flag_value = seg_fault_flag;
                exact_lane_outlier_value = seg_exact_lane_outlier;
            end
            else
            begin
                voted_out = full_vote_result;
                faulted_decision_type_value = full_decision_type;
                healthy_decision_type_value = healthy_full_decision_type;
                fault_flag_value = full_fault_flag;
                exact_lane_outlier_value = full_exact_lane_outlier;
            end

            masked_case = (voted_out == healthy_full_vote_result) ||
                          (accept_alt_valid && (voted_out == accept_alt_out));
            false_accept_case = should_mask && !pair_should_accept && !is_double_fault_case && !masked_case;
            false_reject_case = should_mask && pair_should_accept && !is_double_fault_case && !masked_case;
            reference_fallback_case = (faulted_decision_type_value == VOTER_DECISION_STRICT_REFERENCE_FALLBACK);
            accurate_fallback_case = (faulted_decision_type_value == VOTER_DECISION_ACCURATE_LANE_FALLBACK);
            median_fallback_case =  (faulted_decision_type_value == VOTER_DECISION_FULL_MEDIAN_FALLBACK) ||
                                    (faulted_decision_type_value == VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK) ||
                                    (faulted_decision_type_value == VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK);
            exact_majority_case = (faulted_decision_type_value == VOTER_DECISION_EXACT_MAJORITY);

            $display(
                "FAULT_DETAIL,%0d,%0s,%0s,%0d,%0s,%0s,%0d,%0d,%0d,%0d,%0d,%08h,%0d,%08h,%08h,%08h,%08h,%08h,%08h,%08h,%08h,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",
                case_id,
                config_name(config_id),
                fault_name(fault_id),
                fault_param,
                lane_name(fault_lane_mask),
                voter_name(is_segmented),
                strict_compare_only,
                lane_0_uses_accurate,
                lane_1_uses_accurate,
                lane_2_uses_accurate,
                reference_select,
                healthy_full_vote_result,
                accept_alt_valid,
                accept_alt_out,
                healthy_lane_0_result,
                healthy_lane_1_result,
                healthy_lane_2_result,
                lane_0_result,
                lane_1_result,
                lane_2_result,
                voted_out,
                healthy_decision_type_value,
                faulted_decision_type_value,
                fault_flag_value,
                exact_lane_outlier_value,
                pair_should_accept,
                should_mask,
                masked_case,
                false_accept_case,
                false_reject_case,
                is_high_fault,
                is_low_small_fault,
                is_low_large_fault,
                is_boundary_small_diff,
                is_exact_lane_outlier_case,
                is_double_fault_case,
                seg_dut.boundary_01,
                seg_dut.boundary_02,
                seg_boundary_12,
                seg_dut.any_boundary_agree,
                seg_seg_agree_01,
                seg_seg_agree_02,
                seg_seg_agree_12,
                full_dut.agree_01,
                full_dut.agree_02,
                full_dut.agree_12,
                full_dut.exact_majority_hit,
                full_dut.reference_pair_agrees,
                full_dut.effective_reference_pair_agrees,
                full_dut.effective_any_pair_agrees,
                seg_dut.structural_reference_agrees,
                seg_dut.any_structural_pair_agrees,
                reference_fallback_case,
                accurate_fallback_case,
                median_fallback_case,
                exact_majority_case
            );
        end
    endtask

    task run_case;
        input [1  : 0] config_id;
        input [3  : 0] fault_id;
        input integer  fault_param;
        input [3  : 0] fault_lane_mask;
        input [31 : 0] expected_healthy_out;
        input [31 : 0] healthy_lane0;
        input [31 : 0] healthy_lane1;
        input [31 : 0] healthy_lane2;
        input [31 : 0] faulted_lane0;
        input [31 : 0] faulted_lane1;
        input [31 : 0] faulted_lane2;
        input          pair_should_accept;
        input          should_mask;
        input          accept_alt_valid;
        input [31 : 0] accept_alt_out;
        input          is_high_fault;
        input          is_low_small_fault;
        input          is_low_large_fault;
        input          is_boundary_small_diff;
        input          is_exact_lane_outlier_case;
        input          is_double_fault_case;
        begin
            case_id = case_id + 1;

            apply_config(config_id);
            lane_0_result = healthy_lane0;
            lane_1_result = healthy_lane1;
            lane_2_result = healthy_lane2;
            #1;
            capture_healthy_outputs();

            expect_equal32("healthy full voter output mismatch", healthy_full_vote_result, expected_healthy_out);
            expect_equal32("healthy segmented voter output mismatch", healthy_seg_vote_result, expected_healthy_out);

            lane_0_result = faulted_lane0;
            lane_1_result = faulted_lane1;
            lane_2_result = faulted_lane2;
            #1;

            log_detail_row(
                config_id,
                fault_id,
                fault_param,
                fault_lane_mask,
                accept_alt_valid,
                accept_alt_out,
                pair_should_accept,
                should_mask,
                is_high_fault,
                is_low_small_fault,
                is_low_large_fault,
                is_boundary_small_diff,
                is_exact_lane_outlier_case,
                is_double_fault_case,
                1'b0
            );

            log_detail_row(
                config_id,
                fault_id,
                fault_param,
                fault_lane_mask,
                accept_alt_valid,
                accept_alt_out,
                pair_should_accept,
                should_mask,
                is_high_fault,
                is_low_small_fault,
                is_low_large_fault,
                is_boundary_small_diff,
                is_exact_lane_outlier_case,
                is_double_fault_case,
                1'b1
            );
        end
    endtask

    task config_default_healthy_lanes;
        input  [1  : 0] config_id;
        input  [31 : 0] base_value;
        output [31 : 0] lane1_value;
        output [31 : 0] lane2_value;
        begin
            case (config_id)
                CONFIG_EXACT_TMR:
                begin
                    lane1_value = base_value;
                    lane2_value = base_value;
                end
                default:
                begin
                    lane1_value = base_value + 32'd3;
                    lane2_value = base_value + 32'd6;
                end
            endcase
        end
    endtask

    initial
    begin
        case_id = 0;
        lane_0_result = 32'd0;
        lane_1_result = 32'd0;
        lane_2_result = 32'd0;
        lane_0_uses_accurate = 1'b0;
        lane_1_uses_accurate = 1'b0;
        lane_2_uses_accurate = 1'b0;
        reference_select = 2'b00;
        strict_compare_only = 1'b0;
        agreement_threshold = FULL_THRESHOLD;
        low_agreement_threshold = LOW_THRESHOLD;

        $dumpfile("Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_Testbench.vcd");
        $dumpvars(0, Arithmetic_Logic_Unit_ATMR_Voter_Compare_Fault_Testbench);

        $display("FAULT_DETAIL_HEADER,case_id,lane_config,fault_type,fault_param,fault_lane,voter,strict_mode,lane0_accurate,lane1_accurate,lane2_accurate,reference_select,healthy_out,acceptable_alt_valid,acceptable_alt_out,healthy_lane0,healthy_lane1,healthy_lane2,faulty_lane0,faulty_lane1,faulty_lane2,voted_out,healthy_decision_type,faulted_decision_type,fault_flag,exact_lane_outlier,pair_should_accept,should_mask,masked,false_accept,false_reject,is_high_fault,is_low_small_fault,is_low_large_fault,is_boundary_small_diff,is_exact_lane_outlier_case,is_double_fault_case,boundary_01,boundary_02,boundary_12,any_boundary_agree,seg_agree_01,seg_agree_02,seg_agree_12,full_agree_01,full_agree_02,full_agree_12,full_exact_majority_hit,full_reference_pair_agrees,full_effective_reference_pair_agrees,full_effective_any_pair_agrees,seg_structural_reference_agrees,seg_any_structural_pair_agrees,reference_fallback,accurate_fallback,median_fallback,exact_majority");

        // low_small_fault
        for (config_index = 0; config_index < 3; config_index = config_index + 1)
        begin
            config_default_healthy_lanes(config_index[1:0], 32'h0000_0120, healthy_lane1_tmp, healthy_lane2_tmp);
            for (param_index = 0; param_index < 8; param_index = param_index + 1)
            begin
                case (param_index)
                    0: signed_delta_tmp = 1;
                    1: signed_delta_tmp = 2;
                    2: signed_delta_tmp = 4;
                    3: signed_delta_tmp = 8;
                    4: signed_delta_tmp = -1;
                    5: signed_delta_tmp = -2;
                    6: signed_delta_tmp = -4;
                    default: signed_delta_tmp = -8;
                endcase

                if (config_index == CONFIG_EXACT_TMR)
                begin
                    for (lane_index = 0; lane_index < 3; lane_index = lane_index + 1)
                    begin
                        faulty_lane0_tmp = 32'h0000_0120;
                        faulty_lane1_tmp = 32'h0000_0120;
                        faulty_lane2_tmp = 32'h0000_0120;
                        if (lane_index == 0)
                            faulty_lane0_tmp = add_signed_delta(32'h0000_0120, signed_delta_tmp);
                        else if (lane_index == 1)
                            faulty_lane1_tmp = add_signed_delta(32'h0000_0120, signed_delta_tmp);
                        else
                            faulty_lane2_tmp = add_signed_delta(32'h0000_0120, signed_delta_tmp);
                        run_case(
                            CONFIG_EXACT_TMR,
                            FAULT_LOW_SMALL,
                            signed_delta_tmp,
                            (lane_index == 0) ? LANE_MASK_0 : (lane_index == 1) ? LANE_MASK_1 : LANE_MASK_2,
                            32'h0000_0120,
                            32'h0000_0120,
                            32'h0000_0120,
                            32'h0000_0120,
                            faulty_lane0_tmp,
                            faulty_lane1_tmp,
                            faulty_lane2_tmp,
                            1'b1,
                            1'b1,
                            1'b0,
                            32'd0,
                            1'b0,
                            1'b1,
                            1'b0,
                            1'b0,
                            1'b0,
                            1'b0
                        );
                    end
                end
                else
                begin
                    faulty_lane0_tmp = 32'h0000_0120;
                    faulty_lane1_tmp = add_signed_delta(32'h0000_0120, signed_delta_tmp);
                    faulty_lane2_tmp = healthy_lane2_tmp;
                    run_case(
                        config_index[1:0],
                        FAULT_LOW_SMALL,
                        signed_delta_tmp,
                        LANE_MASK_1,
                        32'h0000_0120,
                        32'h0000_0120,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        faulty_lane0_tmp,
                        faulty_lane1_tmp,
                        faulty_lane2_tmp,
                        1'b1,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );

                    faulty_lane0_tmp = 32'h0000_0120;
                    faulty_lane1_tmp = healthy_lane1_tmp;
                    faulty_lane2_tmp = add_signed_delta(32'h0000_0120, signed_delta_tmp);
                    run_case(
                        config_index[1:0],
                        FAULT_LOW_SMALL,
                        signed_delta_tmp,
                        LANE_MASK_2,
                        32'h0000_0120,
                        32'h0000_0120,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        faulty_lane0_tmp,
                        faulty_lane1_tmp,
                        faulty_lane2_tmp,
                        1'b1,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
            end
        end

        // low_large_fault
        for (config_index = 0; config_index < 3; config_index = config_index + 1)
        begin
            config_default_healthy_lanes(config_index[1:0], 32'h0000_0100, healthy_lane1_tmp, healthy_lane2_tmp);
            for (param_index = 0; param_index < 4; param_index = param_index + 1)
            begin
                case (param_index)
                    0: delta_base_tmp = 32'h0000_0120;
                    1: delta_base_tmp = 32'h0000_0140;
                    2: delta_base_tmp = 32'h0000_0180;
                    default: delta_base_tmp = 32'h0000_01FF;
                endcase

                if (config_index == CONFIG_EXACT_TMR)
                begin
                    for (lane_index = 0; lane_index < 3; lane_index = lane_index + 1)
                    begin
                        faulty_lane0_tmp = 32'h0000_0100;
                        faulty_lane1_tmp = 32'h0000_0100;
                        faulty_lane2_tmp = 32'h0000_0100;
                        if (lane_index == 0)
                            faulty_lane0_tmp = delta_base_tmp;
                        else if (lane_index == 1)
                            faulty_lane1_tmp = delta_base_tmp;
                        else
                            faulty_lane2_tmp = delta_base_tmp;
                        run_case(
                            CONFIG_EXACT_TMR,
                            FAULT_LOW_LARGE,
                            param_index,
                            (lane_index == 0) ? LANE_MASK_0 : (lane_index == 1) ? LANE_MASK_1 : LANE_MASK_2,
                            32'h0000_0100,
                            32'h0000_0100,
                            32'h0000_0100,
                            32'h0000_0100,
                            faulty_lane0_tmp,
                            faulty_lane1_tmp,
                            faulty_lane2_tmp,
                            1'b0,
                            1'b1,
                            1'b0,
                            32'd0,
                            1'b0,
                            1'b0,
                            1'b1,
                            1'b0,
                            1'b0,
                            1'b0
                        );
                    end
                end
                else
                begin
                    run_case(
                        config_index[1:0],
                        FAULT_LOW_LARGE,
                        param_index,
                        LANE_MASK_1,
                        32'h0000_0100,
                        32'h0000_0100,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0100,
                        delta_base_tmp,
                        healthy_lane2_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b0,
                        1'b0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                    run_case(
                        config_index[1:0],
                        FAULT_LOW_LARGE,
                        param_index,
                        LANE_MASK_2,
                        32'h0000_0100,
                        32'h0000_0100,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0100,
                        healthy_lane1_tmp,
                        delta_base_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b0,
                        1'b0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
            end
        end

        // high_bit_fault
        for (config_index = 0; config_index < 3; config_index = config_index + 1)
        begin
            config_default_healthy_lanes(config_index[1:0], 32'h0000_0123, healthy_lane1_tmp, healthy_lane2_tmp);
            for (bit_index = 0; bit_index < 5; bit_index = bit_index + 1)
            begin
                case (bit_index)
                    0: delta_base_tmp = 32'h0000_0100;
                    1: delta_base_tmp = 32'h0000_1000;
                    2: delta_base_tmp = 32'h0001_0000;
                    3: delta_base_tmp = 32'h0100_0000;
                    default: delta_base_tmp = 32'h8000_0000;
                endcase

                if (config_index == CONFIG_EXACT_TMR)
                begin
                    for (lane_index = 0; lane_index < 3; lane_index = lane_index + 1)
                    begin
                        faulty_lane0_tmp = 32'h0000_0123;
                        faulty_lane1_tmp = 32'h0000_0123;
                        faulty_lane2_tmp = 32'h0000_0123;
                        if (lane_index == 0)
                            faulty_lane0_tmp = 32'h0000_0123 ^ delta_base_tmp;
                        else if (lane_index == 1)
                            faulty_lane1_tmp = 32'h0000_0123 ^ delta_base_tmp;
                        else
                            faulty_lane2_tmp = 32'h0000_0123 ^ delta_base_tmp;
                        run_case(
                            CONFIG_EXACT_TMR,
                            FAULT_HIGH_BIT,
                            bit_index,
                            (lane_index == 0) ? LANE_MASK_0 : (lane_index == 1) ? LANE_MASK_1 : LANE_MASK_2,
                            32'h0000_0123,
                            32'h0000_0123,
                            32'h0000_0123,
                            32'h0000_0123,
                            faulty_lane0_tmp,
                            faulty_lane1_tmp,
                            faulty_lane2_tmp,
                            1'b0,
                            1'b1,
                            1'b0,
                            32'd0,
                            1'b1,
                            1'b0,
                            1'b0,
                            1'b0,
                            1'b0,
                            1'b0
                        );
                    end
                end
                else
                begin
                    run_case(
                        config_index[1:0],
                        FAULT_HIGH_BIT,
                        bit_index,
                        LANE_MASK_1,
                        32'h0000_0123,
                        32'h0000_0123,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0123,
                        healthy_lane1_tmp ^ delta_base_tmp,
                        healthy_lane2_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                    run_case(
                        config_index[1:0],
                        FAULT_HIGH_BIT,
                        bit_index,
                        LANE_MASK_2,
                        32'h0000_0123,
                        32'h0000_0123,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0123,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp ^ delta_base_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
            end
        end

        // low_same_high_diff
        for (config_index = 0; config_index < 3; config_index = config_index + 1)
        begin
            config_default_healthy_lanes(config_index[1:0], 32'h0000_0103, healthy_lane1_tmp, healthy_lane2_tmp);
            for (param_index = 0; param_index < 2; param_index = param_index + 1)
            begin
                delta_base_tmp = (param_index == 0) ? 32'h0000_0203 : 32'h0000_1103;
                if (config_index == CONFIG_EXACT_TMR)
                begin
                    run_case(
                        CONFIG_EXACT_TMR,
                        FAULT_LOW_SAME_HIGH_DIFF,
                        param_index,
                        LANE_MASK_1,
                        32'h0000_0103,
                        32'h0000_0103,
                        32'h0000_0103,
                        32'h0000_0103,
                        32'h0000_0103,
                        delta_base_tmp,
                        32'h0000_0103,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
                else
                begin
                    run_case(
                        config_index[1:0],
                        FAULT_LOW_SAME_HIGH_DIFF,
                        param_index,
                        LANE_MASK_1,
                        32'h0000_0103,
                        32'h0000_0103,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0103,
                        delta_base_tmp,
                        healthy_lane2_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                    run_case(
                        config_index[1:0],
                        FAULT_LOW_SAME_HIGH_DIFF,
                        param_index,
                        LANE_MASK_2,
                        32'h0000_0103,
                        32'h0000_0103,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0103,
                        healthy_lane1_tmp,
                        delta_base_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
            end
        end

        // high_same_low_large
        for (config_index = 0; config_index < 3; config_index = config_index + 1)
        begin
            config_default_healthy_lanes(config_index[1:0], 32'h0000_0100, healthy_lane1_tmp, healthy_lane2_tmp);
            for (param_index = 0; param_index < 2; param_index = param_index + 1)
            begin
                delta_base_tmp = (param_index == 0) ? 32'h0000_0180 : 32'h0000_01FF;
                if (config_index == CONFIG_EXACT_TMR)
                begin
                    run_case(
                        CONFIG_EXACT_TMR,
                        FAULT_HIGH_SAME_LOW_LARGE,
                        param_index,
                        LANE_MASK_2,
                        32'h0000_0100,
                        32'h0000_0100,
                        32'h0000_0100,
                        32'h0000_0100,
                        32'h0000_0100,
                        32'h0000_0100,
                        delta_base_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b0,
                        1'b0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
                else
                begin
                    run_case(
                        config_index[1:0],
                        FAULT_HIGH_SAME_LOW_LARGE,
                        param_index,
                        LANE_MASK_2,
                        32'h0000_0100,
                        32'h0000_0100,
                        healthy_lane1_tmp,
                        healthy_lane2_tmp,
                        32'h0000_0100,
                        healthy_lane1_tmp,
                        delta_base_tmp,
                        1'b0,
                        1'b1,
                        1'b0,
                        32'd0,
                        1'b0,
                        1'b0,
                        1'b1,
                        1'b0,
                        1'b0,
                        1'b0
                    );
                end
            end
        end

        // boundary_small_diff
        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_BOUNDARY_SMALL_DIFF,
            0,
            LANE_MASK_2,
            32'h0000_0100,
            32'h0000_0100,
            32'h0000_0103,
            32'h0000_0106,
            32'h0000_0100,
            32'h0000_0103,
            32'h0000_00FF,
            1'b1,
            1'b1,
            1'b0,
            32'd0,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0,
            1'b0
        );

        alt_accept_out_tmp = median3_signed_ref(32'h0000_1000, 32'h0000_01FE, 32'h0000_0203);
        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_BOUNDARY_SMALL_DIFF,
            1,
            LANE_MASK_0,
            32'h0000_0200,
            32'h0000_0200,
            32'h0000_0203,
            32'h0000_0206,
            32'h0000_1000,
            32'h0000_01FE,
            32'h0000_0203,
            1'b1,
            1'b1,
            1'b1,
            alt_accept_out_tmp,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0,
            1'b0
        );

        run_case(
            CONFIG_F_ATMR,
            FAULT_BOUNDARY_SMALL_DIFF,
            2,
            LANE_MASK_2,
            32'h0000_0200,
            32'h0000_0200,
            32'h0000_0203,
            32'h0000_0206,
            32'h0000_0200,
            32'h0000_0203,
            32'h0000_01FF,
            1'b1,
            1'b1,
            1'b0,
            32'd0,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0,
            1'b0
        );

        alt_accept_out_tmp = median3_signed_ref(32'h0000_1000, 32'h0000_01FE, 32'h0000_0203);
        run_case(
            CONFIG_F_ATMR,
            FAULT_BOUNDARY_SMALL_DIFF,
            3,
            LANE_MASK_0,
            32'h0000_0200,
            32'h0000_0200,
            32'h0000_0203,
            32'h0000_0206,
            32'h0000_1000,
            32'h0000_01FE,
            32'h0000_0203,
            1'b1,
            1'b1,
            1'b1,
            alt_accept_out_tmp,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0,
            1'b0
        );

        // exact_lane_high_outlier
        alt_accept_out_tmp = median3_signed_ref(32'h0000_1000, 32'h0000_0205, 32'h0000_0209);
        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_EXACT_LANE_HIGH_OUTLIER,
            0,
            LANE_MASK_0,
            32'h0000_0208,
            32'h0000_0208,
            32'h0000_0205,
            32'h0000_0209,
            32'h0000_1000,
            32'h0000_0205,
            32'h0000_0209,
            1'b1,
            1'b1,
            1'b1,
            alt_accept_out_tmp,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0
        );

        alt_accept_out_tmp = median3_signed_ref(32'h0000_4000, 32'h0000_01FE, 32'h0000_0203);
        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_EXACT_LANE_HIGH_OUTLIER,
            1,
            LANE_MASK_0,
            32'h0000_0200,
            32'h0000_0200,
            32'h0000_01FE,
            32'h0000_0203,
            32'h0000_4000,
            32'h0000_01FE,
            32'h0000_0203,
            1'b1,
            1'b1,
            1'b1,
            alt_accept_out_tmp,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0
        );

        // exact_lane_low_outlier
        alt_accept_out_tmp = median3_signed_ref(32'h0000_0010, 32'h0000_0205, 32'h0000_0209);
        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_EXACT_LANE_LOW_OUTLIER,
            0,
            LANE_MASK_0,
            32'h0000_0208,
            32'h0000_0208,
            32'h0000_0205,
            32'h0000_0209,
            32'h0000_0010,
            32'h0000_0205,
            32'h0000_0209,
            1'b1,
            1'b1,
            1'b1,
            alt_accept_out_tmp,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0
        );

        alt_accept_out_tmp = median3_signed_ref(32'h0000_0008, 32'h0000_01FE, 32'h0000_0203);
        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_EXACT_LANE_LOW_OUTLIER,
            1,
            LANE_MASK_0,
            32'h0000_0200,
            32'h0000_0200,
            32'h0000_01FE,
            32'h0000_0203,
            32'h0000_0008,
            32'h0000_01FE,
            32'h0000_0203,
            1'b1,
            1'b1,
            1'b1,
            alt_accept_out_tmp,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1,
            1'b0
        );

        // double_lane_same_fault
        run_case(
            CONFIG_EXACT_TMR,
            FAULT_DOUBLE_LANE_SAME_FAULT,
            0,
            LANE_MASK_1_2,
            32'h0000_0300,
            32'h0000_0300,
            32'h0000_0300,
            32'h0000_0300,
            32'h0000_0300,
            32'hDEAD_BEEF,
            32'hDEAD_BEEF,
            1'b0,
            1'b0,
            1'b0,
            32'd0,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1
        );

        run_case(
            CONFIG_HYBRID_ATMR,
            FAULT_DOUBLE_LANE_SAME_FAULT,
            1,
            LANE_MASK_1_2,
            32'h0000_0208,
            32'h0000_0208,
            32'h0000_020B,
            32'h0000_020D,
            32'h0000_0208,
            32'h0000_0BAD,
            32'h0000_0BAD,
            1'b0,
            1'b0,
            1'b0,
            32'd0,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1
        );

        run_case(
            CONFIG_F_ATMR,
            FAULT_DOUBLE_LANE_SAME_FAULT,
            2,
            LANE_MASK_1_2,
            32'h0000_0200,
            32'h0000_0200,
            32'h0000_0203,
            32'h0000_0206,
            32'h0000_0200,
            32'h0000_0BAD,
            32'h0000_0BAD,
            1'b0,
            1'b0,
            1'b0,
            32'd0,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b0,
            1'b1
        );

        $display("VOTER_FAULT_COMPARE_TEST_PASSED,total_cases=%0d", case_id);
        $finish_and_return(0);
    end

endmodule
