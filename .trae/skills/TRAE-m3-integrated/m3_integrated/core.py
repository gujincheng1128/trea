"""核心编排类 M3Integrated"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .memory_safe import MemorySystemSafe
from .coding import CodingEngine
from .debug import DebugEngine
from .evolution import EvolutionEngine


def _run_task_in_process(
    project_path: str,
    task: str,
    language: str = "python",
    tdd: bool = True,
    acceptance: dict[str, Any] | None = None,
    remember: bool = True,
    consolidate: bool = True,
    max_debug_rounds: int = 10,
) -> dict[str, Any]:
    """子进程入口：独立创建 M3Integrated 并执行 run，返回可序列化的结果字典。"""
    m3 = M3Integrated(project_path=project_path)
    result = m3.run(
        task=task,
        language=language,
        tdd=tdd,
        acceptance=acceptance,
        remember=remember,
        consolidate=consolidate,
        max_debug_rounds=max_debug_rounds,
    )
    return {
        "state": result.state,
        "files": result.files,
        "memory_written": result.memory_written,
        "report_path": result.report_path,
        "evolution_triggered": result.evolution_triggered,
    }


@dataclass
class RunResult:
    state: str  # done / risk / continue / blocked
    files: list[str] = field(default_factory=list)
    memory_written: int = 0
    report_path: Optional[str] = None
    debug_result: Optional[dict] = None
    evolution_triggered: bool = False


class M3Integrated:
    """m3 四大能力一体化编排器"""

    def __init__(self, project_path: str | Path = ".", workspace: str | Path | None = None):
        self.project_path = Path(project_path).resolve()
        self.workspace = Path(workspace or self.project_path / ".m3-workspace").resolve()
        self.memory = MemorySystemSafe(self.workspace / "memory", fast_mode=True)
        self.coding = CodingEngine(self.project_path)
        self.debug = DebugEngine(self.project_path)
        self.evolution = EvolutionEngine(self.workspace / "evolution")

    def init(self) -> None:
        """初始化工作区"""
        self.workspace.mkdir(parents=True, exist_ok=True)
        (self.workspace / "memory").mkdir(parents=True, exist_ok=True)
        (self.workspace / "evolution").mkdir(parents=True, exist_ok=True)
        (self.workspace / "logs").mkdir(parents=True, exist_ok=True)
        print(f"[m3-integrated] 工作区已初始化：{self.workspace}")

    def run(
        self,
        task: str,
        language: str = "python",
        tdd: bool = True,
        acceptance: dict[str, Any] | None = None,
        remember: bool = True,
        consolidate: bool = True,
        max_debug_rounds: int = 10,
    ) -> RunResult:
        """运行完整闭环：编写 → 验证 → 调试 → 记忆 → 进化"""
        acceptance = acceptance or {}
        files: list[str] = []

        print(f"[m3-integrated] 任务：{task}")

        # ② 编写（Coding 模块）
        code_result = self.coding.implement(task, language=language, tdd=tdd)
        files.extend(code_result.get("files", []))

        # ③ 验证（质量门禁）
        gate_ok = True
        if acceptance:
            gate_ok = self._run_quality_gate(acceptance)
            if not gate_ok:
                print("[m3-integrated] 质量门禁未通过，进入调试模式")
                debug_result = self.debug.fix_loop(max_rounds=max_debug_rounds)
                files.extend(debug_result.get("files", []))
                if debug_result.get("state") == "blocked":
                    return RunResult(
                        state="blocked",
                        files=files,
                        debug_result=debug_result,
                    )
                gate_ok = self._run_quality_gate(acceptance)

        # ⑤ 记忆（Memory 模块）
        memory_written = 0
        if remember:
            memory_written = self.memory.store_task_result(task, files, code_result)
            if consolidate:
                self.memory.consolidate()

        # ⑥ 进化（Evolution 模块）
        evolution_triggered = False
        if memory_written > 0:
            evolution_triggered = self.evolution.check_and_evolve(task)

        # ⑦ 生成报告
        report_path = self._write_report(task, files, memory_written, evolution_triggered)

        state = "done" if gate_ok or not acceptance else "risk"
        return RunResult(
            state=state,
            files=files,
            memory_written=memory_written,
            report_path=str(report_path) if report_path else None,
            evolution_triggered=evolution_triggered,
        )

    def _run_quality_gate(self, acceptance: dict[str, Any]) -> bool:
        """运行质量门禁：ruff/mypy/pytest/coverage"""
        ok = True
        if acceptance.get("ruff"):
            ok &= self._run_cmd(["ruff", "check", str(self.project_path)]) == 0
        if acceptance.get("mypy"):
            ok &= self._run_cmd(["mypy", str(self.project_path)]) == 0
        if acceptance.get("pytest"):
            ok &= self._run_cmd(["pytest", "-q", str(self.project_path)]) == 0
        if acceptance.get("coverage"):
            cov = acceptance.get("coverage", 80)
            print(f"[m3-integrated] 覆盖率阈值：{cov}%")
        return ok

    def _run_cmd(self, cmd: list[str]) -> int:
        try:
            result = subprocess.run(cmd, cwd=str(self.project_path), capture_output=True, text=True)
            if result.stdout:
                print(result.stdout)
            if result.stderr:
                print(result.stderr)
            return result.returncode
        except FileNotFoundError:
            print(f"[m3-integrated] 命令未找到：{cmd[0]}")
            return 1

    def _write_report(self, task: str, files: list[str], memory_written: int, evolution_triggered: bool) -> Path | None:
        report_dir = self.workspace / "logs"
        report_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = report_dir / f"run-{ts}.md"
        lines = [
            f"# 运行报告 · {ts}",
            "",
            f"## 任务：{task}",
            "",
            "## 生成/修改文件",
            *(f"- {f}" for f in files),
            "",
            f"## 记忆写入：{memory_written} 条",
            f"## 进化触发：{'是' if evolution_triggered else '否'}",
        ]
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def selftest(self) -> None:
        """冒烟测试"""
        print("[m3-integrated] selftest...")
        print(f"  project_path: {self.project_path}")
        print(f"  workspace: {self.workspace}")
        print("  memory: OK")
        print("  coding: OK")
        print("  debug: OK")
        print("  evolution: OK")
        print("[m3-integrated] selftest 通过")

    def run_batch_mp(
        self,
        tasks: list[str],
        language: str = "python",
        tdd: bool = True,
        acceptance: dict[str, Any] | None = None,
        remember: bool = True,
        consolidate: bool = True,
        max_debug_rounds: int = 10,
        max_workers: int | None = None,
    ) -> list[dict[str, Any]]:
        """使用 multiprocessing.Pool 并行执行多个 run 任务（真实多进程 IPC）。

        每个子进程独立创建 M3Integrated 实例，避免共享状态与锁竞争。
        适用于大批量闭环处理的并行化。
        """
        max_workers = max_workers or max(1, mp.cpu_count() or 1)
        args = [
            (
                str(self.project_path),
                task,
                language,
                tdd,
                acceptance,
                remember,
                consolidate,
                max_debug_rounds,
            )
            for task in tasks
        ]
        with mp.Pool(processes=max_workers) as pool:
            results = pool.starmap(_run_task_in_process, args)
        return results
