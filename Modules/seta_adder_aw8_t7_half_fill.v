module seta_adder_aw8_t7_half_fill (
    input  wire [31:0] a,
    input  wire [31:0] b,
    input  wire        cin,
    output wire [31:0] sum,
    output wire        cout
);

    // Fixed paper-facing implementation point:
    // - WIDTH        = 32
    // - APPROX_WIDTH = 8
    // - TRIGGER_BIT  = 7
    // - low_mode     = all_or
    // - fill_mode    = half_fill
    //
    // The lower 8-bit approximate region does not propagate cin exactly.
    // Instead, cin is folded into the high-part boundary estimate together
    // with the trigger signal. This keeps the low region carry-free while
    // still letting ADD-with-carry / SUB-like operand preparation influence
    // the upper precise region.

    wire [7:0] approx_base;
    wire       trigger;
    wire [7:0] low_sum;
    wire       high_cin;
    wire [24:0] high_sum;

    assign approx_base = a[7:0] | b[7:0];
    assign trigger = a[7] & b[7];

    // Half-fill only forces bit[6] high after a trigger hit.
    assign low_sum = {approx_base[7], (approx_base[6] | trigger), approx_base[5:0]};

    assign high_cin = trigger | cin;
    assign high_sum = {1'b0, a[31:8]} + {1'b0, b[31:8]} + {24'd0, high_cin};

    assign sum = {high_sum[23:0], low_sum};
    assign cout = high_sum[24];

endmodule
