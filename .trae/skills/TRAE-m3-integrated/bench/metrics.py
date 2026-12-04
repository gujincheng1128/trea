"""统一观测指标收集器（压测核心）

观测指标：
- 任务吞吐（tasks/sec）
- 单任务 P95 耗时（ms）
- 队列堆积长度
- 内存增长曲线（MB）
- CPU 峰值（%）
- OOM 计数
- IPC 丢消息计数
- 死锁/任务卡住计数
- 快照成功率
- 错误率
- 背压触发时机
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Optional

try:
    import psutil  # type: ignore

    HAS_PSUTIL = True
except Exception:  # pragma: no cover - 可选依赖
    HAS_PSUTIL = False


@dataclass
class TaskSample:
    name: str
    start: float
    end: float
    ok: bool
    error: Optional[str] = None
    queue_wait_ms: float = 0.0

    @property
    def latency_ms(self) -> float:
        return (self.end - self.start) * 1000.0


@dataclass
class Snapshot:
    ts: float
    tasks_completed: int
    tasks_failed: int
    queue_len: int
    mem_mb: float
    cpu_pct: float
    oom_count: int
    ipc_lost: int
    deadlock_count: int
    backpressure_triggered: bool


class MetricsCollector:
    """线程安全的指标收集器，支持实时采样与快照"""

    DEADLOCK_TIMEOUT_SEC = 30.0      # 任务超过该时长仍未结束，判定为死锁/卡住
    BACKPRESSURE_QUEUE_THRESHOLD = 100  # 队列长度超过该值，判定为背压触发

    def __init__(self, max_samples: int = 100_000):
        self._lock = threading.Lock()
        self.samples: Deque[TaskSample] = deque(maxlen=max_samples)
        self._start_ts = time.time()
        self._tasks_completed = 0
        self._tasks_failed = 0
        self._queue_len = 0
        self._oom_count = 0
        self._ipc_lost = 0
        self._deadlock_count = 0
        self._backpressure_triggered = False
        self._snapshots: Deque[Snapshot] = deque(maxlen=1000)
        self._sampling = False
        self._sample_thread: Optional[threading.Thread] = None
        self._interval_sec = 1.0
        # 正在进行的任务：task_name -> start_ts，用于死锁自动检测
        self._inflight_tasks: dict[str, float] = {}

    # ---------- 任务级记录 ----------

    def record(
        self,
        name: str,
        start: float,
        end: float,
        ok: bool,
        error: Optional[str] = None,
        queue_wait_ms: float = 0.0,
    ) -> None:
        with self._lock:
            self.samples.append(
                TaskSample(
                    name=name,
                    start=start,
                    end=end,
                    ok=ok,
                    error=error,
                    queue_wait_ms=queue_wait_ms,
                )
            )
            if ok:
                self._tasks_completed += 1
            else:
                self._tasks_failed += 1

    def set_queue_len(self, n: int) -> None:
        with self._lock:
            self._queue_len = n
            if n >= self.BACKPRESSURE_QUEUE_THRESHOLD:
                self._backpressure_triggered = True

    def mark_task_start(self, name: str) -> None:
        """标记任务开始，用于死锁自动检测。"""
        with self._lock:
            self._inflight_tasks[name] = time.time()

    def mark_task_end(self, name: str) -> None:
        """标记任务结束，从 inflight 列表移除。"""
        with self._lock:
            self._inflight_tasks.pop(name, None)

    def _check_deadlocks(self) -> None:
        """检查是否有 inflight 任务超时，若有则标记死锁。"""
        now = time.time()
        deadlocked = [
            name for name, start in self._inflight_tasks.items()
            if now - start > self.DEADLOCK_TIMEOUT_SEC
        ]
        if deadlocked:
            self._deadlock_count += len(deadlocked)
            for name in deadlocked:
                self._inflight_tasks.pop(name, None)

    def mark_oom(self) -> None:
        with self._lock:
            self._oom_count += 1

    def mark_ipc_lost(self, n: int = 1) -> None:
        with self._lock:
            self._ipc_lost += n

    def mark_deadlock(self, n: int = 1) -> None:
        with self._lock:
            self._deadlock_count += n

    def mark_backpressure(self, triggered: bool = True) -> None:
        with self._lock:
            self._backpressure_triggered = triggered

    # ---------- 系统资源采样 ----------

    def _proc_mem_mb(self) -> float:
        if not HAS_PSUTIL:
            return 0.0
        try:
            return psutil.Process().memory_info().rss / (1024 * 1024)
        except Exception:
            return 0.0

    def _proc_cpu_pct(self) -> float:
        if not HAS_PSUTIL:
            return 0.0
        try:
            return psutil.Process().cpu_percent(interval=0.0)
        except Exception:
            return 0.0

    def start_sampling(self, interval_sec: float = 1.0) -> None:
        self._interval_sec = interval_sec
        self._sampling = True
        self._sample_thread = threading.Thread(target=self._sample_loop, daemon=True)
        self._sample_thread.start()

    def _sample_loop(self) -> None:  # noqa: N802 - 供内部调用
        while self._sampling:
            with self._lock:
                self._check_deadlocks()
                snap = Snapshot(
                    ts=time.time(),
                    tasks_completed=self._tasks_completed,
                    tasks_failed=self._tasks_failed,
                    queue_len=self._queue_len,
                    mem_mb=self._proc_mem_mb(),
                    cpu_pct=self._proc_cpu_pct(),
                    oom_count=self._oom_count,
                    ipc_lost=self._ipc_lost,
                    deadlock_count=self._deadlock_count,
                    backpressure_triggered=self._backpressure_triggered,
                )
                self._snapshots.append(snap)
            time.sleep(self._interval_sec)

    def stop_sampling(self) -> None:
        self._sampling = False
        if self._sample_thread is not None:
            self._sample_thread.join(timeout=2.0)
            self._sample_thread = None

    # ---------- 汇总 ----------

    def summary(self) -> dict:
        with self._lock:
            total = self._tasks_completed + self._tasks_failed
            dur = max(time.time() - self._start_ts, 1e-6)
            latencies = [s.latency_ms for s in self.samples if s.ok]
            latencies.sort()

            def pct(v: list[float], q: float) -> float:
                if not v:
                    return 0.0
                idx = min(max(int(q * len(v)) - 1, 0), len(v) - 1)
                return v[idx]

            return {
                "duration_sec": round(dur, 3),
                "tasks_completed": self._tasks_completed,
                "tasks_failed": self._tasks_failed,
                "throughput_tasks_per_sec": round(total / dur, 3),
                "error_rate": round(self._tasks_failed / total, 4) if total else 0.0,
                "p50_latency_ms": round(pct(latencies, 0.5), 2),
                "p95_latency_ms": round(pct(latencies, 0.95), 2),
                "p99_latency_ms": round(pct(latencies, 0.99), 2),
                "max_queue_len": self._queue_len,
                "oom_count": self._oom_count,
                "ipc_lost": self._ipc_lost,
                "deadlock_count": self._deadlock_count,
                "backpressure_triggered": self._backpressure_triggered,
                "snapshots": len(self._snapshots),
            }

    def last_snapshot(self) -> Optional[Snapshot]:
        with self._lock:
            return self._snapshots[-1] if self._snapshots else None
