"""ai-coding-pipeline 重载压测脚本（5 大类场景）

压测 0: 基准预热
压测 1: 大批量知识蒸馏（批量 Pipeline.run）
压测 2: 高并发触发引擎 + 大批量蒸馏（并发混合）
压测 3: 高频触发引擎（短任务高频轰炸）
压测 4: GEPA 大规模进化（大规模 run_batch）
压测 5: 连续闭环处理（蒸馏→run→再蒸馏循环）
"""
from __future__ import annotations

import concurrent.futures
import gc
import json
import shutil
import threading
import time
import tracemalloc
from pathlib import Path

WORKSPACE = Path(__file__).parent / "workspace_stress"


def _clean():
    if WORKSPACE.exists():
        shutil.rmtree(WORKSPACE, ignore_errors=True)
    WORKSPACE.mkdir(parents=True, exist_ok=True)


def _mem_mb() -> float:

    try:
        return tracemalloc.get_traced_memory()[0] / (1024 * 1024)
    except Exception:  # noqa: BLE001 - 压测需捕获所有异常以统计失败数
        return 0.0


def _pct(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(max(int(q * len(sorted_vals)) - 1, 0), len(sorted_vals) - 1)
    return sorted_vals[idx]


def run_all() -> dict:
    import sys

    _skill_dir = str(Path(__file__).resolve().parent)
    if _skill_dir not in sys.path:
        sys.path.insert(0, _skill_dir)
    from ai_coding_pipeline import Pipeline

    _clean()
    report = {"skill": "ai-coding-pipeline", "version": "1.0.0", "suites": {}}
    tracemalloc.start()

    # ===== 压测 0: 基准预热 =====
    p = Pipeline(project_path=str(WORKSPACE / "s0"))
    latencies = []
    t0 = time.perf_counter()
    mem0 = _mem_mb()
    r = p.run(task="基准预热单次闭环", language="python", tdd=True, acceptance={})
    latencies.append((time.perf_counter() - t0) * 1000)
    mem1 = _mem_mb()
    report["suites"]["suite0_baseline"] = {
        "elapsed_s": round(time.perf_counter() - t0, 4),
        "mem_delta_mb": round(mem1 - mem0, 2),
        "state": r["state"],
        "files": len(r["files"]),
    }
    gc.collect()

    # ===== 压测 1: 大批量知识蒸馏（500次 run） =====
    proj1 = WORKSPACE / "s1"
    p1 = Pipeline(project_path=str(proj1))
    count = 500
    t0 = time.perf_counter()
    mem0 = _mem_mb()
    errors = 0
    batch_lats = []
    for i in range(count):
        ts = time.perf_counter()
        try:
            p1.run(task=f"蒸馏任务{i}", language="python", tdd=False, acceptance={})
            batch_lats.append((time.perf_counter() - ts) * 1000)
        except Exception:  # noqa: BLE001 - 压测需捕获所有异常以统计失败数
            errors += 1
    elapsed = time.perf_counter() - t0
    mem1 = _mem_mb()
    batch_lats.sort()
    report["suites"]["suite1_batch_distill"] = {
        "count": count,
        "elapsed_s": round(elapsed, 4),
        "mem_delta_mb": round(mem1 - mem0, 2),
        "throughput_per_s": round(count / elapsed, 2),
        "p95_ms": round(_pct(batch_lats, 0.95), 2),
        "p99_ms": round(_pct(batch_lats, 0.99), 2),
        "errors": errors,
    }
    gc.collect()

    # ===== 压测 2: 高并发混合（50线程 × 200次 run） =====
    proj2 = WORKSPACE / "s2"
    proj2.mkdir(parents=True, exist_ok=True)
    workers = 10
    per_worker = 50
    errors = 0
    completed = 0
    lock = threading.Lock()
    all_lats = []

    def worker(wid: int):
        nonlocal completed, errors
        p_local = Pipeline(project_path=str(proj2 / f"w{wid}"))
        local_lats = []
        for i in range(per_worker):
            ts = time.perf_counter()
            try:
                p_local.run(task=f"并发{wid}_{i}", tdd=False, acceptance={})
                local_lats.append((time.perf_counter() - ts) * 1000)
            except Exception:  # noqa: BLE001 - 压测需捕获所有异常以统计失败数
                with lock:
                    errors += 1
        with lock:
            completed += per_worker
            all_lats.extend(local_lats)

    t0 = time.perf_counter()
    mem0 = _mem_mb()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker, w) for w in range(workers)]
        concurrent.futures.wait(futures)
    elapsed = time.perf_counter() - t0
    mem1 = _mem_mb()
    all_lats.sort()
    total_ops = workers * per_worker
    report["suites"]["suite2_mixed_concurrent"] = {
        "workers": workers,
        "per_worker": per_worker,
        "total_ops": total_ops,
        "completed": completed,
        "elapsed_s": round(elapsed, 4),
        "mem_delta_mb": round(mem1 - mem0, 2),
        "throughput_ops_per_s": round(total_ops / elapsed, 2),
        "p95_ms": round(_pct(all_lats, 0.95), 2),
        "errors": errors,
    }
    gc.collect()

    # ===== 压测 3: 高频触发引擎（5000次轻量 run） =====
    proj3 = WORKSPACE / "s3"
    p3 = Pipeline(project_path=str(proj3))
    count = 5000
    t0 = time.perf_counter()
    mem0 = _mem_mb()
    errors = 0
    op_lats = []
    for i in range(count):
        ts = time.perf_counter()
        try:
            p3.run(task="hf", tdd=False, acceptance={})
        except Exception:  # noqa: BLE001 - 压测需捕获所有异常以统计失败数
            errors += 1
        op_lats.append((time.perf_counter() - ts) * 1_000_000)
    elapsed = time.perf_counter() - t0
    mem1 = _mem_mb()
    op_lats.sort()
    report["suites"]["suite3_high_freq"] = {
        "ops": count,
        "elapsed_s": round(elapsed, 4),
        "mem_delta_mb": round(mem1 - mem0, 2),
        "throughput_ops_per_s": round(count / elapsed, 2),
        "op_p95_us": round(_pct(op_lats, 0.95), 2),
        "errors": errors,
    }
    gc.collect()

    # ===== 压测 4: GEPA 大规模进化（批量 run，模拟进化轮次） =====
    proj4 = WORKSPACE / "s4"
    p4 = Pipeline(project_path=str(proj4))
    rounds = 100
    t0 = time.perf_counter()
    mem0 = _mem_mb()
    errors = 0
    round_lats = []
    for r in range(rounds):
        ts = time.perf_counter()
        try:
            p4.run(task=f"GEPA轮次{r}", tdd=False, acceptance={})
            round_lats.append((time.perf_counter() - ts) * 1000)
        except Exception:  # noqa: BLE001 - 压测需捕获所有异常以统计失败数
            errors += 1
    elapsed = time.perf_counter() - t0
    mem1 = _mem_mb()
    round_lats.sort()
    report["suites"]["suite4_gepa_scale"] = {
        "rounds": rounds,
        "elapsed_s": round(elapsed, 4),
        "mem_delta_mb": round(mem1 - mem0, 2),
        "throughput_per_s": round(rounds / elapsed, 2),
        "p95_ms": round(_pct(round_lats, 0.95), 2),
        "errors": errors,
    }
    gc.collect()

    # ===== 压测 5: 连续闭环（蒸馏→run→再蒸馏，30轮） =====
    proj5 = WORKSPACE / "s5"
    p5 = Pipeline(project_path=str(proj5))
    cycles = 30
    t0 = time.perf_counter()
    mem0 = _mem_mb()
    errors = 0
    cycle_lats = []
    files_total = 0
    for c in range(cycles):
        ts = time.perf_counter()
        try:
            r = p5.run(task=f"闭环{c}蒸馏", tdd=True, acceptance={})
            files_total += len(r["files"])
            r2 = p5.run(task=f"闭环{c}推理", tdd=False, acceptance={})
            files_total += len(r2["files"])
            cycle_lats.append((time.perf_counter() - ts) * 1000)
        except Exception:  # noqa: BLE001 - 压测需捕获所有异常以统计失败数
            errors += 1
    elapsed = time.perf_counter() - t0
    mem1 = _mem_mb()
    cycle_lats.sort()
    report["suites"]["suite5_closed_loop"] = {
        "cycles": cycles,
        "elapsed_s": round(elapsed, 4),
        "mem_delta_mb": round(mem1 - mem0, 2),
        "avg_cycle_ms": round(sum(cycle_lats) / len(cycle_lats), 2) if cycle_lats else 0,
        "p95_cycle_ms": round(_pct(cycle_lats, 0.95), 2),
        "files_total": files_total,
        "errors": errors,
    }

    tracemalloc.stop()
    return report


if __name__ == "__main__":
    r = run_all()
    print("\n" + "=" * 60)
    print(" ai-coding-pipeline 压力测试报告摘要")
    print("=" * 60)
    for name, s in r["suites"].items():
        print(f"  {name}: {json.dumps(s, ensure_ascii=False)}")
    out = WORKSPACE / "stress_report.json"
    out.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n详细报告: {out}")