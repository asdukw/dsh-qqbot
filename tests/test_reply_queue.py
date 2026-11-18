from __future__ import annotations

import asyncio
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

from interaction.group_context import (  # noqa: E402
    GroupLine,
    TurnSnapshot,
    format_group_batch,
)
from main import AppConfig, Bot  # noqa: E402
from onebot import MessageEvent  # noqa: E402
from reply_queue import PendingReply, ReplyQueue  # noqa: E402


def event(message_id: int, text: str, *, images: tuple[str, ...] = ()) -> MessageEvent:
    return MessageEvent(
        "private",
        7,
        message_id,
        text,
        False,
        "tester",
        images=images,
        received_at=time.time(),
    )


def make_bot(*, coalesce_seconds: float = 0.05) -> Bot:
    bot = object.__new__(Bot)
    bot.config = AppConfig()
    bot.config.bot.reply_private = True
    bot.config.bot.coalesce_seconds = coalesce_seconds
    bot.config.bot.coalesce_max_messages = 10
    bot.config.bot.coalesce_max_chars = 12000
    bot.config.bot.background_queue_timeout = 0.05
    bot._names = {}
    bot._locks = {}
    bot._global = asyncio.Semaphore(3)
    bot._background = asyncio.Semaphore(1)
    bot._log_chat_event = Mock()
    bot.commands = SimpleNamespace(is_command=Mock(return_value=False))
    bot.story = None
    bot._maybe_reload_model = AsyncMock()
    bot._reply = AsyncMock(return_value=None)
    return bot


class ReplyQueueTests(unittest.TestCase):
    def test_enqueue_marks_one_worker_and_drains_bounded_batches(self) -> None:
        queue = ReplyQueue(max_messages=2, max_chars=10000)
        self.assertTrue(queue.enqueue(PendingReply(event(1, "one"), "one", 1.0)))
        self.assertFalse(queue.enqueue(PendingReply(event(2, "two"), "two", 2.0)))
        self.assertEqual(queue.pending_count, 2)

        batch = queue.drain()
        assert batch is not None
        self.assertEqual([entry.event.message_id for entry in batch.entries], [1, 2])
        self.assertEqual(batch.text, "one\ntwo")
        self.assertEqual(batch.trigger.message_id, 2)
        self.assertEqual(batch.received_at, 1.0)
        self.assertTrue(batch.coalesced)
        self.assertEqual([line.message_id for line in batch.lines], [1, 2])
        self.assertFalse(queue.has_pending)
        self.assertTrue(queue.finish())
        self.assertFalse(queue.active)

    def test_batch_limits_leave_overflow_for_the_next_turn(self) -> None:
        queue = ReplyQueue(max_messages=2, max_chars=7)
        queue.enqueue(PendingReply(event(1, "one"), "one", 1.0))
        queue.enqueue(PendingReply(event(2, "two"), "two", 2.0))
        queue.enqueue(PendingReply(event(3, "three"), "three", 3.0))

        first = queue.drain()
        assert first is not None
        self.assertEqual([entry.event.message_id for entry in first.entries], [1])
        self.assertTrue(queue.has_pending)
        self.assertFalse(queue.finish())
        second = queue.drain()
        assert second is not None
        self.assertEqual([entry.event.message_id for entry in second.entries], [2])
        third = queue.drain()
        assert third is not None
        self.assertEqual([entry.event.message_id for entry in third.entries], [3])

    def test_snapshot_targets_and_images_include_coalesced_messages(self) -> None:
        first = GroupLine("a", "one", ("a.png",), 1, 101)
        second = GroupLine("b", "two", ("b.png",), 2, 102)
        snapshot = TurnSnapshot((), (), second, (first,))
        self.assertEqual([line.message_id for line in snapshot.targets], [101, 102])
        self.assertEqual(snapshot.images(4), ["a.png", "b.png"])

    def test_group_batch_prompt_keeps_every_addressed_message_visible(self) -> None:
        first = GroupLine("a", "one", (), 1, 101)
        second = GroupLine("b", "two", (), 2, 102)
        body = format_group_batch((), (first, second), 1000)
        self.assertIn("消息ID:101", body)
        self.assertIn("消息ID:102", body)
        self.assertIn("one", body)
        self.assertIn("two", body)


class ReplyCoalescingTests(unittest.IsolatedAsyncioTestCase):
    async def test_initial_window_merges_back_to_back_messages(self) -> None:
        bot = make_bot()
        await asyncio.gather(
            bot.handle(event(1, "第一条")),
            bot.handle(event(2, "第二条")),
        )

        bot._reply.assert_awaited_once()
        args, kwargs = bot._reply.await_args
        self.assertEqual(args[0], "private:7")
        self.assertEqual(args[2], "第一条\n第二条")
        self.assertEqual([line.message_id for line in kwargs["batch_lines"]], [1])

    async def test_messages_arriving_during_generation_merge_into_next_turn(self) -> None:
        bot = make_bot()
        started = asyncio.Event()
        release = asyncio.Event()
        calls: list[tuple[str, int, tuple[GroupLine, ...]]] = []

        async def reply(conversation, trigger, text, **kwargs):
            calls.append((text, trigger.message_id, kwargs.get("batch_lines", ())))
            if len(calls) == 1:
                started.set()
                await release.wait()
            return None

        bot._reply = AsyncMock(side_effect=reply)
        first = asyncio.create_task(bot.handle(event(1, "第一条")))
        await started.wait()
        second = asyncio.create_task(bot.handle(event(2, "第二条")))
        third = asyncio.create_task(bot.handle(event(3, "第三条")))
        await asyncio.sleep(0.01)
        release.set()
        await asyncio.gather(first, second, third)

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][0], "第二条\n第三条")
        self.assertEqual(calls[1][1], 3)
        self.assertEqual([line.message_id for line in calls[1][2]], [2])

    async def test_background_slot_drops_after_timeout_but_interactive_continues(self) -> None:
        bot = make_bot()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def hold_background() -> None:
            async with bot._background_slot("group:1"):
                entered.set()
                await release.wait()

        holder = asyncio.create_task(hold_background())
        await entered.wait()
        with self.assertRaises(TimeoutError):
            async with bot._background_slot("group:2", wait_seconds=0.01):
                pass
        async with bot._interactive_slot("group:2"):
            pass
        release.set()
        await holder


if __name__ == "__main__":
    unittest.main()
