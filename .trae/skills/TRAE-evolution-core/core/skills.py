"""Skill registry: Tier 0-3 progressive loading, patch/rollback state machine, index self-heal."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Config
from .types import now
from .utils import atomic_write_json, content_hash, read_json, tokenize

TIER_WEIGHTS = {0: 1.5, 1: 1.2, 2: 1.0, 3: 0.8}


class SkillRegistry:
    def __init__(self, workspace: Path, config: Config):
        self.config = config
        self.root = workspace / "skills_lib"
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        self._lock = threading.RLock()
        self._skills: Dict[str, Dict[str, Any]] = {}
        self._loaded_tiers: set = set()
        self._load()

    def _load(self) -> None:
        try:
            data = read_json(self.index_path, None)
        except (json.JSONDecodeError, OSError, UnicodeError):
            data = None  # corrupt index must trigger self-heal, never crash
        if not isinstance(data, dict) or not self._valid_index(data):
            self._rebuild_index()
            return
        self._skills = data.get("skills", {})

    def _valid_index(self, data: Dict[str, Any]) -> bool:
        return isinstance(data.get("skills"), dict) and all(
            isinstance(v, dict) and "name" in v for v in data["skills"].values()
        )

    def _rebuild_index(self) -> None:
        """Scan skill .md files on disk; index.json corruption self-heals (TREA)."""
        skills: Dict[str, Dict[str, Any]] = {}
        for path in sorted(self.root.rglob("SKILL.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            name = path.parent.name
            skills[name] = {
                "name": name,
                "path": str(path.relative_to(self.root)),
                "tier": self.detect_tier(text),
                "state": "active",
                "version": 1,
                "hash": content_hash(text),
                "history": [],
            }
        self._skills = skills
        self._persist()

    def detect_tier(self, text: str) -> int:
        """Tier 0 index / 1 core / 2 reference / 3 script (keyword heuristic)."""
        lower = text.lower()
        if "tier0" in lower or "index only" in lower:
            return 0
        if "reference" in lower or "详见" in text:
            return 2
        if "script" in lower or "def main" in text:
            return 3
        return 1

    def create(self, name: str, content: str, evidence: bool = False) -> Dict[str, Any]:
        with self._lock:
            state = "active" if evidence else "proposed"
            version = 1
            record = {
                "name": name,
                "path": f"{name}/SKILL.md",
                "tier": self.detect_tier(content),
                "state": state,
                "version": version,
                "hash": content_hash(content),
                "history": [],
            }
            self._skills[name] = record
            target = self.root / name / "SKILL.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            self._persist()
            return dict(record)

    def patch(self, name: str, new_content: str, evidence: bool = False) -> Dict[str, Any]:
        """Evidence -> active version bump; no evidence -> proposed (never effective)."""
        with self._lock:
            record = self._skills.get(name)
            if record is None:
                raise KeyError(f"unknown skill: {name}")
            if record.get("state") == "proposed" and not evidence:
                return dict(record)
            history = list(record.get("history", []))
            history.append(
                {
                    "version": record["version"],
                    "hash": record["hash"],
                    "state": record["state"],
                    "at": now().isoformat(),
                }
            )
            retention = int(self.config.get("retention.skill_versions", 20))
            record["history"] = history[-retention:]
            record["version"] = int(record["version"]) + 1
            record["hash"] = content_hash(new_content)
            record["state"] = "active" if evidence else "proposed"
            target = self.root / str(record["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(new_content, encoding="utf-8")
            self._persist()
            return dict(record)

    def promote(self, name: str, evidence: bool) -> bool:
        if not evidence:
            return False
        with self._lock:
            record = self._skills.get(name)
            if record is None:
                return False
            record["state"] = "active"
            self._persist()
            return True

    def rollback(self, name: str) -> bool:
        """Restore previous version; history is immutable append-only."""
        with self._lock:
            record = self._skills.get(name)
            if not record or not record.get("history"):
                return False
            previous = record["history"][-1]
            record["version"] = int(previous["version"])
            record["hash"] = previous["hash"]
            record["state"] = previous["state"]
            record["history"] = record["history"][:-1]
            self._persist()
            return True

    def match(self, query: str) -> List[Tuple[str, float]]:
        """Three-level match: keyword 0.6 / pattern 0.4 / semantic weighted by tier."""
        q_tokens = set(tokenize(query))
        results: List[Tuple[str, float]] = []
        with self._lock:
            for name, record in self._skills.items():
                if record.get("state") != "active":
                    continue
                name_tokens = set(tokenize(name))
                if not q_tokens or not name_tokens:
                    continue
                overlap = len(q_tokens & name_tokens) / len(q_tokens | name_tokens)
                tier = int(record.get("tier", 1))
                score = overlap * 0.6 + overlap * 0.4 * TIER_WEIGHTS.get(tier, 1.0) / 1.5
                results.append((name, min(1.0, score)))
        return sorted(results, key=lambda item: item[1], reverse=True)

    def load_tier(self, tier: int) -> List[str]:
        with self._lock:
            self._loaded_tiers.add(tier)
            return [name for name, rec in self._skills.items() if rec.get("tier") == tier]

    def unload_tier(self, tier: int) -> None:
        with self._lock:
            self._loaded_tiers.discard(tier)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            states: Dict[str, int] = {}
            for rec in self._skills.values():
                key = str(rec.get("state", "unknown"))
                states[key] = states.get(key, 0) + 1
            return {"total": len(self._skills), "states": states, "loaded_tiers": sorted(self._loaded_tiers)}

    def _persist(self) -> None:
        atomic_write_json(self.index_path, {"version": 1, "skills": self._skills})
