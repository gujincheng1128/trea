"""
向量检索系统 - 来自evolving-agent

功能：
- TF-IDF语义搜索
- 长记忆召回
- 无外部依赖
"""

import os
import json
import math
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
from collections import defaultdict


@dataclass
class VectorDocument:
    """向量文档"""

    id: str
    text: str
    metadata: Dict
    tfidf_vector: Dict[str, float]
    created_at: str


@dataclass
class SearchResult:
    """搜索结果"""

    id: str
    text: str
    score: float
    metadata: Dict


class SimpleVectorStore:
    """简单向量存储 - TF-IDF实现"""

    def __init__(self, persist_dir: str = None):
        self.persist_dir = Path(persist_dir) if persist_dir else None

        # 文档存储
        self.documents: Dict[str, VectorDocument] = {}

        # IDF缓存
        self.idf_cache: Dict[str, float] = {}
        self.doc_count = 0

        # 词频统计
        self.doc_freq: Dict[str, int] = defaultdict(int)

        # 加载持久化数据
        if self.persist_dir and self.persist_dir.exists():
            self._load()

    def add(self, id: str, text: str, metadata: Dict = None) -> bool:
        """添加文档

        Args:
            id: 文档ID
            text: 文档文本
            metadata: 元数据

        Returns:
            是否成功
        """
        # 分词
        tokens = self._tokenize(text)

        # 计算TF
        tf = self._compute_tf(tokens)

        # 更新文档频率
        for term in set(tokens):
            self.doc_freq[term] += 1

        self.doc_count += 1

        # 计算TF-IDF
        tfidf = {}
        for term, tf_value in tf.items():
            idf = self._compute_idf(term)
            tfidf[term] = tf_value * idf

        # 存储文档
        self.documents[id] = VectorDocument(
            id=id,
            text=text,
            metadata=metadata or {},
            tfidf_vector=tfidf,
            created_at=datetime.now().isoformat(),
        )

        # 更新IDF缓存
        self.idf_cache = {}

        # 持久化
        if self.persist_dir:
            self._save()

        return True

    def search(self, query: str, top_k: int = 5) -> List[SearchResult]:
        """搜索

        Args:
            query: 查询文本
            top_k: 返回数量

        Returns:
            搜索结果列表
        """
        if not self.documents:
            return []

        # 查询向量化
        query_tokens = self._tokenize(query)
        query_tf = self._compute_tf(query_tokens)
        query_tfidf = {}
        for term, tf_value in query_tf.items():
            idf = self._compute_idf(term)
            query_tfidf[term] = tf_value * idf

        # 计算相似度
        scores = []
        for doc_id, doc in self.documents.items():
            similarity = self._cosine_similarity(query_tfidf, doc.tfidf_vector)
            scores.append((doc_id, similarity))

        # 排序
        scores.sort(key=lambda x: x[1], reverse=True)

        # 返回结果
        results = []
        for doc_id, score in scores[:top_k]:
            doc = self.documents[doc_id]
            results.append(
                SearchResult(
                    id=doc_id, text=doc.text, score=score, metadata=doc.metadata
                )
            )

        return results

    def delete(self, id: str) -> bool:
        """删除文档"""
        if id not in self.documents:
            return False

        # 更新文档频率
        doc = self.documents[id]
        tokens = self._tokenize(doc.text)
        for term in set(tokens):
            if self.doc_freq[term] > 0:
                self.doc_freq[term] -= 1

        self.doc_count -= 1

        # 删除文档
        del self.documents[id]

        # 清空IDF缓存
        self.idf_cache = {}

        # 持久化
        if self.persist_dir:
            self._save()

        return True

    def _tokenize(self, text: str) -> List[str]:
        """分词"""
        # 简单分词：按空格和标点分割
        # 中文按字符分割
        tokens = []

        # 英文分词
        english_words = re.findall(r"[a-zA-Z]+", text.lower())
        tokens.extend(english_words)

        # 中文分词（简单按字符）
        chinese_chars = re.findall(r"[\u4e00-\u9fff]", text)
        tokens.extend(chinese_chars)

        # 数字
        numbers = re.findall(r"\d+", text)
        tokens.extend(numbers)

        return tokens

    def _compute_tf(self, tokens: List[str]) -> Dict[str, float]:
        """计算词频"""
        tf = defaultdict(int)
        for token in tokens:
            tf[token] += 1

        # 归一化
        total = len(tokens)
        if total > 0:
            return {term: count / total for term, count in tf.items()}
        return {}

    def _compute_idf(self, term: str) -> float:
        """计算逆文档频率"""
        if term in self.idf_cache:
            return self.idf_cache[term]

        if self.doc_count == 0:
            return 0

        df = self.doc_freq.get(term, 0)
        if df == 0:
            idf = 0
        else:
            idf = math.log(self.doc_count / df)

        self.idf_cache[term] = idf
        return idf

    def _cosine_similarity(
        self, vec1: Dict[str, float], vec2: Dict[str, float]
    ) -> float:
        """计算余弦相似度"""
        # 找到共同词
        common_terms = set(vec1.keys()) & set(vec2.keys())

        if not common_terms:
            return 0.0

        # 计算点积
        dot_product = sum(vec1[term] * vec2[term] for term in common_terms)

        # 计算模长
        norm1 = math.sqrt(sum(v**2 for v in vec1.values()))
        norm2 = math.sqrt(sum(v**2 for v in vec2.values()))

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot_product / (norm1 * norm2)

    def _save(self):
        """保存到文件"""
        self.persist_dir.mkdir(parents=True, exist_ok=True)

        data = {
            "documents": {
                doc_id: {
                    "id": doc.id,
                    "text": doc.text,
                    "metadata": doc.metadata,
                    "created_at": doc.created_at,
                }
                for doc_id, doc in self.documents.items()
            },
            "doc_freq": dict(self.doc_freq),
            "doc_count": self.doc_count,
        }

        with open(self.persist_dir / "vector_store.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load(self):
        """从文件加载"""
        data_file = self.persist_dir / "vector_store.json"
        if not data_file.exists():
            return

        with open(data_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.doc_count = data.get("doc_count", 0)
        self.doc_freq = defaultdict(int, data.get("doc_freq", {}))

        # 重建文档（需要重新计算TF-IDF）
        for doc_id, doc_data in data.get("documents", {}).items():
            tokens = self._tokenize(doc_data["text"])
            tf = self._compute_tf(tokens)
            tfidf = {}
            for term, tf_value in tf.items():
                idf = self._compute_idf(term)
                tfidf[term] = tf_value * idf

            self.documents[doc_id] = VectorDocument(
                id=doc_data["id"],
                text=doc_data["text"],
                metadata=doc_data["metadata"],
                tfidf_vector=tfidf,
                created_at=doc_data["created_at"],
            )

    def get_stats(self) -> Dict:
        """获取统计"""
        return {
            "document_count": len(self.documents),
            "vocabulary_size": len(self.doc_freq),
            "doc_count": self.doc_count,
        }


class VectorRetriever:
    """向量检索器 - 记忆检索"""

    def __init__(self, persist_dir: str = None):
        self.store = SimpleVectorStore(persist_dir)

    def add_memory(
        self, id: str, content: str, memory_type: str = "general", metadata: Dict = None
    ):
        """添加记忆"""
        full_metadata = {"memory_type": memory_type}
        if metadata:
            full_metadata.update(metadata)

        self.store.add(id, content, full_metadata)

    def search_memory(
        self, query: str, memory_type: str = None, top_k: int = 5
    ) -> List[SearchResult]:
        """搜索记忆"""
        results = self.store.search(query, top_k * 2)  # 多取一些再过滤

        if memory_type:
            results = [
                r for r in results if r.metadata.get("memory_type") == memory_type
            ]

        return results[:top_k]

    def get_similar_memories(
        self, memory_id: str, top_k: int = 5
    ) -> List[SearchResult]:
        """获取相似记忆"""
        if memory_id not in self.store.documents:
            return []

        doc = self.store.documents[memory_id]
        return self.search_memory(doc.text, top_k=top_k)


# 便捷函数
def create_vector_store(persist_dir: str = None) -> SimpleVectorStore:
    """创建向量存储"""
    return SimpleVectorStore(persist_dir)


def search_vectors(
    query: str, store: SimpleVectorStore, top_k: int = 5
) -> List[SearchResult]:
    """搜索向量"""
    return store.search(query, top_k)


if __name__ == "__main__":
    # 测试
    store = SimpleVectorStore()

    # 添加文档
    store.add("doc1", "Python是一种编程语言，广泛用于数据科学和机器学习。")
    store.add("doc2", "JavaScript是网页开发的核心语言，用于前端交互。")
    store.add("doc3", "机器学习是人工智能的一个分支，使用算法从数据中学习。")

    # 搜索
    results = store.search("机器学习编程", top_k=3)

    print("搜索结果:")
    for r in results:
        print(f"  [{r.score:.3f}] {r.text[:50]}...")

    print(f"\n统计: {store.get_stats()}")
