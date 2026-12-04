"""Data contracts, enums and exception hierarchy for longer-evo-core.

Design rules (Karpathy):
- No speculative abstractions: every type here is consumed by a sibling module.
- Enums are str-backed so they serialise to JSON without custom encoders.
- Exception hierarchy is narrow: one base, one subclass per failure domain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


def now() -> datetime:
    """UTC now. Re-exported here as the canonical clock for data contracts."""
    return datetime.now(timezone.utc)


_utcnow = now  # backwards-compatible alias


# --------------------------------------------------------------------------- #
# Enums
# --------------------------------------------------------------------------- #
class TaskState(str, Enum):
    """Four-state completion contract (agent-loop-engineering).

    `checker DONE` is NOT product completion; only DONE satisfies the gate.
    """

    CONTINUE = "continue"
    DONE = "done"
    DONE_WITH_RISK = "done_with_risk"
    BLOCKED = "blocked"


class RiskLevel(str, Enum):
    """Ordered risk levels (mirage-se-v2). Comparison is by _order, not name."""

    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def order(self) -> int:
        return _RISK_ORDER[self]


_RISK_ORDER = {
    RiskLevel.SAFE: 0,
    RiskLevel.LOW: 1,
    RiskLevel.MEDIUM: 2,
    RiskLevel.HIGH: 3,
    RiskLevel.CRITICAL: 4,
}


class ConstitutionAction(str, Enum):
    ALLOW = "allow"
    AUDIT = "audit"
    WARN = "warn"
    DRY_RUN = "dry_run"
    BLOCK = "block"


class KnowledgeStatus(str, Enum):
    """Knowledge item verification state machine (huxia-core)."""

    UNVERIFIED = "unverified"
    PARTIALLY_VERIFIED = "partially_verified"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    ARCHIVED = "archived"


VALID_KNOWLEDGE_TRANSITIONS: Dict[KnowledgeStatus, frozenset] = {
    KnowledgeStatus.UNVERIFIED: frozenset(
        {KnowledgeStatus.PARTIALLY_VERIFIED, KnowledgeStatus.CONFIRMED, KnowledgeStatus.REJECTED}
    ),
    KnowledgeStatus.PARTIALLY_VERIFIED: frozenset(
        {KnowledgeStatus.CONFIRMED, KnowledgeStatus.REJECTED}
    ),
    KnowledgeStatus.CONFIRMED: frozenset({KnowledgeStatus.ARCHIVED}),
    KnowledgeStatus.REJECTED: frozenset({KnowledgeStatus.ARCHIVED}),
    KnowledgeStatus.ARCHIVED: frozenset(),
}

VERIFICATION_SCORE = {
    KnowledgeStatus.CONFIRMED: 1.0,
    KnowledgeStatus.PARTIALLY_VERIFIED: 0.5,
    KnowledgeStatus.REJECTED: 0.0,
    KnowledgeStatus.UNVERIFIED: 0.0,
    KnowledgeStatus.ARCHIVED: 0.0,
}


class MemoryLayer(str, Enum):
    FROZEN = "frozen"
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    DREAM = "dream"


class Complexity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class GateType(str, Enum):
    COMMAND = "command"
    FILE_EXISTS = "file_exists"
    FILE_CONTAINS = "file_contains"
    REGEX = "regex"
    TEXT_MATCHES = "text_matches"
    METRIC = "metric"
    MANUAL = "manual"


class ErrorKind(str, Enum):
    """EROS six-class error taxonomy (yun-super-evolution-agent)."""

    TIMEOUT = "timeout"
    NOT_FOUND = "not_found"
    PERMISSION = "permission"
    SYNTAX = "syntax"
    NETWORK = "network"
    UNKNOWN = "unknown"


class FlywheelLevel(str, Enum):
    L1_SKILL = "l1_skill"
    L2_PROMPT = "l2_prompt"
    L3_TRAJECTORY = "l3_trajectory"
    L4_MODEL = "l4_model"


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class EvoError(Exception):
    """Base exception for all domain failures."""


class ConfigError(EvoError):
    """Configuration missing, malformed or out of range."""


class GateError(EvoError):
    """Acceptance gate could not be evaluated."""


class ConstitutionViolation(EvoError):
    """Action rejected by the constitution."""

    def __init__(self, message: str, risk: RiskLevel = RiskLevel.HIGH):
        super().__init__(message)
        self.risk = risk


class MemoryError(EvoError):
    """Memory layer read/write failure."""


class LLMError(EvoError):
    """LLM client failure after retries."""


class PackError(EvoError):
    """Packaging pipeline failure."""


class RollbackError(EvoError):
    """Rollback could not be completed."""


# --------------------------------------------------------------------------- #
# Data contracts
# --------------------------------------------------------------------------- #
@dataclass
class Evidence:
    """Proof that a step was done correctly. `source` is a path or command."""

    kind: str
    source: str
    captured_at: datetime = field(default_factory=_utcnow)
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "source": self.source,
            "captured_at": self.captured_at.isoformat(),
            "payload": self.payload,
        }


@dataclass
class Acceptance:
    """A single gate criterion."""

    type: GateType
    spec: str
    required: bool = True

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Acceptance":
        try:
            gtype = GateType(str(data["type"]).lower())
        except (KeyError, ValueError) as exc:
            raise GateError(f"unknown gate type: {data.get('type')!r}") from exc
        return cls(type=gtype, spec=str(data.get("spec", "")), required=bool(data.get("required", True)))


@dataclass
class CheckResult:
    """Outcome of one acceptance criterion."""

    type: GateType
    passed: bool
    detail: str = ""
    required: bool = True


@dataclass
class GateResult:
    """Gate verdict. `exit_code` mirrors opencode-self-evolution's 4 tiers."""

    state: TaskState
    checks: List[CheckResult] = field(default_factory=list)
    evidence: List[Evidence] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.state == TaskState.DONE

    @property
    def exit_code(self) -> int:
        return {
            TaskState.DONE: 0,
            TaskState.DONE_WITH_RISK: 10,
            TaskState.CONTINUE: 20,
            TaskState.BLOCKED: 30,
        }[self.state]


