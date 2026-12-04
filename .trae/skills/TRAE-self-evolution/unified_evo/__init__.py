# -*- coding: utf-8 -*-
"""TREA-self-evolution v5.0

融合 Hermes 三层飞轮/双 Agent/分级加载、xiaoxue 七层记忆/八维评分/知识蒸馏、
MIRAGE 三阶反思/因果归因、yun-super-evolution 五维触发/四角色、
opencode-evolution 去重/复用/流水线、hermes-evolver 五步进化、
llm-api-tester 的 API 探测与重试，并修正各源实现的已知缺陷。
"""
from .config import Config
from .constitution import Constitution
from .distiller import Distiller
from .engine import Engine, create_engine
from .evolver import Evolver
from .llm import LLMClient, LLMError
from .memory import MemoryHit, MemoryManager
from .reflection import Reflector
from .scorer import Scorer
from .skills import SkillManager
from .trajectory import TrajectoryStore
from .trigger import Trigger, TriggerDecision
from .types import (Complexity, Deposit, EvoError, EvolutionReport, Execution,
                    FlowReport, KnowledgeCategory, KnowledgeItem, MemoryLevel,
                    Observation, Reflection, ReuseMatch, Scene, ScoreReport,
                    SkillSpec, Stage)
from .workflow import Workflow

__version__ = "5.0.0"

__all__ = [
    "__version__", "Engine", "create_engine", "Config",
    "Constitution", "Distiller", "Evolver", "LLMClient", "LLMError",
    "MemoryManager", "MemoryHit", "Reflector", "Scorer", "SkillManager",
    "TrajectoryStore", "Trigger", "TriggerDecision", "Workflow",
    "Complexity", "Deposit", "EvoError", "EvolutionReport", "Execution",
    "FlowReport", "KnowledgeCategory", "KnowledgeItem", "MemoryLevel",
    "Observation", "Reflection", "ReuseMatch", "Scene", "ScoreReport",
    "SkillSpec", "Stage",
]
