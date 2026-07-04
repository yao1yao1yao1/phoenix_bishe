//  The phoeniX RISC-V Processor
//  A Reconfigurable Embedded Platform for Approximate Computing and Fault-Tolerant Applications

//  Description: Arithmetic Logic Unit (ALU) Module
//  Copyright 2025 Iran University of Science and Technology. <phoenix.digital.electronics@gmail.com>

//  Permission to use, copy, modify, and/or distribute this software for any
//  purpose with or without fee is hereby granted, provided that the above
//  copyright notice and this permission notice appear in all copies.
/*
    phoeniX RV32IEM ALU: Designer Guidelines
    ==========================================================================================================================
    DESIGNER NOTICE:
    - Kindly adhere to the established guidelines and naming conventions outlined in the project documentation. 
    - Following these standards will ensure smooth integration of your custom-made modules into this codebase.
    - Thank you for your cooperation.
    ==========================================================================================================================
    ALU Approximation CSR
    - ALU CSR is addressed as 0x800 in control status registers.
    - One adder circuit is used for 3 integer instructions: ADD/ADDI/SUB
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
      In the ATMR mode implemented in this repository (CSR[2:1] = 2'b10), the custom and error-control
      fields are reinterpreted as:
        CSR [4   : 3] : ATMR lane 0 circuit select (00=accurate, 01=CSA, 10=SETA)
        CSR [6   : 5] : ATMR lane 1 circuit select (00=accurate, 01=CSA, 10=SETA)
        CSR [8   : 7] : ATMR lane 2 circuit select (00=accurate, 01=CSA, 10=SETA)
        CSR [10  : 9] : ATMR voter reference lane select (00/01/10 = lane index, 11 = auto accurate lane)
        CSR [11]      : ATMR voter strict compare only
        CSR [12]      : ATMR segmented voter enable
        CSR [15 : 13] : reserved for segmented voter low-threshold coding; thesis experiments fix T_low = 8
        CSR [23 : 16] : ATMR agreement threshold
        CSR [31 : 24] : ATMR shared CSA error-control field
      The final thesis segmented voter uses the original low-overhead rule only:
      high bits [31:8] must match exactly, and low bits [7:0] must differ by at most T_low = 8.
      For low-area exploration, parameter ATMR_SEGMENTED_LIGHT_WRAP_ENABLE can enable a hardware-friendly
      high-adjacent wrap rule that accepts only bit7/bit8 boundary-near deviations without using a
      full 32-bit difference fallback. The CSR interface and default full voter behavior remain unchanged.
      When `GENERATE_CIRCUIT_4 = 1`, the otherwise reserved `CSR[2:1] = 2'b11` slot can be
      used to select the repository-side optimized SETA variant without replacing the original
      SETA implementation at `CSR[2:1] = 2'b01`.

    - SETA trigger-bit policy used in this repository:
        The reference paper evaluates low-part detection bit i over the range 3..7 and reports the
        lowest power-NMED product (PNP) at i = 7. The integrated single-route SETA path and the
        SETA instances reused inside ATMR therefore default to i = 7 as the final design point.
    - PLEASE DO NOT REMOVE ANY OF THE COMMENTS IN THIS FILE
    - Input and Output paramaters:
        Input:  control_status_register = {control_status_register[USER_ERROR_LEN:3], control_status_register[2:1] (module select), control_status_register[0]}
        Input:  adder_input_1 = First operand of your module
        Input:  adder_input_2 = Second operand of your module
        Input:  adder_C_in     = Input Carry
        Output: adder_result  = Module output
    ==========================================================================================================================
    - This unit executes R-Type and I-Type instructions
    - Inputs `rs1`, `rs2` comes from `Register_File` (DATA BUS)
    - Input `immediate` comes from `Immediate_Generator`
    - Input signals `opcode`, `funct3`, `funct7`, comes from `Instruction_Decoder`
*/

