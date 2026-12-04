"""自进化（源自 m3-evolution）

新增：基于 multiprocessing + Queue 的 GEPA 大规模进化引擎，
支持多进程并行执行五步进化，适用于高频触发与大规模进化场景。
"""

from __future__ import annotations

import multiprocessing as mp
import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable


@dataclass
class FlywheelLevel:
    name: str
    cadence: str
    trigger: str
    output: str


# ---------------------------------------------------------------------------
# GEPA 进化任务与工作进程（多进程 IPC）
# ---------------------------------------------------------------------------

@dataclass
class GEPAJob:
    """单个 GEPA 进化任务，通过 Queue 在进程间传递。"""
    job_id: str
    task: str
    rounds: int
    result_queue: "mp.Queue[GEPAResult]"  # noqa: F821


@dataclass
class GEPAResult:
    """GEPA 进化结果，通过 Queue 返回给主进程。"""
    job_id: str
    task: str
    rounds: int
    triggered: bool
    duration_sec: float
    error: str | None = None


def _gepa_worker(job_queue: "mp.Queue[GEPAJob]") -> None:  # noqa: F821
    """GEPA 工作进程：从 job_queue 取任务，执行五步进化，把结果写入 result_queue。"""
    while True:
        job: GEPAJob | None = job_queue.get()
        if job is None:  # 毒丸，退出
            break
        try:
            t0 = time.perf_counter()
            triggered = _run_gepa_steps(job.task, job.rounds)
            duration = time.perf_counter() - t0
            job.result_queue.put(
                GEPAResult(
                    job_id=job.job_id,
                    task=job.task,
                    rounds=job.rounds,
                    triggered=triggered,
                    duration_sec=duration,
                )
            )
        except Exception as exc:  # noqa: BLE001
            job.result_queue.put(
                GEPAResult(
                    job_id=job.job_id,
                    task=job.task,
                    rounds=job.rounds,
                    triggered=False,
                    duration_sec=0.0,
                    error=str(exc),
                )
            )


def _run_gepa_steps(task: str, rounds: int = 1) -> bool:
    """执行五步进化，返回是否触发系统级进化。"""
    steps = [
        ("① 学习", "溯源底层原理"),
        ("② 梳理", "盘点存量脉络，识别缺口"),
        ("③ 补全", "针对性填补盲区"),
        ("④ 优化", "修正错误推理，精简冗余"),
        ("⑤ 融合", "贯通新旧知识，写入 SOUL"),
    ]
    for _ in range(rounds):
        for _name, desc in steps:
            # 真实的进化逻辑可在此处接入：知识蒸馏、能力补全、策略提取等
            pass
    return True


# ---------------------------------------------------------------------------
# 主进程引擎
# ---------------------------------------------------------------------------

class EvolutionEngine:
    """自进化引擎。支持单进程模拟（默认）与多进程 GEPA（启用 use_mp=True）。"""

    def __init__(self, base: Path, use_mp: bool = False, num_workers: int | None = None):
        self.base = Path(base)
        self.base.mkdir(parents=True, exist_ok=True)
        self.use_mp = use_mp
        self.num_workers = num_workers or max(1, os.cpu_count() or 1)

        # 多进程 IPC 队列（仅在 use_mp=True 时初始化）
        self._job_queue: mp.Queue[GEPAJob] | None = None
        self._result_queue: mp.Queue[GEPAResult] | None = None
        self._workers: list[mp.Process] = []

        if self.use_mp:
            mp.set_start_method("spawn", force=True)
            self._job_queue = mp.Queue()
            self._result_queue = mp.Queue()
            self._start_workers()

    # ------------------------------------------------------------------
    # 多进程 worker 管理
    # ------------------------------------------------------------------

    def _start_workers(self) -> None:
        if self._job_queue is None:
            return
        for _ in range(self.num_workers):
            p = mp.Process(target=_gepa_worker, args=(self._job_queue,), daemon=True)
            p.start()
            self._workers.append(p)

    def shutdown(self) -> None:
        """优雅关闭多进程 workers（发送毒丸）。"""
        if self._job_queue is not None:
            for _ in self._workers:
                self._job_queue.put(None)  # 毒丸
            for p in self._workers:
                p.join(timeout=5.0)
            self._workers.clear()

    # ------------------------------------------------------------------
    # 单进程模式（向后兼容，用于压测/开发）
    # ------------------------------------------------------------------

    def check_and_evolve(self, task: str, verbose: bool = False) -> bool:
        """单进程模拟进化，返回是否触发系统级进化。

        Args:
            task: 任务描述
            verbose: 是否打印详细日志（高频场景建议 False，避免 I/O 开销）
        """
        if verbose:
            print(f"[m3-integrated/evolution] 检查进化触发：{task}")
        score = 45  # 模拟得分，>=40 启动
        if score >= 40:
            if verbose:
                print(f"[m3-integrated/evolution] 进化得分 {score}，启动五步进化")
            self._five_step_evolution(task, verbose=verbose)
            return True
        if verbose:
            print(f"[m3-integrated/evolution] 进化得分 {score}，未达阈值")
        return False

    def _five_step_evolution(self, task: str, verbose: bool = False) -> None:
        steps = [
            ("① 学习", "溯源底层原理"),
            ("② 梳理", "盘点存量脉络，识别缺口"),
            ("③ 补全", "针对性填补盲区"),
            ("④ 优化", "修正错误推理，精简冗余"),
            ("⑤ 融合", "贯通新旧知识，写入 SOUL"),
        ]
        for name, desc in steps:
            if verbose:
                print(f"  {name}：{desc}")

    def four_roles(self, task: str) -> dict[str, str]:
        roles = {
            "Orchestrator": f"拆解任务：{task}",
            "Researcher": "搜索、验证、交叉对比、风险评估",
            "Builder": "实现、调试、测试、部署",
            "Writer": "写报告、写文档",
        }
        for role, action in roles.items():
            print(f"  [{role}] {action}")
        return roles

    # ------------------------------------------------------------------
    # 多进程 GEPA（真实 IPC，适用于大规模进化）
    # ------------------------------------------------------------------

    def gepa_batch(self, tasks: list[str], rounds: int = 1) -> list[GEPAResult]:
        """提交一批 GEPA 进化任务到多进程队列并发执行，等待全部完成并返回结果。

        仅在 use_mp=True 时有效；否则回退到单进程顺序执行。
        """
        if not self.use_mp or self._job_queue is None or self._result_queue is None:
            # 回退：单进程顺序执行
            results = []
            for i, task in enumerate(tasks):
                triggered = self.check_and_evolve(task)
                results.append(
                    GEPAResult(
                        job_id=f"seq-{i}",
                        task=task,
                        rounds=rounds,
                        triggered=triggered,
                        duration_sec=0.0,
                    )
                )
            return results

        # 提交所有任务
        for i, task in enumerate(tasks):
            self._job_queue.put(
                GEPAJob(job_id=f"mp-{i}", task=task, rounds=rounds,
                        result_queue=self._result_queue)
            )

        # 收集全部结果
        results: list[GEPAResult] = []
        for _ in tasks:
            result: GEPAResult = self._result_queue.get()
            results.append(result)
        return results

    def check_and_evolve_mp(self, task: str) -> bool:
        """单任务多进程 GEPA 触发（阻塞等待结果）。"""
        results = self.gepa_batch([task], rounds=1)
        return results[0].triggered if results else False
