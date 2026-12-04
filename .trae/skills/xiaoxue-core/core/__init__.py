"""
小雪核心能力系统 v3.0
融合四大技能系统 + 统一架构

Author: 小雪 × 星空有你
Version: 3.0.0
Updated: 2026-05-08

融合来源:
- xiaoxue-core v2.0: 四层记忆 + 学习飞轮 + 反思协议 + 宪法约束
- xiaoxue-self-evolution: SQLite语义记忆 + 五层架构 + 真实工具
- xiaoxue-evolution: 进化飞轮 (已废弃, 功能并入)
- xiaoxue-hermes-dialogue: 对话系统 (独立模块)

核心改进 v3.0:
1. 七层记忆系统 (L0~L7): 从单纯文件记忆升级为 SQLite+FTS5 语义记忆
2. 三层进化飞轮: 技能自生成 + 记忆反思 + GEPA优化
3. 统一工具层: 真实工具 + 自动追踪 + 统计
4. 宪法约束修复: 白名单语法错误修复
5. 路径统一: 所有模块使用统一路径解析
"""

# 核心模块 (v2.0 保留)
from .memory_lake import MemoryLake, remember, recall
from .learning_flywheel import LearningFlywheel, add_learning_event, get_best_practice
from .reflection import Reflection, reflect_on_task, ReflectionStage, ReflectionOutcome
from .intent_analyzer import IntentAnalyzer, analyze_intent, IntentType, EmotionType
from .constitution import Constitution, check_permission, validate_operation

# 纠错与评分
from .self_correction import SelfCorrectionEngine, correct_response, CorrectionMethod
from .mistake_warning import MistakeWarningSystem, check_mistakes, MistakeType
from .eight_dim_scorer import EightDimensionScorer, score_quality

# 向量检索
from .vector_store import SimpleVectorStore, VectorRetriever, create_vector_store

# === v3.0 新增模块 ===
from .memory_v3 import UnifiedMemory, SemanticMemory, SkillLibrary, MetaMemory, get_memory
from .evolution_v3 import EvolutionFlywheel, SkillAutoGenerator, ReflectiveMemorySystem
from .tools_v3 import UnifiedTools, ToolRegistry, RealTools, ToolCallHistoryDB


class XiaoxueCore:
    """小雪核心能力系统主入口 v3.0

    统一入口, 同时支持 v2.0 和 v3.0 两套 API
    """

    def __init__(self, config_path: str = None):
        """初始化小雪核心系统

        Args:
            config_path: 配置文件路径
        """
        # === v2.0 记忆系统 ===
        self.memory_lake = MemoryLake()

        # === v3.0 统一记忆系统 ===
        self.unified_memory = UnifiedMemory()

        # === v2.0 学习飞轮 ===
        self.learning_flywheel = LearningFlywheel()

        # === v3.0 进化飞轮 ===
        self.evolution_flywheel = EvolutionFlywheel(self.unified_memory.skill_library)

        # === v2.0 反思系统 (持久化到统一工作区) ===
        self.reflection = Reflection(base_path=str(self.unified_memory.semantic_memory.db_path.parent))

        # === v2.0 意图分析 ===
        self.intent_analyzer = IntentAnalyzer()

        # === v2.0 宪法约束 ===
        self.constitution = Constitution()

        # === v2.0 纠错方法 ===
        self.correction_engine = SelfCorrectionEngine()

        # === v2.0 误区预警 ===
        self.mistake_warning = MistakeWarningSystem()

        # === v2.0 评分 ===
        self.quality_scorer = EightDimensionScorer()

        # === v2.0 向量检索 ===
        self.vector_store = SimpleVectorStore()

        # === v3.0 统一工具 ===
        self.tools = UnifiedTools()

    def execute(self, task: str, domain: str = "general"):
        """执行任务 (v2.0 API)"""
        intent = self.intent_analyzer.analyze(task)
        is_valid, reason = self.constitution.validate_operation(task)
        if not is_valid:
            return {"error": f"操作未通过安全检查: {reason}"}
        self.unified_memory.add_hot(f"执行任务: {task}", {"domain": domain})
        best_practice = self.learning_flywheel.get_best_practice(domain)
        similar_memories = self.vector_store.search(task, top_k=3)
        return {
            "success": True,
            "task": task,
            "domain": domain,
            "intent": intent.intent_type.value,
            "deep_intent": intent.deep_intent,
            "best_practice": best_practice.get("patterns", []) if best_practice else [],
            "similar_memories": len(similar_memories),
        }

    def add_learning_event(self, scenario_type: str, input_data: dict, output_data: dict,
                           feedback: dict = None, key_learnings: list = None):
        """添加学习事件 (v2.0 API)"""
        return self.learning_flywheel.add_event(scenario_type, input_data, output_data, feedback, key_learnings)

    def reflect(self, task=None, execution_path=None, result=None, expected=None):
        """触发反思 (v2.0 API)
        若提供任务轨迹(task / execution_path / result), 则执行三阶反思并写入历史;
        返回累积的改进建议列表(去重)。
        """
        if task and execution_path is not None and result is not None:
            self.reflection.reflect(task, execution_path, result, expected)
        return self.reflection.get_improvements()

    def correct(self, response: str, context: dict = None):
        """纠错响应 (v2.0 API)"""
        return self.correction_engine.correct(response, context)

    def check_warnings(self, context: dict):
        """检查误区预警 (v2.0 API)"""
        return self.mistake_warning.check(context)

    def score_quality(self, response: str, context: dict = None):
        """评分质量 (v2.0 API)"""
        return self.quality_scorer.score(response, context)

    def add_semantic_memory(self, content: str, metadata: dict = None, score: float = 1.0,
                            category: str = "general", tags: list = None):
        """添加语义记忆 (v3.0 API)"""
        return self.unified_memory.add_semantic(content, metadata, score, category, tags)

    def search_semantic(self, query: str, top_k: int = 10, category: str = None):
        """搜索语义记忆 (v3.0 API)"""
        return self.unified_memory.search_semantic(query, top_k, category)

    def evolve(self, trajectory: dict, base_prompt: str = None):
        """执行进化周期 (v3.0 API)"""
        return self.evolution_flywheel.full_evolution_cycle(trajectory, base_prompt)

    def get_stats(self) -> dict:
        """获取系统统计"""
        return {
            "v2_learning": self.learning_flywheel.get_stats(),
            "v2_reflection": self.reflection.get_patterns(),
            "v2_correction": self.correction_engine.get_correction_stats(),
            "v2_vector": self.vector_store.get_stats(),
            "v3_memory": self.unified_memory.get_stats(),
            "v3_tools": self.tools.history_db.get_stats(days=7),
        }


