# -*- coding: utf-8 -*-
"""三阶反思：结果校验 → 路径归因 → 因果反事实。

刻意保持确定性输出：同一轨迹得到同样结论，便于回归测试与审计；
需要语义判断时由外部评审器（scorer.judge）补充，而不是伪造“智能”。
"""
from __future__ import annotations

from typing import List

from .config import Config
from .scorer import Scorer
from .types import Execution, Observation, Reflection, ReuseMatch


class Reflector:
    def __init__(self, config: Config, scorer: Scorer):
        self.config = config
        self.scorer = scorer
        self.quality_threshold = float(config.get("workflow.quality_threshold", 70))

    def reflect(self, observation: Observation, reuse: ReuseMatch,
                execution: Execution) -> Reflection:
        report = self.scorer.score(execution.output, observation.task)
        stage1 = self._stage1(execution, report.total)
        stage2 = self._stage2(observation, reuse, execution)
        stage3 = self._stage3(reuse, execution, report.total)
        risks = [d for d, v in report.dimensions.items() if v < 50]
        suggestions = list(report.improvements)
        if execution.error:
            suggestions.append(f"优先消除执行错误：{execution.error}")
        if not reuse.matched:
            suggestions.append("本次未命中复用，建议将成功路径沉淀为技能")
        if report.total < self.quality_threshold:
            suggestions.append(f"质量分 {report.total} 低于阈值 {self.quality_threshold}，需二次强化")
        return Reflection(report, stage1, stage2, stage3, risks, suggestions)

    # ------------------------------------------------------------------
    @staticmethod
    def _stage1(execution: Execution, score: float) -> str:
        if not execution.success:
            reason = execution.error or "未知错误"
            return f"结果校验：失败（{reason}）；可度量信号缺失，判定为不可复用轨迹。"
        measurable = []
        meta = execution.metadata or {}
        for key in ("tests_passed", "exit_code", "files_changed", "rows"):
            if key in meta:
                measurable.append(f"{key}={meta[key]}")
        signal = f"（{', '.join(measurable)}）" if measurable else "（无外部度量，仅按输出质量）"
        verdict = "通过" if score >= 60 else "存疑"
        return f"结果校验：{verdict}，质量分 {score:.1f}{signal}。"

    @staticmethod
    def _stage2(observation: Observation, reuse: ReuseMatch, execution: Execution) -> str:
        parts: List[str] = []
        if reuse.matched:
            parts.append(f"复用 {reuse.source}（匹配度 {reuse.score:.2f}）贡献了前置路径")
        if execution.tool_calls:
            parts.append(f"工具调用 {execution.tool_calls} 次，涉及 {', '.join(execution.tools_used[:4]) or '内置推理'}")
        if execution.recovered_from_error:
            parts.append("中途从错误恢复，恢复点是最有价值的路径节点")
        if execution.error:
            parts.append(f"失败归因于执行阶段：{execution.error}")
        if execution.steps:
            parts.append("关键步骤: " + " → ".join(execution.steps[:4]))
        return "路径归因：" + ("；".join(parts) if parts else "执行路径过短，无显著决策点") + "。"

    @staticmethod
    def _stage3(reuse: ReuseMatch, execution: Execution, score: float) -> str:
        if not execution.success:
            return ("因果反事实：若在执行前先校验前置条件/输入格式，"
                    "预计可避免本次失败（置信度 0.6，基于同类失败模式的经验推断）。")
        if reuse.matched:
            saved = max(1, 5 - min(5, execution.tool_calls)) if execution.tool_calls else 1
            return (f"因果反事实：若没有复用，预计多消耗约 {saved} 次工具调用，"
                    f"质量分可能下降 5-10 分（当前 {score:.1f}）。")
        return ("因果反事实：若提前沉淀同类任务技能，预计可减少 20%-40% 重复步骤，"
                "但需要先积累至少 2 次同类成功轨迹。")
