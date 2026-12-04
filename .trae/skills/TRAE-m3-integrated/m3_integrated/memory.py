"""五层记忆系统（源自 m3-memory）"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


@dataclass
class MemoryEntry:
    layer: str  # HOT / WARM / COLD / DREAM / SOUL
    content: str
    importance: int = 5
    emotion: int = 0
    valence: str = "neutral"  # pos / neg / neutral
    tags: list[str] = field(default_factory=list)
    project: str = ""
    created: str = field(default_factory=lambda: datetime.now().isoformat())
    related: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        return self.importance * 0.7 + self.emotion * 0.3


class MemorySystem:
    def __init__(self, base: Path):
        self.base = Path(base)
        self.hot_dir = self.base / "hot"
        self.warm_dir = self.base / "warm"
        self.cold_dir = self.base / "cold"
        self.dream_dir = self.base / "dream"
        self.soul_dir = self.base / "soul"
        for d in [self.hot_dir, self.warm_dir, self.cold_dir, self.dream_dir, self.soul_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def store(self, entry: MemoryEntry) -> str:
        """写入指定层，返回文件路径"""
        layer_dir = getattr(self, f"{entry.layer.lower()}_dir")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe = "".join(c if c.isalnum() else "_" for c in entry.content[:30])
        fname = f"{ts}_{safe}.json"
        path = layer_dir / fname
        data = {
            "layer": entry.layer,
            "content": entry.content,
            "importance": entry.importance,
            "emotion": entry.emotion,
            "valence": entry.valence,
            "tags": entry.tags,
            "project": entry.project,
            "created": entry.created,
            "related": entry.related,
            "score": entry.score,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(path)

    def store_task_result(self, task: str, files: list[str], code_result: dict) -> int:
        """将任务结果写入 HOT/WARM"""
        count = 0
        entry = MemoryEntry(
            layer="HOT",
            content=task,
            importance=7,
            tags=["task", "coding"],
            project=code_result.get("project", ""),
            related=files,
        )
        self.store(entry)
        count += 1

        if code_result.get("important_decision"):
            warm_entry = MemoryEntry(
                layer="WARM",
                content=task,
                importance=8,
                tags=["decision", "coding"],
                related=files,
            )
            self.store(warm_entry)
            count += 1
        return count

    def recall(self, query: str, k: int = 5) -> list[dict]:
        """跨层检索，返回最相关的 k 条"""
        results = []
        for layer_dir in [self.hot_dir, self.warm_dir, self.cold_dir, self.dream_dir, self.soul_dir]:
            if not layer_dir.exists():
                continue
            for f in layer_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    if query.lower() in data.get("content", "").lower():
                        results.append(data)
                except Exception:
                    continue
        results.sort(key=lambda x: x.get("score", 0), reverse=True)
        return results[:k]

    def consolidate(self) -> None:
        """HOT→WARM，过期 WARM→COLD 或丢弃，容量裁剪"""
        print("[m3-integrated] 执行记忆巩固 (consolidate)...")
        if self.hot_dir.exists():
            for f in self.hot_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    if data.get("score", 0) >= 7:
                        entry = MemoryEntry(
                            layer="WARM",
                            content=data["content"],
                            importance=data.get("importance", 5),
                            emotion=data.get("emotion", 0),
                            valence=data.get("valence", "neutral"),
                            tags=data.get("tags", []),
                            project=data.get("project", ""),
                            related=data.get("related", []),
                        )
                        self.store(entry)
                        f.unlink()
                except Exception:
                    continue
        cutoff = datetime.now() - timedelta(days=7)
        if self.warm_dir.exists():
            for f in self.warm_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    created = datetime.fromisoformat(data.get("created", datetime.now().isoformat()))
                    if created < cutoff:
                        if data.get("score", 0) >= 7:
                            entry = MemoryEntry(
                                layer="COLD",
                                content=data["content"],
                                importance=data.get("importance", 5),
                                tags=data.get("tags", []),
                                project=data.get("project", ""),
                                related=data.get("related", []),
                            )
                            self.store(entry)
                        f.unlink()
                except Exception:
                    continue
        print("[m3-integrated] 记忆巩固完成")

    def dream(self) -> dict:
        """梦境巩固协议 DCP"""
        report = {
            "timestamp": datetime.now().isoformat(),
            "replay": [],
            "filter": [],
            "link": [],
            "compress": [],
            "surface": [],
        }

        if self.hot_dir.exists():
            for f in self.hot_dir.glob("*.json"):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    report["replay"].append(data.get("content", ""))
                except Exception:
                    continue

        report["filter"] = list(report["replay"])
        report["link"] = ["m3-evolution ↔ m3-memory：进化需要记忆支撑"]
        self.consolidate()
        report["compress"].append("WARM 过期条目已蒸馏到 COLD")
        report["surface"] = ["用户偏好：中文回复，简洁直接", "当前项目：m3-integrated"]

        dream_path = self.dream_dir / f"last-dream-{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        lines = [f"# 梦境巩固报告 · {datetime.now().strftime('%Y-%m-%d %H:%M')}"]
        for section, items in report.items():
            if items and section != "timestamp":
                lines.append(f"\n## {section.upper()}")
                for it in items:
                    lines.append(f"- {it}")
        dream_path.write_text("\n".join(lines), encoding="utf-8")
        report["dream_file"] = str(dream_path)
        print(f"[m3-integrated] 梦境巩固完成：{dream_path}")
        return report
