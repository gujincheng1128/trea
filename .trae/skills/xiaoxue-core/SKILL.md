---
name: xiaoxue-core
description: |
  小雪核心能力系统 v4.0 - 统一入口
  
  融合四大技能系统的完整能力:
  - xiaoxue-core: 七层记忆 + 三层进化 + 反思协议 + 宪法约束
  - xiaoxue-self-evolution: SQLite语义记忆 + 五层架构 + 真实工具
  - xiaoxue-hermes-dialogue: 对话学习 (调用 core 知识蒸馏)
  - xiaoxue-hermes-workflow: 任务框架 (调用 core 八维度评分)
  
  版本: 4.0.0
  Updated: 2026-05-20
  
  v4.0 新增:
  - 统一知识蒸馏系统 (knowledge_distiller.py)
  - 统一进化引擎 (unified_evolution.py)
  - 消除四技能功能重合
version: "4.0.0"
author: "小雪 × 星空有你"
tags: [core, memory, evolution, tools, constitution, distillation]
created: 2026-04-19
updated: 2026-05-20
---

# 小雪核心能力系统 v4.0

## 概述

**统一的 AI Agent 核心能力系统**，融合四大进化框架，提供七层记忆、三层进化、统一工具、宪法约束。

## 架构

```
┌──────────────────────────────────────────────────────────────┐
│              小雪核心能力系统 v4.0                             │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐          │
│  │ Unified     │  │ Unified     │  │ Eight Dim   │          │
│  │ Memory      │  │ Evolution   │  │ Scorer      │          │
│  │ 七层记忆     │  │ 统一进化     │  │ 八维度评分   │          │
│  │ memory_v3   │  │ unified_    │  │ eight_dim_  │          │
│  │             │  │ evolution   │  │ scorer      │          │
│  └─────────────┘  └─────────────┘  └─────────────┘          │
│                                                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐          │
│  │ Knowledge   │  │ Reflection  │  │ Constitution│          │
│  │ Distiller   │  │ 三阶反思     │  │ 宪法约束     │          │
│  │ 知识蒸馏     │  │ reflection  │  │ constitution│          │
│  │ knowledge_  │  │             │  │             │          │
│  │ distiller   │  │             │  │             │          │
│  └─────────────┘  └─────────────┘  └─────────────┘          │
├──────────────────────────────────────────────────────────────┤
│                        Tools Layer                            │
│                    tools_v3.py (统一工具)                     │
├──────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────┐     │
│  │  Intent Analyzer | Self-Correction | Mistake Warning │     │
│  │  意图分析 | 五大纠错 | 七大误区预警                     │     │
│  └─────────────────────────────────────────────────────┘     │
└──────────────────────────────────────────────────────────────┘
```

## 核心模块

### 1. 记忆系统 (memory_v3.py)

**七层记忆架构:**

| 层级 | 名称 | 存储方式 | 说明 |
|------|------|---------|------|
| L0 | 会话记忆 | 瞬时 | 当前会话上下文 |
| L1 | HOT | 内存 | 当前会话 (clear_hot 清理) |
| L2 | WARM | 文件 | 每日笔记 (7天保留) |
| L3 | COLD | 文件 | 长期记忆 (MEMORY.md) |
| L4 | SOUL | 文件 | 身份价值观 (SOUL.md) |
| L5 | 语义记忆 | SQLite+FTS5 | 全文检索、标签分类 |
| L6 | 技能库 | 文件(JSON) | 结构化工作流 |
| L7 | 元记忆 | 文件(JSON) | 进化日志 |

**快速使用:**
```python
from core.memory_v3 import UnifiedMemory, remember, recall

mem = UnifiedMemory()

# 各层记忆
mem.add_hot("用户喜欢简洁回复")                    # L1
mem.add_warm("今天测试了系统")                       # L2
mem.add_cold("用户偏好: 简洁风格")                   # L3
mem.add_semantic("如何优化性能", category="coding")  # L5

# 批量搜索
results = recall("性能", levels=["hot", "warm", "cold", "semantic"])

# 记忆巩固
mem.consolidate()  # HOT→WARM, 过期WARM→COLD
```

### 2. 统一进化引擎 (unified_evolution.py) ✨ NEW

**三层进化飞轮 + 八步演化:**

| 层级 | 名称 | 触发时机 | 功能 |
|------|------|---------|------|
| L1 | 即时进化 | 运行时 | 技能自生成、补丁更新 |
| L2 | 任务后进化 | 任务后 | 记忆反思、用户建模 |
| L3 | 周期性进化 | 周期性 | GEPA 系统优化 |

**八步演化流程:**
1. 触发检测 → 2. 自我复盘 → 3. 缺口识别 → 4. 内源学习
5. 迭代优化 → 6. 深度融合 → 7. 知识蒸馏 → 8. 梦境巩固

**快速使用:**
```python
from core.unified_evolution import EvolutionEngine, check_and_evolve

engine = EvolutionEngine(memory_system, skill_library)

# L1 即时进化
skill_id = engine.evolve_immediate(trajectory)

# L2 任务后进化
result = engine.evolve_post_task(task_result, reflection)

# L3 周期性进化（自动触发检测）
result = check_and_evolve(engine)

# 查看进化统计
stats = engine.get_evolution_stats()
```

