# -*- coding: utf-8 -*-
"""六层闭环：Observe → Reuse → Execute → Reflect → Deposit → Flow。

关键工程约束：
- 执行器可注入（离线默认规划器 / 自定义函数 / LLM 包装），失败不抛出而是降级记录；
- 简化与强化有明确阈值，强化最多 N 次，防止无限循环；
- 有截止时间、工具调用上限、单任务自动进化上限三重护栏。
"""
from __future__ import annotations

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, List, Optional

from .config import Config
from .constitution import Constitution
from .distiller import Distiller
from .memory import MemoryManager
from .reflection import Reflector
from .scorer import Scorer
from .skills import SkillManager
from .trajectory import TrajectoryStore
from .trigger import Trigger
from .types import (Complexity, Execution, FlowReport, Observation,
                    ReuseMatch, Scene)
from .utils import keyword_list, now_iso, tokenize, truncate

Executor = Callable[[str, Dict[str, Any]], Any]
OnEvolve = Callable[[FlowReport], List[Dict[str, Any]]]

_SCENE_KEYWORDS = {
    Scene.DEBUG: ("报错", "异常", "bug", "traceback", "修复", "debug", "error"),
    Scene.CODING: ("代码", "函数", "实现", "重构", "测试", "python", "code"),
    Scene.ARCHITECTURE: ("架构", "设计", "模块", "解耦", "技术选型", "architecture"),
    Scene.OPS: ("部署", "监控", "服务器", "运维", "docker", "k8s", "日志"),
    Scene.CONTENT: ("写", "文章", "文档", "文案", "报告", "总结", "content"),
    Scene.ANALYSIS: ("分析", "对比", "评估", "调研", "数据", "analyze"),
    Scene.DECISION: ("选择", "决策", "方案", "权衡", "选型", "recommend"),
}
_DOMAIN_MAP = {
    Scene.CODING: "code", Scene.DEBUG: "code", Scene.ARCHITECTURE: "code",
    Scene.OPS: "ops", Scene.CONTENT: "content",
}


