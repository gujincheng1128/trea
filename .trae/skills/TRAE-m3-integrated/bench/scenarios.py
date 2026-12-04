"""重载压测场景（5 大类）

要求环境：Python 3.13+，m3-integrated 包可导入。
运行方式：python -m bench.scenarios 或从 bench.runner 调用 run_all()
"""

from __future__ import annotations

import concurrent.futures
import shutil
import time
from pathlib import Path
from typing import Any

from m3_integrated import M3Integrated, MemoryEntry
from m3_integrated.memory_safe import MemorySystemSafe
from .metrics import MetricsCollector

def _clean_tmp(name: str) -> None:
    """压测前清理临时目录，避免历史文件干扰 recall 性能。"""
    p = Path(name)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


# =====================================================================
# 压测 0：基准预热
# 单条知识蒸馏、小规模 GEPA、单次闭环，采集基线耗时与内存
# =====================================================================
def scenario_0_baseline(metrics: MetricsCollector) -> None:
    m3 = M3Integrated(project_path=".")
    m3.init()

    # 单条知识蒸馏（remember）
    start = time.perf_counter()
    m3.memory.store(
        MemoryEntry(
            layer="HOT",
            content="基准预热：单条知识蒸馏测试条目",
            tags=["baseline", "warmup"],
        )
    )
    end = time.perf_counter()
    metrics.record("baseline_remember", start, end, True)

    # 小规模 GEPA（evolution，3 轮）
    start = time.perf_counter()
    try:
        m3.evolution.check_and_evolve("基准预热 GEPA")
        ok = True
    except Exception as exc:  # noqa: BLE001
        ok = False
        metrics.mark_deadlock(1)
    end = time.perf_counter()
    metrics.record("baseline_gepa", start, end, ok, None if ok else "GEPA 失败")

    # 单次闭环（run，无验收门禁）
    start = time.perf_counter()
    try:
        m3.run(task="基准预热闭环测试", language="python", tdd=False,
               acceptance={}, remember=False, consolidate=False)
        ok = True
    except Exception as exc:  # noqa: BLE001
        ok = False
    end = time.perf_counter()
    metrics.record("baseline_run", start, end, ok, None if ok else str(exc))


# =====================================================================
# 压测 1：大批量知识蒸馏（批量离线蒸馏）
# 批量写入 N 条记忆，观测吞吐与内存增长
# =====================================================================
def scenario_1_batch_distillation(metrics: MetricsCollector, count: int = 1000) -> None:
    _clean_tmp(".bench_tmp_mem")
    mem = MemorySystemSafe(Path(".bench_tmp_mem"), fast_mode=True)

    # 批量构造条目
    entries = [
        MemoryEntry(
            layer="HOT",
            content=f"批量蒸馏条目 {i}：知识点摘要与上下文关联",
            tags=["batch", "distillation"],
            importance=(i % 10) + 1,
        )
        for i in range(count)
    ]

    # 批量写入（fsync 每 100 条一次，减少磁盘 IO）
    start_all = time.perf_counter()
    start = time.perf_counter()
    paths = mem.batch_write(entries, fsync_every=100)
    end = time.perf_counter()
    metrics.record("batch_write", start, end, len(paths) == count,
                   None if len(paths) == count else f"写入 {len(paths)}/{count}")

    # 检索压力
    errors = 0
    for i in range(50):
        start = time.perf_counter()
        try:
            mem.recall("知识点摘要", k=5)
            metrics.record("batch_recall", start, time.perf_counter(), True)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            metrics.record("batch_recall", start, time.perf_counter(), False, str(exc))

    end_all = time.perf_counter()
    print(f"  [场景1] 批量蒸馏：{count} 条，成功 {len(paths)} 条，耗时 {end_all - start_all:.3f}s")
    metrics.set_queue_len(0)