### 3. 知识蒸馏系统 (knowledge_distiller.py) ✨ NEW

**统一的知识提取、分类、去重、存储:**

| 功能 | 说明 |
|------|------|
| 五类知识分类 | experience/method/tool/concept/fact/anti_pattern |
| 双重去重 | SHA256 快速判断 + Jaccard 语义相似度 |
| 质量评分 | 基于八维度评分 + 阈值过滤 |
| 多源提取 | 支持对话提取、工作流提取 |

**快速使用:**
```python
from core.knowledge_distiller import KnowledgeDistiller, distill_from_dialogue

# 方式1: 完整API
distiller = KnowledgeDistiller(memory_system)
items = distiller.extract_from_dialogue(dialogue, topic)
result = distiller.distill(items)

# 方式2: 便捷函数
result = distill_from_dialogue(dialogue, topic, memory_system)

# 查看统计
stats = distiller.get_stats()
```

### 4. 八维度评分 (eight_dim_scorer.py)

**质量评分维度:**

| 维度 | 权重 | 说明 |
|------|------|------|
| 对话深度 | 20% | 问题层次、追问深度 |
| 知识广度 | 15% | 跨领域覆盖率 |
| 新颖性 | 15% | 原创观点 vs 模板 |
| 可信度 | 15% | 来源标注、置信度校准 |
| 知识密度 | 10% | 单位输出知识点数 |
| 多样性 | 5% | 表达方式变化率 |
| 可行动性 | 10% | 可执行建议比例 |
| 深度分析 | 10% | 因果链完整性 |

**质量等级:**
- 🏆 S级：≥ 90 分
- 🟢 A级：≥ 75 分
- 🟡 B级：≥ 60 分
- 🟠 C级：≥ 40 分
- 🔴 D级：< 40 分

**快速使用:**
```python
from core.eight_dim_scorer import EightDimensionScorer

scorer = EightDimensionScorer()
report = scorer.score(output_content)

print(f"总分: {report.total_score}")
print(f"等级: {report.grade}")
print(f"建议: {report.suggestions}")
```

### 5. 工具系统 (tools_v3.py)

**统一工具接口:**

| 工具 | 功能 |
|------|------|
| read | 读取文件 |
| write | 写入文件 |
| edit | 编辑文件 |
| bash | 执行命令 |
| register_custom | 注册自定义工具 |

**自动追踪:** 每次工具调用自动记录到 SQLite 数据库，可查询统计。

```python
from core.tools_v3 import UnifiedTools

tools = UnifiedTools()
tools.call("read", "G:/test.py")
print(tools.history_db.get_stats(days=7))
```

### 4. 宪法约束 (constitution.py)

**三定律:**
1. 安全第一 - 白名单路径 + 危险操作检测
2. 数据不丢失 - trash > rm
3. 主动但不打扰 - 安静时段 23:00-08:00

```python
from core.constitution import check_permission

allowed, reason = check_permission("G:/test.py", "write")
```

### 5. 纠错与评分 (self_correction.py, eight_dim_scorer.py)

- **五大纠错:** 事后复盘/交叉验证/假设挑战/反馈闭环/知识溯源
- **七大误区:** 自动检测常见错误模式
- **八维度评分:** 完整性/准确性/逻辑性/可读性等

## 快速开始

```python
from core import XiaoxueCore

core = XiaoxueCore()

# 执行任务
result = core.execute("创建Python脚本", domain="coding")

# 添加学习事件
core.add_learning_event("coding", {...}, {...}, {"success": True})

# 反思
improvements = core.reflect()

# 纠错
result = core.correct("这个代码可能有bug", {"has_feedback": True})

# 评分
score = core.score_quality("回复内容")
```

## 废弃模块

以下模块已合并到 xiaoxue-core v4.0:

| 模块 | 状态 | 新位置 |
|------|------|--------|
| xiaoxue-evolution | ⚠️ 废弃 | unified_evolution.py |
| xiaoxue-hermes-workflow 知识蒸馏 | ⚠️ 合并 | knowledge_distiller.py |
| xiaoxue-hermes-dialogue 知识蒸馏 | ⚠️ 合并 | knowledge_distiller.py |
| self-improving | ⚠️ 废弃 | memory_v3.py, tools_v3.py |

## 与其他技能的协作

| 技能 | 协作方式 |
|------|----------|
| xiaoxue-hermes-dialogue | 调用 core 知识蒸馏、记忆写入、宪法约束 |
| xiaoxue-hermes-workflow | 调用 core 八维度评分、知识蒸馏、进化引擎 |
| control-center | 调用 core 记忆查看、宪法约束 |

## 版本历史

| 版本 | 日期 | 说明 |
|------|------|------|
| 4.0 | 2026-05-20 | 统一知识蒸馏、统一进化引擎、消除四技能重合 |
| 3.0 | 2026-05-08 | 统一架构: 七层记忆 + SQLite语义 + 统一工具 |
| 2.0 | 2026-05-05 | 融合四大框架: MIRAGE-SE + evolving-agent + eryun + evolution-matrix |
| 1.0 | 2026-04-19 | 初始版本 |


[DuMate AI生成]