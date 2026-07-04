# SETA_AW8_T7_half_fill 与 CSA / Original SETA 对比分析

## 1. 实验目的
当前 phoeniX 平台中与 ALU 加法路径直接相关的近似方案至少有三类：平台内置的 `CSA` 近似加法器、原始 `original SETA` 加法器，以及新增固定结构 `SETA_AW8_T7_half_fill`。本实验从结构、随机误差、低8位穷举误差、系统 sample/user 程序可运行性、bubble_sort 代表程序以及主机侧图像 blur workload 六个层面，对三种加法器进行统一比较，以判断哪一种更适合作为论文主实现与后续 ATMR 近似 lane 的工程候选。

在当前 ALU 中，`control_status_register[0]` 用于打开近似模式，`control_status_register[2:1]` 用于选择近似电路：`00=CSA`、`01=SETA`、`10=ATMR`、`11=optimized SETA`。因此，本文的单路比较口径分别采用：`exact -> alucsr=0x0`、`CSA aggressive -> alucsr=0x1`、`original SETA -> alucsr=0x3`、`SETA_AW8_T7_half_fill -> alucsr=0x3 + -DUSE_SETA_AW8_T7_HALF_FILL`。

## 2. 三种加法器结构对比

| 加法器 | 近似区宽度 | 触发位 | 低位基础逻辑 | 触发后填充方式 | 低位完整进位链 | 固定结构 | 运行时参数 | 论文复现性 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CSA aggressive | 8-bit | 无 | Error-configurable FA + BU/MUX | 无 fill | 有近似 8-bit carry path | 内置电路，但误差配置由 CSR 选 | 有 | 中等 |
| original SETA | 8-bit | T=7 | OR | `trigger` 命中后 `bit[6:0] fill1` | 无 | 主路径固定，但仍是参数化模块 | 无单路运行时调参 | 良好 |
| SETA_AW8_T7_half_fill | 8-bit | T=7 | OR | `trigger` 命中后仅 `bit6=1` | 无 | 是，独立固定 RTL | 无 | 很强 |

需要特别强调的是，`SETA_AW8_T7_half_fill` 并没有缩小近似区，也没有回到低位完整加法。它仍然保持 `AW=8`、`T=7` 和 `OR` 型低位主结构，只是把 original SETA 的大范围 `fill1` 收敛成“只拉高 `bit6`”的稀疏 `half_fill`。因此，它的目标并不是追求所有误差指标都压倒 `CSA aggressive`，而是在不引入低位完整进位链、查表或补偿器的前提下，降低 original SETA 的 lower-fill 偏置。

## 3. 功能与程序级稳定性对比

本次统一回归通过 `run_all_tests.sh` 对 exact、`CSA aggressive`、`original SETA` 和 `SETA_AW8_T7_half_fill` 四组配置重新执行 sample/user 程序，且 half_fill 配置明确通过 `--use-half-fill-seta` 传入 `-DUSE_SETA_AW8_T7_HALF_FILL`。回归超时阈值设为 `30 s`。

| 配置 | Passed | Failed | Skipped | Timeouts | bubble_sort | bubble_sort cycles |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Exact | 7 | 0 | 2 | 0 | PASS | 37818 |
| CSA Aggressive | 0 | 7 | 2 | 7 | TIMEOUT | - |
| Original SETA | 0 | 7 | 2 | 7 | TIMEOUT | - |
| SETA AW8 T7 Half-Fill | 0 | 7 | 2 | 7 | TIMEOUT | - |

按当前仓库和本次重新运行的结果，除了 exact 基线之外，`CSA aggressive`、`original SETA` 和 `SETA_AW8_T7_half_fill` 三条单路近似 ALU 路径都在 sample/user 回归中出现了 `TIMEOUT`。这说明此前文档中的旧回归口径不能直接沿用到当前代码状态，也说明单路近似直接进入主 ALU 路径仍然具有较高程序级风险。

这一点对于论文表述非常关键：当前结果并不支持把 `SETA_AW8_T7_half_fill` 直接写成“比 original SETA 更稳定的通用 ALU 替代路径”。更准确的说法应该是，它是一种结构上更固定、fill 偏置更弱的工程变体，但当前 `cin` 处理策略仍需进一步验证。

