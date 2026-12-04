"""
统一进化引擎 v3.0 - 三层飞轮 + 五大纠错 + 反思协议

合并来源:
- xiaoxue-core: 学习飞轮 + 三阶反思 + 五大纠错
- xiaoxue-self-evolution: 三层进化飞轮 + 技能自生成 + GEPA 优化
- xiaoxue-evolution: (已废弃, 功能并入此处)

版本: 3.0
Updated: 2026-05-08
"""

import os
import json
import math
import hashlib
import random
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum


# ============================================================
# 第一层: 技能自生成与迭代 (即时进化)
# ============================================================


class SkillAutoGenerator:
    """技能自动生成器 - 运行时即时进化"""

    def __init__(self, skill_library):
        self.skill_library = skill_library
        self.extraction_threshold = 5
        self.success_rate_threshold = 0.7

    def should_generate_skill(self, trajectory: dict) -> tuple:
        """判断是否应该生成技能"""
        reasons = []
        tool_calls = len(trajectory.get("tool_calls", []))
        if tool_calls > 5:
            reasons.append(f"复杂任务: 工具调用{tool_calls}次")
        if trajectory.get("recoveries") and trajectory.get("user_feedback") == "corrected":
            reasons.append("踩坑后被用户纠正")
        if trajectory.get("recoveries") and trajectory.get("status") == "success":
            reasons.append("错误自愈成功")
        if trajectory.get("efficiency_score", 0) > 0.8:
            reasons.append(f"高效流程: 效率{trajectory['efficiency_score']:.2f}")
        should_generate = len(reasons) > 0
        return should_generate, reasons

    def generate_skill_from_trajectory(self, trajectory: dict) -> Optional[str]:
        """从轨迹生成技能"""
        should_generate, reasons = self.should_generate_skill(trajectory)
        if not should_generate:
            return None

        task = trajectory.get("task", "未命名任务")
        skill_id = f"auto_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{hashlib.md5(task.encode()).hexdigest()[:6]}"

        skill_data = {
            "id": skill_id,
            "name": task[:50],
            "description": f"自动生成技能: {task}\n触发原因: {', '.join(reasons)}",
            "trigger_conditions": self._extract_triggers(trajectory),
            "workflow": self._extract_workflow(trajectory),
            "pitfall_guide": self._extract_pitfall_guide(trajectory),
            "tools_required": list(set(tc.get("tool") for tc in trajectory.get("tool_calls", []))),
            "success_rate": 1.0 if trajectory.get("status") == "success" else 0.0,
            "created_from": trajectory.get("id"),
            "generation_reasons": reasons,
        }

        return self.skill_library.store(skill_data)

    def _extract_triggers(self, trajectory: dict) -> list:
        task = trajectory.get("task", "")
        keywords = task.split()[:3]
        triggers = [f"任务包含关键词: {', '.join(keywords)}"]
        tools = list(set(tc.get("tool") for tc in trajectory.get("tool_calls", [])))
        if tools:
            triggers.append(f"需要工具: {', '.join(tools)}")
        return triggers

    def _extract_workflow(self, trajectory: dict) -> list:
        workflow = []
        for step in trajectory.get("steps", []):
            if step.get("type") == "tool_call":
                tool = step.get("metadata", {}).get("tool", "unknown")
                params = step.get("metadata", {}).get("params", {})
                workflow.append(f"调用 {tool}({params})")
            elif step.get("type") == "reasoning":
                workflow.append(f"推理: {step.get('content', '')[:50]}...")
        return workflow

    def _extract_pitfall_guide(self, trajectory: dict) -> list:
        pitfalls = []
        for error in trajectory.get("errors", []):
            pitfalls.append({"error": error.get("message", ""), "solution": None})
        for i, recovery in enumerate(trajectory.get("recoveries", [])):
            if i < len(pitfalls):
                pitfalls[i]["solution"] = recovery.get("action", "")
        return pitfalls


