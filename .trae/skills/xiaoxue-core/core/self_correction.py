"""
五大纠错方法引擎 - 来自二云进化飞轮

方法：
1. 事后复盘法 - 记录→分析→改进
2. 交叉验证法 - 多视角审视
3. 假设挑战法 - 主动质疑前提
4. 反馈闭环法 - A/B测试验证
5. 知识溯源法 - 建立置信度评估
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class CorrectionMethod(Enum):
    """纠错方法类型"""

    POST_MORTEM = "post_mortem"  # 事后复盘法
    CROSS_VALIDATE = "cross_validate"  # 交叉验证法
    CHALLENGE_ASSUMPTION = "challenge"  # 假设挑战法
    FEEDBACK_LOOP = "feedback_loop"  # 反馈闭环法
    KNOWLEDGE_TRACE = "knowledge_trace"  # 知识溯源法


@dataclass
class CorrectionResult:
    """纠错结果"""

    method: CorrectionMethod
    issues_found: List[str]
    improvements: List[str]
    confidence: float
    perspectives: Dict[str, str]


class SelfCorrectionEngine:
    """五大纠错方法引擎"""

    def __init__(self):
        self.correction_history: List[Dict] = []
        self.perspectives = ["user", "expert", "critic"]

    def correct(
        self, response: str, context: Dict = None, method: CorrectionMethod = None
    ) -> CorrectionResult:
        """执行纠错

        Args:
            response: 要纠错的响应
            context: 上下文信息
            method: 指定方法，None则自动选择

        Returns:
            CorrectionResult: 纠错结果
        """
        if method is None:
            method = self._select_method(response, context)

        if method == CorrectionMethod.POST_MORTEM:
            return self._post_mortem(response, context)
        elif method == CorrectionMethod.CROSS_VALIDATE:
            return self._cross_validate(response, context)
        elif method == CorrectionMethod.CHALLENGE_ASSUMPTION:
            return self._challenge_assumption(response, context)
        elif method == CorrectionMethod.FEEDBACK_LOOP:
            return self._feedback_loop(response, context)
        else:
            return self._knowledge_trace(response, context)

    def _select_method(self, response: str, context: Dict) -> CorrectionMethod:
        """自动选择纠错方法"""
        # 根据响应特征选择方法
        if context and context.get("important_decision"):
            return CorrectionMethod.CROSS_VALIDATE

        if "可能" in response or "应该" in response:
            return CorrectionMethod.CHALLENGE_ASSUMPTION

        if context and context.get("has_feedback"):
            return CorrectionMethod.FEEDBACK_LOOP

        if context and context.get("uncertain"):
            return CorrectionMethod.KNOWLEDGE_TRACE

        return CorrectionMethod.POST_MORTEM

    def _post_mortem(self, response: str, context: Dict) -> CorrectionResult:
        """事后复盘法 - 记录→分析→改进"""
        issues = []
        improvements = []

        # 记录阶段
        record = {
            "response": response,
            "timestamp": datetime.now().isoformat(),
            "context": context or {},
        }

        # 分析阶段
        # 检查响应完整性
        if not response or len(response) < 10:
            issues.append("响应过短或为空")
            improvements.append("提供更完整的回答")

        # 检查逻辑连贯性
        if "但是" in response and "因此" not in response:
            issues.append("可能存在逻辑断层")
            improvements.append("加强因果推理链")

        # 检查不确定性表达
        uncertainty_markers = ["可能", "大概", "也许", "应该"]
        uncertainty_count = sum(1 for m in uncertainty_markers if m in response)
        if uncertainty_count > 3:
            issues.append(f"不确定性表达过多({uncertainty_count}处)")
            improvements.append("提供更确定的结论或明确标注不确定性来源")

        # 改进阶段
        if not issues:
            improvements.append("保持当前响应质量")

        confidence = max(0.1, 1.0 - len(issues) * 0.2)

        return CorrectionResult(
            method=CorrectionMethod.POST_MORTEM,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"analysis": "事后复盘完成"},
        )

    def _cross_validate(self, response: str, context: Dict) -> CorrectionResult:
        """交叉验证法 - 多视角审视"""
        perspectives = {}
        issues = []
        improvements = []

        # 用户视角
        user_view = self._user_perspective(response, context)
        perspectives["user"] = user_view

        # 专家视角
        expert_view = self._expert_perspective(response, context)
        perspectives["expert"] = expert_view

        # 批评者视角
        critic_view = self._critic_perspective(response, context)
        perspectives["critic"] = critic_view

        # 综合分析
        all_views = [user_view, expert_view, critic_view]
        negative_count = sum(1 for v in all_views if "问题" in v or "不足" in v)

        if negative_count >= 2:
            issues.append("多视角交叉验证发现问题")
            improvements.append("根据多视角反馈改进响应")

        confidence = 1.0 - negative_count * 0.25

        return CorrectionResult(
            method=CorrectionMethod.CROSS_VALIDATE,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives=perspectives,
        )

    def _user_perspective(self, response: str, context: Dict) -> str:
        """用户视角审视"""
        if len(response) > 500:
            return "响应较长，可能影响阅读体验"
        if "例如" in response or "比如" in response:
            return "包含实例，易于理解"
        return "响应结构清晰"

    def _expert_perspective(self, response: str, context: Dict) -> str:
        """专家视角审视"""
        technical_terms = ["算法", "架构", "优化", "性能", "安全"]
        term_count = sum(1 for t in technical_terms if t in response)

        if term_count >= 2:
            return "技术深度足够"
        return "可增加技术深度"

    def _critic_perspective(self, response: str, context: Dict) -> str:
        """批评者视角审视"""
        if "可能" in response and "但是" not in response:
            return "缺少对立观点分析"
        if "建议" in response:
            return "提供了可执行建议"
        return "批判性分析一般"

    def _challenge_assumption(self, response: str, context: Dict) -> CorrectionResult:
        """假设挑战法 - 主动质疑前提"""
        issues = []
        improvements = []
        assumptions = []

        # 提取假设
        assumption_markers = ["假设", "如果", "认为", "以为", "应该"]
        for marker in assumption_markers:
            if marker in response:
                # 简单提取假设
                assumptions.append(f"检测到假设标记: {marker}")

        # 挑战假设
        for assumption in assumptions:
            issues.append(f"需要验证: {assumption}")
            improvements.append("提供假设验证依据或替代假设")

        confidence = 0.8 if not assumptions else 0.6

        return CorrectionResult(
            method=CorrectionMethod.CHALLENGE_ASSUMPTION,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"assumptions": assumptions},
        )

    def _feedback_loop(self, response: str, context: Dict) -> CorrectionResult:
        """反馈闭环法 - A/B测试验证"""
        issues = []
        improvements = []

        feedback = context.get("feedback", {}) if context else {}

        if feedback.get("positive"):
            improvements.append("保持当前策略")
            confidence = 0.9
        elif feedback.get("negative"):
            issues.append("收到负面反馈")
            improvements.append("根据反馈调整策略")
            confidence = 0.5
        else:
            improvements.append("等待更多反馈数据")
            confidence = 0.7

        return CorrectionResult(
            method=CorrectionMethod.FEEDBACK_LOOP,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"feedback": str(feedback)},
        )

    def _knowledge_trace(self, response: str, context: Dict) -> CorrectionResult:
        """知识溯源法 - 建立置信度评估"""
        issues = []
        improvements = []
        sources = []

        # 检查知识来源标注
        source_markers = ["根据", "来源", "参考", "引用"]
        has_source = any(marker in response for marker in source_markers)

        if not has_source:
            issues.append("缺少知识来源标注")
            improvements.append("添加信息来源或置信度标注")

        # 评估置信度
        confidence_markers = {
            "高置信": ["确定", "肯定", "必然"],
            "中置信": ["可能", "通常", "一般"],
            "低置信": ["也许", "或许", "可能"],
        }

        for level, markers in confidence_markers.items():
            for marker in markers:
                if marker in response:
                    sources.append(f"{level}: {marker}")

        confidence = 0.8 if has_source else 0.6

        return CorrectionResult(
            method=CorrectionMethod.KNOWLEDGE_TRACE,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"sources": sources},
        )

    def get_correction_stats(self) -> Dict:
        """获取纠错统计"""
        if not self.correction_history:
            return {"total": 0}

        method_counts = {}
        for record in self.correction_history:
            method = record.get("method", "unknown")
            method_counts[method] = method_counts.get(method, 0) + 1

        return {"total": len(self.correction_history), "by_method": method_counts}


# 便捷函数
def correct_response(response: str, context: Dict = None) -> CorrectionResult:
    """纠错响应的便捷函数"""
    engine = SelfCorrectionEngine()
    return engine.correct(response, context)


if __name__ == "__main__":
    # 测试
    engine = SelfCorrectionEngine()

    test_responses = [
        "这个代码可能有bug，应该检查一下。",
        "根据官方文档，这个方法是正确的。",
        "如果假设用户已经登录，那么可以直接访问。",
    ]

    for response in test_responses:
        result = engine.correct(response)
        print(f"\n响应: {response[:30]}...")
        print(f"方法: {result.method.value}")
        print(f"问题: {result.issues_found}")
        print(f"改进: {result.improvements}")
        print(f"置信度: {result.confidence}")
