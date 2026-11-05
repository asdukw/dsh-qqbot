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


if __name__ == "__main__":
    unittest.main()
