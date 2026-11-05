# 任务 1.2 依赖盘点（design.md 决策 1 的落地清单）

每组方法引用的 `self.*` 属性全集（grep 统计 + 阅读确认），以及归属决定。

## sticker（→ bot/media/sticker_handler.py）

方法：`_sticker_budget_ok` / `_collect_stickers` / `_tag_sticker` / `_sticker_hint` / `_send_sticker`

| 依赖 | 归属 |
|---|---|
| `config`（stickers 配置） | 注入 |
| `stickers`（StickerStore，可 None） | 注入 |
| `client`（LLM，用于 `_tag_sticker` vision 调用） | 注入 |
| `onebot`（发送图片） | 注入 |
| `_sticker_budget` / `_sticker_sends` / `_sticker_last`（限流状态，仅 sticker 方法使用） | 移入 handler |
| `_remember_own_message`（跨领域） | 回调注入（Bot 传入） |
| `_spawn` / `_tasks`（`_collect_stickers` 由 handle 里 spawn） | 保持在 Bot 调用点 |

调用点：`app.py` 内 handle → `_spawn(self._collect_stickers(event))`；`_turn_prompt`/`_prompt_with_context` → `_sticker_hint()`；`_send_reply` → `_send_sticker`；`commands.py` 的 `/sticker` 走的是自己的实现，不经 Bot 私有方法。测试：`tests/media/test_stickers.py` 只测 marker 解析（模块级函数），不触 Bot 方法。

## voice（→ bot/voice/handler.py）

方法：`_voice_section` / `_send_voice` / `_voice_roll` / `_voice_hint`

| 依赖 | 归属 |
|---|---|
| `config`（voice 配置） | 注入 |
| `onebot`（发送语音） | 注入 |
| `_voice_last`（限流状态，仅 voice 方法使用） | 移入 handler |
| `_remember_own_message`（跨领域） | 回调注入 |

调用点：`_send_reply`（`extract_voice_marker` / `_send_voice` / `_voice_roll`）、`_turn_prompt` → `_voice_hint()`。测试：`tests/voice/test_voice.py` 的 `VoiceProbabilityTests` / `SendVoiceTests` 用 `object.__new__(Bot)` 直接打 `bot._voice_roll` / `bot._send_voice` / `bot._voice_last`，并 `patch("app.random.random")` → 测试需改为针对 handler 类，patch 目标改为新模块路径。

## tasks（→ bot/tasks_handler.py 根级新模块）

方法：`_handle_task_management` / `_handle_task_request` / `_task_hint` / `_compose_task_message` / `create_task` / `resume_task` / `_send_scheduled` / `_send_scheduled_locked` / `start_scheduler`

**注意**：根级已有 `bot/tasks.py`（TaskStore/TaskScheduler/TaskScheduler 数据层），同名冲突 → handler 落根级 `tasks_handler.py`，不建包。

| 依赖 | 归属 |
|---|---|
| `config`（tasks 配置） | 注入 |
| `tasks`（TaskStore，可 None） | 注入 |
| `client`（LLM，`parse_task` / `_compose_task_message`） | 注入 |
| `dsh`（可 None，generate 模式） | 注入 |
| `_persona` / `_prepare_persona`（PersonaRuntime 基类方法） | 回调/对象注入（Bot 即 PersonaRuntime，传入 callable 或 runtime 引用） |
| `is_admin` | 回调注入 |
| `_send_to_chat`（跨领域） | 回调注入 |
| `_locks` / `_global`（并发原语，`_send_scheduled` / `_deliver_daily` 共用） | 注入 callable（`acquire_slot(conversation_id)` async context manager，Bot 提供） |
| `_scheduler`（TaskScheduler 实例，close 时 stop） | handler 持有，Bot.close 经 handler 停 |

调用点：`_send_reply` → `_handle_task_request` / `_handle_task_management`；`_turn_prompt` → `_task_hint()`；`start_scheduler`（build_bot 后调用）；`commands.py` → `bot.create_task` / `bot.resume_task` / `bot._send_scheduled`；测试 `tests/test_tasks.py` 打 `bot.create_task` / `bot._handle_task_request` / `bot.is_admin`。

## feeds（→ bot/feeds_handler.py 根级新模块）

方法：`start_feeds` / `_send_feed` / `add_feed`

**注意**：根级已有 `bot/feeds.py` → 同上，handler 落根级 `feeds_handler.py`。

| 依赖 | 归属 |
|---|---|
| `config`（feeds 配置） | 注入 |
| `feeds`（FeedStore，可 None） | 注入 |
| `_send_to_chat` | 回调注入 |
| `_feed_poller`（FeedPoller 实例，close 时 stop） | handler 持有 |

调用点：`close()` → `_feed_poller.stop()`；`commands.py` → `bot.add_feed`。

## daily（→ bot/daily_handler.py 根级新模块）

方法：`start_daily` / `_send_daily` / `_deliver_daily` / `_daily_commentary` / `send_daily_report`

**注意**：根级已有 `bot/daily.py`（DailyReporter/DailyStore）→ handler 落根级 `daily_handler.py`。

| 依赖 | 归属 |
|---|---|
| `config`（daily/bot 配置） | 注入 |
| `daily_store`（DailyStore） | 注入（handler 内部构造 DailyReporter） |
| `client`（LLM，commentary） | 注入 |
| `_persona` | 回调注入 |
| `_send_to_chat` | 回调注入 |
| `_locks` / `_global` | 同 tasks：`acquire_slot` 注入 |
| `_daily`（DailyReporter 实例，close 时 stop） | handler 持有 |

调用点：`close()` → `_daily.stop()`；`start_daily`；`commands.py` → `bot.send_daily_report`（getattr 探测）。

## 共性结论

- 五组之间无可变状态共享；唯一跨领域交集是 `_remember_own_message`、`_send_to_chat`、`_locks`/`_global`、`_persona`，全部走回调/窄接口注入，符合 design 决策 3。
- `split_text` 被 `_send_daily` 使用 → 移到 daily_handler 或从 app 导入；决定：`split_text` 留在 `app.py`，daily_handler 从 `app` **不导入**（依赖方向禁止）→ 将 `split_text` 移至 `bot/core/text.py`（core 已有 `text.py`），app 与 daily_handler 都从 core 导入。
- 三个 `*_handler.py` 根级模块依赖 `daily.py` / `feeds.py` / `tasks.py` 数据层，方向合规（同层引用，无环：数据层不 import handler）。
