# SETA_HF_Search 固定模块实现说明

## 1. 为什么新增新模块而不是修改旧模块

当前工程中已存在 [seta_adder_aw8_t7_half_fill.v](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill.v:1)，它已经作为一个历史 RTL 工程变体参与过验证与对比。该模块在 `trigger=1` 时仍保留 `approx_base[5:0]`，因此其低位行为并不等同于 AW>=8 搜索报告中所选中的 `AW8_T7_half_fill`。

为了避免：

- 破坏已有 RTL 变体的可追溯性；
- 混淆旧 RTL half-fill 与搜索报告 half-fill；
- 影响既有 testbench、评估结果和论文口径；

本次采用“新增独立模块”的方式实现搜索报告对齐版本，而不直接修改旧模块。

## 2. 旧 RTL half-fill 与搜索报告 half-fill 的差异

旧 RTL 版本 [seta_adder_aw8_t7_half_fill.v](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill.v:1) 的低位规则是：

- `approx_base = a[7:0] | b[7:0]`
- `trigger = a[7] & b[7]`
- `trigger=1` 时：
  - `bit[7]` 保持 `approx_base[7]`
  - `bit[6]` 被拉高
  - `bit[5:0]` 继续保留 `approx_base[5:0]`

因此它更接近 “KeepLow” 语义。

本次新增的搜索对齐版本 [seta_adder_aw8_t7_half_fill_search.v](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill_search.v:1) 的低位规则是：

- `approx_base = a[7:0] | b[7:0]`
- `trigger = a[7] & b[7]`
- `trigger=1` 时：
  - `bit[7]` 保持 `approx_base[7]`
  - `bit[6] = 1`
  - `bit[5:0] = 0`

也就是：

```verilog
assign low_sum = trigger ? {approx_base[7], 1'b1, 6'b000000} : approx_base;
```

这个定义与 AW>=8 搜索脚本中的 `half_fill` 完全一致，因此本文将其称为：

- `SETA-HF-Search`
- 或 `SETA-HF-Z6`

其中 `Z6` 表示 `trigger=1` 时低 6 位清零。

## 3. 新模块的 low_sum 定义

新增模块文件为：

- [seta_adder_aw8_t7_half_fill_search.v](/home/zyao/phoeniX-main/Modules/seta_adder_aw8_t7_half_fill_search.v:1)

模块名为：

- `seta_adder_aw8_t7_half_fill_search`

固定参数如下：

- `WIDTH = 32`
- `APPROX_WIDTH = 8`
- `TRIGGER_BIT = 7`
- `low_mode = all_or`
- `fill_strategy = half_fill_search`
- `compensation = 0`

完整低位逻辑为：

```verilog
assign approx_base = a[7:0] | b[7:0];
assign trigger = a[7] & b[7];
assign low_sum = trigger ? {approx_base[7], 1'b1, 6'b000000} : approx_base;
```

高位逻辑为：

```verilog
assign high_cin = trigger | cin;
assign high_sum = {1'b0, a[31:8]} + {1'b0, b[31:8]} + {24'd0, high_cin};
assign sum = {high_sum[23:0], low_sum};
assign cout = high_sum[24];
```

这里保持了：

- 低位不传播完整进位；
- `cin` 不进入低 8 位近似区；
- `cin` 只影响高位边界进位估计。

## 4. trigger=1 时 bit[5:0] 清零的原因

AW>=8 搜索报告中的 `AW8_T7_half_fill` 是在图像 workload 搜索空间中选出的一个固定结构候选。其关键思想不是“触发后继续保留低位 OR 结果”，而是“触发后只保留高两位框架，压掉低 6 位残留”。

这样做的直接结果是：

- 它与 `fill1` 相比，不再把 `bit[6:0]` 全部推成 `1`；
- 它与 KeepLow 版本相比，不再保留 `bit[5:0]` 的 OR 残留；
- 低位输出更接近一个被裁剪过的触发态模板；
- 因而可以严格复现 AW>=8 搜索报告的 host-side 指标。

例如当 `approx_base = 8'h9F` 且 `trigger=1` 时：

- `SETA-Base` 倾向于输出 `8'hFF`
- `SETA-HF-KeepLow` 输出 `8'hDF`
- `SETA-HF-Search` 输出 `8'hC0`

## 5. 与 SETA-Base、旧 RTL half-fill、搜索报告指标的对比

基于图像 workload 统一流程：

```bash
python3 experiments/image_benchmarks/compare_seta_hf_search_variants.py
```

生成的汇总结果位于：

