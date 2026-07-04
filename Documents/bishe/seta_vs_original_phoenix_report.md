# Phoenix 集成 SETA 后与原始 Phoenix 的对比说明

## 1. 文档目的

本文档用于回答三个问题：

1. `phoeniX` 在集成 `SETA` 加法器后，已经生成了哪些可视化结果。
2. 相比未加 `SETA` 的原始 `phoeniX`，当前版本有哪些保持不变的部分、哪些能力被增强了。
3. 当前 `SETA` 的优势和限制分别是什么，适合在汇报中如何表述。


## 2. 对比口径说明

由于当前仓库根目录下**没有保留 `.git` 历史版本**，无法直接 checkout 到“未加 SETA 的旧提交”做逐行源码回放。为了保证结论仍然可验证，本文采用两条可复现基线：

1. **原始 Phoenix 等价精确基线**
   使用当前 RTL 中未改动的精确加法路径，配置为 `alucsr=0`。
   这条路径与“未开启 ALU 近似时的原始 Phoenix 行为”是等价基线。

2. **未加 SETA 时的历史可视化基线**
   使用仓库中已保存的旧可视化数据与旧日志：
   [visualization_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations/visualization_data.json)
   [summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071933/summary.txt)
   [summary.txt](/home/zyao/phoeniX-main/test_logs/20260417_071106/summary.txt)

因此，下面的“原始 Phoenix”对比会明确分成两层：

1. 与**原始精确 Phoenix** 对比。
2. 与**原始 Phoenix 中已有的 CSA 近似路径** 对比。


## 3. 本次可视化结果

已经重新生成并确认可用的图表如下：

1. [seta_regression_enablement.svg](visualizations_seta/seta_regression_enablement.svg)
2. [seta_bubble_sort_focus.svg](visualizations_seta/seta_bubble_sort_focus.svg)
3. [seta_image_tradeoff.svg](visualizations_seta/seta_image_tradeoff.svg)
4. [seta_image_output_compare.svg](visualizations_seta/seta_image_output_compare.svg)
5. [seta_visualization_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_visualization_data.json)

对应生成脚本为：

1. [evaluate_seta_comparison.py](/home/zyao/phoeniX-main/evaluate_seta_comparison.py)
2. [generate_seta_comparison_visualizations.py](/home/zyao/phoeniX-main/generate_seta_comparison_visualizations.py)


## 4. 对比结果

### 4.1 与原始精确 Phoenix 对比

| 对比项 | 原始 Phoenix 等价精确基线 | Phoenix + SETA | 结论 |
| --- | --- | --- | --- |
| ALU 配置 | `alucsr=0` | `alucsr=0x3` | SETA 版本真正开启了 ALU 近似 |
| sample/user 回归通过数 | `7` | `7` | 无功能回归 |
| sample/user 回归失败数 | `0` | `0` | 无功能回归 |
| sample/user 跳过数 | `2` | `2` | 两边一致 |
| `bubble_sort` 执行周期 | `37818` | `37818` | 周期一致 |

当前可直接核对的代表性程序结果如下：

| 用例 | 原始 Phoenix 等价精确基线 | Phoenix + SETA |
| --- | --- | --- |
| `sample/bubble_sort` | `PASS @ 37818 cycles` | `PASS @ 37818 cycles` |
| `sample/factorial` | `PASS @ 12944 cycles` | `PASS @ 12944 cycles` |
| `sample/factorial_abi` | `PASS @ 12128 cycles` | `PASS @ 12128 cycles` |
| `sample/fibonacci` | `PASS @ 11858 cycles` | `PASS @ 11858 cycles` |
| `sample/find_max_array` | `PASS @ 8986 cycles` | `PASS @ 8986 cycles` |
| `sample/sum1ton` | `PASS @ 14264 cycles` | `PASS @ 14264 cycles` |
| `user/TellMeWhy` | `PASS @ 8114 cycles` | `PASS @ 8114 cycles` |

结论：

1. 在当前保留的 7 个 sample/user 程序上，`SETA` 模式没有破坏功能正确性。
2. 对这 7 个程序，`SETA` 模式与精确模式的执行周期保持一致。
3. 这说明加入 `SETA` 后，平台第一次具备了“**ALU 近似真正开启，但现有程序仍可稳定运行**”的能力。


### 4.2 与未加 SETA 时的原有 CSA 近似路径对比

如果把对比对象限定为“原始 Phoenix 已有的 ALU 近似路径”，则最有代表性的对象是旧版激进 `CSA`：

1. `CSA aggressive`: `alucsr=0x1`
2. `SETA`: `alucsr=0x3`

代表性程序 `bubble_sort` 的对比结果如下：

| 模式 | 配置 | 结果 |
| --- | --- | --- |
| Exact | `alucsr=0` | `PASS @ 37818 cycles` |
| SETA | `alucsr=0x3` | `PASS @ 37818 cycles` |
| CSA aggressive | `alucsr=0x1` | 超时，未出现 `EXECUTION FINISHED` |

这也是 [seta_bubble_sort_focus.svg](visualizations_seta/seta_bubble_sort_focus.svg) 的核心结论：

