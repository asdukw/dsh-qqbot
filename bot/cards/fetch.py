"""Card-specific fetching limits on top of :mod:`core.http`.

Generic URL safety and bounded transport live in ``core/http.py``; this module
keeps the card size caps, the ``CardFetchError`` name callers already use, and
the public-card discovery entry point.
"""

from __future__ import annotations

from core.http import (
    DEFAULT_TIMEOUT,
    HttpError,
    RemoteContent,
    decode_data_uri,
    fetch_bytes,
    fetch_bytes_sync,
    fetch_public_content,
    public_ip,
    public_url,
    resolve_public,
)

MAX_CARD_BYTES = 12 * 1024 * 1024
MAX_PAGE_BYTES = 1024 * 1024
_SIZE_HINT = f"{MAX_CARD_BYTES // 1024 // 1024} MB"

__all__ = [
    "CardFetchError",
    "DEFAULT_TIMEOUT",
    "MAX_CARD_BYTES",
    "MAX_PAGE_BYTES",
    "RemoteCardContent",
    "fetch_card_bytes",
    "fetch_card_bytes_sync",
    "fetch_public_card_content",
    "public_ip",
    "public_url",
    "resolve_public",
]

# ``core.http`` raises HttpError; callers in cards/video have always caught
# CardFetchError, so keep it as the same class rather than translating at every
# boundary.
CardFetchError = HttpError
RemoteCardContent = RemoteContent
# Backwards-compatible alias for callers that reached into the private name.
_public_ip = public_ip
_resolve_public = resolve_public


def _decode_data_uri(source: str) -> bytes:
    return decode_data_uri(source, max_bytes=MAX_CARD_BYTES, size_hint=_SIZE_HINT)


async def fetch_card_bytes(source: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    """Legacy, explicit administrator URL/attachment import (including data URIs)."""
    return await fetch_bytes(
        source, max_bytes=MAX_CARD_BYTES, size_hint=_SIZE_HINT, timeout=timeout,
    )


def fetch_card_bytes_sync(source: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    """Blocking variant for command-line use."""
    return fetch_bytes_sync(
        source, max_bytes=MAX_CARD_BYTES, size_hint=_SIZE_HINT, timeout=timeout,
    )


async def fetch_public_card_content(
    source: str, *, max_bytes: int = MAX_CARD_BYTES, timeout: float = DEFAULT_TIMEOUT,
) -> RemoteContent:
    """Safe card discovery/download path (pinned DNS, no proxy or redirects)."""
    return await fetch_public_content(
        source,
        max_bytes=max_bytes,
        size_hint=_SIZE_HINT,
        timeout=timeout,
        user_agent='qqbot-card-fetch/1.0',
    )