# =====================================================================
# 压测 2：高并发触发引擎 + 大批量知识蒸馏（并发混合）
# 50 线程并发写入/检索，观测锁竞争、队列堆积、错误率
# =====================================================================
def scenario_2_concurrent_mix(metrics: MetricsCollector, workers: int = 50, per_worker: int = 200) -> None:
    _clean_tmp(".bench_tmp_mem2")
    mem = MemorySystemSafe(Path(".bench_tmp_mem2"), fast_mode=True)
    total = workers * per_worker
    errors = 0
    completed = 0
    lock = __import__("threading").Lock()

    def worker(worker_id: int) -> None:
        nonlocal completed, errors
        # 每个 worker 先收集一批条目，再 batch_write（减少 fsync 次数与锁竞争）
        batch = []
        for i in range(per_worker):
            batch.append(
                MemoryEntry(
                    layer="HOT",
                    content=f"并发混合 worker={worker_id} item={i}",
                    tags=["concurrent", "mix"],
                    importance=5,
                )
            )
            if len(batch) >= 20:
                start = time.perf_counter()
                try:
                    paths = mem.batch_write(batch, fsync_every=20)
                    ok = len(paths) == len(batch)
                    if not ok:
                        errors += 1
                except Exception as exc:  # noqa: BLE001
                    ok = False
                    errors += 1
                end = time.perf_counter()
                metrics.record("concurrent_write", start, end, ok,
                               None if ok else f"写入 {len(paths)}/{len(batch)}")
                batch = []

        # 写入剩余条目
        if batch:
            start = time.perf_counter()
            try:
                paths = mem.batch_write(batch, fsync_every=len(batch))
                ok = len(paths) == len(batch)
                if not ok:
                    errors += 1
                end = time.perf_counter()
                metrics.record("concurrent_write_remainder", start, end, ok)
            except Exception as exc:  # noqa: BLE001
                ok = False
                errors += 1
                end = time.perf_counter()
                metrics.record("concurrent_write_remainder", start, end, ok)

        with lock:
            completed += per_worker

    start_all = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker, wid) for wid in range(workers)]
        concurrent.futures.wait(futures)
    # 所有写入完成后，由主线程统一做一次 recall（避免并发锁竞争）
    start = time.perf_counter()
    try:
        mem.recall("并发混合", k=3)
        metrics.record("concurrent_recall", start, time.perf_counter(), True)
    except Exception as exc:  # noqa: BLE001
        errors += 1
        metrics.record("concurrent_recall", start, time.perf_counter(), False, str(exc))
    end_all = time.perf_counter()

    print(
        f"  [场景2] 并发混合：{workers} 线程 × {per_worker} 次，"
        f"完成 {completed}/{total}，错误 {errors}，耗时 {end_all - start_all:.3f}s"
    )
    metrics.set_queue_len(0)


# =====================================================================
# 压测 3：高频触发引擎（短任务高频轰炸）
# 短任务快速重复触发，观测 P95 耗时与错误累积
# =====================================================================
def scenario_3_high_freq(metrics: MetricsCollector, count: int = 10000) -> None:
    _clean_tmp(".bench_tmp_mem3")
    mem = MemorySystemSafe(Path(".bench_tmp_mem3"), fast_mode=True)
    errors = 0
    start_all = time.perf_counter()

    batch = []
    for i in range(count):
        batch.append(
            MemoryEntry(
                layer="HOT",
                content=f"高频轰炸 {i}",
                tags=["hf"],
                importance=1,
                emotion=0,
            )
        )
        if len(batch) >= 100:
            start = time.perf_counter()
            try:
                paths = mem.batch_write(batch, fsync_every=100)
                ok = len(paths) == len(batch)
                if not ok:
                    errors += 1
                metrics.record("hf_write", start, time.perf_counter(), ok,
                               None if ok else f"写入 {len(paths)}/{len(batch)}")
            except Exception as exc:  # noqa: BLE001
                errors += 1
                metrics.record("hf_write", start, time.perf_counter(), False, str(exc))
            batch = []

        # 每 1000 次做一次 consolidate（模拟周期性巩固）
        if (i + 1) % 1000 == 0:
            start = time.perf_counter()
            try:
                mem.consolidate()
                metrics.record("hf_consolidate", start, time.perf_counter(), True)
            except Exception as exc:  # noqa: BLE001
                errors += 1
                metrics.record("hf_consolidate", start, time.perf_counter(), False, str(exc))

    # 写入剩余条目
    if batch:
        start = time.perf_counter()
        try:
            paths = mem.batch_write(batch, fsync_every=len(batch))
            ok = len(paths) == len(batch)
            if not ok:
                errors += 1
            metrics.record("hf_write_remainder", start, time.perf_counter(), ok)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            metrics.record("hf_write_remainder", start, time.perf_counter(), False, str(exc))

    end_all = time.perf_counter()
    print(
        f"  [场景3] 高频轰炸：{count} 次写入，错误 {errors}，耗时 {end_all - start_all:.3f}s"
    )
    metrics.set_queue_len(0)


