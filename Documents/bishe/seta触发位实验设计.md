# SETA触发位实验设计

## 1. 目标

验证 `SETA` 在 `i = 3~7` 时，哪个触发位在当前 `phoeniX` 仓库里表现更好，并把“更好”拆成三个层面：

1. 加法器误差是否更小
2. 结构代价是否更低
3. 程序级运行是否仍然稳定


## 2. 实验分层

建议分成两层执行：

### 2.1 快速层

这一层不依赖整机 RTL 长时间仿真，适合快速扫参：

1. `16x16` 灰度图 `3x3 blur` 的 `MAE/NMAE`
2. 全部 `8-bit` 输入对的穷举加法误差
3. `NMED`
4. `ER`
5. `mean bias`
6. `fill fanout targets`
7. `mean lower-fill ones`

### 2.2 系统层

这一层用于验证参数切换后整机是否仍可运行：

1. `bubble_sort` 是否正常完成
2. `bubble_sort` 完成周期
3. 7 项保留 sample/user 回归是否全部通过


## 3. 设计原则

本实验不直接把“单一 workload 误差最小”当作最终结论，而采用下面的判断顺序：

1. 优先排除会破坏程序运行稳定性的参数
2. 在可运行参数中，优先比较穷举加法误差
3. 将 blur workload 结果作为应用敏感性补充
4. 将结构复杂度作为功耗/布线代价代理，但不把它直接等同为后端真实功耗

这意味着：

1. 如果某个 `i` 在 blur 图像上最好，但程序级不稳定，则不能直接作为最终设计点
2. 如果某个 `i` 在结构上最简单，但误差明显更大，也不应直接作为最终设计点


## 4. 实验脚本

新增脚本：

1. [evaluate_seta_trigger_experiment.py](/home/zyao/phoeniX-main/evaluate_seta_trigger_experiment.py)

推荐运行方式：

```bash
python3 evaluate_seta_trigger_experiment.py
python3 evaluate_seta_trigger_experiment.py --with-bubble-sort
python3 evaluate_seta_trigger_experiment.py --with-bubble-sort --with-regression
```


## 5. 结果文件

脚本会输出：

1. [seta_trigger_experiment_data.json](/home/zyao/phoeniX-main/Documents/bishe/visualizations_seta/seta_trigger_experiment_data.json)
2. [seta触发位实验设计与验证.md](/home/zyao/phoeniX-main/Documents/bishe/seta触发位实验设计与验证.md)


## 6. 说明

当前仓库已经把 `SETA_TRIGGER_BIT` 打通到整机编译入口，因此 `bubble_sort` 和 `run_all_tests.sh` 都可以对 `i = 3~7` 做真实 sweep。

但也要注意：

1. 当前脚本里的结构代价是 RTL/结构代理
2. 如果后续要严格复现论文中的 `PNP` 结论，还需要补充综合后面积、时延和功耗数据
