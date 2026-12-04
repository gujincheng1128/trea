#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m3-integrated 重载压测脚本（5大类场景）。

场景：
  压测0 基准预热
  压测1 大批量知识蒸馏（MemorySystemSafe.batch_write + recall）
  压测2 高并发触发引擎 + 大批量蒸馏（线程混合）
  压测3 高频触发引擎（短任务高频轰炸，屏蔽 print）
  压测4 GEPA 大规模进化（单进程回退，避免 Windows spawn Queue 问题）
  压测5 连续闭环处理（蒸馏 -> run -> 再蒸馏循环）
"""
from __future__ import annotations

import contextlib
import gc
import json
import os
import shutil
import statistics
import sys
import threading
import time
import tracemalloc
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

from m3_integrated.memory_safe import MemorySystemSafe, MemoryEntry  # noqa: E402
from m3_integrated.core import M3Integrated  # noqa: E402
from m3_integrated.evolution import EvolutionEngine  # noqa: E402

BASE = Path(__file__).resolve().parent.parent
WS = BASE / "workspace_stress"

REPORT = {
    "skill": "m3-integrated",
    "version": "1.0.0",
    "started_at": "",
    "platform": sys.platform,
    "python": sys.version,
    "suites": {},
}


def now_iso() -> str:
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def clean_ws() -> None:
    if WS.exists():
        shutil.rmtree(WS, ignore_errors=True)
    WS.mkdir(parents=True, exist_ok=True)


def pctil(data: list[float], p: float) -> float:
    if not data:
        return 0.0
    s = sorted(data)
    k = (len(s) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def mem_mb() -> float:
    try:
        if tracemalloc.is_tracing():
            _, peak = tracemalloc.get_traced_memory()
            return peak / 1024 / 1024
    except Exception:
        pass
    return 0.0


def run_suite(name: str, fn) -> dict:
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()
    mem_before = mem_mb()
    try:
        result = fn()
    finally:
        t1 = time.perf_counter()
        mem_after = mem_mb()
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    elapsed = t1 - t0
    suite = {
        "name": name,
        "started_at": now_iso(),
        "elapsed_s": round(elapsed, 4),
        "mem_before_mb": round(mem_before, 2),
        "mem_after_mb": round(mem_after, 2),
        "mem_delta_mb": round(mem_after - mem_before, 2),
        "tracemalloc_peak_mb": round(peak / 1024 / 1024, 4),
    }
    if isinstance(result, dict) and result.get("error"):
        suite["error"] = result["error"]
    suite.update(result)
    REPORT["suites"][name] = suite
    return suite


def silent(fn):
    """屏蔽 stdout，避免 check_and_evolve 的大量打印拖慢压测。"""
    def wrapper(*args, **kwargs):
        with contextlib.redirect_stdout(open(os.devnull, "w")):
            return fn(*args, **kwargs)
    return wrapper


# ===========================================================================
# 压测0：基准预热
# ===========================================================================
def suite0_baseline() -> dict:
    proj = WS / "s0"
    m3 = M3Integrated(project_path=str(proj))
    with contextlib.redirect_stdout(open(os.devnull, "w")):
        r = m3.run(
            task="基准预热单次闭环",
            language="python",
            tdd=True,
            acceptance={},
            remember=True,
            consolidate=False,
        )
    mem = MemorySystemSafe(WS / "s0_mem")
    e = MemoryEntry(layer="HOT", content="基准预热单条蒸馏", importance=7, tags=["baseline"])
    path = mem.store(e)
    eng = EvolutionEngine(WS / "s0_gepa")
    with contextlib.redirect_stdout(open(os.devnull, "w")):
        triggered = eng.check_and_evolve("基准预热GEPA")
    return {
        "run_state": r.state,
        "run_memory_written": r.memory_written,
        "single_store_path": bool(path),
        "gepa_triggered": triggered,
    }


# ===========================================================================
# 压测1：大批量知识蒸馏（批量离线蒸馏）
# ===========================================================================
def suite1_batch_distill() -> dict:
    n_total = 5000
    mem = MemorySystemSafe(WS / "s1_mem")
    items = [
        MemoryEntry(
            layer="HOT",
            content=f"批量蒸馏知识项 {i}: 模块化设计原则，接口隔离，单一职责，场景 {i % 20}",
            importance=7,
            tags=["batch", "knowledge"],
        )
        for i in range(n_total)
    ]

    t0 = time.perf_counter()
    latencies = []
    batch = 200
    added = 0
    for start in range(0, n_total, batch):
        bt = time.perf_counter()
        res = mem.batch_write(items[start:start + batch], fsync_every=50, bulk_mode=True)
        latencies.append(time.perf_counter() - bt)
        added += len(res)
    t1 = time.perf_counter()

    recall_lats = []
    for _ in range(100):
        bt = time.perf_counter()
        mem.recall("批量蒸馏", k=5)
        recall_lats.append(time.perf_counter() - bt)
    recall_lats.sort()

    stats = mem.stats()
    latencies.sort()
    return {
        "input_total": n_total,
        "added_total": added,
        "knowledge_files_by_layer": stats,
        "total_s": round(t1 - t0, 4),
        "throughput_per_s": round(n_total / (t1 - t0), 2),
        "p95_batch_ms": round(pctil(latencies, 95) * 1000, 2),
        "max_batch_ms": round(max(latencies) * 1000, 2),
        "recall_p95_us": round(pctil(recall_lats, 95) * 1_000_000, 2),
    }


# ===========================================================================
# 压测2：高并发触发引擎 + 大批量知识蒸馏（混合）
# ===========================================================================
def suite2_mixed_concurrent() -> dict:
    n_trigger_ops = 20000
    n_distill_items = 3000

    eng = EvolutionEngine(WS / "s2_gepa")
    silent_check = silent(eng.check_and_evolve)
    mem = MemorySystemSafe(WS / "s2_mem")

    errors = []
    latch = threading.Barrier(2)

    def trigger_worker():
        try:
            latch.wait()
            for i in range(n_trigger_ops // 2):
                silent_check(f"并发触发 {i}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"trigger: {e}")

    def distill_worker():
        try:
            latch.wait()
            items = [
                MemoryEntry(
                    layer="HOT",
                    content=f"混合蒸馏项 {j}: 并发蒸馏压测内容，场景 {j % 30}",
                    importance=6,
                    tags=["mixed", "distill"],
                )
                for j in range(n_distill_items // 2)
            ]
            mem.batch_write(items, fsync_every=50)
        except Exception as e:  # noqa: BLE001
            errors.append(f"distill: {e}")

    th1 = threading.Thread(target=trigger_worker)
    th2 = threading.Thread(target=distill_worker)
    t0 = time.perf_counter()
    th1.start()
    th2.start()
    th1.join()
    th2.join()
    t1 = time.perf_counter()

    stats = mem.stats()
    return {
        "trigger_ops": n_trigger_ops,
        "distill_items": n_distill_items,
        "elapsed_s": round(t1 - t0, 4),
        "throughput_ops_per_s": round((n_trigger_ops + n_distill_items) / (t1 - t0), 2),
        "errors": errors[:5],
        "error_count": len(errors),
        "memory_files_by_layer": stats,
    }


# ===========================================================================
# 压测3：高频触发引擎（短任务高频轰炸）
# ===========================================================================
def suite3_high_freq_trigger() -> dict:
    n_ops = 200000
    eng = EvolutionEngine(WS / "s3_gepa")
    silent_check = silent(eng.check_and_evolve)

    latencies = []
    t0 = time.perf_counter()
    for i in range(n_ops):
        bt = time.perf_counter()
        silent_check(f"hf {i}")
        latencies.append(time.perf_counter() - bt)
    t1 = time.perf_counter()

    latencies.sort()
    return {
        "ops": n_ops,
        "total_s": round(t1 - t0, 4),
        "throughput_ops_per_s": round(n_ops / (t1 - t0), 2),
        "op_p95_us": round(pctil(latencies, 95) * 1_000_000, 2),
        "op_max_us": round(max(latencies) * 1_000_000, 2),
    }


# ===========================================================================
# 压测4：GEPA 大规模进化（单进程回退，避免 Windows spawn Queue 问题）
# ===========================================================================
def suite4_gepa_scale() -> dict:
    cases = [
        ("pop_small", 4),
        ("pop_med", 8),
        ("pop_large", 16),
    ]
    results = []
    silent_check = None
    for name, num_tasks in cases:
        eng = EvolutionEngine(WS / f"s4_gepa_{name}", use_mp=False)
        if silent_check is None:
            silent_check = silent(eng.check_and_evolve)
        tasks = [f"GEPA进化任务 {name}-{i}" for i in range(num_tasks)]
        t0 = time.perf_counter()
        for i, task in enumerate(tasks):
            silent_check(task)
        t1 = time.perf_counter()
        results.append({
            "case": name,
            "num_tasks": num_tasks,
            "elapsed_s": round(t1 - t0, 4),
            "throughput_per_s": round(num_tasks / (t1 - t0), 2),
        })
    return {"cases": results}


# ===========================================================================
# 压测5：连续闭环处理（蒸馏->run->再蒸馏循环）
# ===========================================================================
def suite5_closed_loop() -> dict:
    cycles = 30
    proj = WS / "s5"
    m3 = M3Integrated(project_path=str(proj))
    mem = MemorySystemSafe(WS / "s5_mem")

    cycle_lats = []
    files_total = 0
    errors = 0
    t_start = time.perf_counter()
    for c in range(cycles):
        bt = time.perf_counter()
        try:
            mem.store(MemoryEntry(
                layer="HOT",
                content=f"闭环蒸馏 {c}: 优化 Python 函数性能，场景 {c % 10}",
                importance=7,
                tags=["loop", "distill"],
            ))
            r = m3.run(
                task=f"闭环 {c} 编码",
                language="python",
                tdd=False,
                acceptance={},
                remember=True,
                consolidate=False,
            )
            files_total += len(r.files)
            mem.store(MemoryEntry(
                layer="HOT",
                content=f"闭环 {c} 再蒸馏: 状态 {r.state}, 文件 {len(r.files)}",
                importance=6,
                tags=["loop", "redistill"],
            ))
            cycle_lats.append(time.perf_counter() - bt)
        except Exception:
            errors += 1
    t_end = time.perf_counter()

    mem.consolidate()
    stats = mem.stats()
    cycle_lats.sort()
    return {
        "cycles": cycles,
        "total_s": round(t_end - t_start, 4),
        "avg_cycle_ms": round(statistics.mean(cycle_lats) * 1000, 2) if cycle_lats else 0,
        "p95_cycle_ms": round(pctil(cycle_lats, 95) * 1000, 2),
        "max_cycle_ms": round(max(cycle_lats) * 1000, 2) if cycle_lats else 0,
        "files_total": files_total,
        "errors": errors,
        "memory_files_by_layer": stats,
    }


# ===========================================================================
# 主入口
# ===========================================================================
def main() -> int:
    REPORT["started_at"] = now_iso()
    clean_ws()

    suites = [
        ("suite0_baseline", suite0_baseline),
        ("suite1_batch_distill", suite1_batch_distill),
        ("suite2_mixed_concurrent", suite2_mixed_concurrent),
        ("suite3_high_freq_trigger", suite3_high_freq_trigger),
        ("suite4_gepa_scale", suite4_gepa_scale),
        ("suite5_closed_loop", suite5_closed_loop),
    ]

    for name, fn in suites:
        try:
            s = run_suite(name, fn)
            print(f"[OK] {name}: {s.get('elapsed_s', 0)}s, error={s.get('error') is not None}")
        except Exception as e:  # noqa: BLE001
            import traceback
            REPORT["suites"][name] = {
                "name": name,
                "error": f"{type(e).__name__}: {e}",
                "traceback": traceback.format_exc(),
            }
            print(f"[FAIL] {name}: {e}")

    REPORT["finished_at"] = now_iso()
    report_path = WS / "stress_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 60)
    print(" m3-integrated 压力测试报告摘要")
    print("=" * 60)
    for name, s in REPORT["suites"].items():
        if s.get("error"):
            print(f"  {name}: FAIL - {s['error']}")
            continue
        line = f"  {name}: {s['elapsed_s']}s | mem_delta={s['mem_delta_mb']}MB"
        if "throughput_per_s" in s:
            line += f" | throughput={s['throughput_per_s']}/s"
        if "p95_batch_ms" in s:
            line += f" | p95={s['p95_batch_ms']}ms"
        if "op_p95_us" in s:
            line += f" | op_p95={s['op_p95_us']}us"
        if "avg_cycle_ms" in s:
            line += f" | avg_cycle={s['avg_cycle_ms']}ms"
        if "p95_cycle_ms" in s:
            line += f" | p95_cycle={s['p95_cycle_ms']}ms"
        print(line)
    print(f"\n详细报告: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
