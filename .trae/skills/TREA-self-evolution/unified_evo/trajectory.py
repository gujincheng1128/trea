# -*- coding: utf-8 -*-
"""轨迹记录：JSONL 落盘、密钥脱敏、按大小轮转、Alpaca/SFT 导出。"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .config import Config
from .types import FlowReport, StoreError
from .utils import atomic_write, redact

_FILE_RE = re.compile(r"^trajectory-(\d{6})(?:-(\d+))?\.jsonl$")


class TrajectoryStore:
    def __init__(self, config: Config):
        self.config = config
        self.dir = config.home / "trajectories"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max(1, int(config.get("trajectory.max_file_mb", 16))) * 1024 * 1024
        self.keep_recent = int(config.get("trajectory.keep_recent", 2000))
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    def _current_file(self) -> Path:
        """选择当前写入文件；轮转序号越大越新，base 为最新档。"""
        stamp = datetime.now().strftime("%Y%m")
        base = self.dir / f"trajectory-{stamp}.jsonl"
        if not base.exists() or base.stat().st_size < self.max_bytes:
            return base
        index = 1
        while True:
            candidate = self.dir / f"trajectory-{stamp}-{index}.jsonl"
            if not candidate.exists() or candidate.stat().st_size < self.max_bytes:
                return candidate
            index += 1

    @staticmethod
    def _sort_key(path: Path) -> Tuple[str, int]:
        """按 (月份, 轮转序号) 排序：序号 0 最早，序号越大越新。"""
        match = _FILE_RE.match(path.name)
        if not match:
            return ("000000", -1)
        return (match.group(1), int(match.group(2) or 0))

    def record(self, report: FlowReport) -> Path:
        row = {
            "id": report.task_id,
            "ts": report.ts,
            "task": redact(report.task)[:500],
            "scene": report.observation.scene.value,
            "domain": report.observation.domain,
            "complexity": report.observation.complexity.value,
            "reused": report.reuse.matched,
            "reuse_source": report.reuse.source,
            "reuse_score": round(report.reuse.score, 4),
            "success": report.execution.success,
            "error": redact(report.execution.error or "")[:300],
            "steps": [redact(s)[:200] for s in report.execution.steps[:10]],
            "tool_calls": report.execution.tool_calls,
            "tools": report.execution.tools_used[:10],
            "output": redact(report.execution.output)[:2000],
            "score": round(report.reflection.score.total, 2),
            "grade": report.reflection.score.grade,
            "deposited": report.deposit.created + report.deposit.updated,
            "trigger_score": report.trigger.get("score", 0.0),
            "evolutions": [e.get("level") for e in report.evolutions],
            "simplified": report.simplified,
            "strengthened": report.strengthened,
            "duration_ms": round(report.total_ms, 2),
        }
        line = json.dumps(row, ensure_ascii=False) + "\n"
        with self._lock:
            path = self._current_file()
            try:
                with open(path, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(line)
            except OSError as exc:
                raise StoreError(f"写入轨迹失败 {path}: {exc}") from exc
        return path

    # ------------------------------------------------------------------
    def _iter_rows(self) -> Iterable[Dict[str, Any]]:
        # 按 (月份, 轮转序号) 倒序：序号越大越新，保证 recent() 返回最新轨迹
        files = sorted(self.dir.glob("trajectory-*.jsonl"), key=self._sort_key, reverse=True)
        for path in files:
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in reversed(lines):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict):
                    yield row

    def recent(self, limit: int = 20) -> List[Dict[str, Any]]:
        out = []
        for row in self._iter_rows():
            out.append(row)
            if len(out) >= max(1, limit):
                break
        return out

    def stats(self) -> Dict[str, Any]:
        total = success = 0
        score_sum = 0.0
        scenes: Dict[str, int] = {}
        last_ts = ""
        for row in self._iter_rows():
            total += 1
            success += 1 if row.get("success") else 0
            score_sum += float(row.get("score", 0) or 0)
            scene = str(row.get("scene", "general"))
            scenes[scene] = scenes.get(scene, 0) + 1
            last_ts = last_ts or str(row.get("ts", ""))
            if total >= self.keep_recent:
                break
        return {
            "records": total,
            "success_rate": round(success / total, 3) if total else 0.0,
            "avg_score": round(score_sum / total, 2) if total else 0.0,
            "scenes": scenes,
            "last_ts": last_ts,
            "dir": str(self.dir),
        }

    # ------------------------------------------------------------------
    def export_alpaca(self, path: Optional[str | Path] = None,
                      min_score: float = 70.0, limit: int = 2000) -> Path:
        target = Path(path).expanduser() if path else (self.dir / "export_alpaca.json")
        samples: List[Dict[str, str]] = []
        for row in self._iter_rows():
            if not row.get("success") or float(row.get("score", 0) or 0) < min_score:
                continue
            samples.append({
                "instruction": str(row.get("task", "")),
                "input": str(row.get("reuse_source", "") or ""),
                "output": str(row.get("output", "")),
            })
            if len(samples) >= limit:
                break
        atomic_write(target, json.dumps(samples, ensure_ascii=False, indent=2))
        return target

    def clear(self) -> int:
        removed = 0
        for path in self.dir.glob("trajectory-*.jsonl"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
        return removed
