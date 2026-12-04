"""
记忆湖 - 四层记忆系统的核心存储

记忆层级：
- HOT: 当前会话上下文（即时响应）
- WARM: memory/YYYY-MM-DD.md（7天保留）
- COLD: MEMORY.md（永久归档）
- SOUL: SOUL.md（身份价值观）
"""

import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from pathlib import Path
import re


class MemoryLake:
    """记忆湖 - 四层记忆系统"""

    def __init__(self, base_path: str = None):
        # 统一使用工作区记忆路径
        if base_path is None:
            try:
                from . import get_base_path
                base_path = str(get_base_path())
            except Exception:
                pass
            if base_path is None:
                candidates = [
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                ]
                for candidate in candidates:
                    p = Path(candidate) / "memory"
                    if p.exists():
                        base_path = candidate
                        break
                if base_path is None:
                    base_path = os.getcwd()

        self.base_path = Path(base_path)
        self.hot_memory: List[Dict] = []  # 当前会话
        self.warm_path = self.base_path / "memory"
        self.cold_file = self.base_path / "MEMORY.md"
        self.soul_file = self.base_path / "SOUL.md"

        # 确保目录存在
        self.warm_path.mkdir(parents=True, exist_ok=True)

    # ========== HOT 层 ==========

    def add_hot(self, content: str, metadata: Dict = None) -> str:
        """添加热记忆（当前会话）"""
        memory_id = f"hot_{datetime.now().strftime('%H%M%S')}_{len(self.hot_memory)}"

        memory = {
            "id": memory_id,
            "content": content,
            "metadata": metadata or {},
            "timestamp": datetime.now().isoformat(),
        }

        self.hot_memory.append(memory)
        return memory_id

    def get_hot(self, query: str = None, limit: int = 10) -> List[Dict]:
        """获取热记忆"""
        if query is None:
            return self.hot_memory[-limit:]

        # 简单关键词匹配
        results = []
        for memory in reversed(self.hot_memory):
            if query.lower() in memory["content"].lower():
                results.append(memory)
                if len(results) >= limit:
                    break

        return results

    def clear_hot(self):
        """清空热记忆（会话结束时）"""
        self.hot_memory = []

    # ========== WARM 层 ==========

    def add_warm(self, content: str, date: str = None) -> str:
        """添加温记忆（每日笔记）

        Args:
            content: 记忆内容
            date: 日期字符串 YYYY-MM-DD，默认今天

        Returns:
            文件路径
        """
        date = date or datetime.now().strftime("%Y-%m-%d")
        warm_file = self.warm_path / f"{date}.md"

        # 追加内容
        timestamp = datetime.now().strftime("%H:%M")
        entry = f"\n### {timestamp}\n{content}\n"

        with open(warm_file, "a", encoding="utf-8") as f:
            f.write(entry)

        return str(warm_file)

    def get_warm(self, days: int = 7) -> Dict[str, List[str]]:
        """获取温记忆（最近N天）"""
        memories = {}

        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            warm_file = self.warm_path / f"{date}.md"

            if warm_file.exists():
                with open(warm_file, "r", encoding="utf-8") as f:
                    memories[date] = f.read()

        return memories

    def search_warm(self, query: str, days: int = 30) -> List[Dict]:
        """搜索温记忆"""
        results = []

        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            warm_file = self.warm_path / f"{date}.md"

            if warm_file.exists():
                with open(warm_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    if query.lower() in content.lower():
                        results.append(
                            {
                                "date": date,
                                "file": str(warm_file),
                                "matches": self._extract_matches(content, query),
                            }
                        )

        return results

    def _extract_matches(
        self, content: str, query: str, context_chars: int = 100
    ) -> List[str]:
        """提取匹配上下文"""
        matches = []
        lines = content.split("\n")

        for i, line in enumerate(lines):
            if query.lower() in line.lower():
                start = max(0, i - 2)
                end = min(len(lines), i + 3)
                matches.append("\n".join(lines[start:end]))

        return matches

    # ========== COLD 层 ==========

    def add_cold(self, content: str, section: str = None) -> bool:
        """添加冷记忆（长期记忆）

        Args:
            content: 记忆内容
            section: 章节名称（可选）

        Returns:
            是否成功
        """
        if not self.cold_file.exists():
            # 创建初始文件
            initial_content = "# MEMORY.md - 精心整理的长期记忆\n\n"
            with open(self.cold_file, "w", encoding="utf-8") as f:
                f.write(initial_content)

        with open(self.cold_file, "r", encoding="utf-8") as f:
            existing = f.read()

        # 检查是否已存在
        if content in existing:
            return False

        # 追加内容
        if section:
            new_content = f"\n## {section}\n{content}\n"
        else:
            new_content = f"\n{content}\n"

        with open(self.cold_file, "a", encoding="utf-8") as f:
            f.write(new_content)

        return True

    def get_cold(self) -> str:
        """获取冷记忆"""
        if self.cold_file.exists():
            with open(self.cold_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def search_cold(self, query: str) -> List[Dict]:
        """搜索冷记忆"""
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
                results.append(
                    {
                        "section": current_section,
                        "line_number": i + 1,
                        "context": "\n".join(lines[start:end]),
                    }
                )

        return results

    # ========== SOUL 层 ==========

    def get_soul(self) -> str:
        """获取灵魂记忆（身份）"""
        if self.soul_file.exists():
            with open(self.soul_file, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def update_soul(self, content: str) -> bool:
        """更新灵魂记忆"""
        with open(self.soul_file, "w", encoding="utf-8") as f:
            f.write(content)
        return True

    # ========== 记忆巩固 ==========

    def consolidate(self):
        """记忆巩固：将HOT层重要内容迁移到WARM层"""
        if not self.hot_memory:
            return

        # 提取重要记忆
        important_memories = [
            m for m in self.hot_memory if m.get("metadata", {}).get("important", False)
        ]

        if not important_memories:
            return

        # 写入WARM层
        date = datetime.now().strftime("%Y-%m-%d")
        warm_file = self.warm_path / f"{date}.md"

        entries = []
        for memory in important_memories:
            entries.append(f"- {memory['content']}")

        with open(warm_file, "a", encoding="utf-8") as f:
            f.write("\n## 会话总结\n")
            f.write("\n".join(entries))
            f.write("\n")

    def archive_to_cold(self, days: int = 7):
        """将过期WARM记忆归档到COLD层"""
        cutoff_date = datetime.now() - timedelta(days=days)

        for warm_file in self.warm_path.glob("*.md"):
            # 解析日期
            match = re.match(r"(\d{4}-\d{2}-\d{2})", warm_file.stem)
            if not match:
                continue

            file_date = datetime.strptime(match.group(1), "%Y-%m-%d")

            if file_date < cutoff_date:
                # 读取内容
                with open(warm_file, "r", encoding="utf-8") as f:
                    content = f.read()

                # 提取重要内容并归档
                # 这里可以添加更智能的提取逻辑
                self.add_cold(f"### {match.group(1)}\n{content}", section="历史记录")

                # 删除原文件（可选）
                # warm_file.unlink()

    # ========== 统计 ==========

    def get_stats(self) -> Dict:
        """获取记忆统计"""
        warm_files = list(self.warm_path.glob("*.md"))

        return {
            "hot_count": len(self.hot_memory),
            "warm_files": len(warm_files),
            "cold_exists": self.cold_file.exists(),
            "soul_exists": self.soul_file.exists(),
        }


# 便捷函数
def remember(content: str, level: str = "warm", metadata: Dict = None) -> str:
    """记住内容的便捷函数

    Args:
        content: 要记住的内容
        level: 记忆层级 (hot|warm|cold)
        metadata: 元数据

    Returns:
        记忆ID或路径
    """
    lake = MemoryLake()

    if level == "hot":
        return lake.add_hot(content, metadata)
    elif level == "warm":
        return lake.add_warm(content)
    elif level == "cold":
        return lake.add_cold(content)
    else:
        return lake.add_warm(content)


def recall(query: str, levels: List[str] = None) -> List[Dict]:
    """回忆内容的便捷函数

    Args:
        query: 查询关键词
        levels: 要搜索的层级列表

    Returns:
        匹配的记忆列表
    """
    levels = levels or ["hot", "warm", "cold"]
    lake = MemoryLake()
    results = []

    if "hot" in levels:
        results.extend([{"level": "hot", **m} for m in lake.get_hot(query)])

    if "warm" in levels:
        warm_results = lake.search_warm(query)
        results.extend([{"level": "warm", **r} for r in warm_results])

    if "cold" in levels:
        cold_results = lake.search_cold(query)
        results.extend([{"level": "cold", **r} for r in cold_results])

    return results


if __name__ == "__main__":
    # 测试
    lake = MemoryLake()

    # 添加热记忆
    lake.add_hot("用户喜欢简洁的回复", {"important": True})

    # 添加温记忆
    lake.add_warm("今天创建了小雪技能系统")

    # 获取统计
    print(f"统计: {lake.get_stats()}")

    # 搜索
    results = recall("小雪")
    print(f"搜索结果: {len(results)} 条")