- [seta_hf_search_compare_summary.csv](/home/zyao/phoeniX-main/experiments/image_benchmarks/results/seta_hf_search_compare_summary.csv:1)
- [seta_hf_search_compare_detail.csv](/home/zyao/phoeniX-main/experiments/image_benchmarks/results/seta_hf_search_compare_detail.csv:1)

全局指标如下：

| 方案 | MAE | PSNR (dB) | SSIM | MaxAE |
| --- | ---: | ---: | ---: | ---: |
| SETA-Base | 37.642 | 34.95 | 0.6971 | 107.41 |
| SETA-HF-KeepLow | 37.361 | 34.98 | 0.6987 | 107.13 |
| SETA-HF-Search | 35.981 | 30.04 | 0.7018 | 114.14 |
| AW>=8 Search Reference | 35.981 | 30.04 | 0.7018 | 114.14 |

其中：

- `SETA-HF-KeepLow` 比 `SETA-Base` 略有改善，但仍保留低 6 位 OR，因此不能复现搜索报告指标；
- `SETA-HF-Search` 与 `AW>=8 Search Reference` 的全局差值为 `0`，说明新模块口径已经对齐；
- 这也解释了为什么旧 RTL half-fill 达不到 AW>=8 搜索报告中的 `35.981 / 30.04 / 0.7018 / 114.14`。

## 6. Python 模型与 RTL testbench 验证结果

Python 搜索模型文件：

- [seta_aw8_t7_half_fill_search_model.py](/home/zyao/phoeniX-main/experiments/image_benchmarks/seta_aw8_t7_half_fill_search_model.py:1)

运行：

```bash
python3 experiments/image_benchmarks/seta_aw8_t7_half_fill_search_model.py
```

结果：

- `SETA AW8 T7 half-fill search Python model self-test passed.`

RTL testbench 文件：

- [SETA_AW8_T7_Half_Fill_Search_Testbench.v](/home/zyao/phoeniX-main/Modules/SETA_AW8_T7_Half_Fill_Search_Testbench.v:1)

运行：

```bash
iverilog -IModules -o /tmp/seta_aw8_hf_search_tb.vvp Modules/SETA_AW8_T7_Half_Fill_Search_Testbench.v
vvp /tmp/seta_aw8_hf_search_tb.vvp
```

结果：

- `SETA AW8 T7 half-fill search test passed.`

已验证内容包括：

- `trigger=0` 时保持 OR；
- `approx_base=8'h9F, trigger=1` 时输出 `8'hC0`；
- 与旧 `KeepLow` 版本区分开；
- `trigger=1` 时不是 `fill1`；
- `high_cin` 边界进位规则；
- `cin` 场景无 `X`；
- `10000` 组随机输入与 reference model 完全一致。

## 7. 是否接入 ALU

当前默认**未接入** ALU 行为路径。

为了便于后续可选实验，在 [Arithmetic_Logic_Unit.v](/home/zyao/phoeniX-main/Modules/Arithmetic_Logic_Unit.v:71) 中仅增加了一个默认关闭的可选宏：

- `USE_SETA_HF_SEARCH`

当宏关闭时：

- ALU 默认行为不变；
- 仍使用原始 SETA 或旧有可选 half-fill 路径。

当宏开启时：

- `Circuit 2` 可实例化 `seta_adder_aw8_t7_half_fill_search`。

需要注意：

- 现有 `Arithmetic_Logic_Unit_SETA_Testbench` 会层次化探测原始 `seta_adder` 内部信号，因此在定义 `USE_SETA_HF_SEARCH` 后，这个旧 testbench 的内部观察点不再适配；
- 这是 testbench 层次引用不兼容，不是新模块 RTL 语法错误；
- 新宏路径已通过独立 top-level 语法编译检查。

## 8. 论文命名建议

建议在论文中明确区分三者：

- `SETA-Base`：原始 `fill1` SETA
- `SETA-HF-KeepLow`：旧 RTL half-fill 版本，触发后保留低 6 位 OR
- `SETA-HF-Search` 或 `SETA-HF-Z6`：新增搜索对齐版本，触发后低 6 位清零

如果论文引用的是 AW>=8 搜索报告中的指标：

- 必须对应 `SETA-HF-Search / SETA-HF-Z6`
- 不能再将旧的 `SETA-HF-KeepLow` 与搜索报告结果混用

就论文表述清晰度而言，更推荐使用：

- `SETA-HF-Search` 作为正文名
- `SETA-HF-Z6` 作为实现细节别名

这样既能体现其来源于搜索报告口径，也能保留 “低 6 位清零” 的结构特征。