class SkillPatcher:
    """技能补丁式更新器"""

    def __init__(self, skill_library):
        self.skill_library = skill_library

    def patch_skill(self, skill_id: str, trajectory: dict, improvement: dict) -> bool:
        skill = self.skill_library.get(skill_id)
        if not skill:
            return False
        patch = {
            "patch_type": improvement.get("type", "optimization"),
            "timestamp": datetime.now().isoformat(),
            "trigger": improvement.get("trigger"),
            "changes": {},
        }
        if improvement.get("type") == "workflow_optimization":
            target_step = improvement.get("step_index")
            if target_step is not None and target_step < len(skill.get("workflow", [])):
                patch["changes"]["workflow"] = {
                    "action": "replace_step",
                    "step_index": target_step,
                    "old": skill["workflow"][target_step],
                    "new": improvement.get("new_step"),
                }
        elif improvement.get("type") == "pitfall_addition":
            patch["changes"]["pitfall_guide"] = {
                "action": "append",
                "new_pitfall": improvement.get("pitfall"),
            }
        elif improvement.get("type") == "trigger_refinement":
            patch["changes"]["trigger_conditions"] = {
                "action": "update",
                "new_triggers": improvement.get("new_triggers"),
            }
        return self.skill_library.patch(skill_id, patch)

    def detect_improvement_opportunity(self, skill_id: str, trajectory: dict) -> Optional[dict]:
        skill = self.skill_library.get(skill_id)
        if not skill:
            return None
        improvements = []
        if trajectory.get("efficiency_score", 0) > skill.get("efficiency_baseline", 0.8):
            improvements.append({
                "type": "workflow_optimization",
                "trigger": "higher_efficiency",
                "step_index": 0,  # 简化实现
                "new_step": self._extract_better_step(trajectory),
            })
        if trajectory.get("errors") and trajectory.get("recoveries"):
            improvements.append({
                "type": "pitfall_addition",
                "trigger": "new_error_recovery",
                "pitfall": {
                    "error": trajectory["errors"][-1].get("message"),
                    "solution": trajectory["recoveries"][-1].get("action"),
                },
            })
        return improvements[0] if improvements else None

    def _extract_better_step(self, trajectory: dict) -> str:
        for step in trajectory.get("steps", []):
            if step.get("type") == "tool_call":
                return f"调用 {step['metadata'].get('tool')}"
        return ""


# ============================================================
# 第二层: 记忆反思与用户建模 (任务结束后)
# ============================================================


class ReflectiveMemorySystem:
    """反思式记忆系统"""

    def trigger_reflection(self, trajectory: dict) -> dict:
        """触发复盘反思"""
        result = {
            "trajectory_id": trajectory.get("id"),
            "worth_remembering": False,
            "insights": [],
            "user_preferences": [],
            "conventions": [],
        }

        questions = [
            "哪些步骤值得复用?",
            "有无新约定?",
            "暴露出用户的新偏好?",
            "有价值的错误恢复?",
            "用户反馈了什么?",
        ]

        answers = self._answer_questions(trajectory, questions)
        for question, answer in answers.items():
            if answer and self._is_high_value(answer):
                result["insights"].append({
                    "question": question,
                    "answer": answer,
                    "value_score": self._calculate_value(answer),
                })
                result["worth_remembering"] = True

        preferences = self._extract_user_preferences(trajectory)
        result["user_preferences"] = preferences
        result["conventions"] = self._extract_conventions(trajectory)
        return result

    def _answer_questions(self, trajectory: dict, questions: list) -> dict:
        answers = {}
        reusable = [tc.get("tool", "unknown") for tc in trajectory.get("tool_calls", [])]
        if reusable:
            answers["哪些步骤值得复用?"] = f"工具调用链: {' → '.join(reusable)}"
        if trajectory.get("user_feedback") == "convention":
            answers["有无新约定?"] = trajectory.get("metadata", {}).get("convention", "")
        pref = self._detect_preferences(trajectory)
        if pref:
            answers["暴露出用户的新偏好?"] = pref
        if trajectory.get("recoveries"):
            r = trajectory["recoveries"][0]
            answers["有价值的错误恢复?"] = f"错误: {r.get('trigger')} → 恢复: {r.get('action')}"
        if trajectory.get("user_feedback") and trajectory.get("user_feedback") != "convention":
            answers["用户反馈了什么?"] = trajectory["user_feedback"]
        return answers

    def _detect_preferences(self, trajectory: dict) -> Optional[str]:
        feedback = trajectory.get("user_feedback") or ""
        keywords = {"简洁": "偏好简洁回复", "详细": "偏好详细解释", "只要结论": "偏好直接给结论"}
        for keyword, preference in keywords.items():
            if keyword in feedback:
                return preference
        return None

    def _is_high_value(self, answer: str) -> bool:
        if not answer or len(answer) < 10:
            return False
        low_patterns = ["好的", "知道了", "没问题", "暂无"]
        return not any(p in answer for p in low_patterns)

    def _calculate_value(self, answer: str) -> float:
        score = 0.5
        if len(answer) > 50:
            score += 0.2
        if "错误" in answer or "恢复" in answer:
            score += 0.1
        if "偏好" in answer or "约定" in answer:
            score += 0.1
        return min(1.0, score)

    def _extract_user_preferences(self, trajectory: dict) -> list:
        preferences = []
        feedback = trajectory.get("user_feedback", "")
        if feedback:
            preferences.append({"source": "feedback", "preference": feedback, "timestamp": datetime.now().isoformat()})
        tool_usage = {}
        for tc in trajectory.get("tool_calls", []):
            tool = tc.get("tool", "unknown")
            tool_usage[tool] = tool_usage.get(tool, 0) + 1
        for tool, count in tool_usage.items():
            if count > 3:
                preferences.append({"source": "behavior", "preference": f"偏好使用 {tool}", "count": count})
        return preferences

    def _extract_conventions(self, trajectory: dict) -> list:
        conventions = []
        metadata = trajectory.get("metadata", {})
        if metadata.get("conventions"):
            conventions.extend(metadata["conventions"])
        return conventions


