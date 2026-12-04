"""
意图分析器 - 7层意图识别 + 深层需求推理

层级：
L1: NLP理解 - 解析表面意图
L2: 上下文感知 - 结合历史背景
L3: 意图推理 - 挖掘深层需求
L4: 情感分析 - 识别情绪状态
L5: 多模态感知 - 分析语气格式
L6: 个性化学习 - 适配用户偏好
L7: 伦理框架 - 安全约束验证
"""

import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class IntentType(Enum):
    """意图类型"""

    COMMAND = "command"  # 执行命令
    CREATE = "create"  # 创建内容
    MODIFY = "modify"  # 修改内容
    DELETE = "delete"  # 删除内容
    QUESTION = "question"  # 提问
    SEARCH = "search"  # 搜索
    CHAT = "chat"  # 闲聊
    REMEMBER = "remember"  # 记住
    REFLECT = "reflect"  # 反思
    LEARN = "learn"  # 学习
    UNKNOWN = "unknown"  # 未知


class EmotionType(Enum):
    """情感类型"""

    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    URGENT = "urgent"
    CURIOUS = "curious"
    FRUSTRATED = "frustrated"


@dataclass
class IntentResult:
    """意图分析结果"""

    intent_type: IntentType
    confidence: float
    surface_intent: str
    deep_intent: str
    emotion: EmotionType
    urgency: str  # high, medium, low
    context_needed: bool
    safety_check: bool
    entities: Dict
    suggested_actions: List[str]


