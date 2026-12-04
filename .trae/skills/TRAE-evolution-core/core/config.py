"""Configuration with defaults, YAML/JSON loading, validation and dotted access.

YAML is optional: if PyYAML is unavailable we fall back to a small JSON-file
loader. This keeps the core stdlib-only without giving up config files.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional

from .types import ConfigError

DEFAULTS: Dict[str, Any] = {
    "version": "1.0.1",
    "deposit_threshold": 60,
    "trigger_threshold": 40,
    "high_priority_threshold": 60,
    "urgent_threshold": 80,
    "cooling_hours": 6,
    "max_rounds": 10,
    "max_tool_calls": 50,
    "max_runtime_seconds": 3600,
    "gate_exit_codes": {"done": 0, "done_with_risk": 10, "continue": 20, "blocked": 30},
    "trigger_weights": {
        "error": 30,
        "gap": 30,
        "perf": 25,
        "stale": 15,
        "reuse": 10,
    },
    "main_signal_boost": 0.35,
    "score_grade": {"S": 90, "A": 75, "B": 60, "C": 40},
    "dedup_jaccard": 0.85,
    "reuse_match": 0.3,
    "reviewer_weight": 0.4,
    "heuristic_weight": 0.6,
    "quality_threshold": 40,
    "gepa": {
        "population_size": 10,
        "mutation_rate": 0.3,
        "crossover_rate": 0.5,
        "max_generations": 20,
        "convergence_threshold": 0.05,
        "approval_rate": 0.8,
        "elite_fraction": 0.2,
    },
    "memory": {
        "hot_capacity": 100,
        "warm_ttl_days": 7,
        "cold_min_importance": 6,
        "decay_days": 30,
        "decay_min_access": 2,
        "decay_min_success_rate": 0.5,
        "frozen_char_limit": 2200,
        "user_char_limit": 1375,
    },
    "constitution": {
        "protected_paths": ["/etc", "/proc", "/sys"],
        "banned_commands": [
            "rm -rf /",
            "mkfs",
            "diskpart",
            "shutdown",
            "format c:",
        ],
        "max_risk_level": "high",
        "require_approval_for": ["medium", "high"],
    },
    "llm": {
        "prefer_free_tier": True,
        "timeout": 30,
        "max_retries": 3,
        "base_backoff": 1.0,
        "providers": [],
    },
    "errors": {
        "limits": {"timeout": 3, "not_found": 3, "permission": 1, "syntax": 3, "network": 5, "unknown": 2},
        "base_backoff": 1.0,
        "max_backoff": 16.0,
        "circuit_breaker": 3,
    },
    "retention": {"trajectory_days": 30, "skill_versions": 20, "max_trajectory_lines": 10000},
    # SOP #8: hard gates for high-risk / credit-consuming actions. Default deny.
    "safety": {
        "credits_confirmed": False,  # must be explicitly true before live LLM calls
        "allow_live_llm": True,  # feature switch; false disables all outbound LLM entirely
        "preflight_required": True,  # fail fast on missing config/env, no silent degrade
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _load_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore

            data = yaml.safe_load(text)
        except ImportError:
            # Minimal YAML subset: top-level scalars and 2-space nested maps.
            data = _parse_simple_yaml(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be a mapping: {path}")
    return data


def _parse_simple_yaml(text: str) -> Dict[str, Any]:
    """Fallback parser for `key: value` + 2-space indented maps. No lists."""
    root: Dict[str, Any] = {}
    stack: list = [(-1, root)]
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        if not stack:
            stack.append((-1, root))
        parent = stack[-1][1]
        if value == "":
            child: Dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _coerce(value)
    return root


def _coerce(value: str) -> Any:
    low = value.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value.strip('"\'')


class Config:
    """Immutable-by-convention config with dotted lookup."""

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        source = _load_file(path) if path is not None else (data or {})
        self._data = _deep_merge(DEFAULTS, source)
        self._validate()

    def _validate(self) -> None:
        for key in ("deposit_threshold", "trigger_threshold", "max_rounds", "quality_threshold"):
            value = self.get(key)
            if not isinstance(value, (int, float)) or value < 0:
                raise ConfigError(f"{key} must be a non-negative number, got {value!r}")
        if self.get("trigger_threshold") > self.get("deposit_threshold"):
            raise ConfigError("trigger_threshold must not exceed deposit_threshold")
        weights = self.get("trigger_weights")
        if not isinstance(weights, dict):
            raise ConfigError("trigger_weights must be a mapping")
        total = sum(float(v) for v in weights.values())
        if total <= 0:
            raise ConfigError("trigger_weights must sum to a positive value")

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def as_dict(self) -> Dict[str, Any]:
        return copy.deepcopy(self._data)

    @classmethod
    def load(cls, path: Path) -> "Config":
        return cls(path=path)
