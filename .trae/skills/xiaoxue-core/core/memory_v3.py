"""
统一记忆系统 v3.0 - 融合四层文件记忆 + SQLite语义记忆 + 五层架构

记忆层级:
- L0 会话记忆: 当前会话上下文 (瞬时)
- L1 HOT: 当前会话上下文 (内存)
- L2 WARM: 每日笔记, 7天保留 (文件)
- L3 COLD: 长期记忆, MEMORY.md (文件)
- L4 SOUL: 身份价值观, SOUL.md (文件)
- L5 语义记忆: SQLite+FTS5 全文检索
- L6 技能库: 结构化工作流
- L7 元记忆: 进化日志

版本: 3.0
合并来源:
- xiaoxue-core MemoryLake (四层文件记忆)
- xiaoxue-self-evolution (SQLite+FTS5 语义记忆)
- xiaoxue-self-evolution hermes_profiles (五层架构概念)
"""

import os
import json
import re
import sqlite3
import math
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from contextlib import contextmanager
from collections import defaultdict


# ============================================================
# L0-L4: 文件级记忆 (来自 xiaoxue-core MemoryLake)
# ============================================================


class FileMemory:
    """文件级记忆系统 - HOT/WARM/COLD/SOUL 四层"""

    def __init__(self, base_path: str = None):
        if base_path is None:
            try:
                from . import get_base_path
                base_path = str(get_base_path())
            except Exception:
                pass
            if base_path is None:
                candidates = [
                    os.path.dirname(os.path.abspath(__file__)),
                ]
                for candidate in candidates:
                    p = Path(candidate) / "memory"
                    if p.exists():
                        base_path = candidate
                        break
            if base_path is None:
                base_path = os.getcwd()

        self.base_path = Path(base_path)
        self.warm_path = self.base_path / "memory"
        self.cold_file = self.base_path / "MEMORY.md"
        self.soul_file = self.base_path / "SOUL.md"
        self.warm_path.mkdir(parents=True, exist_ok=True)

    # ---------- L1 HOT ----------

    def add_hot(self, content: str, metadata: Dict = None) -> str:
        memory_id = f"hot_{datetime.now().strftime('%H%M%S')}_{len(self._hot_cache())}"
        memory = {
            "id": memory_id,
            "content": content,
            "metadata": metadata or {},
            "timestamp": datetime.now().isoformat(),
        }
        self._hot_cache().append(memory)
        return memory_id

    def get_hot(self, query: str = None, limit: int = 10) -> List[Dict]:
        cache = self._hot_cache()
        if query is None:
            return cache[-limit:]
        results = []
        for m in reversed(cache):
            if query.lower() in m["content"].lower():
                results.append(m)
                if len(results) >= limit:
                    break
        return results

    def clear_hot(self):
        self._hot_cache().clear()

    # ---------- L2 WARM ----------

    def add_warm(self, content: str, date: str = None) -> str:
        date = date or datetime.now().strftime("%Y-%m-%d")
        warm_file = self.warm_path / f"{date}.md"
        timestamp = datetime.now().strftime("%H:%M")
        entry = f"\n### {timestamp}\n{content}\n"
        with open(warm_file, "a", encoding="utf-8") as f:
            f.write(entry)
        return str(warm_file)

    def get_warm(self, days: int = 7) -> Dict[str, str]:
        memories = {}
        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            warm_file = self.warm_path / f"{date}.md"
            if warm_file.exists():
                with open(warm_file, "r", encoding="utf-8") as f:
                    memories[date] = f.read()
        return memories

    def search_warm(self, query: str, days: int = 30) -> List[Dict]:
        results = []
        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            warm_file = self.warm_path / f"{date}.md"
            if warm_file.exists():
                with open(warm_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    if query.lower() in content.lower():
                        matches = self._extract_matches(content, query)
                        results.append({"date": date, "file": str(warm_file), "matches": matches})
        return results

    # ---------- L3 COLD ----------

    def add_cold(self, content: str, section: str = None) -> bool:
        if not self.cold_file.exists():
            with open(self.cold_file, "w", encoding="utf-8") as f:
                f.write("# MEMORY.md - 长期记忆\n\n")
        with open(self.cold_file, "r", encoding="utf-8") as f:
            existing = f.read()
        if content.strip() in existing:
            return False
        new_content = f"\n## {section}\n{content}\n" if section else f"\n{content}\n"
        with open(self.cold_file, "a", encoding="utf-8") as f:
            f.write(new_content)
        return True

    def get_cold(self) -> str:
        if self.cold_file.exists():
            with open(self.cold_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def search_cold(self, query: str) -> List[Dict]:
        if not self.cold_file.exists():
            return []
        with open(self.cold_file, "r", encoding="utf-8") as f:
            content = f.read()
        results = []
        lines = content.split("\n")
        current_section = "Root"
        for i, line in enumerate(lines):
            if line.startswith("## "):
                current_section = line[3:].strip()
            if query.lower() in line.lower():
                start = max(0, i - 2)
                end = min(len(lines), i + 3)
                results.append({
                    "section": current_section,
                    "line_number": i + 1,
                    "context": "\n".join(lines[start:end]),
                })
        return results

    # ---------- L4 SOUL ----------

    def get_soul(self) -> str:
        if self.soul_file.exists():
            with open(self.soul_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def update_soul(self, content: str) -> bool:
        with open(self.soul_file, "w", encoding="utf-8") as f:
            f.write(content)
        return True

    # ---------- 记忆巩固 ----------

    def consolidate(self, hot_memories: List[Dict] = None):
        """将HOT层重要内容迁移到WARM层"""
        if hot_memories is None:
            hot_memories = self._hot_cache()
        important = [m for m in hot_memories if m.get("metadata", {}).get("important", False)]
        if not important:
            return
        date = datetime.now().strftime("%Y-%m-%d")
        warm_file = self.warm_path / f"{date}.md"
        with open(warm_file, "a", encoding="utf-8") as f:
            f.write("\n## 会话总结\n")
            for m in important:
                f.write(f"- {m['content']}\n")

    def archive_to_cold(self, days: int = 7):
        """将过期WARM记忆归档到COLD层"""
        cutoff = datetime.now() - timedelta(days=days)
        for warm_file in self.warm_path.glob("*.md"):
            match = re.match(r"(\d{4}-\d{2}-\d{2})", warm_file.stem)
            if not match:
                continue
            file_date = datetime.strptime(match.group(1), "%Y-%m-%d")
            if file_date < cutoff:
                with open(warm_file, "r", encoding="utf-8") as f:
                    content = f.read()
                self.add_cold(f"### {match.group(1)}\n{content}", section="历史记录")

    # ---------- 内部缓存 ----------

    def _hot_cache(self) -> List[Dict]:
        # 实例级缓存, 避免类变量被所有实例共享导致跨会话串扰
        if not hasattr(self, "_hot_cache_list"):
            self._hot_cache_list: List[Dict] = []
        return self._hot_cache_list


# ============================================================
# L5: SQLite 语义记忆 (来自 xiaoxue-self-evolution)
# ============================================================


@dataclass
class SemanticEntry:
    id: int
    content: str
    metadata: str  # JSON
    score: float
    category: str
    created_at: str


class SemanticMemory:
    """SQLite + FTS5 语义记忆层"""

    def __init__(self, db_path: str = None):
        if db_path is None:
            try:
                from . import get_base_path
                db_path = str(get_base_path() / "semantic_memory.db")
            except Exception:
                db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "semantic_memory.db")
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn_cache = None
        self._conn_lock = threading.Lock()
        self._init_db()

    @contextmanager
    def _conn(self):
        """获取 SQLite 连接（缓存长连接，减少高频读写时的连接建立开销）"""
        with self._conn_lock:
            if self._conn_cache is None:
                conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
                conn.row_factory = sqlite3.Row
                self._conn_cache = conn
            conn = self._conn_cache
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def close(self):
        """关闭缓存的数据库连接。"""
        with self._conn_lock:
            if self._conn_cache is not None:
                try:
                    self._conn_cache.close()
                except Exception:
                    pass
                self._conn_cache = None

    def _init_db(self):
        with self._conn() as conn:
            cursor = conn.cursor()
            # 主表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    metadata TEXT,
                    score REAL DEFAULT 1.0,
                    category TEXT DEFAULT 'general',
                    tags TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            # FTS5 虚拟表 (trigram 分词器: 支持中文子串检索, 默认 unicode61 不分词中文)
            # 注意: FTS5 外部内容表在同事务内 DROP 后立即 CREATE 会报 already exists,
            #       故 DROP 后先显式提交, 再 CREATE (IF NOT EXISTS 双保险), 兼容重复打开实例。
            cursor.execute("DROP TABLE IF EXISTS memories_fts")
            conn.commit()
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                USING fts5(content, content=memories, content_rowid=id, tokenize='trigram')
            """)
            # 触发器: 保持 FTS5 同步
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                    INSERT INTO memories_fts(rowid, content) VALUES (new.id, new.content);
                END
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, content) VALUES ('delete', old.id, old.content);
                END
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, content) VALUES ('delete', old.id, old.content);
                    INSERT INTO memories_fts(rowid, content) VALUES (new.id, new.content);
                END
            """)
            # 重建后, 将已有记忆重新灌入 FTS 索引 (trigram 支持中文)
            cursor.execute("INSERT INTO memories_fts(rowid, content) SELECT id, content FROM memories")
            conn.commit()

    def add(self, content: str, metadata: Dict = None, score: float = 1.0,
            category: str = "general", tags: List[str] = None) -> int:
        """添加语义记忆"""
        metadata_json = json.dumps(metadata or {}, ensure_ascii=False)
        tags_str = ",".join(tags or [])
        now = datetime.now().isoformat()
        with self._conn() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO memories (content, metadata, score, category, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (content, metadata_json, score, category, tags_str, now, now))
            return cursor.lastrowid

    def search(self, query: str, top_k: int = 10, category: str = None) -> List[Dict]:
        """FTS5 全文搜索 (trigram 支持中文; 短中文查询(<3字)回退 LIKE)"""
        def _build(rows):
            out = []
            for row in rows:
                try:
                    meta = json.loads(row["metadata"])
                except (json.JSONDecodeError, TypeError, KeyError):
                    meta = {}
                out.append({
                    "id": row["id"],
                    "content": row["content"],
                    "metadata": meta,
                    "score": row["score"],
                    "category": row["category"],
                    "tags": row["tags"].split(",") if row["tags"] else [],
                    "created_at": row["created_at"],
                    "relevance": row["relevance"],
                })
            return out
        with self._conn() as conn:
            cursor = conn.cursor()
            sql = """
                SELECT m.id, m.content, m.metadata, m.score, m.category, m.tags, m.created_at,
                       rank AS relevance
                FROM memories m
                JOIN memories_fts f ON m.id = f.rowid
                WHERE memories_fts MATCH ?
                ORDER BY rank
            """
            params = [query]
            if category:
                sql += " AND m.category = ?"
                params.append(category)
            sql += " LIMIT ?"
            params.append(top_k)
            rows = cursor.execute(sql, params).fetchall()
            if rows:
                return _build(rows)
            # 回退: trigram 对 <3 字中文查询无效, 用 LIKE 兜底
            like_sql = """
                SELECT id, content, metadata, score, category, tags, created_at, 0 AS relevance
                FROM memories WHERE content LIKE ?
            """
            lparams = [f"%{query}%"]
            if category:
                like_sql += " AND category = ?"
                lparams.append(category)
            like_sql += " LIMIT ?"
            lparams.append(top_k)
            rows = cursor.execute(like_sql, lparams).fetchall()
            return _build(rows)

    def get_by_id(self, entry_id: int) -> Optional[Dict]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id = ?", (entry_id,)).fetchone()
            if not row:
                return None
            try:
                meta = json.loads(row["metadata"])
            except (json.JSONDecodeError, TypeError, KeyError):
                meta = {}
            return {
                "id": row["id"],
                "content": row["content"],
                "metadata": meta,
                "score": row["score"],
                "category": row["category"],
                "tags": row["tags"].split(",") if row["tags"] else [],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }

    def update(self, entry_id: int, content: str = None, score: float = None,
               category: str = None, tags: List[str] = None,
               metadata: Dict = None) -> bool:
        with self._conn() as conn:
            fields = []
            params = []
            if content is not None:
                fields.append("content = ?")
                params.append(content)
            if score is not None:
                fields.append("score = ?")
                params.append(score)
            if category is not None:
                fields.append("category = ?")
                params.append(category)
            if tags is not None:
                fields.append("tags = ?")
                params.append(",".join(tags))
            if metadata is not None:
                fields.append("metadata = ?")
                params.append(json.dumps(metadata, ensure_ascii=False))
            fields.append("updated_at = ?")
            params.append(datetime.now().isoformat())
            params.append(entry_id)
            conn.execute(f"UPDATE memories SET {', '.join(fields)} WHERE id = ?", params)
            conn.commit()
            return True

    def delete(self, entry_id: int) -> bool:
        with self._conn() as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (entry_id,))
            conn.commit()
            return True

    def get_stats(self) -> Dict:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            by_category = conn.execute(
                "SELECT category, COUNT(*) FROM memories GROUP BY category"
            ).fetchall()
            return {
                "total": total,
                "by_category": {row[0]: row[1] for row in by_category},
            }


