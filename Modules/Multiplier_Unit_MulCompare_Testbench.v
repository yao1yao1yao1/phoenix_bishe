`timescale 1 ns / 1 ns
`include "Multiplier_Unit.v"

module Multiplier_Unit_MulCompare_Testbench;

    reg clk;
    reg enable_original;
    reg enable_sha;
    reg enable_lpq;
    reg enable_gc;
    reg enable_pl_opact;
    reg [6 : 0] original_er;
    reg [31 : 0] operand_1;
    reg [31 : 0] operand_2;

    wire [63 : 0] original_result;
    wire original_busy;
    wire [63 : 0] sha_result;
    wire sha_busy;
    wire [63 : 0] lpq_result;
    wire lpq_busy;
    wire [63 : 0] gc_result;
    wire gc_busy;
    wire [63 : 0] pl_opact_result;
    wire pl_opact_busy;

    reg [1023 : 0] vectors_path;
    reg [1023 : 0] out_path;
    integer vector_fd;
    integer out_fd;
    integer scan_count;
    integer index;
    integer xz_count;
    integer orig_er_int;
    reg [31 : 0] a;
    reg [31 : 0] b;
    reg [63 : 0] exact64;
    reg signed [63 : 0] original_error;
    reg signed [63 : 0] sha_error;
    reg signed [63 : 0] lpq_error;
    reg signed [63 : 0] gc_error;
    reg signed [63 : 0] pl_opact_error;

    Approximate_Accuracy_Controllable_Multiplier original_mul
    (
        .clk(clk),
        .enable(enable_original),
        .Er(original_er),
        .Operand_1(operand_1),
        .Operand_2(operand_2),
        .Result(original_result),
        .Busy(original_busy)
    );

    sha_mul #(.WIDTH(32), .K(8)) sha_mul_dut
    (
        .clk(clk),
        .enable(enable_sha),
        .Operand_1(operand_1),
        .Operand_2(operand_2),
        .Result(sha_result),
        .Busy(sha_busy)
    );

    lpq_sha_mul #(.WIDTH(32), .K(8)) lpq_sha_mul_dut
    (
        .clk(clk),
        .enable(enable_lpq),
        .Operand_1(operand_1),
        .Operand_2(operand_2),
        .Result(lpq_result),
        .Busy(lpq_busy)
    );

    phx_sap_gc_mul #(.WIDTH(32), .DEFAULT_G(8), .DEFAULT_A(24)) phx_sap_gc_mul_dut
    (
        .clk(clk),
        .enable(enable_gc),
        .G_Control(5'd0),
        .A_Control(5'd0),
        .Round_Enable(1'b0),
        .Operand_1(operand_1),
        .Operand_2(operand_2),
        .Result(gc_result),
        .Busy(gc_busy)
    );

    pl_opact_sa64 pl_opact_sa64_dut
    (
        .clk(clk),
        .enable(enable_pl_opact),
        .Low32_Mode(1'b1),
        .Profile(2'b10),
        .Approx_Width(5'd0),
        .Guard_Width(5'd0),
        .Compensation_Mode(2'b00),
        .Operand_1(operand_1),
        .Operand_2(operand_2),
        .Result(pl_opact_result),
        .Busy(pl_opact_busy)
    );

    initial
    begin
        clk = 1'b0;
        forever #5 clk = ~clk;
    end

    task run_one_case;
        input [31 : 0] case_a;
        input [31 : 0] case_b;
        begin
            operand_1 = case_a;
            operand_2 = case_b;
            enable_original = 1'b1;
            enable_sha = 1'b1;
            enable_lpq = 1'b1;
            enable_gc = 1'b1;
            enable_pl_opact = 1'b1;

            repeat (8) @(posedge clk);
            #1;

            exact64 = {32'b0, case_a} * {32'b0, case_b};
            original_error = {32'b0, original_result[31 : 0]} - {32'b0, exact64[31 : 0]};
            sha_error = {32'b0, sha_result[31 : 0]} - {32'b0, exact64[31 : 0]};
            lpq_error = {32'b0, lpq_result[31 : 0]} - {32'b0, exact64[31 : 0]};
            gc_error = {32'b0, gc_result[31 : 0]} - {32'b0, exact64[31 : 0]};
            pl_opact_error = {32'b0, pl_opact_result[31 : 0]} - {32'b0, exact64[31 : 0]};

            if (((^original_result[31 : 0]) === 1'bx) || ((^sha_result[31 : 0]) === 1'bx) || ((^lpq_result[31 : 0]) === 1'bx) || ((^gc_result[31 : 0]) === 1'bx) || ((^pl_opact_result[31 : 0]) === 1'bx))
            begin
                xz_count = xz_count + 1;
                $fdisplay(out_fd, "rtl_compare,%0d,%08h,%08h,%0d,%08h,%08h,%08h,%08h,%08h,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,XZ_DETECTED",
                          index, case_a, case_b, exact64[31 : 0],
                          original_result[31 : 0], sha_result[31 : 0], lpq_result[31 : 0], gc_result[31 : 0], pl_opact_result[31 : 0],
                          original_error, sha_error, lpq_error, gc_error, pl_opact_error,
                          (original_error < 0) ? -original_error : original_error,
                          (sha_error < 0) ? -sha_error : sha_error,
                          (lpq_error < 0) ? -lpq_error : lpq_error,
                          (gc_error < 0) ? -gc_error : gc_error,
                          (pl_opact_error < 0) ? -pl_opact_error : pl_opact_error);
            end
            else
            begin
                $fdisplay(out_fd, "rtl_compare,%0d,%08h,%08h,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,OK",
                          index, case_a, case_b, exact64[31 : 0],
                          original_result[31 : 0], sha_result[31 : 0], lpq_result[31 : 0], gc_result[31 : 0], pl_opact_result[31 : 0],
                          original_error, sha_error, lpq_error, gc_error, pl_opact_error,
                          (original_error < 0) ? -original_error : original_error,
                          (sha_error < 0) ? -sha_error : sha_error,
                          (lpq_error < 0) ? -lpq_error : lpq_error,
                          (gc_error < 0) ? -gc_error : gc_error,
                          (pl_opact_error < 0) ? -pl_opact_error : pl_opact_error);
            end

            enable_original = 1'b0;
            enable_sha = 1'b0;
            enable_lpq = 1'b0;
            enable_gc = 1'b0;
            enable_pl_opact = 1'b0;
            @(posedge clk);
        end
    endtask

    initial
    begin
        if (!$value$plusargs("VECTORS=%s", vectors_path))
        begin
            vectors_path = "experiments/mul_eval/results/vectors_exhaustive8.hex";
        end

        if (!$value$plusargs("OUT=%s", out_path))
        begin
            out_path = "experiments/mul_eval/results/mul_rtl_exhaustive8.csv";
        end

        if (!$value$plusargs("ORIG_ER=%d", orig_er_int))
        begin
            orig_er_int = 0;
        end

        original_er = orig_er_int[6 : 0];
        enable_original = 1'b0;
        enable_sha = 1'b0;
        enable_lpq = 1'b0;
        enable_gc = 1'b0;
        enable_pl_opact = 1'b0;
        operand_1 = 32'b0;
        operand_2 = 32'b0;
        index = 0;
        xz_count = 0;

        vector_fd = $fopen(vectors_path, "r");
        if (vector_fd == 0)
        begin
            $display("ERROR: cannot open vector file: %0s", vectors_path);
            $finish_and_return(1);
        end

        out_fd = $fopen(out_path, "w");
        if (out_fd == 0)
        begin
            $display("ERROR: cannot open output CSV: %0s", out_path);
            $finish_and_return(1);
        end

        $fdisplay(out_fd, "benchmark,index,a,b,exact32,original32,threshold_sha32,lpq_sha32,phx_sap_gc32,pl_opact_balanced32,original_error,threshold_sha_error,lpq_sha_error,phx_sap_gc_error,pl_opact_balanced_error,original_abs_error,threshold_sha_abs_error,lpq_sha_abs_error,phx_sap_gc_abs_error,pl_opact_balanced_abs_error,status");

        repeat (2) @(posedge clk);
        while (!$feof(vector_fd))
        begin
            scan_count = $fscanf(vector_fd, "%h %h\n", a, b);
            if (scan_count == 2)
            begin
                run_one_case(a, b);
                index = index + 1;
            end
        end

        $fclose(vector_fd);
        $fclose(out_fd);

        $display("Multiplier compare testbench completed: cases=%0d xz_count=%0d out=%0s", index, xz_count, out_path);
        if (xz_count != 0)
        begin
            $finish_and_return(1);
        end
        $finish;
    end

endmodule