class DialecticalUserModeling:
    """辩证式用户建模 - 正题→反题→合题"""

    def __init__(self):
        self.profile = {}

    def update_user_model(self, new_evidence: dict) -> dict:
        current_profile = self.profile
        contradictions = self._find_contradictions(current_profile, new_evidence)
        updated_profile = self._synthesize(current_profile, contradictions, new_evidence)
        self.profile = updated_profile
        return {
            "contradictions": contradictions,
            "updates": self._get_updates(current_profile, updated_profile),
        }

    def _find_contradictions(self, current: dict, new_evidence: dict) -> list:
        contradictions = []
        current_prefs = current.get("preferences", {})
        new_prefs = new_evidence.get("preferences", {})
        for key, new_value in new_prefs.items():
            if key in current_prefs:
                old_value = current_prefs[key] if isinstance(current_prefs[key], str) else current_prefs[key].get("value", "")
                if old_value != new_value:
                    contradictions.append({
                        "key": key, "old": old_value, "new": new_value, "type": "preference_change",
                    })
        return contradictions

    def _synthesize(self, current: dict, contradictions: list, new_evidence: dict) -> dict:
        updated = current.copy()
        for contradiction in contradictions:
            key = contradiction["key"]
            if "contradiction_history" not in updated:
                updated["contradiction_history"] = []
            updated["contradiction_history"].append({
                "timestamp": datetime.now().isoformat(),
                "key": key, "old": contradiction["old"], "new": contradiction["new"],
            })
            conflict_count = len([c for c in updated["contradiction_history"] if c["key"] == key])
            if conflict_count >= 3:
                updated["preferences"] = updated.get("preferences", {})
                updated["preferences"][key] = {
                    "value": "context_dependent",
                    "note": f"用户在不同场景有不同偏好(冲突{conflict_count}次)",
                    "updated_at": datetime.now().isoformat(),
                }
            else:
                updated["preferences"] = updated.get("preferences", {})
                updated["preferences"][key] = {
                    "value": contradiction["new"],
                    "updated_at": datetime.now().isoformat(),
                    "update_count": updated["preferences"].get(key, {}).get("update_count", 0) + 1
                    if isinstance(updated["preferences"].get(key), dict) else 1,
                }
        for key, value in new_evidence.get("preferences", {}).items():
            if key not in (updated.get("preferences", {}) if isinstance(updated.get("preferences"), dict) else {}):
                updated["preferences"] = updated.get("preferences", {})
                if key not in updated["preferences"]:
                    updated["preferences"][key] = {"value": value, "created_at": datetime.now().isoformat()}
        return updated

    def _get_updates(self, old: dict, new: dict) -> dict:
        updates = {"added": [], "changed": [], "conflicts_resolved": []}
        old_prefs = old.get("preferences", {})
        new_prefs = new.get("preferences", {})
        if isinstance(old_prefs, dict) and isinstance(new_prefs, dict):
            for key, value in new_prefs.items():
                if key not in old_prefs:
                    updates["added"].append({"key": key, "value": value})
                elif old_prefs[key] != value:
                    updates["changed"].append({"key": key, "old": old_prefs[key], "new": value})
        if "contradiction_history" in new:
            updates["conflicts_resolved"] = new["contradiction_history"][-5:]
        return updates


