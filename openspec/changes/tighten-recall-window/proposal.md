# Proposal

## Why

每轮回复前注入的 `[相关历史]` 只有下界（`persona.cutoff`），没有上界。当前 DSH session 里的消息本来就在模型上下文中，只要命中关键词仍会被再次召回，造成重复 token，也可能让模型把同一段对话当成两件事。召回行还丢掉了 `created_at`，模型无法判断“相关历史”是昨天还是三个月前；同一条消息在多个 session 中重复出现时也会重复注入。

## What Changes

- 为每轮召回增加上下文上界：
  - DSH 路径只召回当前 session 开始之前的消息。
  - thin-client 路径只召回实际传入 `history` 窗口之前的消息，避免 fallback 模式下 session 长期不轮换导致召回为空。
  - 无法确定边界时退回当前行为，不因缺少边界而静默关闭召回。
- `format_recall` 为每条召回结果带上 `MM-DD HH:MM` 日期；`created_at <= 0` 时不显示。
- 召回结果按归一化内容去重，同一段文本只出现一次。
- 不改召回条数（3 条）、600 字预算、BM25 排序和阈值；这些留给后续的检索质量改动。
- 同步 `docs/architecture.md` 中关于 FTS 召回的一段说明。

## Capabilities

### New Capabilities

- `memory-recall`: 每轮对话前从同会话历史中选择并格式化“相关历史”，要求结果与模型当前上下文不重复、带时间信息且不重复注入。

### Modified Capabilities

无。仓库当前没有已建立的 OpenSpec spec。

## Impact

- 代码：`bot/memory/store.py`（召回窗口与格式化）、`bot/app.py`（两个回复路径传入边界）。
- 测试：`tests/memory/test_memory_recall.py` 增加边界、日期、去重与回归用例。
- 文档：`docs/architecture.md` 的 FTS 召回说明。
- 无新依赖、无配置项、无数据库 schema 变更；变化只影响注入 prompt 的 `[相关历史]` 内容。
- thin-client 路径的边界基于已获取的 history 窗口；窗口内被 `max_history_chars` 裁掉的消息也不会被召回，属于偏保守的近似。
