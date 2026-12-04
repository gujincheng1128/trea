"""longer-evo-core: self-owned self-evolution engine.

Layer order (strict, one-way):
  types <- utils <- config <- [capabilities] <- engine
"""

__version__ = "1.0.1"

from .config import Config
from .engine import Engine

__all__ = ["Engine", "Config", "__version__"]