`include "Defines.v"
`include "seta_adder_optimized.v"
`include "seta_adder_aw8_t7_half_fill.v"
`include "seta_adder_aw8_t7_half_fill_search.v"
`include "atmr_segmented_et_voter_wrapper.v"

module Arithmetic_Logic_Unit
#(
    parameter GENERATE_CIRCUIT_1 = 1,
    parameter GENERATE_CIRCUIT_2 = 1,
    parameter GENERATE_CIRCUIT_3 = 0,
    parameter GENERATE_CIRCUIT_4 = 0,
    parameter SETA_TRIGGER_BIT = 7,
    parameter OPT_SETA_APPROX_WIDTH = 4,
    parameter OPT_SETA_TRIGGER_BIT = 3,
    parameter OPT_SETA_FILL_MODE = 2,
    parameter OPT_SETA_XOR_WIDTH = 0,
    parameter integer OPT_SETA_COMPENSATION = 0,
    parameter ATMR_SEGMENTED_LIGHT_WRAP_ENABLE = 0
)
(
    input   wire [ 6 : 0] opcode,               
    input   wire [ 2 : 0] funct3,               
    input   wire [ 6 : 0] funct7,               

    input   wire [31 : 0] control_status_register,    

    input   wire [31 : 0] rs1,                 
    input   wire [31 : 0] rs2,                 
    input   wire [31 : 0] immediate,           

    output  wire [31 : 0] alu_output      
);

    wire  [31 : 0] operand_1; 
    wire  [31 : 0] operand_2;

    assign  operand_1   =   (   opcode == `OP   || 
                                opcode == `OP_IMM   ) ? rs1 : 
                                32'd0;

    assign  operand_2   =   (   opcode == `OP       ) ? rs2 :
                            (   opcode == `OP_IMM   ) ? immediate :
                                32'd0; 

    // ----------------------------------- //
    // Main R-type and I-type Instrcutions //
    // ----------------------------------- //

    wire adder_enable;
    wire adder_C_in;
    wire [31 : 0] adder_input_1;
    wire [31 : 0] adder_input_2;
    wire [31 : 0] adder_result;

    localparam [1 : 0] ALU_CIRCUIT_CSA      = 2'b00;
    localparam [1 : 0] ALU_CIRCUIT_SETA     = 2'b01;
    localparam [1 : 0] ALU_CIRCUIT_ATMR     = 2'b10;
    localparam [1 : 0] ALU_CIRCUIT_OPT_SETA = 2'b11;

    wire approximate_mode;
    wire [1 : 0] adder_circuit_select;
    wire accurate_path_selected;

    wire accurate_enable;
    wire approx_enable;
    wire seta_enable;
    wire atmr_enable;
    wire opt_seta_enable;

    wire accurate_C_in;
    wire approx_C_in;
    wire seta_carry_in;
    wire opt_seta_carry_in;

    wire [7  : 0] approx_error_control;
    wire [7  : 0] atmr_threshold;
    wire [7  : 0] atmr_csa_error_control;
    wire [1  : 0] atmr_lane_0_select;
    wire [1  : 0] atmr_lane_1_select;
    wire [1  : 0] atmr_lane_2_select;
    wire [1  : 0] atmr_reference_select;
    wire         atmr_strict_compare_only;
    wire         atmr_segmented_voter_enable;
    wire [7  : 0] atmr_low_agreement_threshold;
    wire [2  : 0] atmr_voter_decision_type;
    wire         atmr_voter_high_equal_01;
    wire         atmr_voter_high_equal_02;
    wire         atmr_voter_high_equal_12;
    wire [7  : 0] atmr_voter_low_diff_01;
    wire [7  : 0] atmr_voter_low_diff_02;
    wire [7  : 0] atmr_voter_low_diff_12;
    wire         atmr_voter_seg_agree_01;
    wire         atmr_voter_seg_agree_02;
    wire         atmr_voter_seg_agree_12;
    wire [31 : 0] accurate_input_1;
    wire [31 : 0] accurate_input_2;
    wire [31 : 0] approx_input_1;
    wire [31 : 0] approx_input_2;
    wire [31 : 0] seta_input_1;
    wire [31 : 0] seta_input_2_base;
    wire [31 : 0] seta_input_2;
    wire [31 : 0] opt_seta_input_1;
    wire [31 : 0] opt_seta_input_2_base;
    wire [31 : 0] opt_seta_input_2;

    wire [31 : 0] accurate_result;
    wire [31 : 0] approx_result;
    wire [31 : 0] seta_result;
    wire [31 : 0] opt_seta_result;
    wire [31 : 0] atmr_lane_0_result;
    wire [31 : 0] atmr_lane_1_result;
    wire [31 : 0] atmr_lane_2_result;
    wire [31 : 0] atmr_result;
    wire          atmr_lane_0_uses_accurate;
    wire          atmr_lane_1_uses_accurate;
    wire          atmr_lane_2_uses_accurate;

    wire shift_direction;
    wire [31 : 0] shift_input;
    wire [4 : 0] shift_amount;
    wire [31 : 0] shift_result;
    
    assign  alu_output      =   (   (opcode == `OP_IMM) && (funct3 == `ADDI)    )   ?   adder_result                                                :
                                (   (opcode == `OP_IMM) && (funct3 == `SLLI)    )   ?   shift_result                                                :
                                (   (opcode == `OP_IMM) && (funct3 == `SLTI)    )   ?   ( $signed(operand_1) < $signed(operand_2) ? 32'd1 : 32'd0 ) :
                                (   (opcode == `OP_IMM) && (funct3 == `SLTIU)   )   ?   operand_1 < operand_2 ? 32'd1 : 32'd0                       :
                                (   (opcode == `OP_IMM) && (funct3 == `XORI)    )   ?   operand_1 ^ operand_2                                       :
                                (   (opcode == `OP_IMM) && (funct3 == `ORI)     )   ?   operand_1 | operand_2                                       :
                                (   (opcode == `OP_IMM) && (funct3 == `ANDI)    )   ?   operand_1 & operand_2                                       :
                                (   (opcode == `OP_IMM) && (funct3 == `SRI)     )   ?   shift_result                                                :
                                (   (opcode == `OP)     && (funct3 == `ADDSUB)  )   ?   adder_result                                                :
                                (   (opcode == `OP)     && (funct3 == `SLL)     )   ?   shift_result                                                :
                                (   (opcode == `OP)     && (funct3 == `SLT)     )   ?   ( $signed(operand_1) < $signed(operand_2) ? 32'd1 : 32'd0 ) :
                                (   (opcode == `OP)     && (funct3 == `SLTU)    )   ?   operand_1 < operand_2 ? 32'd1 : 32'd0                       :
                                (   (opcode == `OP)     && (funct3 == `XOR)     )   ?   operand_1 ^ operand_2                                       :
                                (   (opcode == `OP)     && (funct3 == `OR)      )   ?   operand_1 | operand_2                                       :
                                (   (opcode == `OP)     && (funct3 == `AND)     )   ?   operand_1 & operand_2                                       :
                                (   (opcode == `OP)     && (funct3 == `SR)      )   ?   shift_result                                                :
                                32'd0;
    
    assign  shift_direction =   (   (opcode == `OP_IMM) && (funct3 == `SLLI)    )   ?   `LEFT   :
                                (   (opcode == `OP_IMM) && (funct3 == `SRI)     )   ?   `RIGHT  :
                                (   (opcode == `OP)     && (funct3 == `SLL)     )   ?   `LEFT   :
                                (   (opcode == `OP)     && (funct3 == `SR)      )   ?   `RIGHT  :
                                1'b0;
    
    assign  shift_input     =   (   (opcode == `OP_IMM) && (funct3 == `SLLI)                            )   ?   operand_1           :
                                (   (opcode == `OP_IMM) && (funct3 == `SRI) && (funct7 == `LOGICAL)     )   ?   operand_1           :
                                (   (opcode == `OP_IMM) && (funct3 == `SRI) && (funct7 == `ARITHMETIC)  )   ?   $signed(operand_1)  :
                                (   (opcode == `OP)     && (funct3 == `SLL)                             )   ?   operand_1   :
                                (   (opcode == `OP)     && (funct3 == `SR) && (funct7 == `LOGICAL)      )   ?   operand_1           :
                                (   (opcode == `OP)     && (funct3 == `SR) && (funct7 == `ARITHMETIC)   )   ?   $signed(operand_1)  :
                                32'd0;

    assign  shift_amount    =   (   (opcode == `OP_IMM) && (funct3 == `SLLI)    )   ?   operand_2[4 : 0]   :
                                (   (opcode == `OP_IMM) && (funct3 == `SRI)     )   ?   operand_2[4 : 0]   :
                                (   (opcode == `OP)     && (funct3 == `SLL)     )   ?   operand_2[4 : 0]   :
                                (   (opcode == `OP)     && (funct3 == `SR)      )   ?   operand_2[4 : 0]   :
                                5'd0;
                                
    // ----------------------------------------- //
    // Arithmetical Instructions: ADDI, ADD, SUB //
    // ----------------------------------------- //
    
    // *** Implement the control systems required for your circuit ***
    assign  adder_enable    =   (   (opcode == `OP_IMM) && (funct3 == `ADDI)                    )   ?   `ENABLE :
                                (   (opcode == `OP) && (funct3 == `ADDSUB)                      )   ?   `ENABLE :
                                `DISABLE;
    
    assign  adder_C_in      =   (   (opcode == `OP_IMM) && (funct3 == `ADDI)                    )   ?   1'b0    :
                                (   (opcode == `OP) && (funct3 == `ADDSUB) && (funct7 == `ADD)  )   ?   1'b0    :
                                (   (opcode == `OP) && (funct3 == `ADDSUB) && (funct7 == `SUB)  )   ?   1'b1    :
                                1'b0;

    assign  adder_input_1   =   (   (opcode == `OP_IMM) && (funct3 == `ADDI)                    )   ?   operand_1    :
                                (   (opcode == `OP) && (funct3 == `ADDSUB) && (funct7 == `ADD)  )   ?   operand_1    :
                                (   (opcode == `OP) && (funct3 == `ADDSUB) && (funct7 == `SUB)  )   ?   operand_1    :
                                32'd0;

    assign  adder_input_2   =   (   (opcode == `OP_IMM) && (funct3 == `ADDI)                    )   ?   operand_2       :
                                (   (opcode == `OP) && (funct3 == `ADDSUB) && (funct7 == `ADD)  )   ?   operand_2       :
                                (   (opcode == `OP) && (funct3 == `ADDSUB) && (funct7 == `SUB)  )   ?   ~operand_2      :
                                32'd0;

    // CSR[0] = 0 时强制走精确路径；CSR[0] = 1 时再根据 CSR[2:1] 选择近似电路。
    // 其中 2'b10 被映射为 ATMR：三路加法 + 可配置投票器。
    assign approximate_mode = control_status_register[0];
    assign adder_circuit_select = control_status_register[2 : 1];
    assign atmr_lane_0_select = control_status_register[4 : 3];
    assign atmr_lane_1_select = control_status_register[6 : 5];
    assign atmr_lane_2_select = control_status_register[8 : 7];
    assign atmr_reference_select = control_status_register[10 : 9];
    assign atmr_strict_compare_only = control_status_register[11];
    assign atmr_segmented_voter_enable = control_status_register[12];
    // Final thesis experiments keep the segmented low-bit tolerance fixed at 8.
    assign atmr_low_agreement_threshold = 8'd8;
    assign atmr_threshold = control_status_register[23 : 16];
    assign atmr_csa_error_control = control_status_register[31 : 24];
    assign accurate_path_selected =
                            (!approximate_mode) ||
                            ((adder_circuit_select == ALU_CIRCUIT_CSA ) && (!GENERATE_CIRCUIT_1)) ||
                            ((adder_circuit_select == ALU_CIRCUIT_SETA) && (!GENERATE_CIRCUIT_2)) ||
                            ((adder_circuit_select == ALU_CIRCUIT_ATMR) && (!GENERATE_CIRCUIT_3)) ||
                            ((adder_circuit_select == ALU_CIRCUIT_OPT_SETA) && (!GENERATE_CIRCUIT_4));

    // 仅对当前选中的加法器送入有效输入，未选中的电路输入清零，减少无效翻转。
    assign accurate_enable = adder_enable && accurate_path_selected;
    assign approx_enable   = adder_enable && approximate_mode && (adder_circuit_select == ALU_CIRCUIT_CSA ) && GENERATE_CIRCUIT_1;
    assign seta_enable     = adder_enable && approximate_mode && (adder_circuit_select == ALU_CIRCUIT_SETA) && GENERATE_CIRCUIT_2;
    assign atmr_enable     = adder_enable && approximate_mode && (adder_circuit_select == ALU_CIRCUIT_ATMR) && GENERATE_CIRCUIT_3;
    assign opt_seta_enable = adder_enable && approximate_mode && (adder_circuit_select == ALU_CIRCUIT_OPT_SETA) && GENERATE_CIRCUIT_4;

    assign accurate_input_1 = accurate_enable ? adder_input_1 : 32'd0;
    assign accurate_input_2 = accurate_enable ? adder_input_2 : 32'd0;
    assign accurate_C_in    = accurate_enable ? adder_C_in    : 1'b0;

    assign approx_input_1       = approx_enable ? adder_input_1 : 32'd0;
    assign approx_input_2       = approx_enable ? adder_input_2 : 32'd0;
    assign approx_C_in          = approx_enable ? adder_C_in    : 1'b0;
    assign approx_error_control = approx_enable ? control_status_register[10 : 3] : 8'd0;

    assign seta_input_1      = seta_enable ? adder_input_1 : 32'd0;
    assign seta_input_2_base = seta_enable ? adder_input_2 : 32'd0;
    assign seta_carry_in     = seta_enable ? adder_C_in    : 1'b0;
    assign seta_input_2      = seta_input_2_base + {31'd0, seta_carry_in};

    assign opt_seta_input_1      = opt_seta_enable ? adder_input_1 : 32'd0;
    assign opt_seta_input_2_base = opt_seta_enable ? adder_input_2 : 32'd0;
    assign opt_seta_carry_in     = opt_seta_enable ? adder_C_in    : 1'b0;
    assign opt_seta_input_2      = opt_seta_input_2_base + {31'd0, opt_seta_carry_in};

    assign adder_result =   accurate_path_selected ? accurate_result :
                            (adder_circuit_select == ALU_CIRCUIT_CSA ) ? approx_result :
                            (adder_circuit_select == ALU_CIRCUIT_SETA) ? seta_result   :
                            (adder_circuit_select == ALU_CIRCUIT_ATMR) ? atmr_result   :
                            (adder_circuit_select == ALU_CIRCUIT_OPT_SETA) ? opt_seta_result :
                            accurate_result;

    // Instantiation of Barrel Shifter circuit
    // ---------------------------------------
    Barrel_Shifter alu_shifter_circuit
    (
        .input_value    (   shift_input     ),
        .shift_amount   (   shift_amount    ),
        .direction      (   shift_direction ),
        .result         (   shift_result    )
    );
    // ---------------------------------------
    // End of Barrel Shifter instantiation

    // *** Instantiate your adder circuit here ***
    // Please instantiate your adder module according to the guidelines and naming conventions of phoeniX
    // --------------------------------------------------------------------------------------------------
    accurate_adder
    #(
        .WIDTH(32)
    )
    accurate_adder_circuit
    (
        .a      (   accurate_input_1 ),
        .b      (   accurate_input_2 ),
        .c_in   (   accurate_C_in    ),
        .sum    (   accurate_result  )
    );

    generate 
        if (GENERATE_CIRCUIT_1)
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_1
            // Circuit 1 (default) instantiation
            //----------------------------------
            approx_adder
            #(
                .WIDTH(32),
                .APPROX_WIDTH(8)
            )
            approx_adder_circuit
            (
                .er     (   approx_error_control    ),
                .a      (   approx_input_1          ),
                .b      (   approx_input_2          ),
                .c_in   (   approx_C_in             ),
                .sum    (   approx_result           )
            );
            //----------------------------------
            // End of Circuit 1 instantiation
        end
        else
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_1_Disabled
            assign approx_result = 32'd0;
        end
        if (GENERATE_CIRCUIT_2)
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2
            // Circuit 2 instantiation
            //-------------------------------
`ifdef USE_SETA_HF_SEARCH
            // Optional search-report-aligned SETA-HF-Search / SETA-HF-Z6
            // variant. It is disabled by default so the original SETA path is
            // preserved unless the macro is explicitly enabled at compile time.
            seta_adder_aw8_t7_half_fill_search
            seta_adder_circuit
            (
                .a      (   seta_input_1      ),
                .b      (   seta_input_2_base ),
                .cin    (   seta_carry_in     ),
                .sum    (   seta_result       ),
                .cout   (                     )
            );
`elsif USE_SETA_AW8_T7_HALF_FILL
            // Optional fixed-structure SETA engineering variant used for the
            // paper-side AW8_T7_half_fill study. It is disabled by default so
            // the repository keeps the original SETA path unless the macro is
            // explicitly enabled at compile time.
            seta_adder_aw8_t7_half_fill
            seta_adder_circuit
            (
                .a      (   seta_input_1      ),
                .b      (   seta_input_2_base ),
                .cin    (   seta_carry_in     ),
                .sum    (   seta_result       ),
                .cout   (                     )
            );
`else
            seta_adder
            #(
                .WIDTH(32),
                .APPROX_WIDTH(8),
                .TRIGGER_BIT(SETA_TRIGGER_BIT)
            )
            seta_adder_circuit
            (
                .a      (   seta_input_1 ),
                .b      (   seta_input_2 ),
                .sum    (   seta_result  )
            );
`endif
            //-------------------------------
            // End of Circuit 2 instantiation
        end
        else
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_2_Disabled
            assign seta_result = 32'd0;
        end
        if (GENERATE_CIRCUIT_3)
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3
            // Circuit 3 instantiation
            //-------------------------------
            atmr_adder_lane
            #(
                .WIDTH(32),
                .APPROX_WIDTH(8),
                .ENABLE_CSA(GENERATE_CIRCUIT_1),
                .ENABLE_SETA(GENERATE_CIRCUIT_2),
                .SETA_TRIGGER_BIT(SETA_TRIGGER_BIT)
            )
            atmr_lane_0_circuit
            (
                .enable              (   atmr_enable                 ),
                .lane_select         (   atmr_lane_0_select          ),
                .csa_error_control   (   atmr_csa_error_control      ),
                .input_a             (   adder_input_1               ),
                .input_b             (   adder_input_2               ),
                .c_in                (   adder_C_in                  ),
                .lane_result         (   atmr_lane_0_result          ),
                .lane_uses_accurate  (   atmr_lane_0_uses_accurate   )
            );

            atmr_adder_lane
            #(
                .WIDTH(32),
                .APPROX_WIDTH(8),
                .ENABLE_CSA(GENERATE_CIRCUIT_1),
                .ENABLE_SETA(GENERATE_CIRCUIT_2),
                .SETA_TRIGGER_BIT(SETA_TRIGGER_BIT)
            )
            atmr_lane_1_circuit
            (
                .enable              (   atmr_enable                 ),
                .lane_select         (   atmr_lane_1_select          ),
                .csa_error_control   (   atmr_csa_error_control      ),
                .input_a             (   adder_input_1               ),
                .input_b             (   adder_input_2               ),
                .c_in                (   adder_C_in                  ),
                .lane_result         (   atmr_lane_1_result          ),
                .lane_uses_accurate  (   atmr_lane_1_uses_accurate   )
            );

            atmr_adder_lane
            #(
                .WIDTH(32),
                .APPROX_WIDTH(8),
                .ENABLE_CSA(GENERATE_CIRCUIT_1),
                .ENABLE_SETA(GENERATE_CIRCUIT_2),
                .SETA_TRIGGER_BIT(SETA_TRIGGER_BIT)
            )
            atmr_lane_2_circuit
            (
                .enable              (   atmr_enable                 ),
                .lane_select         (   atmr_lane_2_select          ),
                .csa_error_control   (   atmr_csa_error_control      ),
                .input_a             (   adder_input_1               ),
                .input_b             (   adder_input_2               ),
                .c_in                (   adder_C_in                  ),
                .lane_result         (   atmr_lane_2_result          ),
                .lane_uses_accurate  (   atmr_lane_2_uses_accurate   )
            );

