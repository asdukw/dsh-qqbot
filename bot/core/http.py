"""Fail-closed HTTP helpers shared by cards, video and other features.

Two fetch paths live here:

* ``fetch_bytes`` — explicit administrator/trusted URL import, including data
  URIs, following redirects with a size cap.
* ``fetch_public_content`` — autonomous public-Internet fetch that validates
  every hop, pins a checked IP while preserving TLS SNI, and refuses proxies,
  compression and automatic redirects.

Features add their own limits and error wording on top; this module only knows
about generic transport and URL safety.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

DEFAULT_TIMEOUT = 30.0


class HttpError(RuntimeError):
    """A remote resource was unreachable, unsafe or exceeded its size cap."""


@dataclass(frozen=True)
class RemoteContent:
    data: bytes
    url: str
    content_type: str


def decode_data_uri(source: str, *, max_bytes: int, size_hint: str) -> bytes:
    header, sep, payload = source.partition(",")
    if not sep or ";base64" not in header:
        raise HttpError("unsupported data URI (expected base64)")
    if len(payload) > (max_bytes + 2) // 3 * 4:
        raise HttpError(f"content is larger than {size_hint}")
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HttpError(f"invalid data URI: {exc}") from exc
    if len(data) > max_bytes:
        raise HttpError(f"content is larger than {size_hint}")
    return data


async def fetch_bytes(
    source: str, *, max_bytes: int, size_hint: str, timeout: float = DEFAULT_TIMEOUT,
) -> bytes:
    """Trusted URL/attachment import, including data URIs; redirects allowed."""
    if source.startswith("data:"):
        return decode_data_uri(source, max_bytes=max_bytes, size_hint=size_hint)
    try:
        import httpx
    except ImportError as exc:  # pragma: no cover
        raise HttpError("httpx is not installed") from exc
    try:
        async with asyncio.timeout(timeout), httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=10.0), follow_redirects=True
        ) as client, client.stream("GET", source) as response:
            if response.status_code != 200:
                raise HttpError(f"HTTP {response.status_code} from {source}")
            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise HttpError(f"content is larger than {size_hint}")
                chunks.append(chunk)
            return b"".join(chunks)
    except HttpError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HttpError(f"cannot download {source}: {exc}") from exc


def fetch_bytes_sync(
    source: str, *, max_bytes: int, size_hint: str, timeout: float = DEFAULT_TIMEOUT,
) -> bytes:
    """Blocking variant for command-line use."""
    if source.startswith("data:"):
        return decode_data_uri(source, max_bytes=max_bytes, size_hint=size_hint)
    try:
        import httpx
    except ImportError as exc:  # pragma: no cover
        raise HttpError("httpx is not installed") from exc
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=10.0), follow_redirects=True) as client:
            with client.stream("GET", source) as response:
                if response.status_code != 200:
                    raise HttpError(f"HTTP {response.status_code} from {source}")
                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise HttpError(f"content is larger than {size_hint}")
                    chunks.append(chunk)
                return b"".join(chunks)
    except HttpError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HttpError(f"cannot download {source}: {exc}") from exc


def public_url(source: str) -> str:
    """Validate syntax; DNS validation is repeated for every actual connection."""
    try:
        parts = urlsplit(source)
        if (len(source) > 4096 or parts.scheme != 'https' or not parts.hostname
                or parts.username is not None or parts.password is not None
                or parts.port not in (None, 443) or '\\' in source
                or any(ord(c) <= 32 for c in source)):
            raise ValueError('invalid URL')
        host = parts.hostname.encode('idna').decode('ascii')
        if host.rstrip('.').lower() == 'localhost':
            raise ValueError('local host')
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            public_ip(str(address))
        return source.split('#', 1)[0]
    except (ValueError, UnicodeError) as exc:
        raise HttpError('only public HTTPS URLs on port 443 are allowed') from exc


def public_ip(value: str) -> str:
    address = ipaddress.ip_address(value)
    if (not address.is_global or address.is_multicast or address.is_unspecified
            or getattr(address, 'ipv4_mapped', None) is not None
            or getattr(address, 'sixtofour', None) is not None
            or getattr(address, 'teredo', None) is not None):
        raise HttpError('destination is not a public Internet address')
    return str(address)


async def resolve_public(host: str) -> str:
    results = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM,
    )
    if not results:
        raise HttpError('destination has no addresses')
    # Reject a mixed public/private answer, not merely the first address.
    addresses = [public_ip(str(result[4][0])) for result in results]
    return addresses[0]


async def fetch_public_content(
    source: str,
    *,
    max_bytes: int,
    size_hint: str,
    timeout: float = DEFAULT_TIMEOUT,
    user_agent: str = "qqbot-http/1.0",
) -> RemoteContent:
    """Safe discovery/download path. Connect to the checked IP with original TLS SNI.

    No proxy, cookies, authentication, automatic redirects or HTTP decompression.
    The original URL is retained for attribution, never the pinned IP URL.
    """
    import httpx
    try:
        async with asyncio.timeout(timeout), httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=10), follow_redirects=False,
            trust_env=False,
        ) as client:
            current = source
            seen: set[str] = set()
            for _ in range(6):
                current = public_url(current)
                if current in seen:
                    raise HttpError('redirect loop')
                seen.add(current)
                original = httpx.URL(current)
                ip = await resolve_public(original.host)
                pinned = original.copy_with(host=ip)
                async with client.stream(
                    'GET', pinned,
                    headers={'Host': original.host, 'Accept-Encoding': 'identity',
                             'User-Agent': user_agent},
                    extensions={'sni_hostname': original.host},
                ) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get('location', '')
                        if not location:
                            raise HttpError('redirect has no location')
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise HttpError(f'remote source HTTP {response.status_code}')
                    if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                        raise HttpError('compressed HTTP responses are not accepted')
                    length = response.headers.get('content-length')
                    if length and int(length) > max_bytes:
                        raise HttpError(f'content is larger than {size_hint}')
                    size = 0
                    chunks = []
                    async for chunk in response.aiter_raw():
                        size += len(chunk)
                        if size > max_bytes:
                            raise HttpError(f'content is larger than {size_hint}')
                        chunks.append(chunk)
                    return RemoteContent(b''.join(chunks), current,
                                         response.headers.get('content-type', '').lower())
            raise HttpError('too many redirects')
    except HttpError:
        raise
    except Exception as exc:  # noqa: BLE001 - do not expose signed URLs or proxy secrets
        raise HttpError(f'remote request failed ({type(exc).__name__})') from exc
