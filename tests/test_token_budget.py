from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

from main import AppConfig, Bot, load_config  # noqa: E402
from onebot import MessageEvent  # noqa: E402
from usage import UsageStore  # noqa: E402


def message(user_id: int = 7) -> MessageEvent:
    return MessageEvent(
        message_type="private",
        user_id=user_id,
        message_id=1,
        text="你好",
        at_me=False,
        sender_name="tester",
        received_at=time.time(),
    )


class UsageBudgetConfigTests(unittest.TestCase):
    def test_daily_limit_defaults_to_disabled_and_clamps_negative(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text("", encoding="utf-8")
            self.assertEqual(load_config(path).usage.daily_token_limit, 0)
            path.write_text(
                "[usage]\ndaily_token_limit = 50000\n", encoding="utf-8"
            )
            self.assertEqual(load_config(path).usage.daily_token_limit, 50000)
            path.write_text(
                "[usage]\ndaily_token_limit = -1\n", encoding="utf-8"
            )
            self.assertEqual(load_config(path).usage.daily_token_limit, 0)


class TokenBudgetGuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = UsageStore(Path(self.tmp.name) / "usage.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def make_bot(self, limit: int = 100) -> Bot:
        bot = object.__new__(Bot)
        bot.config = AppConfig()
        bot.config.usage.daily_token_limit = limit
        bot._usage = self.store
        bot._send = AsyncMock()
        bot._token_budget_notices = {}
        return bot

    def record_usage(self, tokens: int, conversation_id: str = "private:7") -> None:
        self.store.record(
            source="thin",
            purpose="chat",
            conversation_id=conversation_id,
            input_tokens=tokens,
            created_at=int(time.time()),
        )

    async def test_over_budget_notifies_once(self) -> None:
        bot = self.make_bot()
        self.record_usage(101)

        self.assertTrue(await bot._token_budget_guard("private:7", message()))
        self.assertTrue(await bot._token_budget_guard("private:7", message()))

        bot._send.assert_awaited_once()
        self.assertIn("额度", bot._send.await_args.args[1])

    async def test_under_budget_allows_the_turn(self) -> None:
        bot = self.make_bot()
        self.record_usage(99)

        self.assertFalse(await bot._token_budget_guard("private:7", message()))
        bot._send.assert_not_awaited()

    async def test_admin_bypasses_the_budget(self) -> None:
        bot = self.make_bot()
        bot.config.bot.admin_qq_ids = (7,)
        self.record_usage(101)

        self.assertFalse(await bot._token_budget_guard("private:7", message()))
        bot._send.assert_not_awaited()

    async def test_proactive_skip_is_silent(self) -> None:
        bot = self.make_bot()
        self.record_usage(101, conversation_id="group:42")
        event = MessageEvent(
            message_type="group",
            user_id=7,
            message_id=2,
            text="群里闲聊",
            at_me=False,
            sender_name="tester",
            group_id=42,
        )

        self.assertTrue(
            await bot._token_budget_guard(
                "group:42", event, notify=False
            )
        )
        bot._send.assert_not_awaited()

    async def test_reply_short_circuits_before_model_call(self) -> None:
        bot = self.make_bot()
        bot.dsh = None
        bot._reply_llm = AsyncMock()
        self.record_usage(101)

        result = await bot._reply("private:7", message(), "你好")

        self.assertIsNone(result)
        bot._reply_llm.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
