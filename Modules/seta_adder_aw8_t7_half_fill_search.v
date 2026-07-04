module seta_adder_aw8_t7_half_fill_search (
    input  wire [31:0] a,
    input  wire [31:0] b,
    input  wire        cin,
    output wire [31:0] sum,
    output wire        cout
);

    // Search-report-aligned fixed implementation point:
    // - WIDTH        = 32
    // - APPROX_WIDTH = 8
    // - TRIGGER_BIT  = 7
    // - low_mode     = all_or
    // - fill_mode    = half_fill_search / Z6
    //
    // This module intentionally differs from seta_adder_aw8_t7_half_fill:
    // once trigger=1, bit[5:0] are cleared to zero so the low result becomes
    // {approx_base[7], 1'b1, 6'b000000}. The cin input only contributes to the
    // upper-region boundary carry estimate and does not propagate through the
    // low approximate region.

    wire [7:0]  approx_base;
    wire        trigger;
    wire [7:0]  low_sum;
    wire        high_cin;
    wire [24:0] high_sum;

    assign approx_base = a[7:0] | b[7:0];
    assign trigger = a[7] & b[7];

    assign low_sum = trigger ? {approx_base[7], 1'b1, 6'b000000} : approx_base;

    assign high_cin = trigger | cin;
    assign high_sum = {1'b0, a[31:8]} + {1'b0, b[31:8]} + {24'd0, high_cin};

    assign sum = {high_sum[23:0], low_sum};
    assign cout = high_sum[24];

endmodule
