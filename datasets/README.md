# datasets

将真实图像数据放在此目录下，脚本会递归读取以下格式并统一转换为 8-bit grayscale：

- `.png`
- `.pgm`
- `.jpg` / `.jpeg`
- `.bmp`
- `.tif` / `.tiff`

推荐文件名示例：`cameraman.png`、`lena.png`、`peppers.png`、`baboon.png`、`barbara.png`、`boat.png`。
如需保留原始分辨率运行实验，可使用：

```bash
python3 experiments/image_benchmarks/image_workload_quality_eval.py --dataset-max-dim 0
```
