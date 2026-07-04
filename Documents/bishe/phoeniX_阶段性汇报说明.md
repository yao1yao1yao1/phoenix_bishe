# phoeniX阶段性汇报说明

## 1. 本次汇报的核心内容

本说明文档用于汇报近期在 `phoeniX` 平台上完成的本地调试、批量测试、近似模式控制与图像处理场景评估工作，重点回答以下几个问题：

1. 为什么之前 `make sample project=...` 本地重新编译后容易卡住。
2. 目前这个问题是否已经解决，验证结果如何。
3. 现在如何区分精确模式和近似模式，并把模式信息写入日志。
4. ALU 是否可以用于近似计算，特别是在图像处理场景下误差是否可接受。


## 2. 已完成的工作概览

本阶段已完成以下四类工作：

1. 修复本地重新编译 sample 程序后仿真卡住的问题。
2. 编写批量测试脚本，自动运行 sample、user code 和 Dhrystone，并保存日志。
3. 增加精确模式/近似模式控制机制，可通过启动时写入 CSR 选择不同配置。
4. 针对图像处理类工作负载，建立 ALU 近似计算的误差评估方法。


## 3. 本地重新编译 sample 卡住的原因与修复

### 3.1 主要原因

排查后确认，关键问题出现在测试平台的数据总线竞争上。

在原来的仿真路径中，测试平台会持续驱动 `data_memory_interface_data`，而处理器在执行 `STORE` 时也会驱动同一条 `inout` 总线。这样会导致总线冲突，进一步引入 `X` 值污染，最终影响：

1. 写回数据
2. 栈内容
3. 返回地址
4. 程序计数器 `PC`

结果就是程序虽然成功编译，但运行时可能无法到达 `--> EXECUTION FINISHED <--`，表现为“卡住”。

### 3.2 修复措施

修复位置：

1. [phoeniX_Testbench.v](/home/zyao/phoeniX-main/phoeniX_Testbench.v)

修复思路：

1. 只有在 `READ` 周期由 testbench 驱动数据总线。
2. 在 `WRITE` 周期和空闲周期释放总线为高阻态 `Z`。

这样做以后，处理器和 testbench 不再争用同一条数据总线，本地重新编译的 sample 程序可以正常跑完。

### 3.3 同时补上的稳定性修复

为了让本地重编译流程更稳定，还同步做了以下增强：

1. 打开 RV32IM 仿真路径中的 M 扩展支持。
2. 给部分流水寄存器设置更安全的复位值。
3. 将若干会污染逻辑的内部 `Z` 默认值改为 `0`。
4. 修正一处 load-use hazard 表达式优先级问题。
5. 对未生成乘法器/除法器硬件时的信号做更安全的 tie-off。

这些修改与主问题一起，显著降低了 `X` 值传播导致的随机卡住现象。


## 4. 修复后的验证结果

修复后，以下结果已经确认：

1. `make sample project=factorial` 可以正常完成。
2. `make sample project=find_max_array` 可以正常完成。
3. 批量回归在精确模式和近似模式下都能完成，结果为 `Passed: 7, Failed: 0, Skipped: 1`。

可直接用于汇报的代表性日志如下：

1. 精确模式汇总日志：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
2. 近似模式汇总日志：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)
3. 单项测试日志示例：[sample_find_max_array.log](/home/zyao/phoeniX-main/test_logs/20260417_071933/sample_find_max_array.log)


## 5. 批量测试脚本与日志机制

### 5.1 已新增的批量测试脚本

脚本位置：

1. [run_all_tests.sh](/home/zyao/phoeniX-main/run_all_tests.sh)

脚本主要能力：

1. 自动发现可运行的 sample 和 user 测试程序。
2. 支持超时控制，避免单个程序卡死拖住整轮测试。
3. 每个程序单独保存一份日志。
4. 每次批量运行都会生成一份 `summary.txt` 汇总结果。
5. 日志中会明确记录当前是精确模式还是近似模式，以及启动时写入的 CSR 参数。

### 5.2 日志保存位置

日志目录结构如下：