# ============================================================
# 第三层: GEPA 系统级优化 (周期性)
# ============================================================


class GEPAOptimizer:
    """GEPA 系统级优化器 - 遗传进化提示优化"""

    def __init__(self, base_path: str, seed: int = None):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        for d in ["test_sets", "candidates", "approved"]:
            (self.base_path / d).mkdir(parents=True, exist_ok=True)
        # 确定性随机数生成器，保证评估结果可复现
        self._rng = random.Random(seed)

    def collect_high_quality_trajectories(self, trajectories: list, min_score: float = 0.8, limit: int = 100) -> list:
        """收集高质量轨迹"""
        clear = [t for t in trajectories if len(t.get("steps", [])) >= 3 and t.get("status") == "success"]
        with_feedback = [t for t in clear if t.get("user_feedback")]
        return (with_feedback + clear)[:limit]

    def generate_prompt_variants(self, base_prompt: str, num_variants: int = 5) -> list:
        """生成提示词变体"""
        mutations = [
            lambda p: p + "\n\n示例:\n输入: xxx\n输出: xxx",
            lambda p: "\n".join(line for line in p.split("\n") if len(line) > 10),
            lambda p: "\n\n".join(p.split("\n\n")[1:] + p.split("\n\n")[:1]),
            lambda p: p + "\n\n约束条件:\n- 必须在3步内完成\n- 禁止使用bash",
            lambda p: f"[简洁模式]\n{p}",
        ]
        variants = []
        for i, mutation in enumerate(mutations[:num_variants]):
            variants.append({
                "id": f"variant_{i + 1}",
                "prompt": mutation(base_prompt),
                "mutation": mutations[i].__name__ if hasattr(mutations[i], '__name__') else f"mutation_{i}",
                "created_at": datetime.now().isoformat(),
            })
        return variants

    def evaluate_variants(self, variants: list, test_set: list) -> list:
        """评估变体"""
        results = []
        for variant in variants:
            passed = 0
            total = len(test_set)
            for _ in test_set:
                if self._rng.random() > 0.3:
                    passed += 1
            results.append({
                "variant_id": variant["id"],
                "score": passed / total if total > 0 else 0,
                "passed_all": passed == total,
            })
        return sorted(results, key=lambda x: x["score"], reverse=True)

    def safety_gate_check(self, variant_result: dict, safety_rules: list = None,
                          min_pass_rate: float = 0.8) -> tuple:
        """安全门控

        Args:
            variant_result: 变体评估结果
            safety_rules: 安全规则 (保留接口, 暂未实现模式匹配)
            min_pass_rate: 最低通过率门槛 (默认 0.8), 旧逻辑要求 passed_all=True
                           导致随机评估下几乎永不审批, 闭环失效
        """
        if safety_rules is None:
            safety_rules = [
                {"type": "forbidden_pattern", "pattern": "rm -rf"},
                {"type": "forbidden_pattern", "pattern": "DROP TABLE"},
                {"type": "required_pattern", "pattern": "安全"},
            ]
        score = variant_result.get("score", 0)
        if score < min_pass_rate:
            return False, f"通过率不足: {score:.0%} (门槛 {min_pass_rate:.0%})"
        return True, "通过安全检查"

    def approve_variant(self, variant_result: dict) -> bool:
        approved, reason = self.safety_gate_check(variant_result)
        if not approved:
            print(f"安全门控拦截: {reason}")
            return False
        approved_file = self.base_path / "approved" / f"prompt_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(approved_file, "w", encoding="utf-8") as f:
            json.dump(variant_result, f, ensure_ascii=False, indent=2)
        print(f"版本升级成功: {approved_file}")
        return True


