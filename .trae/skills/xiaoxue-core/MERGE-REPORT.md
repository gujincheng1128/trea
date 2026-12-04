# xiaoxue-core v3.0 合并报告

**执行时间:** 2026-05-08 20:17 GMT+8  
**合并策略:** 方案A — xiaoxue-core 为主，合并 xiaoxue-self-evolution 和 xiaoxue-evolution

---

## 修复的严重问题

### 1. constitution.py 语法错误 ✅
- **问题:** `self.whitelist = {...},` 多了一个逗号，导致 dict 变成 tuple
- **修复:** 移除多余逗号，去重重复路径

### 2. memory_lake.py 硬编码路径 ✅
- **问题:** 默认路径写死为 `"D:/Dumate/qianfan"`
- **修复:** 改为智能路径解析 (G盘优先 > D盘 > 当前目录)

### 3. 白名单路径不一致 ✅
- **问题:** constitution.py 有重复条目 (D:/Dumate/qianfan 等出现两次)
- **修复:** 合并为唯一条目，添加 G:/AiSoftware/Dumate/工作区

---

## 新增模块

### memory_v3.py (562行) — 七层统一记忆系统
```
L0 会话记忆 — 瞬时
L1 HOT     — 内存 (clear_hot 清理)
L2 WARM    — 文件 (每日笔记, 7天保留)
L3 COLD    — 文件 (MEMORY.md, 永久)
L4 SOUL    — 文件 (SOUL.md, 身份)
L5 语义记忆 — SQLite+FTS5 全文检索
L6 技能库  — 文件(JSON), 结构化工作流
L7 元记忆  — 文件(JSON), 进化日志
```

### evolution_v3.py (447行) — 三层进化飞轮
- **SkillAutoGenerator:** 从任务轨迹自动生成技能
- **SkillPatcher:** 补丁式技能更新 (不重写)
- **ReflectiveMemorySystem:** 三阶反思 + 用户偏好提取
- **DialecticalUserModeling:** 辩证式用户建模 (正题→反题→合题)
- **GEPAOptimizer:** 遗传进化提示优化 (周期性)

### tools_v3.py (242行) — 统一工具层
- **RealTools:** read/write/edit/bash 真实实现
- **ToolRegistry:** 工具注册表
- **ToolCallHistoryDB:** SQLite 工具调用历史追踪
- **UnifiedTools:** 统一入口 + 自动统计

---

## 废弃模块

| 模块 | 路径 | 状态 |
|------|------|------|
| xiaoxue-evolution | G:\AiSoftware\skill\xiaoxue-evolution\ | ⚠️ DEPRECATED.md 已创建 |
| self-improving | G:\AiSoftware\Dumate\工作区\self-improving\ | ⚠️ DEPRECATED.md 已创建 |

---

## 冲突解决

| 冲突点 | 原状态 | 解决方案 |
|--------|--------|---------|
| 记忆存储路径 | 4个不同路径 | 统一为 G:/AiSoftware/Dumate/工作区/ |
| 四层 vs 五层记忆 | 架构不一致 | 升级为七层 (L0~L7) |
| 三层进化 ×3 | 完全重复 | 统一为 evolution_v3.py |
| 宪法约束 | 仅 xiaoxue-core 有 | 保留并修复 |
| 纠错系统 | 策略级 vs 工程级 | 两种类别共存 |

---

## 文件结构 (v3.0)

```
xiaoxue-core/
├── SKILL.md                    ← 更新为 v3.0 文档
├── SOUL.md
├── MEMORY.md
└── core/
    ├── __init__.py             ← 更新为 v3.0 入口
    ├── memory_v3.py            ← NEW: 七层记忆
    ├── evolution_v3.py         ← NEW: 三层进化飞轮
    ├── tools_v3.py             ← NEW: 统一工具层
    ├── memory_lake.py          ← 已修复
    ├── learning_flywheel.py    ← 保留
    ├── reflection.py           ← 保留
    ├── constitution.py         ← 已修复
    ├── self_correction.py      ← 保留
    ├── mistake_warning.py      ← 保留
    ├── eight_dim_scorer.py     ← 保留
    ├── vector_store.py         ← 保留
    └── intent_analyzer.py      ← 保留
```

---

## 兼容性

- ✅ 保持 xiaoxue-hermes-dialogue 独立 (对话系统)
- ✅ 保留所有 v2.0 API (向后兼容)
- ✅ v3.0 API 通过 UnifiedMemory / EvolutionFlywheel / UnifiedTools 提供

---

## 下一步建议

1. 运行测试验证各模块功能
2. 清理废弃目录下的冗余文件
3. 更新 xiaoxue-hermes-dialogue 的 config.yaml 路径 (当前硬编码为 qianfan-desktop-app)
4. 将 DiamondMemory 也统一到新架构
