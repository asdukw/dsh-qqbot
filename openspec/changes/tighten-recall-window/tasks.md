# Tasks

## 1. 存储层窗口与格式化

- [x] 1.1 在 `Memory.recall()` 增加 `before_ts` 可选参数，并在 SQL 中追加 `m.created_at < ?`；新增测试覆盖“上界内召回、上界外排除、`before_ts=None` 保持旧行为”，运行 `python -m unittest tests.memory.test_memory_recall -v` 通过
- [x] 1.2 新增 `Memory.history_window()` 返回 `(items, oldest_created_at)`，让 `history()` 复用它且返回结构不变；新增测试验证两者消息一致、空窗口边界为 0，运行同一测试模块通过
- [x] 1.3 更新 `format_recall()`：按 Asia/Shanghai 输出 `MM-DD HH:MM`，`created_at <= 0` 时省略时间，并按空白归一化内容去重；新增测试覆盖日期、缺时间、重复内容，运行同一测试模块通过

## 2. 回复路径接线与文档

- [x] 2.1 让 `_recall_block()` 接收并传递 `before_ts`；在 `_reply_dsh()` 中传入 `self.sessions.info(conversation_id).started_at`；新增聚焦测试验证当前 session 的消息不会出现在 `[相关历史]`，运行对应测试模块通过
- [x] 2.2 让 `_reply_llm()` 改用 `memory.history_window()`，把最旧消息时间传给 `_recall_block()`；新增测试验证 history 窗口内消息不会被重复召回，运行对应测试模块通过
- [x] 2.3 更新 `docs/architecture.md` 的 FTS 召回说明，写明只召回当前上下文之前、带日期、去重；重读该段确认表述与行为一致

## 3. 集成检查

- [x] 3.1 运行 `python -m unittest discover -s tests -t . -v`、`ruff check .`、`pyright`，三项全部通过

## Workflow follow-up

- 代码审查通过后，再按项目流程归档该 change。