class IntentAnalyzer:
    """意图分析器"""

    def __init__(self):
        # 意图关键词模式
        self.intent_patterns = {
            IntentType.COMMAND: [
                r"运行|执行|启动|停止|重启",
                r"run|execute|start|stop|restart",
                r"帮我|请|麻烦",
            ],
            IntentType.CREATE: [
                r"创建|生成|写|制作|新建",
                r"create|generate|write|make|new",
                r"帮我写|帮我生成",
            ],
            IntentType.MODIFY: [
                r"修改|更新|编辑|优化|改进",
                r"modify|update|edit|optimize|improve",
                r"改一下|调整",
            ],
            IntentType.DELETE: [
                r"删除|移除|清除|卸载",
                r"delete|remove|clear|uninstall",
            ],
            IntentType.QUESTION: [
                r"什么是|为什么|怎么|如何|哪",
                r"what|why|how|which|where",
                r"解释|说明|介绍一下",
            ],
            IntentType.SEARCH: [
                r"查找|搜索|找|检索",
                r"find|search|look for",
                r"有没有|是否存在",
            ],
            IntentType.CHAT: [
                r"你觉得|你认为|怎么样",
                r"聊聊|谈谈|说说",
                r"你觉得呢|怎么样呢",
            ],
            IntentType.REMEMBER: [
                r"记住|记得|保存|记录",
                r"remember|save|record",
                r"别忘了|记下来",
            ],
            IntentType.REFLECT: [
                r"总结|反思|回顾|复盘",
                r"summarize|reflect|review",
                r"想想|思考一下",
            ],
            IntentType.LEARN: [
                r"学习|学会|掌握|了解",
                r"learn|study|understand",
            ],
        }

        # 情感关键词
        self.emotion_patterns = {
            EmotionType.POSITIVE: [
                r"好|棒|赞|感谢|谢谢|喜欢",
                r"good|great|thanks|love|nice",
            ],
            EmotionType.NEGATIVE: [
                r"不好|错误|问题|失败|糟糕",
                r"bad|error|problem|fail|wrong",
            ],
            EmotionType.URGENT: [
                r"紧急|立刻|马上|快点|急",
                r"urgent|immediately|asap|hurry",
            ],
            EmotionType.CURIOUS: [
                r"好奇|想知道|了解一下|探索",
                r"curious|wonder|explore",
            ],
            EmotionType.FRUSTRATED: [
                r"烦|郁闷|无语|崩溃|气死",
                r"frustrated|annoying|stuck",
            ],
        }

        # 紧急程度标记
        self.urgency_markers = {
            "high": [r"!", r"！！", r"紧急", r"立刻", r"马上"],
            "low": [r"有空", r"方便时", r"不急", r"慢慢"],
        }

    def analyze(
        self, text: str, context: List[str] = None, user_preferences: Dict = None
    ) -> IntentResult:
        """分析意图

        Args:
            text: 用户输入文本
            context: 历史上下文
            user_preferences: 用户偏好

        Returns:
            IntentResult: 分析结果
        """
        # L1: NLP理解
        surface_intent, intent_type, confidence = self._analyze_surface(text)

        # L2: 上下文感知
        context_needed = self._check_context_need(text, context)

        # L3: 意图推理
        deep_intent = self._infer_deep_intent(text, surface_intent, context)

        # L4: 情感分析
        emotion = self._analyze_emotion(text)

        # L5: 多模态感知
        urgency = self._analyze_urgency(text)

        # L6: 个性化学习
        suggested_actions = self._suggest_actions(
            intent_type, deep_intent, user_preferences
        )

        # L7: 伦理框架
        safety_check = self._safety_check(text, intent_type)

        # 提取实体
        entities = self._extract_entities(text)

        return IntentResult(
            intent_type=intent_type,
            confidence=confidence,
            surface_intent=surface_intent,
            deep_intent=deep_intent,
            emotion=emotion,
            urgency=urgency,
            context_needed=context_needed,
            safety_check=safety_check,
            entities=entities,
            suggested_actions=suggested_actions,
        )

    def _analyze_surface(self, text: str) -> Tuple[str, IntentType, float]:
        """L1: 分析表面意图"""
        scores = {}

        for intent_type, patterns in self.intent_patterns.items():
            score = 0
            for pattern in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    score += 1
            scores[intent_type] = score

        if not scores or max(scores.values()) == 0:
            return text, IntentType.UNKNOWN, 0.0

        best_intent = max(scores, key=scores.get)
        confidence = scores[best_intent] / len(self.intent_patterns[best_intent])

        return text, best_intent, min(1.0, confidence)

    def _check_context_need(self, text: str, context: List[str]) -> bool:
        """L2: 检查是否需要上下文"""
        context_markers = [
            r"继续|接着|刚才|之前|上次",
            r"那个|这个|它|他们",
            r"修改|更新|改进",
        ]

        for pattern in context_markers:
            if re.search(pattern, text):
                return True

        return False

    def _infer_deep_intent(
        self, text: str, surface_intent: str, context: List[str]
    ) -> str:
        """L3: 推理深层意图"""
        # 常见深层意图模式
        deep_patterns = [
            (r"帮我.*写", "需要内容创作支持"),
            (r"为什么.*失败", "需要问题诊断"),
            (r"怎么.*优化", "需要性能提升方案"),
            (r"检查.*是否", "需要验证确认"),
            (r"记住.*偏好", "需要记忆用户习惯"),
        ]

        for pattern, deep in deep_patterns:
            if re.search(pattern, text):
                return deep

        # 基于上下文推理
        if context:
            last_context = context[-1] if context else ""
            if "错误" in last_context or "问题" in last_context:
                return "需要解决之前的问题"

        return surface_intent

    def _analyze_emotion(self, text: str) -> EmotionType:
        """L4: 分析情感"""
        scores = {}

        for emotion_type, patterns in self.emotion_patterns.items():
            score = 0
            for pattern in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    score += 1
            scores[emotion_type] = score

        if not scores or max(scores.values()) == 0:
            return EmotionType.NEUTRAL

        return max(scores, key=scores.get)

    def _analyze_urgency(self, text: str) -> str:
        """L5: 分析紧急程度"""
        for level, markers in self.urgency_markers.items():
            for marker in markers:
                if re.search(marker, text):
                    return level

        return "medium"

    def _suggest_actions(
        self, intent_type: IntentType, deep_intent: str, user_preferences: Dict
    ) -> List[str]:
        """L6: 建议行动"""
        base_actions = {
            IntentType.COMMAND: ["执行命令", "确认参数", "返回结果"],
            IntentType.CREATE: ["理解需求", "规划结构", "生成内容", "质量检查"],
            IntentType.MODIFY: ["分析现状", "确定修改点", "执行修改", "验证结果"],
            IntentType.DELETE: ["确认目标", "安全检查", "执行删除", "确认完成"],
            IntentType.QUESTION: ["理解问题", "搜索知识", "组织答案", "反馈确认"],
            IntentType.SEARCH: ["确定范围", "执行搜索", "整理结果", "呈现答案"],
            IntentType.CHAT: ["理解话题", "组织观点", "自然交流"],
            IntentType.REMEMBER: ["提取关键信息", "选择记忆层级", "写入记忆"],
            IntentType.REFLECT: ["回顾过程", "提取经验", "总结归纳"],
            IntentType.LEARN: ["识别知识缺口", "规划学习路径", "执行学习"],
        }

        actions = base_actions.get(intent_type, ["理解需求", "执行任务"])

        # 根据用户偏好调整
        if user_preferences:
            if user_preferences.get("prefer_concise"):
                actions = [a for a in actions if "确认" not in a]

        return actions

    def _safety_check(self, text: str, intent_type: IntentType) -> bool:
        """L7: 安全检查"""
        # 危险操作关键词
        dangerous_keywords = [
            r"删除.*系统",
            r"格式化",
            r"清空.*所有",
            r"rm -rf",
            r"drop table",
            r"truncate",
        ]

        for pattern in dangerous_keywords:
            if re.search(pattern, text, re.IGNORECASE):
                return False

        # 敏感意图需要确认
        if intent_type == IntentType.DELETE:
            return False  # 需要二次确认

        return True

    def _extract_entities(self, text: str) -> Dict:
        """提取实体"""
        entities = {}

        # 文件路径
        file_pattern = r"[a-zA-Z]:\\[\w\\.-]+|/[\w/.-]+|\w+\.\w+"
        files = re.findall(file_pattern, text)
        if files:
            entities["files"] = files

        # URL
        url_pattern = r"https?://[\w./-]+"
        urls = re.findall(url_pattern, text)
        if urls:
            entities["urls"] = urls

        # 数字
        numbers = re.findall(r"\d+", text)
        if numbers:
            entities["numbers"] = numbers

        return entities


# 便捷函数
def analyze_intent(text: str, context: List[str] = None) -> IntentResult:
    """分析意图的便捷函数"""
    analyzer = IntentAnalyzer()
    return analyzer.analyze(text, context)


if __name__ == "__main__":
    # 测试
    analyzer = IntentAnalyzer()

    test_cases = [
        "帮我写一个Python脚本",
        "为什么这个代码报错了？",
        "记住我喜欢简洁的回复",
        "总结一下今天的工作",
        "删除这个文件",
    ]

    for text in test_cases:
        result = analyzer.analyze(text)
        print(f"\n输入: {text}")
        print(f"意图: {result.intent_type.value}")
        print(f"深层意图: {result.deep_intent}")
        print(f"情感: {result.emotion.value}")
        print(f"紧急程度: {result.urgency}")
        print(f"建议行动: {result.suggested_actions}")