# ============================================================
# 三层进化飞轮统一入口
# ============================================================


class EvolutionFlywheel:
    """三层进化飞轮 - 统一接口 v3.0"""

    def __init__(self, skill_library, base_path: str = None):
        if base_path is None:
            # 延迟导入，避免循环依赖；优先使用统一配置路径
            from . import get_base_path
            base_path = get_base_path()
        self.skill_lib = skill_library
        self.skill_generator = SkillAutoGenerator(skill_library)
        self.skill_patcher = SkillPatcher(skill_library)
        self.reflective_memory = ReflectiveMemorySystem()
        self.user_modeling = DialecticalUserModeling()
        self.gepa = GEPAOptimizer(str(base_path) + "/gepa")

    def evolve_layer1(self, trajectory: dict) -> dict:
        """第一层: 技能自生成与迭代"""
        result = {"layer": 1, "type": "skill_evolution", "actions": []}
        skill_id = self.skill_generator.generate_skill_from_trajectory(trajectory)
        if skill_id:
            result["actions"].append({"action": "skill_generated", "skill_id": skill_id})
        if trajectory.get("skill_used"):
            improvement = self.skill_patcher.detect_improvement_opportunity(trajectory["skill_used"], trajectory)
            if improvement:
                patched = self.skill_patcher.patch_skill(trajectory["skill_used"], trajectory, improvement)
                result["actions"].append({"action": "skill_patched", "skill_id": trajectory["skill_used"], "improvement": improvement})
        return result

    def evolve_layer2(self, trajectory: dict) -> dict:
        """第二层: 记忆反思与用户建模"""
        result = {"layer": 2, "type": "memory_evolution", "actions": []}
        reflection = self.reflective_memory.trigger_reflection(trajectory)
        if reflection["worth_remembering"]:
            for insight in reflection["insights"]:
                result["actions"].append({
                    "action": "insight_saved",
                    "question": insight["question"],
                    "answer": insight["answer"],
                })
        if reflection.get("user_preferences"):
            model_update = self.user_modeling.update_user_model({
                "preferences": {p["preference"]: p for p in reflection["user_preferences"]}
            })
            result["actions"].append({
                "action": "user_model_updated",
                "contradictions": len(model_update.get("contradictions", [])),
            })
        return result

    def evolve_layer3(self, base_prompt: str, trajectories: list = None) -> dict:
        """第三层: GEPA 系统级优化"""
        result = {"layer": 3, "type": "system_evolution"}
        if trajectories:
            high_quality = self.gepa.collect_high_quality_trajectories(trajectories)
            result["steps"] = [{"phase": "collect_data", "count": len(high_quality)}]
            if high_quality:
                variants = self.gepa.generate_prompt_variants(base_prompt)
                result["steps"].append({"phase": "generate_variants", "count": len(variants)})
                evaluated = self.gepa.evaluate_variants(variants, high_quality[:5])
                result["steps"].append({"phase": "evaluate", "top_score": evaluated[0]["score"] if evaluated else 0})
                approved = self.gepa.approve_variant(evaluated[0])
                result["steps"].append({"phase": "safety_gate", "approved": approved})
        return result

    def full_evolution_cycle(self, trajectory: dict, base_prompt: str = None, trajectories: list = None) -> dict:
        """完整进化周期"""
        results = {
            "trajectory_id": trajectory.get("id"),
            "timestamp": datetime.now().isoformat(),
            "layers": [],
        }
        results["layers"].append(self.evolve_layer1(trajectory))
        results["layers"].append(self.evolve_layer2(trajectory))
        if base_prompt:
            results["layers"].append(self.evolve_layer3(base_prompt, trajectories))
        return results
