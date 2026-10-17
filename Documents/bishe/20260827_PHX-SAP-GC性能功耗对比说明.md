# PHX-SAP-GC 与 Original Approx MUL 性能功耗代理对比

本报告比较 `Original Approx MUL` 与初版 `PHX-SAP-GC A8G24`。当前 `PHX-SAP-GC` RTL 是行为级列累加原型，因此功耗/性能部分采用结构代理和输出切换代理，不是后端 signoff power。

输入规模：`exhaustive8` 使用 65536 组全量输入；随机分布使用每个向量文件前 `5000` 组输入，Original 与 PHX-SAP-GC 使用同一批样本。

## 1. 器件级误差

| benchmark | design | cases | ER | MAE | NMED | MaxAE | ME |
|---|---:|---:|---:|---:|---:|---:|---:|
| exhaustive8 | Original Approx MUL | 65536 | 0.86377 | 11770.6 | 2.74056e-06 | 32704 | 5844 |
| exhaustive8 | PHX-SAP-GC A8G24 | 65536 | 0.982498 | 1411.25 | 3.28582e-07 | 9369 | -1411.25 |
| random32_uniform32 | Original Approx MUL | 5000 | 0.9994 | 1.43913e+09 | 0.335073 | 4225748992 | 1.14104e+07 |
| random32_uniform32 | PHX-SAP-GC A8G24 | 5000 | 0.9986 | 2.46533e+07 | 0.00574004 | 4290172467 | -2.42204e+06 |
| random32_small12 | Original Approx MUL | 5000 | 0.9212 | 207219 | 4.82469e-05 | 2539776 | -195613 |
| random32_small12 | PHX-SAP-GC A8G24 | 5000 | 0.9924 | 256699 | 5.97674e-05 | 2192777 | -256699 |
| random32_image_like | Original Approx MUL | 5000 | 0.8684 | 11741 | 2.73367e-06 | 32704 | 5472.61 |
| random32_image_like | PHX-SAP-GC A8G24 | 5000 | 0.983 | 1462.33 | 3.40475e-07 | 9301 | -1462.33 |

## 2. 输出切换代理

| benchmark | design | toggle/transition | normalized toggle | avg one bits |
|---|---:|---:|---:|---:|
| exhaustive8 | Original Approx MUL | 4.44967 | 0.139052 | 7.80748 |
| random32_uniform32 | Original Approx MUL | 15.7502 | 0.492192 | 15.9656 |
| random32_small12 | Original Approx MUL | 11.2805 | 0.352514 | 11.0264 |
| random32_image_like | Original Approx MUL | 7.12623 | 0.222695 | 7.8182 |
| exhaustive8 | PHX-SAP-GC A8G24 | 0.579049 | 0.0180953 | 3.00848 |
| random32_uniform32 | PHX-SAP-GC A8G24 | 12.0392 | 0.376225 | 12.0074 |
| random32_small12 | PHX-SAP-GC A8G24 | 7.4931 | 0.234159 | 6.9222 |
| random32_image_like | PHX-SAP-GC A8G24 | 3.56691 | 0.111466 | 3.0184 |

## 3. PPA 结构代理

| design | cell proxy | wire-bit proxy | cell ratio vs original | wire ratio vs original | note |
|---|---:|---:|---:|---:|---|
| Original Approx MUL | 7506 | 30895 | 1 | 1 | Existing Yosys generic-gate synthesis proxy |
| PHX-SAP-GC A8G24 | 2156 | 1192 | 0.287237 | 0.0385823 | Counts only low32 active triangle, approximate middle band, exact guard, and carry-chain proxy |

PHX-SAP-GC 结构统计：

- full 32x32 partial products: `1024`
- low32 triangle partial products: `528`
- deleted high-triangle partial products: `496`
- truncated low-column partial products: `36`
- active partial products after low32+low-G pruning: `492`
- APP2-style approximate groups in columns 8..23: `60`

## 4. 结论

- PHX-SAP-GC 相比 Original Approx MUL 的主要硬件收益来自 `i+j>31` 高三角删除和 `i+j<8` 低列删除。
- 在 image-like / exhaustive8 分布上，PHX-SAP-GC 的误差主要受低 8 位清零影响；在 uniform32 上，低列误差相对完整 32 位乘积尺度很小。
- 在 small12 分布上，PHX-SAP-GC 的 MAE 高于 Original Approx MUL，说明低列截断对小值乘法更敏感；后续可通过 `G=4` 或启用边界补偿作为可重构配置改善该场景。
- 当前 PPA 结果是代理指标。正式论文中的面积、功耗和延迟应以后续显式 compressor-tree RTL 的 Yosys/OpenSTA 或 ASIC/FPGA 综合结果为准。
