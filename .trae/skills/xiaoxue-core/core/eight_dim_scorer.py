"""
8维度质量评分系统 - 来自Hermes Coach

维度：
1. 对话深度 - 问题层次、追问深度
2. 知识广度 - 跨领域覆盖率
3. 新颖性 - 原创观点 vs 模板
4. 可信度 - 来源标注、置信度校准
5. 知识密度 - 单位输出知识点数
6. 多样性 - 表达方式变化率
7. 可行动性 - 可执行建议比例
8. 深度分析 - 因果链完整性
"""

from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class DimensionScore:
    """维度评分"""

    name: str
    score: float  # 0-100
    weight: float
    description: str
    details: List[str]


@dataclass
class QualityReport:
    """质量报告"""

    total_score: float
    dimension_scores: Dict[str, DimensionScore]
    grade: str  # S, A, B, C, D
    suggestions: List[str]
    timestamp: str


class EightDimensionScorer:
    """8维度质量评分系统"""

    def __init__(self):
        # 维度权重配置
        self.dimensions = {
            "dialogue_depth": {
                "name": "对话深度",
                "weight": 0.20,
                "description": "问题层次、追问深度",
            },
            "knowledge_breadth": {
                "name": "知识广度",
                "weight": 0.15,
                "description": "跨领域覆盖率",
            },
            "novelty": {
                "name": "新颖性",
                "weight": 0.15,
                "description": "原创观点 vs 模板",
            },
            "credibility": {
                "name": "可信度",
                "weight": 0.15,
                "description": "来源标注、置信度校准",
            },
            "knowledge_density": {
                "name": "知识密度",
                "weight": 0.10,
                "description": "单位输出知识点数",
            },
            "diversity": {
                "name": "多样性",
                "weight": 0.05,
                "description": "表达方式变化率",
            },
            "actionability": {
                "name": "可行动性",
                "weight": 0.10,
                "description": "可执行建议比例",
            },
            "deep_analysis": {
                "name": "深度分析",
                "weight": 0.10,
                "description": "因果链完整性",
            },
        }

        # 评分历史
        self.score_history: List[QualityReport] = []

    def score(self, response: str, context: Dict = None) -> QualityReport:
        """评分

        Args:
            response: 要评分的响应
            context: 上下文信息

        Returns:
            QualityReport: 质量报告
        """
        dimension_scores = {}

        # 计算各维度分数
        for dim_key, dim_config in self.dimensions.items():
            score, details = self._score_dimension(dim_key, response, context)
            dimension_scores[dim_key] = DimensionScore(
                name=dim_config["name"],
                score=score,
                weight=dim_config["weight"],
                description=dim_config["description"],
                details=details,
            )

        # 计算总分
        total_score = sum(ds.score * ds.weight for ds in dimension_scores.values())

        # 确定等级
        grade = self._determine_grade(total_score)

        # 生成建议
        suggestions = self._generate_suggestions(dimension_scores)

        report = QualityReport(
            total_score=total_score,
            dimension_scores=dimension_scores,
            grade=grade,
            suggestions=suggestions,
            timestamp=datetime.now().isoformat(),
        )

        self.score_history.append(report)

        return report

    def _score_dimension(self, dim_key: str, response: str, context: Dict) -> tuple:
        """计算单个维度分数"""

        if dim_key == "dialogue_depth":
            return self._score_dialogue_depth(response)
        elif dim_key == "knowledge_breadth":
            return self._score_knowledge_breadth(response)
        elif dim_key == "novelty":
            return self._score_novelty(response)
        elif dim_key == "credibility":
            return self._score_credibility(response)
        elif dim_key == "knowledge_density":
            return self._score_knowledge_density(response)
        elif dim_key == "diversity":
            return self._score_diversity(response)
        elif dim_key == "actionability":
            return self._score_actionability(response)
        else:
            return self._score_deep_analysis(response)

    def _score_dialogue_depth(self, response: str) -> tuple:
        """对话深度评分"""
        score = 50.0
        details = []

        # 检查追问层次
        question_count = response.count("？") + response.count("?")
        if question_count >= 3:
            score += 20
            details.append(f"包含{question_count}个追问")

        # 检查层次结构
        if "首先" in response and "其次" in response:
            score += 15
            details.append("具有层次结构")

        # 检查深度分析
        if "根本原因" in response or "底层逻辑" in response:
            score += 15
            details.append("包含深度分析")

        return min(100, score), details

    def _score_knowledge_breadth(self, response: str) -> tuple:
        """知识广度评分"""
        score = 50.0
        details = []

        # 跨领域关键词
        domains = {
            "技术": ["代码", "算法", "架构", "系统", "数据"],
            "商业": ["市场", "用户", "产品", "运营", "增长"],
            "设计": ["体验", "界面", "交互", "视觉", "原型"],
            "管理": ["团队", "流程", "目标", "协作", "迭代"],
        }

        covered_domains = 0
        for domain, keywords in domains.items():
            if any(kw in response for kw in keywords):
                covered_domains += 1
                details.append(f"涉及{domain}领域")

        score += covered_domains * 12.5

        return min(100, score), details

    def _score_novelty(self, response: str) -> tuple:
        """新颖性评分"""
        score = 50.0
        details = []

        # 模板化表达检测
        template_phrases = [
            "综上所述",
            "总而言之",
            "希望对你有帮助",
            "这是一个很好的问题",
            "让我来回答",
        ]

        template_count = sum(1 for p in template_phrases if p in response)
        score -= template_count * 10

        if template_count == 0:
            details.append("无明显模板化表达")

        # 原创性标记
        original_markers = ["我的理解是", "我认为", "从我的经验", "不同于常规"]
        original_count = sum(1 for m in original_markers if m in response)
        score += original_count * 15

        if original_count > 0:
            details.append(f"包含{original_count}处原创观点")

        return min(100, max(0, score)), details

    def _score_credibility(self, response: str) -> tuple:
        """可信度评分"""
        score = 50.0
        details = []

        # 来源标注
        source_markers = ["根据", "来源", "参考", "引用", "官方文档"]
        has_source = any(m in response for m in source_markers)
        if has_source:
            score += 25
            details.append("包含来源标注")

        # 置信度表达
        confidence_markers = {
            "高": ["确定", "肯定", "必然"],
            "中": ["可能", "通常", "一般"],
            "低": ["也许", "或许"],
        }

        for level, markers in confidence_markers.items():
            if any(m in response for m in markers):
                details.append(f"置信度表达: {level}")
                score += 10
                break

        return min(100, score), details

    def _score_knowledge_density(self, response: str) -> tuple:
        """知识密度评分"""
        score = 50.0
        details = []

        # 知识点标记
        knowledge_markers = [
            "概念",
            "原理",
            "方法",
            "技术",
            "工具",
            "框架",
            "模式",
            "策略",
            "最佳实践",
        ]

        knowledge_count = sum(1 for m in knowledge_markers if m in response)

        # 按字数计算密度
        char_count = len(response)
        if char_count > 0:
            density = knowledge_count / (char_count / 100)
            score = min(100, density * 20)

        if knowledge_count > 0:
            details.append(f"包含{knowledge_count}个知识点标记")

        return score, details

    def _score_diversity(self, response: str) -> tuple:
        """多样性评分"""
        score = 50.0
        details = []

        # 表达方式检测
        formats = {
            "列表": ["1.", "2.", "3.", "-", "•"],
            "代码": ["```", "代码"],
            "引用": [">", "引用"],
            "强调": ["**", "__"],
        }

        used_formats = 0
        for fmt, markers in formats.items():
            if any(m in response for m in markers):
                used_formats += 1
                details.append(f"使用{fmt}格式")

        score += used_formats * 12.5

        return min(100, score), details

    def _score_actionability(self, response: str) -> tuple:
        """可行动性评分"""
        score = 50.0
        details = []

        # 可执行建议标记
        action_markers = [
            "建议",
            "可以",
            "尝试",
            "步骤",
            "方法",
            "首先",
            "然后",
            "最后",
            "执行",
            "操作",
        ]

        action_count = sum(1 for m in action_markers if m in response)
        score += min(30, action_count * 5)

        if action_count > 0:
            details.append(f"包含{action_count}个可执行标记")

        # 具体步骤检测
        if "步骤" in response or "第一步" in response:
            score += 20
            details.append("包含具体步骤")

        return min(100, score), details

    def _score_deep_analysis(self, response: str) -> tuple:
        """深度分析评分"""
        score = 50.0
        details = []

        # 因果链检测
        causal_markers = ["因为", "所以", "导致", "原因", "结果", "影响"]
        causal_count = sum(1 for m in causal_markers if m in response)
        score += min(25, causal_count * 5)

        if causal_count > 0:
            details.append(f"包含{causal_count}个因果链标记")

        # 深度分析标记
        deep_markers = ["根本原因", "底层逻辑", "核心问题", "关键因素"]
        deep_count = sum(1 for m in deep_markers if m in response)
        score += deep_count * 10

        if deep_count > 0:
            details.append(f"包含{deep_count}处深度分析")

        return min(100, score), details

    def _determine_grade(self, score: float) -> str:
        """确定等级"""
        if score >= 90:
            return "S"
        elif score >= 80:
            return "A"
        elif score >= 70:
            return "B"
        elif score >= 60:
            return "C"
        else:
            return "D"

    def _generate_suggestions(
        self, dimension_scores: Dict[str, DimensionScore]
    ) -> List[str]:
        """生成改进建议"""
        suggestions = []

        for dim_key, ds in dimension_scores.items():
            if ds.score < 60:
                suggestions.append(f"提升「{ds.name}」: {ds.description}")

        if not suggestions:
            suggestions.append("整体表现良好，继续保持")

        return suggestions

    def get_stats(self) -> Dict:
        """获取评分统计"""
        if not self.score_history:
            return {"total": 0}

        scores = [r.total_score for r in self.score_history]

        return {
            "total": len(self.score_history),
            "average_score": sum(scores) / len(scores),
            "max_score": max(scores),
            "min_score": min(scores),
            "grade_distribution": self._count_grades(),
        }

    def _count_grades(self) -> Dict[str, int]:
        """统计等级分布"""
        grades = {}
        for report in self.score_history:
            grades[report.grade] = grades.get(report.grade, 0) + 1
        return grades


# 便捷函数
def score_quality(response: str, context: Dict = None) -> QualityReport:
    """评分的便捷函数"""
    scorer = EightDimensionScorer()
    return scorer.score(response, context)


if __name__ == "__main__":
    # 测试
    scorer = EightDimensionScorer()

    test_response = """
    这个问题的根本原因在于系统架构设计时没有考虑到高并发场景。
    
    首先，我建议你检查数据库连接池配置。
    其次，可以尝试引入缓存层来减轻数据库压力。
    
    根据官方文档，最佳实践是将连接池大小设置为CPU核心数的2倍。
    
    具体步骤：
    1. 修改配置文件
    2. 重启服务
    3. 监控性能指标
    """

    report = scorer.score(test_response)

    print(f"总分: {report.total_score:.1f}")
    print(f"等级: {report.grade}")
    print("\n各维度得分:")
    for dim_key, ds in report.dimension_scores.items():
        print(f"  {ds.name}: {ds.score:.1f} (权重{ds.weight * 100:.0f}%)")

    print("\n建议:")
    for s in report.suggestions:
        print(f"  - {s}")