## 4. 随机误差与低位穷举误差对比

为了把“填充策略本身”的影响与 `cin` 路径影响区分开来，本文分别给出两组统计：
1. `Random ADD-only (cin=0)`：100000 组随机 32 位加法，只比较加法主场景。
2. `Low8 exhaustive (upper=0, cin=0)`：穷举 `A[7:0]`、`B[7:0]`，高位固定为 0，专门观察低位 fill 结构。

| 配置 | Random MAE | Random NMED | Random MaxAE | Random Error Rate | Random Mean Error | Low8 MAE | Low8 Mean Error | Low8 MaxAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CSA Aggressive | 32.008 | 7.452e-09 | 238 | 59.09% | -0.113 | 31.981 | 0.000 | 238 |
| Original SETA | 55.773 | 1.299e-08 | 255 | 90.11% | 8.108 | 55.812 | 8.188 | 255 |
| SETA AW8 T7 Half-Fill | 52.042 | 1.212e-08 | 192 | 90.18% | 4.297 | 51.875 | 4.250 | 192 |

从 add-only 随机统计和 low8 穷举统计都可以看到，`SETA_AW8_T7_half_fill` 相对 `original SETA` 确实抑制了 `fill1` 带来的正偏置：在 `Random ADD-only` 统计中，`MAE` 从 55.773 下降到 52.042（改善 6.69%），`Mean Error` 的绝对值从 8.108 降到 4.297（改善 47.01%）；在 `Low8 exhaustive` 中，`MAE` 从 55.812 下降到 51.875（改善 7.05%），`Mean Error` 绝对值改善 48.09%，`MaxAE` 也从 255 降到 192（改善 24.71%）。

但这并不意味着 half_fill 全面优于 `CSA aggressive`。当前 `Random ADD-only` 结果恰恰表明：`CSA aggressive` 的 `MAE` 仍低于 two SETA 方案，而 `SETA_AW8_T7_half_fill` 的优势更多体现在相对 original SETA 的偏置抑制，以及相对 `CSA aggressive` 的部分 worst-case 收敛（如 `MaxAE` 更低）上。

另外，补充的 `mixed-cin` 统计还揭示了当前工程实现的重要限制：

| 配置 | Mixed-cin MAE | Mixed-cin Mean Error | Mixed-cin MaxAE | Mixed-cin Error Rate |
| --- | ---: | ---: | ---: | ---: |
| CSA Aggressive | 32.116 | 0.026 | 239 | 70.94% |
| Original SETA | 55.817 | 8.581 | 255 | 90.02% |
| SETA AW8 T7 Half-Fill | 123.806 | 100.166 | 255 | 95.05% |

可以看到，`SETA_AW8_T7_half_fill` 在 mixed-cin 条件下出现了明显更强的正偏置。这与当前固定模块采用 `high_cin = trigger | cin` 的工程折中直接相关。也就是说，half_fill 的主要优势更适合表述为“在加法主场景和低位 fill 结构层面抑制了 original SETA 偏置”，而不应写成“对所有 `ADD/SUB` 场景都无条件更优”。

## 5. 图像 blur workload 对比

针对 `16x16` synthetic image 的 `3x3 box blur`，本文分别比较 exact、`CSA aggressive`、`CSA medium`、`CSA conservative`、`original SETA` 和 `SETA_AW8_T7_half_fill`。结果如下：

| 配置 | MAE | NMAE | MaxAE | Changed pixels | Pixels within 1 LSB | PSNR | SSIM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Exact | 0.000 | 0.0000 | 0 | 0 | 196 | inf | 1.0000 |
| CSA Aggressive | 25.832 | 0.1013 | 91 | 195 | 7 | 18.04 | 0.5879 |
| CSA Medium | 20.974 | 0.0823 | 89 | 158 | 38 | 19.18 | 0.6601 |
| CSA Conservative | 0.000 | 0.0000 | 0 | 0 | 196 | inf | 1.0000 |
| Original SETA | 42.168 | 0.1654 | 110 | 196 | 29 | 13.98 | 0.6720 |
| SETA AW8 T7 Half-Fill | 42.168 | 0.1654 | 110 | 196 | 29 | 13.98 | 0.6720 |