@dataclass
class ToolResult:
    """Uniform tool outcome (opencode-evolution-core). Never raises for tool errors."""

    success: bool
    data: Any = None
    error: str = ""
    elapsed_ms: float = 0.0
    cached: bool = False


@dataclass
class QualityResult:
    score: float
    grade: str
    dimensions: Dict[str, float] = field(default_factory=dict)
    reviewer_score: Optional[float] = None


@dataclass
class MemoryItem:
    key: str
    content: str
    layer: MemoryLayer = MemoryLayer.WARM
    importance: float = 5.0
    emotion: float = 0.0
    access_count: int = 0
    success_rate: float = 1.0
    created_at: datetime = field(default_factory=_utcnow)
    accessed_at: datetime = field(default_factory=_utcnow)
    decayed: bool = False
    decay_reason: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class KnowledgeItem:
    """Versioned knowledge with verification state (huxia-core)."""

    key: str
    content: str
    version: int = 1
    status: KnowledgeStatus = KnowledgeStatus.UNVERIFIED
    change_type: str = "create"
    updated_at: datetime = field(default_factory=_utcnow)

    @property
    def verification_score(self) -> float:
        return VERIFICATION_SCORE[self.status]


@dataclass
class PhaseRecord:
    """One phase in the resumable pipeline (shortvideo-studio)."""

    name: str
    status: str = "pending"  # pending | running | done | failed
    attempts: int = 0
    updated_at: datetime = field(default_factory=_utcnow)


@dataclass
class PipelineState:
    """Atomic-persisted pipeline truth source."""

    schema: int = 2
    task_id: str = ""
    phases: List[PhaseRecord] = field(default_factory=list)
    verdict: str = ""  # PASS | FAIL | "" (never a phase name)
    last_output: str = ""  # persisted so resume can re-run the gate with real evidence
    updated_at: datetime = field(default_factory=_utcnow)

    def next_pending(self) -> Optional[PhaseRecord]:
        for phase in self.phases:
            if phase.status in ("pending", "failed"):
                return phase
        return None

    def is_complete(self) -> bool:
        return bool(self.phases) and all(p.status == "done" for p in self.phases)


@dataclass
class TaskResult:
    """Stable return contract of the engine."""

    state: TaskState
    score: float = 0.0
    grade: str = ""
    phases_completed: List[str] = field(default_factory=list)
    deposited: bool = False
    trigger: bool = False
    trajectory_id: str = ""
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state.value,
            "score": self.score,
            "grade": self.grade,
            "phases_completed": self.phases_completed,
            "deposited": self.deposited,
            "trigger": self.trigger,
            "trajectory_id": self.trajectory_id,
            "message": self.message,
        }


@dataclass
class RecoveryPlan:
    """Structured error recovery (EROS)."""

    kind: ErrorKind
    applied: bool
    strategy: str
    suggestions: List[str] = field(default_factory=list)
