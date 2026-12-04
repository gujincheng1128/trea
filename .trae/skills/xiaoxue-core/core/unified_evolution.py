"""
统一进化引擎 v2.0 - 三层飞轮 + 八步演化 + 触发检测

合并来源:
- xiaoxue-core: 三层进化飞轮 + 技能自生成
- xiaoxue-hermes-workflow: 八步演化 + 触发检测
- xiaoxue-self-evolution: GEPA 优化

功能:
- L1 即时进化: 技能自生成、补丁更新
- L2 任务后进化: 记忆反思、用户建模
- L3 周期性进化: GEPA 系统优化
- 触发检测: 自动判断是否需要进化
- 八步演化: 完整的进化流程

版本: 2.0
Created: 2026-05-20
"""

import os
import json
import hashlib
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum


class EvolutionTrigger(Enum):
    """进化触发类型"""
    ERROR_RATE = "error_rate"           # 错误率过高
    KNOWLEDGE_GAP = "knowledge_gap"     # 知识缺口
    PERFORMANCE_DROP = "performance_drop"  # 性能下降
    TIME_BASED = "time_based"           # 定期触发
    PROACTIVE = "proactive"             # 主动检查


class EvolutionStage(Enum):
    """进化阶段"""
    TRIGGER_DETECTION = "trigger_detection"    # 触发检测
    SELF_REVIEW = "self_review"                # 自我复盘
    GAP_IDENTIFICATION = "gap_identification"  # 缺口识别
    INTERNAL_LEARNING = "internal_learning"    # 内源学习
    ITERATIVE_OPTIMIZATION = "iterative_optimization"  # 迭代优化
    DEEP_INTEGRATION = "deep_integration"      # 深度融合
    KNOWLEDGE_DISTILLATION = "knowledge_distillation"  # 知识蒸馏
    DREAM_CONSOLIDATION = "dream_consolidation"  # 梦境巩固


@dataclass
class EvolutionTriggerResult:
    """触发检测结果"""
    triggered: bool
    trigger_type: EvolutionTrigger
    score: float  # 0-100
    priority: str  # low/medium/high/urgent
    reasons: List[str]


@dataclass
class EvolutionResult:
    """进化结果"""
    success: bool
    stage: EvolutionStage
    improvements: List[str]
    new_knowledge: List[str]
    skills_generated: List[str]
    metrics_before: Dict
    metrics_after: Dict
    duration_ms: float


