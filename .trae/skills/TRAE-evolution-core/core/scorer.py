"""Eight-dimension heuristic scoring with optional reviewer fusion (0.6 / 0.4)."""

from __future__ import annotations

from typing import Dict, Optional

from .config import Config
from .types import QualityResult
from .utils import clamp, tokenize

DIMENSION_WEIGHTS: Dict[str, float] = {
    "depth": 0.20,
    "breadth": 0.15,
    "novelty": 0.15,
    "credibility": 0.15,
    "density": 0.10,
    "diversity": 0.05,
    "actionability": 0.10,
    "analysis": 0.10,
}


def grade_of(score: float, thresholds: Dict[str, float]) -> str:
    for grade, floor in (("S", 90), ("A", 75), ("B", 60), ("C", 40)):
        if score >= float(thresholds.get(grade, floor)):
            return grade
    return "D"


class Scorer:
    def __init__(self, config: Config):
        self.config = config

    def score(self, text: str, reviewer_score: Optional[float] = None) -> QualityResult:
        if not text or not text.strip():
            return QualityResult(score=0.0, grade="D", dimensions={})
        tokens = tokenize(text)
        uniq = set(tokens)
        sentences = [s for s in text.replace("!", ".").replace("?", ".").split(".") if s.strip()]
        numbers = sum(1 for ch in text if ch.isdigit())
        has_steps = any(k in text for k in ("步骤", "step", "Step", "1.", "->", "→"))
        has_source = any(k in text for k in ("来源", "参考", "http", "来源:", "据"))
        cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")

        raw: Dict[str, float] = {
            "depth": min(100.0, len(text) / 12.0),
            "breadth": min(100.0, len(uniq) * 3.0),
            "novelty": min(100.0, len(uniq) / max(1, len(tokens)) * 140.0),
            "credibility": 70.0 if has_source else 40.0,
            "density": min(100.0, numbers * 4.0 + cjk / max(1, len(text)) * 80.0),
            "diversity": min(100.0, len(sentences) * 12.0),
            "actionability": 80.0 if has_steps else 35.0,
            "analysis": min(100.0, (len(sentences) / max(1, len(tokens) / 20.0)) * 70.0),
        }
        dimensions = {key: round(clamp(value), 2) for key, value in raw.items()}
        heuristic = sum(DIMENSION_WEIGHTS[k] * dimensions[k] for k in DIMENSION_WEIGHTS)

        if reviewer_score is None:
            final = heuristic
        else:
            hw = float(self.config.get("reviewer_weight", 0.4))
            rw = float(self.config.get("heuristic_weight", 0.6))
            total = hw + rw
            final = (heuristic * rw + clamp(reviewer_score) * hw) / total if total else heuristic

        thresholds = dict(self.config.get("score_grade", {}))
        return QualityResult(
            score=round(clamp(final), 2),
            grade=grade_of(final, thresholds),
            dimensions=dimensions,
            reviewer_score=reviewer_score,
        )
