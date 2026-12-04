# -*- coding: utf-8 -*-
"""统一自进化引擎：装配所有子系统，暴露稳定 API。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from .config import Config
from .constitution import Constitution
from .distiller import Distiller
from .evolver import Evolver
from .llm import LLMClient
from .memory import MemoryManager
from .reflection import Reflector
from .scorer import DimensionJudge, Scorer
from .skills import SkillManager
from .trajectory import TrajectoryStore
from .trigger import Trigger
from .types import EvolutionReport, FlowReport
from .workflow import Executor, Workflow


class Engine:
    """一体化入口。

    典型用法::

        engine = Engine()
        report = engine.run_task("修复 Python 报错")
        print(report.summary())
    """

    def __init__(self, home: Optional[str | Path] = None,
                 config_path: Optional[str | Path] = None,
                 executor: Optional[Executor] = None,
                 judge: Optional[DimensionJudge] = None,
                 evaluator: Optional[Callable[[str, str], float]] = None,
                 overrides: Optional[Dict[str, Any]] = None):
        merged = dict(overrides or {})
        if home is not None:
            merged["home"] = str(Path(home).expanduser())
        self.config = Config.load(config_path, merged)
        self.config.home.mkdir(parents=True, exist_ok=True)

        self.constitution = Constitution(self.config)
        self.memory = MemoryManager(self.config)
        self.skills = SkillManager(self.config)
        self.scorer = Scorer(self.config, judge)
        self.reflector = Reflector(self.config, self.scorer)
        self.distiller = Distiller(self.config, self.memory)
        self.trigger = Trigger(self.config)
        self.trajectories = TrajectoryStore(self.config)
        self.llm = LLMClient(self.config)
        self.evolver = Evolver(self.config, self.memory, self.skills, self.trigger,
                               self.trajectories, evaluator)
        self.workflow = Workflow(
            self.config, self.memory, self.skills, self.scorer, self.reflector,
            self.distiller, self.constitution, self.trigger, self.trajectories,
            executor=executor, on_evolve=self._on_evolve,
        )

    # ------------------------------------------------------------------
    def _on_evolve(self, report: FlowReport) -> list:
        result = self.evolver.evolve("L1", force=False, source=report)
        if result.skills_created or result.promoted:
            self.trigger.mark_evolved()
        return [result]

    def run_task(self, task: str, domain: Optional[str] = None) -> FlowReport:
        return self.workflow.run(task, domain)

    def evolve(self, level: str = "L2", force: bool = False) -> EvolutionReport:
        report = self.evolver.evolve(level, force=force)
        if report.triggered:
            self.trigger.mark_evolved()
        return report

    def prompt_for(self, scene: str) -> str:
        return self.evolver.prompt_for(scene)

    # ------------------------------------------------------------------
    def status(self) -> Dict[str, Any]:
        return {
            "version": self.config.get("version"),
            "home": str(self.config.home),
            "memory": self.memory.stats(),
            "skills": self.skills.stats(),
            "trajectory": self.trajectories.stats(),
            "trigger": self.trigger.status(),
            "evolution": self.evolver.status(),
            "constitution": {
                "enabled": self.constitution.enabled,
                "audit_entries": len(self.constitution.audit_tail(1000)),
            },
            "llm": {"available": self.llm.available, "stats": self.llm.stats.to_dict()},
        }

    def close(self) -> None:
        self.memory.close()


def create_engine(**kwargs: Any) -> Engine:
    return Engine(**kwargs)
