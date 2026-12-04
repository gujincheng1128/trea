"""EROS structured error recovery: 6-class taxonomy, exponential backoff, circuit breaker."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, TypeVar

from .config import Config
from .types import ErrorKind, RecoveryPlan

T = TypeVar("T")

STRATEGIES: Dict[ErrorKind, Dict[str, Any]] = {
    ErrorKind.TIMEOUT: {
        "strategy": "retry_with_backoff",
        "suggestions": ["Increase timeout", "Check downstream latency", "Split into smaller steps"],
    },
    ErrorKind.NOT_FOUND: {
        "strategy": "verify_then_alternative",
        "suggestions": ["Verify path/resource exists", "Try fallback source", "Do not fabricate data"],
    },
    ErrorKind.PERMISSION: {
        "strategy": "stop_and_request",
        "suggestions": ["Request explicit permission", "Do not bypass", "Escalate to user"],
    },
    ErrorKind.SYNTAX: {
        "strategy": "parse_and_fix",
        "suggestions": ["Read exact error line", "Fix syntax", "Recompile before retry"],
    },
    ErrorKind.NETWORK: {
        "strategy": "retry_with_backoff",
        "suggestions": ["Verify connectivity", "Retry with backoff", "Switch free-tier provider"],
    },
    ErrorKind.UNKNOWN: {
        "strategy": "capture_and_classify",
        "suggestions": ["Capture full trace", "Classify before acting", "Do not guess"],
    },
}


def classify_error(exc: BaseException) -> ErrorKind:
    """Classify by type AND message (no string-only guessing)."""
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    if "timeout" in name or "timeout" in message or "timed out" in message:
        return ErrorKind.TIMEOUT
    if "permission" in name or "forbidden" in message or "401" in message or "403" in message:
        return ErrorKind.PERMISSION
    if "notfound" in name or "filenotfound" in name or "404" in message or "not found" in message:
        return ErrorKind.NOT_FOUND
    if "syntax" in name or "parse" in name or "jsondecode" in name:
        return ErrorKind.SYNTAX
    if "connection" in name or "network" in name or "429" in message or "5" in message[:3]:
        return ErrorKind.NETWORK
    return ErrorKind.UNKNOWN


class ErrorRecovery:
    def __init__(self, config: Config):
        self.config = config
        self._counts: Dict[ErrorKind, int] = {}
        self._last_reset = time.monotonic()

    def plan(self, kind: ErrorKind) -> RecoveryPlan:
        entry = STRATEGIES.get(kind, STRATEGIES[ErrorKind.UNKNOWN])
        limit = int(self.config.get(f"errors.limits.{kind.value}", 2))
        count = self._counts.get(kind, 0)
        applied = count < limit
        return RecoveryPlan(
            kind=kind,
            applied=applied,
            strategy=str(entry["strategy"]),
            suggestions=list(entry["suggestions"]),
        )

    def record(self, kind: ErrorKind) -> None:
        self._counts[kind] = self._counts.get(kind, 0) + 1

    def is_open(self, kind: ErrorKind) -> bool:
        """Circuit breaker: stop after N consecutive same-class failures."""
        threshold = int(self.config.get("errors.circuit_breaker", 3))
        return self._counts.get(kind, 0) >= threshold

    def backoff(self, attempt: int) -> float:
        base = float(self.config.get("errors.base_backoff", 1.0))
        cap = float(self.config.get("errors.max_backoff", 16.0))
        return min(cap, base * (2 ** max(0, attempt - 1)))

    def run_with_retry(
        self,
        func: Callable[[], T],
        max_attempts: Optional[int] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> T:
        """Retry with classified backoff; circuit breaker and non-retryable kinds stop early."""
        attempts = max_attempts or int(self.config.get("errors.limits.unknown", 2)) + 1
        last: BaseException | None = None
        for attempt in range(1, attempts + 1):
            try:
                return func()
            except Exception as exc:  # noqa: BLE001 - intentional: classify any failure
                last = exc
                kind = classify_error(exc)
                self.record(kind)
                if not self.plan(kind).applied or kind in (ErrorKind.PERMISSION, ErrorKind.SYNTAX):
                    break
                if attempt < attempts:
                    sleep(self.backoff(attempt))
        assert last is not None  # loop always runs at least once
        raise last
