# 融合分析报告 — longer-evo-core v1.0.0

> 生成时间 2026-11-17。只读分析 64 个技能路径（54 有效 / 10 失效），5 组并行深读。

## 1. 输入分类

| 类别 | 技能 | 提取的核心 |
|------|------|-----------|
| 自进化内核 | xiaoxue-core, huxia-core, mirage-se-v2, yun-super-evolution-agent, yanzi-self-evolution, opencode-evolution-core, TREA-hermes-unified | 真GEPA、Tier0-3、异步队列、五态知识、EROS错误表、4通道打包 |
| Hermes/跨代理 | hermes-agent-自进化机制, hermes-evolver, opencode-self-evolving-memory, workbuddy-agent-self-evolution, TREA-self-evolution, opencode-self-evolution, Dumate | 四层飞轮、冻结快照、模型级L4、验收门、三条铁律 |
| 编码/审查/工具 | ai-coding-pipeline, m3-integrated, code-review-checklist, karpathy-guidelines, agent-loop-engineering, llm-api-tester, nvidia-model-switcher, cli-anything-* | 四态完成、双证据、质量门禁、六类退避、免费端点降级 |
| 视频创作 | shortvideo-studio, jianying-automation, wbfilm, openfilm, hypit, doubao-voice, Remotion×13 | 状态真源+原子落盘、selfcheck防复发、Build隔离、观察者分离 |
| 领域应用 | dumate-gaokao-assistant, gaokao-volunteer-plus, zhangxuefeng-skill, gaokao-assistant, memos | 事实强制验证、信源分级、降级策略表、版本治理 |

## 2. 与当前方案 v6.0 的差异

当前方案《自进化内核融合最终方案 v6.0》已含六层闭环、四层记忆、三层飞轮、五维触发、八维评分、宪法治理、技能补丁回滚。经比对，仍有 **6 大空白** 与 **4 处增强**：

| # | 项 | v6 状态 | 融合决策 | 来源 |
|---|---|---|---|---|
| 1 | 打包/部署 | 完全空白 | 新增 packaging.py 4 通道 | opencode-evolution-core |
| 2 | 记忆巩固算法 | 仅"记忆巩固"四字 | DCP 五步实现 | eris-agent/hermes |
| 3 | 结构化异常恢复 | 仅异常层次一行 | EROS 六类+熔断 | yun-super-evolution-agent |
| 4 | 知识验证状态机 | 仅技能 patch | 5态+流转白名单 | huxia-core |
| 5 | 异步/分级加载 | 全同步 | Tier0-3 + 异步队列设计 | yanzi/mirage |
| 6 | 结构化完成判定 | 二值 gate | 四态+双证据+四档退出码 | agent-loop + opencode |
| 7 | 断点续跑 | 无 | pipeline_state.json v2 | shortvideo-studio |
| 8 | selfcheck 防复发 | 无 | 源码级门禁 | shortvideo-studio |
| 9 | 免费端点降级 | 单客户端 | free_tier 优先+健康探测 | llm-api-tester + NVIDIA NIM |
| 10 | 模型级 L4 | 无 | Alpaca 导出钩子 | hermes-agent |

## 3. 去重决策

- 5/7/9 层记忆 → 4 层实现（行为只有四类，属命名膨胀）
- 双 Agent / 四角色 → 单 Engine 为主，L4 与 Tier 分级作为可选钩子
- 多套八维评分 → 一份 DIMENSION_WEIGHTS
- 去重相似度 0.85、沉淀门槛 60、触发阈值 40、质量门禁 40 — 全部集中到 config

## 4. 关键 bug 修复（从原文吸收为防御点）

来自 yun/yangzi 真实修复注释，全部转为实现约束：
- 错误率用窗口覆盖而非自增（防无限增长）
- 缺 baseline 不判定性能下降（防误触发）
- working memory 只写不读 → 实现 _load_frozen
- makedirs("") 抛错 → 所有 mkdir 带有效路径
- extend(dict) → 类型明确的列表操作
- GEPA randint(1, min-1) 越界 → max(1, len-1)
- 同秒 seed 雷同 → 显式 seed=42 可配

## 5. 验收

见 SKILL.md「验收标准」。测试结果见 `tests/` 与运行日志。
