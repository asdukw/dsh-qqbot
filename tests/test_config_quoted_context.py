from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

from main import load_config  # noqa: E402


class QuotedMessageContextConfigTests(unittest.TestCase):
    def test_defaults_to_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text("", encoding="utf-8")
            self.assertTrue(load_config(path).bot.quoted_message_context)

    def test_can_be_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text("[bot]\nquoted_message_context = false\n", encoding="utf-8")
            self.assertFalse(load_config(path).bot.quoted_message_context)


class ReplyQueueConfigTests(unittest.TestCase):
    def test_defaults_are_safe_for_production(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text("", encoding="utf-8")
            bot = load_config(path).bot
            self.assertEqual(bot.coalesce_seconds, 0.4)
            self.assertEqual(bot.coalesce_max_messages, 10)
            self.assertEqual(bot.coalesce_max_chars, 12000)
            self.assertEqual(bot.background_queue_timeout, 3.0)

    def test_values_are_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text(
                "[bot]\n"
                "coalesce_seconds = 99\n"
                "coalesce_max_messages = 0\n"
                "coalesce_max_chars = 1\n"
                "background_queue_timeout = 0\n",
                encoding="utf-8",
            )
            bot = load_config(path).bot
            self.assertEqual(bot.coalesce_seconds, 5.0)
            self.assertEqual(bot.coalesce_max_messages, 1)
            self.assertEqual(bot.coalesce_max_chars, 1000)
            self.assertEqual(bot.background_queue_timeout, 0.1)


if __name__ == "__main__":
    unittest.main()
