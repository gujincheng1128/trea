# 融合方案（FUSION）— TREA-self-evolution v5.0

本文记录九源技能的学习结论、差异比对、去重决策、补漏项、缺陷修复与落地方案。
目标不是“把九份文档拼在一起”，而是**只保留可运行、可验证、可回滚的能力**。

## 1. 源清单与可用性

| 源 | 实际状态 | 采纳的核心 | 舍弃/降级 | 原因 |
| --- | --- | --- | --- | --- |
| `unified-self-evolution` v4.0 | 文档 9 层/20+ 模块，代码仅 `orchestrator.py` | 分层命名、闭环阶段 | 全部实现 | 文档与代码严重不一致；且 `sys.path` 硬依赖 `xiaoxue-core` |
| `mirage-se-v2` | 完整 SKILL.md | 三阶反思、宪法网关、四层记忆映射 | 八层/三齿轮（合并进闭环与强化） | 层数命名冗余，无独立实现价值 |
| `hermes-agent-自进化机制` | 完整文档 | 三层飞轮、冻结记忆、Tier0-3 分级加载、双 Agent、token 开销坑点 | 学习循环常驻（改为按需触发） | 常驻学习循环占 15-25% token，离线场景不成立 |
| `xiaoxue-core` | 文档 + `core/` 部分实现 | 七层记忆→四层落地、八维评分、知识蒸馏、宪法三定律 | 七层逐层实现、统一进化引擎外壳 | 层间无差异化行为，属命名膨胀 |
| `yun-super-evolution-agent` | 文档 + `core/roles.py` | 六层闭环、五维触发、四角色、八系统思想 | AROS/IOS/EROS/SCOS/ROS/KMOS/TPOS 独立模块 | 八个“系统”是同一闭环的不同视角 |
| `opencode-evolution-core` | `dedup.py` / `trigger.py` / `scoring.py` | SHA256+Jaccard 去重、八维启发式、复用打分 | 原 `check()` 状态副作用 | **源缺陷**：查询即消耗 proactive 信号 |
| `hermes-evolver` | SKILL.md，`scripts/` 仅 config.yaml | 五步进化（学习/梳理/补全/优化/融合）的方法论 | 五步流水线代码化 | 代码缺失，方法论已融入 L1-L3 |
| `evolving-agent` | 完整文档 | 多模型路由思想、工具注册、用户画像 | 向量检索、定时调度（引入外部依赖） | 纯标准库约束 |
| `llm-api-tester` | SKILL.md + `api_tester.py` | 健康探测、429/5xx 重试、指数退避 | 批量压测 | 与本内核无关 |
| `loop-engineering` | SKILL.md | `/loop` 必须设 maxRounds、完成条件必须可客观验证 | `/loop` 命令本身 | 直接转化为闭环三重护栏 |
| `code-review-checklist` / `karpathy-guidelines` | SKILL.md | 精简、去冗余、边界优先的代码规范 | 具体清单条目 | 已体现在实现风格 |
| `huxia-*` / 高考类 / `yanzi-*` / `TREA-*` / `memos` | 存在但领域垂直或历史备份 | 无（仅确认不纳入） | 全部 | 与通用进化内核目标不一致 |

**用户清单中不存在的路径**（已核实）：`mirage-se`、`dual-agent-evolution`、
`huxia-evolution`、`huxia-hermes-dialogue`、`huxia-dual-evolution`、
`agent-evolution-flywheel`、`four-roles`、`runtime-evolution`。
对应能力改由 `mirage-se-v2`、`huxia-core`、`evolving-agent`、`yun-super-evolution-agent`、
`opencode-*` 覆盖。

## 2. 差异比对：九源 → 一内核

