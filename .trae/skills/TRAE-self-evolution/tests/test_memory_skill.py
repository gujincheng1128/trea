# -*- coding: utf-8 -*-
"""记忆分层、知识蒸馏、技能库测试（含边界与异常）。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from unified_evo.memory import FrozenMemory, HotMemory
from unified_evo.skills import SkillManager
from unified_evo.types import (KnowledgeCategory, MemoryLevel, SkillError,
                               SkillSpec)
from unified_evo.utils import now_iso


# --------------------------------------------------------------------------
# 记忆
# --------------------------------------------------------------------------
def test_frozen_memory_trim_keeps_header(tmp_path):
    frozen = FrozenMemory(tmp_path / "MEMORY.md", 200)
    frozen.write("# MEMORY\n" + "内容" * 400)
    text = frozen.read()
    assert len(text) <= 200
    assert text.startswith("# MEMORY")
    assert "已裁剪" in text
    assert frozen.stats()["usage"] <= 1.0


def test_frozen_memory_append_and_lines(tmp_path):
    frozen = FrozenMemory(tmp_path / "USER.md", 300)
    frozen.append("偏好简洁回答")
    assert "偏好简洁回答" in frozen.lines()
    frozen.append("   "), frozen.append("")
    assert len(frozen.lines()) == 1


def test_hot_memory_lru_eviction():
    hot = HotMemory(max_items=2)
    hot.add("一", "experience")
    hot.add("二", "experience")
    uid = hot.add("一", "experience")  # 命中后应刷新为最新
    hot.add("三", "experience")
    texts = [item["text"] for item in hot.items()]
    assert len(hot) == 2
    assert texts[-1] == "三"
    assert "二" not in texts
    assert uid == hot.items()[0]["uid"] or uid in [i["uid"] for i in hot.items()]


def test_memory_add_dedup_and_levels(engine):
    memo = engine.memory
    first = memo.add("修复 Python 语法错误的方法", MemoryLevel.WARM, "method", 0.6)
    assert first["action"] == "created"
    again = memo.add("修复 Python 语法错误的方法。", MemoryLevel.WARM, "method", 0.6)
    assert again["action"] == "updated"
    assert again["uid"] == first["uid"]

    cold = memo.add("长期归档知识", MemoryLevel.COLD)
    assert cold["level"] == "warm", "COLD 应统一落到温层"

    hot = memo.add("会话内热记忆", MemoryLevel.HOT)
    assert hot["level"] == "hot"
    frozen = memo.add("常驻偏好", MemoryLevel.FROZEN)
    assert frozen["level"] == "frozen"
    assert memo.add("", MemoryLevel.WARM)["action"] == "skipped"


def test_memory_recall_coverage_and_category(engine):
    memo = engine.memory
    memo.add("修复 Python 语法错误的方法：先复现，再定位，最后回归验证并记录日志",
             MemoryLevel.WARM, "method", 0.8)
    memo.add("无关的运维部署记录：docker 容器重启", MemoryLevel.WARM, "tool", 0.4)
    hits = memo.recall("Python 语法错误", top_k=5)
    assert hits, "应召回至少一条记忆"
    assert any("Python" in hit.text for hit in hits)
    assert hits[0].score > 0.4, "长文档应使用查询覆盖率，避免相似度被稀释"
    only_tool = memo.recall("Python 语法错误", top_k=5, category="tool")
    assert all(hit.category == "tool" for hit in only_tool)


def test_memory_consolidate_moves_hot(engine):
    memo = engine.memory
    memo.add("待巩固的会话记忆", MemoryLevel.HOT, "experience", 0.5)
    result = memo.consolidate()
    assert result["hot_to_warm"] == 1
    assert result["warm_count"] >= 1
    assert len(memo.hot) == 0


def test_memory_prune_by_age_and_cap(engine):
    memo = engine.memory
    created = memo.add("将被裁剪的陈旧记忆内容", MemoryLevel.WARM, "fact", 0.3)
    old = (datetime.now() - timedelta(days=10)).isoformat(timespec="seconds")
    memo.warm._conn.execute("UPDATE memories SET updated=? WHERE uid=?", (old, created["uid"]))
    memo.warm._conn.commit()
    removed = memo.warm.prune(retention_days=3, max_rows=0)
    assert any(row["uid"] == created["uid"] for row in removed)

    for word in ("苹果", "香蕉", "橙子", "葡萄", "西瓜"):
        memo.add(f"容量测试记忆关于{word}的独立内容描述", MemoryLevel.WARM, "fact", 0.3)
    before = memo.warm.count()
    assert before == 5
    memo.warm.prune(retention_days=3650, max_rows=2)
    assert memo.warm.count() == 2


def test_memory_stats_recent_and_categories(engine):
    memo = engine.memory
    memo.add("分类统计测试内容", MemoryLevel.WARM, "method", 0.5)
    stats = memo.stats()
    assert stats["warm_count"] >= 1
    assert isinstance(stats["warm_categories"], list)
    assert memo.recent(3)


# --------------------------------------------------------------------------
# 蒸馏
# --------------------------------------------------------------------------
def test_distiller_classify(engine):
    dis = engine.distiller
    assert dis.classify("避免踩坑，不要重复这种失败模式") == KnowledgeCategory.ANTI_PATTERN
    assert dis.classify("实现步骤：先分析，然后设计，最后验证") == KnowledgeCategory.METHOD
    assert dis.classify("使用 pip 安装依赖并执行命令") == KnowledgeCategory.TOOL
    assert dis.classify("这里讲的是模型机制与原理") == KnowledgeCategory.CONCEPT


def test_distiller_extract_dedup_and_gate(engine):
    dis = engine.distiller
    items = dis.extract("修复方法：先复现\n修复方法：先复现\n这只是很短的片段。，这里还有更多解释内容用于达到长度门槛")
    assert items
    assert len({i.key for i in items}) == len(items)
    empty = dis.distill("嗯。")
    assert empty.success is False and empty.created == 0


def test_distiller_from_execution_single_path(engine):
    deposit = engine.distiller.from_execution(
        "修复 Python 语法错误", "输出内容", ["复现", "定位", "修复", "验证"], ["补充回归"], True)
    assert deposit.success is True
    assert 1 <= deposit.created + deposit.updated <= 2, "只沉淀可复用路径，避免污染"
    assert "成功路径" in deposit.items[0]["text"]
    assert engine.memory.warm.count() >= 1

    failed = engine.distiller.from_execution("部署失败", "", ["部署"], [], False)
    assert failed.success is True and failed.items


def test_distiller_extractor_failure_falls_back(engine):
    def broken(text, task):
        raise RuntimeError("boom")

    dis = engine.distiller
    dis.extractor = broken
    items = dis.extract("这里是足够长的规则抽取内容，包含方法与步骤")
    assert items, "抽取器异常时必须退回规则抽取"


# --------------------------------------------------------------------------
# 技能库
# --------------------------------------------------------------------------
def _spec(**kwargs) -> SkillSpec:
    base = dict(name="demo-skill", description="用于验证技能库的示例技能",
                steps=["第一步：分析", "第二步：执行"], domain="code", tags=["demo"])
    base.update(kwargs)
    return SkillSpec(**base)


def test_skill_create_validate_and_duplicate(engine):
    manager = engine.skills
    entry = manager.create(_spec())
    assert entry["version"] == "1.0.0"
    assert manager.exists("demo-skill")
    assert "## 执行步骤" in manager.read("demo-skill")
    with pytest.raises(SkillError):
        manager.create(_spec())
    with pytest.raises(SkillError):
        manager.create(_spec(name="Bad Name", description="非法技能名测试内容"))
    with pytest.raises(SkillError):
        manager.create(_spec(name="x", description="短"))
    with pytest.raises(SkillError):
        manager.get("missing-skill")


def test_skill_patch_version_and_uniqueness(engine):
    manager = engine.skills
    manager.create(_spec())
    result = manager.patch("demo-skill", "## 执行步骤", "## 执行步骤\n\n0. 预备检查", "补充前置")
    assert result["version"] == "1.0.1"
    assert "预备检查" in manager.read("demo-skill")
    with pytest.raises(SkillError):
        manager.patch("demo-skill", "不存在的内容", "x")
    with pytest.raises(SkillError):
        manager.patch("demo-skill", "---", "+++", "分隔符出现多次")
    with pytest.raises(SkillError):
        manager.patch("demo-skill", "", "x")


def test_skill_search_tier0_record_use(engine):
    manager = engine.skills
    manager.create(_spec())
    found = manager.search("demo 示例技能")
    assert found and found[0]["name"] == "demo-skill"
    assert manager.search("完全无关的查询词") == []
    assert manager.tier0()[0]["name"] == "demo-skill"
    manager.record_use("demo-skill", True, 80)
    manager.record_use("demo-skill", False, 60)
    entry = manager.get("demo-skill")
    assert entry["uses"] == 2 and entry["success"] == 1 and entry["failure"] == 1
    assert entry["score"] == 70.0
    assert manager.stats()["count"] == 1


def test_skill_delete_moves_to_trash(engine):
    manager = engine.skills
    manager.create(_spec())
    trash = manager.delete("demo-skill")
    assert not manager.exists("demo-skill")
    assert (engine.config.home / "skills" / ".trash").exists()


def test_skill_index_rebuild_after_corruption(engine):
    manager = engine.skills
    manager.create(_spec())
    manager.index_path.write_text("{{{ 损坏", encoding="utf-8")
    rebuilt = SkillManager(engine.config)
    assert rebuilt.exists("demo-skill")
    assert isinstance(json.loads(rebuilt.index_path.read_text(encoding="utf-8")), dict)


def test_skill_from_execution_spec(engine):
    spec = engine.skills.from_execution("修复 Python 语法错误", "code", ["复现"], [],
                                        ["回归验证"], tags=["python"])
    assert spec.name.startswith("auto-")
    engine.skills.create(spec, auto=True)
    assert engine.skills.stats()["auto"] == 1
    assert engine.skills.is_similar(spec.description, 0.8) == spec.name