# ============================================================
# L6: 技能库 (来自 xiaoxue-self-evolution)
# ============================================================


class SkillLibrary:
    """结构化技能库"""

    def __init__(self, base_path: str = None):
        if base_path is None:
            try:
                from . import get_base_path
                base_path = str(get_base_path() / "skill_library")
            except Exception:
                base_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skill_library")
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def store(self, skill_data: Dict) -> str:
        """存储技能"""
        skill_id = skill_data.get("id", f"skill_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        skill_file = self.base_path / f"{skill_id}.json"
        skill_data["stored_at"] = datetime.now().isoformat()
        with open(skill_file, "w", encoding="utf-8") as f:
            json.dump(skill_data, f, ensure_ascii=False, indent=2)
        return skill_id

    def get(self, skill_id: str) -> Optional[Dict]:
        skill_file = self.base_path / f"{skill_id}.json"
        if skill_file.exists():
            with open(skill_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def list_all(self) -> List[Dict]:
        skills = []
        for f in self.base_path.glob("*.json"):
            with open(f, "r", encoding="utf-8") as fh:
                skills.append(json.load(fh))
        return skills

    def patch(self, skill_id: str, patch_data: Dict) -> bool:
        skill = self.get(skill_id)
        if not skill:
            return False
        skill.update(patch_data)
        skill["patched_at"] = datetime.now().isoformat()
        with open(self.base_path / f"{skill_id}.json", "w", encoding="utf-8") as f:
            json.dump(skill, f, ensure_ascii=False, indent=2)
        return True

    def delete(self, skill_id: str) -> bool:
        skill_file = self.base_path / f"{skill_id}.json"
        if skill_file.exists():
            skill_file.unlink()
            return True
        return False


# ============================================================
# L7: 元记忆 / 进化日志 (来自 xiaoxue-self-evolution)
# ============================================================


class MetaMemory:
    """元记忆 - 进化日志与系统状态"""

    def __init__(self, log_dir: str = None):
        if log_dir is None:
            try:
                from . import get_base_path
                log_dir = str(get_base_path() / "evolution_logs")
            except Exception:
                log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evolution_logs")
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def log_evolution(self, entry: Dict):
        """记录进化事件"""
        log_file = self.log_dir / f"{datetime.now().strftime('%Y-%m-%d')}.json"
        entry["logged_at"] = datetime.now().isoformat()
        logs = []
        if log_file.exists():
            with open(log_file, "r", encoding="utf-8") as f:
                logs = json.load(f)
        logs.append(entry)
        with open(log_file, "w", encoding="utf-8") as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)

    def get_evolution_log(self, date: str = None) -> List[Dict]:
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        log_file = self.log_dir / f"{date}.json"
        if log_file.exists():
            with open(log_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def get_stats(self) -> Dict:
        logs = []
        for f in self.log_dir.glob("*.json"):
            with open(f, "r", encoding="utf-8") as fh:
                logs.extend(json.load(fh))
        return {
            "total_events": len(logs),
            "types": dict(defaultdict(int, {l.get("type", "unknown"): 0 for l in logs})),
        }


# ============================================================
# 统一记忆系统入口
# ============================================================


class UnifiedMemory:
    """统一记忆系统 v3.0 - L0~L7 七层记忆"""

    def __init__(self, base_path: str = None):
        if base_path is None:
            # 延迟导入，避免与 core/__init__.py 循环依赖；优先使用统一配置路径
            from . import get_base_path
            base_path = get_base_path()
        # L0-L4: 文件级记忆
        self.file_memory = FileMemory(base_path)
        # L5: 语义记忆（base_path 是目录，需拼接数据库文件名）
        self.semantic_memory = SemanticMemory(str(Path(base_path) / "semantic_memory.db"))
        # L6: 技能库
        self.skill_library = SkillLibrary(str(Path(base_path) / "skill_library"))
        # L7: 元记忆
        self.meta_memory = MetaMemory(str(Path(base_path) / "evolution_logs"))

    # ---------- L1 HOT ----------

    def add_hot(self, content: str, metadata: Dict = None) -> str:
        return self.file_memory.add_hot(content, metadata)

    def get_hot(self, query: str = None, limit: int = 10) -> List[Dict]:
        return self.file_memory.get_hot(query, limit)

    # ---------- L2 WARM ----------

    def add_warm(self, content: str, date: str = None) -> str:
        return self.file_memory.add_warm(content, date)

    def get_warm(self, days: int = 7) -> Dict[str, str]:
        return self.file_memory.get_warm(days)

    def search_warm(self, query: str, days: int = 30) -> List[Dict]:
        return self.file_memory.search_warm(query, days)

    # ---------- L3 COLD ----------

    def add_cold(self, content: str, section: str = None) -> bool:
        return self.file_memory.add_cold(content, section)

    def get_cold(self) -> str:
        return self.file_memory.get_cold()

    def search_cold(self, query: str) -> List[Dict]:
        return self.file_memory.search_cold(query)

    # ---------- L4 SOUL ----------

    def get_soul(self) -> str:
        return self.file_memory.get_soul()

    def update_soul(self, content: str) -> bool:
        return self.file_memory.update_soul(content)

    # ---------- L5 语义记忆 ----------

    def add_semantic(self, content: str, metadata: Dict = None, score: float = 1.0,
                     category: str = "general", tags: List[str] = None) -> int:
        return self.semantic_memory.add(content, metadata, score, category, tags)

    def search_semantic(self, query: str, top_k: int = 10, category: str = None) -> List[Dict]:
        return self.semantic_memory.search(query, top_k, category)

    # ---------- L6 技能库 ----------

    def store_skill(self, skill_data: Dict) -> str:
        return self.skill_library.store(skill_data)

    def get_skill(self, skill_id: str) -> Optional[Dict]:
        return self.skill_library.get(skill_id)

    # ---------- L7 元记忆 ----------

    def log_evolution(self, entry: Dict):
        self.meta_memory.log_evolution(entry)

    def get_evolution_log(self, date: str = None) -> List[Dict]:
        return self.meta_memory.get_evolution_log(date)

    # ---------- 记忆巩固 ----------

    def consolidate(self):
        """记忆巩固: HOT→WARM, 过期 WARM→COLD"""
        hot = self.file_memory._hot_cache()
        if hot:
            self.file_memory.consolidate(hot)
            self.file_memory.clear_hot()
        self.file_memory.archive_to_cold(days=7)

    # ---------- 统计 ----------

    def get_stats(self) -> Dict:
        warm_files = list(self.file_memory.warm_path.glob("*.md"))
        return {
            "hot_count": len(self.file_memory._hot_cache()),
            "warm_files": len(warm_files),
            "cold_exists": self.file_memory.cold_file.exists(),
            "soul_exists": self.file_memory.soul_file.exists(),
            "semantic_count": self.semantic_memory.get_stats()["total"],
            "semantic_by_category": self.semantic_memory.get_stats()["by_category"],
            "skills_count": len(self.skill_library.list_all()),
            "evolution_logs": self.meta_memory.get_stats()["total_events"],
        }


# ============================================================
# 便捷函数
# ============================================================

_memory_instance: Optional[UnifiedMemory] = None

def get_memory(base_path: str = None) -> UnifiedMemory:
    global _memory_instance
    if _memory_instance is None:
        _memory_instance = UnifiedMemory(base_path)
    return _memory_instance

def remember(content: str, level: str = "warm", **kwargs) -> Any:
    """记住内容的便捷函数"""
    mem = get_memory()
    if level == "hot":
        return mem.add_hot(content, kwargs.get("metadata"))
    elif level == "warm":
        return mem.add_warm(content)
    elif level == "cold":
        return mem.add_cold(content, kwargs.get("section"))
    elif level == "semantic":
        return mem.add_semantic(content, kwargs.get("metadata"), kwargs.get("score", 1.0),
                                kwargs.get("category", "general"), kwargs.get("tags"))
    return mem.add_warm(content)

def recall(query: str, levels: List[str] = None) -> List[Dict]:
    """回忆内容的便捷函数"""
    mem = get_memory()
    levels = levels or ["hot", "warm", "cold", "semantic"]
    results = []
    if "hot" in levels:
        results.extend([{"level": "hot", **m} for m in mem.get_hot(query)])
    if "warm" in levels:
        warm_results = mem.search_warm(query)
        results.extend([{"level": "warm", **r} for r in warm_results])
    if "cold" in levels:
        cold_results = mem.search_cold(query)
        results.extend([{"level": "cold", **r} for r in cold_results])
    if "semantic" in levels:
        semantic_results = mem.search_semantic(query)
        results.extend([{"level": "semantic", **r} for r in semantic_results])
    return results


if __name__ == "__main__":
    mem = UnifiedMemory()

    # 测试各层记忆
    mem.add_hot("用户喜欢简洁回复", {"important": True})
    mem.add_warm("今天测试了统一记忆系统")
    mem.add_cold("用户偏好: 简洁风格, 中文优先", section="用户偏好")
    mem.add_semantic("如何优化 Python 代码性能", {"topic": "performance"}, category="coding")

    print(f"统计: {mem.get_stats()}")
    print(f"搜索语义记忆: {mem.search_semantic('Python', top_k=3)}")
