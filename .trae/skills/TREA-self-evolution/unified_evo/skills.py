# -*- coding: utf-8 -*-
"""技能库：Hermes/agentskills 兼容的 SKILL.md、Tier0 索引、patch 优先迭代。

安全约束：
- 技能名只允许小写字母数字与连字符/下划线，杜绝路径穿越；
- 删除是移动到 .trash 而非物理删除（数据不丢失）；
- 所有写入都是原子替换，索引损坏时可从磁盘重建。
"""
from __future__ import annotations

import json
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .types import SkillError, SkillSpec
from .utils import atomic_write, jaccard, now_iso, sha_text, tokenize, truncate

_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")


class SkillManager:
    def __init__(self, config: Config):
        self.config = config
        self.root = config.home / "skills"
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        self.max_auto = int(config.get("skills.max_auto_skills", 200))
        self.min_desc = int(config.get("skills.min_description_chars", 10))
        self._index: Dict[str, Any] = {"version": 1, "skills": {}, "updated": now_iso()}
        self._lock = threading.RLock()
        self._load_index()

    # ------------------------------------------------------------------
    # 索引
    # ------------------------------------------------------------------
    def _load_index(self) -> None:
        if not self.index_path.exists():
            self._rebuild_index()
            return
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("skills"), dict):
                self._index = data
                return
        except (OSError, json.JSONDecodeError):
            pass
        self._rebuild_index()

    def _rebuild_index(self) -> None:
        skills: Dict[str, Any] = {}
        for child in sorted(self.root.iterdir()) if self.root.exists() else []:
            if not child.is_dir() or child.name.startswith("."):
                continue
            md = child / "SKILL.md"
            if not md.exists():
                continue
            name, desc = self._parse_frontmatter(md)
            skills[name or child.name] = {
                "name": name or child.name, "description": desc,
                "domain": "general", "version": "1.0.0", "tags": [],
                "uses": 0, "success": 0, "failure": 0, "score": 0.0,
                "path": str(md), "updated": now_iso(), "auto": False,
            }
        self._index = {"version": 1, "skills": skills, "updated": now_iso()}
        self._save_index()

    def _save_index(self) -> None:
        self._index["updated"] = now_iso()
        atomic_write(self.index_path, json.dumps(self._index, ensure_ascii=False, indent=2))

    @staticmethod
    def _parse_frontmatter(path: Path) -> tuple[str, str]:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return "", ""
        name = desc = ""
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped == "---":
                continue
            if stripped.startswith("name:") and not name:
                name = stripped.split(":", 1)[1].strip().strip('"')
            elif stripped.startswith("description:") and not desc:
                desc = stripped.split(":", 1)[1].strip().strip('"')
            elif stripped.startswith("#"):
                break
        return name, desc

    # ------------------------------------------------------------------
    # 创建 / 校验
    # ------------------------------------------------------------------
    @staticmethod
    def validate(spec: SkillSpec, min_desc: int = 10) -> None:
        if not _NAME_RE.match(spec.name or ""):
            raise SkillError("技能名必须以小写字母开头，仅含小写字母/数字/-/_，长度 2-64")
        if len((spec.description or "").strip()) < min_desc:
            raise SkillError(f"技能描述至少 {min_desc} 个字符")
        for step in spec.steps:
            if "\x00" in step:
                raise SkillError("步骤包含非法空字符")
        if any(sep in spec.name for sep in ("/", "\\", "..")):
            raise SkillError("技能名不允许路径分隔符")

    def create(self, spec: SkillSpec, auto: bool = False) -> Dict[str, Any]:
        self.validate(spec, self.min_desc)
        with self._lock:
            if spec.name in self._index["skills"]:
                raise SkillError(f"技能已存在: {spec.name}（请使用 patch）")
            if auto and len(self._index["skills"]) >= self.max_auto:
                raise SkillError(f"自动技能数量达到上限 {self.max_auto}")
            folder = self.root / spec.name
            try:
                folder.mkdir(parents=True, exist_ok=False)
            except FileExistsError as exc:
                raise SkillError(f"目录已存在: {folder}") from exc
            content = self._render(spec, auto)
            atomic_write(folder / "SKILL.md", content)
            entry = {
                "name": spec.name, "description": spec.description, "domain": spec.domain,
                "version": spec.version, "tags": spec.tags, "uses": 0, "success": 0,
                "failure": 0, "score": 0.0, "path": str(folder / "SKILL.md"),
                "updated": now_iso(), "auto": auto,
            }
            self._index["skills"][spec.name] = entry
            self._save_index()
            return entry

    def _render(self, spec: SkillSpec, auto: bool) -> str:
        ts = now_iso()
        tags = ", ".join(json.dumps(t, ensure_ascii=False) for t in spec.tags)
        steps = "\n".join(f"{i + 1}. {s.strip()}" for i, s in enumerate(spec.steps)) or "1. 待补充"
        pitfalls = "\n".join(f"- {p.strip()}" for p in spec.pitfalls) or "- 暂无记录"
        verify = "\n".join(f"- {v.strip()}" for v in spec.verification) or "- 执行后人工复核输出"
        return (
            "---\n"
            f"name: {json.dumps(spec.name, ensure_ascii=False)}\n"
            f"description: {json.dumps(spec.description, ensure_ascii=False)}\n"
            f"version: {json.dumps(spec.version)}\n"
            "platforms: [linux, macos, windows]\n"
            f"tags: [{tags}]\n"
            "metadata:\n"
            "  generator: \"TREA-self-evolution\"\n"
            f"  domain: {json.dumps(spec.domain, ensure_ascii=False)}\n"
            f"  created: \"{ts}\"\n"
            f"  auto_generated: {'true' if auto else 'false'}\n"
            "---\n\n"
            f"# {spec.name}\n\n"
            f"{spec.description}\n\n"
            "## 触发条件\n\n"
            f"- 场景: {spec.domain}\n"
            f"- 关键词: {', '.join(spec.tags[:8]) or '无'}\n\n"
            "## 执行步骤\n\n"
            f"{steps}\n\n"
            "## 已知坑点\n\n"
            f"{pitfalls}\n\n"
            "## 验证方法\n\n"
            f"{verify}\n\n"
            "## 进化记录\n\n"
            f"- {ts} 创建（自动: {auto}）\n"
        )

    # ------------------------------------------------------------------
    # 读取 / 检索
    # ------------------------------------------------------------------
    def exists(self, name: str) -> bool:
        return name in self._index["skills"]

    def get(self, name: str) -> Dict[str, Any]:
        entry = self._index["skills"].get(name)
        if not entry:
            raise SkillError(f"技能不存在: {name}")
        return entry

    def read(self, name: str) -> str:
        entry = self.get(name)
        try:
            return Path(entry["path"]).read_text(encoding="utf-8")
        except OSError as exc:
            raise SkillError(f"读取技能失败 {name}: {exc}") from exc

    def list(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        items = list(self._index["skills"].values())
        if domain:
            items = [i for i in items if i.get("domain") == domain]
        return sorted(items, key=lambda i: (i.get("score", 0), i.get("uses", 0)), reverse=True)

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        q_tokens = tokenize(query)
        scored = []
        for entry in self._index["skills"].values():
            tokens = tokenize(f"{entry['name']} {entry['description']} {' '.join(entry.get('tags', []))}")
            overlap = jaccard(q_tokens, tokens)
            keyword_hit = sum(1 for t in q_tokens if t in tokens)
            score = 0.6 * overlap + 0.4 * min(1.0, keyword_hit / max(1, len(q_tokens)))
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda pair: (pair[0], pair[1].get("score", 0)), reverse=True)
        return [{**entry, "match": round(score, 4)} for score, entry in scored[:top_k]]

    def tier0(self, limit: int = 50) -> List[Dict[str, str]]:
        return [{"name": e["name"], "description": truncate(e["description"], 120)}
                for e in self.list()[:limit]]

    def is_similar(self, description: str, threshold: float = 0.8) -> Optional[str]:
        tokens = tokenize(description)
        for entry in self._index["skills"].values():
            if jaccard(tokens, tokenize(entry["description"])) >= threshold:
                return entry["name"]
        return None

    # ------------------------------------------------------------------
    # 迭代
    # ------------------------------------------------------------------
    def patch(self, name: str, old: str, new: str, reason: str = "") -> Dict[str, Any]:
        if not old:
            raise SkillError("patch 的 old 内容不能为空")
        with self._lock:
            entry = self.get(name)
            path = Path(entry["path"])
            text = self.read(name)
            occurrences = text.count(old)
            if occurrences == 0:
                raise SkillError(f"patch 失败：未在 {name} 中找到目标内容")
            if occurrences > 1:
                raise SkillError(f"patch 失败：目标内容出现 {occurrences} 次，请提供更长上下文")
            patched = text.replace(old, new, 1)
            atomic_write(path, patched)
            self._log_patch(name, old, new, reason)
            version = self._bump_version(str(entry.get("version", "1.0.0")))
            entry["version"] = version
            entry["updated"] = now_iso()
            self._save_index()
            return {"name": name, "version": version, "reason": reason}

    @staticmethod
    def _bump_version(version: str) -> str:
        parts = (version or "1.0.0").split(".")
        while len(parts) < 3:
            parts.append("0")
        try:
            parts[2] = str(int(parts[2]) + 1)
        except ValueError:
            parts[2] = "1"
        return ".".join(parts[:3])

    def _log_patch(self, name: str, old: str, new: str, reason: str) -> None:
        log_dir = self.root / ".patches"
        log_dir.mkdir(parents=True, exist_ok=True)
        record = {"ts": now_iso(), "name": name, "old": truncate(old, 300),
                  "new": truncate(new, 300), "reason": reason}
        with open(log_dir / f"{name}.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def record_use(self, name: str, success: bool, score: Optional[float] = None) -> None:
        with self._lock:
            entry = self.get(name)
            entry["uses"] = int(entry.get("uses", 0)) + 1
            entry["success" if success else "failure"] = int(entry.get("success" if success else "failure", 0)) + 1
            if score is not None:
                previous = float(entry.get("score", 0.0))
                entry["score"] = round((previous * (entry["uses"] - 1) + score) / entry["uses"], 2)
            entry["updated"] = now_iso()
            self._save_index()

    def delete(self, name: str) -> str:
        with self._lock:
            entry = self.get(name)
            folder = Path(entry["path"]).parent
            trash = self.root / ".trash"
            trash.mkdir(parents=True, exist_ok=True)
            dest = trash / f"{datetime.now().strftime('%Y%m%d%H%M%S')}-{name}"
            try:
                shutil.move(str(folder), str(dest))
            except OSError as exc:
                raise SkillError(f"删除技能失败 {name}: {exc}") from exc
            self._index["skills"].pop(name, None)
            self._save_index()
            return str(dest)

    # ------------------------------------------------------------------
    # 自动生成
    # ------------------------------------------------------------------
    def from_execution(self, task: str, domain: str, steps: List[str],
                       pitfalls: List[str], suggestions: List[str],
                       tags: Optional[List[str]] = None) -> SkillSpec:
        slug = "auto-" + sha_text(task)[:10]
        desc = truncate(f"基于成功任务自动沉淀：{task}", 180)
        return SkillSpec(
            name=slug, description=desc, steps=steps or ["复用本次执行路径"],
            pitfalls=pitfalls or ["自动生成，首次使用请人工复核"],
            verification=suggestions or ["对比本次成功输出，确认结果一致"],
            tags=(tags or tokenize(task)[:6]), domain=domain,
        )

    def stats(self) -> Dict[str, Any]:
        entries = list(self._index["skills"].values())
        return {
            "count": len(entries),
            "auto": sum(1 for e in entries if e.get("auto")),
            "domains": {d: sum(1 for e in entries if e.get("domain") == d)
                        for d in {e.get("domain") for e in entries}},
            "total_uses": sum(int(e.get("uses", 0)) for e in entries),
            "root": str(self.root),
        }
