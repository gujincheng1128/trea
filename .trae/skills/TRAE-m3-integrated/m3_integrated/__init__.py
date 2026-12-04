"""m3-integrated · m3 四大能力一体化技能

融合 m3-evolution / m3-memory / m3-coding / m3-debug
"""

from .core import M3Integrated, RunResult
from .memory_safe import MemorySystemSafe, MemoryEntry
from .coding import CodingEngine, TDDState
from .debug import DebugEngine, ErrorType, DebugResult
from .evolution import EvolutionEngine

__all__ = [
    "M3Integrated",
    "RunResult",
    "MemorySystemSafe",
    "MemoryEntry",
    "CodingEngine",
    "TDDState",
    "DebugEngine",
    "ErrorType",
    "DebugResult",
    "EvolutionEngine",
]

__version__ = "1.0.0"
