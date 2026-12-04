"""线程安全版五层记忆系统（增强补丁，修复 R003/R004/R006）

特性：
- 每层独立锁，避免全局锁竞争
- 原子写入（写临时文件再重命名），写入失败不损坏原文件（R004）
- 单层文件数上限，按计数器滚动清理，避免全目录 O(n²) 扫描（R006）
- 批量写入 batch_write，减少 fsync 次数（高并发/大批量蒸馏优化）
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Any


@dataclass
class MemoryEntry:
    layer: str
    content: str
    importance: int = 5
    emotion: int = 0
    valence: str = "neutral"
    tags: list[str] = field(default_factory=list)
    project: str = ""
    created: str = field(default_factory=lambda: datetime.now().isoformat())
    related: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        return self.importance * 0.7 + self.emotion * 0.3


class MemorySystemSafe:
    """线程安全、有上限、可回滚的五层记忆系统"""

    MAX_FILES_PER_LAYER = 5000   # 单层最大文件数，超出按时间滚动删除（R006）
    FSYNC = True                 # 写入前强制刷盘（生产环境默认开启）
    ROLLOVER_CHECK_EVERY = 100   # 每 N 次写入检查一次滚动，避免每次全扫描

    def __init__(self, base: Path, fast_mode: bool = False):
        self.base = Path(base)
        self.FSYNC = not fast_mode  # 快速模式下跳过 fsync，用于压测/开发
        self.dirs = {
            "HOT": self.base / "hot",
            "WARM": self.base / "warm",
            "COLD": self.base / "cold",
            "DREAM": self.base / "dream",
            "SOUL": self.base / "soul",
        }
        for d in self.dirs.values():
            d.mkdir(parents=True, exist_ok=True)

        # 每层独立重入锁（R003 并发安全）
        self._locks: dict[str, RLock] = {layer: RLock() for layer in self.dirs}

        # 文件计数器，避免每次 store 都 glob 扫描全目录（性能关键）
        self._file_counts: dict[str, int] = {}
        self._write_counter: dict[str, int] = {layer: 0 for layer in self.dirs}
        self._init_file_counts()

        # 倒排索引：词 -> 该层下包含该词的文件名集合（用于优化 recall）
        self._index: dict[str, dict[str, set[str]]] = {
            layer: {} for layer in self.dirs
        }
        self._index_dirty: dict[str, bool] = {layer: False for layer in self.dirs}
        self._load_or_build_index()

        # recall 结果缓存：(query, k) -> 结果列表（用于降低重复查询开销）
        self._recall_cache: dict[tuple[str, int], list[dict]] = {}
        self._cache_max_size = 1000  # 缓存最大条目数，超出按 FIFO 清理

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------

    def _init_file_counts(self) -> None:
        """初始化时扫描一次各层文件数，后续维护计数器。"""
        for layer, d in self.dirs.items():
            try:
                self._file_counts[layer] = len(list(d.glob("*.json")))
            except Exception:
                self._file_counts[layer] = 0

    # ------------------------------------------------------------------
    # 倒排索引（优化 recall：避免全层扫描）
    # ------------------------------------------------------------------

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """简单分词：按非字母数字字符切分，小写，去重保序。"""
        import re

        tokens = re.findall(r"[A-Za-z0-9_]+", text.lower())
        seen: set[str] = set()
        result: list[str] = []
        for t in tokens:
            if t and t not in seen:
                seen.add(t)
                result.append(t)
        return result

    def _index_path_for(self, layer: str) -> Path:
        return self.dirs[layer] / f".index_{layer.lower()}.json"

    def _load_or_build_index(self) -> None:
        """初始化时尝试加载已持久化的倒排索引；缺失或损坏则重建。"""
        for layer in self.dirs:
            idx_path = self._index_path_for(layer)
            idx: dict[str, set[str]] = {}
            try:
                if idx_path.exists():
                    raw = json.loads(idx_path.read_text(encoding="utf-8"))
                    idx = {k: set(v) for k, v in raw.items()}
            except Exception:
                idx = {}
            if not idx:
                # 索引缺失或损坏，扫描现有文件重建
                idx = self._build_index_for_layer(layer)
            self._index[layer] = idx
            self._index_dirty[layer] = False

    def _build_index_for_layer(self, layer: str) -> dict[str, set[str]]:
        """扫描某层全部 JSON 文件，构建倒排索引。"""
        d = self.dirs[layer]
        idx: dict[str, set[str]] = {}
        if not d.exists():
            return idx
        for f in d.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                content = data.get("content", "")
                tags = data.get("tags", [])
                text = content + " " + " ".join(tags)
                for token in self._tokenize(text):
                    idx.setdefault(token, set()).add(f.name)
            except Exception:
                continue
        return idx

    def _persist_index(self, layer: str) -> None:
        """将某层的倒排索引持久化到磁盘。"""
        if not self._index_dirty.get(layer, False):
            return
        idx_path = self._index_path_for(layer)
        try:
            serializable = {k: sorted(v) for k, v in self._index[layer].items()}
            idx_path.write_text(
                json.dumps(serializable, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self._index_dirty[layer] = False
        except Exception:
            pass

    def _add_to_index(self, layer: str, filename: str, content: str, tags: list[str]) -> None:
        """将一条记录的分词加入倒排索引。"""
        text = content + " " + " ".join(tags or [])
        for token in self._tokenize(text):
            self._index[layer].setdefault(token, set()).add(filename)
        self._index_dirty[layer] = True

    def _remove_from_index(self, layer: str, filename: str) -> None:
        """从倒排索引中移除某个文件名（滚动清理时调用）。"""
        for token, files in self._index[layer].items():
            files.discard(filename)
        # 清理空条目
        empty = [t for t, f in self._index[layer].items() if not f]
        for t in empty:
            del self._index[layer][t]
        self._index_dirty[layer] = True

    def rebuild_index(self) -> None:
        """手动重建所有层的倒排索引并持久化。"""
        for layer in self.dirs:
            with self._locks[layer]:
                self._index[layer] = self._build_index_for_layer(layer)
                self._index_dirty[layer] = True
                self._persist_index(layer)

    def _atomic_write(self, path: Path, data: dict, do_fsync: bool = True) -> None:
        """原子写入：先写临时文件，再 os.replace；失败不损坏原文件（R004）。

        快速模式（fast_mode=True，FSYNC=False 且 do_fsync=False）：
        直接写入目标文件，跳过临时文件与 fsync，仅用于压测/开发。
        """
        path.parent.mkdir(parents=True, exist_ok=True)

        # 快速路径：跳过临时文件与 fsync（压测/开发用，牺牲原子性换取速度）
        if not self.FSYNC:
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return

        tmp = None
        try:
            fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".json.tmp")
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                if do_fsync and self.FSYNC:
                    os.fsync(f.fileno())
            os.replace(str(tmp), str(path))
            tmp = None  # 替换成功，不再清理临时文件
        finally:
            if tmp is not None and tmp.exists():
                tmp.unlink(missing_ok=True)

    def _rollover_if_needed(self, layer: str) -> None:
        """仅在文件数可能超过阈值时执行滚动清理（避免 O(n²)）。"""
        self._write_counter[layer] += 1
        if self._write_counter[layer] < self.ROLLOVER_CHECK_EVERY:
            return
        self._write_counter[layer] = 0

        d = self.dirs[layer]
        if self._file_counts.get(layer, 0) <= self.MAX_FILES_PER_LAYER:
            return

        try:
            files = sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime)
        except Exception:
            return

        removed = 0
        while len(files) > self.MAX_FILES_PER_LAYER and removed < 1000:
            oldest = files.pop(0)
            try:
                oldest.unlink(missing_ok=True)
                self._remove_from_index(layer, oldest.name)
                removed += 1
            except OSError:
                break
        self._file_counts[layer] = max(0, self._file_counts.get(layer, 0) - removed)
        if removed > 0:
            self._index_dirty[layer] = True
            self._clear_recall_cache()  # 滚动清理删除了文件，失效 recall 缓存

    # ------------------------------------------------------------------
    # 单条写入（向后兼容）
    # ------------------------------------------------------------------

    def store(self, entry: MemoryEntry) -> str:
        """写入单条记忆，返回文件路径；失败返回空字符串。"""
        layer = entry.layer.upper()
        if layer not in self.dirs:
            raise ValueError(f"未知层级：{layer}")

        with self._locks[layer]:  # R003 并发安全
            ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            safe = "".join(c if c.isalnum() else "_" for c in entry.content[:20])
            fname = f"{ts}_{safe}.json"
            path = self.dirs[layer] / fname

            data = {
                "layer": entry.layer,
                "content": entry.content,
                "importance": entry.importance,
                "emotion": entry.emotion,
                "valence": entry.valence,
                "tags": entry.tags,
                "project": entry.project,
                "created": entry.created,
                "related": entry.related,
                "score": entry.score,
            }

            try:
                self._atomic_write(path, data)
            except Exception:
                return ""

            self._add_to_index(layer, fname, entry.content, entry.tags)
            self._file_counts[layer] = self._file_counts.get(layer, 0) + 1
            self._rollover_if_needed(layer)
            # 单条写入时不立即清空 recall 缓存，由 batch_write 统一清空，避免高频写入时重复失效缓存
            return str(path)

    def store_task_result(self, task: str, files: list[str], code_result: dict) -> int:
        """兼容旧版 MemorySystem.store_task_result：将任务结果写入 HOT/WARM。

        写入一条 HOT 层任务记忆；若 code_result 标记重要决策，再写入一条 WARM 层记忆。
        返回写入的记忆条目数。
        """
        count = 0
        entry = MemoryEntry(
            layer="HOT",
            content=task,
            importance=7,
            tags=["task", "coding"],
            project=code_result.get("project", ""),
            related=files,
        )
        self.store(entry)
        count += 1

        if code_result.get("important_decision"):
            warm_entry = MemoryEntry(
                layer="WARM",
                content=task,
                importance=8,
                tags=["decision", "coding"],
                related=files,
            )
            self.store(warm_entry)
            count += 1
        return count

    # ------------------------------------------------------------------
    # 批量写入（高并发/大批量蒸馏优化：减少 fsync 次数）
    # ------------------------------------------------------------------

    def batch_write(
        self,
        entries: list[MemoryEntry],
        fsync_every: int = 50,
        bulk_mode: bool = False,
    ) -> list[str]:
        """批量写入多条记忆。

        每 fsync_every 条执行一次 fsync，其余仅 flush，显著降高并发下的
        磁盘 IO 开销。返回成功写入的文件路径列表。

        bulk_mode=True 时：仅在整个批次结束时 fsync 一次，跳过中间 fsync
        与 rollover 检查，适用于大批量离线蒸馏场景，进一步降低 IO 开销。
        """
        results: list[str] = []
        if not entries:
            return results

        # 按层分组，减少锁竞争
        by_layer: dict[str, list[MemoryEntry]] = {}
        for e in entries:
            by_layer.setdefault(e.layer.upper(), []).append(e)

        for layer, group in by_layer.items():
            if layer not in self.dirs:
                continue
            with self._locks[layer]:
                d = self.dirs[layer]
                last_idx = len(group) - 1
                for idx, entry in enumerate(group):
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                    safe = "".join(c if c.isalnum() else "_" for c in entry.content[:20])
                    fname = f"{ts}_{safe}.json"
                    path = d / fname

                    data = {
                        "layer": entry.layer,
                        "content": entry.content,
                        "importance": entry.importance,
                        "emotion": entry.emotion,
                        "valence": entry.valence,
                        "tags": entry.tags,
                        "project": entry.project,
                        "created": entry.created,
                        "related": entry.related,
                        "score": entry.score,
                    }

                    # bulk_mode: 仅在最后一条 fsync，其余跳过 fsync 与 rollover
                    if bulk_mode:
                        do_fsync = (idx == last_idx)
                    else:
                        do_fsync = (idx % fsync_every == 0) or (idx == last_idx)
                    try:
                        self._atomic_write(path, data, do_fsync=do_fsync)
                        results.append(str(path))
                        self._add_to_index(layer, fname, entry.content, entry.tags)
                        self._file_counts[layer] = self._file_counts.get(layer, 0) + 1
                    except Exception:
                        continue

                if not bulk_mode:
                    self._rollover_if_needed(layer)
                else:
                    # bulk_mode: 批次结束后做一次 rollover 检查
                    self._write_counter[layer] += len(group)
                    if self._file_counts.get(layer, 0) > self.MAX_FILES_PER_LAYER:
                        self._rollover_if_needed(layer)

        self._clear_recall_cache()  # 批量写入完成，失效 recall 缓存
        return results

    # ------------------------------------------------------------------
    # 检索
    # ------------------------------------------------------------------

    def recall(self, query: str, k: int = 5) -> list[dict]:
        """倒排索引 + 结果缓存优化的检索：先查缓存，再查索引，只读取匹配文件。"""
        cache_key = (query, k)
        with self._locks["HOT"]:  # 缓存读取使用 HOT 层锁（全局写锁）
            if cache_key in self._recall_cache:
                return list(self._recall_cache[cache_key])  # 返回副本，避免外部修改

        results: list[dict] = []
        query_lower = query.lower()
        query_tokens = self._tokenize(query)

        for layer, d in self.dirs.items():
            with self._locks[layer]:
                if not d.exists():
                    continue

                # 通过倒排索引确定候选文件集合
                candidate_files: set[str] | None = None
                for token in query_tokens:
                    files = self._index[layer].get(token)
                    if files is None:
                        continue
                    if candidate_files is None:
                        candidate_files = set(files)
                    else:
                        candidate_files &= files  # 多个词取交集（AND）

                # 如果没有任何命中，尝试直接子串匹配（回退），但只扫描已有候选
                if candidate_files is None or not candidate_files:
                    # 索引未命中，回退到该层全量扫描（兼容旧数据/未建索引情况）
                    for f in d.glob("*.json"):
                        try:
                            data = json.loads(f.read_text(encoding="utf-8"))
                            if query_lower in data.get("content", "").lower():
                                results.append(data)
                        except Exception:
                            continue
                    continue

                # 只读取候选文件
                for fname in candidate_files:
                    f = d / fname
                    try:
                        data = json.loads(f.read_text(encoding="utf-8"))
                        # 二次确认：确保内容真正包含查询（避免索引误报）
                        if query_lower in data.get("content", "").lower():
                            results.append(data)
                    except Exception:
                        continue

        results.sort(key=lambda x: x.get("score", 0), reverse=True)
        final_results = results[:k]

        # 写入缓存（FIFO 清理）
        with self._locks["HOT"]:
            if len(self._recall_cache) >= self._cache_max_size:
                # 移除最早插入的条目
                first_key = next(iter(self._recall_cache))
                del self._recall_cache[first_key]
            self._recall_cache[cache_key] = list(final_results)

        return final_results

    def _clear_recall_cache(self) -> None:
        """清空 recall 缓存（数据变更时调用，确保缓存一致性）。"""
        with self._locks["HOT"]:
            self._recall_cache.clear()

    # ------------------------------------------------------------------
    # 巡检与梦境巩固
    # ------------------------------------------------------------------

    def consolidate(self) -> dict[str, int]:
        """HOT→WARM，过期 WARM→COLD 或丢弃，返回各层处理数。"""
        stats = {"hot_to_warm": 0, "warm_to_cold": 0, "warm_dropped": 0}

        hot_dir = self.dirs["HOT"]
        warm_dir = self.dirs["WARM"]
        cold_dir = self.dirs["COLD"]

        # HOT -> WARM
        with self._locks["HOT"], self._locks["WARM"]:
            if hot_dir.exists():
                for f in list(hot_dir.glob("*.json")):
                    try:
                        data = json.loads(f.read_text(encoding="utf-8"))
                        if data.get("score", 0) >= 7:
                            entry = MemoryEntry(
                                layer="WARM",
                                content=data["content"],
                                importance=data.get("importance", 5),
                                emotion=data.get("emotion", 0),
                                valence=data.get("valence", "neutral"),
                                tags=data.get("tags", []),
                                project=data.get("project", ""),
                                related=data.get("related", []),
                            )
                            # 直接写 WARM，不走 store（避免嵌套锁与重复 rollover）
                            self._direct_write("WARM", entry, data)
                            stats["hot_to_warm"] += 1
                        f.unlink(missing_ok=True)
                        self._remove_from_index("HOT", f.name)
                        self._file_counts["HOT"] = max(0, self._file_counts.get("HOT", 0) - 1)
                    except Exception:
                        continue

        # WARM -> COLD / drop
        cutoff = datetime.now() - timedelta(days=7)
        with self._locks["WARM"], self._locks["COLD"]:
            if warm_dir.exists():
                for f in list(warm_dir.glob("*.json")):
                    try:
                        data = json.loads(f.read_text(encoding="utf-8"))
                        created = datetime.fromisoformat(
                            data.get("created", datetime.now().isoformat())
                        )
                        if created < cutoff:
                            if data.get("score", 0) >= 7:
                                entry = MemoryEntry(
                                    layer="COLD",
                                    content=data["content"],
                                    importance=data.get("importance", 5),
                                    tags=data.get("tags", []),
                                    project=data.get("project", ""),
                                    related=data.get("related", []),
                                )
                                self._direct_write("COLD", entry, data)
                                stats["warm_to_cold"] += 1
                            else:
                                stats["warm_dropped"] += 1
                            f.unlink(missing_ok=True)
                            self._remove_from_index("WARM", f.name)
                            self._file_counts["WARM"] = max(
                                0, self._file_counts.get("WARM", 0) - 1
                            )
                    except Exception:
                        continue

        self._clear_recall_cache()  # 巡检变更数据，失效 recall 缓存
        return stats

    def _direct_write(
        self, layer: str, entry: MemoryEntry, data: dict | None = None
    ) -> None:
        """直接写入指定层文件，不经过 store 的锁与 rollover（供 consolidate 内部调用，已在外层持锁）。

        如果提供 data，会顺带更新该层的倒排索引。
        """
        d = self.dirs[layer]
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe = "".join(c if c.isalnum() else "_" for c in entry.content[:20])
        fname = f"{ts}_{safe}.json"
        path = d / fname

        if data is None:
            data = {
                "layer": entry.layer,
                "content": entry.content,
                "importance": entry.importance,
                "emotion": entry.emotion,
                "valence": entry.valence,
                "tags": entry.tags,
                "project": entry.project,
                "created": entry.created,
                "related": entry.related,
                "score": entry.score,
            }

        try:
            self._atomic_write(path, data, do_fsync=False)
            self._file_counts[layer] = self._file_counts.get(layer, 0) + 1
            self._add_to_index(layer, fname, entry.content, entry.tags)
        except Exception:
            pass

    def dream(self) -> dict:
        """梦境巩固协议 DCP（线程安全版）。"""
        report = {
            "timestamp": datetime.now().isoformat(),
            "replay": [],
            "filter": [],
            "link": [],
            "compress": [],
            "surface": [],
        }

        with self._locks["HOT"]:
            if self.dirs["HOT"].exists():
                for f in self.dirs["HOT"].glob("*.json"):
                    try:
                        data = json.loads(f.read_text(encoding="utf-8"))
                        report["replay"].append(data.get("content", ""))
                    except Exception:
                        continue

        report["filter"] = list(report["replay"])
        report["link"] = ["m3-evolution ↔ m3-memory：进化需要记忆支撑"]
        stats = self.consolidate()
        report["compress"] = [f"consolidate stats: {stats}"]
        report["surface"] = ["用户偏好：中文回复，简洁直接", "当前项目：m3-integrated"]

        dream_path = self.dirs["DREAM"] / f"last-dream-{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.md"
        lines = [f"# 梦境巩固报告 · {datetime.now().strftime('%Y-%m-%d %H:%M')}"]
        for section, items in report.items():
            if items and section != "timestamp":
                lines.append(f"\n## {section.upper()}")
                for it in items:
                    lines.append(f"- {it}")
        self._atomic_write(dream_path, {"content": "\n".join(lines)}, do_fsync=False)
        report["dream_file"] = str(dream_path)
        self._clear_recall_cache()  # 梦境巩固变更数据，失效 recall 缓存
        return report

    def stats(self) -> dict[str, int]:
        """返回各层当前文件数（用于压测观测）。"""
        result: dict[str, int] = {}
        for layer, d in self.dirs.items():
            with self._locks[layer]:
                result[layer.lower()] = self._file_counts.get(layer, 0)
        return result
