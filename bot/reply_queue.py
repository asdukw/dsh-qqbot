"""Coalesce bursts of addressed QQ messages into one reply turn."""

from __future__ import annotations

from dataclasses import dataclass

from interaction.group_context import GroupLine
from onebot import MessageEvent


@dataclass(frozen=True)
class PendingReply:
    """One message waiting for, or currently using, a reply turn."""

    event: MessageEvent
    text: str
    received_at: float


@dataclass(frozen=True)
class ReplyBatch:
    """An immutable group of messages processed by one model turn."""

    entries: tuple[PendingReply, ...]

    @property
    def trigger(self) -> MessageEvent:
        return self.entries[-1].event

    @property
    def received_at(self) -> float:
        return min(entry.received_at for entry in self.entries)

    @property
    def text(self) -> str:
        return "\n".join(entry.text for entry in self.entries)

    @property
    def lines(self) -> tuple[GroupLine, ...]:
        return tuple(
            GroupLine(
                entry.event.sender_name,
                entry.text,
                tuple(entry.event.images),
                entry.event.user_id,
                entry.event.message_id,
                entry.event.reply_to,
            )
            for entry in self.entries
        )

    @property
    def coalesced(self) -> bool:
        return len(self.entries) > 1

    def __len__(self) -> int:
        return len(self.entries)


class ReplyQueue:
    """Bounded per-conversation queue with one active worker.

    The first caller owns the worker loop; later callers only append. The
    worker drains bounded batches so one very large burst cannot create an
    unbounded prompt.
    """

    def __init__(self, *, max_messages: int = 10, max_chars: int = 12000) -> None:
        self.max_messages = max(1, int(max_messages))
        self.max_chars = max(1, int(max_chars))
        self._pending: list[PendingReply] = []
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    @property
    def has_pending(self) -> bool:
        return bool(self._pending)

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def enqueue(self, item: PendingReply) -> bool:
        """Append one message and report whether the caller owns the worker."""
        if self._active:
            self._pending.append(item)
            return False
        self._active = True
        self._pending.append(item)
        return True

    def drain(self) -> ReplyBatch | None:
        """Pop one bounded batch, preserving the remaining messages."""
        if not self._pending:
            return None
        entries: list[PendingReply] = []
        used = 0
        while self._pending:
            item = self._pending[0]
            cost = len(item.text) + len(item.event.sender_name) + 32
            if entries and (
                len(entries) >= self.max_messages or used + cost > self.max_chars
            ):
                break
            entries.append(self._pending.pop(0))
            used += cost
        return ReplyBatch(tuple(entries))

    def finish(self) -> bool:
        """Mark the worker idle only when no message arrived during the drain."""
        if self._pending:
            return False
        self._active = False
        return True

    def abort(self) -> None:
        """Drop queued work after cancellation or an unexpected worker failure."""
        self._pending.clear()
        self._active = False
