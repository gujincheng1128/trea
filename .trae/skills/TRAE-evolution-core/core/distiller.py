"""Five-class knowledge distillation with dual dedup and quality gate (threshold 40)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Config
from .types import (
    VALID_KNOWLEDGE_TRANSITIONS,
    KnowledgeItem,
    KnowledgeStatus,
    now,
)
from .utils import atomic_write_json, content_hash, jaccard, read_json, sanitize_text, tokenize

CATEGORIES = ("skill", "insight", "correction", "method", "case")


class Distiller:
    def __init__(self, workspace: Path, config: Config):
        self.config = config
        self.path = workspace / "knowledge.json"
        self._lock = threading.RLock()
        self._items: Dict[str, Dict[str, Any]] = read_json(self.path, {}) or {}

    def classify(self, text: str) -> str:
        if any(k in text for k in ("修正", "错了", "纠正", "fix", "correct")):
            return "correction"
        if any(k in text for k in ("步骤", "方法", "流程", "how to", "recipe")):
            return "method"
        if any(k in text for k in ("例如", "案例", "case", "实例")):
            return "case"
        if any(k in text for k in ("技巧", "trick", "skill", "命令")):
            return "skill"
        return "insight"

    def dedup(self, text: str, category: str) -> Tuple[bool, str]:
        """Hash exact + Jaccard near-duplicate. Returns (is_duplicate, hash)."""
        digest = content_hash(text)
        tokens = set(tokenize(text))
        threshold = float(self.config.get("dedup_jaccard", 0.85))
        with self._lock:
            for item in self._items.values():
                if item.get("hash") == digest:
                    return True, digest
                if item.get("category") == category and jaccard(tokens, set(item.get("tokens", []))) >= threshold:
                    return True, digest
        return False, digest

    def deposit(
        self,
        text: str,
        score: float,
        category: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[KnowledgeItem]:
        """Return the deposited item or None if it failed the quality gate."""
        minimum = float(self.config.get("quality_threshold", 40))
        if score < minimum or not text.strip():
            return None
        category = category or self.classify(text)
        duplicate, digest = self.dedup(text, category)
        if duplicate:
            return None
        key = digest
        with self._lock:
            self._items[key] = {
                "key": key,
                "content": sanitize_text(text),
                "category": category,
                "hash": digest,
                "tokens": sorted(set(tokenize(text))),
                "status": KnowledgeStatus.UNVERIFIED.value,
                "version": 1,
                "score": score,
                "metadata": metadata or {},
                "updated_at": now().isoformat(),
            }
            self._persist()
        return KnowledgeItem(key=key, content=sanitize_text(text), version=1)

    def set_status(self, key: str, status: KnowledgeStatus) -> bool:
        """Enforce the knowledge verification state machine (huxia-core)."""
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return False
            current = KnowledgeStatus(item.get("status", "unverified"))
            if status not in VALID_KNOWLEDGE_TRANSITIONS[current]:
                return False
            item["status"] = status.value
            item["version"] = int(item.get("version", 1)) + 1
            item["updated_at"] = now().isoformat()
            self._persist()
            return True

    def verification_score(self, key: str) -> float:
        item = self._items.get(key, {})
        return KnowledgeItem(
            key=key,
            content="",
            status=KnowledgeStatus(item.get("status", "unverified")),
        ).verification_score

    def list_items(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            values = list(self._items.values())
        if category:
            values = [v for v in values if v.get("category") == category]
        return values

    def _persist(self) -> None:
        atomic_write_json(self.path, self._items)
