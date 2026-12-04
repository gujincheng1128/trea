"""Real GEPA genetic prompt optimiser + four-layer flywheel (L1-L4).

Population / selection / crossover / mutation / convergence (yanzi-gepa_engine),
with approval gate (rate >= 0.8) and L4 trajectory-to-model export hook.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import Config
from .types import FlywheelLevel, QualityResult
from .utils import atomic_write_json, read_json


@dataclass
class Candidate:
    text: str
    score: float = 0.0
    version: int = 1
    approved: bool = False


class GEPAEngine:
    def __init__(self, config: Config, seed: Optional[int] = None):
        self.config = config
        seed_value = seed
        if seed_value is None:
            seed_value = int(config.get("gepa.seed", 42))
        self._rng = random.Random(seed_value)

    def optimise(
        self,
        seed_prompt: str,
        evaluator: Callable[[str], float],
        variants: Optional[List[str]] = None,
    ) -> Candidate:
        population_size = max(2, int(self.config.get("gepa.population_size", 10)))
        max_generations = max(1, int(self.config.get("gepa.max_generations", 20)))
        mutation_rate = float(self.config.get("gepa.mutation_rate", 0.3))
        crossover_rate = float(self.config.get("gepa.crossover_rate", 0.5))
        convergence = float(self.config.get("gepa.convergence_threshold", 0.05))

        population = [Candidate(text=seed_prompt)]
        if variants:
            population.extend(Candidate(text=v) for v in variants[: population_size - 1])
        while len(population) < population_size:
            population.append(self._mutate(population[0], mutation_rate))

        best_score = -1.0
        stagnant = 0
        for _ in range(max_generations):
            for candidate in population:
                candidate.score = self._safe_eval(candidate.text, evaluator)
            population.sort(key=lambda c: c.score, reverse=True)
            if population[0].score - best_score < convergence:
                stagnant += 1
            else:
                stagnant = 0
            best_score = population[0].score
            if stagnant >= 2:
                break
            next_gen = self._selection(population)
            while len(next_gen) < population_size:
                if self._rng.random() < crossover_rate and len(next_gen) >= 2:
                    parent_a, parent_b = self._rng.sample(next_gen, 2)
                    child = self._crossover(parent_a, parent_b, mutation_rate)
                else:
                    child = self._mutate(self._rng.choice(population), mutation_rate)
                next_gen.append(child)
            population = next_gen[:population_size]

        population.sort(key=lambda c: c.score, reverse=True)
        best = population[0]
        best.version += 1
        best.approved = self.approve(best.score)
        return best

    @staticmethod
    def _safe_eval(text: str, evaluator: Callable[[str], float]) -> float:
        try:
            value = float(evaluator(text))
            if math.isnan(value) or math.isinf(value):
                return 0.0
            return max(0.0, min(1.0, value))
        except Exception:  # noqa: BLE001 - evaluator is external, failure = score 0
            return 0.0

    def _selection(self, population: List[Candidate]) -> List[Candidate]:
        elite_count = max(1, len(population) // 5)  # top 20% elite retention
        selected = [Candidate(c.text, c.score, c.version) for c in population[:elite_count]]
        for _ in range(len(population) - elite_count):
            a, b = self._rng.sample(population, 2)
            winner = a if a.score >= b.score else b
            selected.append(Candidate(winner.text, winner.score, winner.version))
        return selected

    def _crossover(self, a: Candidate, b: Candidate, mutation_rate: float) -> Candidate:
        parts_a = [p for p in a.text.split("\n") if p.strip()]
        parts_b = [p for p in b.text.split("\n") if p.strip()]
        if not parts_a or not parts_b:
            return self._mutate(a, mutation_rate)
        cut_a = self._rng.randint(1, max(1, len(parts_a) - 1))
        cut_b = self._rng.randint(1, max(1, len(parts_b) - 1))
        merged = parts_a[:cut_a] + parts_b[cut_b:]
        return Candidate("\n".join(merged), 0.0)

    def _mutate(self, source: Candidate, rate: float) -> Candidate:
        text = source.text
        additions = ["\n- 明确输出格式", "\n- 先验证再声明完成", "\n- 列出边界条件"]
        if self._rng.random() < rate and additions:
            pos = self._rng.randint(0, len(additions) - 1)
            text = text + additions[pos]
        return Candidate(text, 0.0)

    def approve(self, rate: float) -> bool:
        threshold = float(self.config.get("gepa.approval_rate", 0.8))
        return rate >= threshold


class Flywheel:
    """Four-layer flywheel with L2 evaluation gate and L4 export hook."""

    def __init__(self, workspace: Path, config: Config):
        self.config = config
        self.root = workspace / "flywheel"
        self.root.mkdir(parents=True, exist_ok=True)
        self._history_path = self.root / "history.json"

    def propose_l1(self, skill_name: str, content: str, score: float) -> Optional[Dict[str, Any]]:
        minimum = float(self.config.get("deposit_threshold", 60))
        if score < minimum:
            return None
        record = {"level": FlywheelLevel.L1_SKILL.value, "skill": skill_name, "score": score, "content": content}
        self._append(record)
        return record

    def propose_l2(
        self,
        candidate: Candidate,
        evaluator: Optional[Callable[[str], float]],
        gain: float,
    ) -> str:
        """Without evaluator, only write proposal; never touch live prompt (TREA rule)."""
        if evaluator is None or not candidate.approved or gain < 1.0:
            proposals = self.root / "proposals"
            proposals.mkdir(parents=True, exist_ok=True)
            path = proposals / f"prompt_v{candidate.version}.md"
            path.write_text(candidate.text, encoding="utf-8")
            return "proposal_only"
        self._append({"level": FlywheelLevel.L2_PROMPT.value, "score": candidate.score, "text": candidate.text})
        return "promoted"

    def export_l4(self, records: List[Dict[str, Any]]) -> Path:
        """L4: trajectory-to-model handoff (Alpaca). No local training on weak GPU."""
        path = self.root / "l4_model_export.json"
        atomic_write_json(path, records)
        return path

    def history(self) -> List[Dict[str, Any]]:
        data = read_json(self._history_path, [])
        return data if isinstance(data, list) else []

    def _append(self, record: Dict[str, Any]) -> None:
        from .types import now

        record["at"] = now().isoformat()
        history = self.history()
        history.append(record)
        atomic_write_json(self._history_path, history[-500:])
