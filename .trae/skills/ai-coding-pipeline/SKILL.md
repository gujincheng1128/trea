---
name: ai-coding-pipeline
description: |
  AI 编码流水线（融合版）。覆盖 AI 辅助编码的完整闭环：需求理解 → 代码编写（TDD/四原则） → 自我调试 →
  验收门禁（ruff/mypy/pytest） → 打包报告。单一技能入口，避免在编写、调试、验收三个技能之间反复切换。
version: "1.0.0"
license: MIT
compatibility: opencode
metadata:
  sources: >-
    m3-coding, m3-debug, m3-pipeline
  philosophy: red-green-refactor-then-gate
  python: "3.13+"
  runtime: ruff + mypy + pytest + git
---

# ai-coding-pipeline · AI 编码流水线（融合版）

> 融合自 `m3-coding` + `m3-debug` + `m3-pipeline` 三个源技能，统一“写代码 → 调试 → 测试验收 → 打包”的完整闭环，
> 避免三个技能在编码场景中反复切换。

---

## 1. 30 秒上手

```bash
# 初始化项目（如已有仓库可跳过）
python -m ai_coding_pipeline init --path ./my-project

# 编写功能（自动走 TDD 红绿重构）
python -m ai_coding_pipeline code \
  --task "读取 CSV 并按列求和" \
  --language python

# 调试（如运行失败，自动分类错误并重试）
python -m ai_coding_pipeline debug \
  --error "FileNotFoundError: data.csv" \
  --max-retries 5

# 验收门禁（ruff + mypy + pytest 覆盖率 ≥ 80%）
python -m ai_coding_pipeline accept \
  --spec acceptance.json

# 导出最终报告
python -m ai_coding_pipeline report --output ./dist/acceptance-report.md
```

---

## 2. 触发词

任一即可激活：
- `写代码`、`编程`、`实现功能`、`新建文件`、`添加功能`
- `重构`、`调试`、`bug`、`修复`、`报错`、`出错`、`失败`、`retry`、`重试`
- `测试`、`TDD`、`验收`、`代码审查`、`review`、`打包`

---

## 3. 前置条件

1. **工作目录**：已明确的代码仓库或项目文件夹（需有 `pyproject.toml`/`requirements.txt` 或可自行初始化）。
2. **依赖已安装**：`ruff`、`mypy`、`pytest` 可在 PATH 中调用；缺失时技能首次运行应自动提示安装命令。
3. **权限**：对目标目录具备读写权限；如需修改已提交代码，建议先建立 Git 分支或备份。
4. **明确目标**：用户需能回答「这段代码为哪个模块/功能服务？」（对应目标钩子原则）。

---

## 4. 内部能力模块

| 子模块 | 源技能 | 职责 |
|--------|--------|------|
| 编写引擎 | `m3-coding` | Karpathy 编程四原则（先思考、不添加未请求功能、只改必须改的、定义可验证成功标准）；TDD 红绿重构；代码评审清单 |
| 调试引擎 | `m3-debug` | 6 类错误识别（编码/路径/网络/权限/依赖/逻辑）；对应修复策略；指数退避重试（最多 10 次失败后输出诊断报告） |
| 验收引擎 | `m3-pipeline` | ruff 代码检查、mypy 类型检查、pytest 覆盖率 ≥ 80% 质量门禁；报告导出 |

---

## 5. 标准工作流（红绿重构闭环）

```
红（Red）→ 绿（Green）→ 重构（Refactor）→ 调试（如失败）→ 验收 → 交付
```

| 阶段 | 动作 | 标准 |
|------|------|------|
| ① 红（Red） | 根据用户需求，先写失败测试（pytest） | 确认测试不通过，进入下一阶段 |
| ② 绿（Green） | 编写最小可运行代码，使测试通过 | 严格遵守「只改必须改的」 |
| ③ 重构（Refactor） | 在测试绿灯前提下优化代码结构 | 运行 ruff/mypy 消除警告 |
| ④ 调试（如失败） | 触发调试引擎，分类错误 → 修复 → 重试 | 连续 10 次失败则输出诊断报告并中断 |
| ⑤ 验收 | 运行完整验收门禁（ruff + mypy + pytest 覆盖率） | 生成验收报告，判定通过/不通过 |
| ⑥ 交付 | 输出最终代码 diff、测试结果、验收报告 | 完成 |

---

## 6. 输出物

| 输出物 | 说明 |
|--------|------|
| 源代码文件 | 实现功能的代码，含必要注释与类型标注 |
| 测试用例 | pytest 测试文件，覆盖核心逻辑 |
| 验收报告 | ruff/mypy/pytest 执行结果，覆盖率统计，是否通过质量门禁 |
| 变更摘要 | 修改了哪些文件、每个改动的原因（一句一条） |
| 诊断报告（可选） | 若调试超过阈值，输出 10 次失败后的诊断报告 |

---

## 7. 质量门禁标准

| 检查项 | 工具 | 阈值 | 是否阻断 |
|--------|------|------|----------|
| 代码风格 | ruff | 无错误/警告 | 是 |
| 类型检查 | mypy | 无类型错误 | 是 |
| 单元测试 | pytest | 全部通过 | 是 |
| 测试覆盖率 | pytest --cov | ≥ 80% | 是 |

---

## 8. Python API

```python
from ai_coding_pipeline import Pipeline

p = Pipeline(project_path="./my-project")

result = p.run(
    task="读取 CSV 并按列求和",
    language="python",
    tdd=True,
    acceptance={
        "ruff": True,
        "mypy": True,
        "pytest": True,
        "coverage": 80,
    },
)

print(result.state)        # done / risk / continue / blocked
print(result.files)        # 生成/修改的文件列表
print(result.report_path)  # 验收报告路径
```

---

## 9. 什么时候不要用

- 纯文档/纯提示词任务 → 不涉及可运行代码，无需走流水线。
- 一次性探oratory 脚本、不打算维护的代码 → 可跳过验收门禁，仅编写引擎即可。
- 需要前端/移动端原生代码 → 本技能目前聚焦 Python 后端/脚本场景。

---

## 10. 安装与验证

```bash
# OpenCode 技能目录
D:\AiSof\skill\ai-coding-pipeline/

# 验证
python -m ai_coding_pipeline selftest   # 检查 ruff/mypy/pytest 是否可用
```

依赖：Python ≥ 3.13，ruff、mypy、pytest、Git。工作区默认写入当前项目目录。

---

## 11. 与其他技能的关系

| 技能 | 关系 |
|------|------|
| `m3-coding` | **编写阶段**：Karpathy 四原则 + TDD + 评审清单 |
| `m3-debug` | **调试阶段**：6 类错误分类 + 指数退避重试 |
| `m3-pipeline` | **验收阶段**：ruff/mypy/pytest 质量门禁 |
| `browser` / `opencode` / `opencode-migrate` / `report` | **独立工具**，不参与本技能融合 |
| `opencode-self-evolving-memory` | **记忆层**：流水线执行后的经验可沉淀进该记忆技能 |

---