"""Tiered logger: OK / INFO / WARN / FAIL.

All progress goes to stderr so stdout stays clean for structured JSON.
Every message is sanitized before emission (no token leakage).
"""

from __future__ import annotations

import sys
from enum import Enum
from typing import TextIO

from .utils import sanitize_text

_RANK = {"OK": 0, "INFO": 1, "WARN": 2, "FAIL": 3}


class LogLevel(Enum):
    OK = "OK"
    INFO = "INFO"
    WARN = "WARN"
    FAIL = "FAIL"


class Logger:
    """Minimal four-level logger; stderr-only by default."""

    def __init__(self, stream: TextIO | None = None, min_level: str = "OK") -> None:
        self._stream: TextIO = stream if stream is not None else sys.stderr
        self._min = _RANK.get(min_level.upper(), 0)

    def emit(self, level: LogLevel, message: str) -> None:
        if _RANK[level.value] >= self._min:
            print(f"[{level.value}] {sanitize_text(message)}", file=self._stream, flush=True)

    def ok(self, message: str) -> None:
        self.emit(LogLevel.OK, message)

    def info(self, message: str) -> None:
        self.emit(LogLevel.INFO, message)

    def warn(self, message: str) -> None:
        self.emit(LogLevel.WARN, message)

    def fail(self, message: str) -> None:
        self.emit(LogLevel.FAIL, message)


DEFAULT_LOGGER = Logger()
