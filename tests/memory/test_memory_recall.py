from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bot"))

from memory.store import Memory, format_recall, recall_terms  # noqa: E402


class RecallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.memory = Memory(Path(self.tmp.name) / "memory.db")

    def tearDown(self) -> None:
        self.memory.close()
        self.tmp.cleanup()

    def test_finds_chinese_substrings_in_the_same_conversation(self) -> None:
        asyncio.run(self.memory.add("group:1", "user", "今天长春天气不错，适合出门"))
        asyncio.run(self.memory.add("group:1", "assistant", "那就多穿一点"))
        asyncio.run(self.memory.add("group:2", "user", "长春天气别处"))
        rows = asyncio.run(self.memory.recall("group:1", "长春天气怎么样"))
        self.assertTrue(rows)
        self.assertIn("长春天气", rows[0][1])
        self.assertTrue(all("别处" not in row[1] for row in rows))

    def test_short_query_falls_back_to_like(self) -> None:
        asyncio.run(self.memory.add("group:1", "user", "天气不错"))
        rows = asyncio.run(self.memory.recall("group:1", "天气"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "天气不错")

    def test_no_terms_returns_empty(self) -> None:
        self.assertEqual(asyncio.run(self.memory.recall("group:1", " ！？ ")), [])

    def test_terms_are_sampled_from_cjk_runs(self) -> None:
        terms = recall_terms("长春天气怎么样")
        self.assertIn("长春天", terms)
        self.assertIn("春天气", terms)
        self.assertLessEqual(len(terms), 8)
        self.assertEqual(recall_terms("好的"), ["好的"])
        self.assertEqual(recall_terms("a"), [])

    def test_recall_before_ts_bounds_the_window(self) -> None:
        with patch("memory.store.time.time", return_value=1000):
            asyncio.run(self.memory.add("group:1", "user", "长春天气旧消息"))
        with patch("memory.store.time.time", return_value=2000):
            asyncio.run(self.memory.add("group:1", "user", "长春天气新消息"))
        older = asyncio.run(self.memory.recall("group:1", "长春天气", before_ts=1500))
        self.assertEqual([row[1] for row in older], ["长春天气旧消息"])
        self.assertEqual(len(asyncio.run(self.memory.recall("group:1", "长春天气"))), 2)
        self.assertEqual(
            len(asyncio.run(self.memory.recall("group:1", "长春天气", before_ts=0))),
            2,
        )

    def test_like_fallback_also_honours_before_ts(self) -> None:
        with patch("memory.store.time.time", return_value=1000):
            asyncio.run(self.memory.add("group:1", "user", "天气旧"))
        with patch("memory.store.time.time", return_value=2000):
            asyncio.run(self.memory.add("group:1", "user", "天气新"))
        rows = asyncio.run(self.memory.recall("group:1", "天气", before_ts=1500))
        self.assertEqual([row[1] for row in rows], ["天气旧"])

    def test_history_window_returns_the_oldest_timestamp(self) -> None:
        with patch("memory.store.time.time", return_value=1000):
            asyncio.run(self.memory.add("group:1", "user", "一"))
        with patch("memory.store.time.time", return_value=2000):
            asyncio.run(self.memory.add("group:1", "user", "二"))
        items, oldest = asyncio.run(self.memory.history_window("group:1", 10))
        self.assertEqual([item["content"] for item in items], ["一", "二"])
        self.assertEqual(oldest, 1000)
        self.assertEqual(asyncio.run(self.memory.history("group:1", 10)), items)
        _, empty = asyncio.run(self.memory.history_window("group:2", 10))
        self.assertEqual(empty, 0)

    def test_format_recall_adds_time_and_deduplicates(self) -> None:
        timestamp = 1762000000
        stamp = datetime.fromtimestamp(timestamp, ZoneInfo("Asia/Shanghai")).strftime(
            "%m-%d %H:%M"
        )
        text = format_recall([
            ("user", "重复  内容", timestamp),
            ("assistant", "重复 内容", timestamp),
            ("user", "无时间", 0),
        ])
        self.assertIn(f"- {stamp} 对方: 重复 内容", text)
        self.assertEqual(text.count("重复 内容"), 1)
        self.assertIn("- 对方: 无时间", text)
        self.assertNotIn("1970", text)

    def test_format_labels_roles_and_truncates(self) -> None:
        text = format_recall([
            ("user", "问题" * 200, 0),
            ("assistant", "回答", 0),
        ])
        self.assertIn("- 对方:", text)
        self.assertIn("- 你: 回答", text)
        self.assertLess(len(text), 700)
        self.assertIn("…", text)


if __name__ == "__main__":
    unittest.main()
