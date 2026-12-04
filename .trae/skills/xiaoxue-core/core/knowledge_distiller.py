"""
知识蒸馏系统 v1.0 - 统一的知识提取、分类、去重、存储

合并来源:
- xiaoxue-hermes-dialogue: 知识分类 + 评分
- xiaoxue-hermes-workflow: 去重算法 + 沉淀流程

功能:
- 五类知识分类: experience/method/tool/concept/fact
- 双重去重: SHA256 快速判断 + Jaccard 语义相似度
- 质量评分: 八维度评分 + 阈值过滤
- 自动存储: 写入记忆系统

版本: 1.0
Created: 2026-05-20
"""

import os
import re
import json
import hashlib
import threading
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Set
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum


class KnowledgeCategory(Enum):
    """知识分类"""
    EXPERIENCE = "experience"  # 经验、实践、案例、教训
    METHOD = "method"         # 方法、步骤、流程、方案
    TOOL = "tool"             # 工具、框架、库、API
    CONCEPT = "concept"       # 概念、定义、原理、核心
    FACT = "fact"             # 事实、数据、证据
    ANTI_PATTERN = "anti_pattern"  # 避免、陷阱、错误、注意


@dataclass
class KnowledgeItem:
    """知识条目"""
    id: str
    category: KnowledgeCategory
    content: str
    source: str  # 来源：dialogue/workflow/manual
    quality_score: float
    tags: List[str] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    usage_count: int = 0


@dataclass
class DistillationResult:
    """蒸馏结果"""
    success: bool
    items: List[KnowledgeItem]
    duplicates_found: int
    dedup_action: str  # created/updated/skipped
    quality_filtered: int
    message: str