class EvolutionEngine:
    """统一进化引擎"""
    
    # 触发条件权重
    TRIGGER_WEIGHTS = {
        EvolutionTrigger.ERROR_RATE: 0.25,
        EvolutionTrigger.KNOWLEDGE_GAP: 0.30,
        EvolutionTrigger.PERFORMANCE_DROP: 0.20,
        EvolutionTrigger.TIME_BASED: 0.10,
        EvolutionTrigger.PROACTIVE: 0.15,
    }
    
    # 触发阈值
    TRIGGER_THRESHOLDS = {
        "evolution": 40,      # >= 40 启动演化
        "high_priority": 60,  # >= 60 高优先级
        "urgent": 80,         # >= 80 紧急
    }
    
    # 错误率阈值
    ERROR_RATE_THRESHOLD = 0.10  # > 10%
    
    # 知识缺口阈值
    KNOWLEDGE_GAP_THRESHOLD = 2  # 未解问题 >= 2
    
    # 性能下降阈值
    PERFORMANCE_DROP_THRESHOLD = 0.10  # >= 10%
    
    # 时间间隔阈值
    TIME_BASED_DAYS = 7  # 距上次进化 >= 7天
    PROACTIVE_HOURS = 24  # 距上次检查 >= 24h
    
    def __init__(self, memory_system=None, skill_library=None):
        """
        Args:
            memory_system: 记忆系统实例
            skill_library: 技能库实例
        """
        self.memory_system = memory_system
        self.skill_library = skill_library
        
        # 进化历史
        self.evolution_history: List[EvolutionResult] = []
        self.last_evolution_time: Optional[datetime] = None
        self.last_check_time: Optional[datetime] = None
        
        # 指标追踪 (多线程安全: 通过 _lock 保护读写)
        self._lock = threading.Lock()
        self.metrics = {
            "error_rate": 0.0,
            "knowledge_gaps": 0,
            "performance_score": 100.0,
            "reuse_rate": 0.0,
            "quality_avg": 75.0,
        }
        
        # L1 即时进化器
        self.skill_generator = SkillAutoGenerator(skill_library)
    
    # ========== L1 即时进化 ==========
    
    def evolve_immediate(self, trajectory: Dict) -> Optional[str]:
        """L1 即时进化：技能自生成
        
        Args:
            trajectory: 任务执行轨迹
            
        Returns:
            生成的技能ID（如果生成）
        """
        should_generate, reasons = self.skill_generator.should_generate_skill(trajectory)
        
        if should_generate:
            skill_id = self.skill_generator.generate_skill_from_trajectory(trajectory)
            if skill_id:
                self._record_evolution(
                    EvolutionStage.ITERATIVE_OPTIMIZATION,
                    improvements=[f"生成技能: {skill_id}"],
                    skills_generated=[skill_id]
                )
            return skill_id
        
        return None
    
    # ========== L2 任务后进化 ==========
    
    def evolve_post_task(self, task_result: Dict, reflection: Dict) -> EvolutionResult:
        """L2 任务后进化：记忆反思 + 用户建模
        
        Args:
            task_result: 任务结果
            reflection: 反思结果
            
        Returns:
            进化结果
        """
        start_time = datetime.now()
        improvements = []
        new_knowledge = []
        
        # 1. 自我复盘
        review_findings = self._self_review(task_result)
        improvements.extend(review_findings)
        
        # 2. 缺口识别
        gaps = self._identify_gaps(reflection)
        new_knowledge.extend(gaps.get("missing_knowledge", []))
        
        # 3. 内源学习
        learned = self._internal_learning(gaps)
        improvements.extend(learned)
        
        # 4. 更新指标
        self._update_metrics(task_result)
        
        duration = (datetime.now() - start_time).total_seconds() * 1000
        
        result = EvolutionResult(
            success=True,
            stage=EvolutionStage.SELF_REVIEW,
            improvements=improvements,
            new_knowledge=new_knowledge,
            skills_generated=[],
            metrics_before=self.metrics.copy(),
            metrics_after=self.metrics.copy(),
            duration_ms=duration
        )
        
        self._record_evolution_result(result)
        return result
    
    # ========== L3 周期性进化 ==========
    
    def evolve_periodic(self, force: bool = False) -> Optional[EvolutionResult]:
        """L3 周期性进化：GEPA 系统优化
        
        Args:
            force: 是否强制执行
            
        Returns:
            进化结果（如果执行）
        """
        # 检查是否需要进化
        trigger_result = self.check_evolution_trigger()
        
        if not force and not trigger_result.triggered:
            return None
        
        start_time = datetime.now()
        improvements = []
        new_knowledge = []
        skills_generated = []
        
        metrics_before = self.metrics.copy()
        
        # 执行八步演化
        # 1. 触发检测（已完成）
        
        # 2. 自我复盘
        review = self._self_review_periodic()
        improvements.extend(review)
        
        # 3. 缺口识别
        gaps = self._identify_gaps_periodic()
        new_knowledge.extend(gaps.get("missing_knowledge", []))
        
        # 4. 内源学习
        learned = self._internal_learning(gaps)
        improvements.extend(learned)
        
        # 5. 迭代优化
        optimized = self._iterative_optimization()
        improvements.extend(optimized)
        
        # 6. 深度融合
        integrated = self._deep_integration()
        improvements.extend(integrated)
        
        # 7. 知识蒸馏
        distilled = self._knowledge_distillation()
        new_knowledge.extend(distilled)
        
        # 8. 梦境巩固
        consolidated = self._dream_consolidation()
        improvements.extend(consolidated)
        
        # 更新指标
        self._update_metrics_periodic()
        
        duration = (datetime.now() - start_time).total_seconds() * 1000
        
        result = EvolutionResult(
            success=True,
            stage=EvolutionStage.DREAM_CONSOLIDATION,
            improvements=improvements,
            new_knowledge=new_knowledge,
            skills_generated=skills_generated,
            metrics_before=metrics_before,
            metrics_after=self.metrics.copy(),
            duration_ms=duration
        )
        
        self._record_evolution_result(result)
        self.last_evolution_time = datetime.now()
        
        return result
    
    # ========== 触发检测 ==========
    
    def check_evolution_trigger(self) -> EvolutionTriggerResult:
        """检查是否需要触发进化
        
        Returns:
            触发检测结果
        """
        # 线程安全: 取 metrics 快照, 避免遍历过程中被其他线程改写
        with self._lock:
            metrics = self.metrics.copy()
            last_evolution_time = self.last_evolution_time
            last_check_time = self.last_check_time
        
        score = 0.0
        reasons = []
        trigger_type = EvolutionTrigger.PROACTIVE
        
        # 1. 错误率检查
        if metrics["error_rate"] > self.ERROR_RATE_THRESHOLD:
            error_score = metrics["error_rate"] * 100
            score += error_score * self.TRIGGER_WEIGHTS[EvolutionTrigger.ERROR_RATE]
            reasons.append(f"错误率过高: {metrics['error_rate']:.1%}")
            trigger_type = EvolutionTrigger.ERROR_RATE
        
        # 2. 知识缺口检查
        if metrics["knowledge_gaps"] >= self.KNOWLEDGE_GAP_THRESHOLD:
            gap_score = metrics["knowledge_gaps"] * 10
            score += gap_score * self.TRIGGER_WEIGHTS[EvolutionTrigger.KNOWLEDGE_GAP]
            reasons.append(f"知识缺口: {metrics['knowledge_gaps']}个未解问题")
            if trigger_type == EvolutionTrigger.PROACTIVE:
                trigger_type = EvolutionTrigger.KNOWLEDGE_GAP
        
        # 3. 性能下降检查
        if metrics["performance_score"] < 90:
            drop = 100 - metrics["performance_score"]
            if drop >= self.PERFORMANCE_DROP_THRESHOLD * 100:
                score += drop * self.TRIGGER_WEIGHTS[EvolutionTrigger.PERFORMANCE_DROP]
                reasons.append(f"性能下降: {drop:.1f}%")
                if trigger_type == EvolutionTrigger.PROACTIVE:
                    trigger_type = EvolutionTrigger.PERFORMANCE_DROP
        
        # 4. 时间检查
        if last_evolution_time:
            days_since = (datetime.now() - last_evolution_time).days
            if days_since >= self.TIME_BASED_DAYS:
                score += 100 * self.TRIGGER_WEIGHTS[EvolutionTrigger.TIME_BASED]
                reasons.append(f"距上次进化: {days_since}天")
                if trigger_type == EvolutionTrigger.PROACTIVE:
                    trigger_type = EvolutionTrigger.TIME_BASED
        
        # 5. 主动检查
        hours_since_check = 0
        if last_check_time:
            hours_since_check = (datetime.now() - last_check_time).total_seconds() / 3600
        
        if hours_since_check >= self.PROACTIVE_HOURS:
            score += 50 * self.TRIGGER_WEIGHTS[EvolutionTrigger.PROACTIVE]
            reasons.append(f"距上次检查: {hours_since_check:.1f}小时")
        
        with self._lock:
            self.last_check_time = datetime.now()
        
        # 分数归一化到 0-100, 防止高频累加导致溢出 (压测曾出现 score=6027)
        score = min(100.0, score)
        
        # 确定优先级
        triggered = score >= self.TRIGGER_THRESHOLDS["evolution"]
        if score >= self.TRIGGER_THRESHOLDS["urgent"]:
            priority = "urgent"
        elif score >= self.TRIGGER_THRESHOLDS["high_priority"]:
            priority = "high"
        elif score >= self.TRIGGER_THRESHOLDS["evolution"]:
            priority = "medium"
        else:
            priority = "low"
        
        return EvolutionTriggerResult(
            triggered=triggered,
            trigger_type=trigger_type,
            score=score,
            priority=priority,
            reasons=reasons
        )
    
    # ========== 私有方法 ==========
    
    def _self_review(self, task_result: Dict) -> List[str]:
        """自我复盘"""
        findings = []
        
        if task_result.get("success"):
            findings.append("任务成功完成")
        else:
            findings.append(f"任务失败: {task_result.get('error', '未知原因')}")
        
        efficiency = task_result.get("efficiency_score", 0)
        if efficiency > 0.8:
            findings.append(f"高效执行: 效率分 {efficiency:.2f}")
        
        return findings
    
    def _self_review_periodic(self) -> List[str]:
        """周期性自我复盘"""
        findings = []
        
        # 复用率分析
        if self.metrics["reuse_rate"] < 0.3:
            findings.append(f"复用率偏低: {self.metrics['reuse_rate']:.1%}，需优化复用策略")
        
        # 质量分析
        if self.metrics["quality_avg"] < 75:
            findings.append(f"平均质量偏低: {self.metrics['quality_avg']:.1f}，需提升输出质量")
        
        return findings
    
    def _identify_gaps(self, reflection: Dict) -> Dict:
        """识别知识缺口"""
        gaps = {
            "missing_knowledge": [],
            "weak_areas": [],
        }
        
        if "improvements" in reflection:
            for imp in reflection["improvements"]:
                if "缺少" in imp or "不足" in imp:
                    gaps["missing_knowledge"].append(imp)
        
        return gaps
    
    def _identify_gaps_periodic(self) -> Dict:
        """周期性缺口识别"""
        gaps = {
            "missing_knowledge": [],
            "weak_areas": [],
        }
        
        # 基于指标识别
        if self.metrics["error_rate"] > 0.05:
            gaps["weak_areas"].append("错误处理能力")
        
        if self.metrics["reuse_rate"] < 0.3:
            gaps["weak_areas"].append("经验复用能力")
        
        return gaps
    
    def _internal_learning(self, gaps: Dict) -> List[str]:
        """内源学习"""
        learned = []
        
        # 从记忆系统中学习
        if self.memory_system:
            for gap in gaps.get("missing_knowledge", []):
                # 搜索相关记忆
                if hasattr(self.memory_system, 'search_warm'):
                    results = self.memory_system.search_warm(gap, top_k=3)
                    if results:
                        learned.append(f"从记忆中学习: {gap}")
        
        return learned
    
    def _iterative_optimization(self) -> List[str]:
        """迭代优化"""
        optimizations = []
        
        # 优化复用策略
        if self.metrics["reuse_rate"] < 0.3:
            optimizations.append("优化复用匹配算法，降低阈值")
        
        # 优化质量评分
        if self.metrics["quality_avg"] < 75:
            optimizations.append("调整八维度评分权重，强化深度分析")
        
        return optimizations
    
    def _deep_integration(self) -> List[str]:
        """深度融合"""
        integrations = []
        
        # 整合知识网络
        if self.memory_system:
            integrations.append("整合知识网络，建立概念关联")
        
        return integrations
    
    def _knowledge_distillation(self) -> List[str]:
        """知识蒸馏"""
        distilled = []
        
        # 从进化历史中提取知识
        if self.evolution_history:
            for result in self.evolution_history[-10:]:
                distilled.extend(result.new_knowledge)
        
        return distilled[:5]  # 最多返回5条
    
    def _dream_consolidation(self) -> List[str]:
        """梦境巩固"""
        consolidations = []
        
        # 固化学习成果
        if self.memory_system:
            consolidations.append("固化学习成果到长期记忆")
        
        return consolidations
    
    def update_metric(self, key: str, value: float, op: str = "set") -> None:
        """线程安全地更新单个指标

        Args:
            key: 指标名 (error_rate / knowledge_gaps / performance_score / reuse_rate / quality_avg)
            value: 新值
            op: 操作类型 (set=赋值 / add=累加 / sub=递减)
        """
        with self._lock:
            if op == "add":
                self.metrics[key] = self.metrics.get(key, 0) + value
            elif op == "sub":
                self.metrics[key] = self.metrics.get(key, 0) - value
            else:
                self.metrics[key] = value
    
    def _update_metrics(self, task_result: Dict):
        """更新指标"""
        with self._lock:
            # 更新错误率
            if not task_result.get("success"):
                self.metrics["error_rate"] = min(1.0, self.metrics["error_rate"] + 0.05)
            else:
                self.metrics["error_rate"] = max(0.0, self.metrics["error_rate"] - 0.01)
            
            # 更新质量
            if "quality_score" in task_result:
                self.metrics["quality_avg"] = (
                    self.metrics["quality_avg"] * 0.9 + task_result["quality_score"] * 0.1
                )
    
    def _update_metrics_periodic(self):
        """周期性更新指标"""
        with self._lock:
            # 重置部分指标
            self.metrics["knowledge_gaps"] = 0
            
            # 提升性能分数
            self.metrics["performance_score"] = min(100, self.metrics["performance_score"] + 5)
    
    def _record_evolution(self, stage: EvolutionStage, improvements: List[str] = None,
                          skills_generated: List[str] = None):
        """记录进化事件"""
        result = EvolutionResult(
            success=True,
            stage=stage,
            improvements=improvements or [],
            new_knowledge=[],
            skills_generated=skills_generated or [],
            metrics_before=self.metrics.copy(),
            metrics_after=self.metrics.copy(),
            duration_ms=0
        )
        self.evolution_history.append(result)
    
    def _record_evolution_result(self, result: EvolutionResult):
        """记录进化结果"""
        self.evolution_history.append(result)
        
        # 保持历史记录在合理范围
        if len(self.evolution_history) > 100:
            self.evolution_history = self.evolution_history[-100:]
    
    def get_evolution_stats(self) -> Dict:
        """获取进化统计"""
        return {
            "total_evolutions": len(self.evolution_history),
            "last_evolution": self.last_evolution_time.isoformat() if self.last_evolution_time else None,
            "current_metrics": self.metrics,
            "recent_improvements": [
                imp for r in self.evolution_history[-5:] for imp in r.improvements
            ][:10],
        }


