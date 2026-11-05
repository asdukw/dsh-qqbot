"""Feed subscription handling, split out of Bot."""

from __future__ import annotations

from typing import Any

from config import AppConfig
from feeds import (
    FeedError,
    FeedPoller,
    FeedStore,
    bilibili_feed_url,
    feed_log_text,
    feed_log_url,
    feed_title,
    fetch_feed,
    format_entry,
    parse_feed,
)
from log_context import get_logger
from onebot import MessageEvent
from tasks import resolve_target

log = get_logger("qqbot")


class FeedHandler:
    """Owns the feed poller plus subscription creation and delivery."""

    def __init__(
        self,
        config: AppConfig,
        store: FeedStore | None,
        send_to_chat: Any,
        ready: Any = None,
    ) -> None:
        self.config = config
        self.store = store
        self.send_to_chat = send_to_chat
        self._ready = ready
        self.poller: FeedPoller | None = None

    def start_feeds(self) -> None:
        if self.store is None or not self.config.feeds.enabled:
            return
        self.poller = FeedPoller(
            self.store,
            self.send_feed,
            check_seconds=self.config.feeds.check_seconds,
            max_new=self.config.feeds.max_new,
            # A mirror hiccup should not mark the subscription as broken.
            fetcher=lambda url: fetch_feed(url, retries=1),
        )
        self.poller.start()
        log.info("feed poller started (%d subscription(s))", self.store.count())

    async def send_feed(self, record: Any, entry: Any) -> None:
        await self.send_to_chat(
            record.chat_type, record.chat_id, format_entry(record.title, entry)
        )

    async def add_feed(
        self, event: MessageEvent, target: str
    ) -> tuple[Any, bool]:
        store = self.store
        if store is None or not self.config.feeds.enabled:
            raise ValueError("订阅没有启用")
        if self.config.feeds.max_subs and store.count() >= self.config.feeds.max_subs:
            raise ValueError(f"订阅数已达上限（{self.config.feeds.max_subs}）")
        target = target.strip()
        source = "rss"
        if target.isdigit() or "bilibili.com" in target:
            url = bilibili_feed_url(target, self.config.feeds.rsshub_base)
            source = "bilibili"
        elif target.startswith(("http://", "https://")):
            url = target
        else:
            raise ValueError("请给 B 站 UID、空间链接或 RSS 地址")
        try:
            # Public mirrors return 503 while their upstream is throttled;
            # allow two short retries before failing the subscription.
            data = await fetch_feed(url, timeout=20.0, retries=2)
            entries = parse_feed(data)
        except FeedError as exc:
            log.warning(
                "subscription failed: url=%s status=%s error=%s detail=%r",
                feed_log_url(url),
                exc.status,
                feed_log_text(str(exc), url),
                feed_log_text(exc.detail, url)[:200],
            )
            raise
        title = feed_title(data) or url
        chat_type, chat_id = resolve_target(
            "here", event.message_type, event.user_id, event.group_id
        )
        record, created = store.add(
            chat_type=chat_type,
            chat_id=chat_id,
            feed_url=url,
            title=title,
            source=source,
            seen=tuple(entry.id for entry in entries),
        )
        log.info(
            "subscription %s: #%s url=%s entries=%d",
            "added" if created else "exists",
            record.id,
            feed_log_url(record.feed_url),
            len(entries),
        )
        return record, created
