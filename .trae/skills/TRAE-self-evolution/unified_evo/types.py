# -*- coding: utf-8 -*-
"""统一数据契约。

所有模块只依赖本文件中的枚举与数据类，避免跨模块循环导入。
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


# --------------------------------------------------------------------------
# 异常层次：调用方可精确捕获，不让底层异常泄漏成裸 traceback
# --------------------------------------------------------------------------
class EvoError(Exception):
    """本技能所有可预期异常的基类。"""


class ConfigError(EvoError):
    """配置缺失或非法。"""


class StoreError(EvoError):
    """记忆/轨迹存储失败。"""


class SkillError(EvoError):
    """技能名、格式或补丁非法。"""


class GovernanceError(EvoError):
    """宪法规则拒绝执行。"""


class EvolutionBusy(EvoError):
    """已有进化周期在运行。"""


# --------------------------------------------------------------------------
# 枚举
# --------------------------------------------------------------------------
class Scene(str, Enum):
    CODING = "coding"
    DEBUG = "debug"
    ARCHITECTURE = "architecture"
    OPS = "ops"
    CONTENT = "content"
    ANALYSIS = "analysis"
    DECISION = "decision"
    GENERAL = "general"


class Complexity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    VERY_HIGH = "VERY_HIGH"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class Stage(str, Enum):
    OBSERVE = "observe"
    REUSE = "reuse"
    EXECUTE = "execute"
    REFLECT = "reflect"
    DEPOSIT = "deposit"
    FLOW = "flow"


class MemoryLevel(str, Enum):
    FROZEN = "frozen"   # L0 常驻提示（MEMORY.md / USER.md）
    HOT = "hot"         # L1 会话内
    WARM = "warm"       # L2 全文检索归档
    COLD = "cold"       # L3 技能库 / 长期归档
    GRAPH = "graph"     # L4 关系索引（轻量）


class KnowledgeCategory(str, Enum):
    EXPERIENCE = "experience"
    METHOD = "method"
    TOOL = "tool"
    CONCEPT = "concept"
    FACT = "fact"
    ANTI_PATTERN = "anti_pattern"


class TriggerSignal(str, Enum):
    ERROR = "error_rate"
    GAP = "knowledge_gap"
    PERFORMANCE = "performance_drop"
    TIME = "time_based"
    PROACTIVE = "proactive"


# --------------------------------------------------------------------------
# 数据类
# --------------------------------------------------------------------------
@dataclass
class Observation:
    task: str
    scene: Scene
    domain: str
    complexity: Complexity
    keywords: List[str] = field(default_factory=list)
    tokens: List[str] = field(default_factory=list)
    intent: str = ""
    is_simple: bool = False
    ts: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ReuseMatch:
    matched: bool = False
    source: str = ""
    text: str = ""
    score: float = 0.0
    keywords: List[str] = field(default_factory=list)
    items: List[str] = field(default_factory=list)


@dataclass
class Execution:
    success: bool
    output: str
    steps: List[str] = field(default_factory=list)
    tools_used: List[str] = field(default_factory=list)
    tool_calls: int = 0
    duration_ms: float = 0.0
    error: Optional[str] = None
    recovered_from_error: bool = False
    user_corrected: bool = False
    novel_workflow: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScoreReport:
    total: float = 0.0
    grade: str = "D"
    dimensions: Dict[str, float] = field(default_factory=dict)
    weights: Dict[str, float] = field(default_factory=dict)
    strengths: List[str] = field(default_factory=list)
    improvements: List[str] = field(default_factory=list)
    judge_used: bool = False


@dataclass
class Reflection:
    score: ScoreReport = field(default_factory=ScoreReport)
    stage1_verification: str = ""
    stage2_attribution: str = ""
    stage3_counterfactual: str = ""
    risks: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)


@dataclass
class KnowledgeItem:
    text: str
    category: KnowledgeCategory = KnowledgeCategory.EXPERIENCE
    importance: float = 0.5
    quality: float = 0.0
    tags: List[str] = field(default_factory=list)
    key: str = ""


@dataclass
class Deposit:
    success: bool = False
    created: int = 0
    updated: int = 0
    skipped: int = 0
    items: List[Dict[str, Any]] = field(default_factory=list)
    message: str = ""


@dataclass
class FlowReport:
    task_id: str
    task: str
    ts: str
    observation: Observation
    reuse: ReuseMatch
    execution: Execution
    reflection: Reflection
    deposit: Deposit
    trigger: Dict[str, Any] = field(default_factory=dict)
    evolutions: List[Dict[str, Any]] = field(default_factory=list)
    timings_ms: Dict[str, float] = field(default_factory=dict)
    total_ms: float = 0.0
    simplified: bool = False
    strengthened: bool = False
    guarded: bool = False
    governance: List[Dict[str, Any]] = field(default_factory=list)

    def summary(self) -> Dict[str, Any]:
        """给 CLI / 使用方的稳定摘要（不包含大段文本）。"""
        return {
            "task_id": self.task_id,
            "task": self.task[:120],
            "scene": self.observation.scene.value,
            "complexity": self.observation.complexity.value,
            "reused": self.reuse.matched,
            "success": self.execution.success,
            "score": round(self.reflection.score.total, 2),
            "grade": self.reflection.score.grade,
            "deposited": self.deposit.created + self.deposit.updated,
            "trigger_score": self.trigger.get("score", 0.0),
            "should_evolve": self.trigger.get("should_evolve", False),
            "evolutions": len(self.evolutions),
            "simplified": self.simplified,
            "strengthened": self.strengthened,
            "guarded": self.guarded,
            "total_ms": round(self.total_ms, 2),
        }


@dataclass
class SkillSpec:
    name: str
    description: str
    steps: List[str] = field(default_factory=list)
    pitfalls: List[str] = field(default_factory=list)
    verification: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    domain: str = "general"
    version: str = "1.0.0"


@dataclass
class EvolutionReport:
    level: str
    triggered: bool
    reasons: List[str] = field(default_factory=list)
    actions: List[str] = field(default_factory=list)
    skills_created: List[str] = field(default_factory=list)
    proposals: List[str] = field(default_factory=list)
    promoted: List[str] = field(default_factory=list)
    rolled_back: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    started_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    duration_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return copy.deepcopy(asdict(self))