class Workflow:
    def __init__(self, config: Config, memory: MemoryManager, skills: SkillManager,
                 scorer: Scorer, reflector: Reflector, distiller: Distiller,
                 constitution: Constitution, trigger: Trigger,
                 trajectories: TrajectoryStore, executor: Optional[Executor] = None,
                 on_evolve: Optional[OnEvolve] = None):
        self.config = config
        self.memory = memory
        self.skills = skills
        self.scorer = scorer
        self.reflector = reflector
        self.distiller = distiller
        self.constitution = constitution
        self.trigger = trigger
        self.trajectories = trajectories
        self.executor = executor
        self.on_evolve = on_evolve

        wf = config.section("workflow")
        self.simplified_chars = int(wf.get("simplified_chars", 60))
        self.simplified_tokens = int(wf.get("simplified_tokens", 8))
        self.quality_threshold = float(wf.get("quality_threshold", 70))
        self.deadline_seconds = float(wf.get("deadline_seconds", 120))
        self.max_tool_calls = int(wf.get("max_tool_calls", 40))
        self.max_strengthen = int(wf.get("max_strengthen", 1))
        self.max_auto_evolutions = int(wf.get("max_auto_evolutions", 1))
        self.evolve_cooldown = float(wf.get("auto_evolve_cooldown_seconds", 60))
        self.reuse_min_score = float(wf.get("reuse_min_score", 0.45))
        self._last_evolve_at = 0.0

        # 并发参数：默认关闭（离线 planner 本身 ms 级无收益）。
        # 接真实 LLM executor 时自动开启——网络调用 500ms~5s，
        # 并行触发 recall/skills.search 能把多路延迟叠加降到 max(lat1, lat2)。
        self.parallel = bool(wf.get("parallel_dispatch", executor is not None))
        self.parallel_workers = max(2, int(wf.get("parallel_workers", min(4, (os.cpu_count() or 4) // 2))))

    # ------------------------------------------------------------------
    # 入口
    # ------------------------------------------------------------------
    def run(self, task: str, domain: Optional[str] = None) -> FlowReport:
        started = time.perf_counter()
        task = (task or "").strip()
        if not task:
            raise ValueError("task 不能为空")
        task_id = f"t-{uuid.uuid4().hex[:12]}"
        timings: Dict[str, float] = {}

        def mark(stage: str, begin: float) -> None:
            timings[stage] = round((time.perf_counter() - begin) * 1000, 2)

        governance: List[Dict[str, Any]] = []
        t0 = time.perf_counter()
        observation = self.observe(task, domain)
        precheck = self.constitution.check("analyze", "", "general", task)
        governance.append(precheck.to_dict())
        mark("observe", t0)

        t0 = time.perf_counter()
        reuse = self.match(observation)
        mark("reuse", t0)

        t0 = time.perf_counter()
        execution, guarded = self.execute(observation, reuse, [], started)
        mark("execute", t0)

        # 反思 + 强化（串行：强化需要上轮 reflection.suggestions）
        t0 = time.perf_counter()
        reflection = self.reflector.reflect(observation, reuse, execution)
        strengthened = False
        attempts = 0
        while (not guarded and execution.success and not observation.is_simple
               and reflection.score.total < self.quality_threshold
               and attempts < self.max_strengthen):
            attempts += 1
            begin = time.perf_counter()
            retry, retry_guarded = self.execute(observation, reuse,
                                                reflection.suggestions, started, attempt=attempts)
            mark(f"strengthen_{attempts}", begin)
            guarded = guarded or retry_guarded
            if self.scorer.score(retry.output, task).total > reflection.score.total:
                execution, strengthened = retry, True
                reflection = self.reflector.reflect(observation, reuse, execution)
        mark("reflect", t0)

        # 执行后收尾：deposit + trigger 并行（两者独立，都是 DB 写/轻写）
        if self.parallel:
            def _deposit_fn():
                try:
                    return self.distiller.from_execution(
                        task, execution.output, execution.steps,
                        reflection.suggestions, execution.success)
                except Exception:
                    return None

            def _trigger_fn():
                try:
                    if execution.success:
                        self.trigger.update_performance(reflection.score.total)
                    return self.trigger.check()
                except Exception:
                    return None

            with ThreadPoolExecutor(max_workers=self.parallel_workers) as pool:
                fut_deposit = pool.submit(_deposit_fn)
                fut_trigger = pool.submit(_trigger_fn)
                deposit = fut_deposit.result(timeout=self.deadline_seconds)
                decision = fut_trigger.result(timeout=self.deadline_seconds)
        else:
            t0 = time.perf_counter()
            deposit = self.distiller.from_execution(
                task, execution.output, execution.steps,
                reflection.suggestions, execution.success)
            mark("deposit", t0)

            if execution.success:
                self.trigger.update_performance(reflection.score.total)
            decision = self.trigger.check()

        report = FlowReport(
            task_id=task_id, task=task, ts=now_iso(), observation=observation,
            reuse=reuse, execution=execution, reflection=reflection, deposit=deposit,
            trigger=decision.to_dict(), timings_ms=timings,
            simplified=self._is_simple(observation), strengthened=strengthened,
            guarded=guarded, governance=governance,
        )
        report.evolutions = self._maybe_evolve(report, decision)
        report.total_ms = round((time.perf_counter() - started) * 1000, 2)

        try:
            self.trajectories.record(report)
        except Exception:
            pass  # 轨迹落盘失败不应影响任务结果
        self.trigger.mark_checked()
        return report

    # ------------------------------------------------------------------
    # 六层实现
    # ------------------------------------------------------------------
    def observe(self, task: str, domain: Optional[str] = None) -> Observation:
        lowered = task.lower()
        scene, best = Scene.GENERAL, 0
        for candidate, keywords in _SCENE_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in lowered)
            if hits > best:
                scene, best = candidate, hits
        tokens = tokenize(task)
        complexity = self._complexity(task, tokens, best)
        resolved_domain = domain or _DOMAIN_MAP.get(scene, "general")
        observation = Observation(
            task=task, scene=scene, domain=resolved_domain, complexity=complexity,
            keywords=keyword_list(task), tokens=tokens, intent=truncate(task, 60),
        )
        observation.is_simple = (
            complexity == Complexity.LOW
            and len(task) <= self.simplified_chars
            and len(tokens) <= self.simplified_tokens
        )
        return observation

    @staticmethod
    def _complexity(task: str, tokens: List[str], scene_hits: int) -> Complexity:
        score = 0
        score += 2 if len(task) >= 300 else 1 if len(task) >= 120 else 0
        score += 2 if len(tokens) >= 30 else 1 if len(tokens) >= 12 else 0
        score += 1 if scene_hits >= 2 else 0
        score += 1 if any(k in task for k in ("并且", "同时", "然后", "多个", "多文件", "端到端")) else 0
        if score >= 5:
            return Complexity.VERY_HIGH
        if score >= 3:
            return Complexity.HIGH
        if score >= 2:
            return Complexity.MEDIUM
        return Complexity.LOW

    def match(self, observation: Observation) -> ReuseMatch:
        """并行召回：memory.recall + skills.search 同时发起。

        经验：Recall（可能涉及多线程 SQLite 读 + 内存 jaccard）与 Skills.search
       （本地技能索引查 FTS5 + 正则）彼此独立且主要是 IO/计算密集型，用
        ThreadPoolExecutor 并行可以把两路延迟从 sum(lat1, lat2) 降到 max(lat1, lat2)。
        """
        top_k = self.memory.recall_top_k
        query = observation.task

        def _memory_recall() -> List[Dict[str, Any]]:
            try:
                hits = self.memory.recall(query, top_k)
                return [{"source": f"memory:{h.level.value}", "score": h.score, "text": h.text}
                        for h in hits]
            except Exception:
                return []

        def _skills_search() -> List[Dict[str, Any]]:
            try:
                out: List[Dict[str, Any]] = []
                for skill in self.skills.search(query, top_k=3):
                    out.append({"source": f"skill:{skill['name']}",
                                "score": float(skill.get("match", 0.0)),
                                "text": f"{skill['name']} - {skill['description']}"})
                return out
            except Exception:
                return []

        if self.parallel:
            try:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    fut_mem = pool.submit(_memory_recall)
                    fut_skl = pool.submit(_skills_search)
                    mem_candidates = fut_mem.result(timeout=self.deadline_seconds)
                    skl_candidates = fut_skl.result(timeout=self.deadline_seconds)
            except Exception:
                mem_candidates, skl_candidates = _memory_recall(), _skills_search()
        else:
            mem_candidates = _memory_recall()
            skl_candidates = _skills_search()

        candidates = mem_candidates + skl_candidates
        if not candidates:
            return ReuseMatch(False)
        candidates.sort(key=lambda c: c["score"], reverse=True)
        best = candidates[0]
        if best["score"] < self.reuse_min_score:
            return ReuseMatch(False, keywords=observation.keywords)
        texts = [c["text"] for c in candidates[:3] if c["score"] >= self.reuse_min_score]
        return ReuseMatch(True, best["source"], texts[0], round(best["score"], 4),
                          observation.keywords, texts)

    def execute(self, observation: Observation, reuse: ReuseMatch,
                suggestions: Optional[List[str]] = None,
                started: Optional[float] = None, attempt: int = 0) -> tuple[Execution, bool]:
        if started is not None and (time.perf_counter() - started) > self.deadline_seconds:
            return Execution(False, "", error="超过截止时间，已中止", tool_calls=0), True

        context = {
            "scene": observation.scene.value,
            "domain": observation.domain,
            "complexity": observation.complexity.value,
            "reuse": reuse.text,
            "reuse_items": reuse.items,
            "suggestions": suggestions or [],
            "roles": self._roles(observation),
            "attempt": attempt,
        }
        begin = time.perf_counter()
        guarded = False
        try:
            if self.executor is None:
                execution = self._default_executor(observation.task, context)
            else:
                raw = self.executor(observation.task, context)
                execution = self._normalize(raw)
        except Exception as exc:  # 执行器异常是边界情况，必须转成可反思结果
            execution = Execution(False, "", error=f"{type(exc).__name__}: {exc}")
            self.trigger.record_error(str(exc))

        execution.duration_ms = round((time.perf_counter() - begin) * 1000, 2)
        if execution.tool_calls > self.max_tool_calls:
            execution.output = truncate(execution.output, 8000)
            execution.metadata["tool_call_limit"] = self.max_tool_calls
            guarded = True
        if started is not None and (time.perf_counter() - started) > self.deadline_seconds:
            guarded = True
        return execution, guarded

    def _normalize(self, raw: Any) -> Execution:
        if isinstance(raw, Execution):
            return raw
        if isinstance(raw, dict):
            return Execution(
                success=bool(raw.get("success", True)),
                output=str(raw.get("output", "")),
                steps=[str(s) for s in raw.get("steps", [])],
                tools_used=[str(t) for t in raw.get("tools_used", [])],
                tool_calls=int(raw.get("tool_calls", 0)),
                error=raw.get("error"),
                recovered_from_error=bool(raw.get("recovered_from_error", False)),
                user_corrected=bool(raw.get("user_corrected", False)),
                novel_workflow=bool(raw.get("novel_workflow", False)),
                metadata=raw.get("metadata", {}) or {},
            )
        if isinstance(raw, str):
            return Execution(True, raw, steps=["文字输出"])
        raise TypeError(f"执行器返回类型不支持: {type(raw).__name__}")

    def _default_executor(self, task: str, context: Dict[str, Any]) -> Execution:
        """离线规划器：不联网、不调用模型，输出可评分的结构化方案骨架。"""
        steps = [
            f"识别场景: {context['scene']} / 复杂度 {context['complexity']}",
            "复用已有记忆与技能" if context["reuse"] else "未命中复用，建立新路径",
            "拆解目标为可验证子步骤",
            "执行并记录工具调用与异常",
            "按验证条件复核结果",
        ]
        if context["suggestions"]:
            steps.append("按上轮建议强化: " + "；".join(context["suggestions"][:3]))
        body = [
            f"# 执行计划：{truncate(task, 80)}",
            "",
            "## 目标与约束",
            f"- 场景: {context['scene']}；领域: {context['domain']}；复杂度: {context['complexity']}",
            f"- 复用: {truncate(context['reuse'], 160) if context['reuse'] else '无'}",
            "",
            "## 步骤",
        ]
        body += [f"{i + 1}. {s}" for i, s in enumerate(steps)]
        body += [
            "",
            "## 验证",
            "- 每个步骤有明确输入输出",
            "- 失败时记录错误并触发一次强化",
            "- 结果质量分不低于阈值（默认 70）",
            "",
            "> 当前为离线规划器输出；接入 LLM 执行器后可直接产出实际答案。",
        ]
        return Execution(
            success=True, output="\n".join(body), steps=steps,
            tools_used=["memory", "skills"], tool_calls=2,
            metadata={"executor": "offline-planner"},
        )

    @staticmethod
    def _roles(observation: Observation) -> List[str]:
        if observation.complexity in (Complexity.HIGH, Complexity.VERY_HIGH):
            return ["observer", "analyst", "executor", "critic"]
        return ["executor"]

    # ------------------------------------------------------------------
    # Flow 层：进化预算与冷却
    # ------------------------------------------------------------------
    def _maybe_evolve(self, report: FlowReport, decision) -> List[Dict[str, Any]]:
        if not decision.should_evolve or self.on_evolve is None:
            return []
        if self.max_auto_evolutions <= 0:
            return []
        now = time.time()
        if now - self._last_evolve_at < self.evolve_cooldown:
            return []
        self._last_evolve_at = now
        try:
            reports = self.on_evolve(report) or []
        except Exception as exc:
            reports = [{"level": "L1", "triggered": False, "reasons": [f"进化失败: {exc}"]}]
        return [r.to_dict() if hasattr(r, "to_dict") else dict(r) for r in reports][: self.max_auto_evolutions]

    def _is_simple(self, observation: Observation) -> bool:
        return observation.is_simple
