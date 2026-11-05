# Proposal: split-bot-handlers

## Why

`bot/app.py` 已达 2730 行，`Bot` 类同时承担 stickers、voice、daily、feeds、tasks、memory、interaction 等领域的消息处理与调度逻辑（60+ 方法），成为上帝对象。上一轮已将 story / panel / cards / memory / voice / interaction / media / video 拆成功能包（commit ba93670 系列），但 `Bot` 本身的各领域 handler 未拆，`app.py` 随功能增长继续膨胀，改动与审查成本高。

## What Changes

- 将 `Bot` 中按领域可独立的 handler 逻辑拆出 `app.py`，保持 `Bot` 只做生命周期编排与 `handle()` 消息分发入口。
- 拆分候选领域（按内聚度分组）：sticker（`_collect_stickers` / `_tag_sticker` / `_send_sticker` 等）、voice（`_send_voice` / `_voice_roll` / `_voice_hint` 等）、daily（`_deliver_daily` / `_daily_commentary` / `send_daily_report` 等）、feeds（`add_feed` / `_send_feed` / `start_feeds` 等）、tasks（`create_task` / `_compose_task_message` / `_handle_task_management` 等）。
- 每个 handler 拆为独立类（组合注入，不用 mixin），持有自身所需依赖（config / dsh / sessions 等最小集合）。
- 拆出模块不 import `app` / `panel` / `main`，遵守现有 features → core 依赖方向。
- 对外行为零变更：消息分发顺序、deferred 回复路径、调度器启动顺序均不变。
- 顺手修复 `tests/test_proactive.py:9` 的 ruff I001（import 排序，`ruff check --fix` 可解）。

## Capabilities

### New Capabilities

（无 —— 纯重构，不新增可观测能力）

### Modified Capabilities

（无 —— 外部行为不变，不涉及 spec 级需求变更）

## Impact

- 受影响代码：`bot/app.py`（大幅缩减）、新增 `bot/` 下各领域模块；`tests/` 对应导入路径调整。
- 不涉及 API、配置 schema、依赖、数据结构的变更。
- 门禁不变：`unittest discover -s tests -t .`、`ruff check .`、`pyright` 全绿。
- 分领域逐个 commit，每步验证后推进，避免一锤子大 diff。

由于本次为纯重构、无 spec 级行为变更，`.openspec.yaml` 设 `skip_specs: true` 以通过 `openspec validate`。