| 能力维度 | 源的分散做法 | 最终方案 | 去重理由 |
| --- | --- | --- | --- |
| 记忆层级 | 5/7/9 层三种说法 | **4 层实现**：FROZEN / HOT / WARM(SQLite+FTS5) / COLD(技能库)；GRAPH 折叠进 WARM 关系标签 | 层数不同但行为只有“常驻/会话/检索/技能”四类 |
| 闭环阶段 | 六层/八步/五步 | **六阶段**：Observe/Reuse/Execute/Reflect/Deposit/Flow | 取最细可观测粒度，其余为同义拆分 |
| 进化层级 | Patch/Prompt/LoRA、三齿轮、双 Agent | **L1 技能 / L2 提示 / L3 轨迹**，单 Engine 内运行时+离线共用 | 双 Agent 的职责差异只是调用时机不同 |
| 反思 | 三阶反思 vs 结果复盘 | **三阶**：结果校验→路径归因→因果反事实 | 三阶覆盖“对不对/为什么/如果” |
| 触发 | 五维触发、定时巡检 | **五维加权 + 冷却 + 纯只读 check** | 定时巡检改为显式 `mark_checked` |
| 评分 | 八维（多源权重近似） | **八维 + 外部评审器 0.6/0.4 融合** | 权重统一为一份配置，避免多处漂移 |
| 角色 | 四角色/八系统 | **仅 HIGH 复杂度注入四角色上下文** | 简单任务加角色只增加 token |
| 治理 | 宪法网关/三定律/危险命令 | **三域 allow/deny + 命令正则 + 路径白名单 + 审计 + 备份回滚** | 规则引擎统一为一个 `Constitution` |
| 知识沉淀 | 整段输出入向量库 | **只沉淀可复用路径（1-2 条）+ 质量门禁 + 双重去重** | 避免记忆污染与膨胀（首轮曾沉淀 12 条噪声） |

## 3. 补漏项（源方案缺失或只写文档的能力）

1. **可离线运行**：全部标准库；FTS5 不可用时自动降级 `LIKE`；无 jieba 依赖（中文二元组分词）。
2. **可回归**：评分/反思/触发均为确定性输出；提供 72 项 pytest 与 `cli verify` 9 项自检。
3. **可回滚**：技能删除入 `.trash`；提示词保留最近 20 版；文件写入前备份并可 `rollback(token)`。
4. **并发安全**：进化单进程锁 + 陈旧锁回收（默认 30 分钟）；SQLite WAL；原子写 `os.replace`。
5. **预算护栏**：任务截止时间、工具调用上限、单任务自动进化上限、进化冷却，防无限循环。
6. **密钥安全**：轨迹与日志对 `sk-*`、`api_key/token/secret/password`、`Bearer` 做最小化脱敏。
7. **索引自愈**：`skills/index.json` 损坏时扫描磁盘重建；补丁日志留痕。
8. **失败不拖垮主流程**：执行器异常、评审器异常、抽取器异常、进化异常、轨迹写盘异常全部降级记录。

## 4. 缺陷修复清单（来自源实现与自测）

