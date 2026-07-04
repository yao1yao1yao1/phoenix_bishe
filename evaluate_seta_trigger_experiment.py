#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import evaluate_seta_trigger_sweep as sweep_eval


ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_JSON = ROOT_DIR / "Documents" / "bishe" / "visualizations_seta" / "seta_trigger_experiment_data.json"
OUTPUT_REPORT = ROOT_DIR / "Documents" / "bishe" / "seta触发位实验设计与验证.md"
DEFAULT_LOG_ROOT = ROOT_DIR / "test_logs" / "seta_trigger_experiment"
TRIGGER_BITS = [7, 6, 5, 4, 3]
SETA_ALUCSR = "0x3"


@dataclass(frozen=True)
class BubbleSortResult:
    status: str
    cycles: int | None
    log_path: str


@dataclass(frozen=True)
class RegressionResult:
    passed: int
    failed: int
    skipped: int
    summary_path: str


@dataclass(frozen=True)
class ExperimentPoint:
    trigger_bit: int
    blur_mae: float
    blur_nmae_percent: float
    blur_changed_percent: float
    exhaustive_mae: float
    exhaustive_nmed: float
    exhaustive_error_rate_percent: float
    exhaustive_within1_percent: float
    exhaustive_mean_bias: float
    trigger_hit_percent: float
    mean_lower_fill_ones: float
    fill_fanout_targets: int
    fill_logic_depth_est: int
    bubble_sort: BubbleSortResult | None
    regression: RegressionResult | None


def exhaustive_metrics(trigger_bit: int) -> tuple[float, float, float, float, float, float, float]:
    total_pairs = 256 * 256
    total_abs_error = 0
    total_signed_error = 0
    error_pairs = 0
    within1_pairs = 0
    trigger_hits = 0
    total_lower_fill_ones = 0
    normalizer = 511.0

    for a in range(256):
        for b in range(256):
            exact = a + b
            candidate = sweep_eval.seta_add(a, b, width=16, approx_width=8, trigger_bit=trigger_bit)
            error = candidate - exact
            abs_error = abs(error)

            total_abs_error += abs_error
            total_signed_error += error
            if abs_error != 0:
                error_pairs += 1
            if abs_error <= 1:
                within1_pairs += 1

            trigger_pair_detect = ((a >> trigger_bit) & 1) & ((b >> trigger_bit) & 1)
            trigger_hits += trigger_pair_detect
            total_lower_fill_ones += trigger_pair_detect * trigger_bit

    mae = total_abs_error / total_pairs
    nmed = mae / normalizer
    er_percent = error_pairs * 100.0 / total_pairs
    within1_percent = within1_pairs * 100.0 / total_pairs
    mean_bias = total_signed_error / total_pairs
    trigger_hit_percent = trigger_hits * 100.0 / total_pairs
    mean_lower_fill_ones = total_lower_fill_ones / total_pairs
    return mae, nmed, er_percent, within1_percent, mean_bias, trigger_hit_percent, mean_lower_fill_ones


def structural_metrics(trigger_bit: int) -> tuple[int, int]:
    return trigger_bit, 1 if trigger_bit > 0 else 0


def parse_execution_cycles(log_text: str) -> int | None:
    match = re.search(r"EXECUTION FINISHED @\s*([0-9]+)", log_text)
    return int(match.group(1)) if match else None


def coerce_subprocess_output(data: str | bytes | None) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return data


