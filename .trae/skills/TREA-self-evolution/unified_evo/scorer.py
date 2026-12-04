# -*- coding: utf-8 -*-
"""八维度质量评分。

默认是确定性启发式（无网络、无模型，可离线回归）；
外部评审器（LLM / 规则）可通过 judge 回调注入，按 0.6 权重融合，
避免单一打分源导致分数不可信。
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional

from .config import Config
from .types import ScoreReport
from .utils import clamp, tokenize

DimensionJudge = Callable[[str, str], Dict[str, float]]

_CAUSAL = ("因为", "因此", "所以", "根因", "原因", "原理", "机制", "本质",
           "推导", "导致", "because", "therefore", "root cause")
_NOVEL = ("新方法", "创新", "不同于", "替代", "改进", "突破", "原创",
          "trade-off", "权衡", "novel")
_EVIDENCE = ("验证", "测试通过", "实测", "来源", "引用", "benchmark", "复现", "证据")
_HEDGE = ("可能", "也许", "大概", "猜测", "似乎", "应该是", "maybe", "probably")
_ACTION = ("步骤", "执行", "运行", "命令", "代码", "配置", "实现", "修复",
           "step", "run", "install")
_DOMAIN_WORDS = ("技术", "业务", "设计", "运维", "安全", "性能", "测试", "成本",
                 "架构", "数据", "部署", "监控")
_LABELS = {
    "depth": ("分析深度", "可深入探讨原理与因果链"),
    "breadth": ("知识广度", "可补充跨领域视角"),
    "novelty": ("新颖性", "可给出区别于常规方案的见解"),
    "credibility": ("可信度", "需补充验证证据或来源"),
    "density": ("知识密度", "可增加结构化要点"),
    "diversity": ("表达多样性", "可使用列表/表格/代码块组织内容"),
    "actionability": ("可行动性", "需给出可执行步骤"),
    "analysis": ("逻辑分析", "需补充对比与结论推导"),
}


class Scorer:
    def __init__(self, config: Config, judge: Optional[DimensionJudge] = None):
        self.config = config
        self.weights = config.normalized_weights("scorer", "weights")
        self.grades = config.section("scorer").get("grades", {}) or {"S": 90, "A": 75, "B": 60, "C": 40}
        self.judge = judge

    # ------------------------------------------------------------------
    def score(self, text: str, task: str = "") -> ScoreReport:
        text = text or ""
        if not text.strip():
            return ScoreReport(0.0, "D", {k: 0.0 for k in self.weights}, dict(self.weights),
                               improvements=["内容为空，无法评分"])

        dims = {
            "depth": self._depth(text),
            "breadth": self._breadth(text),
            "novelty": self._marker(text, _NOVEL, 40, 8),
            "credibility": self._credibility(text),
            "density": self._density(text),
            "diversity": self._diversity(text),
            "actionability": self._actionability(text),
            "analysis": self._analysis(text),
        }
        judge_used = False
        if self.judge is not None:
            try:
                judged = self.judge(task, text) or {}
                valid = {k: clamp(float(judged[k])) for k in dims if k in judged}
                if valid:
                    judge_used = True
                    dims = {k: round(0.6 * valid.get(k, v) + 0.4 * v, 2) for k, v in dims.items()}
            except Exception:
                judge_used = False  # 评审器故障不影响主流程，降级为启发式

        total = sum(dims[k] * self.weights[k] for k in self.weights)
        total = round(clamp(total), 1)
        strengths, improvements = [], []
        for key, value in dims.items():
            label, advice = _LABELS[key]
            if value >= 80:
                strengths.append(f"{label}突出（{value:.0f}）")
            elif value < 50:
                improvements.append(f"{label}偏弱（{value:.0f}）：{advice}")
        return ScoreReport(total, self._grade(total), dims, dict(self.weights),
                           strengths, improvements, judge_used)

    # ------------------------------------------------------------------
    def _grade(self, total: float) -> str:
        for grade, threshold in sorted(self.grades.items(), key=lambda kv: float(kv[1]), reverse=True):
            if total >= float(threshold):
                return grade
        return "D"

    @staticmethod
    def _depth(text: str) -> float:
        n = len(text)
        score = 45.0
        if n >= 500:
            score += 15
        elif n >= 200:
            score += 8
        hits = sum(1 for kw in _CAUSAL if kw in text)
        score += min(24, hits * 4)
        if text.count("\n\n") >= 2:
            score += 6
        return clamp(score)

    @staticmethod
    def _breadth(text: str) -> float:
        hits = sum(1 for word in _DOMAIN_WORDS if word in text)
        return clamp(45 + min(45, hits * 8))

    @staticmethod
    def _marker(text: str, words, base: float, inc: float) -> float:
        hits = sum(1 for word in words if word in text)
        return clamp(base + min(55, hits * inc))

    @staticmethod
    def _credibility(text: str) -> float:
        score = 50.0
        score += min(40, sum(1 for word in _EVIDENCE if word in text) * 7)
        score -= min(25, sum(1 for word in _HEDGE if word in text) * 5)
        return clamp(score, 0, 100)

    @staticmethod
    def _density(text: str) -> float:
        bullets = len(re.findall(r"(?m)^\s*[-*+]\s+", text))
        numbered = len(re.findall(r"(?m)^\s*\d+[.、)]\s+", text))
        sentences = max(1, len(re.split(r"[。！？.!?]", text)))
        score = 30 + bullets * 4 + numbered * 5 + sentences * 1.5
        return clamp(score)

    @staticmethod
    def _diversity(text: str) -> float:
        score = 45.0
        if "```" in text:
            score += 12
        if re.search(r"(?m)^\s*\|.*\|\s*$", text):
            score += 10
        if re.search(r"(?m)^#{1,4}\s+", text):
            score += 8
        if re.search(r"(?m)^\s*[-*+]\s+", text):
            score += 7
        return clamp(score)

    @staticmethod
    def _actionability(text: str) -> float:
        score = 40.0
        score += min(36, sum(1 for word in _ACTION if word in text) * 6)
        if re.search(r"(?m)^\s*\d+[.、)]\s+", text):
            score += 12
        if "```" in text:
            score += 8
        return clamp(score)

    @staticmethod
    def _analysis(text: str) -> float:
        score = 40.0
        score += min(28, sum(1 for word in _CAUSAL if word in text) * 7)
        if "对比" in text or "vs" in text.lower():
            score += 10
        if any(word in text for word in ("结论", "综上", "因此建议", "结论是")):
            score += 8
        return clamp(score)

    # ------------------------------------------------------------------
    def stats(self, text: str) -> Dict[str, Any]:
        report = self.score(text)
        return {
            "tokens": len(tokenize(text)),
            "score": report.total,
            "grade": report.grade,
            "dimensions": {k: round(v, 1) for k, v in report.dimensions.items()},
        }
