"""翻译历史存储层单元测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.history import HistoryItem, HistoryStore, humanize_time, is_continuation  # noqa: E402


class HistoryStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "history.json"

    def _store(self, limit: int = 20) -> HistoryStore:
        return HistoryStore(self.path, limit)

    def test_add_and_order(self):
        store = self._store()
        store.add("你好", "Hello")
        store.add("谢谢", "Thanks")
        items = store.items()
        self.assertEqual([i.source_text for i in items], ["谢谢", "你好"])  # 新的在前

    def test_duplicate_moves_to_top_and_updates(self):
        store = self._store()
        store.add("你好", "Hello")
        store.add("谢谢", "Thanks")
        store.add("你好", "Hi there")
        items = store.items()
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].source_text, "你好")
        self.assertEqual(items[0].target_text, "Hi there")

    def test_same_text_other_direction_is_separate(self):
        store = self._store()
        store.add("Hello", "你好", src_lang="en", tgt_lang="zh")
        store.add("Hello", "喂", src_lang="zh", tgt_lang="en")
        self.assertEqual(len(store), 2)

    def test_limit_trimmed(self):
        store = self._store(limit=5)
        for i in range(8):
            store.add(f"原文{i}", f"text{i}")
        self.assertEqual(len(store), 5)
        self.assertEqual(store.items()[0].source_text, "原文7")

    def test_blank_ignored(self):
        store = self._store()
        store.add("   ", "Hello")
        store.add("你好", "  ")
        self.assertEqual(len(store), 0)

    def test_persist_and_reload(self):
        store = self._store()
        store.add("你好", "Hello")
        store.add("谢谢", "Thanks")
        reloaded = self._store()
        self.assertEqual(len(reloaded), 2)
        self.assertEqual(reloaded.items()[0].source_text, "谢谢")

    def test_clear(self):
        store = self._store()
        store.add("你好", "Hello")
        store.clear()
        self.assertEqual(len(store), 0)
        self.assertEqual(len(self._store()), 0)   # 清空也要落盘

    def test_broken_file_tolerated(self):
        self.path.write_text("{ not json", encoding="utf-8")
        store = self._store()
        self.assertEqual(len(store), 0)
        store.add("你好", "Hello")               # 损坏文件不影响后续写入
        self.assertEqual(len(self._store()), 1)

    def test_bad_entries_skipped(self):
        self.path.write_text(
            json.dumps(
                {
                    "items": [
                        {"source_text": "你好", "target_text": "Hello", "ts": 100},
                        {"source_text": None, "target_text": "x"},
                        "垃圾数据",
                        {"source_text": "", "target_text": ""},
                        {"source_text": "谢谢", "target_text": "Thanks", "ts": 200,
                         "src_lang": "zh", "tgt_lang": "en"},
                    ]
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        store = self._store()
        self.assertEqual(len(store), 2)
        self.assertEqual(store.items()[0].source_text, "谢谢")  # 按 ts 倒序

    def test_long_text_truncated(self):
        store = self._store()
        store.add("长" * 6000, "x" * 6000)
        self.assertLessEqual(len(store.items()[0].source_text), 4000)

    def test_no_path_works_in_memory(self):
        store = HistoryStore(None, 10)
        store.add("你好", "Hello")
        self.assertEqual(len(store), 1)
        self.assertFalse(store.save())

    def test_direction_label(self):
        item = HistoryItem("你好", "Hello", "zh", "en")
        self.assertEqual(item.direction_label, "中文 → English")
        item2 = HistoryItem("Hello", "你好", "en", "zh")
        self.assertEqual(item2.direction_label, "English → 中文")


class ContinuationTest(unittest.TestCase):
    def test_prefix_growth_is_continuation(self):
        self.assertTrue(is_continuation("你好", "你好世界"))
        self.assertTrue(is_continuation("你好世界", "你好"))

    def test_different_sentence_is_not(self):
        self.assertFalse(is_continuation("早上好", "晚安"))
        self.assertFalse(is_continuation("", "晚安"))
        self.assertFalse(is_continuation("早上好", ""))


class HumanizeTimeTest(unittest.TestCase):
    def test_buckets(self):
        now = time.time()
        self.assertEqual(humanize_time(now - 5, now), "刚刚")
        self.assertEqual(humanize_time(now - 180, now), "3 分钟前")
        self.assertEqual(humanize_time(now - 7200, now), "2 小时前")
        self.assertIn("昨天", humanize_time(now - 90000, now))
        self.assertRegex(humanize_time(now - 400000, now), r"\d{2}-\d{2} \d{2}:\d{2}")


if __name__ == "__main__":
    unittest.main()
