# Changelog

## [v1.0.1]

- 发布前自检 SOP 10 项全绿：补齐审计发现的 4 处缺口
- 修 mypy 真实错误：selfcheck.py report["checks"] object 迭代 attr-defined
- 【#7 日志】新增 core/logger.py：OK/INFO/WARN/FAIL 四级，stderr 隔离不污染 JSON，出站自动脱敏
- 【#8 开关】config.safety 新增 credits_confirmed(默认false)/allow_live_llm/preflight_required；llm.chat 未确认拒绝，probe 免 credits 但服从总闸
- 【#9 监控】selfcheck 新增 --doctor/--preflight；entry.py 新增 preflight 子命令；engine.doctor 暴露 safety 字段
- 【#5 测试】新增 tests/test_sop_hardening.py：日志分级/脱敏、三档安全门、preflight、doctor 共 8 项
- engine 装配可注入 logger；preflight 失败给 fixes 不静默降级

## [v1.0.0]

- 初始版本：融合 30+ 技能的自有自进化内核
- 17 个核心模块，严格单向依赖
- 补齐 v6 六大空白：打包/记忆巩固/异常恢复/知识状态机/异步分级/结构化完成判定
- 三条铁律、四态完成、双证据门禁、断点续跑、selfcheck 防复发
- 纯标准库（YAML/LLM 可选增强），shell=False，无裸 except，无硬编码路径
