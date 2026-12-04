"""Engine: stable façade that assembles all modules. No logic lives here."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .config import Config
from .constitution import Constitution
from .distiller import Distiller
from .errors import ErrorRecovery
from .evolver import Candidate, Flywheel, GEPAEngine
from .gate import Gate
from .llm import LLMClient
from .logger import DEFAULT_LOGGER, Logger
from .memory import Memory
from .packaging import CompilePipeline
from .scorer import Scorer
from .skills import SkillRegistry
from .trajectory import Trajectory
from .trigger import Trigger
from .types import Acceptance, MemoryItem, TaskResult
from .workflow import Workflow


class Engine:
    def __init__(
        self,
        workspace: Path | str,
        config: Optional[Config] = None,
        logger: Optional[Logger] = None,
    ):
        self.workspace = Path(workspace).expanduser()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.config = config or Config()
        self.log = logger or DEFAULT_LOGGER
        self.constitution = Constitution(self.workspace, self.config)
        self.gate = Gate(self.workspace, self.config, self.constitution)
        self.memory = Memory(self.workspace, self.config)
        self.scorer = Scorer(self.config)
        self.distiller = Distiller(self.workspace, self.config)
        self.trigger = Trigger(self.workspace, self.config)
        self.skills = SkillRegistry(self.workspace, self.config)
        self.trajectory = Trajectory(self.workspace, self.config)
        self.errors = ErrorRecovery(self.config)
        self.llm = LLMClient(self.config)
        self.gepa = GEPAEngine(self.config)
        self.flywheel = Flywheel(self.workspace, self.config)
        self.packaging = CompilePipeline(self.config)
        self.workflow = Workflow(self.workspace, self.config, self.gate, self.constitution)

    # -------- primary API -------- #
    def run_task(
        self,
        task: str,
        criteria: Sequence[Acceptance | Dict[str, Any]],
        execute: Callable[[str], str],
        task_id: Optional[str] = None,
        resume: bool = True,
        metrics: Optional[Dict[str, float]] = None,
    ) -> TaskResult:
        result = self.workflow.run(
            task, criteria, execute, task_id=task_id, resume=resume, metrics=metrics
        )
        if result.state.value == "done":
            quality = self.scorer.score(task)
            result.score = quality.score
            result.grade = quality.grade
            item = self.distiller.deposit(task, quality.score)
            result.deposited = item is not None
            if item is not None:
                self.memory.put_hot(
                    MemoryItem(
                        key=item.key, content=item.content, importance=quality.score / 10.0
                    )
                )
        tid = self.trajectory.append(
            {"task": task, "state": result.state.value, "output": result.message, "score": result.score}
        )
        result.trajectory_id = tid
        result.trigger = self.trigger.check().get("should_evolve", False)
        return result

    def verify(self, criteria: Sequence[Dict[str, Any]], text: str = "") -> Dict[str, Any]:
        result = self.gate.evaluate(criteria, text=text)
        return {"state": result.state.value, "exit_code": result.exit_code, "checks": [c.__dict__ for c in result.checks]}

    def evolve(self, prompt: str, evaluator: Optional[Callable[[str], float]] = None) -> Dict[str, Any]:
        best = self.gepa.optimise(
            prompt,
            evaluator or (lambda text: min(1.0, len(text) / 200.0)),
        )
        status = self.flywheel.propose_l2(best, evaluator, best.score if best.approved else 0.0)
        return {"version": best.version, "score": best.score, "approved": best.approved, "status": status}

    def doctor(self) -> Dict[str, Any]:
        """SOP #9: monitoring health entry. Safe to poll periodically (read-only)."""
        report: Dict[str, Any] = {
            "version": self.config.get("version"),
            "memory": self.memory.stats(),
            "trigger": self.trigger.check(),
            "skills": self.skills.stats(),
            "trajectory": self.trajectory.stats(),
            "toolchain": self.packaging.check_toolchain(),
            "safety": {
                "allow_live_llm": self.config.get("safety.allow_live_llm", True),
                "credits_confirmed": self.config.get("safety.credits_confirmed", False),
            },
        }
        self.log.info("doctor report assembled")
        return report

    def preflight(self) -> Dict[str, Any]:
        """SOP #8 preflight gate: fail fast on unsafe config; give remediation hints.

        Never silently degrades. Returns structured verdict with exit_code.
        """
        problems: List[str] = []
        fixes: List[str] = []
        if not bool(self.config.get("safety.allow_live_llm", True)):
            problems.append("live LLM disabled")
        if not self.config.get("version"):
            problems.append("missing version")
            fixes.append("set version in config")
        if not self.workspace.exists() or not os.access(str(self.workspace), os.W_OK):
            problems.append("workspace not writable")
            fixes.append(f"check permissions on {self.workspace}")
        ok = not problems
        verdict: Dict[str, Any] = {
            "ok": ok,
            "exit_code": 0 if ok else 2,
            "problems": problems,
            "fixes": fixes,
            "safety": {
                "allow_live_llm": self.config.get("safety.allow_live_llm", True),
                "credits_confirmed": self.config.get("safety.credits_confirmed", False),
            },
        }
        if ok:
            self.log.ok("preflight passed")
        else:
            self.log.fail(f"preflight failed: {problems}")
        return verdict

    def guard(self, text: str) -> Dict[str, Any]:
        return self.constitution.enforce(text)

    def dream(self) -> Dict[str, Any]:
        return self.memory.dream_consolidate()
