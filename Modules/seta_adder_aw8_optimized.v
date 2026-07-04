module seta_adder_aw8_optimized
#(
    parameter WIDTH = 32,
    parameter APPROX_WIDTH = 8,
    parameter TRIGGER_BIT = 7,
    parameter FILL_MODE = 3,
    parameter LOW_MODE = 0,
    parameter XOR_WIDTH = 0,
    parameter integer COMPENSATION = 0
)
(
    input   wire [WIDTH - 1 : 0]    a,
    input   wire [WIDTH - 1 : 0]    b,

    output  wire [WIDTH - 1 : 0]    sum
);

    localparam integer FILL_MODE_FILL1       = 0;
    localparam integer FILL_MODE_KEEP_BASE   = 1;
    localparam integer FILL_MODE_FILL0       = 2;
    localparam integer FILL_MODE_HALF_FILL   = 3;
    localparam integer FILL_MODE_MSB_ONLY    = 4;
    localparam integer FILL_MODE_ALT_0101    = 5;
    localparam integer FILL_MODE_ALT_1010    = 6;

    localparam integer LOW_MODE_ALL_OR           = 0;
    localparam integer LOW_MODE_ALL_XOR          = 1;
    localparam integer LOW_MODE_XOR_OR_HYBRID    = 2;
    localparam integer LOW_MODE_OR_XOR_HYBRID    = 3;

    wire [APPROX_WIDTH - 1 : 0] pair_detect;
    wire                        trigger_pair_detect;
    wire [WIDTH - 1 : 0]        sum_precomp;
    wire signed [WIDTH : 0]     sum_precomp_ext;
    wire signed [WIDTH : 0]     compensated_sum_ext;

    function compute_base_bit;
        input bit_a;
        input bit_b;
        input integer bit_index;
        begin
            case (LOW_MODE)
                LOW_MODE_ALL_OR:
                    compute_base_bit = bit_a | bit_b;
                LOW_MODE_ALL_XOR:
                    compute_base_bit = bit_a ^ bit_b;
                LOW_MODE_XOR_OR_HYBRID:
                    compute_base_bit = (bit_index < XOR_WIDTH) ? (bit_a ^ bit_b) : (bit_a | bit_b);
                LOW_MODE_OR_XOR_HYBRID:
                    compute_base_bit = (bit_index < XOR_WIDTH) ? (bit_a | bit_b) : (bit_a ^ bit_b);
                default:
                    compute_base_bit = bit_a | bit_b;
            endcase
        end
    endfunction

    function compute_low_bit;
        input bit_a;
        input bit_b;
        input trigger_detect;
        input integer bit_index;
        reg base_bit;
        begin
            base_bit = compute_base_bit(bit_a, bit_b, bit_index);

            if (!trigger_detect)
            begin
                compute_low_bit = base_bit;
            end
            else
            begin
                case (FILL_MODE)
                    FILL_MODE_FILL1:
                        compute_low_bit = (bit_index < TRIGGER_BIT) ? 1'b1 : base_bit;
                    FILL_MODE_KEEP_BASE:
                        compute_low_bit = base_bit;
                    FILL_MODE_FILL0:
                        compute_low_bit = (bit_index < TRIGGER_BIT) ? 1'b0 : base_bit;
                    FILL_MODE_HALF_FILL:
                        compute_low_bit = (bit_index < TRIGGER_BIT) ? (bit_index == (TRIGGER_BIT - 1)) : base_bit;
                    FILL_MODE_MSB_ONLY:
                        compute_low_bit = (bit_index == (APPROX_WIDTH - 1));
                    FILL_MODE_ALT_0101:
                        compute_low_bit = bit_index[0];
                    FILL_MODE_ALT_1010:
                        compute_low_bit = ~bit_index[0];
                    default:
                        compute_low_bit = base_bit;
                endcase
            end
        end
    endfunction

    initial
    begin
        if (APPROX_WIDTH < 8)
        begin
            $display("ERROR: seta_adder_aw8_optimized APPROX_WIDTH (%0d) must be >= 8.", APPROX_WIDTH);
            $finish;
        end
        if (TRIGGER_BIT >= APPROX_WIDTH)
        begin
            $display("ERROR: seta_adder_aw8_optimized TRIGGER_BIT (%0d) must be smaller than APPROX_WIDTH (%0d).",
                     TRIGGER_BIT,
                     APPROX_WIDTH);
            $finish;
        end
        if ((LOW_MODE == LOW_MODE_XOR_OR_HYBRID || LOW_MODE == LOW_MODE_OR_XOR_HYBRID) &&
            ((XOR_WIDTH <= 0) || (XOR_WIDTH >= APPROX_WIDTH)))
        begin
            $display("ERROR: seta_adder_aw8_optimized XOR_WIDTH (%0d) must satisfy 1 <= XOR_WIDTH < APPROX_WIDTH (%0d) for hybrid low modes.",
                     XOR_WIDTH,
                     APPROX_WIDTH);
            $finish;
        end
    end

    assign pair_detect = a[APPROX_WIDTH - 1 : 0] & b[APPROX_WIDTH - 1 : 0];
    assign trigger_pair_detect = pair_detect[TRIGGER_BIT];

    genvar bit_index;
    generate
        for (bit_index = 0; bit_index < APPROX_WIDTH; bit_index = bit_index + 1)
        begin : seta_aw8_optimized_approx_block
            assign sum_precomp[bit_index] =
                compute_low_bit(a[bit_index],
                                b[bit_index],
                                trigger_pair_detect,
                                bit_index);
        end

        if (WIDTH > APPROX_WIDTH)
        begin : seta_aw8_optimized_exact_block
            assign sum_precomp[WIDTH - 1 : APPROX_WIDTH] =
                a[WIDTH - 1 : APPROX_WIDTH] +
                b[WIDTH - 1 : APPROX_WIDTH] +
                trigger_pair_detect;
        end
    endgenerate

    assign sum_precomp_ext = {sum_precomp[WIDTH - 1], sum_precomp};
    assign compensated_sum_ext = sum_precomp_ext + COMPENSATION;
    assign sum = compensated_sum_ext[WIDTH - 1 : 0];
endmodule
