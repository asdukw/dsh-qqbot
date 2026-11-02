"""结构护栏：core 不依赖功能包，功能包不依赖入口与管理面板。

`bot/` 是导入根：功能已按 `core/`、`video/`、`story/`、`panel/`、`cards/`、
`memory/`、`voice/`、`interaction/`、`media/` 成包。依赖方向应当是
entrypoints -> cli/app -> panel -> features -> core，反向依赖会让后续拆包
重新长成一张网。
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

BOT = Path(__file__).resolve().parents[1] / "bot"

FEATURE_PACKAGES = frozenset({
    "video", "story", "panel", "cards", "memory", "voice", "interaction", "media",
})
ROOT_FEATURES = frozenset({
    "commands", "daily", "feeds", "tasks", "schedule",
    "proactive", "approvals", "admins",
})
FEATURES = FEATURE_PACKAGES | ROOT_FEATURES
ENTRYPOINTS = frozenset({"app", "main", "cli"})


def _top_level_imports(tree: ast.AST) -> set[str]:
    """模块里所有 import 的顶层名；相对导入只看第一段。"""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module:
                found.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name.split(".")[0])
    return found


def _area(path: Path) -> str:
    """`bot/core/http.py` -> `core`；顶层 `bot/main.py` -> 空串。"""
    parts = path.relative_to(BOT).parts
    return parts[0] if len(parts) > 1 else ""


def _forbidden(path: Path) -> frozenset[str]:
    area = _area(path)
    if area == "core":
        return FEATURES | ENTRYPOINTS | frozenset({"panel"})
    if area == "panel":
        return ENTRYPOINTS
    if area in FEATURE_PACKAGES:
        return ENTRYPOINTS | frozenset({"panel"})
    if area in ENTRYPOINTS:
        # 组合根（main/app/cli）可以依赖任何东西。
        return frozenset()
    if path.stem in FEATURES:
        # 仍留在根目录的功能模块也不允许反向依赖入口或面板。
        return ENTRYPOINTS | frozenset({"panel"})
    return frozenset()


class ImportBoundaryTests(unittest.TestCase):
    def test_current_tree_has_no_boundary_violations(self) -> None:
        problems: list[str] = []
        for path in sorted(BOT.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            bad = _top_level_imports(tree) & _forbidden(path)
            if bad:
                problems.append(f"{path.relative_to(BOT)} -> {sorted(bad)}")
        self.assertEqual(problems, [])

    def test_rules_reject_synthetic_violations(self) -> None:
        self.assertIn("video", _forbidden(BOT / "core" / "http.py"))
        self.assertIn("main", _forbidden(BOT / "core" / "http.py"))
        self.assertIn("panel", _forbidden(BOT / "video" / "service.py"))
        self.assertIn("main", _forbidden(BOT / "commands.py"))
        self.assertEqual(_forbidden(BOT / "main.py"), frozenset())
        self.assertEqual(_forbidden(BOT / "panel" / "server.py"), frozenset({"app", "main", "cli"}))
