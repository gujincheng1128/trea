"""
三阶反思协议 - 结果校验 → 路径归因 → 因果反事实

第一阶: 结果校验 - 执行结果是否符合预期
第二阶: 路径归因 - 成功/失败的关键决策点
第三阶: 因果反事实 - 如果选择其他方案会怎样
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class ReflectionStage(Enum):
    """反思阶段"""

    RESULT_VALIDATION = "result_validation"  # 第一阶：结果校验
    PATH_ATTRIBUTION = "path_attribution"  # 第二阶：路径归因
    COUNTERFACTUAL = "counterfactual"  # 第三阶：因果反事实


class ReflectionOutcome(Enum):
    """反思结果"""

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILURE = "failure"
    UNCERTAIN = "uncertain"


@dataclass
class ReflectionResult:
    """反思结果"""

    stage: ReflectionStage
    outcome: ReflectionOutcome
    analysis: str
    key_findings: List[str]
    improvements: List[str]
    confidence: float


class Reflection:
    """三阶反思系统"""

    def __init__(self, base_path: str = None):
        """初始化反思系统

        Args:
            base_path: 工作区目录, 反思历史将持久化到 {base_path}/reflection_history.json
                       默认探测 D:/AiSof/Dumate/工作区, 回退到当前目录
        """
        if base_path is None:
            # 延迟导入，避免循环依赖；优先使用统一配置路径
            from . import get_base_path
            base_path = get_base_path()
        candidates = [base_path, os.getcwd()]
        for c in candidates:
            if Path(c).exists():
                base_path = c
                break
        if base_path is None:
            base_path = os.getcwd()
        self.base_path = Path(base_path)
        self.history_file = self.base_path / "reflection_history.json"
        self.reflection_history: List[Dict] = self._load_history()

    def reflect(
        self, task: str, execution_path: List[Dict], result: Dict, expected: Dict = None
    ) -> Dict[str, ReflectionResult]:
        """执行三阶反思

        Args:
            task: 任务描述
            execution_path: 执行路径（步骤列表）
            result: 实际结果
            expected: 预期结果

        Returns:
            三阶反思结果
        """
        # 第一阶：结果校验
        stage1 = self._validate_result(result, expected)

        # 第二阶：路径归因
        stage2 = self._attribute_path(execution_path, result, stage1.outcome)

        # 第三阶：因果反事实
        stage3 = self._counterfactual_analysis(task, execution_path, result)

        # 记录反思历史
        self._record_reflection(task, stage1, stage2, stage3)

        return {"stage1": stage1, "stage2": stage2, "stage3": stage3}

    def _validate_result(self, result: Dict, expected: Dict = None) -> ReflectionResult:
        """第一阶：结果校验

        检查：
        - 是否完成？
        - 质量如何？
        - 有无遗漏？
        """
        findings = []
        improvements = []

        # 检查完成度
        completed = result.get("completed", False)
        if completed:
            findings.append("任务已完成")
        else:
            findings.append("任务未完成")
            improvements.append("检查阻碍因素")

        # 检查质量
        quality = result.get("quality", "unknown")
        if quality in ["high", "good"]:
            findings.append(f"质量评估: {quality}")
        elif quality in ["low", "poor"]:
            findings.append(f"质量评估: {quality}")
            improvements.append("提升执行质量")

        # 检查错误
        errors = result.get("errors", [])
        if errors:
            findings.append(f"发现 {len(errors)} 个错误")
            improvements.append("修复发现的错误")

        # 确定结果
        if completed and quality in ["high", "good"] and not errors:
            outcome = ReflectionOutcome.SUCCESS
            confidence = 0.9
        elif completed and not errors:
            outcome = ReflectionOutcome.PARTIAL
            confidence = 0.7
        elif errors:
            outcome = ReflectionOutcome.FAILURE
            confidence = 0.5
        else:
            outcome = ReflectionOutcome.UNCERTAIN
            confidence = 0.3

        return ReflectionResult(
            stage=ReflectionStage.RESULT_VALIDATION,
            outcome=outcome,
            analysis=f"结果校验: {'成功' if outcome == ReflectionOutcome.SUCCESS else '需要改进'}",
            key_findings=findings,
            improvements=improvements,
            confidence=confidence,
        )

    def _attribute_path(
        self, execution_path: List[Dict], result: Dict, outcome: ReflectionOutcome
    ) -> ReflectionResult:
        """第二阶：路径归因

        分析：
        - 哪些步骤有效？
        - 哪些步骤多余？
        - 哪些步骤可优化？
        """
        findings = []
        improvements = []

        effective_steps = []
        redundant_steps = []
        optimizable_steps = []

        for i, step in enumerate(execution_path):
            step_result = step.get("result", {})
            step_time = step.get("duration", 0)

            # 判断步骤有效性
            if step_result.get("success"):
                effective_steps.append(i)
                if step_time > 5:  # 超过5秒认为可优化
                    optimizable_steps.append(i)
            else:
                if step.get("necessary", True):
                    findings.append(f"步骤 {i + 1} 失败但必要")
                else:
                    redundant_steps.append(i)

        # 归因分析
        if effective_steps:
            findings.append(f"有效步骤: {len(effective_steps)}/{len(execution_path)}")

        if redundant_steps:
            findings.append(f"冗余步骤: {len(redundant_steps)} 个")
            improvements.append("移除冗余步骤以提升效率")

        if optimizable_steps:
            findings.append(f"可优化步骤: {len(optimizable_steps)} 个")
            improvements.append("优化耗时较长的步骤")

        # 关键决策点
        if outcome == ReflectionOutcome.SUCCESS:
            findings.append("路径选择正确")
        elif outcome == ReflectionOutcome.FAILURE:
            # 找到失败点
            for i, step in enumerate(execution_path):
                if not step.get("result", {}).get("success"):
                    findings.append(f"失败点: 步骤 {i + 1}")
                    improvements.append(f"改进步骤 {i + 1} 的执行策略")
                    break

        return ReflectionResult(
            stage=ReflectionStage.PATH_ATTRIBUTION,
            outcome=outcome,
            analysis=f"路径归因: {len(effective_steps)} 有效, {len(redundant_steps)} 冗余",
            key_findings=findings,
            improvements=improvements,
            confidence=0.8,
        )

    def _counterfactual_analysis(
        self, task: str, execution_path: List[Dict], result: Dict
    ) -> ReflectionResult:
        """第三阶：因果反事实

        思考：
        - 如果选择方案B，结果会更好吗？
        - 如果跳过某步骤，会失败吗？
        - 如果改变参数，效果会提升吗？
        """
        findings = []
        improvements = []

        # 分析替代方案
        alternatives = result.get("alternatives_considered", [])
        if alternatives:
            findings.append(f"考虑了 {len(alternatives)} 个替代方案")

            # 比较替代方案
            for alt in alternatives:
                if alt.get("potentially_better"):
                    findings.append(f"替代方案 '{alt.get('name')}' 可能更好")
                    improvements.append(f"考虑尝试: {alt.get('name')}")

        # 关键步骤分析
        critical_steps = []
        for i, step in enumerate(execution_path):
            if step.get("critical", False):
                critical_steps.append(i)

        if critical_steps:
            findings.append(f"关键步骤: {len(critical_steps)} 个")
            # 反事实思考
            for i in critical_steps[:3]:  # 最多分析3个
                step = execution_path[i]
                findings.append(
                    f"如果跳过步骤 {i + 1}，可能导致: {step.get('skip_consequence', '未知')}"
                )

        # 参数敏感性分析
        params = result.get("parameters", {})
        if params:
            sensitive_params = [
                k for k, v in params.items()
                if isinstance(v, dict) and v.get("sensitive", False)
            ]
            if sensitive_params:
                findings.append(f"敏感参数: {', '.join(sensitive_params)}")
                improvements.append("优化敏感参数的取值")

        # 确定结果
        if findings:
            outcome = ReflectionOutcome.PARTIAL
            confidence = 0.6
        else:
            outcome = ReflectionOutcome.UNCERTAIN
            confidence = 0.4

        return ReflectionResult(
            stage=ReflectionStage.COUNTERFACTUAL,
            outcome=outcome,
            analysis="因果反事实分析完成",
            key_findings=findings,
            improvements=improvements,
            confidence=confidence,
        )

    def _record_reflection(
        self,
        task: str,
        stage1: ReflectionResult,
        stage2: ReflectionResult,
        stage3: ReflectionResult,
    ):
        """记录反思历史"""
        record = {
            "timestamp": datetime.now().isoformat(),
            "task": task,
            "stages": {
                "result_validation": {
                    "outcome": stage1.outcome.value,
                    "findings": stage1.key_findings,
                },
                "path_attribution": {
                    "outcome": stage2.outcome.value,
                    "findings": stage2.key_findings,
                },
                "counterfactual": {
                    "outcome": stage3.outcome.value,
                    "findings": stage3.key_findings,
                },
            },
            "improvements": list(
                set(stage1.improvements + stage2.improvements + stage3.improvements)
            ),
        }

        self.reflection_history.append(record)
        self._save_history()

    def _load_history(self) -> List[Dict]:
        """从持久化文件加载反思历史 (跨进程保留)"""
        if not self.history_file.exists():
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            # 文件损坏时不致命, 返回空历史
            return []

    def _save_history(self):
        """将反思历史原子落盘到 JSON 文件 (跨进程保留)"""
        try:
            self.base_path.mkdir(parents=True, exist_ok=True)
            tmp = self.history_file.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.reflection_history, f, ensure_ascii=False, indent=2)
            # 原子替换, 避免写一半被并发读取
            os.replace(tmp, self.history_file)
        except Exception:
            # 持久化失败不影响主流程
            pass

    def get_improvements(self) -> List[str]:
        """获取所有改进建议"""
        all_improvements = []
        for record in self.reflection_history:
            all_improvements.extend(record.get("improvements", []))
        return list(set(all_improvements))

    def get_patterns(self) -> Dict:
        """获取反思模式统计"""
        if not self.reflection_history:
            return {}

        success_count = sum(
            1
            for r in self.reflection_history
            if r["stages"]["result_validation"]["outcome"] == "success"
        )

        return {
            "total_reflections": len(self.reflection_history),
            "success_rate": success_count / len(self.reflection_history),
            "common_improvements": self._get_common_improvements(),
        }

    def _get_common_improvements(self) -> List[str]:
        """获取常见改进建议"""
        improvement_freq = {}

        for record in self.reflection_history:
            for imp in record.get("improvements", []):
                improvement_freq[imp] = improvement_freq.get(imp, 0) + 1

        # 返回频率最高的改进建议
        sorted_improvements = sorted(
            improvement_freq.items(), key=lambda x: x[1], reverse=True
        )

        return [imp for imp, freq in sorted_improvements[:5]]


# 便捷函数
def reflect_on_task(
    task: str, execution_path: List[Dict], result: Dict, expected: Dict = None
) -> Dict[str, ReflectionResult]:
    """反思任务的便捷函数"""
    reflection = Reflection()
    return reflection.reflect(task, execution_path, result, expected)


if __name__ == "__main__":
    # 测试
    reflection = Reflection()

    # 模拟执行路径
    execution_path = [
        {"step": "分析需求", "result": {"success": True}, "duration": 1},
        {"step": "设计方案", "result": {"success": True}, "duration": 2},
        {"step": "执行实现", "result": {"success": True}, "duration": 5},
        {"step": "测试验证", "result": {"success": True}, "duration": 3},
    ]

    result = {
        "completed": True,
        "quality": "high",
        "errors": [],
        "alternatives_considered": [{"name": "方案B", "potentially_better": True}],
    }

    # 执行反思
    results = reflection.reflect("创建Python脚本", execution_path, result)

    for stage_name, stage_result in results.items():
        print(f"\n{stage_name}:")
        print(f"  结果: {stage_result.outcome.value}")
        print(f"  发现: {stage_result.key_findings}")
        print(f"  改进: {stage_result.improvements}")
