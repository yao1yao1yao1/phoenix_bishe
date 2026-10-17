//  The phoeniX RISC-V Processor
//  A Reconfigurable Embedded Platform for Approximate Computing and Fault-Tolerant Applications

//  Description: Multiplier Unit Module
//  Copyright 2024 Iran University of Science and Technology. <phoenix.digital.electronics@gmail.com>

//  Permission to use, copy, modify, and/or distribute this software for any
//  purpose with or without fee is hereby granted, provided that the above
//  copyright notice and this permission notice appear in all copies.

/*
    phoeniX RV32IMX Multiplier: Designer Guidelines
    ==========================================================================================================================
    DESIGNER NOTICE:
    - Kindly adhere to the established guidelines and naming conventions outlined in the project documentation. 
    - Following these standards will ensure smooth integration of your custom-made modules into this codebase.
    - Thank you for your cooperation.
    ==========================================================================================================================
    Multiplier Approximation CSR:
    - MUL CSR is addressed as 0x801 in control status registers.
    - Multiplier circuit is used for 4 M-Extension instructions: MUL/MULH/MULHSU/MULHU
    - Internal signals are all generated according to phoeniX core "Self Control Logic" of the modules so designer won't 
      need to change anything inside this module (excepts parts which are considered for designers to instatiate their own 
      custom made designs).
    - Instantiate your modules (Approximate or Accurate) between the comments in the code.
    - How to work with the speical purpose CSR:
        CSR [0]       : APPROXIMATE = 1 | ACCURATE = 0
        CSR [2   : 1] : CIRCUIT_SELECT (Defined for switching between 4 accuarate or approximate circuits)
        CSR [7   : 3] : TRUNCATION_CONTROL
        CSR [11  : 8] : CUSTOM_FIELD_1
        CSR [15 : 12] : CUSTOM_FIELD_2
        CSR [31 : 16] : APPROXIMATION_ERROR_CONTROL
    - PLEASE DO NOT REMOVE ANY OF THE COMMENTS IN THIS FILE
    - Input and Output paramaters:
        Input:  clk           = Source clock signal
        Input:  control_status_register = {accuracy_control[USER_ERROR_LEN:3], accuracy_control[2:1] (module select), accuracy_control[0]}
        Input:  input_1       = First operand of your module
        Input:  input_2       = Second operand of your module
        Output: result        = Module division output
        Output: busy          = Module busy signal
    ==========================================================================================================================
*/

`include "Defines.v"
`include "pl_opact_sa64.v"

