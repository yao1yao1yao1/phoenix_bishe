`include "Multiplier_Unit.v"

module original_mul_power_top
(
    input wire clk,
    input wire enable,
    input wire [6 : 0] Er,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output wire [63 : 0] Result,
    output wire Busy
);
    Approximate_Accuracy_Controllable_Multiplier dut
    (
        .clk(clk),
        .enable(enable),
        .Er(Er),
        .Operand_1(Operand_1),
        .Operand_2(Operand_2),
        .Result(Result),
        .Busy(Busy)
    );
endmodule

module lpq_sha_mul_power_top
(
    input wire clk,
    input wire enable,
    input wire [6 : 0] Er,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output wire [63 : 0] Result,
    output wire Busy
);
    lpq_sha_mul dut
    (
        .clk(clk),
        .enable(enable),
        .Operand_1(Operand_1),
        .Operand_2(Operand_2),
        .Result(Result),
        .Busy(Busy)
    );
endmodule

module phx_sap_gc_mul_power_top
(
    input wire clk,
    input wire enable,
    input wire [6 : 0] Er,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output wire [63 : 0] Result,
    output wire Busy
);
    phx_sap_gc_mul #(.WIDTH(32), .DEFAULT_G(8), .DEFAULT_A(24)) dut
    (
        .clk(clk),
        .enable(enable),
        .G_Control(5'd8),
        .A_Control(5'd24),
        .Round_Enable(1'b0),
        .Operand_1(Operand_1),
        .Operand_2(Operand_2),
        .Result(Result),
        .Busy(Busy)
    );
endmodule

module pl_opact_sa64_balanced_power_top
(
    input wire clk,
    input wire enable,
    input wire [6 : 0] Er,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output wire [63 : 0] Result,
    output wire Busy
);
    pl_opact_sa64 dut
    (
        .clk(clk),
        .enable(enable),
        .Low32_Mode(1'b1),
        .Profile(2'b10),
        .Approx_Width(5'd0),
        .Guard_Width(5'd0),
        .Compensation_Mode(2'b00),
        .Operand_1(Operand_1),
        .Operand_2(Operand_2),
        .Result(Result),
        .Busy(Busy)
    );
endmodule