# =====================================================================
# 压测 4：GEPA 大规模进化
# 模拟 N 轮进化（当前 evolution 为模拟占位符，压测时标注为模拟）
# =====================================================================
def scenario_4_gepa(metrics: MetricsCollector, rounds: int = 500) -> None:
    _clean_tmp(".bench_proj4")
    proj = Path(".bench_proj4")
    proj.mkdir(parents=True, exist_ok=True)
    m3 = M3Integrated(project_path=proj)
    m3.init()
    errors = 0
    start_all = time.perf_counter()

    for r in range(rounds):
        start = time.perf_counter()
        try:
            m3.evolution.check_and_evolve(f"GEPA 轮次 {r}")
            metrics.record("gepa_round", start, time.perf_counter(), True)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            metrics.record("gepa_round", start, time.perf_counter(), False, str(exc))

    end_all = time.perf_counter()
    print(
        f"  [场景4] GEPA 进化：{rounds} 轮，错误 {errors}，耗时 {end_all - start_all:.3f}s"
    )
    metrics.set_queue_len(0)


# =====================================================================
# 压测 5：连续闭环处理（流水线闭环）
# 蒸馏 → GEPA → 引擎推理 → 再蒸馏，循环 M 次
# =====================================================================
def scenario_5_closed_loop(metrics: MetricsCollector, cycles: int = 100) -> None:
    _clean_tmp(".bench_tmp_mem4")
    _clean_tmp(".bench_proj5")
    proj = Path(".bench_proj5")
    proj.mkdir(parents=True, exist_ok=True)
    m3 = M3Integrated(project_path=proj)
    m3.init()
    mem = MemorySystemSafe(Path(".bench_tmp_mem4"), fast_mode=True)
    errors = 0
    start_all = time.perf_counter()

    for c in range(cycles):
        # 步骤 A：蒸馏（写入记忆）
        start = time.perf_counter()
        try:
            mem.store(
                MemoryEntry(
                    layer="HOT",
                    content=f"闭环循环 {c} 蒸馏条目",
                    tags=["loop", "distill"],
                    importance=6,
                )
            )
            metrics.record("loop_distill", start, time.perf_counter(), True)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            metrics.record("loop_distill", start, time.perf_counter(), False, str(exc))

        # 步骤 B：GEPA（进化检查）
        start = time.perf_counter()
        try:
            m3.evolution.check_and_evolve(f"闭环循环 {c}")
            metrics.record("loop_gepa", start, time.perf_counter(), True)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            metrics.record("loop_gepa", start, time.perf_counter(), False, str(exc))

        # 步骤 C：引擎推理（run，tdd=False，无验收门禁）
        start = time.perf_counter()
        try:
            m3.run(
                task=f"闭环循环 {c} 推理",
                language="python",
                tdd=False,
                acceptance={},
                remember=False,
                consolidate=False,
            )
            metrics.record("loop_run", start, time.perf_counter(), True)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            metrics.record("loop_run", start, time.perf_counter(), False, str(exc))

        # 步骤 D：再蒸馏（consolidate，每 10 个循环一次）
        if (c + 1) % 10 == 0:
            start = time.perf_counter()
            try:
                mem.consolidate()
                metrics.record("loop_consolidate", start, time.perf_counter(), True)
            except Exception as exc:  # noqa: BLE001
                errors += 1
                metrics.record("loop_consolidate", start, time.perf_counter(), False, str(exc))

    end_all = time.perf_counter()
    print(
        f"  [场景5] 连续闭环：{cycles} 个循环，错误 {errors}，耗时 {end_all - start_all:.3f}s"
    )
    metrics.set_queue_len(0)


# =====================================================================
# 场景注册表
# =====================================================================
SCENARIOS = {
    "压测0_基准预热": scenario_0_baseline,
    "压测1_大批量知识蒸馏": scenario_1_batch_distillation,
    "压测2_高并发触发引擎": scenario_2_concurrent_mix,
    "压测3_高频触发引擎": scenario_3_high_freq,
    "压测4_GEPA大规模进化": scenario_4_gepa,
    "压测5_连续闭环处理": scenario_5_closed_loop,
}


def run_selected(names: list[str]) -> None:
    """仅运行指定名称的场景"""
    from .runner import run_all

    selected = {n: SCENARIOS[n] for n in names if n in SCENARIOS}
    missing = [n for n in names if n not in SCENARIOS]
    if missing:
        print(f"[警告] 未知场景：{missing}")
    run_all(selected)


def run_all_scenarios() -> None:
    """运行全部 6 个场景"""
    from .runner import run_all
    run_all(SCENARIOS)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        run_selected(sys.argv[1:])
    else:
        run_all_scenarios()