class SkillAutoGenerator:
    """技能自动生成器"""
    
    def __init__(self, skill_library):
        self.skill_library = skill_library
        self.extraction_threshold = 5
        self.success_rate_threshold = 0.7
    
    def should_generate_skill(self, trajectory: dict) -> Tuple[bool, List[str]]:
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
            "created_at": datetime.now().isoformat(),
            "auto_generated": True,
        }
        
        # 保存到技能库
        if self.skill_library:
            self.skill_library[skill_id] = skill_data
        
        return skill_id
    
    def _extract_triggers(self, trajectory: dict) -> List[str]:
        """提取触发条件"""
        triggers = []
        if trajectory.get("task"):
            triggers.append(f"任务包含: {trajectory['task'][:30]}")
        return triggers
    
    def _extract_workflow(self, trajectory: dict) -> List[Dict]:
        """提取工作流"""
        return trajectory.get("tool_calls", [])
    
    def _extract_pitfall_guide(self, trajectory: dict) -> List[str]:
        """提取坑点指南"""
        pitfalls = []
        if trajectory.get("recoveries"):
            pitfalls.append("注意错误恢复流程")
        return pitfalls


# 便捷函数
def check_and_evolve(engine: EvolutionEngine, force: bool = False) -> Optional[EvolutionResult]:
    """检查并执行进化"""
    trigger = engine.check_evolution_trigger()
    
    if trigger.triggered or force:
        return engine.evolve_periodic(force)
    
    return None


