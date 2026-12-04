# -*- coding: utf-8 -*-
"""知识蒸馏：规则抽取 → 分类 → 质量门禁 → 双重去重（哈希 + Jaccard）→ 落库。"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, Iterable, List, Optional

from .config import Config
from .memory import MemoryManager
from .types import Deposit, KnowledgeCategory, KnowledgeItem, MemoryLevel
from .utils import clamp, jaccard, sha_text, tokenize, truncate

Extractor = Callable[[str, str], List[Dict[str, Any]]]

_RULES = [
    (KnowledgeCategory.ANTI_PATTERN, ("坑", "避免", "不要", "错误", "失败", "踩坑", "反模式", "bug")),
    (KnowledgeCategory.METHOD, ("步骤", "方法", "流程", "如何", "先", "然后", "最后", "实现", "方案")),
    (KnowledgeCategory.TOOL, ("命令", "工具", "安装", "pip", "npm", "docker", "git", "api")),
    (KnowledgeCategory.CONCEPT, ("原理", "本质", "概念", "定义", "机制", "模型")),
    (KnowledgeCategory.FACT, ("版本", "数据", "指标", "阈值", "结论", "实测")),
]
_SPLIT = re.compile(r"[\r\n]+|(?<=[。！？!?；;])")


class Distiller:
    def __init__(self, config: Config, memory: Optional[MemoryManager] = None,
                 extractor: Optional[Extractor] = None):
        self.config = config
        self.memory = memory
        self.extractor = extractor
        self.quality_threshold = float(config.get("workflow.quality_threshold", 70))
        self.dedup_threshold = float(config.get("memory.dedup_threshold", 0.92))
        self.max_items = 12
        self.min_chars = 8

    # ------------------------------------------------------------------
    def classify(self, text: str) -> KnowledgeCategory:
        lowered = text.lower()
        best, best_hits = KnowledgeCategory.EXPERIENCE, 0
        for category, keywords in _RULES:
            hits = sum(1 for kw in keywords if kw in lowered)
            if hits > best_hits:
                best, best_hits = category, hits
        return best

    def extract(self, text: str, task: str = "") -> List[KnowledgeItem]:
        if self.extractor is not None:
            try:
                raw_items = self.extractor(text, task) or []
                items = self._coerce(raw_items)
                if items:
                    return items
            except Exception:
                pass  # 抽取器失败时退回规则抽取
        items: List[KnowledgeItem] = []
        seen = set()
        for raw in _SPLIT.split(text or ""):
            line = raw.strip(" \t-*•#>")
            if len(line) < self.min_chars:
                continue
            line = truncate(line, 500)
            digest = sha_text(line)
            if digest in seen:
                continue
            seen.add(digest)
            category = self.classify(line)
            importance = self._importance(line, category)
            items.append(KnowledgeItem(text=line, category=category,
                                       importance=importance, tags=tokenize(line)[:6],
                                       key=digest[:16]))
            if len(items) >= self.max_items:
                break
        return items

    def _coerce(self, raw_items: Iterable[Any]) -> List[KnowledgeItem]:
        out: List[KnowledgeItem] = []
        for raw in raw_items:
            if isinstance(raw, KnowledgeItem):
                out.append(raw)
                continue
            if not isinstance(raw, dict):
                continue
            text = str(raw.get("text", "")).strip()
            if len(text) < self.min_chars:
                continue
            try:
                category = KnowledgeCategory(raw.get("category", "experience"))
            except ValueError:
                category = self.classify(text)
            out.append(KnowledgeItem(
                text=truncate(text, 500), category=category,
                importance=clamp(float(raw.get("importance", 0.5)), 0, 1),
                quality=clamp(float(raw.get("quality", 0.0))),
                tags=[str(t) for t in raw.get("tags", [])][:8],
                key=sha_text(text)[:16],
            ))
        return out[: self.max_items]

    @staticmethod
    def _importance(text: str, category: KnowledgeCategory) -> float:
        base = {
            KnowledgeCategory.ANTI_PATTERN: 0.75,
            KnowledgeCategory.METHOD: 0.65,
            KnowledgeCategory.TOOL: 0.55,
            KnowledgeCategory.CONCEPT: 0.55,
            KnowledgeCategory.FACT: 0.5,
            KnowledgeCategory.EXPERIENCE: 0.45,
        }[category]
        length_bonus = min(0.2, len(text) / 2500)
        return round(min(0.98, base + length_bonus), 3)

    def _quality(self, item: KnowledgeItem, base_quality: float) -> float:
        score = 45.0 + len(item.text) * 0.1 + item.importance * 30
        if item.category in (KnowledgeCategory.ANTI_PATTERN, KnowledgeCategory.METHOD):
            score += 6
        return round(max(base_quality * 0.6, clamp(score)), 1)

    # ------------------------------------------------------------------
    def distill(self, text: str, task: str = "", quality: float = 0.0,
                category: Optional[str] = None) -> Deposit:
        items = self.extract(text, task)
        if not items:
            return Deposit(success=False, message="未抽取到有效知识条目")

        kept: List[KnowledgeItem] = []
        skipped = 0
        for item in items:
            item.quality = self._quality(item, quality)
            if item.quality < self.quality_threshold * 0.6:
                skipped += 1
                continue
            duplicate = any(
                item.key == prev.key or jaccard(item.tags, prev.tags) >= self.dedup_threshold
                for prev in kept
            )
            if duplicate:
                skipped += 1
                continue
            kept.append(item)

        created = updated = 0
        stored: List[Dict[str, Any]] = []
        if self.memory is not None:
            # 一次性 batch_add：单事务写入，跳过逐条 dedup_scan（kept 已在本函数内去重）
            batch_items = [
                {"text": item.text, "category": item.category.value,
                 "importance": item.importance, "quality": item.quality,
                 "tags": item.tags}
                for item in kept
            ]
            result = self.memory.batch_add(batch_items)
            created = result.get("created", 0)
            updated = result.get("updated", 0)
            for item in kept:
                stored.append({**item.__dict__, "category": item.category.value,
                               "action": "created"})  # batch_add 不返回单条 action
        else:
            created = len(kept)
            stored = [{**i.__dict__, "category": i.category.value, "action": "created"} for i in kept]

        return Deposit(
            success=bool(kept), created=created, updated=updated, skipped=skipped,
            items=stored,
            message=f"抽取 {len(items)} 条，保留 {len(kept)} 条（新建 {created}，更新 {updated}，跳过 {skipped}）",
        )

    def from_execution(self, task: str, output: str, steps: List[str],
                       suggestions: List[str], success: bool) -> Deposit:
        """只沉淀“可复用路径”，不把整段输出倒进记忆库，避免污染与膨胀。"""
        path = " → ".join(truncate(s, 60) for s in steps[:5])
        if success:
            lines = [f"任务「{truncate(task, 80)}」成功路径: {path or '未记录步骤'}"]
            if suggestions:
                lines.append(f"该任务的改进建议: {'；'.join(truncate(s, 60) for s in suggestions[:3])}")
        else:
            lines = [f"任务「{truncate(task, 80)}」失败经验: 步骤 {path or '未知'}"
                     " 未能完成，需在执行前校验前置条件"]
        return self.distill("\n".join(lines), task, quality=70.0 if success else 50.0)
