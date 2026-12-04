"""
学习飞轮引擎 - 经验收集 → 策略提取 → 能力沉淀

核心机制：
1. 经验收集：记录任务执行过程和结果
2. 策略提取：从成功案例中提取可复用策略
3. 能力沉淀：将策略固化为技能
"""

import json
import os
import threading
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path
import hashlib


class LearningFlywheel:
    """学习飞轮引擎"""

    def __init__(self, base_path: str = None, auto_flush_interval: int = 50):
        self.base_path = Path(base_path or os.path.dirname(__file__))
        self.learning_queue_path = self.base_path / "memory" / "learning_queue.json"
        self.strategies_path = self.base_path / "memory" / "strategies"

        # 确保目录存在
        self.strategies_path.mkdir(parents=True, exist_ok=True)

        # 加载学习队列
        self.learning_queue = self._load_learning_queue()

        # 策略提取阈值
        self.extraction_threshold = 5  # 同类场景执行次数
        self.success_rate_threshold = 0.7  # 平均成功率

        # 批量落盘：每 N 个事件保存一次，减少高频写入时的整文件重写开销
        self.auto_flush_interval = max(1, auto_flush_interval)
        self._pending_count = 0
        self._lock = threading.RLock()

    def _load_learning_queue(self) -> List[Dict]:
        """加载学习队列"""
        if self.learning_queue_path.exists():
            with open(self.learning_queue_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def _save_learning_queue(self):
        """保存学习队列（内部，假设调用方已持有 self._lock）"""
        self.learning_queue_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.learning_queue_path, "w", encoding="utf-8") as f:
            json.dump(self.learning_queue, f, ensure_ascii=False, indent=2)

    def add_event(
        self,
        scenario_type: str,
        input_data: Dict,
        output_data: Dict,
        feedback: Dict = None,
        key_learnings: List[str] = None,
    ) -> str:
        """添加学习事件

        Args:
            scenario_type: 场景类型 (coding|site_ops|content|general)
            input_data: 输入数据
            output_data: 输出数据
            feedback: 反馈信息 {success: bool, quality: str, user_rating: float}
            key_learnings: 关键学习点

        Returns:
            event_id: 事件ID
        """
        event_id = f"evt_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{hashlib.md5(str(input_data).encode()).hexdigest()[:6]}"

        # 计算奖励分数
        reward = self._calculate_reward(feedback)

        event = {
            "event_id": event_id,
            "timestamp": datetime.now().isoformat(),
            "scenario_type": scenario_type,
            "input_data": input_data,
            "output_data": output_data,
            "feedback": feedback or {},
            "reward": reward,
            "key_learnings": key_learnings or [],
            "processed": False,
        }

        with self._lock:
            self.learning_queue.append(event)
            self._pending_count += 1
            # 批量落盘：每 auto_flush_interval 个事件保存一次，避免高频写入时整文件重写
            if self._pending_count >= self.auto_flush_interval:
                self._save_learning_queue()
                self._pending_count = 0

        # 检查是否可以提取策略（在锁外读取一致快照）
        self._check_and_extract_strategy(scenario_type)

        return event_id

    def flush(self) -> None:
        """强制将未落盘的事件写入磁盘。"""
        with self._lock:
            if self._pending_count > 0:
                self._save_learning_queue()
                self._pending_count = 0

    def _calculate_reward(self, feedback: Dict) -> float:
        """计算奖励分数"""
        if not feedback:
            return 0.5

        base_score = 0.5

        # 成功加分
        if feedback.get("success"):
            base_score += 0.3

        # 质量加分
        quality = feedback.get("quality", "medium")
        quality_scores = {"high": 0.2, "medium": 0.1, "low": 0}
        base_score += quality_scores.get(quality, 0)

        # 用户评分
        user_rating = feedback.get("user_rating", 0)
        if user_rating > 0:
            base_score = base_score * 0.7 + (user_rating / 5) * 0.3

        return min(1.0, max(0.0, base_score))

    def _check_and_extract_strategy(self, scenario_type: str):
        """检查并提取策略（线程安全）"""
        with self._lock:
            # 获取同类场景的所有事件
            same_type_events = [
                e
                for e in self.learning_queue
                if e["scenario_type"] == scenario_type and not e["processed"]
            ]

            if len(same_type_events) < self.extraction_threshold:
                return

            # 计算平均成功率
            avg_reward = sum(e["reward"] for e in same_type_events) / len(same_type_events)

            if avg_reward < self.success_rate_threshold:
                return

            # 提取策略
            strategy = self._extract_strategy(same_type_events)

            if strategy:
                self._save_strategy(strategy)

                # 标记事件为已处理
                for event in same_type_events:
                    event["processed"] = True
                self._save_learning_queue()

    def _extract_strategy(self, events: List[Dict]) -> Optional[Dict]:
        """从事件中提取策略"""
        if not events:
            return None

        # 收集关键学习点
        all_learnings = []
        for event in events:
            all_learnings.extend(event.get("key_learnings", []))

        # 统计频率
        learning_freq = {}
        for learning in all_learnings:
            learning_freq[learning] = learning_freq.get(learning, 0) + 1

        # 选择高频学习点
        threshold = len(events) * 0.5
        key_patterns = [
            learning for learning, freq in learning_freq.items() if freq >= threshold
        ]

        if not key_patterns:
            return None

        scenario_type = events[0]["scenario_type"]
        avg_reward = sum(e["reward"] for e in events) / len(events)

        strategy = {
            "strategy_id": f"strategy_{scenario_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "scenario_type": scenario_type,
            "patterns": key_patterns,
            "avg_reward": avg_reward,
            "sample_count": len(events),
            "created_at": datetime.now().isoformat(),
            "version": "1.0.0",
        }

        return strategy

    def _save_strategy(self, strategy: Dict):
        """保存策略"""
        strategy_file = self.strategies_path / f"{strategy['strategy_id']}.json"
        with open(strategy_file, "w", encoding="utf-8") as f:
            json.dump(strategy, f, ensure_ascii=False, indent=2)

    def get_strategies(self, scenario_type: str = None) -> List[Dict]:
        """获取策略列表"""
        strategies = []

        for strategy_file in self.strategies_path.glob("*.json"):
            with open(strategy_file, "r", encoding="utf-8") as f:
                strategy = json.load(f)
                if scenario_type is None or strategy["scenario_type"] == scenario_type:
                    strategies.append(strategy)

        return sorted(strategies, key=lambda x: x["avg_reward"], reverse=True)

    def get_best_practice(self, scenario_type: str) -> Optional[Dict]:
        """获取最佳实践"""
        strategies = self.get_strategies(scenario_type)
        return strategies[0] if strategies else None

    def get_stats(self) -> Dict:
        """获取学习统计"""
        total_events = len(self.learning_queue)
        processed_events = sum(1 for e in self.learning_queue if e["processed"])

        by_scenario = {}
        for event in self.learning_queue:
            st = event["scenario_type"]
            by_scenario[st] = by_scenario.get(st, 0) + 1

        strategies = self.get_strategies()

        return {
            "total_events": total_events,
            "processed_events": processed_events,
            "pending_events": total_events - processed_events,
            "strategies_count": len(strategies),
            "by_scenario": by_scenario,
            "avg_reward": sum(e["reward"] for e in self.learning_queue) / total_events
            if total_events > 0
            else 0,
        }


# 便捷函数
def add_learning_event(
    scenario_type: str,
    input_data: Dict,
    output_data: Dict,
    feedback: Dict = None,
    key_learnings: List[str] = None,
) -> str:
    """添加学习事件的便捷函数"""
    flywheel = LearningFlywheel()
    return flywheel.add_event(
        scenario_type, input_data, output_data, feedback, key_learnings
    )


def get_best_practice(scenario_type: str) -> Optional[Dict]:
    """获取最佳实践的便捷函数"""
    flywheel = LearningFlywheel()
    return flywheel.get_best_practice(scenario_type)


if __name__ == "__main__":
    # 测试
    flywheel = LearningFlywheel()

    # 添加测试事件
    event_id = flywheel.add_event(
        scenario_type="coding",
        input_data={"task": "修复Python错误", "error": "ImportError"},
        output_data={"result": "已修复", "solution": "安装缺失依赖"},
        feedback={"success": True, "quality": "high"},
        key_learnings=["检查依赖完整性", "使用pip list验证"],
    )

    print(f"添加事件: {event_id}")
    print(f"统计: {flywheel.get_stats()}")