module Multiplier_Unit
#(
    parameter GENERATE_CIRCUIT_1 = 1,
    parameter GENERATE_CIRCUIT_2 = 1,
    parameter GENERATE_CIRCUIT_3 = 1,
    parameter GENERATE_CIRCUIT_4 = 1
)
(
    input wire clk, 

    input wire [ 6 : 0] opcode, 
    input wire [ 6 : 0] funct7,
    input wire [ 2 : 0] funct3, 

    input wire [31 : 0] control_status_register, 

    input wire [31 : 0] rs1, 
    input wire [31 : 0] rs2,  

    output              multiplier_unit_busy, 
    output reg [31 : 0] multiplier_unit_output  
);

    reg  [31 : 0] operand_1;            // RS1 latch
    reg  [31 : 0] operand_2;            // RS2 latch

    reg  [31 : 0] input_1;              // Modules input 1
    reg  [31 : 0] input_2;              // Modules input 2

    wire [ 6 : 0] multiplier_accuracy;
    wire [31 : 0] multiplier_input_1;   // Latched modules input 1
    wire [31 : 0] multiplier_input_2;   // Latched modules input 2

    wire [63 : 0] result;               
    reg  [63 : 0] exact_product_result;

    reg  multiplier_0_enable;
    reg  multiplier_1_enable;
    reg  multiplier_2_enable;
    reg  multiplier_3_enable;

    wire multiplier_0_enable_wire;
    wire multiplier_1_enable_wire;
    wire multiplier_2_enable_wire;
    wire multiplier_3_enable_wire;

    wire [63 : 0] multiplier_0_result;
    wire [63 : 0] multiplier_1_result;
    wire [63 : 0] multiplier_2_result;
    wire [63 : 0] multiplier_3_result;

    wire multiplier_0_busy;
    wire multiplier_1_busy;
    wire multiplier_2_busy;
    wire multiplier_3_busy;

    reg reset_enable_signals = 0;
    reg [1 : 0] signal_state;
    reg [1 : 0] next_state;

    localparam signal_zero = 2'b00;
    localparam signal_high = 2'b01;
    localparam signal_low  = 2'b10;

    localparam [1 : 0] MUL_ADV_PHX_SAP_GC = 2'b00;
    localparam [1 : 0] MUL_ADV_PL_OPACT   = 2'b01;

    reg reset_controller_enable = 1'b0;
    reg state_machine_enable = 1'b0;
    reg multiplier_force_exact_accuracy;
    reg multiplier_use_exact_result;

    always @(*) 
    begin
        operand_1 = rs1;
        operand_2 = rs2;
        input_1 = 32'b0;
        input_2 = 32'b0;
        multiplier_unit_output = 32'b0;
        multiplier_0_enable = 1'b0;
        multiplier_1_enable = 1'b0;
        multiplier_2_enable = 1'b0;
        multiplier_3_enable = 1'b0;
        multiplier_force_exact_accuracy = 1'b0;
        multiplier_use_exact_result = 1'b0;
        exact_product_result = 64'b0;

        if (!reset_enable_signals)
        begin
        case ({funct7, funct3, opcode})
            {`MULDIV, `MUL, `OP} : 
            begin
                input_1 = $signed(operand_1);
                input_2 = $signed(operand_2);
                exact_product_result = {32'b0, operand_1} * {32'b0, operand_2};
                multiplier_unit_output = result[31 : 0];
                select_multiplier_path(1'b1);
            end
            {`MULDIV, `MULH, `OP} : 
            begin 
                input_1 = $signed(operand_1);
                input_2 = $signed(operand_2);
                exact_product_result = $signed({{32{operand_1[31]}}, operand_1}) * $signed({{32{operand_2[31]}}, operand_2});
                multiplier_unit_output = result >>> 32;
                select_multiplier_path(1'b0);
            end
            {`MULDIV, `MULHSU, `OP} : 
            begin
                input_1 = $signed(operand_1);
                input_2 = operand_2;
                exact_product_result = $signed({{32{operand_1[31]}}, operand_1}) * $signed({32'b0, operand_2});
                multiplier_unit_output = result >>> 32;
                select_multiplier_path(1'b0);
            end
            {`MULDIV, `MULHU, `OP} : 
            begin
                input_1 = operand_1;
                input_2 = operand_2;
                exact_product_result = {32'b0, operand_1} * {32'b0, operand_2};
                multiplier_unit_output = result >> 32;
                select_multiplier_path(1'b0);
            end
            default: 
            begin
                multiplier_unit_output = 32'b0; 
            end
        endcase
        end
    end

    task select_multiplier_path;
        input allow_sha_mul;
        begin
            multiplier_0_enable = 1'b0;
            multiplier_1_enable = 1'b0;
            multiplier_2_enable = 1'b0;
            multiplier_3_enable = 1'b0;
            multiplier_force_exact_accuracy = 1'b0;
            multiplier_use_exact_result = 1'b0;

            if (!control_status_register[0])
            begin
                multiplier_0_enable = 1'b1;
                multiplier_force_exact_accuracy = 1'b1;
                multiplier_use_exact_result = 1'b1;
            end
            else
            begin
                case (control_status_register[2 : 1])
                    2'b00:
                    begin
                        multiplier_0_enable = 1'b1;
                    end
                    2'b01:
                    begin
                        if (allow_sha_mul && GENERATE_CIRCUIT_2)
                        begin
                            multiplier_1_enable = 1'b1;
                        end
                        else
                        begin
                            multiplier_0_enable = 1'b1;
                            multiplier_force_exact_accuracy = 1'b1;
                            multiplier_use_exact_result = 1'b1;
                        end
                    end
                    2'b10:
                    begin
                        if (allow_sha_mul && GENERATE_CIRCUIT_3)
                        begin
                            multiplier_2_enable = 1'b1;
                        end
                        else
                        begin
                            multiplier_0_enable = 1'b1;
                            multiplier_force_exact_accuracy = 1'b1;
                            multiplier_use_exact_result = 1'b1;
                        end
                    end
                    2'b11:
                    begin
                        if (allow_sha_mul && GENERATE_CIRCUIT_4 &&
                            ((control_status_register[15 : 14] == MUL_ADV_PHX_SAP_GC) ||
                             (control_status_register[15 : 14] == MUL_ADV_PL_OPACT)))
                        begin
                            multiplier_3_enable = 1'b1;
                        end
                        else
                        begin
                            multiplier_0_enable = 1'b1;
                            multiplier_force_exact_accuracy = 1'b1;
                            multiplier_use_exact_result = 1'b1;
                        end
                    end
                    default:
                    begin
                        multiplier_0_enable = 1'b1;
                        multiplier_force_exact_accuracy = 1'b1;
                        multiplier_use_exact_result = 1'b1;
                    end
                endcase
            end
        end
    endtask

    assign multiplier_unit_busy = (multiplier_0_enable | multiplier_1_enable | multiplier_2_enable | multiplier_3_enable);

    always @(multiplier_0_busy or multiplier_1_busy or multiplier_2_busy or multiplier_3_busy or reset_controller_enable) 
    begin 
        if (!multiplier_0_busy) begin state_machine_enable <= 1; end 
        else if (!multiplier_1_busy) begin state_machine_enable <= 1; end 
        else if (!multiplier_2_busy) begin state_machine_enable <= 1; end
        else if (!multiplier_3_busy) begin state_machine_enable <= 1; end
        else if (reset_controller_enable) begin state_machine_enable <= 0; end
    end

    always @(posedge clk or negedge state_machine_enable) 
    begin
        if (!state_machine_enable) signal_state <= signal_zero;
        else signal_state <= next_state;
    end
    
    always @(*) 
    begin
        reset_enable_signals = 1'b0;
        next_state = signal_low;
        reset_controller_enable = 1'b0;

        case (signal_state)
            signal_zero:   
                begin 
                    if (state_machine_enable) 
                    begin reset_enable_signals = 0; next_state = signal_high; reset_controller_enable = 0; end
                    else if (!state_machine_enable)
                    begin reset_enable_signals = 0; next_state = signal_low;  reset_controller_enable = 0; end
                end
            signal_high:   
                begin 
                    if (state_machine_enable) 
                    begin reset_enable_signals = 1; next_state = signal_low; reset_controller_enable = 0; end
                    else if (!state_machine_enable)
                    begin reset_enable_signals = 0; next_state = signal_low; reset_controller_enable = 0; end 
                end
            signal_low:    
                begin 
                    if (state_machine_enable) 
                    begin reset_enable_signals = 0; next_state = signal_low; reset_controller_enable = 1; end
                    else if (!state_machine_enable)
                    begin reset_enable_signals = 0; next_state = signal_low; reset_controller_enable = 0; end
                end
            default:       
                begin 
                    if (state_machine_enable) 
                    begin reset_enable_signals = 0; next_state = signal_low; reset_controller_enable = 1; end
                    else if (!state_machine_enable)
                    begin reset_enable_signals = 0; next_state = signal_low; reset_controller_enable = 0; end
                end
        endcase
    end

    assign multiplier_0_enable_wire = (!reset_enable_signals) ? multiplier_0_enable : 0;
    assign multiplier_1_enable_wire = (!reset_enable_signals) ? multiplier_1_enable : 0; 
    assign multiplier_2_enable_wire = (!reset_enable_signals) ? multiplier_2_enable : 0; 
    assign multiplier_3_enable_wire = (!reset_enable_signals) ? multiplier_3_enable : 0;  

    // Assigning multiplier circuits' inputs
    reg circuits_input_enable = 0;
    wire enables_combine = (multiplier_0_enable | multiplier_1_enable | multiplier_2_enable | multiplier_3_enable);
    always @(posedge enables_combine) 
    begin circuits_input_enable <= 1; end
    assign multiplier_input_1  = (circuits_input_enable) ? input_1 : 32'b0;
    assign multiplier_input_2  = (circuits_input_enable) ? input_2 : 32'b0;
    assign multiplier_accuracy = (circuits_input_enable) ? ((multiplier_force_exact_accuracy) ? {7{1'b1}} : (control_status_register[9 : 3] | {7{~control_status_register[0]}})) : {7{1'b1}};

    // Assigning multiplier circuits' results to top unit result
    assign result = (multiplier_use_exact_result) ? exact_product_result :
                    (multiplier_0_enable) ? multiplier_0_result :
                    (multiplier_1_enable) ? multiplier_1_result :
                    (multiplier_2_enable) ? multiplier_2_result :
                    (multiplier_3_enable) ? multiplier_3_result : exact_product_result;

    wire sha_mul_enable_wire = multiplier_1_enable_wire & control_status_register[0] & (control_status_register[2 : 1] == 2'b01);
    wire [31 : 0] sha_mul_input_1 = (sha_mul_enable_wire) ? multiplier_input_1 : 32'b0;
    wire [31 : 0] sha_mul_input_2 = (sha_mul_enable_wire) ? multiplier_input_2 : 32'b0;
    wire lpq_sha_mul_enable_wire = multiplier_2_enable_wire & control_status_register[0] & (control_status_register[2 : 1] == 2'b10);
    wire [31 : 0] lpq_sha_mul_input_1 = (lpq_sha_mul_enable_wire) ? multiplier_input_1 : 32'b0;
    wire [31 : 0] lpq_sha_mul_input_2 = (lpq_sha_mul_enable_wire) ? multiplier_input_2 : 32'b0;
    wire phx_sap_gc_select_wire = (control_status_register[15 : 14] == MUL_ADV_PHX_SAP_GC);
    wire pl_opact_select_wire = (control_status_register[15 : 14] == MUL_ADV_PL_OPACT);
    wire phx_sap_gc_enable_wire = multiplier_3_enable_wire & control_status_register[0] & (control_status_register[2 : 1] == 2'b11) & phx_sap_gc_select_wire;
    wire [31 : 0] phx_sap_gc_input_1 = (phx_sap_gc_enable_wire) ? multiplier_input_1 : 32'b0;
    wire [31 : 0] phx_sap_gc_input_2 = (phx_sap_gc_enable_wire) ? multiplier_input_2 : 32'b0;
    wire pl_opact_enable_wire = multiplier_3_enable_wire & control_status_register[0] & (control_status_register[2 : 1] == 2'b11) & pl_opact_select_wire;
    wire [31 : 0] pl_opact_input_1 = (pl_opact_enable_wire) ? multiplier_input_1 : 32'b0;
    wire [31 : 0] pl_opact_input_2 = (pl_opact_enable_wire) ? multiplier_input_2 : 32'b0;
    wire [63 : 0] phx_sap_gc_result;
    wire [63 : 0] pl_opact_result;
    wire phx_sap_gc_busy;
    wire pl_opact_busy;

    // *** Instantiate your multiplier circuit here ***
    // Please instantiate your multiplier module according to the guidelines and naming conventions of phoeniX
    // -------------------------------------------------------------------------------------------------------
    generate 
        if (GENERATE_CIRCUIT_1)
        begin : Multiplier_1_Generate_Block
            // Circuit 1 (default) instantiation
            //----------------------------------
            Approximate_Accuracy_Controllable_Multiplier approximate_accuracy_controllable_multiplier 
            (
                .clk(clk),
                .enable(multiplier_0_enable_wire),
                .Er(multiplier_accuracy),
                .Operand_1(multiplier_input_1), 
                .Operand_2(multiplier_input_2),  
                .Result(multiplier_0_result),
                .Busy(multiplier_0_busy)
            );
            //----------------------------------
            // End of Circuit 1 instantiation
        end
        else
        begin : Multiplier_1_Disabled_Block
            assign multiplier_0_result = 64'b0;
            assign multiplier_0_busy = 1'b0;
        end
        if (GENERATE_CIRCUIT_2)
        begin : Multiplier_2_Generate_Block
            // Circuit 2 (SHA-Mul) instantiation
            //-------------------------------
            sha_mul #(.WIDTH(32), .K(8)) mul
            (
                .clk(clk),
                .enable(sha_mul_enable_wire),
                .Operand_1(sha_mul_input_1),
                .Operand_2(sha_mul_input_2),
                .Result(multiplier_1_result),
                .Busy(multiplier_1_busy)
            );
            //-------------------------------
            // End of Circuit 2 instantiation
        end
        else
        begin : Multiplier_2_Disabled_Block
            assign multiplier_1_result = 64'b0;
            assign multiplier_1_busy = 1'b0;
        end
        if (GENERATE_CIRCUIT_3)
        begin : Multiplier_3_Generate_Block
            // Circuit 3 (LPQ-SHA-Mul) instantiation
            //-------------------------------
            lpq_sha_mul #(.WIDTH(32), .K(8)) lpq_mul
            (
                .clk(clk),
                .enable(lpq_sha_mul_enable_wire),
                .Operand_1(lpq_sha_mul_input_1),
                .Operand_2(lpq_sha_mul_input_2),
                .Result(multiplier_2_result),
                .Busy(multiplier_2_busy)
            );

            //-------------------------------
            // End of Circuit 3 instantiation
        end
        else
        begin : Multiplier_3_Disabled_Block
            assign multiplier_2_result = 64'b0;
            assign multiplier_2_busy = 1'b0;
        end
        if (GENERATE_CIRCUIT_4)
        begin : Multiplier_4_Generate_Block
            // Circuit 4 (advanced multiplier slot) instantiation
            //-------------------------------
            phx_sap_gc_mul #(.WIDTH(32), .DEFAULT_G(8), .DEFAULT_A(24)) phx_sap_gc_mul
            (
                .clk(clk),
                .enable(phx_sap_gc_enable_wire),
                .G_Control(control_status_register[7 : 3]),
                .A_Control(control_status_register[12 : 8]),
                .Round_Enable(control_status_register[13]),
                .Operand_1(phx_sap_gc_input_1),
                .Operand_2(phx_sap_gc_input_2),
                .Result(phx_sap_gc_result),
                .Busy(phx_sap_gc_busy)
            );

            pl_opact_sa64 pl_opact_sa64_mul
            (
                .clk(clk),
                .enable(pl_opact_enable_wire),
                .Low32_Mode(1'b1),
                .Profile(control_status_register[17 : 16]),
                .Approx_Width(control_status_register[22 : 18]),
                .Guard_Width(control_status_register[27 : 23]),
                .Compensation_Mode(control_status_register[29 : 28]),
                .Operand_1(pl_opact_input_1),
                .Operand_2(pl_opact_input_2),
                .Result(pl_opact_result),
                .Busy(pl_opact_busy)
            );

            assign multiplier_3_result = (pl_opact_select_wire) ? pl_opact_result : phx_sap_gc_result;
            assign multiplier_3_busy = (pl_opact_select_wire) ? pl_opact_busy : phx_sap_gc_busy;

            //-------------------------------
            // End of Circuit 4 instantiation
        end
        else
        begin : Multiplier_4_Disabled_Block
            assign multiplier_3_result = 64'b0;
            assign multiplier_3_busy = 1'b0;
        end
    endgenerate
    // -------------------------------------------------------------------------------------------------------
    // *** End of multiplier module instantiation ***
endmodule

// Add your custom multiplier circuit here ***
// Please create your multiplier module according to the guidelines and naming conventions of phoeniX
// --------------------------------------------------------------------------------------------------------
module Approximate_Accuracy_Controllable_Multiplier 
(
    input wire clk,
    input wire enable,

    input wire [ 6 : 0] Er,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,

    output reg [63 : 0] Result,
    output reg Busy
);
    
    wire [31 : 0] Partial_Product [0 : 3];
    wire Partial_Busy [0 : 3];

    Approximate_Accuracy_Controllable_Multiplier_16bit multiplier_LOWxLOW
    (
        .clk(clk),
        .enable(enable),

        .Er(Er),
        .Operand_1(Operand_1[15 : 0]),
        .Operand_2(Operand_2[15 : 0]),

        .Result(Partial_Product[0]),
        .Busy(Partial_Busy[0])
    );

    Approximate_Accuracy_Controllable_Multiplier_16bit multiplier_HIGHxLOW
    (
        .clk(clk),
        .enable(enable),

        .Er({7{1'b1}}),
        .Operand_1(Operand_1[31 : 16]),
        .Operand_2(Operand_2[15 :  0]),

        .Result(Partial_Product[1]),
        .Busy(Partial_Busy[1])
    );

    Approximate_Accuracy_Controllable_Multiplier_16bit multiplier_LOWxHIGH
    (
        .clk(clk),
        .enable(enable),

        .Er({7{1'b1}}),
        .Operand_1(Operand_1[15 :  0]),
        .Operand_2(Operand_2[31 : 16]),

        .Result(Partial_Product[2]),
        .Busy(Partial_Busy[2])
    );

    Approximate_Accuracy_Controllable_Multiplier_16bit multiplier_HIGHxHIGH
    (
        .clk(clk),
        .enable(enable),

        .Er({7{1'b1}}),
        .Operand_1(Operand_1[31 : 16]),
        .Operand_2(Operand_2[31 : 16]),

        .Result(Partial_Product[3]),
        .Busy(Partial_Busy[3])
    );

    always @(*) 
    begin
        Result = {32'b0, Partial_Product[0]} + {16'b0, Partial_Product[1], 16'b0} + {16'b0, Partial_Product[2], 16'b0} + {Partial_Product[3], 32'b0};
        Busy = &{Partial_Busy[0], Partial_Busy[1], Partial_Busy[2], Partial_Busy[3]};
    end
endmodule

module Approximate_Accuracy_Controllable_Multiplier_16bit 
(
    input wire clk,
    input wire enable,

    input wire [ 6 : 0] Er,
    input wire [15 : 0] Operand_1,
    input wire [15 : 0] Operand_2,

    output reg [31 : 0] Result,
    output reg Busy
);

    wire [15 : 0] partial_result_1;
    wire [15 : 0] partial_result_2;
    wire [15 : 0] partial_result_3;
    wire [15 : 0] partial_result_4;

    Approximate_Accuracy_Controllable_Multiplier_8bit mul_LOWxLOW
    (
        .Er(Er),
        .Operand_1(Operand_1[ 7 : 0]),
        .Operand_2(Operand_2[ 7 : 0]),
        .Result(partial_result_1)
    );

    Approximate_Accuracy_Controllable_Multiplier_8bit mul_HIGHxLOW
    (
        .Er({7{1'b1}}),
        .Operand_1(Operand_1[15 : 8]),
        .Operand_2(Operand_2[ 7 : 0]),
        .Result(partial_result_2)
    );

    Approximate_Accuracy_Controllable_Multiplier_8bit mul_LOWxHIGH
    (
        .Er({7{1'b1}}),
        .Operand_1(Operand_1[ 7 : 0]),
        .Operand_2(Operand_2[15 : 8]),
        .Result(partial_result_3)
    );

    Approximate_Accuracy_Controllable_Multiplier_8bit mul_HIGHxHIGH
    (
        .Er({7{1'b1}}),
        .Operand_1(Operand_1[15 : 8]),
        .Operand_2(Operand_2[15 : 8]),
        .Result(partial_result_4)
    );

    always @(*) 
    begin
        Busy = 1'b0;
        if (enable)
        begin
            Result =    {16'b0, partial_result_1} +
                        {8'b0,  partial_result_2, 8'b0} +
                        {8'b0,  partial_result_3, 8'b0} +
                        {partial_result_4, 16'b0};
        end
        else
        begin
            Result = 32'b0;
        end
    end
endmodule

module Approximate_Accuracy_Controllable_Multiplier_8bit
(
    input [6 : 0] Er,
    input [7 : 0] Operand_1,
    input [7 : 0] Operand_2,

    output [15 : 0] Result
);
    
    wire [7 : 0] PP [1 : 8];

    genvar i;
    generate
        for (i = 1; i < 9; i = i + 1)
        begin : PP_Generation
            assign PP[i] = {8{Operand_2[i - 1]}} & Operand_1;
        end
    endgenerate

    // Stage 1 -  ATC_8 wires and instantiation
    wire [8 : 0] P1;
    wire [8 : 0] P2;
    wire [8 : 0] P3;
    wire [8 : 0] P4;

    wire [14 : 0] V1;

    ATC_8 atc_8 (PP[1], PP[2], PP[3], PP[4], PP[5], PP[6], PP[7], PP[8], P1, P2, P3, P4, V1);

    // Stage 1 - ATC_4 wires and instantiation
    wire [10 : 0] P5;
    wire [10 : 0] P6;

    wire [14 : 0] V2;

    ATC_4 atc_4 (P1, P2, P3, P4, P5, P6, V2);

    // Stage 1 - Final row of iCACs (ATC_2)

    wire [14 : 0] P7;
    wire [14 : 0] Q7;

    iCAC #(11, 4) iCAC_7 (P5, P6, P7, Q7);

    // Stage 2

    wire [10 : 4] ORed_PPs = V1 [10 : 4] | V2 [10 : 4];

    // Stage 3

    wire [14 : 0] SumSignal, CarrySignal;

    assign SumSignal[0] = P7[0];
    assign CarrySignal[0] = 0;
    assign CarrySignal[1] = 0;

    Half_Adder_Mul HA_1 (P7[1], V1[1], SumSignal[1], CarrySignal[2]);
    
    Full_Adder_Mul FA_1 (P7[2], V1[2], V2[2], SumSignal[2], CarrySignal[3]);
    Full_Adder_Mul FA_2 (P7[3], V1[3], V2[3], SumSignal[3], CarrySignal[4]);

    Full_Adder_Mul FA_3 (P7[4], Q7[4], ORed_PPs[4], SumSignal[4], CarrySignal[5]);
    Full_Adder_Mul FA_4 (P7[5], Q7[5], ORed_PPs[5], SumSignal[5], CarrySignal[6]);
    Full_Adder_Mul FA_5 (P7[6], Q7[6], ORed_PPs[6], SumSignal[6], CarrySignal[7]);
    Full_Adder_Mul FA_6 (P7[7], Q7[7], ORed_PPs[7], SumSignal[7], CarrySignal[8]);
    Full_Adder_Mul FA_7 (P7[8], Q7[8], ORed_PPs[8], SumSignal[8], CarrySignal[9]);
    Full_Adder_Mul FA_8 (P7[9], Q7[9], ORed_PPs[9], SumSignal[9], CarrySignal[10]);
    Full_Adder_Mul FA_9 (P7[10], Q7[10], ORed_PPs[10], SumSignal[10], CarrySignal[11]);

    Full_Adder_Mul FA_10 (P7[11], V1[11], V2[11], SumSignal[11], CarrySignal[12]);
    Full_Adder_Mul FA_11 (P7[12], V1[12], V2[12], SumSignal[12], CarrySignal[13]);

    Half_Adder_Mul HA_2 (P7[13], V1[13], SumSignal[13], CarrySignal[14]);

    assign SumSignal[14] = P7[14];

    // Stage 4

    assign Result[0] = SumSignal[0];
    assign Result[1] = SumSignal[1];

    assign Result[2] = SumSignal[2] | CarrySignal[2];
    assign Result[3] = SumSignal[3] | CarrySignal[3];
    assign Result[4] = SumSignal[4] | CarrySignal[4];

    wire [13 : 5] inter_Carry;
    
    Error_Configurable_Full_Adder_Mul ECA_FA_1 (Er[0], SumSignal[5], CarrySignal[5], 1'b0, Result[5], inter_Carry[5]);
    
    Error_Configurable_Full_Adder_Mul ECA_FA_2 (Er[1], SumSignal[6], CarrySignal[6], inter_Carry[5], Result[6], inter_Carry[6]);
    Error_Configurable_Full_Adder_Mul ECA_FA_3 (Er[2], SumSignal[7], CarrySignal[7], inter_Carry[6], Result[7], inter_Carry[7]);
    Error_Configurable_Full_Adder_Mul ECA_FA_4 (Er[3], SumSignal[8], CarrySignal[8], inter_Carry[7], Result[8], inter_Carry[8]);
    Error_Configurable_Full_Adder_Mul ECA_FA_5 (Er[4], SumSignal[9], CarrySignal[9], inter_Carry[8], Result[9], inter_Carry[9]);
    Error_Configurable_Full_Adder_Mul ECA_FA_6 (Er[5], SumSignal[10], CarrySignal[10], inter_Carry[9], Result[10], inter_Carry[10]);
    Error_Configurable_Full_Adder_Mul ECA_FA_7 (Er[6], SumSignal[11], CarrySignal[11], inter_Carry[10], Result[11], inter_Carry[11]);


    Full_Adder_Mul FA_12 (SumSignal[12], CarrySignal[12], inter_Carry[11], inter_Carry[12], Result[12]);
    Full_Adder_Mul FA_13 (SumSignal[13], CarrySignal[13], inter_Carry[12], inter_Carry[13], Result[13]);
    Full_Adder_Mul FA_14 (SumSignal[14], CarrySignal[14], inter_Carry[13], Result[15], Result[14]);
endmodule

module iCAC 
#(
    parameter WIDTH = 8, 
    parameter SHIFT_BITS = 1
) 
(
    input [WIDTH - 1 : 0] D1,
    input [WIDTH - 1 : 0] D2,

    output [WIDTH + SHIFT_BITS - 1 : 0] P,
    output [WIDTH + SHIFT_BITS - 1 : 0] Q
);
    assign P [SHIFT_BITS - 1 : 0] = D1 [SHIFT_BITS - 1 : 0];
    assign Q [SHIFT_BITS - 1 : 0] = 0;

    wire [WIDTH + SHIFT_BITS - 1 : 0] D2_Shifted  = D2 << SHIFT_BITS;
    assign P [WIDTH + SHIFT_BITS - 1 : WIDTH] = D2_Shifted [WIDTH + SHIFT_BITS - 1 : WIDTH];
    assign Q [WIDTH + SHIFT_BITS - 1 : WIDTH] = 0;

    assign P[WIDTH - 1 : SHIFT_BITS] = D1[WIDTH - 1 : SHIFT_BITS] | D2_Shifted[WIDTH - 1 : SHIFT_BITS];
    assign Q[WIDTH - 1 : SHIFT_BITS] = D1[WIDTH - 1 : SHIFT_BITS] & D2_Shifted[WIDTH - 1 : SHIFT_BITS];
endmodule

module Error_Configurable_Full_Adder_Mul
(
    input Er,
    input A,
    input B, 
    input Cin,

    output Sum, 
    output Cout
);
    assign Sum = ~(Er && (A ^ B) && Cin) && ((A ^ B) || Cin);
    assign Cout = (Er && B && Cin) || ((B || Cin) && A);
endmodule

module Full_Adder_Mul 
(
    input A,
    input B,
    input Cin,

    output Sum,
    output Cout
);
    assign Sum = A ^ B ^ Cin;
    assign Cout = (A && B) || (A && Cin) || (B && Cin); 
endmodule

module Half_Adder_Mul 
(
    input A,
    input B, 
    output Sum, 
    output Cout
);
    assign Sum = A ^ B;
    assign Cout = A & B;
endmodule

module ATC_4 
(
    input [8 : 0] P1,
    input [8 : 0] P2,
    input [8 : 0] P3,
    input [8 : 0] P4,

    output [10 : 0] P5,
    output [10 : 0] P6,

    output [14 : 0] V2
);

    wire [10 : 0] Q5;
    wire [10 : 0] Q6;

    iCAC #(9, 2) iCAC_5 (P1, P2 , P5, Q5);
    iCAC #(9, 2) iCAC_6 (P3, P4 , P6, Q6);

    assign V2 = Q5 | Q6 << 4;
endmodule

module ATC_8 
(
    input [7 : 0] PP_1,
    input [7 : 0] PP_2,
    input [7 : 0] PP_3,
    input [7 : 0] PP_4,
    input [7 : 0] PP_5,
    input [7 : 0] PP_6,
    input [7 : 0] PP_7,
    input [7 : 0] PP_8,

    output [8 : 0] P1,
    output [8 : 0] P2,
    output [8 : 0] P3,
    output [8 : 0] P4,

    output [14 : 0] V1
);

    wire [8 : 0] Q1;
    wire [8 : 0] Q2;
    wire [8 : 0] Q3;
    wire [8 : 0] Q4;

    iCAC #(8, 1) iCAC_1 (PP_1, PP_2, P1, Q1);
    iCAC #(8, 1) iCAC_2 (PP_3, PP_4, P2, Q2);
    iCAC #(8, 1) iCAC_3 (PP_5, PP_6, P3, Q3);
    iCAC #(8, 1) iCAC_4 (PP_7, PP_8, P4, Q4);

    assign V1 = Q1 | Q2 << 2 | Q3 << 4 | Q4 << 6;
endmodule

module sha_mul
#(
    parameter WIDTH = 32,
    parameter K = 8
)
(
    input wire clk,
    input wire enable,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output reg [63 : 0] Result,
    output reg Busy
);
    wire [23 : 0] A_H = Operand_1[31 : 8];
    wire [ 7 : 0] A_L = Operand_1[ 7 : 0];
    wire [23 : 0] B_H = Operand_2[31 : 8];
    wire [ 7 : 0] B_L = Operand_2[ 7 : 0];

    wire [ 7 : 0] A_L_rep = {A_L[7], (A_L[6 : 0] >= 7'd16), 6'b000000};
    wire [ 7 : 0] B_L_rep = {B_L[7], (B_L[6 : 0] >= 7'd16), 6'b000000};

    wire [47 : 0] high_product  = A_H * B_H;
    wire [31 : 0] cross_product_1 = A_H * B_L_rep;
    wire [31 : 0] cross_product_2 = B_H * A_L_rep;
    wire [15 : 0] low_product = A_L_rep * B_L_rep;

    wire [63 : 0] approx_product = {high_product, 16'b0} +
                                   {24'b0, cross_product_1, 8'b0} +
                                   {24'b0, cross_product_2, 8'b0} +
                                   {48'b0, low_product};

    always @(*)
    begin
        if (enable)
        begin
            Result = approx_product;
            Busy = 1'b0;
        end
        else
        begin
            Result = 64'b0;
            Busy = 1'b0;
        end
    end
endmodule

module lpq_sha_mul
#(
    parameter WIDTH = 32,
    parameter K = 8
)
(
    input wire clk,
    input wire enable,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output reg [63 : 0] Result,
    output reg Busy
);
    wire [23 : 0] A_H = Operand_1[31 : 8];
    wire [ 7 : 0] A_L = Operand_1[ 7 : 0];
    wire [23 : 0] B_H = Operand_2[31 : 8];
    wire [ 7 : 0] B_L = Operand_2[ 7 : 0];

    function [7 : 0] lpq_rep;
        input [7 : 0] L;
        begin
            if (L < 8'd16)
                lpq_rep = L;
            else
                lpq_rep = {L[7 : 4], 4'b0000};
        end
    endfunction

    wire [ 7 : 0] A_L_rep = lpq_rep(A_L);
    wire [ 7 : 0] B_L_rep = lpq_rep(B_L);

    wire [47 : 0] high_product  = A_H * B_H;
    wire [31 : 0] cross_product_1 = A_H * B_L_rep;
    wire [31 : 0] cross_product_2 = B_H * A_L_rep;
    wire [15 : 0] low_product = A_L_rep * B_L_rep;

    wire [63 : 0] approx_product = {high_product, 16'b0} +
                                   {24'b0, cross_product_1, 8'b0} +
                                   {24'b0, cross_product_2, 8'b0} +
                                   {48'b0, low_product};

    always @(*)
    begin
        if (enable)
        begin
            Result = approx_product;
            Busy = 1'b0;
        end
        else
        begin
            Result = 64'b0;
            Busy = 1'b0;
        end
    end
endmodule

module phx_sap_gc_mul
#(
    parameter WIDTH = 32,
    parameter DEFAULT_G = 8,
    parameter DEFAULT_A = 24
)
(
    input wire clk,
    input wire enable,
    input wire [ 4 : 0] G_Control,
    input wire [ 4 : 0] A_Control,
    input wire Round_Enable,
    input wire [31 : 0] Operand_1,
    input wire [31 : 0] Operand_2,
    output reg [63 : 0] Result,
    output reg Busy
);
    integer column_index;
    integer guard_start;
    integer exact_start;
    reg [31 : 0] approx_low32;
    reg [ 7 : 0] carry_to_column;
    reg [ 7 : 0] column_total;

    function [6 : 0] exact_column_count;
        input [5 : 0] column;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        integer bit_index;
        begin
            exact_column_count = 7'd0;
            for (bit_index = 0; bit_index < 32; bit_index = bit_index + 1)
            begin
                if (bit_index <= column)
                begin
                    exact_column_count = exact_column_count + (lhs[bit_index] & rhs[column - bit_index]);
                end
            end
        end
    endfunction

    function [6 : 0] approx_column_count;
        input [5 : 0] column;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        integer bit_index;
        integer group_fill;
        reg [3 : 0] group_bits;
        reg group_sum;
        reg group_carry;
        begin
            approx_column_count = 7'd0;
            group_bits = 4'b0000;
            group_fill = 0;

            for (bit_index = 0; bit_index < 32; bit_index = bit_index + 1)
            begin
                if (bit_index <= column)
                begin
                    group_bits[group_fill] = lhs[bit_index] & rhs[column - bit_index];
                    group_fill = group_fill + 1;

                    if (group_fill == 4)
                    begin
                        group_sum = (group_bits[0] ^ group_bits[1]) |
                                    (group_bits[2] ^ group_bits[3]) |
                                    ((group_bits[0] & group_bits[1]) & (group_bits[2] & group_bits[3]));
                        group_carry = (group_bits[0] & group_bits[1]) |
                                      (group_bits[2] & group_bits[3]);
                        approx_column_count = approx_column_count + {5'b00000, group_carry, group_sum};
                        group_bits = 4'b0000;
                        group_fill = 0;
                    end
                end
            end

            if (group_fill > 0)
                approx_column_count = approx_column_count + group_bits[0];
            if (group_fill > 1)
                approx_column_count = approx_column_count + group_bits[1];
            if (group_fill > 2)
                approx_column_count = approx_column_count + group_bits[2];
        end
    endfunction

    function low_round_estimate;
        input [5 : 0] guard_column;
        input [31 : 0] lhs;
        input [31 : 0] rhs;
        integer bit_index;
        reg edge_any;
        reg edge_pair_seen;
        begin
            edge_any = 1'b0;
            edge_pair_seen = 1'b0;
            for (bit_index = 0; bit_index < 32; bit_index = bit_index + 1)
            begin
                if ((guard_column != 0) && (bit_index < guard_column))
                begin
                    if (bit_index <= (guard_column - 1))
                    begin
                        if (lhs[bit_index] & rhs[(guard_column - 1) - bit_index])
                        begin
                            edge_pair_seen = edge_pair_seen | edge_any;
                            edge_any = 1'b1;
                        end
                    end
                end
            end
            low_round_estimate = edge_any & edge_pair_seen;
        end
    endfunction

    always @(*)
    begin
        guard_start = (G_Control == 5'd0) ? DEFAULT_G : G_Control;
        exact_start = (A_Control == 5'd0) ? DEFAULT_A : A_Control;

        if (guard_start < 1)
            guard_start = 1;
        if (guard_start > 31)
            guard_start = 31;
        if (exact_start < guard_start)
            exact_start = guard_start;
        if (exact_start > 31)
            exact_start = 31;

        approx_low32 = 32'b0;
        carry_to_column = 8'b0;

        for (column_index = 0; column_index < 32; column_index = column_index + 1)
        begin
            if (column_index == guard_start)
                carry_to_column = {7'b0000000, (Round_Enable & low_round_estimate(guard_start[5 : 0], Operand_1, Operand_2))};

            if (column_index >= guard_start)
            begin
                if (column_index < exact_start)
                    column_total = carry_to_column + approx_column_count(column_index, Operand_1, Operand_2);
                else
                    column_total = carry_to_column + exact_column_count(column_index, Operand_1, Operand_2);

                approx_low32[column_index] = column_total[0];
                carry_to_column = column_total >> 1;
            end
        end

        if (enable)
        begin
            Result = {32'b0, approx_low32};
            Busy = 1'b0;
        end
        else
        begin
            Result = 64'b0;
            Busy = 1'b0;
        end
    end
endmodule

module sample_multiplier
(
    input wire clk,
    input wire enable,
    input wire [31 : 0] multiplier_input_1,
    input wire [31 : 0] multiplier_input_2,
    output reg [63 : 0] multiplier_result,
    output reg multiplier_busy
);
    reg [2 : 0] count;

    always @(posedge clk) 
    begin
        if (~enable)	
        begin
            count <= 3'd0;
            multiplier_busy <= 1'b0;
        end
        
        else if (count == 3'd7)
        begin
            count <= 3'd0;
            multiplier_result <= multiplier_input_1 * multiplier_input_2;
            multiplier_busy <= 1'b0;
        end
        
        else
        begin 
            multiplier_busy <= 1;
            count <= count + 3'd1;
        end 
    end
endmodule

// --------------------------------------------------------------------------------------------------
// *** End of multiplier module definition ***
