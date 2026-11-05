"""Sticker collection, tagging and sending, split out of Bot."""

from __future__ import annotations

import asyncio
import base64
import sqlite3
import time
from collections import deque
from pathlib import Path
from typing import Any

from config import AppConfig
from content_policy import require_safe
from llm import LLMError
from log_context import get_logger
from onebot import MessageEvent, OneBotError

from media.stickers import (
    StickerError,
    StickerStore,
    download_image,
    parse_tags,
    preview_jpeg,
)

log = get_logger("qqbot")


class StickerHandler:
    """Owns sticker rate-limit state, collection, tagging and sending."""

    def __init__(
        self,
        config: AppConfig,
        store: StickerStore | None,
        client: Any,
        onebot: Any,
        remember_own_message: Any,
    ) -> None:
        self.config = config
        self.store = store
        self.client = client
        self.onebot = onebot
        self._remember_own_message = remember_own_message
        # Collection budget and send rate limits, per chat.
        self._budget: dict[int, deque[float]] = {}
        self._sends: dict[int, deque[float]] = {}
        self._last_send: dict[int, float] = {}

    def _budget_ok(self, group_id: int) -> bool:
        limit = self.config.stickers.max_per_hour
        if limit <= 0:
            return False
        now = time.time()
        window = self._budget.setdefault(group_id, deque())
        while window and now - window[0] > 3600:
            window.popleft()
        if len(window) >= limit:
            return False
        window.append(now)
        return True

    async def collect_stickers(self, event: MessageEvent) -> None:
        """Download a group's stickers into the library; never blocks a reply."""
        store = self.store
        if store is None or not self.config.stickers.collect:
            return
        if event.message_type != "group" or event.group_id is None:
            return
        for url in event.stickers[:2]:
            if not self._budget_ok(event.group_id):
                return
            try:
                data, mime = await download_image(
                    url, max_bytes=self.config.stickers.max_bytes
                )
                record, created = await asyncio.to_thread(
                    store.add_bytes,
                    data,
                    mime=mime,
                    source=f"group:{event.group_id}",
                    source_kind="chat",
                    max_bytes=self.config.stickers.max_bytes,
                )
            except (StickerError, OSError, sqlite3.Error) as exc:
                log.warning("sticker collect failed: %s", exc)
                continue
            except Exception:  # noqa: BLE001 - a sticker must not break chat
                log.exception("sticker collect crashed")
                return
            if created:
                log.info(
                    "sticker #%s collected from group %s (%d bytes)",
                    record.id, event.group_id, record.size,
                )
                await self.tag_sticker(record, f"group:{event.group_id}")
                await asyncio.to_thread(store.evict, self.config.stickers.max_stored)

    async def tag_sticker(self, record: Any, conversation_id: str = "") -> None:
        """Ask the vision model for a description and a few emotion tags."""
        store = self.store
        if store is None:
            return
        try:
            data = await asyncio.to_thread(Path(record.path).read_bytes)
        except OSError as exc:
            log.warning("cannot read sticker #%s: %s", record.id, exc)
            return
        # Big animated GIFs time out the vision request; send one small frame.
        preview = await asyncio.to_thread(preview_jpeg, data)
        if preview is not None:
            data, mime = preview, "image/jpeg"
        elif len(data) > 512 * 1024:
            log.warning(
                "sticker #%s too large to tag without a preview (%d bytes)",
                record.id, len(data),
            )
            return
        else:
            mime = record.mime or "image/png"
        uri = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        try:
            raw = await self.client.chat([
                {"role": "system", "content": "你是一个表情包标注助手。"},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "这是一个聊天表情包。用不超过 20 个字描述画面和情绪；"
                                "再给 1-3 个情绪标签（如 开心/无语/生气/委屈/得意/疑惑/累/吃饭/睡觉）；"
                                "最后判断是否适合在群聊发送：色情、暴力、违法、辱骂、聊天截图、"
                                "文字过多都算不合适。只返回 JSON："
                                '{"desc": "...", "tags": ["..."], "safe": true}'
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": uri}},
                    ],
                },
            ], purpose="sticker_tag", conversation_id=conversation_id)
        except LLMError as exc:
            log.warning("sticker tagging failed: %s", exc)
            return
        description, tags, safe = parse_tags(raw)
        try:
            await asyncio.to_thread(store.describe, record.id, description, tags)
            if not safe:
                await asyncio.to_thread(store.set_status, record.id, "banned")
        except (ValueError, sqlite3.Error) as exc:
            log.warning("cannot store sticker tags: %s", exc)
            return
        log.info(
            "sticker #%s tagged: chars=%d tags=%d safe=%s",
            record.id, len(description), len(tags), safe,
        )

    def hint(self) -> str:
        store = self.store
        if store is None or not self.config.stickers.send:
            return ""
        try:
            stats = store.stats()
        except sqlite3.Error:
            return ""
        if stats["count"] <= stats["banned"]:
            return ""
        return (
            "\n（想发表情包时，在回复最后单独加一行 [表情: 语气词]，"
            "例如 [表情: 无语]；不想发就省略这一行。）"
        )

    async def send_sticker(self, event: MessageEvent, hint: str) -> None:
        store = self.store
        if store is None or not self.config.stickers.send:
            return
        key = event.group_id if event.group_id is not None else event.user_id
        now = time.time()
        window = self._sends.setdefault(key, deque())
        while window and now - window[0] > 3600:
            window.popleft()
        if len(window) >= self.config.stickers.max_sends_per_hour:
            return
        if now - self._last_send.get(key, 0.0) < self.config.stickers.send_cooldown_seconds:
            return
        record = await asyncio.to_thread(store.pick, hint)
        if record is None:
            return
        require_safe(str(getattr(record, 'description', '') or ''))
        try:
            data = await asyncio.to_thread(Path(record.path).read_bytes)
        except OSError as exc:
            log.warning("cannot read sticker #%s: %s", record.id, exc)
            return
        file = "base64://" + base64.b64encode(data).decode("ascii")
        try:
            if event.message_type == "group" and event.group_id is not None:
                sent = await self.onebot.send_group_image(event.group_id, file)
                self._remember_own_message(
                    event.group_id, int(sent.get("message_id") or 0)
                )
            else:
                await self.onebot.send_private_image(event.user_id, file)
        except (OneBotError, TypeError, ValueError) as exc:
            log.error("failed to send sticker: %s", exc)
            return
        window.append(now)
        self._last_send[key] = now
        store.mark_used(record.id)
        log.info("sent sticker #%s to %s", record.id, key)
