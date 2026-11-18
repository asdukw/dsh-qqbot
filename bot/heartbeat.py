"""Push qqbot readiness to an external heartbeat monitor.

The script is intentionally dependency-free and runs from a systemd timer.
It reads the existing admin `/readyz` endpoint, then pushes `status=up` or
`status=down` to a monitor such as Uptime Kuma. If the host or both services
are down, no push arrives and the external monitor raises the alarm.
"""

from __future__ import annotations

import argparse
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

DEFAULT_READYZ = "http://127.0.0.1:8080/readyz"
MAX_BODY = 4096


def merge_status(url: str, status: str, message: str) -> str:
    """Add or replace monitor query fields without dropping the push token."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["status"] = status
    query["msg"] = (message or status)[:200]
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
    )


def _state(body: bytes) -> str:
    try:
        payload = json.loads(body.decode("utf-8", "replace"))
    except (UnicodeError, json.JSONDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("state") or payload.get("status") or "")[:80]


def check_readyz(url: str, timeout: float) -> tuple[bool, str]:
    """Return readiness and a short state label without exposing credentials."""
    try:
        with urlopen(url, timeout=timeout) as response:
            body = response.read(MAX_BODY)
            return True, _state(body) or "ready"
    except HTTPError as exc:
        try:
            body = exc.read(MAX_BODY)
        except OSError:
            body = b""
        return False, _state(body) or f"http_{exc.code}"
    except (URLError, TimeoutError, OSError, ValueError):
        return False, "unreachable"


def push(url: str, status: str, message: str, timeout: float) -> None:
    target = merge_status(url, status, message)
    request = Request(target, headers={"User-Agent": "qqbot-heartbeat/1"})
    with urlopen(request, timeout=timeout) as response:
        response.read(1024)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="push qqbot readiness heartbeat")
    parser.add_argument(
        "--url",
        default=os.environ.get("QQBOT_HEARTBEAT_URL", "").strip(),
        help="monitor push URL (default: QQBOT_HEARTBEAT_URL)",
    )
    parser.add_argument(
        "--readyz",
        default=os.environ.get("QQBOT_READYZ_URL", DEFAULT_READYZ).strip()
        or DEFAULT_READYZ,
    )
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)

    if not args.url:
        # Not configured is a successful no-op so the timer stays enabled.
        return 0
    timeout = max(0.5, min(30.0, float(args.timeout)))
    ready, state = check_readyz(args.readyz, timeout)
    try:
        push(args.url, "up" if ready else "down", state, timeout)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        # Never print the URL: it contains the monitor's push token.
        print(f"heartbeat push failed: {type(exc).__name__}")
        return 1
    print(f"heartbeat status={'up' if ready else 'down'} state={state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