if __name__ == "__main__":
    # 测试
    print("=== 统一进化引擎测试 ===\n")
    
    engine = EvolutionEngine()
    
    # 测试触发检测
    trigger = engine.check_evolution_trigger()
    print(f"触发检测: {trigger.triggered}")
    print(f"触发类型: {trigger.trigger_type.value}")
    print(f"触发分数: {trigger.score:.1f}")
    print(f"优先级: {trigger.priority}")
    print(f"原因: {trigger.reasons}")
    
    # 测试 L1 即时进化
    trajectory = {
        "task": "分析代码结构",
        "tool_calls": ["read", "grep", "glob", "bash", "write", "edit"],
        "success": True,
        "efficiency_score": 0.85,
    }
    
    skill_id = engine.evolve_immediate(trajectory)
    if skill_id:
        print(f"\n生成技能: {skill_id}")
    
    # 测试 L2 任务后进化
    task_result = {
        "success": True,
        "efficiency_score": 0.9,
        "quality_score": 85,
    }
    
    reflection = {
        "improvements": ["可以优化搜索策略"],
    }
    
    result = engine.evolve_post_task(task_result, reflection)
    print(f"\n任务后进化: {result.success}")
    print(f"改进项: {result.improvements}")
    
    # 测试统计
    stats = engine.get_evolution_stats()
    print(f"\n进化统计: {stats}")
