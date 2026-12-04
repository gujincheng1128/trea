"""JSONL trajectory with redaction, rotation and Alpaca export."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .types import now
from .utils import atomic_write_json, sanitize_dict


class Trajectory:
    def __init__(self, workspace: Path, config: Config):
        self.config = config
        self.root = workspace / "trajectory"
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "trajectories.jsonl"
        self._lock = threading.RLock()

    def append(self, record: Dict[str, Any]) -> str:
        safe = sanitize_dict(record)
        trajectory_id = str(safe.get("id") or now().strftime("%Y%m%d%H%M%S%f"))
        safe["id"] = trajectory_id
        safe.setdefault("at", now().isoformat())
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(safe, ensure_ascii=False, default=str) + "\n")
            self._rotate_if_needed()
        return trajectory_id

    def _rotate_if_needed(self) -> None:
        maximum = int(self.config.get("retention.max_trajectory_lines", 10000))
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                lines = sum(1 for _ in handle)
        except OSError:
            return
        if lines <= maximum:
            return
        keep = maximum // 2
        with self.path.open("r", encoding="utf-8") as handle:
            all_lines = handle.readlines()
        archived = self.root / f"trajectories.archive.{now().strftime('%Y%m%d%H%M%S')}.jsonl"
        archived.write_text("".join(all_lines[: lines - keep]), encoding="utf-8")
        self.path.write_text("".join(all_lines[-keep:]), encoding="utf-8")

    def read_all(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        records: List[Dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # one corrupt line must not poison the trace
        return records

    def export_alpaca(self, target: Optional[Path] = None) -> Path:
        """Export Q/A pairs to Alpaca instruction format."""
        target = target or (self.root / "alpaca.json")
        examples: List[Dict[str, str]] = []
        for record in self.read_all():
            instruction = str(record.get("task", "")).strip()
            output = str(record.get("output", "")).strip()
            if not instruction or not output:
                continue
            examples.append(
                {
                    "instruction": instruction,
                    "input": str(record.get("context", "")),
                    "output": output,
                }
            )
        atomic_write_json(target, examples)
        return target

    def stats(self) -> Dict[str, Any]:
        records = self.read_all()
        return {
            "count": len(records),
            "with_output": sum(1 for r in records if r.get("output")),
            "states": {
                state: sum(1 for r in records if r.get("state") == state)
                for state in {str(r.get("state", "unknown")) for r in records}
            },
        }
