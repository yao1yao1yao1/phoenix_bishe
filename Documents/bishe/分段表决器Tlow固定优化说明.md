# 分段表决器 T_low 固定优化探索记录

> 说明：本文档记录 `boundary_close`、`hybrid_guarded` 和 `guard_for_full` 等固定 `T_low=8` 优化分支的探索过程。经过后续取舍，论文主设计已撤销这些优化模式，最终只保留完整 `32` 位 voter 和原始 segmented voter。本文档不作为最终 RTL 方案说明，只可作为实验探索或未来工作参考。

## 1. 为什么固定 T_low = 8

本文的 `SETA` 默认结构为 `32` 位加法器，其中低 `8` 位为近似区，高 `[31:8]` 为主要精确区。因此分段表决器中的低位容忍阈值 `T_low` 固定为 `8`，用于对应低 `8` 位近似区的固定误差边界。

这样做有两个原因：

1. 避免通过扫描 `T_low = 1/2/4/16/32/64` 追求图像指标，导致实验结论变成 workload-specific 调参结果。
2. 保持投票器设计与硬件结构一致，即“低位近似区允许小误差，高位主数值区必须受到更严格保护”。

当前 RTL 中仍保留 `alucsr[15:13]` 的低位阈值编码，但本文实验固定使用 `alucsr[15:13] = 3'b000`，即 `T_low = 8`。


## 2. 当前问题

原始分段表决器定义为：

```text
high_equal(i,j) = R_i[31:8] == R_j[31:8]
low_close(i,j)  = abs(R_i[7:0] - R_j[7:0]) <= 8
seg_agree(i,j)  = high_equal(i,j) && low_close(i,j)
```

该规则能有效拒绝“低位相同但高位明显不同”的错误，例如 `0x00000103` 与 `0x00000403`。但它也会误拒绝跨 `bit7/bit8` 边界的小数值误差，例如：

```text
R0 = 0x00000100
R1 = 0x000000FF
```

二者完整数值差值只有 `1`，但 `[31:8]` 不同，因此原始分段规则会拒绝该 pair。这是它在图像质量上略差于完整 `32` 位 voter 的主要原因之一。


## 3. 固定 T_low 的优化模式

### 3.1 SEG_MODE_ORIGINAL

保留当前分段 voter 基线，不做行为替换：

```text
seg_agree = high_equal && low_close
```

它是结构最保守的分段规则，但对跨边界小误差不够友好。

### 3.2 SEG_MODE_BOUNDARY_CLOSE

新增跨边界小误差修正：

```text
boundary_close =
    abs(R_i[31:8] - R_j[31:8]) == 1
    &&
    abs(R_i - R_j) <= T_boundary

seg_agree_boundary =
    (high_equal && low_close) || boundary_close
```

本实验只扫描 `T_boundary = 1, 2, 4, 8, 16`，不扫描 `T_low`。结果显示 `T_boundary = 8` 与 `16` 的图像质量最好且相同，因此 RTL 默认建议使用 `8`，与完整 voter 的 `agreement_threshold = 8` 保持一致。

### 3.3 SEG_MODE_HYBRID_GUARDED

将完整数值接近与高位保护结合：

```text
full_close = abs(R_i - R_j) <= agreement_threshold
high_diff  = abs(R_i[31:8] - R_j[31:8])

seg_agree_hybrid =
    (high_equal && low_close)
    ||
    (full_close && high_diff <= 1)
```

该模式允许 `0x00000100` 与 `0x000000FF` 这类边界小误差，同时拒绝 `high_diff > 1` 的高位大偏差。

### 3.4 SEG_MODE_GUARD_FOR_FULL

该模式把分段逻辑作为完整 voter 的安全 guard：

```text
if full_close:
    accept only when high_diff <= 1
else:
    accept original segmented agreement
```

它的设计目标不是超越 full voter 的图像质量，而是在尽量保留 full voter 数值接近优势的同时，拒绝高位异常接近的危险情况。因此它更适合作为“安全增强策略”写入论文。


## 4. 实验设置

新增脚本：

```bash
python3 experiments/image_benchmarks/segmented_voter_optimize_fixed_tlow.py
```

输出文件：

1. `experiments/image_benchmarks/results/segmented_voter_fixed_tlow8_detail.csv`
2. `experiments/image_benchmarks/results/segmented_voter_fixed_tlow8_summary.csv`
3. `experiments/image_benchmarks/figures/segmented_voter_fixed_tlow8_mae.png`
4. `experiments/image_benchmarks/figures/segmented_voter_fixed_tlow8_psnr.png`
5. `experiments/image_benchmarks/figures/segmented_voter_fixed_tlow8_ssim.png`
6. `experiments/image_benchmarks/figures/segmented_voter_fixed_tlow8_fault_masking.png`

评估对象包括：

1. `full_32bit_voter`
2. `seg_original`
3. `boundary_close`
4. `hybrid_guarded`
5. `guard_for_full`
6. `high_only_voter`
7. `low_only_voter`

另外，脚本也比较了 `reference`、`median` 和 `conditional` 三种输出策略。需要注意，`seg_original_reference_policy` 在“存在精确参考 lane”的配置下会退化为过度保守的精确参考输出，因此虽然图像指标为零误差，但不适合作为本文推荐方案。


## 5. 全局结果