def run_bubble_sort(trigger_bit: int, timeout_seconds: int, log_root: Path) -> BubbleSortResult:
    log_dir = log_root / f"bubble_i{trigger_bit}"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "sample_bubble_sort.log"

    command = [
        "make",
        f"PHOENIX_ALUCSR_INIT={SETA_ALUCSR}",
        "PHOENIX_MULCSR_INIT=0",
        "PHOENIX_DIVCSR_INIT=0",
        f"PHOENIX_ALU_SETA_TRIGGER_BIT={trigger_bit}",
        "USE_PREBUILT_FIBONACCI=0",
        "sample",
        "project=bubble_sort",
    ]

    try:
        completed = subprocess.run(
            command,
            cwd=ROOT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        log_text = completed.stdout
        log_path.write_text(log_text, encoding="utf-8")
        cycles = parse_execution_cycles(log_text)

        if completed.returncode == 0 and cycles is not None:
            return BubbleSortResult("pass", cycles, str(log_path))
        if completed.returncode == 0:
            return BubbleSortResult("missing_finish_marker", None, str(log_path))
        return BubbleSortResult(f"exit_{completed.returncode}", cycles, str(log_path))
    except subprocess.TimeoutExpired as exc:
        log_text = coerce_subprocess_output(exc.stdout) + coerce_subprocess_output(exc.stderr)
        log_path.write_text(log_text, encoding="utf-8")
        return BubbleSortResult("timeout", None, str(log_path))


def parse_summary(summary_path: Path) -> RegressionResult:
    summary_text = summary_path.read_text(encoding="utf-8")

    def extract(name: str) -> int:
        match = re.search(rf"{name}:\s*([0-9]+)", summary_text)
        if not match:
            raise ValueError(f"Could not find '{name}' in {summary_path}")
        return int(match.group(1))

    return RegressionResult(
        passed=extract("Passed"),
        failed=extract("Failed"),
        skipped=extract("Skipped"),
        summary_path=str(summary_path),
    )


def run_regression(trigger_bit: int, timeout_seconds: int, log_root: Path) -> RegressionResult:
    log_dir = log_root / f"regression_i{trigger_bit}"
    command = [
        "./run_all_tests.sh",
        "--mode",
        "approx",
        "--alucsr",
        SETA_ALUCSR,
        "--mulcsr",
        "0",
        "--divcsr",
        "0",
        "--seta-trigger-bit",
        str(trigger_bit),
        "--skip-dhrystone",
        "--timeout",
        str(timeout_seconds),
        "--log-dir",
        str(log_dir),
    ]
    subprocess.run(
        command,
        cwd=ROOT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=max(timeout_seconds * 10, 600),
        check=False,
    )
    return parse_summary(log_dir / "summary.txt")


def evaluate_points(with_bubble_sort: bool, with_regression: bool, timeout_seconds: int, log_root: Path) -> list[ExperimentPoint]:
    points: list[ExperimentPoint] = []

    for trigger_bit in TRIGGER_BITS:
        blur_mae, blur_nmae_percent, blur_changed_percent = sweep_eval.blur_metrics(trigger_bit)
        (
            exhaustive_mae,
            exhaustive_nmed,
            exhaustive_error_rate_percent,
            exhaustive_within1_percent,
            exhaustive_mean_bias,
            trigger_hit_percent,
            mean_lower_fill_ones,
        ) = exhaustive_metrics(trigger_bit)
        fill_fanout_targets, fill_logic_depth_est = structural_metrics(trigger_bit)

        bubble_sort = run_bubble_sort(trigger_bit, timeout_seconds, log_root) if with_bubble_sort else None
        regression = run_regression(trigger_bit, timeout_seconds, log_root) if with_regression else None

        points.append(
            ExperimentPoint(
                trigger_bit=trigger_bit,
                blur_mae=blur_mae,
                blur_nmae_percent=blur_nmae_percent,
                blur_changed_percent=blur_changed_percent,
                exhaustive_mae=exhaustive_mae,
                exhaustive_nmed=exhaustive_nmed,
                exhaustive_error_rate_percent=exhaustive_error_rate_percent,
                exhaustive_within1_percent=exhaustive_within1_percent,
                exhaustive_mean_bias=exhaustive_mean_bias,
                trigger_hit_percent=trigger_hit_percent,
                mean_lower_fill_ones=mean_lower_fill_ones,
                fill_fanout_targets=fill_fanout_targets,
                fill_logic_depth_est=fill_logic_depth_est,
                bubble_sort=bubble_sort,
                regression=regression,
            )
        )

    return points


def choose_recommended_trigger(points: list[ExperimentPoint]) -> int:
    candidates = points

    if any(point.regression is not None for point in points):
        passing = [point for point in points if point.regression is not None and point.regression.failed == 0]
        if passing:
            candidates = passing

    if any(point.bubble_sort is not None for point in candidates):
        bubble_passing = [point for point in candidates if point.bubble_sort is not None and point.bubble_sort.status == "pass"]
        if bubble_passing:
            candidates = bubble_passing

    return min(candidates, key=lambda point: (point.exhaustive_nmed, abs(point.exhaustive_mean_bias), point.blur_mae)).trigger_bit


def build_report(points: list[ExperimentPoint], with_bubble_sort: bool, with_regression: bool) -> str:
    best_blur = min(points, key=lambda point: point.blur_mae)
    best_exhaustive = min(points, key=lambda point: point.exhaustive_nmed)
    simplest = min(points, key=lambda point: point.fill_fanout_targets)
    recommended = choose_recommended_trigger(points)

    lines = [
        "# SETA触发位实验设计与验证",
        "",
        "## 1. 实验目标",
        "",
        "验证 `SETA` 在低位检测位 `i = 3~7` 下的误差表现、结构代价和程序级稳定性，判断在当前 `phoeniX` 仓库中哪个参数更适合作为最终实现。",
        "",
        "## 2. 实验指标",
        "",
        "1. 主机侧应用指标：`16x16` 灰度图 `3x3 blur` 的 `MAE/NMAE`。",
        "2. 穷举加法指标：对全部 `8-bit` 输入对计算 `MAE/NMED/ER/mean bias/within-1`。",
        "3. 结构代价代理：`fill fanout targets` 与 `mean lower-fill ones`。",
        "4. 程序级指标：`bubble_sort` 是否完成及周期数。" if with_bubble_sort else "4. 程序级指标：本次未启用，可通过 `--with-bubble-sort` 或 `--with-regression` 补跑。",
        "5. 保留回归指标：7 项 sample/user 程序的通过情况。" if with_regression else "5. 保留回归指标：本次未启用，可通过 `--with-regression` 补跑。",
        "",
        "## 3. 实验结果",
        "",
        "| i | blur MAE | exhaustive MAE | exhaustive NMED | ER (%) | mean bias | fanout | mean lower-fill ones | bubble_sort |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for point in points:
        bubble_sort_summary = "-"
        if point.bubble_sort is not None:
            if point.bubble_sort.cycles is not None:
                bubble_sort_summary = f"{point.bubble_sort.status}@{point.bubble_sort.cycles}"
            else:
                bubble_sort_summary = point.bubble_sort.status

        lines.append(
            f"| {point.trigger_bit} | {point.blur_mae:.3f} | {point.exhaustive_mae:.3f} | {point.exhaustive_nmed:.6f} | "
            f"{point.exhaustive_error_rate_percent:.2f} | {point.exhaustive_mean_bias:.3f} | {point.fill_fanout_targets} | "
            f"{point.mean_lower_fill_ones:.3f} | {bubble_sort_summary} |"
        )

    lines.extend(
        [
            "",
            "## 4. 观察结论",
            "",
            f"1. 面向当前 blur workload，误差最小的是 `i = {best_blur.trigger_bit}`，其 `blur MAE = {best_blur.blur_mae:.3f}`。",
            f"2. 面向穷举 `8-bit` 加法，误差最小的是 `i = {best_exhaustive.trigger_bit}`，其 `NMED = {best_exhaustive.exhaustive_nmed:.6f}`。",
            f"3. 若只看 lower-fill 分发复杂度，最简单的是 `i = {simplest.trigger_bit}`。",
            f"4. 按当前仓库的推荐规则“先保证程序可运行，再在可运行点里选穷举加法误差最小者”，推荐值为 `i = {recommended}`。",
            "",
            "## 5. 如何解释",
            "",
            "1. `i` 越小，lower-fill 目标位越少，结构更简单，但误差不会单调变好。",
            "2. 当前 blur workload 的最优点与穷举加法最优点并不一致，这说明 `i` 的选择具有 workload 相关性。",
            "3. 若论文正文强调的是通用加法精度与最终固定实现的一致性，那么应优先参考穷举加法和程序稳定性，而不是只看单一图像 workload。",
            "4. 需要注意：本实验中的结构代价仍属于 RTL/结构代理，不等价于后端真实功耗；若要严格复现实验论文中的 `PNP`，还需要补充综合后的功耗数据。",
            "",
        ]
    )

    if with_regression:
        lines.extend(
            [
                "## 6. 回归补充",
                "",
                "下表记录 7 项保留 sample/user 测试的回归结果：",
                "",
                "| i | Passed | Failed | Skipped | Summary |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for point in points:
            assert point.regression is not None
            summary_name = Path(point.regression.summary_path).name
            lines.append(
                f"| {point.trigger_bit} | {point.regression.passed} | {point.regression.failed} | "
                f"{point.regression.skipped} | {summary_name} |"
            )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate SETA trigger-bit choices i=3..7 on phoeniX.")
    parser.add_argument("--with-bubble-sort", action="store_true", help="Run RTL bubble_sort for each trigger bit.")
    parser.add_argument("--with-regression", action="store_true", help="Run retained sample/user regression for each trigger bit.")
    parser.add_argument("--timeout", type=int, default=120, help="Per-program timeout in seconds for RTL runs.")
    parser.add_argument("--log-root", type=Path, default=DEFAULT_LOG_ROOT, help="Directory for generated RTL logs.")
    args = parser.parse_args()

    points = evaluate_points(args.with_bubble_sort, args.with_regression, args.timeout, args.log_root)
    recommended = choose_recommended_trigger(points)

    payload = {
        "trigger_bits": TRIGGER_BITS,
        "with_bubble_sort": args.with_bubble_sort,
        "with_regression": args.with_regression,
        "recommended_trigger_bit": recommended,
        "points": [asdict(point) for point in points],
    }
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    OUTPUT_REPORT.write_text(build_report(points, args.with_bubble_sort, args.with_regression), encoding="utf-8")

    print(f"Recommended trigger bit: i = {recommended}")
    for point in points:
        bubble_summary = "not-run"
        if point.bubble_sort is not None:
            bubble_summary = point.bubble_sort.status if point.bubble_sort.cycles is None else f"{point.bubble_sort.status}@{point.bubble_sort.cycles}"
        print(
            f"i={point.trigger_bit}: "
            f"blur_mae={point.blur_mae:.3f}, "
            f"nmed={point.exhaustive_nmed:.6f}, "
            f"er={point.exhaustive_error_rate_percent:.2f}%, "
            f"fanout={point.fill_fanout_targets}, "
            f"bubble={bubble_summary}"
        )


if __name__ == "__main__":
    main()
