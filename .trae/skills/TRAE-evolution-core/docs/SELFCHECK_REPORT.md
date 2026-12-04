# longer-evo-core 发布前自检报告

> 执行日期：2026-11-17 · 版本：v1.0.0 → **v1.0.1** · 依据：`技能发布前自检SOP.md`（10 项）
> 结论：**10/10 通过，发布就绪**。审计中发现并修复 4 处缺口（详见文末）。

## 10 项检查结果

| # | 项目 | 结果 | 实证 |
|---|------|------|------|
| 1 | 正向/边界/异常自测 | ✅ | `pytest 64 passed`（原 57 + 新增 8 SOP 加固，另修正版本断言 1 处）；`selfcheck --doctor --preflight` failed=0 |
| 2 | Lint/格式化/类型检查 | ✅ | `py_compile` 25 文件 OK；`mypy core scripts` **Success: no issues in 21 files**；flake8/black 未安装 → 用 selfcheck 静态门禁替代（SOP 允许） |
| 3 | 清理密钥/调试代码 | ✅ | grep 全库：仅测试用假密钥样本（脱敏用例），无真实值硬编码；无 `breakpoint/pdb`；缓存 Move 归档至 G 盘未删除 |
| 4 | 补注释/文档/示例 | ✅ | SKILL.md 含版本/路由/CLI+API 示例/安全开关表/故障边界；18→19 模块 docstring 齐；新增 safety 配置说明与 preflight 用法 |
| 5 | 单元测试（有条件） | ✅ | `tests/` 4 文件 64 项全绿；新增 `test_sop_hardening.py` 覆盖日志分级/脱敏、三档安全门、preflight、doctor |
| 6 | 提交 + CI | ✅ | 本地非 git 仓库 → 按 SOP 用「版本 1.0.1 + changelog + 源码快照」替代锁版（见安装归档节） |
| 7 | 日志/错误处理 | ✅ | 新增 `core/logger.py` OK/INFO/WARN/FAIL 四级，stderr 隔离不污染 JSON，出站脱敏；全库无裸 except / `except Exception: pass` / `shell=True`（selfcheck 门禁确认 clean） |
| 8 | 灰度/功能开关 | ✅ | `config.safety` 新增 `credits_confirmed`(默认false)/`allow_live_llm`/`preflight_required`；实测未确认时 `llm.chat` 被拒；probe 免 credits 但服从总闸 |
| 9 | 上线后监控 | ✅ | `selfcheck --doctor --preflight` 健康检查入口 + `entry.py preflight` + `engine.doctor()` 暴露 safety；幂等只读可定时轮询 |
| 10 | 收集反馈，迭代优化 | ✅ | 本轮审计反馈 → 4 处缺口 → 代码+测试+文档闭环 → 版本 v1.0.0→v1.0.1；工作日志已记录 |

## 审计发现并修复的 4 处缺口

1. **mypy 真实错误（第2项）**：`selfcheck.py` 报告字典标注为 `Dict[str,object]`，遍历/取值为 object 触发 attr-defined / call-overload。改为 `Dict[str,Any]`（异构报告字典的正确标注），移除所有 `type: ignore`。
2. **日志分级缺失（第7项）**：原仅有 selfcheck 的 OK/FAIL 文本，无统一日志抽象。新增 `core/logger.py` 四级日志器，注入 Engine，出站自动脱敏。
3. **高风险硬开关缺失（第8项）**：原 LLM 仅「无 key 不发请求」，无积分/高风险动作确认门。新增 `safety` 配置块 + `_guard_live()` 前置拦截，默认拒绝。
4. **监控入口缺失（第9项）**：`selfcheck` 无 `--doctor/--preflight`，`entry.py` 无 preflight 命令。两者补齐，`doctor()` 暴露安全状态。

另修复测试脆弱性：4 处硬编码 `"1.0.0"` 断言改为从 `__version__` 动态读取，避免后续升版本反复失败。

## 关键实证输出

```
mypy     : Success: no issues found in 21 source files
pytest   : 64 passed in 10.98s
py_compile: COMPILE_OK 25
selfcheck: failed=0  (version/changelog/forbidden/module_count/safety_gate/tests_present 全 OK)
preflight: ok=True exit=0 safety={allow_live_llm: True, credits_confirmed: False}
chat gate: BLOCKED - credits not confirmed
log stderr: [OK] preflight passed   (stdout 未被污染)
```

## 安装与归档

- 源：`G:\AiSof\skill\longer-evo-core`（29 文件，零缓存）
- 安装：`G:\AiSof\WorkBuddy\.workbuddy\skills\longer-evo-core`
- 快照：`G:\AiSof\WorkBuddy\.workbuddy\_backups\`（v1.0.1 发布快照）
- 缓存归档：`G:\AiSof\WorkBuddy\.workbuddy\_backups\longer-evo-core_artifacts_v1.0.1_20261117\`（未删除）
