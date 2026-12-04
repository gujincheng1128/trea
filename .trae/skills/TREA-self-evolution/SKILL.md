---
name: TREA-self-evolution
description: 自进化 Agent 内核。融合 Hermes 三层飞轮/冻结记忆/分级加载、xiaoxue 七层记忆与八维评分、MIRAGE 三阶反思与因果归因、yun-super-evolution 五维触发与四角色、opencode 去重与复用、hermes-evolver 五步进化、llm-api-tester 的 API 探测重试。纯标准库、可离线运行，提供六层闭环、知识蒸馏、技能库、三层进化、宪法治理与轨迹导出。
version: 5.0.0
platforms: [windows, linux, macos]
tags: [self-evolution, agent, memory, skill-generation, reflection, governance]
metadata:
  entry: cli.py
  package: unified_evo
  python: ">=3.10"
  dependencies: "无（可选 PyYAML 读取 YAML 配置）"
---

# TREA-self-evolution

一个**自包含、可离线、可回归**的自进化内核。不依赖网络与第三方库即可完成
「观察 → 复用 → 执行 → 反思 → 沉淀 → 流动」全链路，并在条件满足时按
L1/L2/L3 三层飞轮进化自己。

## 何时使用

- 需要让 Agent 在多次任务中**积累可复用经验**，而不是每次从零开始；
- 需要**可审计、可回滚**的技能/提示词自动迭代（拒绝“假装优化”）；
- 需要在离线/内网环境运行，不允许引入向量库、jieba、第三方框架；
- 需要统一治理：危险命令拦截、路径白名单、写前备份、审计日志。

## 快速开始

命令行（推荐）：

```bash
python cli.py verify                 # 临时目录端到端自检（9 项）
python cli.py run "修复 Python 语法错误"
python cli.py status --json
python cli.py skills list
python cli.py memory search --query "语法错误"
python cli.py evolve --level L2      # 无评估器时只产出提案，不自动晋级
python cli.py llm probe              # 未配置 key 时安全返回 ok=false
```

Python API：

```python
from unified_evo import Engine, create_engine

engine = Engine(home="~/.trae-cn/self-evolution")     # 或 create_engine(...)
report = engine.run_task("修复 Python 语法错误")
print(report.summary())                                # 稳定摘要，不含大段文本

engine.evolve("L2", force=True)                        # 系统级提示优化
engine.memory.add("可复用结论", category="method")      # 分层记忆写入（自动去重）
print(engine.status())
engine.close()
```

可选增强（全部有离线降级）：

| 注入点 | 参数 | 作用 |
| --- | --- | --- |
| 执行器 | `executor(task, context) -> Execution/dict/str` | 接入 LLM/工具链的真实执行 |
| 评审器 | `judge(task, text) -> {维度: 分数}` | 与启发式按 0.6/0.4 融合打分 |
| 提示评估器 | `evaluator(task, candidate) -> float` | L2 晋级门禁；未提供则只写提案 |
| 抽取器 | `extractor(text, task) -> [dict]` | 自定义知识抽取；异常自动退回规则抽取 |

## 架构（六层闭环 + 三层飞轮）

```
Observe ──► Reuse ──► Execute ──► Reflect ──► Deposit ──► Flow
 场景/复杂度   记忆+技能     执行器/护栏      三阶反思      知识蒸馏     触发/进化
                                                              │
                                    L1 技能沉淀 ◄─────────────┤
                                    L2 提示优化 ◄─────────────┤（有增益+回归才晋级）
                                    L3 轨迹导出 ◄─────────────┘
```

| 模块 | 职责 | 关键约束 |
| --- | --- | --- |
| `workflow.py` | 六层闭环、简化/强化、三重护栏 | 截止时间、工具调用上限、单任务进化上限、冷却 |
| `memory.py` | 冻结/热/SQLite-FTS5/技能四层记忆 | 容量上限、哈希+Jaccard 双重去重、降级 LIKE |
| `distiller.py` | 规则/回调抽取、六类知识、质量门禁 | 只沉淀“可复用路径”，避免整段输出入库 |
| `scorer.py` | 八维评分 + 评审器融合 | 确定性启发式，可离线回归 |
| `reflection.py` | 结果校验→路径归因→因果反事实 | 结论确定性可复现，不伪造“智能” |
| `trigger.py` | 五维信号加权与冷却 | `check()` 纯只读，状态靠显式 `mark_*` 变更 |
| `skills.py` | SKILL.md 技能库、Tier0、patch 优先 | 名称白名单、删除入回收站、索引可重建 |
| `evolver.py` | L1/L2/L3、单进程锁、历史回滚 | 无评估器不晋级；陈旧锁回收 |
| `constitution.py` | 三域规则、命令/路径拦截、备份回滚 | 默认拒绝 + 白名单根目录 + 全量审计 |
| `trajectory.py` | JSONL 轨迹、脱敏、轮转、Alpaca 导出 | 密钥最小化脱敏，失败不影响主流程 |
| `llm.py` | OpenAI 兼容客户端 | 未配置 key 不发请求；429/5xx 指数退避 |

## 关键阈值（可在 `config.yaml` 覆盖）

- 评分等级：S≥90 / A≥75 / B≥60 / C≥40 / D<40
- 触发：加权总分 ≥40 触发，≥60 高优先，≥80 紧急（可绕过冷却）；默认冷却 6h
- 闭环：短任务（≤60 字且 ≤8 词且 LOW 复杂度）走简化路径；强化最多 1 次
- 蒸馏：质量门禁为阈值 ×0.6；同分类近 200 条内 Jaccard ≥0.92 视为重复并合并
- L2：轨迹样本 ≥5 且增益 ≥1.0 才晋级，保留最近 20 个历史版本可回滚

## 数据布局（`home` 目录）

```
home/
├── memory.db              # 温记忆（WAL + FTS5）
├── memories/              # MEMORY.md / USER.md / archive.md
├── skills/                # 技能库（index.json、.patches、.trash）
├── trajectories/          # trajectory-YYYYMM.jsonl、export_alpaca.json
├── proposals/             # L2 提示词提案（无评估器时的产物）
├── state/                 # trigger.json、prompts.json、evolution.lock
├── logs/constitution.jsonl
└── .backups/              # 写前备份与 .json 元数据
```

## 安全与治理

- 命令：`rm -rf /`、`mkfs`、`diskpart`、`shutdown` 等命中即拒绝；
- 路径：默认只允许 `~` 下写入，受保护目录（`C:\Windows`、`/etc` 等）直接拒绝；
- 写操作：`guarded_write()` 自动备份，`rollback(token)` 一键还原；
- 所有决策写入审计日志；`auto_approve=false` 时白名单外写入转人工审批。

## 验收标准

1. `python -m pytest tests -q` 全绿（当前 72 项，覆盖逻辑/边界/异常）；
2. `python cli.py verify --json` 返回 `failed=0`（pipeline/scoring/memory/reuse/fts/skill/trajectory/evolver/trigger）；
3. 第二次执行同类任务 `reused=true`；
4. L2 无评估器时只产出 `proposals/*.md`，不修改线上提示词；
5. 危险命令与受保护路径 100% 被拒绝并留审计。

详细的九源对比、去重决策、补漏项与缺陷修复清单见 [FUSION.md](FUSION.md)。
