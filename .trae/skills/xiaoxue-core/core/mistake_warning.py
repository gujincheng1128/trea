"""
七大误区预警系统 - 来自二云进化飞轮

误区：
1. 纠错过度 - 修复频率过高
2. 归因错误 - 因果词误用
3. 只纠不改 - 有分析无行动
4. 纠错真空 - 无人跟进
5. 过度自信 - 置信度持续过高
6. 纠错恐惧 - 回避负面反馈
7. 碎片化纠错 - 缺乏系统性
"""

from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum


class MistakeType(Enum):
    """误区类型"""

    OVER_CORRECTION = "over_correction"  # 纠错过度
    ATTRIBUTION_ERROR = "attribution_error"  # 归因错误
    NO_ACTION = "no_action"  # 只纠不改
    CORRECTION_VACUUM = "correction_vacuum"  # 纠错真空
    OVER_CONFIDENCE = "over_confidence"  # 过度自信
    CORRECTION_FEAR = "correction_fear"  # 纠错恐惧
    FRAGMENTED = "fragmented"  # 碎片化纠错


@dataclass
class WarningRule:
    """预警规则"""

    mistake_type: MistakeType
    threshold: float
    period: str
    severity: str  # low, medium, high
    description: str
    action: str


@dataclass
class WarningResult:
    """预警结果"""

    mistake_type: MistakeType
    severity: str
    message: str
    suggestion: str
    triggered_at: str


