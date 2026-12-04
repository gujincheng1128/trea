# 技能加载与路由规则

## 常驻技能（优先使用）

本项目**仅以下 5 个项目级技能作为常驻优先技能**，其他所有技能仅在触发条件满足时按需加载：

| # | 技能名 | 定位 | 物理位置 | 来源 |
|---|--------|------|----------|------|
| 1 | **xiaoxue-core** | 七层记忆 + 三层进化 + 知识蒸馏 + 八维度评分 + 宪法约束 | `.trae/skills/xiaoxue-core/`（27 文件） | 2026-11-16 从 `G:\AiSof\skill\xiaoxue-core` 注册 |
| 2 | **m3-integrated** | 自进化引擎 + 五层记忆 + 编码规范 + 调试闭环（四引擎一体化） | `.trae/skills/m3-integrated/`（37 文件） | 2026-11-16 从 `G:\AiSof\skill\m3-integrated` 注册 |
| 3 | **ai-coding-pipeline** | TDD 红绿重构 + 调试 + ruff/mypy/pytest 验收门禁 | `.trae/skills/ai-coding-pipeline/`（12 文件） | 2026-11-16 从 `G:\AiSof\skill\ai-coding-pipeline` 注册 |
| 4 | **TREA-self-evolution** | 六层闭环 + 三层飞轮进化 + 知识蒸馏 + 宪法治理 | `.trae/skills/TREA-self-evolution/`（27 文件） | 2026-11-16 从 `G:\AiSof\skill\TREA-self-evolution` 注册 |
| 5 | **model-request-retry** | 429 限流检测 + 指数退避 + 自动重试被打断的任务 | `.trae/skills/model-request-retry/`（2 文件） | 2026-11-23 新建 |

> 注册清单见 `.trae/skills/manifest.json`；常驻开关见 `.trae/skill-config.json` 的 `_pinned` 字段。

## 路由优先级

| 用户意图 | 优先技能 | 说明 |
|---------|---------|------|
| 写代码 / 编程 / 实现功能 / TDD | ai-coding-pipeline → m3-integrated | 编码场景首选 ai-coding-pipeline（有验收门禁） |
| 调试 / bug / 报错 / 重试 | ai-coding-pipeline → m3-integrated | ai-coding-pipeline 内置调试引擎 |
| 429 / 限流 / 模型请求失败 | model-request-retry | 常驻；先跑 `detect-429.ps1` 判定是否限流，再按指数退避重试 |
| 记忆 / 进化 / 反思 / SOUL / 知识蒸馏 | xiaoxue-core → TREA-self-evolution | Agent 内核场景，两者能力重叠，xiaoxue-core 侧重七层记忆，TREA 侧重三层飞轮 |
| 五层记忆 / 梦境 / 巩固 | m3-integrated | m3 专有的五层记忆 + 梦境巩固协议 |
| 六层闭环 / 三层飞轮 / 轨迹 | TREA-self-evolution | TREA 专有的自进化闭环 |
| 全链路（编码+记忆+进化） | m3-integrated | m3 四引擎一体化覆盖全链路 |
| 宪法 / 治理 / 安全 / 白名单 | xiaoxue-core 或 TREA-self-evolution | 两者都有宪法约束，xiaoxue-core 侧重工具安全，TREA 侧重治理 |

## 能力重叠提示

三个技能存在能力重叠（见 manifest.json relationship）：
- m3-integrated ⊃ ai-coding-pipeline（编码 + 调试 + 验收）
- xiaoxue-core ≈ TREA-self-evolution（Agent 内核 / 记忆 / 进化）
- 建议场景化触发而非强制分层

## 加载原则

- **默认不加载**任何非常驻技能到完整上下文
- 非常驻技能仅在用户明确触发其触发词、或当前任务确实需要该技能独有能力时才加载 SKILL.md 正文
- 如果 4 个常驻技能都能覆盖当前任务，优先用技能而不加载其他
- 保持对话简洁，避免无意义的技能切换或重复加载

## 物理位置说明（2026-11-22 巡检校正）

存在**两套技能仓库**，职责不同：

| 仓库 | 路径 | 用途 |
|------|------|------|
| ✅ **Trae 项目技能目录** | `g:\trae\xiangmu\.trae\skills\` | Trae 实际加载的技能（4 常驻全部在位） |
| ⚠️ **G:\AiSof\skill\ 技能大仓** | `G:\AiSof\skill\`（200+ 目录） | 原始来源仓库，部分技能已归档到 `_archived/`，**Trae 不直接读这个目录** |

`SKILL_LOAD_CONFIG.json`（`.openclaw/` 下）属于 OpenClaw/Claude Code 体系，**Trae 不读取此文件**，路径漂移不影响 Trae 运行。
