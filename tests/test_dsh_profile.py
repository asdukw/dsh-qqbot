from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DSHProfileTests(unittest.TestCase):
    def test_exa_mcp_is_wired_without_generic_resource_tools(self) -> None:
        profile = (ROOT / "dsh" / "qqbot.cordis.patch.yml").read_text(encoding="utf-8")

        self.assertIn("id: exa-mcp", profile)
        self.assertIn("name: '@deepseek-ai/dsh-mcp-client'", profile)
        self.assertIn("serverName: exa", profile)
        self.assertIn("transport: streamable-http", profile)
        self.assertIn("url: 'https://mcp.exa.ai/mcp'", profile)
        self.assertIn("- id: mcp-resources\n  disabled: true", profile)