`ifdef USE_SEGMENTED_ET_VOTER
            atmr_segmented_et_voter_wrapper
            #(
                .WIDTH(32),
                .LOW_WIDTH(8)
            )
            atmr_voter_circuit
            (
                .lane_0_result           (   atmr_lane_0_result          ),
                .lane_1_result           (   atmr_lane_1_result          ),
                .lane_2_result           (   atmr_lane_2_result          ),
                .lane_0_uses_accurate    (   atmr_lane_0_uses_accurate   ),
                .lane_1_uses_accurate    (   atmr_lane_1_uses_accurate   ),
                .lane_2_uses_accurate    (   atmr_lane_2_uses_accurate   ),
                .reference_select        (   atmr_reference_select       ),
                .strict_compare_only     (   atmr_strict_compare_only    ),
                .agreement_threshold     (   atmr_threshold              ),
                .segmented_voter_enable  (   atmr_segmented_voter_enable ),
                .low_agreement_threshold (   atmr_low_agreement_threshold),
                .vote_result             (   atmr_result                 ),
                .decision_type           (   atmr_voter_decision_type    ),
                .high_equal_01           (   atmr_voter_high_equal_01    ),
                .high_equal_02           (   atmr_voter_high_equal_02    ),
                .high_equal_12           (   atmr_voter_high_equal_12    ),
                .low_diff_01             (   atmr_voter_low_diff_01      ),
                .low_diff_02             (   atmr_voter_low_diff_02      ),
                .low_diff_12             (   atmr_voter_low_diff_12      ),
                .seg_agree_01            (   atmr_voter_seg_agree_01     ),
                .seg_agree_02            (   atmr_voter_seg_agree_02     ),
                .seg_agree_12            (   atmr_voter_seg_agree_12     ),
                .fault_flag              (                               ),
                .exact_lane_outlier      (                               ),
                .boundary_12             (                               )
            );
`else
            atmr_majority_voter
            #(
                .WIDTH(32),
                .SEGMENTED_LIGHT_WRAP_ENABLE(ATMR_SEGMENTED_LIGHT_WRAP_ENABLE)
            )
            atmr_voter_circuit
            (
                .lane_0_result           (   atmr_lane_0_result          ),
                .lane_1_result           (   atmr_lane_1_result          ),
                .lane_2_result           (   atmr_lane_2_result          ),
                .lane_0_uses_accurate    (   atmr_lane_0_uses_accurate   ),
                .lane_1_uses_accurate    (   atmr_lane_1_uses_accurate   ),
                .lane_2_uses_accurate    (   atmr_lane_2_uses_accurate   ),
                .reference_select        (   atmr_reference_select       ),
                .strict_compare_only     (   atmr_strict_compare_only    ),
                .agreement_threshold     (   atmr_threshold              ),
                .segmented_voter_enable  (   atmr_segmented_voter_enable ),
                .low_agreement_threshold (   atmr_low_agreement_threshold),
                .vote_result             (   atmr_result                 ),
                .decision_type           (   atmr_voter_decision_type    ),
                .high_equal_01           (   atmr_voter_high_equal_01    ),
                .high_equal_02           (   atmr_voter_high_equal_02    ),
                .high_equal_12           (   atmr_voter_high_equal_12    ),
                .low_diff_01             (   atmr_voter_low_diff_01      ),
                .low_diff_02             (   atmr_voter_low_diff_02      ),
                .low_diff_12             (   atmr_voter_low_diff_12      ),
                .seg_agree_01            (   atmr_voter_seg_agree_01     ),
                .seg_agree_02            (   atmr_voter_seg_agree_02     ),
                .seg_agree_12            (   atmr_voter_seg_agree_12     )
            );
