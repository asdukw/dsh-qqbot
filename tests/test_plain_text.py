from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bot"))

from content_policy import require_safe  # noqa: E402
from core.text import qq_plain_text  # noqa: E402


class QQPlainTextTests(unittest.TestCase):
    def test_common_markdown_is_rendered_as_readable_text(self) -> None:
        source = (
            "## 今日安排\n"
            "**先**做作业，再 *散步*。\n"
            "- 买牛奶\n"
            "- 喂猫\n"
            "> 别忘了带钥匙\n"
            "---\n"
            "`print(\"hi\")` 就好了。"
        )
        self.assertEqual(
            qq_plain_text(source),
            "今日安排\n"
            "先做作业，再 散步。\n"
            "• 买牛奶\n"
            "• 喂猫\n"
            "别忘了带钥匙\n"
            "print(\"hi\") 就好了。",
        )

    def test_code_blocks_lose_fences_but_keep_their_contents(self) -> None:
        source = "```python\n# 注释\n**不是粗体**\n```\n然后继续"
        self.assertEqual(
            qq_plain_text(source),
            "# 注释\n**不是粗体**\n然后继续",
        )
        self.assertEqual(qq_plain_text("```python\nprint(1)"), "print(1)")

    def test_links_keep_labels_and_full_urls(self) -> None:
        source = "看[文档](https://example.com/doc)，图是![封面](https://example.com/a.png)"
        self.assertEqual(
            qq_plain_text(source),
            "看文档（https://example.com/doc），图是封面（https://example.com/a.png）",
        )

    def test_urls_are_not_treated_as_emphasis(self) -> None:
        source = "见 https://example.com/_draft_ 和 https://example.com/a_b"
        self.assertEqual(qq_plain_text(source), source)

    def test_tables_become_aligned_rows(self) -> None:
        source = "| 姓名 | 成绩 |\n| --- | --- |\n| 小明 | 95 |"
        self.assertEqual(qq_plain_text(source), "姓名  成绩\n小明  95")

    def test_plain_text_and_math_are_untouched(self) -> None:
        source = (
            "晚安呀\n"
            "2 * 3 * 4 = 24\n"
            "2*3*4 = 24\n"
            "变量名 snake_case 和 __init__ 不变"
        )
        self.assertEqual(qq_plain_text(source), source)

    def test_conversion_is_idempotent(self) -> None:
        source = "## 标题\n- **重点**\n见[链接](https://example.com)"
        once = qq_plain_text(source)
        self.assertEqual(qq_plain_text(once), once)

    def test_formatting_cannot_bypass_content_policy(self) -> None:
        with self.assertRaises(ValueError):
            require_safe(qq_plain_text("性**交**"))


if __name__ == "__main__":
    unittest.main()