1. 每次批量运行日志保存在 `test_logs/<时间戳>/`
2. 最新一轮日志软链接为 `test_logs/latest`
3. 图像近似评估的单独日志保存在 `test_logs/manual/`

本阶段与汇报直接相关的日志路径包括：

1. [test_logs/20260417_071933/summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
2. [test_logs/20260417_071106/summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)
3. [test_logs/manual/image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log)


## 6. 精确模式与近似模式是如何选择的

### 6.1 控制方式

当前已经支持在程序启动阶段写入以下 CSR：

1. `alucsr`
2. `mulcsr`
3. `divcsr`

相关实现位置：

1. [Makefile](/home/zyao/phoeniX-main/Makefile)
2. [start.s](/home/zyao/phoeniX-main/Firmware/start.s)

启动流程是在进入用户代码之前，先由启动代码将配置值写入对应 CSR，再开始执行测试程序。

### 6.2 当前默认模式定义

批量脚本中当前支持两个基础模式：

1. `exact`
2. `approx`

默认含义如下：

1. `exact`：`alucsr=0`，`mulcsr=0`，`divcsr=0`
2. `approx`：`alucsr=0`，`mulcsr=1`，`divcsr=1`

这里需要特别说明：

1. 当前默认“近似模式”并没有默认开启 ALU 近似。
2. 原因是 ALU 负责地址计算、栈指针更新、循环计数和分支相关运算，过早近似化会直接影响程序控制流稳定性。
3. 因此当前更安全的策略是先让 ALU 保持精确，只对乘法器和除法器尝试近似。

### 6.3 自定义近似配置

如果需要实验性开启 ALU 近似，可以使用：

```bash
./run_all_tests.sh --mode approx --alucsr 1
./run_all_tests.sh --alucsr 0x1 --mulcsr 1 --divcsr 1
```

这样可以在保留批量日志机制的同时，对不同近似配置做对比实验。


## 7. Phoenix 的 ALU 能否用于近似计算

### 7.1 结论

可以，但不能默认无条件开启，必须结合具体工作负载做评估。

更适合尝试近似的场景：

1. 模糊、平滑等容错型图像预处理
2. 对单个像素小误差不敏感的低层视觉计算
3. 对结果只要求“趋势正确”而非“逐值严格一致”的应用

不适合直接近似的场景：

1. 地址和指针计算
2. 栈操作与函数调用
3. 分支判断和循环控制
4. 对数值精度高度敏感的计算流程

### 7.2 为什么需要单独评估

ALU 的影响范围比乘法器和除法器更广。即使图像算法本身允许一定误差，如果同一个近似 ALU 同时参与：

1. 内存地址计算
2. 循环边界判断
3. 中间变量更新

那么误差就可能从“像素值轻微偏差”放大成“程序行为异常”。因此，ALU 近似必须在可控范围内、按工作负载逐项验证。


## 8. 图像处理场景下的 ALU 近似评估

### 8.1 评估方法

为了验证 ALU 近似在图像处理场景中的可接受性，本阶段建立了一个主机侧快速评估脚本：

1. [evaluate_image_approx.py](/home/zyao/phoeniX-main/evaluate_image_approx.py)

之所以采用主机侧评估，而不是直接在 RTL 中长时间跑图像 workload，原因是：

1. 在 RTL 仿真里，大量逐像素算术操作会明显拉长运行时间。
2. 当 ALU 近似配置需要多组参数对比时，RTL 跑法不够高效。
3. 主机侧脚本可以快速模拟近似加法器行为，先完成误差筛选。

另外，也保留了一个核上评估草稿程序：

1. [image_eval_draft.c](/home/zyao/phoeniX-main/Software/User_Codes/image_approx_eval/image_eval_draft.c)

目前它没有被纳入自动回归，原因是 RTL 仿真成本过高。

### 8.2 评估对象与指标

当前评估对象是一个 `16x16` 的灰度测试图像，执行 `3x3 box blur` 模糊运算，对比精确结果和近似结果。

使用的指标包括：

1. `MAE`：平均绝对误差
2. `NMAE`：归一化平均绝对误差
3. `MaxAE`：最大绝对误差
4. `Changed pixels`：发生变化的像素比例
5. `Pixels within 1 LSB`：误差不超过 1 个灰度级的像素数量

当前演示中采用的可接受阈值为：

1. `MAE <= 0.900`
2. `NMAE <= 0.35%`
3. `MaxAE <= 6`
4. `Changed pixels <= 55.00%`

### 8.3 评估结果

评估结果日志位置：

1. [image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log)

三组典型配置结果如下：

1. 激进配置 `alucsr = 0x001`：`REJECT`
2. 中等配置 `alucsr = 0x0f9`：`REJECT`
3. 保守配置 `alucsr = 0x7f9`：`ACCEPT`

其中：

1. `0x001` 的 `MAE = 25.831`，`NMAE = 10.13%`，`Changed pixels = 99.48%`，误差过大，不可接受。
2. `0x0f9` 的 `MAE = 20.974`，`NMAE = 8.22%`，`Changed pixels = 80.61%`，仍然不可接受。
3. `0x7f9` 与精确结果一致，虽然可接受，但说明该配置足够保守，近似收益也会较小。


## 9. 当前技术结论

针对目前测试的模糊类图像处理 workload，可以得出以下结论：

1. Phoenix 的 ALU 在理论上可以尝试近似化。
2. 但激进和中等强度的 ALU 近似配置，在当前图像处理测试中都不可接受。
3. 只有非常保守的 ALU 配置才可以保证结果与精确模式一致。
4. 因此，ALU 近似不能作为默认配置直接开启，只能作为实验性、按 workload 调参的优化手段。
5. 在当前阶段，相比 ALU，MUL/DIV 的近似化更适合优先用于自动化测试流程。


## 10. 调试过程中发现的额外注意事项

在调试过程中，波形文件 `phoeniX.vcd` 一度增长到约 `126G`，说明：

1. VCD 对定位问题很有帮助。
2. 但长时间开启完整波形导出会迅速占满磁盘。
3. 后续如果进行长时间回归，应尽量关闭不必要的波形导出，或者限制波形范围。

这个现象也适合放进汇报里，作为“调试环境与工程化经验”的补充说明。


## 11. 本阶段交付物

本阶段已经形成的可交付文件包括：

1. 批量测试脚本：[run_all_tests.sh](/home/zyao/phoeniX-main/run_all_tests.sh)
2. 启动阶段 CSR 初始化代码：[start.s](/home/zyao/phoeniX-main/Firmware/start.s)
3. 构建参数传递入口：[Makefile](/home/zyao/phoeniX-main/Makefile)
4. 图像近似评估脚本：[evaluate_image_approx.py](/home/zyao/phoeniX-main/evaluate_image_approx.py)
5. 核上评估草稿：[image_eval_draft.c](/home/zyao/phoeniX-main/Software/User_Codes/image_approx_eval/image_eval_draft.c)
6. 精确模式测试汇总：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
7. 近似模式测试汇总：[summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)
8. 图像近似评估日志：[image_approx_eval_host.log](/home/zyao/phoeniX-main/test_logs/manual/image_approx_eval_host.log)


## 12. 适合汇报时直接使用的总结

可以用下面这段作为汇报中的阶段性结论：

“本阶段主要解决了 phoeniX 本地重新编译 sample 程序后仿真卡住的问题，原因定位为 testbench 与处理器之间的数据总线竞争，并通过调整总线驱动时机和补充若干稳定性修复，使本地重编译流程恢复正常。与此同时，系统新增了批量测试脚本和日志机制，可自动记录精确模式或近似模式下的运行结果。针对近似计算能力，又进一步实现了基于启动 CSR 的模式切换方案，并在图像模糊处理场景中评估了 ALU 近似的误差。结果表明，激进和中等强度的 ALU 近似配置误差不可接受，只有非常保守的配置才能保持结果正确，因此当前更适合优先采用 MUL/DIV 近似，而将 ALU 近似作为按 workload 调整的实验性优化方向。” 
