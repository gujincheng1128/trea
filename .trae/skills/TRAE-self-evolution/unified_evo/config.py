# -*- coding: utf-8 -*-
"""配置加载与校验。

优先级：显式 path > 技能根目录 config.yaml > 内置默认值。
支持 YAML（安装了 PyYAML 时）与 JSON 两种格式，缺依赖时自动降级。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional

from .types import ConfigError

SKILL_ROOT = Path(__file__).resolve().parent.parent

DEFAULTS: Dict[str, Any] = {
    "version": "5.0.0",
    "home": "~/.trae-cn/self-evolution",
    "constitution": {
        "enabled": True,
        "auto_approve": False,
        "audit": True,
        "allow_roots": ["~"],
        "deny_paths": [
            "C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)",
            "/etc", "/usr", "/bin", "/boot", "/dev",
        ],
        "deny_commands": [
            r"rm\s+-rf\s+/", r"\bformat\b", r"\bmkfs\b", r"\bdiskpart\b",
            r"del\s+/[sq]\s+[a-zA-Z]:\\", r"\bshutdown\b", r"\breboot\b",
            r":\(\)\{.*\};:", r"\bcipher\s+/w\b",
        ],
        "domains": {
            "code": {"allow": ["read", "write", "edit", "test", "compile", "bash"],
                     "deny": ["force_push_main", "delete_repo"]},
            "ops": {"allow": ["deploy", "restart", "scale", "monitor"],
                    "deny": ["delete_prod", "drop_database"]},
            "content": {"allow": ["generate", "publish", "revise"],
                        "deny": ["pii_leak", "copyright_violation"]},
            "general": {"allow": ["read", "write", "analyze"], "deny": []},
        },
    },
    "memory": {
        "frozen_limits": {"memory": 2200, "user": 1375},
        "hot_max_items": 200,
        "warm_retention_days": 180,
        "warm_max_rows": 5000,
        "dedup_threshold": 0.92,
        "dedup_scan": 200,
        "recall_top_k": 5,
    },
    "scorer": {
        "weights": {
            "depth": 0.20, "breadth": 0.15, "novelty": 0.15, "credibility": 0.15,
            "density": 0.10, "diversity": 0.05, "actionability": 0.10, "analysis": 0.10,
        },
        "grades": {"S": 90, "A": 75, "B": 60, "C": 40},
    },
    "trigger": {
        "weights": {
            "error_rate": 0.25, "knowledge_gap": 0.30, "performance_drop": 0.20,
            "time_based": 0.10, "proactive": 0.15,
        },
        "thresholds": {"evolve": 40, "high": 60, "urgent": 80},
        "error_threshold": 2,
        "gap_threshold": 2,
        "perf_drop": 0.10,
        "time_days": 7,
        "proactive_hours": 24,
        "min_interval_hours": 6,
        "error_window_hours": 24,
    },
    "workflow": {
        "simplified_chars": 60,
        "simplified_tokens": 8,
        "quality_threshold": 70,
        "deadline_seconds": 120,
        "max_tool_calls": 40,
        "max_strengthen": 1,
        "max_auto_evolutions": 1,
        "auto_evolve_cooldown_seconds": 60,
    },
    "evolution": {
        "enabled": True,
        "l1": {"tool_call_threshold": 5},
        "l2": {"min_samples": 5, "promote_delta": 1.0},
        "l3": {"enabled": False, "min_quality": 70},
        "lock_stale_minutes": 30,
    },
    "skills": {"max_auto_skills": 200, "min_description_chars": 10},
    "trajectory": {"max_file_mb": 16, "keep_recent": 2000},
    "llm": {
        "enabled": False,
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "api_key": "",
        "model": "gpt-4o-mini",
        "timeout_seconds": 30,
        "max_retries": 3,
        "temperature": 0.3,
    },
}


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """递归合并；override 中的 None 视为“不覆盖”。"""
    result = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if value is None:
            continue
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _read_file(path: Path) -> Dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件 {path}: {exc}") from exc
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError:
            raise ConfigError("读取 YAML 配置需要 PyYAML；请改用 JSON 或 pip install pyyaml")
        try:
            data = yaml.safe_load(raw) or {}
        except Exception as exc:  # yaml 的异常类型不稳定，统一转换
            raise ConfigError(f"YAML 解析失败 {path}: {exc}") from exc
    else:
        try:
            data = json.loads(raw or "{}")
        except json.JSONDecodeError as exc:
            raise ConfigError(f"JSON 解析失败 {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"配置根节点必须是对象，实际是 {type(data).__name__}")
    return data


class Config:
    """点号访问的配置对象。"""

    def __init__(self, data: Dict[str, Any], path: Optional[Path] = None):
        self._data = data
        self.path = path
        self.base_dir = path.parent if path else SKILL_ROOT

    # -- 构造 --
    @classmethod
    def load(cls, path: Optional[str | Path] = None,
             overrides: Optional[Dict[str, Any]] = None) -> "Config":
        cfg_path: Optional[Path] = None
        if path is not None:
            cfg_path = Path(path).expanduser().resolve()
            if not cfg_path.exists():
                raise ConfigError(f"配置文件不存在: {cfg_path}")
        else:
            for candidate in (SKILL_ROOT / "config.yaml", SKILL_ROOT / "config.json"):
                if candidate.exists():
                    cfg_path = candidate
                    break
        data = _read_file(cfg_path) if cfg_path else {}
        merged = deep_merge(DEFAULTS, data)
        if overrides:
            merged = deep_merge(merged, overrides)
        cfg = cls(merged, cfg_path)
        cfg.validate()
        return cfg

    # -- 读取 --
    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def section(self, name: str) -> Dict[str, Any]:
        value = self.get(name, {})
        if not isinstance(value, dict):
            raise ConfigError(f"配置段 {name} 必须是对象")
        return value

    @property
    def home(self) -> Path:
        raw = str(self.get("home", "~/.trae-cn/self-evolution"))
        home = Path(raw).expanduser()
        if not home.is_absolute():
            home = (self.base_dir / home).resolve()
        return home

    def path_for(self, *parts: str) -> Path:
        return self.home.joinpath(*parts)

    def normalized_weights(self, section: str, field: str = "weights") -> Dict[str, float]:
        weights = self.get(f"{section}.{field}", {}) or {}
        total = sum(float(v) for v in weights.values() if float(v) > 0)
        if total <= 0:
            raise ConfigError(f"{section}.{field} 权重之和必须大于 0")
        return {k: float(v) / total for k, v in weights.items() if float(v) > 0}

    # -- 校验 --
    def validate(self) -> None:
        scorer = self.section("scorer")
        weights = scorer.get("weights") or {}
        if not weights or sum(float(v) for v in weights.values()) <= 0:
            raise ConfigError("scorer.weights 不能为空且总和必须大于 0")
        if any(float(v) < 0 for v in weights.values()):
            raise ConfigError("scorer.weights 不允许负数")

        trigger = self.section("trigger")
        tw = trigger.get("weights") or {}
        if not tw or sum(float(v) for v in tw.values()) <= 0:
            raise ConfigError("trigger.weights 不能为空且总和必须大于 0")
        th = trigger.get("thresholds") or {}
        if not (float(th.get("evolve", 0)) < float(th.get("high", 60)) <= float(th.get("urgent", 80))):
            raise ConfigError("trigger.thresholds 必须满足 evolve < high <= urgent")

        wf = self.section("workflow")
        for key in ("deadline_seconds", "max_tool_calls", "max_strengthen", "max_auto_evolutions"):
            if float(wf.get(key, 0)) < 0:
                raise ConfigError(f"workflow.{key} 不能为负数")

        home = self.home
        if home.exists() and not home.is_dir():
            raise ConfigError(f"home 已存在但不是目录: {home}")

    # -- 落盘 --
    def dump(self, path: Optional[str | Path] = None) -> Path:
        target = Path(path).expanduser() if path else (SKILL_ROOT / "config.json")
        text = json.dumps(self._data, ensure_ascii=False, indent=2)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
        return target

    def to_dict(self) -> Dict[str, Any]:
        return copy.deepcopy(self._data)