1. `SETA` 比旧版激进 `CSA` 更适合作为“真正打开 ALU 近似”时的可运行方案。
2. 旧版激进 `CSA` 会破坏代表性整数程序的可完成性，而 `SETA` 没有。


### 4.3 图像 workload 对比

主机侧 `16x16` 合成图像 + `3x3 box blur` 评估结果如下：

| 配置 | 电路 | MAE | NMAE | MaxAE | Changed pixels | Pixels within 1 LSB | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `0x1` | CSA aggressive | `25.831` | `10.13%` | `91` | `99.48%` | `3.57%` | `REJECT` |
| `0xf9` | CSA medium | `20.974` | `8.22%` | `89` | `80.61%` | `19.38%` | `REJECT` |
| `0x7f9` | CSA conservative | `0.000` | `0.00%` | `0` | `0.00%` | `100.00%` | `ACCEPT` |
| `0x3` | SETA | `42.168` | `16.53%` | `110` | `100.00%` | `14.79%` | `REJECT` |

可视化上对应：

1. [seta_image_tradeoff.svg](visualizations_seta/seta_image_tradeoff.svg)
2. [seta_image_output_compare.svg](visualizations_seta/seta_image_output_compare.svg)

结论：

1. 如果参考对象是“原始精确 Phoenix 输出”，那么 `SETA` 明显偏离精确结果。
2. 如果参考对象是“原始 Phoenix 中旧的激进 CSA 路径”，那么当前 `SETA` 在这组图像 workload 上**并不占优**，误差反而更大。
3. 因此，`SETA` 当前的优势不在图像质量，而在程序级稳定性和平台设计空间。


## 5. 这次集成真正新增了什么

相对未加 `SETA` 的原始 Phoenix，这次集成新增的价值可以概括为三点：

1. **ALU 近似路径从单一 CSA 变成了可切换多电路框架**
   当前 ALU 里同时保留了精确加法器、原有 `CSA`、新增 `SETA`，并通过 `alucsr[2:1]` 在运行时切换。

2. **第一次验证了“ALU 近似开启后，现有程序仍可稳定运行”**
   过去可视化中的“安全近似模式”核心是 `alucsr=0`，本质上 ALU 仍保持精确；现在 `SETA` 对应的 `alucsr=0x3` 是真正打开了 ALU 近似。

3. **为后续 workload-aware 电路选择提供了实验平台**
   今后可以继续把 `CSA`、`SETA`、其他近似加法器放到同一套测试框架里比较，而不是只验证单一路径。


## 6. 适合直接汇报的结论

可以直接使用下面这段表述：

“与未加 SETA 的原始 Phoenix 相比，本次集成后的最大提升，不是当前图像模糊测试中的误差更小，而是平台第一次能够在真正开启 ALU 近似的情况下，仍保持现有 sample 和 user 程序稳定通过。具体而言，SETA 配置 `alucsr=0x3` 下，7 个保留程序全部通过，且其代表性程序 `bubble_sort` 的执行周期与原始精确 Phoenix 一致，均为 `37818`。如果与原始 Phoenix 中旧的激进 CSA 近似路径相比，SETA 还表现出更好的程序级稳定性，因为激进 CSA 会导致 `bubble_sort` 超时，而 SETA 可以正常结束。需要如实说明的是，在当前图像 blur workload 上，SETA 的误差指标并未优于旧的 CSA 方案，因此它当前最现实的价值是提升 ALU 近似模式下的平台可运行性和可扩展性，而不是直接带来更好的图像质量。” 


## 7. 本次实际执行与验证

本次已经执行并确认：

1. 重新运行 `python3 generate_seta_comparison_visualizations.py`，成功刷新 `visualizations_seta` 下的图表。
2. 重新运行 `python3 evaluate_seta_comparison.py`，得到与现有文档一致的主机侧图像评估数据。
3. 顺序执行 `bubble_sort` 自检：
   `alucsr=0` 时，`bubble_sort` 正常结束于 `37818` cycles。
   `alucsr=0x3` 时，`bubble_sort` 正常结束于 `37818` cycles。
   `alucsr=0x1` 时，使用 `timeout 15s` 快速验证后未正常完成。


## 8. 复现方法

重新生成图像对比和可视化：

```bash
python3 evaluate_seta_comparison.py
python3 generate_seta_comparison_visualizations.py
```

验证代表性程序：

```bash
make PHOENIX_ALUCSR_INIT=0 PHOENIX_MULCSR_INIT=0 PHOENIX_DIVCSR_INIT=0 USE_PREBUILT_FIBONACCI=0 sample project=bubble_sort
make PHOENIX_ALUCSR_INIT=0x3 PHOENIX_MULCSR_INIT=0 PHOENIX_DIVCSR_INIT=0 USE_PREBUILT_FIBONACCI=0 sample project=bubble_sort
timeout 15s make PHOENIX_ALUCSR_INIT=0x1 PHOENIX_MULCSR_INIT=0 PHOENIX_DIVCSR_INIT=0 USE_PREBUILT_FIBONACCI=0 sample project=bubble_sort
```