| voter | MAE | PSNR/dB | SSIM | MaxAE | fault masking | high fault rejection |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| full_32bit_voter | 1.487 | 55.07 | 0.9204 | 39.16 | 0.6929 | 0.8000 |
| seg_original | 1.580 | 52.63 | 0.9191 | 40.41 | 0.6911 | 1.0000 |
| boundary_close, T_boundary=8 | 1.539 | 53.09 | 0.9196 | 39.54 | 0.6929 | 1.0000 |
| hybrid_guarded | 1.539 | 53.09 | 0.9196 | 39.54 | 0.6929 | 1.0000 |
| guard_for_full | 1.539 | 53.09 | 0.9196 | 39.54 | 0.6929 | 1.0000 |
| high_only_voter | 6.071 | 47.99 | 0.8731 | 57.63 | 0.6680 | 0.8000 |
| low_only_voter | 1.580 | 52.63 | 0.9191 | 40.41 | 0.6794 | 0.2000 |

从结果看：

1. `full_32bit_voter` 仍然具有最好的图像质量。
2. `seg_original` 相比 full voter 的 MAE 差距为 `+0.0926`。
3. `boundary_close / hybrid_guarded / guard_for_full` 将 MAE 差距缩小到 `+0.0518`。
4. `SSIM` 差距从 `-0.00131` 缩小到 `-0.00084`。
5. `PSNR` 仍比 full voter 低约 `1.98 dB`，不能声称超过 full voter。
6. 高位异常识别率从 full voter 的 `0.8000` 提高到 `1.0000`，说明 guard 机制确实增强了高位异常拒绝能力。


## 6. Benchmark 级结果

| benchmark | full MAE | seg_original MAE | guard_for_full MAE |
| --- | ---: | ---: | ---: |
| 3x3 Box Blur | 0.533 | 0.599 | 0.533 |
| 3x3 Gaussian Blur | 0.436 | 0.445 | 0.436 |
| 3x3 Sharpening | 1.347 | 1.442 | 1.349 |
| 5x5 Sharpening | 0.403 | 0.441 | 0.404 |
| Sobel Edge Detection | 5.809 | 5.961 | 5.975 |
| Laplacian Filter | 1.882 | 2.170 | 2.075 |
| Thresholding | 0.000 | 0.000 | 0.000 |

`guard_for_full` 在 Box Blur、Gaussian Blur、Sharpening 上几乎贴近 full voter；主要差距仍来自 Sobel 和 Laplacian。这说明 signed accumulation 与边缘增强类 workload 仍然是近似 lane 表决中最敏感的部分。


## 7. RTL 实现与硬件代价

`atmr_majority_voter` 新增参数：

```verilog
parameter [1:0] SEGMENTED_MODE = 2'd0;
parameter [7:0] SEGMENTED_BOUNDARY_THRESHOLD = 8'd8;
```

模式定义：

1. `2'd0`：`SEG_MODE_ORIGINAL`
2. `2'd1`：`SEG_MODE_BOUNDARY_CLOSE`
3. `2'd2`：`SEG_MODE_HYBRID_GUARDED`
4. `2'd3`：`SEG_MODE_GUARD_FOR_FULL`

硬件代价主要包括：

1. 高位 `[31:8]` 的无符号差值比较，用于判断 `high_diff == 1` 或 `high_diff <= 1`。
2. 复用已有完整差值 `diff_ij` 与 `agreement_threshold` 的比较结果。
3. 少量组合逻辑 OR/AND/MUX 用于选择不同 segmented mode。

该优化不引入乘法器、查表或新的完整低位精确进位链。相比原始分段 voter，可能增加一小段高位减法比较逻辑，因此若综合后关键路径紧张，可以优先选择 `SEG_MODE_BOUNDARY_CLOSE` 或保持 `SEG_MODE_ORIGINAL`。


## 8. Testbench 覆盖

`Arithmetic_Logic_Unit_ATMR_Testbench.v` 新增覆盖：

1. 原始分段可接受：`0x00000120` 与 `0x00000125`。
2. 低位超阈值拒绝：`0x00000100` 与 `0x000001FF`。
3. 跨边界小误差：`0x00000100` 与 `0x000000FF`。
4. 高位大偏差：`0x00000103` 与 `0x00000403`。
5. `full_close && high_diff <= 1` 时 hybrid/guard 接受。
6. `full_close && high_diff > 1` 时 hybrid/guard 拒绝。
7. `strict = 1` 时不执行 segmented/boundary/hybrid 判断，直接回退参考 lane。
8. `segmented_voter_enable = 0` 时保持 full voter 兼容行为。

验证命令：

```bash
iverilog -IModules -o /tmp/alu_atmr_tb.vvp Modules/Arithmetic_Logic_Unit_ATMR_Testbench.v
vvp /tmp/alu_atmr_tb.vvp
```

结果：

```text
ATMR integration test passed.
```


## 9. 结论与论文建议

从探索结果看，`SEG_MODE_GUARD_FOR_FULL` 曾在固定 `T_low = 8` 条件下缩小与 `full_32bit_voter` 的图像质量差距，但它没有超过 full voter，并且引入了额外高位差值判断与更复杂的设计解释。因此后续最终方案撤销该模式，不把它作为论文主设计。

建议论文中如实表述：

1. 不应声称 segmented voter 的图像质量超过 full voter。
2. 可以写成“在固定 `T_low = 8` 的约束下，`guard_for_full` 将 segmented voter 与 full voter 的 MAE 差距从 `0.0926` 缩小到 `0.0518`”。
3. 可以强调“分段 voter 的核心价值是结构感知和高位异常识别，而不是必然提升 PSNR/SSIM”。
4. `SEG_MODE_GUARD_FOR_FULL`、`boundary_close` 和 `hybrid_guarded` 不写入最终正文主设计，只能作为探索记录或未来工作提及。
5. 最终论文主线应回到：full voter 是默认质量最稳方案，原始 segmented voter 是结构感知、潜在低开销的可选探索方案。
6. 未来工作可结合真实图像、综合时序和更丰富故障模型进一步验证这些复杂策略的收益边界。
