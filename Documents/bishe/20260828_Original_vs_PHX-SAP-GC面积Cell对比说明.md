# Original Approx MUL 与 PHX-SAP-GC 面积/Cell 对比说明

日期：2026-08-28  
对象：`Original Approx MUL` vs `PHX-SAP-GC A8G24`  
数据来源：

- Original Approx MUL：已有 Yosys generic-gate synthesis proxy
- PHX-SAP-GC A8G24：当前结构级估算 proxy，不是最终综合 signoff

## 1. 对比结论

| design | cell proxy | wire-bit proxy | cell ratio vs Original | wire-bit ratio vs Original |
|---|---:|---:|---:|---:|
| Original Approx MUL | 7506 | 30895 | 1.000 | 1.000 |
| PHX-SAP-GC A8G24 | 2156 | 1192 | 0.287 | 0.0386 |

换算为下降比例：

| 指标 | Original | PHX-SAP-GC | 下降量 | 下降比例 |
|---|---:|---:|---:|---:|
| cell proxy | 7506 | 2156 | 5350 | 71.3% |
| wire-bit proxy | 30895 | 1192 | 29703 | 96.1% |

因此，当前可以汇报为：

```text
在结构代理层面，PHX-SAP-GC A8G24 的 cell 数约为 Original Approx MUL 的 28.7%，
wire-bit 数约为 Original 的 3.86%。这说明 low32 三角裁剪和低列删除具有显著面积/连线降低潜力。
```

但不能写成：

```text
综合面积已经降低 71.3%。
```

更严谨的写法是：

```text
基于当前结构估算，PHX-SAP-GC 的 cell/wire proxy 分别下降约 71.3% 和 96.1%；
后续需用显式 compressor-tree RTL 进行 Yosys/OpenSTA 或 ASIC/FPGA 综合确认。
```

## 2. PHX-SAP-GC 的结构收益来源

PHX-SAP-GC 面向 RV32 `MUL low32`，只需要：

```text
P[31:0] = A * B mod 2^32
```

因此不需要生成完整 64 位乘积的全部部分积。

| 项目 | 数量 | 说明 |
|---|---:|---|
| full 32x32 partial products | 1024 | 传统 32x32 阵列 |
| low32 triangle partial products | 528 | 只保留 `i+j<=31` |
| deleted high-triangle partial products | 496 | 对 `MUL low32` 无贡献 |
| truncated low-column partial products | 36 | 默认 `G=8`，删除 `i+j<8` |
| active partial products | 492 | 中间近似区 + 高列精确区 |
| APP2-style approximate groups | 60 | columns 8..23 |

部分积数量变化：

```text
full 32x32:       1024
low32 triangle:    528   -> 先删除 496 个 high-product 无关部分积
after G=8 prune:   492   -> 再删除 36 个低列部分积
```

也就是说，PHX-SAP-GC 的主要面积收益不是单纯来自低 8 列截断，而是：

1. `MUL low32` 指令语义驱动的高三角裁剪。
2. 低 `G` 列截断。
3. 中间列近似 compressor 替代精确压缩。
4. 高列 guard band 只保留必要精确区域。

## 3. 为什么当前不能直接用 Yosys 综合 PHX-SAP-GC 行为模型

当前 `phx_sap_gc_mul` 是为了快速验证误差和接口写的行为级列累加原型。它使用循环和函数描述列统计：

```text
for column in 0..31:
    count partial products
    approximate / exact accumulation
```

这种写法综合时可能被展开成大量 mux 和组合逻辑，不等价于真正手写的 compressor tree。因此直接综合当前行为模型得到的 cell count 不代表最终硬件面积。

正式面积对比需要下一步实现：

```text
显式 partial-product generation
+ 显式 APP2-style approximate compressor band
+ 显式 exact guard compressor band
+ final CPA
```

然后再用同一套 Yosys/OpenSTA 或 ASIC/FPGA flow 对比：

```text
Exact MUL
Original Approx MUL
PHX-SAP-GC-E8
PHX-SAP-GC-A8G24
PHX-SAP-GC-A4G24
```

## 4. 明天汇报建议口径

可以这样讲：

```text
当前我做了两层面积评估。第一层是 Original Approx MUL 的 Yosys generic gate 统计，
得到 7506 个 generic cells 和 30895 个 wire bits。第二层是 PHX-SAP-GC 的结构代理估算，
根据 low32 三角部分积、低列删除、中间近似压缩和高列 guard band 计算，
得到约 2156 个 cell proxy 和 1192 个 wire-bit proxy。

因此从结构上看，PHX-SAP-GC 有明显面积和连线降低潜力：
cell proxy 约下降 71.3%，wire-bit proxy 约下降 96.1%。
但由于当前 PHX-SAP-GC 还是行为级列模型，这还不是最终综合面积。
下一步我会把它改成显式 compressor-tree RTL，再做真正的 Yosys/OpenSTA 对比。
```

如果老师追问“为什么 wire-bit 降这么多”，可以回答：

```text
Original Approx MUL 是递归分块结构，包含多个 16x16/8x8 子乘法器和中间拼接结果；
PHX-SAP-GC 只服务于 MUL low32，不生成 high-product 三角区，同时低列也删除，
所以结构代理中的连线数量会明显减少。但最终数值仍要以 compressor-tree RTL 综合为准。
```