这组 blur 结果再次说明图像质量具有明显的 workload 相关性。当前 `3x3 box blur` 并没有支持“SETA 图像质量最好”的说法：`CSA aggressive` 的 `MAE` 仍低于两条 SETA 路径，而 `SETA_AW8_T7_half_fill` 与 `original SETA` 在这个 workload 上得到的统计值完全一致。

因此，更合理的结论应当是：
1. half_fill 的结构优化方向在低位 fill 偏置层面是有效的；
2. 但单一路径图像质量并不能仅凭一种 workload 下的 `MAE/PSNR/SSIM` 就宣称全面优于某个 CSA 配置；
3. 这也恰好支持论文主线，即单路近似难以覆盖所有 workload，需要配合 ATMR 和 workload-aware CSR 切换。

## 6. 结构复杂度与工程实现价值

即使不引入真实综合面积/功耗数字，`SETA_AW8_T7_half_fill` 仍然具备明显的工程实现价值：
1. 它是固定结构、独立可综合 RTL，论文表达比 `seta_adder_optimized` 清晰得多。
2. 它保留了 `AW=8`、`T=7` 和 `OR` 型低位主结构，没有缩小近似区，也没有偷偷退回低位完整加法。
3. 它用稀疏 `half_fill` 替代 original SETA 的大范围 `fill1`，在 `cin=0` 的加法主场景下确实降低了系统性正偏置。
4. 它不引入低位完整进位链，不引入补偿器、乘法器和查表单元。
5. 它已经具有独立 testbench、Python 参考模型和 ALU 宏接入路径，默认不定义宏时也不会破坏仓库原有行为。

需要强调的是，这一节讨论的是“结构复杂度代理”和“工程复现价值”，而不是后端真实面积、功耗或时序结论。若要声称功耗优势，后续仍需结合工艺库、时序约束和 SAIF/VCD 切换活动进行分析。

## 7. 对 ATMR 架构的意义

就 ATMR lane 设计而言，half_fill 仍然具有结构上的吸引力：它是固定 RTL、稀疏 fill、无低位完整进位链的 SETA 工程变体，而且在 `cin=0` 的低8位隔离测试中相对 original SETA 降低了 `MAE`（55.812 -> 51.875）与 `Mean Error`。但当前 mixed-cin 随机结果和程序级回归也表明，若直接将其作为通用 ALU 默认近似路径，仍需进一步处理 `cin` 相关风险。

与 `CSA aggressive` 相比，half_fill 的优势更适合定位在“固定结构、误差来源更可描述、便于与投票阈值联动建模”的工程层面，而不是在所有误差指标上压倒性更优。与 `original SETA` 相比，它的价值则更直接：在不增加完整进位链和复杂补偿逻辑的前提下，确实缓解了 fill1 过强带来的偏置问题。

## 8. 论文建议结论

实验结果表明，`SETA_AW8_T7_half_fill` 在保持 `AW=8`、`T=7` 和低位 `OR` 近似主结构不变的前提下，通过将 original SETA 的大范围 `fill1` 修改为稀疏 `half_fill`，在 `cin=0` 的加法主场景和低8位隔离测试中降低了触发后的系统性正偏置。但当前结果同样表明，其优势并不表现为在所有 workload 和所有误差指标上全面优于 `CSA aggressive`，而且在 mixed-cin 条件和程序级回归中仍暴露出 `cin` 相关风险。因此，更稳妥的论文表述应当是：`SETA_AW8_T7_half_fill` 是一种具有固定结构、偏置抑制和较好论文复现性的 SETA 工程变体，它验证了在 `AW>=8` 约束下弱化 original fill1 的优化方向是有效的；但若要把它作为通用 ALU 默认近似路径或 ATMR 近似 lane 的最终实现，仍需进一步处理 `cin` 对高位边界估计的影响。
