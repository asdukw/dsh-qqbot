"""Daily report handling, split out of Bot."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from config import TZ, AppConfig
from core.text import qq_plain_text, split_text
from daily import DailyReporter, DailyStore, DayStats, write_commentary
from log_context import get_logger
from onebot import MessageEvent
from prompt import build_system_prompt

log = get_logger("qqbot")


class DailyHandler:
    """Owns the DailyReporter plus report delivery and commentary."""

    def __init__(
        self,
        config: AppConfig,
        store: DailyStore | None,
        client: Any,
        persona_of: Any,
        send_to_chat: Any,
        slot: Any,
        ready: Any = None,
    ) -> None:
        self.config = config
        self.store = store
        self.client = client
        self.persona_of = persona_of
        self.send_to_chat = send_to_chat
        self.slot = slot
        self._ready = ready
        self.reporter: DailyReporter | None = None
        if store is not None:
            self.reporter = DailyReporter(
                store,
                config.paths.database,
                self.send_daily,
                self.daily_commentary,
                deliver=self.deliver_daily,
                settings=config.daily,
                ready=lambda: bool(self._ready()) if self._ready is not None else False,
            )

    def start_daily(self) -> None:
        if self.reporter is None or not self.config.daily.enabled:
            return
        self.reporter.start()
        groups = (
            "all"
            if not self.config.daily.groups
            else ",".join(str(group) for group in self.config.daily.groups)
        )
        log.info(
            "daily reporter started (%02d:%02d, groups=%s, private=%s)",
            self.config.daily.hour,
            self.config.daily.minute,
            groups,
            "on" if self.config.daily.private else "off",
        )

    async def send_daily(self, chat_type: str, chat_id: int, text: str) -> None:
        text = qq_plain_text(text)
        for chunk in split_text(text, self.config.bot.max_reply_chars):
            await self.send_to_chat(chat_type, chat_id, chunk)
            await asyncio.sleep(0.35)

    async def deliver_daily(self, stats: DayStats) -> str:
        async with self.slot(stats.conversation_id):
            self.persona_of(stats.conversation_id)
            reporter = self.reporter
            if reporter is None:
                raise ValueError('daily reporter unavailable')
            text = await reporter._compose(stats)
            await self.send_daily(stats.chat_type, stats.chat_id, text)
            return text

    async def daily_commentary(self, stats: DayStats) -> str:
        card = self.persona_of(stats.conversation_id).card
        lore = card.lorebook.select(str(stats), max_chars=self.config.bot.lore_max_chars)
        system = build_system_prompt(
            card.data, card.name, "大家" if stats.chat_type == "group" else "对方",
            datetime.now(TZ), lore,
        )
        return await write_commentary(
            self.client,
            system_prompt=system,
            stats=stats,
            hint=self.config.daily.prompt,
            max_chars=self.config.daily.max_chars,
        )

    async def send_daily_report(
        self, event: MessageEvent, day: date | None = None
    ) -> bool:
        """Manual /daily: send this chat's report for `day` (default yesterday)."""
        reporter = self.reporter
        if reporter is None:
            return False
        if event.message_type == "group" and event.group_id is not None:
            conversation_id = f"group:{event.group_id}"
        elif event.message_type == "private":
            conversation_id = f"private:{event.user_id}"
        else:
            return False
        target_day = day or (datetime.now(TZ) - timedelta(days=1)).date()
        return await reporter.send_now(conversation_id, target_day)
