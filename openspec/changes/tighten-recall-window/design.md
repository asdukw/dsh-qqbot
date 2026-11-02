# Design

## Context

见 `proposal.md` — Why。当前实现：

- `bot/app.py` 的 `_recall_block()` 只传 `after_id=persona.cutoff`，用当前消息文本调用 `Memory.recall()`，再用 `format_recall()` 拼成 `[相关历史]`。
- `bot/memory/store.py` 的 `_recall_sync()` 只检查 `m.id > after_id`，因此会把当前 DSH session 里已经在模型上下文中的消息再次召回。
- `format_recall()` 接收 `created_at` 但没有使用，也不去重。
- DSH 路径在回复前已经通过 `_session_for()` / `sessions.current()` 确定了活动 session；thin-client 路径通过 `memory.history()` 取最近 `history_turns * 2` 条消息，但 `history()` 的返回只含 `role` / `content`。

`SessionStore.info()` 可以在不触发轮换的情况下读取当前 `started_at`。`messages.created_at` 与 `session_state.started_at` 使用同一时钟。

## Goals / Non-Goals

**Goals:**

- 每轮 `[相关历史]` 只包含模型当前上下文之外的消息。
- DSH 与 thin-client 两条路径使用各自正确的边界，不互相借用错误语义。
- 召回行带本地时间，相同内容只出现一次。
- 缺少边界时安全退回旧行为。

**Non-Goals:**

- 不调整 BM25 排序、相关性阈值或“至少命中 2 个 term”。
- 不改召回条数（3 条）、600 字预算、FTS schema、表结构或配置。
- 不改变 `memory_search` / `chat_search` / `history_read` 等按需工具。
- 不做记忆生命周期、retention 或向量检索。

## Decisions

### 1. 上界用 `before_ts`，与 `after_id` 对称

`Memory.recall()` 增加可选参数 `before_ts: int | None = None`，SQL 在 `before_ts` 有效时追加 `m.created_at < ?`。

理由：DSH 的边界天然是时间（`session_state.started_at`），thin-client 的边界也可以取 history 窗口最旧一条的 `created_at`；不需要改 schema，也不需要把 message id 暴露到两层调用方。

备选：

- 增加 `before_id`：对同一秒内的消息更精确，但 DSH 侧需要额外查询把 `started_at` 转成 message id；收益不足以抵消复杂度。
- 在应用层召回后再按内容过滤：无法可靠判断模型当前上下文，且会多取候选。

### 2. DSH 路径用活动 session 的开始时间

`_reply_dsh()` 在调用 `_recall_block()` 时传入 `before_ts = self.sessions.info(conversation_id).started_at`。`_recall_block()` 增加同名关键字参数，默认 `None`。

理由：`_session_for()` 已经保证当前 generation 已确定；`info()` 只读，不会像 `current()` 那样再次触发轮换。当前 session 的消息都是 `created_at >= started_at`，因此被排除。

边界秒的歧义：上一条 session 最后一条消息如果与 `started_at` 同一秒，会被排除；当前 session 第一条消息如果同一秒，也会被排除。两者都至多影响一秒的消息，可接受。

### 3. thin-client 路径用 history 窗口的最旧时间

`Memory` 新增 `history_window(conversation_id, limit, *, after_id=0) -> tuple[list[dict[str, str]], int]`：内部复用现有 `_history_sync()` 查询，额外返回窗口内最旧一条的 `created_at`（空窗口返回 0）。现有 `history()` 改为从 `history_window()` 取列表，对外行为不变。

`_reply_llm()` 改为调用 `history_window()`，把返回的边界传给 `_recall_block()`。

理由：thin-client 不使用 DSH session 的轮换节奏，`session_state.started_at` 可能停留在很久以前；若直接用它作上界，召回会长期为空。用实际送进 `history` 的窗口作界，才能精确排除模型已经看到的内容。

已知近似：`build_messages()` 内部会按 `max_history_chars` 再裁剪 history；本设计以“已获取的窗口”为界，因此窗口内被裁剪掉的消息也不会被召回。这是偏保守的选择——宁可少召回，也不重复注入。

### 4. 日期与去重在 `format_recall()` 内完成

- 使用 `datetime.fromtimestamp(created_at, TZ)`，`TZ = ZoneInfo("Asia/Shanghai")`，格式 `%m-%d %H:%M`。
- `created_at <= 0` 时不加时间前缀。
- 用 `" ".join(content.split())` 归一化后去重；命中重复时保留先出现的一条。

理由：这是纯展示层变化，不改变查询和排序；`store.py` 已有 `time`，只需补 `datetime` / `zoneinfo`。日期前缀每行约 12 字符，对 600 字预算影响可忽略。

### 5. 边界不可用时退回旧行为

`before_ts` 为 `None` 或 `0` 时不追加 SQL 条件。理由：宁可保持旧行为，也不要在布局/测试环境缺少 session 行时静默关闭召回。

## Risks / Trade-offs

- **同一秒边界误伤** → 至多丢失一秒内的消息；若以后需要精确，可改用 `before_id`。
- **thin-client 裁剪后消息不召回** → 保守策略，优先避免重复；后续若需要，可把裁剪边界也带出来。
- **每次 DSH 回复多一次 `sessions.info()` 查询** → 单行主键查询，成本可忽略；也可以后续让 `_session_for()` 直接返回 state 以减少一次查询。
- **日期前缀增加 prompt token** → 每条最多约 12 字符，最多 3 条，远小于 600 字预算。
- **测试环境没有 session 行** → `info()` 返回 `None`，`before_ts=None`，行为与现在一致。

## Migration Plan

无需数据迁移或配置变更。部署按常规代码更新；回滚直接回退该 commit。上线后观察 `[相关历史]` 是否仍出现与最近对话完全重复的内容，以及 thin-client 是否因边界为 0 而保持旧行为。
