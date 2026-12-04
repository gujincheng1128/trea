"""Thread-safe four-layer memory with DCP dream consolidation and 3-D decay.

Layers (behaviour differs, not just names):
- FROZEN: append-only, char-capped, never auto-evicted.
- HOT: working set, capacity-capped, RLock protected.
- WARM: TTL + access based, feeds dream consolidation.
- COLD: long-term, importance gated, SQLite FTS5 (LIKE fallback).
- DREAM: relation edges only (no body text).
"""

from __future__ import annotations

import sqlite3
import threading
from collections import OrderedDict
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Config
from .types import MemoryError, MemoryItem, MemoryLayer, now
from .utils import atomic_write_json, jaccard, read_json, sanitize_text, tokenize


class Memory:
    def __init__(self, workspace: Path, config: Config):
        self.workspace = workspace
        self.config = config
        self.root = workspace / "memory"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._frozen: "OrderedDict[str, str]" = OrderedDict()
        self._hot: "OrderedDict[str, MemoryItem]" = OrderedDict()
        self._dream: Dict[str, List[str]] = {}
        self._db_path = self.root / "cold.sqlite3"
        self._init_db()
        self._load_frozen()

    # ------------------------------------------------------------------ #
    # SQLite COLD layer
    # ------------------------------------------------------------------ #
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS cold (
                        key TEXT PRIMARY KEY, content TEXT NOT NULL,
                        importance REAL DEFAULT 5, created_at TEXT NOT NULL
                    )"""
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_cold_key ON cold(key)")
        except sqlite3.Error as exc:
            raise MemoryError(f"failed to init cold memory: {exc}") from exc

    def _load_frozen(self) -> None:
        path = self.root / "frozen.json"
        data = read_json(path, {})
        if isinstance(data, dict):
            for key, value in data.items():
                self._frozen[str(key)] = str(value)

    def _save_frozen(self) -> None:
        atomic_write_json(self.root / "frozen.json", dict(self._frozen))

    # ------------------------------------------------------------------ #
    # FROZEN / HOT
    # ------------------------------------------------------------------ #
    def freeze(self, key: str, content: str) -> None:
        """Write immediately; effective on next session (Hermes frozen snapshot)."""
        limit = int(self.config.get("memory.frozen_char_limit", 2200))
        with self._lock:
            self._frozen[key] = sanitize_text(content)[:limit]
            self._frozen.move_to_end(key)
            self._save_frozen()

    def get_frozen(self) -> str:
        with self._lock:
            return "\n".join(f"{k}: {v}" for k, v in self._frozen.items())

    def put_hot(self, item: MemoryItem) -> None:
        with self._lock:
            capacity = int(self.config.get("memory.hot_capacity", 100))
            self._hot[item.key] = item
            self._hot.move_to_end(item.key)
            while len(self._hot) > capacity:
                self._hot.popitem(last=False)

    def get_hot(self, key: str) -> Optional[MemoryItem]:
        with self._lock:
            item = self._hot.get(key)
            if item is not None:
                item.access_count += 1
                item.accessed_at = now()
                self._hot.move_to_end(key)
            return item

    # ------------------------------------------------------------------ #
    # WARM / COLD
    # ------------------------------------------------------------------ #
    def put_warm(self, item: MemoryItem) -> None:
        with self._lock:
            path = self.root / "warm.json"
            data = read_json(path, {})
            if not isinstance(data, dict):
                data = {}
            payload = item.__dict__.copy()
            for field in ("created_at", "accessed_at"):
                payload[field] = getattr(item, field).isoformat()
            payload["layer"] = MemoryLayer.WARM.value
            data[item.key] = payload
            atomic_write_json(path, data)

    def load_warm(self) -> List[MemoryItem]:
        data = read_json(self.root / "warm.json", {})
        items: List[MemoryItem] = []
        if not isinstance(data, dict):
            return items
        for key, payload in data.items():
            try:
                clean = dict(payload)
                clean["key"] = key
                for field in ("created_at", "accessed_at"):
                    from datetime import datetime

                    clean[field] = datetime.fromisoformat(str(clean[field]))
                items.append(MemoryItem(**clean))
            except (TypeError, ValueError):
                continue  # skip one corrupt row, never poison the whole layer
        return items

    def promote(self, item: MemoryItem) -> bool:
        """WARM -> COLD promotion. Gate: importance >= cold_min_importance."""
        minimum = float(self.config.get("memory.cold_min_importance", 6))
        if item.importance < minimum:
            return False
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO cold(key, content, importance, created_at) VALUES(?,?,?,?)",
                (item.key, sanitize_text(item.content), item.importance, item.created_at.isoformat()),
            )
        return True

    def search_cold(self, query: str, limit: int = 5) -> List[Tuple[str, str, float]]:
        """FTS5 when available, LIKE fallback otherwise. Never throws on no match."""
        tokens = [t for t in tokenize(query) if t]
        if not tokens:
            return []
        try:
            with self._connect() as conn:
                try:
                    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS cold_fts USING fts5(key, content)")
                    rows = conn.execute(
                        "SELECT c.key, c.content FROM cold_fts f JOIN cold c ON c.key=f.key "
                        "WHERE cold_fts MATCH ? LIMIT ?",
                        (" OR ".join(tokens), limit),
                    ).fetchall()
                except sqlite3.OperationalError:
                    # FTS5 unavailable -> LIKE fallback
                    clauses = " OR ".join("content LIKE ?" for _ in tokens)
                    params = tuple(f"%{t}%" for t in tokens) + (limit,)
                    rows = conn.execute(
                        f"SELECT key, content FROM cold WHERE {clauses} LIMIT ?", params
                    ).fetchall()
        except sqlite3.Error as exc:
            raise MemoryError(f"cold search failed: {exc}") from exc
        query_tokens = set(tokenize(query))
        return [
            (key, content, jaccard(query_tokens, tokenize(content)))
            for key, content in rows
        ]

    # ------------------------------------------------------------------ #
    # DCP dream consolidation (REPLAY -> FILTER -> LINK -> COMPRESS -> SURFACE)
    # ------------------------------------------------------------------ #
    def dream_consolidate(self) -> Dict[str, object]:
        items = self.load_warm()
        replayed = len(items)

        # FILTER: score = importance(0-10) * (1 + emotion/5); <3 drop, >=7 keep
        kept: List[MemoryItem] = []
        discarded = 0
        for item in items:
            score = item.importance * (1.0 + item.emotion / 5.0)
            if score < 3.0:
                discarded += 1
            elif score >= 7.0:
                kept.append(item)
                self.promote(item)

        # LINK: build relation edges via token overlap (no body text in DREAM)
        with self._lock:
            self._dream.clear()
            for i, left in enumerate(kept):
                left_tokens = set(tokenize(left.content))
                for right in kept[i + 1 :]:
                    if jaccard(left_tokens, tokenize(right.content)) >= 0.3:
                        self._dream.setdefault(left.key, []).append(right.key)
                        self._dream.setdefault(right.key, []).append(left.key)
            atomic_write_json(self.root / "dream.json", self._dream)

        # COMPRESS: remove promoted items from WARM beyond TTL
        ttl_days = int(self.config.get("memory.warm_ttl_days", 7))
        cutoff = now() - timedelta(days=ttl_days)
        remaining = [
            item
            for item in items
            if item not in kept or item.accessed_at >= cutoff
        ]
        atomic_write_json(
            self.root / "warm.json",
            {item.key: item.__dict__ for item in remaining},
        )

        # SURFACE: next-session preload list
        surface = sorted(
            (item.key for item in kept),
            key=lambda key: len(self._dream.get(key, [])),
            reverse=True,
        )[:10]
        return {
            "replayed": replayed,
            "kept": len(kept),
            "discarded": discarded,
            "edges": sum(len(v) for v in self._dream.values()) // 2,
            "surface": surface,
        }

    # ------------------------------------------------------------------ #
    # 3-D decay (huxia-core): days / access count / success rate
    # ------------------------------------------------------------------ #
    def decay(self) -> Dict[str, Any]:
        days = int(self.config.get("memory.decay_days", 30))
        min_access = int(self.config.get("memory.decay_min_access", 2))
        min_success = float(self.config.get("memory.decay_min_success_rate", 0.5))
        cutoff = now() - timedelta(days=days)
        items = self.load_warm()
        decayed: List[MemoryItem] = []
        reasons: Dict[str, int] = {}
        for item in items:
            reason = ""
            if item.accessed_at < cutoff:
                reason = "long_unaccessed"
            elif item.access_count < min_access:
                reason = "low_frequency"
            elif item.success_rate < min_success:
                reason = "low_success_rate"
            if reason:
                item.decayed = True
                item.decay_reason = reason
                reasons[reason] = reasons.get(reason, 0) + 1
            decayed.append(item)
        atomic_write_json(
            self.root / "warm.json",
            {item.key: item.__dict__ for item in decayed},
        )
        return {"total": len(decayed), "by_reason": reasons}

    def update_success_rate(self, key: str, success: bool) -> None:
        with self._lock:
            item = self._hot.get(key)
            if item is None:
                return
            total = max(1, item.access_count)
            item.success_rate = (item.success_rate * (total - 1) + (1.0 if success else 0.0)) / total

    def stats(self) -> Dict[str, int]:
        with self._lock:
            with self._connect() as conn:
                cold = conn.execute("SELECT COUNT(*) FROM cold").fetchone()[0]
            return {
                "frozen": len(self._frozen),
                "hot": len(self._hot),
                "warm": len(self.load_warm()),
                "cold": cold,
                "dream_edges": sum(len(v) for v in self._dream.values()) // 2,
            }
