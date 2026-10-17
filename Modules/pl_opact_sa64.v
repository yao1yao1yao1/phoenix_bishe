// PL-OPACT-SA64 V0.1
// Precision-Level OPACT-based Semantic-Aware 64-bit Approximate Multiplier

module pl_opact_compressor42_exact
(
    input wire A,
    input wire B,
    input wire C,
    input wire D,
    output wire [2 : 0] Count
);
    assign Count = {2'b00, A} + {2'b00, B} + {2'b00, C} + {2'b00, D};
endmodule

module pl_opact_compressor42_approx
(
    input wire A,
    input wire B,
    input wire C,
    input wire D,
    output wire [2 : 0] Count
);
    wire sum_like;
    wire carry_like;

    assign sum_like = (A ^ B) | (C ^ D) | ((A & B) & (C & D));
    assign carry_like = (A & B) | (C & D);
    assign Count = {1'b0, carry_like, sum_like};
endmodule

module pl_opact_compensation
(
    input wire [1 : 0] Profile,
    input wire [1 : 0] Compensation_Mode,
    output reg [63 : 0] Compensation
);
    localparam [1 : 0] PROFILE_EXACT      = 2'b00;
    localparam [1 : 0] PROFILE_SAFE       = 2'b01;
    localparam [1 : 0] PROFILE_BALANCED   = 2'b10;
    localparam [1 : 0] PROFILE_AGGRESSIVE = 2'b11;

    localparam [1 : 0] COMP_NONE  = 2'b00;
    localparam [1 : 0] COMP_FIXED = 2'b01;

    always @(*)
    begin
        Compensation = 64'b0;
        if (Compensation_Mode == COMP_FIXED)
        begin
            case (Profile)
                PROFILE_SAFE:       Compensation = 64'd2;
                PROFILE_BALANCED:   Compensation = 64'd32;
                PROFILE_AGGRESSIVE: Compensation = 64'd512;
                default:            Compensation = 64'b0;
            endcase
        end
    end
endmodule

module pl_opact_sa64
#(
    parameter WIDTH = 32,
    parameter ENABLE_SEMANTIC_PRUNING = 1,
    parameter ENABLE_APPROX_COMPRESSOR = 1,
    parameter ENABLE_COMPENSATION = 1,
    parameter ENABLE_CARRY_GUARD = 1
)
(
    input wire clk,
    input wire enable,
    input wire Low32_Mode,
    input wire [1 : 0] Profile,
    input wire [4 : 0] Approx_Width,
    input wire [4 : 0] Guard_Width,
    input wire [1 : 0] Compensation_Mode,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output reg [63 : 0] Result,
    output reg Busy
);
    localparam [1 : 0] PROFILE_EXACT      = 2'b00;
    localparam [1 : 0] PROFILE_SAFE       = 2'b01;
    localparam [1 : 0] PROFILE_BALANCED   = 2'b10;
    localparam [1 : 0] PROFILE_AGGRESSIVE = 2'b11;

    localparam [1 : 0] COMP_NONE = 2'b00;

    integer column_index;
    reg [6 : 0] visible_columns;
    reg [6 : 0] truncate_limit;
    reg [6 : 0] approx_stop;
    reg [6 : 0] exact_start;
    reg [7 : 0] carry_to_column;
    reg [7 : 0] column_count;
    reg [7 : 0] column_total;
    reg [63 : 0] raw_product;
    reg [63 : 0] compensated_product;

    wire [63 : 0] compensation_value;
    wire [1 : 0] active_compensation_mode = (ENABLE_COMPENSATION) ? Compensation_Mode : COMP_NONE;

    pl_opact_compensation compensation
    (
        .Profile(Profile),
        .Compensation_Mode(active_compensation_mode),
        .Compensation(compensation_value)
    );

    function [6 : 0] default_truncate_limit;
        input [1 : 0] profile;
        begin
            case (profile)
                PROFILE_SAFE:       default_truncate_limit = 7'd2;
                PROFILE_BALANCED:   default_truncate_limit = 7'd6;
                PROFILE_AGGRESSIVE: default_truncate_limit = 7'd10;
                default:            default_truncate_limit = 7'd0;
            endcase
        end
    endfunction

    function [6 : 0] default_approx_stop;
        input [1 : 0] profile;
        input low32_mode;
        begin
            case (profile)
                PROFILE_SAFE:       default_approx_stop = (low32_mode) ? 7'd12 : 7'd18;
                PROFILE_BALANCED:   default_approx_stop = (low32_mode) ? 7'd24 : 7'd32;
                PROFILE_AGGRESSIVE: default_approx_stop = (low32_mode) ? 7'd28 : 7'd44;
                default:            default_approx_stop = 7'd0;
            endcase
        end
    endfunction

    function [6 : 0] default_guard_width;
        input [1 : 0] profile;
        input low32_mode;
        begin
            case (profile)
                PROFILE_SAFE:       default_guard_width = (low32_mode) ? 7'd16 : 7'd20;
                PROFILE_BALANCED:   default_guard_width = (low32_mode) ? 7'd8  : 7'd16;
                PROFILE_AGGRESSIVE: default_guard_width = (low32_mode) ? 7'd4  : 7'd12;
                default:            default_guard_width = 7'd0;
            endcase
        end
    endfunction

    function [7 : 0] exact_column_count;
        input [6 : 0] column;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        integer bit_index;
        begin
            exact_column_count = 8'd0;
            for (bit_index = 0; bit_index < 32; bit_index = bit_index + 1)
            begin
                if ((column >= bit_index[6 : 0]) && ((column - bit_index[6 : 0]) < 7'd32))
                    exact_column_count = exact_column_count + {7'b0000000, (lhs[bit_index] & rhs[column - bit_index[6 : 0]])};
            end
        end
    endfunction

    function [7 : 0] approx_column_count;
        input [6 : 0] column;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        integer bit_index;
        integer group_fill;
        reg [3 : 0] group_bits;
        reg group_sum;
        reg group_carry;
        begin
            approx_column_count = 8'd0;
            group_bits = 4'b0000;
            group_fill = 0;

            for (bit_index = 0; bit_index < 32; bit_index = bit_index + 1)
            begin
                if ((column >= bit_index[6 : 0]) && ((column - bit_index[6 : 0]) < 7'd32))
                begin
                    group_bits[group_fill] = lhs[bit_index] & rhs[column - bit_index[6 : 0]];
                    group_fill = group_fill + 1;

                    if (group_fill == 4)
                    begin
                        group_sum = (group_bits[0] ^ group_bits[1]) |
                                    (group_bits[2] ^ group_bits[3]) |
                                    ((group_bits[0] & group_bits[1]) & (group_bits[2] & group_bits[3]));
                        group_carry = (group_bits[0] & group_bits[1]) |
                                      (group_bits[2] & group_bits[3]);
                        approx_column_count = approx_column_count + {6'b000000, group_carry, group_sum};
                        group_bits = 4'b0000;
                        group_fill = 0;
                    end
                end
            end

            if (group_fill > 0)
                approx_column_count = approx_column_count + {7'b0000000, group_bits[0]};
            if (group_fill > 1)
                approx_column_count = approx_column_count + {7'b0000000, group_bits[1]};
            if (group_fill > 2)
                approx_column_count = approx_column_count + {7'b0000000, group_bits[2]};
        end
    endfunction

    always @(*)
    begin
        visible_columns = (Low32_Mode && ENABLE_SEMANTIC_PRUNING) ? 7'd32 : 7'd64;

        truncate_limit = default_truncate_limit(Profile);
        approx_stop = (Approx_Width == 5'd0) ? default_approx_stop(Profile, Low32_Mode) : {2'b00, Approx_Width};
        exact_start = visible_columns - ((Guard_Width == 5'd0) ? default_guard_width(Profile, Low32_Mode) : {2'b00, Guard_Width});

        if (Profile == PROFILE_EXACT)
        begin
            truncate_limit = 7'd0;
            approx_stop = 7'd0;
            exact_start = 7'd0;
        end
        else
        begin
            if (!ENABLE_APPROX_COMPRESSOR)
                approx_stop = 6'd0;
            if (!ENABLE_CARRY_GUARD)
                exact_start = visible_columns;
            if (truncate_limit > visible_columns)
                truncate_limit = visible_columns;
            if (approx_stop > visible_columns)
                approx_stop = visible_columns;
            if (exact_start > visible_columns)
                exact_start = visible_columns;
            if (approx_stop > exact_start)
                approx_stop = exact_start;
        end

        raw_product = 64'b0;
        carry_to_column = 8'b0;

        for (column_index = 0; column_index < 64; column_index = column_index + 1)
        begin
            if (column_index < visible_columns)
            begin
                if ((Profile != PROFILE_EXACT) && (column_index < truncate_limit))
                    column_count = 8'b0;
                else if ((Profile != PROFILE_EXACT) && ENABLE_APPROX_COMPRESSOR && (column_index < approx_stop) && (column_index < exact_start))
                    column_count = approx_column_count(column_index[6 : 0], Operand_1, Operand_2);
                else
                    column_count = exact_column_count(column_index[6 : 0], Operand_1, Operand_2);

                column_total = carry_to_column + column_count;
                raw_product[column_index] = column_total[0];
                carry_to_column = column_total >> 1;
            end
        end

        if ((Profile != PROFILE_EXACT) && ENABLE_COMPENSATION)
            compensated_product = raw_product + compensation_value;
        else
            compensated_product = raw_product;

        if (enable)
        begin
            Result = (Low32_Mode && ENABLE_SEMANTIC_PRUNING) ? {32'b0, compensated_product[31 : 0]} : compensated_product;
            Busy = 1'b0;
        end
        else
        begin
            Result = 64'b0;
            Busy = 1'b0;
        end
    end
endmodule
