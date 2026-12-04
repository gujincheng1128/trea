"""压测运行器：运行单个或全部场景，输出汇总报告"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable

from .metrics import MetricsCollector


def run_scenario(name: str, fn: Callable[[MetricsCollector], None]) -> dict:
    """运行单个场景，返回指标汇总"""
    print(f"\n{'=' * 60}")
    print(f"[压测] {name} 开始")
    print(f"{'=' * 60}")

    metrics = MetricsCollector()
    metrics.start_sampling(interval_sec=0.5)

    try:
        fn(metrics)
    finally:
        metrics.stop_sampling()

    summary = metrics.summary()
    print(f"\n[压测] {name} 结束，汇总：")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    return {
        "scenario": name,
        "metrics": summary,
    }


def run_all(scenarios: dict[str, Callable[[MetricsCollector], None]]) -> list[dict]:
    """运行全部场景，返回列表"""
    results = []
    for name, fn in scenarios.items():
        results.append(run_scenario(name, fn))

    print(f"\n{'=' * 60}")
    print("[压测] 全部场景完成，对比汇总：")
    print(f"{'=' * 60}")
    for r in results:
        m = r["metrics"]
        print(
            f"  {r['scenario']}: "
            f"throughput={m['throughput_tasks_per_sec']} t/s, "
            f"p95={m['p95_latency_ms']} ms, "
            f"err={m['error_rate']}, "
            f"oom={m['oom_count']}, "
            f"deadlock={m['deadlock_count']}"
        )

    # 写出 JSON 报告
    report_path = Path("bench_report.json")
    report_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n[压测] 详细报告已写入：{report_path.resolve()}")
    return results


if __name__ == "__main__":
    print("请从 bench.scenarios 导入场景并调用 run_all()")