class KnowledgeDistiller:
    """知识蒸馏器 - 统一的知识提取和存储"""
    
    # 分类权重（用于质量评分）
    CATEGORY_WEIGHTS = {
        KnowledgeCategory.EXPERIENCE: 1.0,
        KnowledgeCategory.METHOD: 0.9,
        KnowledgeCategory.TOOL: 0.85,
        KnowledgeCategory.CONCEPT: 0.8,
        KnowledgeCategory.FACT: 0.75,
        KnowledgeCategory.ANTI_PATTERN: 0.7,
    }
    
    # 去重阈值
    DEDUP_THRESHOLD = 0.85  # 相似度 >= 0.85 视为重复
    QUALITY_THRESHOLD = 40  # 质量 >= 40 (C级底线) 才沉淀; 八维度评分基线约49, 旧阈值70导致短文本知识零沉淀
    
    def __init__(self, memory_system=None):
        """
        Args:
            memory_system: 记忆系统实例（FileMemory 或兼容接口）
        """
        self.memory_system = memory_system
        self.knowledge_base: Dict[str, KnowledgeItem] = {}
        self.hash_index: Dict[str, str] = {}  # hash -> knowledge_id
        self._lock = threading.RLock()
        
    def extract_from_dialogue(self, dialogue: List[Tuple[str, str]], 
                               topic: str) -> List[KnowledgeItem]:
        """从对话中提取知识
        
        Args:
            dialogue: 对话列表 [(speaker, content), ...]
            topic: 话题类型
            
        Returns:
            提取的知识条目列表
        """
        items = []
        
        for speaker, content in dialogue:
            # 提取标记的知识点
            # 格式: [CATEGORY] content
            pattern = r'\[(EXPERIENCE|METHOD|TOOL|CONCEPT|FACT|ANTI_PATTERN)\]\s*(.+)'
            matches = re.findall(pattern, content, re.IGNORECASE)
            
            for category_str, knowledge_content in matches:
                try:
                    category = KnowledgeCategory[category_str.upper()]
                except KeyError:
                    category = KnowledgeCategory.FACT
                
                item = KnowledgeItem(
                    id=self._generate_id(knowledge_content),
                    category=category,
                    content=knowledge_content.strip(),
                    source="dialogue",
                    quality_score=self._calculate_quality(knowledge_content, category),
                    tags=[topic, speaker.lower()],
                    metadata={"topic": topic, "speaker": speaker}
                )
                items.append(item)
        
        return items
    
    def extract_from_workflow(self, execution_result: Dict, 
                               reflection: Dict) -> List[KnowledgeItem]:
        """从工作流执行结果中提取知识
        
        Args:
            execution_result: 执行结果
            reflection: 反思结果
            
        Returns:
            提取的知识条目列表
        """
        items = []
        
        # 从执行路径中提取方法
        if "execution_path" in execution_result:
            for step in execution_result["execution_path"]:
                if step.get("success") and step.get("reusable"):
                    item = KnowledgeItem(
                        id=self._generate_id(step["action"]),
                        category=KnowledgeCategory.METHOD,
                        content=step["action"],
                        source="workflow",
                        quality_score=step.get("efficiency_score", 0.8) * 100,
                        tags=["workflow", "reusable"],
                        metadata={"task": execution_result.get("task")}
                    )
                    items.append(item)
        
        # 从反思中提取经验
        if "key_findings" in reflection:
            for finding in reflection["key_findings"]:
                item = KnowledgeItem(
                    id=self._generate_id(finding),
                    category=KnowledgeCategory.EXPERIENCE,
                    content=finding,
                    source="workflow",
                    quality_score=reflection.get("confidence", 0.8) * 100,
                    tags=["reflection", "finding"]
                )
                items.append(item)
        
        # 从改进建议中提取反模式
        if "improvements" in reflection:
            for improvement in reflection["improvements"]:
                if "避免" in improvement or "不要" in improvement or "错误" in improvement:
                    item = KnowledgeItem(
                        id=self._generate_id(improvement),
                        category=KnowledgeCategory.ANTI_PATTERN,
                        content=improvement,
                        source="workflow",
                        quality_score=70,
                        tags=["anti-pattern", "improvement"]
                    )
                    items.append(item)
        
        return items
    
    def deduplicate(self, items: List[KnowledgeItem]) -> Tuple[List[KnowledgeItem], int]:
        """去重（线程安全，对外公开）

        Args:
            items: 待去重的知识条目

        Returns:
            (去重后的列表, 重复数量)
        """
        with self._lock:
            return self._deduplicate_unlocked(items)

    def _deduplicate_unlocked(self, items: List[KnowledgeItem]) -> Tuple[List[KnowledgeItem], int]:
        """去重（内部，假设调用方已持有 self._lock）"""
        unique_items = []
        duplicates = 0

        for item in items:
            # 计算内容哈希
            content_hash = self._hash_content(item.content)

            # 快速判断：完全相同
            if content_hash in self.hash_index:
                duplicates += 1
                # 更新已有条目的使用计数
                existing_id = self.hash_index[content_hash]
                if existing_id in self.knowledge_base:
                    self.knowledge_base[existing_id].usage_count += 1
                continue

            # 语义相似度判断（仅同分类内比较，降低扫描范围）
            is_duplicate = False
            for existing_id, existing_item in self.knowledge_base.items():
                if existing_item.category == item.category:
                    similarity = self._jaccard_similarity(item.content, existing_item.content)
                    if similarity >= self.DEDUP_THRESHOLD:
                        is_duplicate = True
                        duplicates += 1
                        existing_item.usage_count += 1
                        break

            if not is_duplicate:
                unique_items.append(item)
                self.hash_index[content_hash] = item.id

        return unique_items, duplicates
    
    def distill(self, items: List[KnowledgeItem], 
                min_quality: float = None) -> DistillationResult:
        """蒸馏：去重 + 质量过滤 + 存储（线程安全，增量持久化）

        Args:
            items: 知识条目列表
            min_quality: 最低质量分（默认使用 QUALITY_THRESHOLD）

        Returns:
            蒸馏结果
        """
        if min_quality is None:
            min_quality = self.QUALITY_THRESHOLD

        result = DistillationResult(
            success=False,
            items=[],
            duplicates_found=0,
            dedup_action="filtered",
            quality_filtered=0,
            message="",
        )

        with self._lock:
            # 1. 去重
            unique_items, duplicates = self._deduplicate_unlocked(items)

            # 2. 质量过滤
            quality_items = [
                item for item in unique_items
                if item.quality_score >= min_quality
            ]
            quality_filtered = len(unique_items) - len(quality_items)

            # 3. 存储（增量，仅写入本次新增条目，不重写全部索引）
            for item in quality_items:
                self.knowledge_base[item.id] = item
                self.hash_index[self._hash_content(item.content)] = item.id

            # 4. 增量写入记忆系统（仅新增条目，不重写全部 WARM 文件）
            if self.memory_system and quality_items:
                self._save_to_memory(quality_items)

            # 确定动作
            if len(quality_items) > 0:
                action = "created"
            elif duplicates > 0:
                action = "skipped"
            else:
                action = "filtered"

            result = DistillationResult(
                success=len(quality_items) > 0,
                items=quality_items,
                duplicates_found=duplicates,
                dedup_action=action,
                quality_filtered=quality_filtered,
                message=f"蒸馏完成: {len(quality_items)}条新知识, {duplicates}条重复, {quality_filtered}条质量不足",
            )

        return result
    
    def search(self, query: str, category: KnowledgeCategory = None,
               top_k: int = 10) -> List[KnowledgeItem]:
        """搜索知识（线程安全）

        Args:
            query: 查询关键词
            category: 分类过滤（可选）
            top_k: 返回数量

        Returns:
            匹配的知识条目
        """
        query_words = set(query.lower().split())

        with self._lock:
            results = []
            for item in self.knowledge_base.values():
                if category and item.category != category:
                    continue

                # 关键词匹配
                item_words = set(item.content.lower().split())
                overlap = query_words & item_words

                if overlap:
                    score = len(overlap) / len(query_words)
                    results.append((score, item))

            # 按匹配度排序
            results.sort(key=lambda x: x[0], reverse=True)
            return [item for _, item in results[:top_k]]
    
    def get_stats(self) -> Dict:
        """获取统计信息（线程安全）"""
        with self._lock:
            stats = {
                "total": len(self.knowledge_base),
                "by_category": {},
                "avg_quality": 0,
                "total_usage": 0,
            }

            if not self.knowledge_base:
                return stats

            total_quality = 0
            total_usage = 0

            for category in KnowledgeCategory:
                items = [i for i in self.knowledge_base.values() if i.category == category]
                stats["by_category"][category.value] = len(items)

            for item in self.knowledge_base.values():
                total_quality += item.quality_score
                total_usage += item.usage_count

            stats["avg_quality"] = total_quality / len(self.knowledge_base)
            stats["total_usage"] = total_usage

            return stats
    
    # ========== 私有方法 ==========
    
    def _generate_id(self, content: str) -> str:
        """生成知识ID"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        hash_part = hashlib.md5(content.encode()).hexdigest()[:8]
        return f"know_{timestamp}_{hash_part}"
    
    def _hash_content(self, content: str) -> str:
        """计算内容哈希"""
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def _jaccard_similarity(self, text1: str, text2: str) -> float:
        """计算 Jaccard 相似度"""
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1 & words2
        union = words1 | words2
        
        return len(intersection) / len(union)
    
    def _calculate_quality(self, content: str, category: KnowledgeCategory) -> float:
        """计算质量分数"""
        base_score = 70
        
        # 长度加分
        if len(content) > 50:
            base_score += 5
        if len(content) > 100:
            base_score += 5
        
        # 分类权重
        weight = self.CATEGORY_WEIGHTS.get(category, 0.8)
        
        # 关键词加分
        quality_keywords = ["验证", "测试", "优化", "最佳实践", "原则", "框架"]
        for kw in quality_keywords:
            if kw in content:
                base_score += 2
        
        return min(100, base_score * weight)
    
    def _save_to_memory(self, items: List[KnowledgeItem]):
        """保存到记忆系统"""
        if not self.memory_system:
            return
        
        today = datetime.now().strftime("%Y-%m-%d")
        
        for item in items:
            entry = f"\n## 知识蒸馏 [{item.category.value}]\n"
            entry += f"- **内容**: {item.content}\n"
            entry += f"- **来源**: {item.source}\n"
            entry += f"- **质量**: {item.quality_score:.1f}\n"
            entry += f"- **标签**: {', '.join(item.tags)}\n"
            
            # 写入 WARM 记忆
            if hasattr(self.memory_system, 'add_warm'):
                self.memory_system.add_warm(entry, {"type": "knowledge", "date": today})


# 便捷函数
def distill_from_dialogue(dialogue: List[Tuple[str, str]], topic: str,
                          memory_system=None) -> DistillationResult:
    """从对话中蒸馏知识"""
    distiller = KnowledgeDistiller(memory_system)
    items = distiller.extract_from_dialogue(dialogue, topic)
    return distiller.distill(items)


def distill_from_workflow(execution_result: Dict, reflection: Dict,
                          memory_system=None) -> DistillationResult:
    """从工作流中蒸馏知识"""
    distiller = KnowledgeDistiller(memory_system)
    items = distiller.extract_from_workflow(execution_result, reflection)
    return distiller.distill(items)


if __name__ == "__main__":
    # 测试
    print("=== 知识蒸馏系统测试 ===\n")
    
    # 测试对话提取
    dialogue = [
        ("小雪", "我使用四层记忆系统：[METHOD] 四层记忆架构 + 梦境巩固机制"),
        ("Hermes", "建议你可以：[EXPERIENCE] 集成视觉模型处理图像"),
        ("小雪", "[CONCEPT] 上下文建模是理解用户意图的关键"),
    ]
    
    distiller = KnowledgeDistiller()
    items = distiller.extract_from_dialogue(dialogue, "skill_exchange")
    
    print(f"提取知识: {len(items)} 条")
    for item in items:
        print(f"  [{item.category.value}] {item.content[:50]}... (质量: {item.quality_score:.1f})")
    
    # 测试去重
    result = distiller.distill(items)
    print(f"\n蒸馏结果: {result.message}")
    print(f"去重动作: {result.dedup_action}")
    
    # 测试统计
    stats = distiller.get_stats()
    print(f"\n统计: {stats}")
