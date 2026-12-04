"""Five-signal trigger with pure-readonly check, lock, normalisation, cooldown & latch."""

from __future__ import annotations

import json
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict

from .config import Config
from .types import now
from .utils import atomic_write_json, clamp, read_json


class Trigger:
    """check() never mutates state; mark_* methods are the only writers."""

    def __init__(self, workspace: Path, config: Config):
        self.config = config
        self.path = workspace / "trigger_state.json"
        self._lock = threading.RLock()
        self._state: Dict[str, Any] = read_json(self.path, None) or self._default()

    @staticmethod
    def _default() -> Dict[str, Any]:
        return {
            "error_count": 0,
            "unresolved": 0,
            "perf_drop": 0.0,
            "last_evolution": None,
            "reuse_hits": 0,
            "reuse_total": 0,
            "latched": False,
            "marked_at": None,
        }

    # -------- signal computation (pure) -------- #
    def compute_score(self, state: Dict[str, Any] | None = None) -> Dict[str, Any]:
        state = state if state is not None else self._state
        weights: Dict[str, float] = {
            k: float(v) for k, v in self.config.get("trigger_weights", {}).items()
        }
        wsum = sum(weights.values()) or 1.0
        signals = {
            "error": min(100.0, float(state.get("error_count", 0)) * 12.0),
            "gap": min(100.0, float(state.get("unresolved", 0)) * 25.0),
            "perf": min(100.0, float(state.get("perf_drop", 0.0)) * 100.0),
            "stale": self._stale_score(state),
            "reuse": self._reuse_score(state),
        }
        weighted = sum(signals.get(k, 0.0) * (w / wsum) for k, w in weights.items())
        strongest = max(signals.values()) if signals else 0.0
        boost = float(self.config.get("main_signal_boost", 0.35))
        score = clamp(weighted + boost * strongest, 0.0, 100.0)  # normalised, no overflow
        return {"score": round(score, 2), "signals": {k: round(v, 2) for k, v in signals.items()}}

    def _stale_score(self, state: Dict[str, Any]) -> float:
        last = state.get("last_evolution")
        if not last:
            return 100.0
        try:
            from datetime import datetime

            dt = datetime.fromisoformat(str(last))
            days = (now() - dt).days
            return min(100.0, max(0.0, days / 7.0 * 100.0))
        except ValueError:
            return 100.0

    @staticmethod
    def _reuse_score(state: Dict[str, Any]) -> float:
        total = int(state.get("reuse_total", 0))
        if total == 0:
            return 0.0
        miss_rate = 1.0 - (int(state.get("reuse_hits", 0)) / total)
        return min(100.0, miss_rate * 100.0)

    # -------- public API -------- #
    def check(self) -> Dict[str, Any]:
        """Purely read-only: never writes state or files."""
        with self._lock:
            result = self.compute_score(dict(self._state))
        score = result["score"]
        if self._state.get("latched"):
            result.update(level="latched", should_evolve=False)
            return result
        if self._in_cooldown():
            result.update(level="cooldown", should_evolve=False)
            return result
        urgent = float(self.config.get("urgent_threshold", 80))
        high = float(self.config.get("high_priority_threshold", 60))
        base = float(self.config.get("trigger_threshold", 40))
        level = "urgent" if score >= urgent else "high" if score >= high else "normal" if score >= base else "idle"
        result.update(level=level, should_evolve=score >= base)
        return result

    def _in_cooldown(self) -> bool:
        last = self._state.get("marked_at")
        if not last:
            return False
        try:
            from datetime import datetime

            dt = datetime.fromisoformat(str(last))
            hours = float(self.config.get("cooling_hours", 6))
            return now() - dt < timedelta(hours=hours)
        except ValueError:
            return False

    def mark_error(self, count: int | None = None) -> None:
        """Window overwrite (not increment) to avoid unbounded growth (yun bug fix)."""
        with self._lock:
            self._state["error_count"] = int(count) if count is not None else self._state["error_count"] + 1
            self._persist()

    def mark_gap(self, unresolved: int) -> None:
        with self._lock:
            self._state["unresolved"] = max(0, int(unresolved))
            self._persist()

    def mark_perf(self, drop: float, has_baseline: bool = True) -> None:
        """No baseline -> no verdict (avoids phantom 25% triggers)."""
        if not has_baseline:
            return
        with self._lock:
            self._state["perf_drop"] = clamp(float(drop), 0.0, 1.0)
            self._persist()

    def mark_reuse(self, hit: bool) -> None:
        with self._lock:
            self._state["reuse_total"] = int(self._state.get("reuse_total", 0)) + 1
            if hit:
                self._state["reuse_hits"] = int(self._state.get("reuse_hits", 0)) + 1
            self._persist()

    def mark_evolution_done(self) -> None:
        with self._lock:
            self._state["last_evolution"] = now().isoformat()
            self._state["marked_at"] = now().isoformat()
            self._state["error_count"] = 0
            self._state["unresolved"] = 0
            self._state["perf_drop"] = 0.0
            self._state["latched"] = False
            self._persist()

    def set_latch(self, value: bool) -> None:
        with self._lock:
            self._state["latched"] = bool(value)
            self._persist()

    def _persist(self) -> None:
        atomic_write_json(self.path, self._state)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            import copy

            return copy.deepcopy(self._state)