class MistakeWarningSystem:
    """七大误区预警系统"""

    def __init__(self):
        # 预警规则
        self.rules: Dict[MistakeType, WarningRule] = {
            MistakeType.OVER_CORRECTION: WarningRule(
                mistake_type=MistakeType.OVER_CORRECTION,
                threshold=5,  # 1小时内超过5次
                period="1h",
                severity="high",
                description="纠错频率过高，可能陷入过度纠错",
                action="暂停纠错，进入观察模式",
            ),
            MistakeType.ATTRIBUTION_ERROR: WarningRule(
                mistake_type=MistakeType.ATTRIBUTION_ERROR,
                threshold=3,  # 因果词误用超过3次
                period="session",
                severity="medium",
                description="因果词误用，可能存在归因错误",
                action="标记相关性，区分因果关系",
            ),
            MistakeType.NO_ACTION: WarningRule(
                mistake_type=MistakeType.NO_ACTION,
                threshold=1,  # 有分析无行动
                period="task",
                severity="high",
                description="有分析无行动，只纠不改",
                action="触发执行检查，强制生成行动项",
            ),
            MistakeType.CORRECTION_VACUUM: WarningRule(
                mistake_type=MistakeType.CORRECTION_VACUUM,
                threshold=1,  # 无人跟进
                period="task",
                severity="medium",
                description="纠错后无人跟进",
                action="分配责任人，建立闭环",
            ),
            MistakeType.OVER_CONFIDENCE: WarningRule(
                mistake_type=MistakeType.OVER_CONFIDENCE,
                threshold=0.95,  # 置信度持续超过95%
                period="5_responses",
                severity="medium",
                description="置信度持续过高，可能过度自信",
                action="引入不确定性标记，重新评估",
            ),
            MistakeType.CORRECTION_FEAR: WarningRule(
                mistake_type=MistakeType.CORRECTION_FEAR,
                threshold=1,  # 回避负面反馈
                period="session",
                severity="high",
                description="回避负面反馈，存在纠错恐惧",
                action="心理安全感提示，鼓励接受反馈",
            ),
            MistakeType.FRAGMENTED: WarningRule(
                mistake_type=MistakeType.FRAGMENTED,
                threshold=3,  # 连续3次碎片化纠错
                period="session",
                severity="medium",
                description="缺乏系统性，碎片化纠错",
                action="触发全局视角分析",
            ),
        }

        # 历史记录
        self.correction_history: List[Dict] = []
        self.warning_history: List[WarningResult] = []

        # 状态追踪
        self.recent_corrections: List[datetime] = []
        self.recent_confidence: List[float] = []

    def check(self, context: Dict) -> List[WarningResult]:
        """检查是否触发预警

        Args:
            context: 当前上下文
                - correction_count: 纠错次数
                - causal_words: 因果词使用情况
                - has_action: 是否有行动
                - has_followup: 是否有跟进
                - confidence: 置信度
                - feedback_avoidance: 是否回避反馈

        Returns:
            触发的预警列表
        """
        warnings = []
        now = datetime.now()

        # 更新状态
        self.correction_history.append(
            {"timestamp": now.isoformat(), "context": context}
        )

        if "confidence" in context:
            self.recent_confidence.append(context["confidence"])
            if len(self.recent_confidence) > 10:
                self.recent_confidence = self.recent_confidence[-10:]

        # 检查各项误区

        # 1. 纠错过度
        if self._check_over_correction(now):
            warnings.append(self._create_warning(MistakeType.OVER_CORRECTION))

        # 2. 归因错误
        if (
            context.get("causal_words", 0)
            >= self.rules[MistakeType.ATTRIBUTION_ERROR].threshold
        ):
            warnings.append(self._create_warning(MistakeType.ATTRIBUTION_ERROR))

        # 3. 只纠不改
        if context.get("has_analysis") and not context.get("has_action"):
            warnings.append(self._create_warning(MistakeType.NO_ACTION))

        # 4. 纠错真空
        if context.get("has_correction") and not context.get("has_followup"):
            warnings.append(self._create_warning(MistakeType.CORRECTION_VACUUM))

        # 5. 过度自信
        if self._check_over_confidence():
            warnings.append(self._create_warning(MistakeType.OVER_CONFIDENCE))

        # 6. 纠错恐惧
        if context.get("feedback_avoidance"):
            warnings.append(self._create_warning(MistakeType.CORRECTION_FEAR))

        # 7. 碎片化纠错
        if (
            context.get("fragmented_count", 0)
            >= self.rules[MistakeType.FRAGMENTED].threshold
        ):
            warnings.append(self._create_warning(MistakeType.FRAGMENTED))

        # 记录预警
        self.warning_history.extend(warnings)

        return warnings

    def _check_over_correction(self, now: datetime) -> bool:
        """检查纠错过度"""
        one_hour_ago = now - timedelta(hours=1)
        recent_count = sum(1 for t in self.recent_corrections if t > one_hour_ago)
        return recent_count >= self.rules[MistakeType.OVER_CORRECTION].threshold

    def _check_over_confidence(self) -> bool:
        """检查过度自信"""
        if len(self.recent_confidence) < 5:
            return False

        recent_5 = self.recent_confidence[-5:]
        avg_confidence = sum(recent_5) / len(recent_5)
        return avg_confidence >= self.rules[MistakeType.OVER_CONFIDENCE].threshold

    def _create_warning(self, mistake_type: MistakeType) -> WarningResult:
        """创建预警结果"""
        rule = self.rules[mistake_type]
        return WarningResult(
            mistake_type=mistake_type,
            severity=rule.severity,
            message=rule.description,
            suggestion=rule.action,
            triggered_at=datetime.now().isoformat(),
        )

    def get_warning_stats(self) -> Dict:
        """获取预警统计"""
        if not self.warning_history:
            return {"total": 0}

        by_type = {}
        by_severity = {}

        for warning in self.warning_history:
            type_name = warning.mistake_type.value
            by_type[type_name] = by_type.get(type_name, 0) + 1
            by_severity[warning.severity] = by_severity.get(warning.severity, 0) + 1

        return {
            "total": len(self.warning_history),
            "by_type": by_type,
            "by_severity": by_severity,
        }

    def get_mistake_descriptions(self) -> Dict[str, str]:
        """获取所有误区描述"""
        return {
            mistake_type.value: rule.description
            for mistake_type, rule in self.rules.items()
        }


# 便捷函数
def check_mistakes(context: Dict) -> List[WarningResult]:
    """检查误区的便捷函数"""
    system = MistakeWarningSystem()
    return system.check(context)


if __name__ == "__main__":
    # 测试
    system = MistakeWarningSystem()

    # 测试各种误区
    test_contexts = [
        {"correction_count": 6, "causal_words": 0},  # 纠错过度
        {"causal_words": 4},  # 归因错误
        {"has_analysis": True, "has_action": False},  # 只纠不改
        {"confidence": 0.98},  # 过度自信
        {"feedback_avoidance": True},  # 纠错恐惧
    ]

    for context in test_contexts:
        warnings = system.check(context)
        if warnings:
            print(f"\n上下文: {context}")
            for w in warnings:
                print(f"  ⚠️ {w.mistake_type.value}: {w.message}")
                print(f"     建议: {w.suggestion}")
