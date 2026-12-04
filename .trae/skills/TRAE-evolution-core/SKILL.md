---
name: TRAE-evolution-core
description: 龙儿自有的自进化内核。六层闭环+证据门控+四态完成判定+四层记忆(DCP巩固)+真GEPA遗传优化+4通道打包。用于需要"做事可验证、沉淀可回滚、失败可续跑、进化可解释"的复杂长任务。触发词：自进化、闭环、验收门、进化内核、断点续跑、GEPA优化、打包发布、记忆巩固。
version: 1.0.1
---

# 龙儿进化内核 longer-evo-core v1.0.1

> 融合 30+ 技能去重补漏的自有内核。核心信念：**把做过的事写下来之前，先证明做对了。**

## 三条铁律（不可覆盖）

1. **未验收，不沉淀** — 只有 gate 判定 DONE 才允许写入长期记忆；RISK 只进 HOT。
2. **预算内循环** — 轮数 / 工具调用 / 运行时长任一超限即 BLOCKED。
3. **补丁可回滚** — 任何技能修改留版本与证据，`rollback()` 永远可用，历史不可变。

## 何时使用

- 复杂多步骤任务，需要中途可恢复、结果可验收
- 需要长期记忆 + 定期巩固 + 知识验证状态管理
- 需要可解释的提示词进化（GEPA）与技能库版本管理
- 需要把 Python 项目打包为独立产物（4 通道）
- 需要 LLM 免费端点优先 + 健康探测 + 自动降级

## 快速开始（CLI）

```bash
# 健康报告
python scripts/entry.py doctor

# 验收门（criteria 为 JSON 文件）
python scripts/entry.py verify --criteria criteria.json

# 六层闭环（execute 由宿主注入，CLI 用占位执行器演示）
python scripts/entry.py run --task "重构登录模块" --criteria '[{"type":"text_matches","spec":"OK"}]'

# GEPA 提示词进化
python scripts/entry.py evolve --prompt "你是一个严谨的审查员"

# DCP 梦境巩固 / 宪法风险检查 / 打包
python scripts/entry.py dream
python scripts/entry.py guard --text "rm -rf /"
python scripts/entry.py pack --source app.py --output dist

# 源码级防复发自检 / 环境 preflight 门禁
python scripts/entry.py check
python scripts/entry.py preflight
python scripts/selfcheck.py --doctor --preflight   # SOP 健康检查入口
```

## Python API

```python
from core import Engine, Config

engine = Engine("./workspace", Config())
result = engine.run_task(
    task="修复登录 bug",
    criteria=[{"type": "text_matches", "spec": "pass"}],
    execute=lambda task: "tests pass",
)
print(result.state.value, result.exit_code if hasattr(result, "exit_code") else result.score)
```

## 模块地图（依赖单向：types ← utils ← config ← 能力层 ← engine）

| 模块 | 职责 | 融合来源 |
|------|------|---------|
| types.py | 数据契约/异常层次/枚举（四态/五级风险/知识五态） | agent-loop + mirage + huxia |
| utils.py | 原子写/脱敏/分词/Jaccard/TF-IDF/复杂度分级 | xiaoxue + yanzi |
| config.py | 默认值+YAML/JSON+校验+点号访问 | TREA |
| memory.py | 四层记忆+RLock+DCP五步巩固+三维衰减+FTS5降级 | m3 + eris + huxia |
| gate.py | 验收门7种条件+四档退出码+双证据 | opencode-self-evolution |
| scorer.py | 八维评分+评审器0.6/0.4融合 | TREA + xiaoxue |
| trigger.py | 五维加权+主信号保底+归一化+冷却+latch+纯只读check | yun + xiaoxue |
| distiller.py | 五分类+双重去重+质量门禁(40)+知识状态机 | xiaoxue + huxia |
| constitution.py | 三域规则+五级风险+命令/路径拦截+审计+guarded_write/rollback | TREA + mirage |
| skills.py | Tier0-3渐进加载+patch/promote/rollback+索引自愈 | yanzi + opencode |
| trajectory.py | JSONL+脱敏+轮转+Alpaca导出 | TREA |
| llm.py | OpenAI兼容+免费端点优先+429/5xx退避+无key不发请求 | llm-api-tester + NIM |
| errors.py | EROS六类错误恢复+指数退避+熔断 | yun |
| evolver.py | 真GEPA遗传(种群/交叉/变异/收敛)+L1-L4飞轮 | yanzi + hermes |
| packaging.py | 4通道打包(bytecode/JIT/Nuitka/PyInstaller) | opencode-evolution-core |
| workflow.py | 六阶段闭环+断点续跑+预算护栏+短任务简化 | shortvideo + agent-loop |
| logger.py | OK/INFO/WARN/FAIL 四级日志+stderr隔离+脱敏 | 发布SOP#7 |
| engine.py | 稳定API装配 + doctor监控 + preflight安全门 | 自有 |

## 与旧方案 v6.0 的差异（增强点）

- 补齐**打包策略**（v6 空白）— packaging.py 4 通道
- 补齐**记忆巩固算法**（v6 仅四字）— DCP REPLAY→FILTER→LINK→COMPRESS→SURFACE
- 补齐**结构化异常恢复**（v6 仅异常层次一行）— EROS 六类 + 熔断
- 补齐**知识验证状态机**（v6 仅技能 patch）— 5 态 + 流转白名单 + verification_score
- 补齐**异步/分级加载**（v6 同步）— Tier0-3 + 双 Agent 可选钩子
- 增强**完成判定**（v6 二值 gate）— 四态 + 双证据 + 四档退出码
- 增强**断点续跑**（v6 无）— pipeline_state.json schema v2 原子落盘
- 增强**防复发**（v6 无）— selfcheck.py 源码级门禁

## 能力边界（明确不做什么）

- `command` 类型验收门是**校验命令**，不是沙箱；危险命令由 constitution 拦截，但不提供进程隔离。
- 本地 GPU 为 G610 1G，**不做本地模型训练**；L4 只导出 Alpaca 数据供外部训练。
- 无 key 时不发 LLM 请求；免费端点需联网验活，沙箱代理可能 502。
- 记忆检索为词面/二元组级别，语义检索需接外部向量库（可选 provider）。

## 安全开关（SOP #8，默认拒绝）

`config.yaml` 的 `safety:` 块：

| 键 | 默认 | 作用 |
|----|------|------|
| `credits_confirmed` | `false` | 耗积分的 `llm.chat()` 前置门；未置 true 直接拒绝 |
| `allow_live_llm` | `true` | 总闸；false 时 `probe()`/`chat()` 全部拒绝（含健康检查） |
| `preflight_required` | `true` | 配置/环境不满足时 FAIL 并给修复指引，不静默降级 |

健康检查 `probe()` 免 `credits_confirmed`（监控空闲时仍可用），但服从 `allow_live_llm` 总闸。

## 验收标准

1. `python scripts/selfcheck.py --doctor --preflight` → failed=0
2. `python -m pytest tests -q` 全绿（含边界/异常/并发/SOP加固）
3. 未验收不沉淀：RISK 只进 HOT，DONE 才进 COLD
4. 危险命令 100% 被拒并留审计
5. 密钥脱敏 100%
6. rollback 永远可用，历史不可变
7. 未确认 credits 时不出站 LLM 请求；preflight 失败给出 fixes
