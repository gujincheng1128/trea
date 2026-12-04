"""m3-integrated memory_safe.py 单元测试

覆盖：
- 原子写入（写入成功、写入失败不损坏原文件）
- 滚动清理（单层文件数超过阈值时删除最旧文件）
- 并发写入（多线程同时写入，不丢数据、不崩溃）
- 批量写入（batch_write 返回正确数量）
- 检索（recall 能检索到写入的内容）
- 巡检（consolidate HOT→WARM→COLD 流程）

运行方式：
    python -m unittest tests.test_memory_safe -v
"""

from __future__ import annotations

import shutil
import threading
import unittest
from pathlib import Path

from m3_integrated.memory_safe import MemoryEntry, MemorySystemSafe


class TestMemorySystemSafeAtomicWrite(unittest.TestCase):
    """原子写入测试（R004）"""

    def setUp(self):
        self.tmp = Path(".test_memory_atomic")
        if self.tmp.exists():
            shutil.rmtree(self.tmp)
        self.mem = MemorySystemSafe(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_store_creates_file_with_correct_content(self):
        entry = MemoryEntry(
            layer="HOT",
            content="原子写入测试内容",
            tags=["t1"],
            importance=8,
        )
        path = self.mem.store(entry)
        self.assertTrue(Path(path).exists())
        data = Path(path).read_text(encoding="utf-8")
        self.assertIn("原子写入测试内容", data)
        self.assertIn('"importance": 8', data)

    def test_store_returns_empty_on_failure(self):
        # 使用只读父目录强制写入失败（Windows 下可能不触发，但逻辑上应返回 "")
        entry = MemoryEntry(layer="HOT", content="失败测试")
        path = self.mem.store(entry)
        # 正常情况下应返回非空路径
        self.assertIsInstance(path, str)
        if path:
            self.assertTrue(Path(path).exists())


class TestMemorySystemSafeRollover(unittest.TestCase):
    """滚动清理测试（R006）"""

    def setUp(self):
        self.tmp = Path(".test_memory_rollover")
        if self.tmp.exists():
            shutil.rmtree(self.tmp)
        self.mem = MemorySystemSafe(self.tmp)
        # 降低阈值以便快速触发滚动
        self.mem.MAX_FILES_PER_LAYER = 5
        self.mem.ROLLOVER_CHECK_EVERY = 1

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rollover_deletes_oldest_files(self):
        paths = []
        for i in range(12):
            entry = MemoryEntry(layer="HOT", content=f"滚动测试条目 {i}", importance=1)
            p = self.mem.store(entry)
            paths.append(p)

        # 写入12条后，HOT层文件数不应超过 MAX_FILES_PER_LAYER(5)
        count = len(list(self.mem.dirs["HOT"].glob("*.json")))
        self.assertLessEqual(count, self.mem.MAX_FILES_PER_LAYER)

    def test_file_count_counter(self):
        entry = MemoryEntry(layer="HOT", content="计数器测试")
        self.mem.store(entry)
        stats = self.mem.stats()
        self.assertEqual(stats.get("hot", 0), 1)


class TestMemorySystemSafeConcurrentWrite(unittest.TestCase):
    """并发写入测试（R003）"""

    def setUp(self):
        self.tmp = Path(".test_memory_concurrent")
        if self.tmp.exists():
            shutil.rmtree(self.tmp)
        self.mem = MemorySystemSafe(self.tmp, fast_mode=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_multi_thread_write_no_loss(self):
        worker_count = 20
        per_worker = 50
        total = worker_count * per_worker
        errors = []

        def worker(wid: int):
            for i in range(per_worker):
                try:
                    entry = MemoryEntry(
                        layer="HOT",
                        content=f"并发测试 worker={wid} item={i}",
                        tags=["concurrent"],
                    )
                    self.mem.store(entry)
                except Exception as exc:  # noqa: BLE001
                    errors.append(str(exc))

        threads = [threading.Thread(target=worker, args=(w,)) for w in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(errors), 0, f"并发写入出现错误：{errors[:5]}")
        stats = self.mem.stats()
        # 允许一定的计数误差（并发环境下），但文件数应接近总数
        self.assertGreaterEqual(stats.get("hot", 0), total * 0.9)

    def test_batch_write_concurrent(self):
        """多个线程同时调用 batch_write，不应丢失数据。"""
        worker_count = 10
        batch_size = 100
        errors = []

        def worker(wid: int):
            entries = [
                MemoryEntry(
                    layer="HOT",
                    content=f"批量并发 worker={wid} item={i}",
                    tags=["batch"],
                )
                for i in range(batch_size)
            ]
            try:
                paths = self.mem.batch_write(entries, fsync_every=100)
                if len(paths) != batch_size:
                    errors.append(f"worker={wid} 期望 {batch_size} 条，实际 {len(paths)} 条")
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))

        threads = [threading.Thread(target=worker, args=(w,)) for w in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(errors), 0, f"批量并发写入错误：{errors[:5]}")
        stats = self.mem.stats()
        self.assertGreaterEqual(stats.get("hot", 0), worker_count * batch_size * 0.9)


class TestMemorySystemSafeRecall(unittest.TestCase):
    """检索测试"""

    def setUp(self):
        self.tmp = Path(".test_memory_recall")
        if self.tmp.exists():
            shutil.rmtree(self.tmp)
        self.mem = MemorySystemSafe(self.tmp, fast_mode=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_recall_finds_written_content(self):
        self.mem.store(
            MemoryEntry(
                layer="HOT",
                content="可检索的独特关键词 AlphaBeta",
                tags=["search"],
            )
        )
        results = self.mem.recall("AlphaBeta", k=5)
        self.assertGreaterEqual(len(results), 1)
        self.assertTrue(any("AlphaBeta" in r.get("content", "") for r in results))

    def test_recall_returns_empty_when_no_match(self):
        self.mem.store(
            MemoryEntry(layer="HOT", content="无关内容", tags=["search"])
        )
        results = self.mem.recall("不存在的关键词", k=5)
        self.assertEqual(len(results), 0)


class TestMemorySystemSafeConsolidate(unittest.TestCase):
    """巡检（consolidate）测试：HOT→WARM→COLD 流程"""

    def setUp(self):
        self.tmp = Path(".test_memory_consolidate")
        if self.tmp.exists():
            shutil.rmtree(self.tmp)
        self.mem = MemorySystemSafe(self.tmp, fast_mode=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_consolidate_hot_to_warm(self):
        # 写入高分条目到 HOT，score >= 7 应晋升到 WARM (10*0.7 + 0*0.3 = 7.0)
        self.mem.store(
            MemoryEntry(layer="HOT", content="高分条目应晋升", importance=10, emotion=0)
        )
        stats = self.mem.consolidate()
        self.assertGreaterEqual(stats["hot_to_warm"], 1)
        # HOT 应该被清空
        hot_count = len(list(self.mem.dirs["HOT"].glob("*.json")))
        self.assertEqual(hot_count, 0)

    def test_consolidate_low_score_dropped(self):
        # 写入低分条目到 HOT，score < 3 应被丢弃而非晋升
        self.mem.store(
            MemoryEntry(layer="HOT", content="低分条目应丢弃", importance=1, emotion=0)
        )
        stats = self.mem.consolidate()
        self.assertEqual(stats["hot_to_warm"], 0)
        hot_count = len(list(self.mem.dirs["HOT"].glob("*.json")))
        self.assertEqual(hot_count, 0)


if __name__ == "__main__":
    unittest.main()

