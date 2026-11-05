# Tasks

## 1. 前置准备

- [x] 1.1 用 `ruff check --fix tests/test_proactive.py` 修 I001 import 排序，`ruff check .` 全绿，独立 commit。验证：`ruff check .` 退出码 0。
- [x] 1.2 盘点 sticker、voice、tasks、feeds、daily 五组方法各自引用的 `self.*` 属性全集（grep + 阅读），写成清单备注在本 change 目录，确认无跨领域共享可变状态或先定归属。验证：清单落盘且每组依赖面明确。

## 2. 拆分 sticker 领域

- [x] 2.1 在 `bot/media/` 新增 sticker handler（独立类，组合注入所需依赖），迁移 `_collect_stickers` / `_tag_sticker` / `_send_sticker` / `_sticker_budget_ok` / `_sticker_hint` 等方法；`Bot` 持有并调用。验证：相关测试通过。
- [x] 2.2 迁移对应测试导入（如有直引 `app.Bot` 私有方法的用例改到新模块）。验证：`python -m unittest discover -s tests -t .` 全绿。

## 3. 拆分 voice 领域

- [x] 3.1 在 `bot/voice/` 新增 voice handler（独立类，注入 config / send 回调等），迁移 `_send_voice` / `_voice_roll` / `_voice_hint` / `_voice_section` 等。验证：`tests/voice/` 全绿。
- [x] 3.2 `Bot` 中 voice 调用点改为委托 handler。验证：三门禁（unittest / `ruff check .` / `pyright`）全绿，独立 commit。

## 4. 拆分 tasks 领域

- [x] 4.1 建 tasks handler（独立类，注入 config / tasks store / 会话依赖），迁移 `create_task` / `_compose_task_message` / `_handle_task_management` / `_handle_task_request` / `_task_hint` / `resume_task` / `_send_scheduled` 等。验证：相关测试全绿。
- [x] 4.2 保持 `start_scheduler` 调度启动顺序逐行不变，仅改调用目标。验证：三门禁全绿，独立 commit。

## 5. 拆分 feeds 领域

- [x] 5.1 建 feeds handler（独立类，注入 config / feeds store / 发送回调），迁移 `add_feed` / `_send_feed` / `start_feeds` 等。验证：`tests/test_feeds.py`、`tests/test_feed_subscriptions.py` 全绿。
- [x] 5.2 `Bot.close()` 中 feeds 关闭路径保持原顺序。验证：三门禁全绿，独立 commit。

## 6. 拆分 daily 领域

- [x] 6.1 建 daily handler（独立类，注入 config / daily store / LLM 回调 / 发送回调），迁移 `_deliver_daily` / `_daily_commentary` / `send_daily_report` / `_send_daily` / `start_daily` 等。验证：`tests/test_daily.py` 全绿。
- [x] 6.2 `Bot` 中 daily 调用点与启动顺序保持不变。验证：三门禁全绿，独立 commit。

## 7. 收尾集成验证

- [x] 7.1 全量门禁：`python -m unittest discover -s tests -t . -v`、`ruff check .`、`pyright` 全部通过；确认 `bot/main.py`、`bot/cli/entry.py` 的 `from app import ...` 未改动。验证：命令输出。
- [x] 7.2 核对 `bot/app.py` 行数显著下降（2730 → 2154，−21%；剩余为 `Bot` 核心回复管线，memory/interaction/video 为 design 已列 Non-Goal，不再拆）且 `Bot` 只剩生命周期 + `handle()` 编排 + 委托调用；grep 确认新模块无 `import app` / `import panel`。验证：grep 输出（无匹配）+ 行数统计。