`endif
            //-------------------------------
            // End of Circuit 3 instantiation
        end
        else
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_3_Disabled
            assign atmr_lane_0_result = 32'd0;
            assign atmr_lane_1_result = 32'd0;
            assign atmr_lane_2_result = 32'd0;
            assign atmr_result = 32'd0;
            assign atmr_lane_0_uses_accurate = 1'b0;
            assign atmr_lane_1_uses_accurate = 1'b0;
            assign atmr_lane_2_uses_accurate = 1'b0;
            assign atmr_voter_decision_type = 3'd0;
            assign atmr_voter_high_equal_01 = 1'b0;
            assign atmr_voter_high_equal_02 = 1'b0;
            assign atmr_voter_high_equal_12 = 1'b0;
            assign atmr_voter_low_diff_01 = 8'd0;
            assign atmr_voter_low_diff_02 = 8'd0;
            assign atmr_voter_low_diff_12 = 8'd0;
            assign atmr_voter_seg_agree_01 = 1'b0;
            assign atmr_voter_seg_agree_02 = 1'b0;
            assign atmr_voter_seg_agree_12 = 1'b0;
        end
        if (GENERATE_CIRCUIT_4)
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_4
            // Circuit 4 instantiation
            //-------------------------------
            seta_adder_optimized
            #(
                .WIDTH(32),
                .APPROX_WIDTH(OPT_SETA_APPROX_WIDTH),
                .TRIGGER_BIT(OPT_SETA_TRIGGER_BIT),
                .FILL_MODE(OPT_SETA_FILL_MODE),
                .XOR_WIDTH(OPT_SETA_XOR_WIDTH),
                .COMPENSATION(OPT_SETA_COMPENSATION)
            )
            optimized_seta_adder_circuit
            (
                .a      (   opt_seta_input_1 ),
                .b      (   opt_seta_input_2 ),
                .sum    (   opt_seta_result  )
            );
            //-------------------------------
            // End of Circuit 4 instantiation
        end
        else
        begin : Arithmetic_Logic_Unit_Adder_Circuit_Generate_Block_4_Disabled
            assign opt_seta_result = 32'd0;
        end
    endgenerate
    // --------------------------------------------------------------------------------------------------
    // *** End of adder module instantiation ***
endmodule

module Barrel_Shifter
(
    input   wire [31 : 0]   input_value, 
    input   wire [ 4 : 0]   shift_amount,
    input   wire            direction,  // direction = 1 : RIGHT, direction = 0 : LEFT

    output  wire [31 : 0]   result 
);

    wire [31 : 0] shift_mux_0; 
    wire [31 : 0] shift_mux_1; 
    wire [31 : 0] shift_mux_2; 
    wire [31 : 0] shift_mux_3; 
    wire [31 : 0] shift_mux_4; 
    wire [31 : 0] reversed;
     
    // reverse -> shift right -> then reverse again
    Reverser_Circuit #(.N(32)) RC1 (input_value, direction, reversed);

    // Stage 0: shift 0 or 1 bit
    assign shift_mux_0 = shift_amount[0] ? {1'b0,  reversed[31 : 1]} : reversed;
    // Stage 1: shift 0 or 2 bits 
    assign shift_mux_1 = shift_amount[1] ? {2'b0,  shift_mux_0[31 : 2]} : shift_mux_0;
    // Stage 2: shift 0 or 4 bits 
    assign shift_mux_2 = shift_amount[2] ? {4'b0,  shift_mux_1[31 : 4]} : shift_mux_1;
    // Stage 3: shift 0 or 8 bits 
    assign shift_mux_3 = shift_amount[3] ? {8'b0,  shift_mux_2[31 : 8]} : shift_mux_2;
    // Stage 4: shift 0 or 16 bits 
    assign shift_mux_4 = shift_amount[4] ? {16'b0, shift_mux_3[31 : 16]} : shift_mux_3;

    // Reverse again 
    Reverser_Circuit #(.N(32)) RC2 (shift_mux_4, direction, result);
endmodule

module Reverser_Circuit
#(
    parameter N = 32
)
(
    input   wire [N - 1 : 0]    input_value, 
    input   wire                enable, 
    output  wire [N - 1 : 0]    reversed_value
);

    wire [N - 1 : 0] temp;
    
    genvar i;
    generate    
        for (i = 0 ; i <= N - 1 ; i = i + 1)
        begin : Reverser_Circuit_Generate_Block
            assign temp[i] = input_value[N - 1 - i];
        end
    endgenerate
    // enable = 1 (RIGHT) -> reverse module does nothing 
    // enable = 0 (LEFT)  -> result = temp (reversed)
    assign reversed_value = enable ? input_value : temp;
endmodule

// Add your custom adder circuit here ***
// Please create your adder module according to the guidelines and naming conventions of phoeniX
// --------------------------------------------------------------------------------------------------
module accurate_adder
#(
    parameter WIDTH = 32
)
(
    input   wire [WIDTH - 1 : 0]    a,
    input   wire [WIDTH - 1 : 0]    b,
    input   wire                    c_in,

    output  wire [WIDTH - 1 : 0]    sum
);

    assign sum = a + b + {{(WIDTH - 1){1'b0}}, c_in};
endmodule

module approx_adder
#(
    parameter WIDTH = 32,
    parameter APPROX_WIDTH = 8
)
(
    input   wire [APPROX_WIDTH - 1 : 0]  er,
    input   wire [WIDTH - 1 : 0]         a,
    input   wire [WIDTH - 1 : 0]         b,
    input   wire                         c_in,

    output  wire [WIDTH - 1 : 0]         sum
);

    Approximate_Accuracy_Controllable_Adder
    #(
        .LEN( WIDTH        ),
        .APX_LEN(APPROX_WIDTH)
    )
    approximate_accuracy_controllable_adder
    (
        .Er     (   er      ),
        .A      (   a       ),
        .B      (   b       ),
        .C_in   (   c_in    ),
        .Sum    (   sum     ),
        .C_out  (           )
    );
endmodule

module seta_adder
#(
    parameter WIDTH = 32,
    parameter APPROX_WIDTH = 8,
    parameter TRIGGER_BIT = 7
)
(
    input   wire [WIDTH - 1 : 0]    a,
    input   wire [WIDTH - 1 : 0]    b,

    output  wire [WIDTH - 1 : 0]    sum
);

    wire [APPROX_WIDTH - 1 : 0] pair_detect;
    wire [APPROX_WIDTH - 1 : 0] lower_fill_mask;
    wire                        trigger_pair_detect;
    wire                        carry_estimate;

    initial
    begin
        if (TRIGGER_BIT >= APPROX_WIDTH)
        begin
            $display("ERROR: seta_adder TRIGGER_BIT (%0d) must be smaller than APPROX_WIDTH (%0d).",
                     TRIGGER_BIT,
                     APPROX_WIDTH);
            $finish;
        end
    end

    assign pair_detect = a[APPROX_WIDTH - 1 : 0] & b[APPROX_WIDTH - 1 : 0];

    // 论文中的 SETA 只检查一个选定触发位 i。
    // 本仓库按论文对 i = 3..7 的系统性分析，采用 PNP 最优的最终设计点 i = 7。
    assign trigger_pair_detect = pair_detect[TRIGGER_BIT];

    // 触发位的 AND 检测结果作为高位精确区的简化进位估计。
    assign carry_estimate = trigger_pair_detect;

    genvar seta_bit_index;
    generate
        for (seta_bit_index = 0; seta_bit_index < APPROX_WIDTH; seta_bit_index = seta_bit_index + 1)
        begin : seta_approximate_part_generate_block
            if (seta_bit_index < TRIGGER_BIT)
            begin : seta_lower_fill_mask_generate_block
                // 仅当选定触发位 i 满足 A[i] = B[i] = 1 时，更低位才统一灌成 1。
                assign lower_fill_mask[seta_bit_index] = trigger_pair_detect;
            end
            else
            begin : seta_top_approximate_bit
                assign lower_fill_mask[seta_bit_index] = 1'b0;
            end

            // 低位近似区：默认使用 OR；若触发位检测到 A=B=1，则更低位被灌成 1。
            assign sum[seta_bit_index] = (a[seta_bit_index] | b[seta_bit_index]) | lower_fill_mask[seta_bit_index];
        end

        if (WIDTH > APPROX_WIDTH)
        begin : seta_exact_part_generate_block
            // 高位精确区：使用精确加法，并接收来自近似区边界的简化进位估计。
            assign sum[WIDTH - 1 : APPROX_WIDTH] =
                a[WIDTH - 1 : APPROX_WIDTH] +
                b[WIDTH - 1 : APPROX_WIDTH] +
                carry_estimate;
        end
    endgenerate
endmodule

module atmr_adder_lane
#(
    parameter WIDTH = 32,
    parameter APPROX_WIDTH = 8,
    parameter ENABLE_CSA = 1,
    parameter ENABLE_SETA = 1,
    parameter SETA_TRIGGER_BIT = 7
)
(
    input   wire                    enable,
    input   wire [1  : 0]           lane_select,
    input   wire [7  : 0]           csa_error_control,
    input   wire [WIDTH - 1 : 0]    input_a,
    input   wire [WIDTH - 1 : 0]    input_b,
    input   wire                    c_in,

    output  wire [WIDTH - 1 : 0]    lane_result,
    output  wire                    lane_uses_accurate
);

    localparam [1 : 0] ATMR_LANE_ACCURATE = 2'b00;
    localparam [1 : 0] ATMR_LANE_CSA      = 2'b01;
    localparam [1 : 0] ATMR_LANE_SETA     = 2'b10;

    wire accurate_selected;
    wire csa_selected;
    wire seta_selected;

    wire [WIDTH - 1 : 0] accurate_input_a;
    wire [WIDTH - 1 : 0] accurate_input_b;
    wire                 accurate_c_in;
    wire [WIDTH - 1 : 0] accurate_result;

    wire [WIDTH - 1 : 0] csa_input_a;
    wire [WIDTH - 1 : 0] csa_input_b;
    wire                 csa_c_in;
    wire [WIDTH - 1 : 0] csa_result;

    wire [WIDTH - 1 : 0] seta_input_a;
    wire [WIDTH - 1 : 0] seta_input_b_base;
    wire [WIDTH - 1 : 0] seta_input_b;
    wire                 seta_c_in;
    wire [WIDTH - 1 : 0] seta_result;

    assign accurate_selected =
                            (!enable) ||
                            (lane_select == ATMR_LANE_ACCURATE) ||
                            ((lane_select == ATMR_LANE_CSA ) && (!ENABLE_CSA )) ||
                            ((lane_select == ATMR_LANE_SETA) && (!ENABLE_SETA)) ||
                            (lane_select == 2'b11);
    assign csa_selected = enable && (lane_select == ATMR_LANE_CSA ) && ENABLE_CSA;
    assign seta_selected = enable && (lane_select == ATMR_LANE_SETA) && ENABLE_SETA;

    assign lane_uses_accurate = enable && accurate_selected;

    assign accurate_input_a = accurate_selected ? input_a : {WIDTH{1'b0}};
    assign accurate_input_b = accurate_selected ? input_b : {WIDTH{1'b0}};
    assign accurate_c_in    = accurate_selected ? c_in    : 1'b0;

    assign csa_input_a = csa_selected ? input_a : {WIDTH{1'b0}};
    assign csa_input_b = csa_selected ? input_b : {WIDTH{1'b0}};
    assign csa_c_in    = csa_selected ? c_in    : 1'b0;

    assign seta_input_a      = seta_selected ? input_a : {WIDTH{1'b0}};
    assign seta_input_b_base = seta_selected ? input_b : {WIDTH{1'b0}};
    assign seta_c_in         = seta_selected ? c_in    : 1'b0;
    assign seta_input_b      = seta_input_b_base + {{(WIDTH - 1){1'b0}}, seta_c_in};

    accurate_adder
    #(
        .WIDTH(WIDTH)
    )
    atmr_lane_accurate_adder_circuit
    (
        .a      (   accurate_input_a ),
        .b      (   accurate_input_b ),
        .c_in   (   accurate_c_in    ),
        .sum    (   accurate_result  )
    );

    generate
        if (ENABLE_CSA)
        begin : atmr_lane_csa_generate_block
            approx_adder
            #(
                .WIDTH(WIDTH),
                .APPROX_WIDTH(APPROX_WIDTH)
            )
            atmr_lane_csa_adder_circuit
            (
                .er     (   csa_error_control    ),
                .a      (   csa_input_a          ),
                .b      (   csa_input_b          ),
                .c_in   (   csa_c_in             ),
                .sum    (   csa_result           )
            );
        end
        else
        begin : atmr_lane_csa_generate_block_disabled
            assign csa_result = {WIDTH{1'b0}};
        end

        if (ENABLE_SETA)
        begin : atmr_lane_seta_generate_block
            seta_adder
            #(
                .WIDTH(WIDTH),
                .APPROX_WIDTH(APPROX_WIDTH),
                .TRIGGER_BIT(SETA_TRIGGER_BIT)
            )
            atmr_lane_seta_adder_circuit
            (
                .a      (   seta_input_a ),
                .b      (   seta_input_b ),
                .sum    (   seta_result  )
            );
        end
        else
        begin : atmr_lane_seta_generate_block_disabled
            assign seta_result = {WIDTH{1'b0}};
        end
    endgenerate

    assign lane_result =   accurate_selected ? accurate_result :
                           csa_selected      ? csa_result      :
                                               seta_result;
endmodule

module atmr_majority_voter
#(
    parameter WIDTH = 32,
    parameter SEGMENTED_LIGHT_WRAP_ENABLE = 1'b0
)
(
    input   wire [WIDTH - 1 : 0]    lane_0_result,
    input   wire [WIDTH - 1 : 0]    lane_1_result,
    input   wire [WIDTH - 1 : 0]    lane_2_result,
    input   wire                    lane_0_uses_accurate,
    input   wire                    lane_1_uses_accurate,
    input   wire                    lane_2_uses_accurate,
    input   wire [1  : 0]           reference_select,
    input   wire                    strict_compare_only,
    input   wire [7  : 0]           agreement_threshold,
    input   wire                    segmented_voter_enable,
    input   wire [7  : 0]           low_agreement_threshold,

    output  wire [WIDTH - 1 : 0]    vote_result,
    output  wire [2  : 0]           decision_type,
    output  wire                    high_equal_01,
    output  wire                    high_equal_02,
    output  wire                    high_equal_12,
    output  wire [7  : 0]           low_diff_01,
    output  wire [7  : 0]           low_diff_02,
    output  wire [7  : 0]           low_diff_12,
    output  wire                    seg_agree_01,
    output  wire                    seg_agree_02,
    output  wire                    seg_agree_12
);

    localparam [2 : 0] VOTER_DECISION_EXACT_MAJORITY                 = 3'd0;
    localparam [2 : 0] VOTER_DECISION_STRICT_REFERENCE_FALLBACK      = 3'd1;
    localparam [2 : 0] VOTER_DECISION_FULL_REFERENCE_AGREEMENT       = 3'd2;
    localparam [2 : 0] VOTER_DECISION_FULL_MEDIAN_FALLBACK           = 3'd3;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT  = 3'd4;
    localparam [2 : 0] VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK      = 3'd5;
    localparam [2 : 0] VOTER_DECISION_ACCURATE_LANE_FALLBACK         = 3'd6;
    localparam [2 : 0] VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK         = 3'd7;
    localparam integer HIGH_WIDTH = WIDTH - 8;

    function [WIDTH : 0] signed_abs_diff;
        input [WIDTH - 1 : 0] lhs;
        input [WIDTH - 1 : 0] rhs;
        reg signed [WIDTH : 0] lhs_ext;
        reg signed [WIDTH : 0] rhs_ext;
        reg signed [WIDTH : 0] delta;
        begin
            lhs_ext = {lhs[WIDTH - 1], lhs};
            rhs_ext = {rhs[WIDTH - 1], rhs};
            delta = lhs_ext - rhs_ext;
            signed_abs_diff = delta[WIDTH] ? -delta : delta;
        end
    endfunction

    function [7 : 0] unsigned_abs_diff8;
        input [7 : 0] lhs;
        input [7 : 0] rhs;
        begin
            unsigned_abs_diff8 = (lhs >= rhs) ? (lhs - rhs) : (rhs - lhs);
        end
    endfunction

    function [8 : 0] unsigned_wrap_diff8;
        input [7 : 0] raw_diff;
        begin
            unsigned_wrap_diff8 = (raw_diff == 8'd0) ? 9'd0 : (9'd256 - {1'b0, raw_diff});
        end
    endfunction

    function [WIDTH - 1 : 0] signed_median3;
        input [WIDTH - 1 : 0] value_a;
        input [WIDTH - 1 : 0] value_b;
        input [WIDTH - 1 : 0] value_c;
        begin
            if ((($signed(value_a) <= $signed(value_b)) && ($signed(value_b) <= $signed(value_c))) ||
                (($signed(value_c) <= $signed(value_b)) && ($signed(value_b) <= $signed(value_a))))
                signed_median3 = value_b;
            else if ((($signed(value_b) <= $signed(value_a)) && ($signed(value_a) <= $signed(value_c))) ||
                     (($signed(value_c) <= $signed(value_a)) && ($signed(value_a) <= $signed(value_b))))
                signed_median3 = value_a;
            else
                signed_median3 = value_c;
        end
    endfunction

    wire exact_majority_01;
    wire exact_majority_02;
    wire exact_majority_12;
    wire exact_majority_hit;
    wire [WIDTH - 1 : 0] exact_majority_result;

    wire [WIDTH : 0] diff_01;
    wire [WIDTH : 0] diff_02;
    wire [WIDTH : 0] diff_12;
    wire [WIDTH : 0] threshold_ext;

    wire agree_01;
    wire agree_02;
    wire agree_12;
    wire any_pair_agrees;
    wire effective_agree_01;
    wire effective_agree_02;
    wire effective_agree_12;
    wire effective_any_pair_agrees;
    wire seg_agree_original_01;
    wire seg_agree_original_02;
    wire seg_agree_original_12;
    wire seg_agree_light_01;
    wire seg_agree_light_02;
    wire seg_agree_light_12;

    wire [HIGH_WIDTH - 1 : 0] high_part_0;
    wire [HIGH_WIDTH - 1 : 0] high_part_1;
    wire [HIGH_WIDTH - 1 : 0] high_part_2;
    wire [HIGH_WIDTH - 1 : 0] high_one;
    wire [HIGH_WIDTH - 1 : 0] high_max;
    wire high_0_eq_high_1_plus_1;
    wire high_1_eq_high_0_plus_1;
    wire high_0_eq_high_2_plus_1;
    wire high_2_eq_high_0_plus_1;
    wire high_1_eq_high_2_plus_1;
    wire high_2_eq_high_1_plus_1;
    wire high_adjacent_01;
    wire high_adjacent_02;
    wire high_adjacent_12;
    wire [8 : 0] low_diff_wrap_01;
    wire [8 : 0] low_diff_wrap_02;
    wire [8 : 0] low_diff_wrap_12;
    wire [7 : 0] low_boundary_high;
    wire low_0_near_zero;
    wire low_1_near_zero;
    wire low_2_near_zero;
    wire low_0_near_boundary;
    wire low_1_near_boundary;
    wire low_2_near_boundary;
    wire boundary_direction_ok_01;
    wire boundary_direction_ok_02;
    wire boundary_direction_ok_12;

    wire any_accurate_lane;
    wire single_exact_lane_0;
    wire single_exact_lane_1;
    wire single_exact_lane_2;
    wire [1 : 0] auto_reference_index;
    wire [1 : 0] effective_reference_index;
    wire [WIDTH - 1 : 0] reference_result;
    wire [WIDTH - 1 : 0] accurate_fallback_result;
    wire reference_pair_agrees;
    wire segmented_reference_pair_agrees;
    wire effective_reference_pair_agrees;
    wire [WIDTH - 1 : 0] median_result;
    wire exact_lane_outlier_internal;
    wire reference_lane_is_exact_outlier;

    assign exact_majority_01 = (lane_0_result == lane_1_result);
    assign exact_majority_02 = (lane_0_result == lane_2_result);
    assign exact_majority_12 = (lane_1_result == lane_2_result);
    assign exact_majority_hit = exact_majority_01 || exact_majority_02 || exact_majority_12;
    assign exact_majority_result = (exact_majority_01 || exact_majority_02) ? lane_0_result : lane_1_result;

    assign diff_01 = signed_abs_diff(lane_0_result, lane_1_result);
    assign diff_02 = signed_abs_diff(lane_0_result, lane_2_result);
    assign diff_12 = signed_abs_diff(lane_1_result, lane_2_result);
    assign threshold_ext = {{(WIDTH - 7){1'b0}}, agreement_threshold};

    assign agree_01 = diff_01 <= threshold_ext;
    assign agree_02 = diff_02 <= threshold_ext;
    assign agree_12 = diff_12 <= threshold_ext;
    assign any_pair_agrees = agree_01 || agree_02 || agree_12;

    assign high_equal_01 = (lane_0_result[WIDTH - 1 : 8] == lane_1_result[WIDTH - 1 : 8]);
    assign high_equal_02 = (lane_0_result[WIDTH - 1 : 8] == lane_2_result[WIDTH - 1 : 8]);
    assign high_equal_12 = (lane_1_result[WIDTH - 1 : 8] == lane_2_result[WIDTH - 1 : 8]);

    assign low_diff_01 = unsigned_abs_diff8(lane_0_result[7 : 0], lane_1_result[7 : 0]);
    assign low_diff_02 = unsigned_abs_diff8(lane_0_result[7 : 0], lane_2_result[7 : 0]);
    assign low_diff_12 = unsigned_abs_diff8(lane_1_result[7 : 0], lane_2_result[7 : 0]);

    assign high_part_0 = lane_0_result[WIDTH - 1 : 8];
    assign high_part_1 = lane_1_result[WIDTH - 1 : 8];
    assign high_part_2 = lane_2_result[WIDTH - 1 : 8];
    assign high_one = {{(HIGH_WIDTH - 1){1'b0}}, 1'b1};
    assign high_max = {HIGH_WIDTH{1'b1}};

    assign high_0_eq_high_1_plus_1 = (high_part_1 != high_max) && (high_part_0 == (high_part_1 + high_one));
    assign high_1_eq_high_0_plus_1 = (high_part_0 != high_max) && (high_part_1 == (high_part_0 + high_one));
    assign high_0_eq_high_2_plus_1 = (high_part_2 != high_max) && (high_part_0 == (high_part_2 + high_one));
    assign high_2_eq_high_0_plus_1 = (high_part_0 != high_max) && (high_part_2 == (high_part_0 + high_one));
    assign high_1_eq_high_2_plus_1 = (high_part_2 != high_max) && (high_part_1 == (high_part_2 + high_one));
    assign high_2_eq_high_1_plus_1 = (high_part_1 != high_max) && (high_part_2 == (high_part_1 + high_one));

    assign high_adjacent_01 = high_0_eq_high_1_plus_1 || high_1_eq_high_0_plus_1;
    assign high_adjacent_02 = high_0_eq_high_2_plus_1 || high_2_eq_high_0_plus_1;
    assign high_adjacent_12 = high_1_eq_high_2_plus_1 || high_2_eq_high_1_plus_1;

    assign low_diff_wrap_01 = unsigned_wrap_diff8(low_diff_01);
    assign low_diff_wrap_02 = unsigned_wrap_diff8(low_diff_02);
    assign low_diff_wrap_12 = unsigned_wrap_diff8(low_diff_12);

    assign low_boundary_high = 8'hFF - low_agreement_threshold;
    assign low_0_near_zero = lane_0_result[7 : 0] <= low_agreement_threshold;
    assign low_1_near_zero = lane_1_result[7 : 0] <= low_agreement_threshold;
    assign low_2_near_zero = lane_2_result[7 : 0] <= low_agreement_threshold;
    assign low_0_near_boundary = lane_0_result[7 : 0] >= low_boundary_high;
    assign low_1_near_boundary = lane_1_result[7 : 0] >= low_boundary_high;
    assign low_2_near_boundary = lane_2_result[7 : 0] >= low_boundary_high;

    assign boundary_direction_ok_01 = (high_0_eq_high_1_plus_1 && low_0_near_zero && low_1_near_boundary) ||
                                      (high_1_eq_high_0_plus_1 && low_1_near_zero && low_0_near_boundary);
    assign boundary_direction_ok_02 = (high_0_eq_high_2_plus_1 && low_0_near_zero && low_2_near_boundary) ||
                                      (high_2_eq_high_0_plus_1 && low_2_near_zero && low_0_near_boundary);
    assign boundary_direction_ok_12 = (high_1_eq_high_2_plus_1 && low_1_near_zero && low_2_near_boundary) ||
                                      (high_2_eq_high_1_plus_1 && low_2_near_zero && low_1_near_boundary);

    assign seg_agree_original_01 = high_equal_01 && (low_diff_01 <= low_agreement_threshold);
    assign seg_agree_original_02 = high_equal_02 && (low_diff_02 <= low_agreement_threshold);
    assign seg_agree_original_12 = high_equal_12 && (low_diff_12 <= low_agreement_threshold);

    assign seg_agree_light_01 = seg_agree_original_01 ||
                                (high_adjacent_01 && (low_diff_wrap_01 <= {1'b0, low_agreement_threshold}) && boundary_direction_ok_01);
    assign seg_agree_light_02 = seg_agree_original_02 ||
                                (high_adjacent_02 && (low_diff_wrap_02 <= {1'b0, low_agreement_threshold}) && boundary_direction_ok_02);
    assign seg_agree_light_12 = seg_agree_original_12 ||
                                (high_adjacent_12 && (low_diff_wrap_12 <= {1'b0, low_agreement_threshold}) && boundary_direction_ok_12);

    assign seg_agree_01 = SEGMENTED_LIGHT_WRAP_ENABLE ? seg_agree_light_01 : seg_agree_original_01;
    assign seg_agree_02 = SEGMENTED_LIGHT_WRAP_ENABLE ? seg_agree_light_02 : seg_agree_original_02;
    assign seg_agree_12 = SEGMENTED_LIGHT_WRAP_ENABLE ? seg_agree_light_12 : seg_agree_original_12;

    assign effective_agree_01 = segmented_voter_enable ? seg_agree_01 : agree_01;
    assign effective_agree_02 = segmented_voter_enable ? seg_agree_02 : agree_02;
    assign effective_agree_12 = segmented_voter_enable ? seg_agree_12 : agree_12;
    assign effective_any_pair_agrees = effective_agree_01 || effective_agree_02 || effective_agree_12;

    assign any_accurate_lane = lane_0_uses_accurate || lane_1_uses_accurate || lane_2_uses_accurate;
    assign single_exact_lane_0 = lane_0_uses_accurate && !lane_1_uses_accurate && !lane_2_uses_accurate;
    assign single_exact_lane_1 = !lane_0_uses_accurate && lane_1_uses_accurate && !lane_2_uses_accurate;
    assign single_exact_lane_2 = !lane_0_uses_accurate && !lane_1_uses_accurate && lane_2_uses_accurate;
    assign auto_reference_index = lane_0_uses_accurate ? 2'd0 :
                                  lane_1_uses_accurate ? 2'd1 :
                                  lane_2_uses_accurate ? 2'd2 :
                                                          2'd0;
    assign effective_reference_index = (reference_select == 2'b11) ? auto_reference_index : reference_select;

    assign reference_result = (effective_reference_index == 2'd1) ? lane_1_result :
                              (effective_reference_index == 2'd2) ? lane_2_result :
                                                                     lane_0_result;

    assign accurate_fallback_result = lane_0_uses_accurate ? lane_0_result :
                                      lane_1_uses_accurate ? lane_1_result :
                                      lane_2_uses_accurate ? lane_2_result :
                                                              reference_result;

    assign reference_pair_agrees = (effective_reference_index == 2'd1) ? (agree_01 || agree_12) :
                                   (effective_reference_index == 2'd2) ? (agree_02 || agree_12) :
                                                                          (agree_01 || agree_02);
    assign segmented_reference_pair_agrees = (effective_reference_index == 2'd1) ? (seg_agree_01 || seg_agree_12) :
                                             (effective_reference_index == 2'd2) ? (seg_agree_02 || seg_agree_12) :
                                                                                   (seg_agree_01 || seg_agree_02);
    assign effective_reference_pair_agrees = segmented_voter_enable ? segmented_reference_pair_agrees :
                                                                      reference_pair_agrees;

    assign median_result = signed_median3(lane_0_result, lane_1_result, lane_2_result);
    // Outlier protection is only armed for the common "1 accurate + 2 approximate"
    // ATMR mode. If the lone accurate lane is not supported by either neighbor but
    // the two approximate lanes are full-close to each other, don't blindly trust
    // the accurate fallback path.
    assign exact_lane_outlier_internal =
        (single_exact_lane_0 && !agree_01 && !agree_02 && agree_12) ||
        (single_exact_lane_1 && !agree_01 && !agree_12 && agree_02) ||
        (single_exact_lane_2 && !agree_02 && !agree_12 && agree_01);
    assign reference_lane_is_exact_outlier =
        (single_exact_lane_0 && (effective_reference_index == 2'd0) && exact_lane_outlier_internal) ||
        (single_exact_lane_1 && (effective_reference_index == 2'd1) && exact_lane_outlier_internal) ||
        (single_exact_lane_2 && (effective_reference_index == 2'd2) && exact_lane_outlier_internal);

    // 投票优先级：
    // 1. 先走精确相等的多数表决；
    // 2. strict 模式下，未形成精确多数时通常回落到参考 lane；若参考
    //    lane 是疑似离群的 lone accurate lane，则改用 median3 防止单点故障；
    // 3. 默认模式使用完整 32 位阈值接近；segmented 模式改用高位严格一致 + 低位阈值接近；
    // 4. 若参考 lane 已与另一条路径“足够接近”，直接选参考 lane；
    // 5. 若存在其他接近对，则用三者中位值压制离群值；
    // 6. 若三者都不接近，但系统里仍有精确 lane，则通常回退到精确 lane；
    //    若该 lone accurate lane 已被判定为离群，则同样改用 median3。
    assign vote_result =   exact_majority_hit     ? exact_majority_result   :
                           strict_compare_only    ? (reference_lane_is_exact_outlier ? median_result : reference_result) :
                           effective_reference_pair_agrees  ? reference_result         :
                           effective_any_pair_agrees        ? median_result            :
                           (any_accurate_lane && !exact_lane_outlier_internal) ? accurate_fallback_result :
                                                    median_result;

    assign decision_type = exact_majority_hit ? VOTER_DECISION_EXACT_MAJORITY :
                           strict_compare_only ?
                               (reference_lane_is_exact_outlier ? VOTER_DECISION_FULL_MEDIAN_FALLBACK :
                                                                  VOTER_DECISION_STRICT_REFERENCE_FALLBACK) :
                           effective_reference_pair_agrees ?
                               (segmented_voter_enable ? VOTER_DECISION_SEGMENTED_REFERENCE_AGREEMENT :
                                                         VOTER_DECISION_FULL_REFERENCE_AGREEMENT) :
                           effective_any_pair_agrees ?
                               (segmented_voter_enable ? VOTER_DECISION_SEGMENTED_MEDIAN_FALLBACK :
                                                         VOTER_DECISION_FULL_MEDIAN_FALLBACK) :
                           any_accurate_lane ?
                               (exact_lane_outlier_internal ? VOTER_DECISION_FULL_MEDIAN_FALLBACK :
                                                              VOTER_DECISION_ACCURATE_LANE_FALLBACK) :
                                               VOTER_DECISION_F_ATMR_MEDIAN_FALLBACK;
endmodule

module Approximate_Accuracy_Controllable_Adder 
#(
    parameter LEN = 32,
    parameter APX_LEN = 8         // Valid Options for APX_LEN : 4, 8, 12, 16, ...
)
(
    input   wire [APX_LEN - 1 : 0]  Er,
    input   wire [LEN - 1 : 0]      A,
    input   wire [LEN - 1 : 0]      B,
    input   wire                    C_in,

    output  wire                    C_out,
    output  wire [LEN - 1 : 0]      Sum
);

    wire [LEN - 1 : 0] C;
    
    ////////////////////
    //    [3 : 0]     //
    ////////////////////

    Error_Configurable_Ripple_Carry_Adder 
    #(
        .LEN(4)
    ) 
    EC_RCA_1 
    (
        .Er     (   Er[3  : 0]  ),
        .A      (   A[3 : 0]    ), 
        .B      (   B[3 : 0]    ), 
        .C_in   (   C_in        ), 
        .C_out  (   C[3]        ),
        .Sum    (   Sum[3 : 0]  )        
    );
    
    ////////////////////
    //    [31 : 4]    //
    ////////////////////

    genvar i;
    generate
        
        // ------------------- //
        // Approximate Circuit //
        // ------------------- //

        for (i = 4; i < APX_LEN; i = i + 4)
        begin : Approximate_Accuracy_Controllable_Adder_Approximate_Part_Generate_Block
            wire HA_Carry;
            wire EC_RCA_Carry;
            wire [i + 3 : i] EC_RCA_Output;

            Half_Adder HA
            (
                .A      (   A[i]                ), 
                .B      (   B[i]                ),
                .C_out  (   HA_Carry            ),
                .Sum    (   EC_RCA_Output[i]    )
            );

            Error_Configurable_Ripple_Carry_Adder
            #(
                .LEN(3)
            )
            EC_RCA
            (
                .Er     (   Er[i + 3 : i + 1]               ),
                .A      (   A[i + 3 : i + 1]                ), 
                .B      (   B[i + 3 : i + 1]                ), 
                .C_in   (   HA_Carry                        ),
                .C_out  (   EC_RCA_Carry                    ),
                .Sum    (   EC_RCA_Output[i + 3 : i + 1]    )
            );

            wire BU_Carry;
            wire [i + 3 : i] BU_Output;

            Basic_Unit BU_1 
            (
                .A      (   EC_RCA_Output   ), 
                .B      (   BU_Output       ), 
                .C_out  (   BU_Carry        )
            );

            Mux_2to1 
            #(
                .LEN(5)
            )
            MUX
            (
                .data_in_1  (   {EC_RCA_Carry, EC_RCA_Output}           ),
                .data_in_2  (   {BU_Carry || EC_RCA_Carry, BU_Output}   ),
                .select     (   C[i - 1]                                ),
                .data_out   (   {C[i + 3], Sum[i + 3 : i]}              )
            );
        end
        
        // ------------- //
        // Exact Circuit //
        // ------------- //

        for (i = APX_LEN; i < LEN; i = i + 4)
        begin : Approximate_Accuracy_Controllable_Adder_Exact_Part_Generate_Block
            wire HA_Carry;
            wire RCA_Carry;
            wire [i + 3 : i] RCA_Output;

            Half_Adder HA
            (
                .A      (   A[i]            ), 
                .B      (   B[i]            ),
                .C_out  (   HA_Carry        ),
                .Sum    (   RCA_Output[i]   )
            );

            Ripple_Carry_Adder
            #(
                .LEN(3)
            )
            RCA
            (
                .A      (   A[i + 3 : i + 1]            ), 
                .B      (   B[i + 3 : i + 1]            ), 
                .C_in   (   HA_Carry                    ),
                .C_out  (   RCA_Carry                   ),
                .Sum    (   RCA_Output[i + 3 : i + 1]   )
            );

            wire BU_Carry;
            wire [i + 3 : i] BU_Output;

            Basic_Unit BU_1 
            (
                .A      (   RCA_Output  ), 
                .B      (   BU_Output   ), 
                .C_out  (   BU_Carry    )
            );

            Mux_2to1 
            #(
                .LEN(5)
            )
            MUX
            (
                .data_in_1  (   {RCA_Carry, RCA_Output}             ),
                .data_in_2  (   {BU_Carry || RCA_Carry, BU_Output}  ),
                .select     (   C[i - 1]                            ),
                .data_out   (   {C[i + 3], Sum[i + 3 : i]}          )
            );
        end
    endgenerate
    
    assign C_out = C[LEN - 1];
endmodule

module Basic_Unit 
(
    input   wire [3 : 0]    A,
    output  wire [4 : 1]    B,
    output  wire            C_out
);

    assign B[1] = ~A[0];
    assign B[2] = A[1] ^ A[0];
    wire   C1   = A[1] & A[0];
    wire   C2   = A[2] & A[3];
    assign C_out   = C1 & C2;
    wire   C3   = C1 & A[2];
    assign B[3] = A[2] ^ C1;
    assign B[4] = A[3] ^ C3;
endmodule

module Mux_2to1
#(
    parameter LEN = 5
) 
(
    input   wire [LEN - 1 : 0]  data_in_1,        
    input   wire [LEN - 1 : 0]  data_in_2,        
    input   wire                select,                   

    output  wire [LEN - 1: 0]   data_out            
);

    assign  data_out = (select) ? data_in_2 : data_in_1;
endmodule

module Error_Configurable_Ripple_Carry_Adder 
#(
    parameter LEN = 4
) 
(
    input   wire [LEN - 1 : 0]  Er,
    input   wire [LEN - 1 : 0]  A,
    input   wire [LEN - 1 : 0]  B,
    input   wire                C_in,

    output  wire                C_out,
    output  wire [LEN - 1 : 0]  Sum
);

    wire [LEN : 0] Carry;
    assign Carry[0] = C_in;

    genvar i;
    generate
        for (i = 0; i < LEN; i = i + 1)
        begin : Error_Configurable_Ripple_Carry_Adder_Generate_Block
            Error_Configurable_Full_Adder ECFA 
            (
                .Er     (   Er[i]           ),
                .A      (   A[i]            ), 
                .B      (   B[i]            ), 
                .C_in   (   Carry[i]        ),  
                .C_out  (   Carry[i + 1]    ),
                .Sum    (   Sum[i]          )
            );
        end
    endgenerate
    assign C_out = Carry[LEN];
endmodule

module Ripple_Carry_Adder 
#(
    parameter LEN = 4
) 
(
    input   wire    [LEN - 1 : 0]   A,
    input   wire    [LEN - 1 : 0]   B,
    input   wire                    C_in,

    output  wire                    C_out,
    output  wire    [LEN - 1 : 0]   Sum    
);

    wire [LEN : 0] Carry;
    assign Carry[0] = C_in;

    genvar i;
    generate
        for (i = 0; i < LEN; i = i + 1)
        begin : Ripple_Carry_Adder_Generate_Block
            Full_Adder FA 
            (
                .A      (   A[i]            ), 
                .B      (   B[i]            ), 
                .C_in   (   Carry[i]        ), 
                .C_out  (   Carry[i + 1]    ),
                .Sum    (   Sum[i]          )                
            );
        end
    endgenerate
    assign C_out = Carry[LEN];
endmodule

module Error_Configurable_Full_Adder
(
    input   wire Er,
    input   wire A,
    input   wire B, 
    input   wire C_in,

    output  wire C_out,
    output  wire Sum
);

    assign C_out = (Er && B && C_in) || ((B || C_in) && A);
    assign Sum = ~(Er && (A ^ B) && C_in) && ((A ^ B) || C_in);
endmodule

module Full_Adder 
(
    input   wire A,
    input   wire B,
    input   wire C_in,

    output  wire C_out,
    output  wire Sum
);

    assign C_out = (A && B) || (A && C_in) || (B && C_in);
    assign Sum = A ^ B ^ C_in;
endmodule

module Half_Adder 
(
    input   wire A,
    input   wire B,

    output  wire C_out,
    output  wire Sum
);

    assign C_out = A & B;
    assign Sum = A ^ B;
endmodule

// --------------------------------------------------------------------------------------------------
// *** End of adder module definition ***
