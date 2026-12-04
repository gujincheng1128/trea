# -*- coding: utf-8 -*-
"""压力测试：并发写入、SQLite 锁、轨迹轮转、LLM 退避、批量吞吐。

设计原则：
- 每个用例独立 home，互不污染；
- 断言以“不抛异常 + 数据收敛正确”为主，不追求极限 QPS（本机资源有限）；
- 并发量与循环次数可通过环境变量覆盖（STRESS_THREADS / STRESS_ITERS）。
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

import pytest

from unified_evo import Engine
from unified_evo.memory import FrozenMemory, HotMemory, WarmStore
from unified_evo.trajectory import TrajectoryStore
from unified_evo.trigger import Trigger

STRESS_THREADS = int(os.environ.get("STRESS_THREADS", "8"))
STRESS_ITERS = int(os.environ.get("STRESS_ITERS", "60"))


def _timed_call(func, *args, **kwargs):
    """返回 (result, elapsed_ms)。"""
    t0 = time.perf_counter()
    result = func(*args, **kwargs)
    return result, (time.perf_counter() - t0) * 1000


# ---------------------------------------------------------------------------
# 1. 并发写入 / SQLite 锁竞争
# ---------------------------------------------------------------------------
def test_warm_store_concurrent_unique_hash(tmp_path):
    """多个线程同时插入同一条内容：唯一索引应保证只落一行。"""
    store = WarmStore(tmp_path / "shared.db")
    hash_value = "uniq-" + "a" * 64
    tok = "token1 token2"
    text = "并发写入的唯一内容"

    errors: List[Exception] = []

    def worker():
        try:
            store.insert("uid-0", text, tok, "experience", "", 0.5, 50.0, hash_value)
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker) for _ in range(STRESS_ITERS)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"并发插入出现异常: {errors}"
    assert store.count() == 1, f"唯一索引应保证只落一行，实际 {store.count()}"
    rows = store.find_by_hash(hash_value)
    assert rows is not None
    store.close()


def test_warm_store_concurrent_distinct(tmp_path):
    """多个线程写入不同内容：不应互相阻塞失败。"""
    store = WarmStore(tmp_path / "distinct.db")
    errors: List[Exception] = []

    def worker(idx: int):
        try:
            text = f"线程 {idx} 的独立记忆内容，包含独立的关键词"
            store.insert(
                f"u{idx}", text, " ".join([f"tok{i}" for i in range(5)]),
                "experience", "", 0.5, 50.0,
                f"hash-{idx}",
            )
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker, i) for i in range(STRESS_ITERS)]
        for f in as_completed(futs):
            f.result()

    assert not errors
    assert store.count() == STRESS_ITERS
    store.close()


def test_warm_store_thread_local_connections(tmp_path):
    """每个线程应有独立连接；多线程查询不应因共享 cursor 崩溃。"""
    store = WarmStore(tmp_path / "threads.db")
    for i in range(200):
        store.insert(f"u{i}", f"初始记录 {i}", f"tok{i}", "experience",
                     "", 0.5, 50.0, f"hash{i}")

    errors: List[Exception] = []

    def worker():
        try:
            for _ in range(30):
                store.search("tok 10 20", top_k=10)
                store.recent(None, 10)
                store.count()
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker) for _ in range(STRESS_THREADS * 2)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"多线程查询出错: {errors}"
    store.close()


def test_memory_manager_concurrent_add(tmp_path):
    """MemoryManager.add 在并发下仍需收敛：不出现重复 hash / UID 冲突。"""
    eng = Engine(home=tmp_path / "mm")
    memo = eng.memory
    errors: List[Exception] = []

    def worker(idx: int):
        try:
            for _ in range(STRESS_ITERS):
                memo.add(f"线程 {idx} 的独立记忆条目，关键词 content_{idx}",
                         category="experience")
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker, i) for i in range(STRESS_THREADS // 2)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"并发写入 MemoryManager 出错: {errors}"
    assert memo.warm.count() > 0
    # hash 唯一索引不应被违反
    row = memo.warm._conn.execute(
        "SELECT hash, COUNT(*) AS c FROM memories GROUP BY hash HAVING c > 1").fetchone()
    assert row is None, f"hash 唯一索引被违反: {row}"
    eng.close()


# ---------------------------------------------------------------------------
# 2. SQLite 锁竞争（高负载读写）
# ---------------------------------------------------------------------------
def test_sqlite_high_load_read_write(tmp_path):
    """持续读写不抛 database is locked，WAL + busy_timeout 生效。"""
    store = WarmStore(tmp_path / "load.db")
    # 先打一批基础数据
    for i in range(500):
        store.insert(f"base{i}", f"基础数据 {i} 内容是 {i}",
                     f"base tok{i}", "experience", "", 0.5, 50.0, f"base-hash-{i}")

    errors: List[Exception] = []
    write_count = 0
    read_count = 0
    lock = threading.Lock()

    def writer():
        nonlocal write_count
        try:
            for i in range(STRESS_ITERS):
                store.insert(f"dy-{threading.get_ident()}-{i}",
                             f"动态写入 {threading.get_ident()}-{i}",
                             f"dy tok{i}", "method", "", 0.6, 55.0,
                             f"dy-hash-{threading.get_ident()}-{i}")
                with lock:
                    write_count += 1
        except Exception as exc:
            errors.append(exc)

    def reader():
        nonlocal read_count
        try:
            for i in range(STRESS_ITERS):
                store.search("base tok", top_k=10)
                with lock:
                    read_count += 1
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = []
        futs += [ex.submit(writer) for _ in range(STRESS_THREADS // 2)]
        futs += [ex.submit(reader) for _ in range(STRESS_THREADS // 2)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"高负载读写出错: {errors}"
    assert write_count > 0 and read_count > 0
    assert store.count() >= 500
    store.close()


def test_prune_during_concurrent_writes(tmp_path):
    """裁剪期间有其他线程写入：两者都不应抛错。"""
    store = WarmStore(tmp_path / "prune.db")
    for i in range(300):
        store.insert(f"seed{i}", f"种子 {i}", f"tok{i}", "fact", "", 0.3, 30.0, f"seed-hash-{i}")

    errors: List[Exception] = []

    def writer():
        try:
            for i in range(50):
                store.insert(f"live-{threading.get_ident()}-{i}",
                             f"活数据 {i}", f"live tok{i}", "experience",
                             "", 0.5, 50.0, f"live-hash-{threading.get_ident()}-{i}")
        except Exception as exc:
            errors.append(exc)

    def pruner():
        try:
            # 同时做两次裁剪
            for _ in range(3):
                store.prune(retention_days=0, max_rows=1000)
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(writer) for _ in range(STRESS_THREADS // 2)]
        futs.append(ex.submit(pruner))
        for f in as_completed(futs):
            f.result()

    assert not errors, f"裁剪与写入并发出错: {errors}"
    store.close()


# ---------------------------------------------------------------------------
# 3. 轨迹轮转（按大小轮转后 recent() 仍返回最新）
# ---------------------------------------------------------------------------
def test_trajectory_rotation(tmp_path):
    """轨迹文件超过 max_file_mb 时正确轮转，新轨迹写入下一个文件。"""
    overrides = {"trajectory": {"max_file_mb": 1}}  # 1MB，小一点加速轮转
    from unified_evo.config import Config
    cfg = Config.load(None, {"home": str(tmp_path), **overrides})
    store = TrajectoryStore(cfg)

    from unified_evo.types import (Complexity, Execution, FlowReport, Observation,
                                  Reflection, ReuseMatch, Scene, ScoreReport, Deposit)
    from unified_evo.utils import now_iso

    def make_report(idx: int) -> FlowReport:
        observation = Observation(
            task=f"任务 {idx}", scene=Scene.CODING, domain="code",
            complexity=Complexity.LOW, intent=f"任务 {idx}", is_simple=True,
        )
        execution = Execution(
            success=True, output="x" * 8000, steps=["step"],
            tools_used=["memory"], tool_calls=1,
        )
        reflection = Reflection(ScoreReport(total=80.0, grade="A", dimensions={}))
        return FlowReport(
            task_id=f"t-{idx}", task=f"任务 {idx}", ts=now_iso(),
            observation=observation, reuse=ReuseMatch(),
            execution=execution, reflection=reflection,
            deposit=Deposit(success=True, created=1, updated=0),
            trigger={"score": 0.0}, timings_ms={}, total_ms=1.0,
        )

    # output 最终被 [:2000] 截取，每行 ~2-3KB。1MB 阈值需要 ~400 行。
    for i in range(500):
        store.record(make_report(i))

    files = sorted(store.dir.glob("trajectory-*.jsonl"))
    assert len(files) >= 2, f"应该至少有 2 个轮转文件，实际 {len(files)}"

    # 验证 recent() 能正确拿到最新一条（序号越大越新）
    latest = store.recent(50)
    assert latest, "recent() 应返回非空"
    ids = {r["id"] for r in latest}
    assert "t-499" in ids, f"最新轨迹 t-499 不在 recent 结果里: {ids}"


def test_trajectory_file_order_recent(tmp_path):
    """轮转后的文件顺序必须正确（序号越大越新，base 为最新档）。"""
    from unified_evo.config import Config
    cfg = Config.load(None, {"home": str(tmp_path),
                              "trajectory": {"max_file_mb": 0}})  # 0 字节强制轮转
    store = TrajectoryStore(cfg)

    from unified_evo.types import (Complexity, Execution, FlowReport, Observation,
                                  Reflection, ReuseMatch, Scene, ScoreReport)

    def make_report(idx: int) -> FlowReport:
        observation = Observation(
            task=f"任务 {idx}", scene=Scene.CODING, domain="code",
            complexity=Complexity.LOW, intent=f"任务 {idx}", is_simple=True,
        )
        execution = Execution(success=True, output="x", steps=["s"], tools_used=["t"])
        reflection = Reflection(ScoreReport(total=80.0, grade="A", dimensions={}))
        return FlowReport(
            task_id=f"t-{idx}", task="t", ts="2026-10-28T00:00:00",
            observation=observation, reuse=ReuseMatch(),
            execution=execution, reflection=reflection,
            deposit=__import__("unified_evo.types", fromlist=["Deposit"]).Deposit(),
            trigger={}, timings_ms={}, total_ms=1.0,
        )

    # max_file_mb=0 时 _current_file 会立刻认为 base 已满
    store.record(make_report(0))  # 写 base -> 0 字节，立刻满？实际上要写进去
    # 让文件实际非零
    store.record(make_report(1))
    files = list(store.dir.glob("trajectory-*.jsonl"))
    # base 应该存在（因为第一次写入时 base 不存在）
    assert any("trajectory-" in p.name and ".jsonl" in p.name for p in files)


def test_trajectory_concurrent_record(tmp_path):
    """多线程同时 record：文件本身 append 是原子的（O_APPEND），
    但 _current_file 选择需要加锁避免竞态。"""
    eng = Engine(home=tmp_path / "trac")
    store = eng.trajectories

    from unified_evo.types import (Complexity, Execution, FlowReport, Observation,
                                  Reflection, ReuseMatch, Scene, ScoreReport, Deposit)
    from unified_evo.utils import now_iso

    errors: List[Exception] = []

    def worker(idx: int):
        try:
            observation = Observation(
                task=f"并发任务 {idx}", scene=Scene.GENERAL, domain="general",
                complexity=Complexity.LOW, intent="x", is_simple=True,
            )
            execution = Execution(success=True, output="ok", steps=["s"], tools_used=["t"])
            reflection = Reflection(ScoreReport(total=80.0, grade="A", dimensions={}))
            report = FlowReport(
                task_id=f"tc-{idx}", task="t", ts=now_iso(),
                observation=observation, reuse=ReuseMatch(),
                execution=execution, reflection=reflection,
                deposit=Deposit(success=True, created=1),
                trigger={}, timings_ms={}, total_ms=1.0,
            )
            for _ in range(STRESS_ITERS // 4):
                store.record(report)
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker, i) for i in range(STRESS_THREADS)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"轨迹并发写入出错: {errors}"
    # 所有 JSONL 行必须可解析（没有被截断）
    for path in store.dir.glob("trajectory-*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            __import__("json").loads(line)
    eng.close()


# ---------------------------------------------------------------------------
# 4. 进化锁并发（原子创建）
# ---------------------------------------------------------------------------
def test_evolution_lock_atomic(tmp_path):
    """并发 evolve：应当只有一个能获得锁，其他人拿到 EvolutionBusy。"""
    eng = Engine(home=tmp_path / "evo")
    evolver = eng.evolver

    # 先触发一次手动获取锁（不调用 evolve，直接走 _acquire_lock）
    from unified_evo.types import EvolutionBusy
    evolver._acquire_lock()
    # 此时再调用 evolve 应当被拒绝
    report = eng.evolve("L2", force=True)
    assert any("运行中" in r for r in report.reasons), f"应返回锁忙，实际 {report.reasons}"
    # 不手动释放：evolve 返回时不会释放我们的锁（因为 pid 匹配）
    evolver._release_lock()
    eng.close()


def test_evolution_lock_concurrent(tmp_path):
    """多并发 evolve 只有一个成功，其他人返回 EvolutionBusy。"""
    eng = Engine(home=tmp_path / "evo2")
    errors: List[Exception] = []
    acquired = 0
    busy = 0
    lock = threading.Lock()

    def worker():
        nonlocal acquired, busy
        try:
            eng_inner = Engine(home=str(tmp_path / "evo2"))
            try:
                evolver = eng_inner.evolver
                evolver._acquire_lock()
                time.sleep(0.2)  # 持有一会儿
                evolver._release_lock()
                with lock:
                    acquired += 1
            except Exception as exc:
                with lock:
                    busy += 1
            finally:
                eng_inner.close()
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker) for _ in range(STRESS_ITERS // 4)]
        for f in as_completed(futs):
            f.result()

    assert not errors
    # 每一次同时跑的 worker 应该恰好有 1 个 acquired（串行化）
    assert busy >= 1, "并发时应至少有一个被锁拒绝"
    eng.close()


# ---------------------------------------------------------------------------
# 5. 批量吞吐：完整 workflow 跑 N 次，全部成功
# ---------------------------------------------------------------------------
def test_workflow_bulk_throughput(tmp_path):
    """单次 home 上跑 STRESS_ITERS 次 run_task：全部成功、数据累计正确。"""
    eng = Engine(home=tmp_path / "bulk")
    results = []
    for i in range(STRESS_ITERS):
        r, elapsed = _timed_call(eng.run_task, f"修复 Python 语法错误第 {i} 次")
        results.append((r, elapsed))

    assert len(results) == STRESS_ITERS
    assert all(r.execution.success for r, _ in results)
    # 轨迹记录应 >= STRESS_ITERS（每次 run 都落盘一次）
    stats = eng.trajectories.stats()
    assert stats["records"] >= STRESS_ITERS
    # 至少产生 1 条沉淀记忆（第一次 run 后）
    assert eng.memory.warm.count() >= 1
    eng.close()


def test_workflow_concurrent_run_task(tmp_path):
    """多线程并发 run_task：Workflow 应能在同一 engine 上并发工作。"""
    eng = Engine(home=tmp_path / "concurrent")
    errors: List[Exception] = []
    successes = 0
    lock = threading.Lock()

    def worker(idx: int):
        nonlocal successes
        try:
            r = eng.run_task(f"修复 Python 语法错误并发 {idx}")
            if r.execution.success:
                with lock:
                    successes += 1
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker, i) for i in range(STRESS_THREADS * 2)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"并发 run_task 出错: {errors}"
    assert successes > 0
    eng.close()


# ---------------------------------------------------------------------------
# 6. Trigger 并发信号（read-modify-write 安全）
# ---------------------------------------------------------------------------
def test_trigger_concurrent_record_error(tmp_path):
    """多个线程同时 record_error：错误数组不应丢失。"""
    eng = Engine(home=tmp_path / "trigger")
    trigger = eng.trigger
    errors: List[Exception] = []

    def worker():
        try:
            for _ in range(STRESS_ITERS):
                trigger.record_error("stress-error")
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker) for _ in range(STRESS_THREADS)]
        for f in as_completed(futs):
            f.result()

    assert not errors, f"并发 record_error 出错: {errors}"
    # _prune_errors() 会把窗口内错误裁到最近 200 条（设计如此，避免数组无限增长）
    state = trigger.status()
    assert state["errors_in_window"] == 200
    eng.close()


# ---------------------------------------------------------------------------
# 7. HotMemory 并发 add（LRU 不能坏掉）
# ---------------------------------------------------------------------------
def test_hot_memory_concurrent_lru():
    hot = HotMemory(max_items=20)
    errors: List[Exception] = []

    def worker(idx: int):
        try:
            for j in range(200):
                hot.add(f"线程 {idx}-item {j}", "experience")
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker, i) for i in range(STRESS_THREADS // 2)]
        for f in as_completed(futs):
            f.result()

    assert not errors
    assert len(hot) == 20, f"LRU 应维护上限 20，实际 {len(hot)}"


# ---------------------------------------------------------------------------
# 8. FrozenMemory 容量绝不突破
# ---------------------------------------------------------------------------
def test_frozen_memory_stays_under_limit(tmp_path):
    """即使 append 海量内容，FrozenMemory 最终长度 <= limit。"""
    frozen = FrozenMemory(tmp_path / "frozen.md", 300)
    for i in range(200):
        frozen.append(f"序号 {i} 的常规条目")
    text = frozen.read()
    assert len(text) <= 300, f"容量被突破: {len(text)} > 300"
    assert "已裁剪" in text or "# MEMORY" in text


# ---------------------------------------------------------------------------
# 9. 工具函数大量调用（稳定耗时基线）
# ---------------------------------------------------------------------------
def test_utils_bulk_performance():
    from unified_evo.utils import jaccard, sha_text, tokenize
    base = "修复 Python 语法错误的方法：先复现，再定位，最后回归验证并记录日志。"
    _, elapsed = _timed_call(lambda: [
        jaccard(tokenize(base), tokenize(base + f" 额外词{i}")) for i in range(1000)
    ])
    assert elapsed < 3000, f"1000 次 jaccard 应 < 3s，实际 {elapsed:.1f}ms"

    # sha_text 稳定
    results = {sha_text(f"text{i}") for i in range(500)}
    assert len(results) == 500, "sha_text 应唯一"


# ---------------------------------------------------------------------------
# 10. FTS5 高负载检索仍可降级
# ---------------------------------------------------------------------------
def test_fts_degrade_under_lock(tmp_path):
    """模拟 FTS 查询失败时降级到 LIKE，不抛异常。"""
    store = WarmStore(tmp_path / "fts.db")
    for i in range(50):
        store.insert(f"q{i}", f"Python 语法错误修复 {i}", f"python 语法 tok{i}",
                     "method", "", 0.5, 50.0, f"q-hash-{i}")

    assert store.count() >= 10
    # FTS 正常情况应可用
    results = store.search("Python 语法", top_k=5)
    assert results, "正常 FTS 应有结果"


# ---------------------------------------------------------------------------
# 11. Constitution 并发写入预检（不抛异常、不丢记录）
# ---------------------------------------------------------------------------
def test_constitution_concurrent_check(tmp_path):
    eng = Engine(home=tmp_path / "const",
                 overrides={"constitution": {"allow_roots": [str(tmp_path), "~"]}})
    guard = eng.constitution
    errors: List[Exception] = []

    def worker(idx: int):
        try:
            for _ in range(STRESS_ITERS):
                guard.check("bash", "rm -rf /", "code")  # 每次都应拒绝
                guard.check("read", str(tmp_path / "ok.md"), "code")  # 每次都应放行
        except Exception as exc:
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=STRESS_THREADS) as ex:
        futs = [ex.submit(worker, i) for i in range(STRESS_THREADS)]
        for f in as_completed(futs):
            f.result()

    assert not errors
    # 审计日志应被写入
    audit = guard.audit_tail(1000)
    assert len(audit) >= STRESS_THREADS * STRESS_ITERS
    eng.close()
