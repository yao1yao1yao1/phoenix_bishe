module seta_adder_optimized
#(
    parameter WIDTH = 32,
    parameter APPROX_WIDTH = 4,
    parameter TRIGGER_BIT = 0,
    parameter FILL_MODE = 0,
    parameter XOR_WIDTH = 0,
    parameter integer COMPENSATION = 0
)
(
    input   wire [WIDTH - 1 : 0]    a,
    input   wire [WIDTH - 1 : 0]    b,

    output  wire [WIDTH - 1 : 0]    sum
);

    localparam integer FILL_MODE_ORIGINAL = 0;
    localparam integer FILL_MODE_KEEP_OR  = 1;
    localparam integer FILL_MODE_FILL0    = 2;
    localparam integer FILL_MODE_HALF     = 3;

    wire [APPROX_WIDTH - 1 : 0] pair_detect;
    wire                        trigger_pair_detect;
    wire [WIDTH - 1 : 0]        sum_precomp;
    wire signed [WIDTH : 0]     sum_precomp_ext;
    wire signed [WIDTH : 0]     compensated_sum_ext;

    function compute_low_bit;
        input bit_a;
        input bit_b;
        input trigger_detect;
        input integer bit_index;
        reg base_bit;
        begin
            base_bit = (bit_index < XOR_WIDTH) ? (bit_a ^ bit_b) : (bit_a | bit_b);

            if (trigger_detect && (bit_index < TRIGGER_BIT))
            begin
                case (FILL_MODE)
                    FILL_MODE_ORIGINAL:
                        compute_low_bit = 1'b1;
                    FILL_MODE_KEEP_OR:
                        compute_low_bit = base_bit;
                    FILL_MODE_FILL0:
                        compute_low_bit = 1'b0;
                    FILL_MODE_HALF:
                        compute_low_bit = (bit_index == (TRIGGER_BIT - 1));
                    default:
                        compute_low_bit = base_bit;
                endcase
            end
            else
            begin
                compute_low_bit = base_bit;
            end
        end
    endfunction

    initial
    begin
        if (TRIGGER_BIT >= APPROX_WIDTH)
        begin
            $display("ERROR: seta_adder_optimized TRIGGER_BIT (%0d) must be smaller than APPROX_WIDTH (%0d).",
                     TRIGGER_BIT,
                     APPROX_WIDTH);
            $finish;
        end
        if (XOR_WIDTH > APPROX_WIDTH)
        begin
            $display("ERROR: seta_adder_optimized XOR_WIDTH (%0d) must not exceed APPROX_WIDTH (%0d).",
                     XOR_WIDTH,
                     APPROX_WIDTH);
            $finish;
        end
    end

    assign pair_detect = a[APPROX_WIDTH - 1 : 0] & b[APPROX_WIDTH - 1 : 0];
    assign trigger_pair_detect = pair_detect[TRIGGER_BIT];

    genvar opt_bit_index;
    generate
        for (opt_bit_index = 0; opt_bit_index < APPROX_WIDTH; opt_bit_index = opt_bit_index + 1)
        begin : seta_optimized_approximate_part_generate_block
            assign sum_precomp[opt_bit_index] =
                compute_low_bit(a[opt_bit_index],
                                b[opt_bit_index],
                                trigger_pair_detect,
                                opt_bit_index);
        end

        if (WIDTH > APPROX_WIDTH)
        begin : seta_optimized_exact_part_generate_block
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
