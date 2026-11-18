from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

import heartbeat  # noqa: E402


class HeartbeatTests(unittest.TestCase):
    def test_merge_status_preserves_token_and_overrides_fields(self) -> None:
        url = "https://monitor.example/api/push/token?foo=1&status=old"
        merged = heartbeat.merge_status(url, "down", "login required")
        self.assertIn("foo=1", merged)
        self.assertIn("status=down", merged)
        self.assertIn("msg=login+required", merged)
        self.assertNotIn("status=old", merged)

    def test_readyz_http_error_maps_to_down_state(self) -> None:
        error = HTTPError(
            "http://127.0.0.1:8080/readyz",
            503,
            "Service Unavailable",
            {},
            io.BytesIO(b'{"ready": false, "state": "login_required"}'),
        )
        with patch("heartbeat.urlopen", side_effect=error):
            ready, state = heartbeat.check_readyz("http://127.0.0.1:8080/readyz", 1)
        self.assertFalse(ready)
        self.assertEqual(state, "login_required")

    def test_main_pushes_down_without_leaking_push_url(self) -> None:
        with (
            patch("heartbeat.check_readyz", return_value=(False, "login_required")),
            patch("heartbeat.push") as push,
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            result = heartbeat.main(
                ["--url", "https://monitor.example/api/push/secret-token"]
            )
        self.assertEqual(result, 0)
        push.assert_called_once_with(
            "https://monitor.example/api/push/secret-token",
            "down",
            "login_required",
            10.0,
        )
        self.assertNotIn("secret-token", output.getvalue())

    def test_main_without_url_is_a_noop(self) -> None:
        with (
            patch("heartbeat.check_readyz") as check,
            patch("heartbeat.push") as push,
        ):
            self.assertEqual(heartbeat.main([]), 0)
        check.assert_not_called()
        push.assert_not_called()


if __name__ == "__main__":
    unittest.main()
