# -*- coding: utf-8 -*-
"""三层进化：L1 即时技能沉淀 / L2 系统级提示优化 / L3 轨迹导出。

设计原则（对源实现的关键修正）：
1. 没有评估器时不“假装优化”：只产出提案，不自动晋级；
2. 晋级必须有可量化增益且过回归护栏，保留历史版本可回滚；
3. 单进程锁 + 陈旧锁回收，避免并发进化破坏技能与提示。
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .config import Config
from .memory import MemoryManager
from .skills import SkillManager
from .trajectory import TrajectoryStore
from .trigger import Trigger
from .types import EvolutionBusy, EvolutionReport
from .utils import atomic_write, clamp, now_iso, parse_iso, tokenize

PromptEvaluator = Callable[[str, str], float]

_DEFAULT_PROMPTS = {
    "coding": "你是严谨的软件工程师。先定位根因，再给出最小改动方案与验证命令。",
    "debug": "你是调试专家。按“复现→定位→修复→回归验证”输出，禁止跳过验证。",
    "architecture": "你是架构师。明确约束、权衡与失败模式，给出可演进的分阶段方案。",
    "ops": "你是运维工程师。默认只读，写操作先备份并给出回滚步骤。",
    "content": "你是技术作者。先给结论，再给证据，事实必须可核验。",
    "analysis": "你是分析师。区分事实、推断与假设，给出量化对比。",
    "decision": "你是决策顾问。列出选项、代价、风险与推荐条件。",
    "general": "先确认目标与约束，再给出可执行步骤与验证方式。",
}
_VARIANTS = [
    ("quality", "\n\n## 质量约束\n- 先给结论，再给证据（测试/日志/来源）\n- 每个建议必须可执行并可验证\n- 不确定的内容显式标注"),
    ("structure", "\n\n## 结构约束\n1. 目标 2. 约束 3. 方案 4. 风险 5. 验证"),
    ("reflection", "\n\n## 反思约束\n- 禁止臆测未验证的事实\n- 给出反例与失败边界"),
]


class Evolver:
    def __init__(self, config: Config, memory: MemoryManager, skills: SkillManager,
                 trigger: Trigger, trajectories: TrajectoryStore,
                 evaluator: Optional[PromptEvaluator] = None):
        self.config = config
        self.memory = memory
        self.skills = skills
        self.trigger = trigger
        self.trajectories = trajectories
        self.evaluator = evaluator

        self.enabled = bool(config.get("evolution.enabled", True))
        self.tool_call_threshold = int(config.get("evolution.l1.tool_call_threshold", 5))
        self.min_samples = int(config.get("evolution.l2.min_samples", 5))
        self.promote_delta = float(config.get("evolution.l2.promote_delta", 1.0))
        self.l3_enabled = bool(config.get("evolution.l3.enabled", False))
        self.min_quality = float(config.get("evolution.l3.min_quality", 70))
        self.lock_stale = int(config.get("evolution.lock_stale_minutes", 30))

        state = config.home / "state"
        state.mkdir(parents=True, exist_ok=True)
        self.lock_path = state / "evolution.lock"
        self.prompts_path = state / "prompts.json"
        self.proposals_dir = config.home / "proposals"
        self._prompts: Dict[str, Any] = self._load_prompts()

    # ------------------------------------------------------------------
    # 提示词仓库
    # ------------------------------------------------------------------
    def _load_prompts(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        if self.prompts_path.exists():
            try:
                loaded = json.loads(self.prompts_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded.get("scenes", {}) if "scenes" in loaded else loaded
            except (OSError, json.JSONDecodeError):
                data = {}
        scenes: Dict[str, Any] = {}
        for scene, text in _DEFAULT_PROMPTS.items():
            current = data.get(scene, {}) if isinstance(data, dict) else {}
            scenes[scene] = {
                "text": str(current.get("text", text)),
                "version": int(current.get("version", 1)),
                "score": float(current.get("score", 0.0)),
                "history": list(current.get("history", []))[-20:],
            }
        return {"scenes": scenes}

    def _save_prompts(self) -> None:
        atomic_write(self.prompts_path, json.dumps(self._prompts, ensure_ascii=False, indent=2))

    def prompt_for(self, scene: str) -> str:
        scenes = self._prompts["scenes"]
        return scenes.get(scene, scenes["general"])["text"]

    # ------------------------------------------------------------------
    # 锁
    # ------------------------------------------------------------------
    def _acquire_lock(self) -> None:
        """原子获取进化锁。

        用 O_CREAT|O_EXCL 独占创建，避免“先检查后创建”的竞态窗口
        导致两个并发进化周期同时获得锁。
        """
        for attempt in range(2):
            try:
                fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._lock_is_stale():
                    self.lock_path.unlink(missing_ok=True)
                    continue
                raise EvolutionBusy(f"已有进化周期运行中（pid={self._lock_pid()}）")
            except OSError as exc:
                raise EvolutionBusy(f"无法创建进化锁 {self.lock_path}: {exc}") from exc
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps({"pid": os.getpid(), "ts": now_iso()}))
            except OSError:
                self.lock_path.unlink(missing_ok=True)
                raise EvolutionBusy(f"无法写入进化锁 {self.lock_path}")
            return
        raise EvolutionBusy(f"无法获取进化锁 {self.lock_path}")

    def _lock_is_stale(self) -> bool:
        """锁是否已过期或损坏；陈旧锁可被回收。"""
        try:
            info = json.loads(self.lock_path.read_text(encoding="utf-8"))
            started = parse_iso(info.get("ts", ""))
            return datetime.now() - started >= timedelta(minutes=self.lock_stale)
        except (OSError, json.JSONDecodeError):
            return True

    def _lock_pid(self) -> Any:
        try:
            return json.loads(self.lock_path.read_text(encoding="utf-8")).get("pid")
        except (OSError, json.JSONDecodeError):
            return "?"

    def _release_lock(self) -> None:
        """仅释放自己持有的锁，避免误删其他进程刚获得的锁。"""
        if self._lock_pid() != os.getpid():
            return
        self.lock_path.unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # 入口
    # ------------------------------------------------------------------
    def evolve(self, level: str = "L2", force: bool = False,
               source: Optional[Any] = None) -> EvolutionReport:
        level = (level or "L2").upper()
        started = time.perf_counter()
        report = EvolutionReport(level=level, triggered=False)
        if not self.enabled and not force:
            report.reasons.append("进化已禁用（evolution.enabled=false）")
            return report
        try:
            self._acquire_lock()
        except EvolutionBusy as exc:
            report.reasons.append(str(exc))
            return report
        try:
            if level == "L1":
                self._l1(report, source, force)
            elif level == "L2":
                self._l2(report, force)
            elif level == "L3":
                self._l3(report, force)
            else:
                report.reasons.append(f"未知进化层级: {level}")
        except EvolutionBusy:
            raise
        except Exception as exc:  # 进化失败不应拖垮调用方
            report.reasons.append(f"进化异常: {type(exc).__name__}: {exc}")
        finally:
            self._release_lock()
            report.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        report.metrics["trigger"] = self.trigger.status()
        return report

    # ------------------------------------------------------------------
    # L1 即时进化
    # ------------------------------------------------------------------
    def _l1(self, report: EvolutionReport, source: Optional[Any], force: bool) -> None:
        candidates: List[Any] = []
        if source is not None:
            candidates.append(source)
        else:
            for row in self.trajectories.recent(10):
                if row.get("success") and float(row.get("score", 0)) >= 70:
                    candidates.append(row)
        if not candidates:
            report.reasons.append("无高质量成功轨迹，跳过 L1")
            return
        for record in candidates[:2]:
            created = self._create_skill(record, force, report)
            if created:
                report.skills_created.append(created)
        if report.skills_created:
            report.triggered = True
            report.actions.append(f"沉淀 {len(report.skills_created)} 个技能")
        else:
            report.reasons.append("候选轨迹未满足技能沉淀条件或与现有技能重复")

    def _create_skill(self, record: Any, force: bool,
                      report: EvolutionReport) -> Optional[str]:
        get = record.get if isinstance(record, dict) else lambda k, d=None: getattr(record, k, d)
        # 统一字段来源
        if not isinstance(record, dict):
            task = getattr(record, "task", "")
            reflection = getattr(record, "reflection", None)
            quality = float(getattr(getattr(reflection, "score", None), "total", 0.0) or 0.0)
            execution = getattr(record, "execution", None)
            success = bool(getattr(execution, "success", False))
            tool_calls = int(getattr(execution, "tool_calls", 0))
            steps = list(getattr(execution, "steps", []))
            suggestions = list(getattr(getattr(reflection, "score", None), "improvements", []))
            observation = getattr(record, "observation", None)
            domain = str(getattr(observation, "domain", "") or "general")
            flags = (bool(getattr(execution, "recovered_from_error", False)),
                     bool(getattr(execution, "user_corrected", False)),
                     bool(getattr(execution, "novel_workflow", False)))
        else:
            task = str(get("task", ""))
            quality = float(get("score", 0.0) or 0.0)
            success = bool(get("success", False))
            tool_calls = int(get("tool_calls", 0) or 0)
            steps = list(get("steps", []) or [])
            suggestions = []
            domain = str(get("domain", "general"))
            flags = (False, False, False)

        if force:
            eligible = success and quality >= 70 and bool(task)
        else:
            eligible = (success and quality >= 70
                        and (tool_calls >= self.tool_call_threshold or any(flags))
                        and bool(task))
        if not eligible:
            return None
        spec = self.skills.from_execution(task, domain, steps, [], suggestions,
                                          tags=tokenize(task)[:6])
        if self.skills.exists(spec.name) or self.skills.is_similar(spec.description, 0.8):
            report.reasons.append(f"与现有技能重复，跳过: {spec.name}")
            return None
        try:
            self.skills.create(spec, auto=True)
        except Exception as exc:
            report.reasons.append(f"技能创建失败: {exc}")
            self.memory.add(f"技能创建失败: {exc}", "experience", importance=0.3)
            return None
        return spec.name

    # ------------------------------------------------------------------
    # L2 系统级提示优化
    # ------------------------------------------------------------------
    def _l2(self, report: EvolutionReport, force: bool) -> None:
        rows = self.trajectories.recent(500)
        report.metrics["samples"] = len(rows)
        if len(rows) < self.min_samples and not force:
            report.reasons.append(f"轨迹样本不足（{len(rows)} < {self.min_samples}）")
            return

        by_scene: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            by_scene.setdefault(str(row.get("scene", "general")), []).append(row)

        for scene, samples in sorted(by_scene.items()):
            if len(samples) < max(2, self.min_samples // 2) and not force:
                continue
            baseline = sum(float(s.get("score", 0) or 0) for s in samples) / max(1, len(samples))
            tasks = [str(s.get("task", "")) for s in samples[:3] if s.get("task")]
            current = self._prompts["scenes"].get(scene)
            if current is None:
                self._prompts["scenes"][scene] = {"text": _DEFAULT_PROMPTS["general"], "version": 1,
                                                  "score": round(baseline, 2), "history": []}
                current = self._prompts["scenes"][scene]
            current_score = max(float(current.get("score", 0.0)), baseline)

            if self.evaluator is None:
                proposal = self._write_proposal(scene, current["text"], baseline)
                report.proposals.append(str(proposal))
                report.reasons.append(f"{scene}: 无评估器，仅产出提示词提案")
                continue

            best_text, best_score = current["text"], current_score
            for tag, suffix in _VARIANTS:
                candidate = current["text"] + suffix
                try:
                    scores = [clamp(float(self.evaluator(task, candidate))) for task in tasks] or [0.0]
                except Exception:
                    continue
                avg = sum(scores) / len(scores)
                if avg > best_score:
                    best_text, best_score = candidate, avg
            if best_text == current["text"]:
                report.reasons.append(f"{scene}: 候选变体无显著增益（baseline {current_score:.1f}）")
                continue
            if best_score - current_score < self.promote_delta:
                report.reasons.append(
                    f"{scene}: 增益 {best_score - current_score:.1f} 未达阈值 {self.promote_delta}")
                continue
            self._promote(scene, current, best_text, best_score, current_score)
            report.promoted.append(scene)
        if report.promoted:
            report.triggered = True
            report.actions.append(f"晋级提示词 {len(report.promoted)} 个场景")

    def _write_proposal(self, scene: str, base_text: str, baseline: float) -> Path:
        self.proposals_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        lines = [f"# 提示词提案 - {scene}", "", f"- 生成时间: {now_iso()}",
                 f"- 当前基线分: {baseline:.2f}", "", "## 当前提示词", "", base_text, ""]
        for tag, suffix in _VARIANTS:
            lines += [f"## 变体: {tag}", "", base_text + suffix, ""]
        path = self.proposals_dir / f"{scene}-{stamp}.md"
        atomic_write(path, "\n".join(lines))
        return path

    def _promote(self, scene: str, current: Dict[str, Any], text: str,
                 score: float, previous_score: float) -> None:
        history = list(current.get("history", []))
        history.append({"text": current["text"], "score": previous_score,
                        "version": int(current.get("version", 1))})
        current.update({
            "text": text, "score": round(score, 2),
            "version": int(current.get("version", 1)) + 1,
            "history": history[-20:],
        })
        self._prompts["scenes"][scene] = current
        self._save_prompts()

    def rollback(self, scene: str, version: Optional[int] = None) -> Dict[str, Any]:
        entry = self._prompts["scenes"].get(scene)
        if not entry:
            return {"ok": False, "reason": f"场景不存在: {scene}"}
        history = entry.get("history", [])
        if not history:
            return {"ok": False, "reason": "没有可回滚的历史版本"}
        target = history[-1]
        if version is not None:
            matched = [h for h in history if int(h.get("version", 0)) == int(version)]
            if not matched:
                return {"ok": False, "reason": f"版本不存在: {version}"}
            target = matched[-1]
        entry["text"] = target["text"]
        entry["score"] = float(target.get("score", 0.0))
        entry["version"] = int(target.get("version", 1))
        entry["history"] = [h for h in history if h is not target]
        self._prompts["scenes"][scene] = entry
        self._save_prompts()
        return {"ok": True, "scene": scene, "version": entry["version"]}

    # ------------------------------------------------------------------
    # L3 模型级轨迹导出
    # ------------------------------------------------------------------
    def _l3(self, report: EvolutionReport, force: bool) -> None:
        if not self.l3_enabled and not force:
            report.reasons.append("L3 已禁用（evolution.l3.enabled=false）")
            return
        path = self.trajectories.export_alpaca(min_score=self.min_quality)
        size = path.stat().st_size if path.exists() else 0
        report.triggered = True
        report.actions.append(f"导出训练样本: {path}（{size} bytes）")
        report.metrics.update({"export_path": str(path), "bytes": size,
                               "samples": self._count_samples(path)})

    @staticmethod
    def _count_samples(path: Path) -> int:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return len(data) if isinstance(data, list) else 0
        except (OSError, json.JSONDecodeError):
            return 0

    # ------------------------------------------------------------------
    def status(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "prompts": {scene: {"version": v["version"], "score": v["score"]}
                        for scene, v in self._prompts["scenes"].items()},
            "proposals": len(list(self.proposals_dir.glob("*.md"))) if self.proposals_dir.exists() else 0,
            "lock": self.lock_path.exists(),
        }
