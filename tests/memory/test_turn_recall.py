from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bot"))

import app  # noqa: E402
from memory.store import Memory  # noqa: E402
from sessions import SessionStore  # noqa: E402


class TurnRecallTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.memory = Memory(root / "memory.db")
        self.sessions = SessionStore(root / "memory.db")
        self.bot = SimpleNamespace(
            memory=self.memory,
            sessions=self.sessions,
            _persona=lambda _conversation_id: SimpleNamespace(cutoff=0),
        )
        self.event = SimpleNamespace(message_type="group", group_id=1, user_id=1)

    async def asyncTearDown(self) -> None:
        self.sessions.close()
        self.memory.close()
        self.tmp.cleanup()

    async def test_dsh_boundary_excludes_the_active_session(self) -> None:
        with patch("memory.store.time.time", return_value=1000):
            await self.memory.add("group:1", "user", "长春天气旧消息")
        state, rotated = self.sessions.current("group:1", is_group=True, now=2000)
        self.assertFalse(rotated)
        with patch("memory.store.time.time", return_value=2000):
            await self.memory.add("group:1", "user", "长春天气新消息")

        block = await app.Bot._recall_block(
            self.bot, self.event, "长春天气", before_ts=state.started_at
        )
        self.assertIn("旧消息", block)
        self.assertNotIn("新消息", block)

    async def test_thin_history_window_is_not_recalled_again(self) -> None:
        with patch("memory.store.time.time", return_value=1000):
            await self.memory.add("group:1", "user", "长春天气老消息")
        with patch("memory.store.time.time", return_value=2000):
            await self.memory.add("group:1", "user", "长春天气中消息")
        with patch("memory.store.time.time", return_value=3000):
            await self.memory.add("group:1", "user", "长春天气新消息")

        history, oldest = await self.memory.history_window("group:1", 2)
        self.assertEqual(
            [item["content"] for item in history],
            ["长春天气中消息", "长春天气新消息"],
        )
        self.assertEqual(oldest, 2000)
        block = await app.Bot._recall_block(
            self.bot, self.event, "长春天气", before_ts=oldest
        )
        self.assertIn("老消息", block)
        self.assertNotIn("中消息", block)
        self.assertNotIn("新消息", block)


if __name__ == "__main__":
    unittest.main()