| 编号 | 位置 | 缺陷 | 修复 |
| --- | --- | --- | --- |
| B1 | 源 `opencode trigger.check()` | 查询时修改 `_last_proactive`，查询即消耗信号 | `check()` 纯只读；状态只由 `mark_checked/mark_evolved` 显式变更 |
| B2 | 源 `memory.prune` | overflow 循环反复切片 `keep_ids`，可能漏删/多删 | 收集 `kept` 后一次性 `removed.extend(kept[:overflow])` |
| B3 | 本内核 `recall` | 长文档用 Jaccard 导致相似度被稀释，第二次任务无法复用 | 温层改用**查询覆盖率** `|q∩d|/|q|`，与 bm25 加权 |
| B4 | 源 `evolver` | 无评估器仍“自动晋级”提示词（伪优化） | 无 evaluator 只写 `proposals/*.md`；有增益且过阈值才晋级 |
| B5 | 源 L1 | 未定义变量/异常逃逸导致进化中断 | 所有异常写入 `report.reasons`，`finally` 必释放锁 |
| B6 | 本内核 L1 | 按任务文本做相似度（0.55）误判不重复，导致同名技能创建失败 | 先构造 `SkillSpec`，按**技能描述**相似度 + 同名存在性判重 |
| B7 | 源蒸馏 | 整段执行输出入库，单次 12 条噪声 | `from_execution` 只沉淀成功路径/失败经验，最多 2 条 |
| B8 | 本内核 workflow | `simplified` 只标记不生效，短任务仍进强化循环 | 强化条件加入 `not observation.is_simple` |
| B9 | 源技能库 | 技能名可含路径分隔符；删除为物理删除 | 名称正则白名单；删除移动到 `.trash` |
| B10 | 源记忆 | COLD/GRAPH 写入静默丢失 | 显式映射到 WARM，并在结果中返回实际层级 |
| B11 | 源配置 | 权重/阈值非法时运行时才爆炸 | `Config.validate()` 启动即校验（负权重、阈值顺序、home 类型） |
| B12 | 源 LLM | 无 key 仍发起请求；5xx 直接失败 | 未配置不发请求；429/5xx 指数退避；错误分类为 `LLMError` |

## 5. 最终架构

```
unified_evo/
├── types.py          # 异常层次、枚举、数据契约（无跨模块循环依赖）
├── utils.py          # 分词/相似度/原子写/脱敏/时间
├── config.py         # 默认值 + YAML/JSON + 校验 + 点号访问
├── constitution.py   # 三域规则、命令/路径拦截、审计、备份回滚
├── memory.py         # Frozen / Hot / Warm(SQLite+FTS5) / 统一管理器
├── distiller.py      # 抽取 → 分类 → 质量门禁 → 双重去重 → 落库
├── scorer.py         # 八维启发式 + judge 融合
├── reflection.py     # 三阶反思
├── trigger.py        # 五维触发 + 冷却 + 纯只读查询
├── skills.py         # SKILL.md 技能库、Tier0、patch、索引重建
├── trajectory.py     # JSONL 轨迹、脱敏、轮转、Alpaca 导出
├── llm.py            # OpenAI 兼容客户端（可选增强）
├── workflow.py       # 六层闭环 + 三重护栏
├── evolver.py        # L1/L2/L3 + 锁 + 历史回滚
└── engine.py         # 装配与稳定 API
```

依赖方向严格单向：`types ← utils ← config ← (其余模块) ← engine`，不存在环形依赖。

## 6. 落地与验收

```bash
# 1) 安装到 Trae 技能目录
Copy-Item -Recurse -Force .\TREA-self-evolution "$env:USERPROFILE\.trae-cn\skills\"

# 2) 自检
python "$env:USERPROFILE\.trae-cn\skills\TREA-self-evolution\cli.py" verify --json

# 3) 回归测试
python -m pytest "$env:USERPROFILE\.trae-cn\skills\TREA-self-evolution\tests" -q
```

验收口径：

| 项 | 标准 | 实测 |
| --- | --- | --- |
| pytest | 全绿 | 72 passed |
| CLI verify | 9/9 | passed=9, failed=0 |
| 二次复用 | `reused=true` | 通过（覆盖率召回） |
| L2 无评估器 | 只产出提案 | 通过 |
| 治理拦截 | 危险命令/受保护路径拒绝 | 通过 |
| 编译 | `compileall` 无错误 | COMPILE_OK |

## 7. 明确不做（防止过度设计）

- 不内置向量数据库/embedding（离线与零依赖优先，FTS5 足够）；
- 不做多 Agent 进程编排（运行时与离线进化共用同一 Engine，锁保证互斥）；
- 不自动训练模型（L3 只导出 Alpaca 样本，训练由外部流水线负责）；
- 不引入定时守护进程（由外部调度器调用 `cli.py evolve` 即可）。