__all__ = [
    # 主类
    "XiaoxueCore",
    # v2.0 记忆系统
    "MemoryLake", "remember", "recall",
    # v2.0 学习飞轮
    "LearningFlywheel", "add_learning_event", "get_best_practice",
    # v2.0 反思系统
    "Reflection", "reflect_on_task", "ReflectionStage", "ReflectionOutcome",
    # v2.0 意图分析
    "IntentAnalyzer", "analyze_intent", "IntentType", "EmotionType",
    # v2.0 宪法约束
    "Constitution", "check_permission", "validate_operation",
    # v2.0 纠错方法
    "SelfCorrectionEngine", "correct_response", "CorrectionMethod",
    # v2.0 误区预警
    "MistakeWarningSystem", "check_mistakes", "MistakeType",
    # v2.0 评分
    "EightDimensionScorer", "score_quality",
    # v2.0 向量检索
    "SimpleVectorStore", "VectorRetriever", "create_vector_store",
    # === v3.0 新增 ===
    "UnifiedMemory", "SemanticMemory", "SkillLibrary", "MetaMemory", "get_memory",
    "EvolutionFlywheel", "SkillAutoGenerator", "ReflectiveMemorySystem",
    "UnifiedTools", "ToolRegistry", "RealTools", "ToolCallHistoryDB",
]


# ============================================================
# 统一配置加载器 (v2.0 新增)
# ============================================================

from pathlib import Path

try:
    import yaml  # 可选依赖；缺失时配置加载降级为空 dict
    _HAS_YAML = True
except ModuleNotFoundError:  # pragma: no cover
    _HAS_YAML = False


def get_unified_config() -> dict:
    """加载统一配置文件"""
    config_path = Path(__file__).parent.parent / 'scripts' / 'unified_config.yaml'
    if not config_path.exists() or not _HAS_YAML:
        return {}

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # 替换变量
    base_path = config.get('unified', {}).get('base_path', 'D:/AiSof/Dumate/工作区')
    
    def replace_vars(obj):
        if isinstance(obj, str):
            return obj.replace('${base_path}', base_path)
        elif isinstance(obj, dict):
            return {k: replace_vars(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [replace_vars(item) for item in obj]
        return obj
    
    return replace_vars(config)

def get_base_path() -> Path:
    """获取工作区路径"""
    config = get_unified_config()
    base = config.get('unified', {}).get('base_path', 'D:/AiSof/Dumate/工作区')
    fallback = config.get('unified', {}).get('fallback_path', 'D:/AiSof/Dumate/工作区')
    
    p = Path(base)
    if p.exists():
        return p
    return Path(fallback)

# 导出
__all__.extend(['get_unified_config', 'get_base_path'])
