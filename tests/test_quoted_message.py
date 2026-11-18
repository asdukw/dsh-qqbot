from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

from main import AppConfig, Bot  # noqa: E402
from onebot import MessageEvent, OneBotError, OneBotRejected  # noqa: E402


def make_bot() -> Bot:
    bot = object.__new__(Bot)
    bot.config = AppConfig()
    bot.config.onebot.self_id = 999
    bot.config.bot.quoted_message_context = True
    bot.onebot = AsyncMock()
    return bot


def quoted_event(reply_to: int | None = 555) -> MessageEvent:
    return MessageEvent(
        message_type="group", user_id=7, message_id=1000, text="看这张",
        at_me=True, sender_name="乙", group_id=42, reply_to=reply_to,
    )


def image_message(*urls: str, text: str = "图") -> dict:
    return {
        "message": [
            *({"type": "image", "data": {"url": u, "file": "x.jpg"}} for u in urls),
            {"type": "text", "data": {"text": text}},
        ],
        "sender": {"nickname": "甲"},
    }


class ResolveQuotedTests(unittest.IsolatedAsyncioTestCase):
    async def test_success_returns_images_and_excerpt_deduped(self) -> None:
        bot = make_bot()
        bot.onebot.get_message.return_value = image_message(
            "https://x/a.jpg", "https://x/a.jpg", "https://x/b.jpg", text="  被引用的文字  "
        )
        images, excerpt = await bot._resolve_quoted(quoted_event(), conversation_id="group:42")
        self.assertEqual(images, ["https://x/a.jpg", "https://x/b.jpg"])
        self.assertEqual(excerpt, "被引用的文字")
        bot.onebot.get_message.assert_awaited_once()

    async def test_no_reply_to_does_not_call(self) -> None:
        bot = make_bot()
        images, excerpt = await bot._resolve_quoted(quoted_event(reply_to=None))
        self.assertEqual((images, excerpt), ([], ""))
        bot.onebot.get_message.assert_not_awaited()

    async def test_disabled_switch_does_not_call(self) -> None:
        bot = make_bot()
        bot.config.bot.quoted_message_context = False
        images, excerpt = await bot._resolve_quoted(quoted_event())
        self.assertEqual((images, excerpt), ([], ""))
        bot.onebot.get_message.assert_not_awaited()

    async def test_fetch_failure_degrades(self) -> None:
        for exc in (OneBotError("boom"), OneBotRejected("rejected"), TimeoutError()):
            bot = make_bot()
            bot.onebot.get_message.side_effect = exc
            images, excerpt = await bot._resolve_quoted(quoted_event())
            self.assertEqual((images, excerpt), ([], ""), msg=type(exc).__name__)

    async def test_image_count_capped(self) -> None:
        bot = make_bot()
        bot.onebot.get_message.return_value = image_message(
            *[f"https://x/{i}.jpg" for i in range(8)]
        )
        images, _ = await bot._resolve_quoted(quoted_event())
        self.assertEqual(len(images), 4)

    async def test_excerpt_truncated_to_config(self) -> None:
        bot = make_bot()
        bot.config.bot.group_context_chars = 5
        bot.onebot.get_message.return_value = image_message(text="一二三四五六七八九十")
        _, excerpt = await bot._resolve_quoted(quoted_event())
        self.assertEqual(len(excerpt), 5)

    async def test_context_refs_are_deduped_capped_and_resolved(self) -> None:
        bot = make_bot()

        async def fetch(message_id, timeout=3.0):
            return image_message(text=f"引用内容 {message_id}")

        bot.onebot.get_message.side_effect = fetch
        quotes = await bot._resolve_quoted_refs([100, 100, 200, 300, 400])
        self.assertEqual([quote.message_id for quote in quotes], [200, 300, 400])
        self.assertEqual(
            [quote.text for quote in quotes],
            ["引用内容 200", "引用内容 300", "引用内容 400"],
        )
        self.assertEqual(bot.onebot.get_message.await_count, 3)


class QuotedHintTests(unittest.TestCase):
    def test_renders_delimited_block(self) -> None:
        self.assertEqual(Bot._quoted_hint("原文"), "\n\n[引用消息]\n原文")

    def test_renders_source_message_id(self) -> None:
        self.assertEqual(
            Bot._quoted_hint("原文", message_id=777),
            "\n\n[引用消息 777]\n原文",
        )

    def test_empty_renders_nothing(self) -> None:
        self.assertEqual(Bot._quoted_hint(""), "")
        self.assertEqual(Bot._quoted_hint("   "), "")


if __name__ == "__main__":
    unittest.main()
