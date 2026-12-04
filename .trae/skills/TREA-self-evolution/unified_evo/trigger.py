# -*- coding: utf-8 -*-
"""五维触发检测。

修复了源实现中 ``check()`` 内部修改 proactive 状态导致“查询即消耗信号”的缺陷：
本实现只读计算，状态变更必须显式调用 ``mark_checked()`` / ``mark_evolved()``。
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .types import Priority
from .utils import atomic_write, now_iso, parse_iso


@dataclass
class TriggerDecision:
    should_evolve: bool
    score: float
    priority: Priority
    signals: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)
    cooldown_active: bool = False
    ts: str = field(default_factory=now_iso)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["priority"] = self.priority.value
        return data


class Trigger:
    def __init__(self, config: Config, state_path: Optional[Path] = None):
        self.config = config
        section = config.section("trigger")
        self.weights = config.normalized_weights("trigger", "weights")
        self.thresholds = section.get("thresholds", {})
        self.error_threshold = int(section.get("error_threshold", 2))
        self.gap_threshold = int(section.get("gap_threshold", 2))
        self.perf_drop_threshold = float(section.get("perf_drop", 0.10))
        self.time_days = int(section.get("time_days", 7))
        self.proactive_hours = int(section.get("proactive_hours", 24))
        self.min_interval_hours = float(section.get("min_interval_hours", 6))
        self.error_window_hours = int(section.get("error_window_hours", 24))

        self.state_path = state_path or (config.home / "state" / "trigger.json")
        self._lock = threading.RLock()
        self._state: Dict[str, Any] = self._default_state()
        self.load()

    @staticmethod
    def _default_state() -> Dict[str, Any]:
        return {
            "last_evolution": None,
            "last_check": None,
            "errors": [],
            "unresolved": 0,
            "perf_baseline": None,
            "perf_current": None,
            "evolution_count": 0,
        }

    # -- 状态 ----------------------------------------------------------
    def load(self) -> None:
        if not self.state_path.exists():
            return
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key, value in self._default_state().items():
                    self._state[key] = data.get(key, value)
        except (OSError, json.JSONDecodeError):
            self._state = self._default_state()

    def save(self) -> None:
        with self._lock:
            atomic_write(self.state_path, json.dumps(self._state, ensure_ascii=False, indent=2))

    # -- 记录 ----------------------------------------------------------
    def record_error(self, detail: str = "") -> None:
        with self._lock:
            self._state["errors"].append(now_iso())
            self._prune_errors()
            self.save()

    def record_gap(self, count: int = 1) -> None:
        with self._lock:
            self._state["unresolved"] = max(0, int(self._state["unresolved"]) + count)
            self.save()

    def resolve_gap(self, count: int = 1) -> None:
        with self._lock:
            self._state["unresolved"] = max(0, int(self._state["unresolved"]) - count)
            self.save()

    def update_performance(self, score: float, baseline: Optional[float] = None) -> None:
        with self._lock:
            if baseline is not None:
                self._state["perf_baseline"] = float(baseline)
            elif self._state["perf_baseline"] is None:
                self._state["perf_baseline"] = float(score)
            self._state["perf_current"] = float(score)
            self.save()

    def mark_evolved(self) -> None:
        with self._lock:
            self._state["last_evolution"] = now_iso()
            self._state["evolution_count"] = int(self._state["evolution_count"]) + 1
            self._state["errors"] = []
            self._state["unresolved"] = 0
            self.save()

    def mark_checked(self) -> None:
        with self._lock:
            self._state["last_check"] = now_iso()
            self.save()

    def _prune_errors(self) -> None:
        cutoff = datetime.now() - timedelta(hours=self.error_window_hours)
        self._state["errors"] = [t for t in self._state["errors"]
                                 if parse_iso(t) >= cutoff][-200:]

    # -- 计算 ----------------------------------------------------------
    def _error_signal(self, now: datetime) -> Dict[str, Any]:
        cutoff = now - timedelta(hours=self.error_window_hours)
        recent = [t for t in self._state["errors"] if parse_iso(t) >= cutoff]
        triggered = len(recent) >= self.error_threshold
        score = min(100.0, 25.0 * len(recent)) if triggered else 0.0
        return {"triggered": triggered, "score": score, "weight": self.weights["error_rate"],
                "detail": f"{self.error_window_hours}h 内错误 {len(recent)} 次"}

    def _gap_signal(self) -> Dict[str, Any]:
        count = int(self._state["unresolved"])
        triggered = count >= self.gap_threshold
        score = min(100.0, 30.0 * count) if triggered else 0.0
        return {"triggered": triggered, "score": score, "weight": self.weights["knowledge_gap"],
                "detail": f"未解缺口 {count} 个"}

    def _perf_signal(self) -> Dict[str, Any]:
        baseline = self._state["perf_baseline"]
        current = self._state["perf_current"]
        if baseline in (None, 0) or current is None:
            return {"triggered": False, "score": 0.0, "weight": self.weights["performance_drop"],
                    "detail": "无性能基线"}
        drop = (float(baseline) - float(current)) / float(baseline)
        triggered = drop >= self.perf_drop_threshold
        score = min(100.0, drop * 300.0) if triggered else 0.0
        return {"triggered": triggered, "score": score, "weight": self.weights["performance_drop"],
                "detail": f"性能下降 {drop:.1%}"}

    def _time_signal(self, now: datetime) -> Dict[str, Any]:
        last = self._state["last_evolution"]
        days = 999.0 if not last else max(0.0, (now - parse_iso(last)).total_seconds() / 86400)
        triggered = days >= self.time_days
        score = min(100.0, days * 5.0) if triggered else 0.0
        return {"triggered": triggered, "score": score, "weight": self.weights["time_based"],
                "detail": f"距上次进化 {days:.1f} 天"}

    def _proactive_signal(self, now: datetime) -> Dict[str, Any]:
        last = self._state["last_check"]
        hours = 999.0 if not last else max(0.0, (now - parse_iso(last)).total_seconds() / 3600)
        triggered = hours >= self.proactive_hours
        score = min(100.0, hours * 2.0) if triggered else 0.0
        return {"triggered": triggered, "score": score, "weight": self.weights["proactive"],
                "detail": f"距上次主动检查 {hours:.1f} 小时"}

    def check(self, manual: bool = False, now: Optional[datetime] = None) -> TriggerDecision:
        now = now or datetime.now()
        if manual:
            return TriggerDecision(True, 100.0, Priority.URGENT,
                                   {"manual": {"triggered": True, "score": 100.0, "weight": 1.0,
                                               "detail": "手动触发"}},
                                   ["用户手动触发"], False, now.isoformat(timespec="seconds"))

        signals = {
            "error_rate": self._error_signal(now),
            "knowledge_gap": self._gap_signal(),
            "performance_drop": self._perf_signal(),
            "time_based": self._time_signal(now),
            "proactive": self._proactive_signal(now),
        }
        total = round(sum(s["score"] * s["weight"] for s in signals.values()), 1)
        reasons = [f"{name}: {sig['detail']}" for name, sig in signals.items() if sig["triggered"]]

        cooldown = False
        last = self._state["last_evolution"]
        if last:
            elapsed = (now - parse_iso(last)).total_seconds() / 3600
            cooldown = elapsed < self.min_interval_hours
        if cooldown and total < float(self.thresholds.get("urgent", 80)):
            reasons.append(f"进化冷却中（{self.min_interval_hours}h 内已进化）")

        should = total >= float(self.thresholds.get("evolve", 40)) and not cooldown
        if total >= float(self.thresholds.get("urgent", 80)):
            priority = Priority.URGENT
        elif total >= float(self.thresholds.get("high", 60)):
            priority = Priority.HIGH
        elif should:
            priority = Priority.MEDIUM
        else:
            priority = Priority.LOW
        return TriggerDecision(should, total, priority, signals, reasons, cooldown,
                               now.isoformat(timespec="seconds"))

    def status(self) -> Dict[str, Any]:
        decision = self.check()
        return {
            "score": decision.score,
            "should_evolve": decision.should_evolve,
            "priority": decision.priority.value,
            "cooldown_active": decision.cooldown_active,
            "reasons": decision.reasons,
            "last_evolution": self._state["last_evolution"],
            "last_check": self._state["last_check"],
            "errors_in_window": len(self._state["errors"]),
            "unresolved": self._state["unresolved"],
            "evolution_count": self._state["evolution_count"],
        }
