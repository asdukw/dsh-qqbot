# Design

## Context

`bot/app.py` 中 `Bot(PersonaRuntime)` 约 2730 行，除生命周期与 `handle()` 分发外，还内联了 sticker、voice、daily、feeds、tasks 等领域的处理方法。这些方法共享 `self` 上的依赖：`config`、`dsh`、`sessions`、`stickers`、`tasks`、`feeds`、`daily_store`、`approvals`、`memory` 等。现有约束（AGENTS.md）：功能包不 import `panel` / `app` / `main`，依赖方向 features → core。外部入口 `bot/main.py` 与 `bot/cli/entry.py` 从 `app` 导入 `Bot` / `build_bot` / `run_ws`，必须保持不变。部分测试直接访问 `app.Bot._recall_block` 等私有方法。

## Goals / Non-Goals

**Goals:**
- `Bot` 回归"生命周期 + 消息分发编排"，各领域 handler 拆为独立类。
- 每步拆分后三门禁（unittest / ruff / pyright）全绿，分多个 commit。

**Non-Goals:**
- 不改变任何对外行为（分发顺序、deferred 回复、调度时序）。
- 不拆 `panel/server.py`、`models.py`（另行 change）。
- 不动 memory / interaction / story 等已成包领域在 `Bot` 上的残留调用点（只拆上文列出的五个候选领域；memory 的 `_memory_loop` 等若拆出顺滑可顺带，否则留给后续）。

## Decisions

1. **独立类 + 组合注入，不用 mixin**。每个 handler 类在构造时显式接收所需依赖（如 `StickerHandler(config, sessions, stickers_store, send_text)`），`Bot.__init__` 创建并持有。理由：依赖面显式、可单测；mixin 只是搬家，`self` 隐式耦合不减。
   - 备选：mixin 继承——改动最小但上帝对象本质不变，放弃。
2. **拆出模块落在 `bot/` 根或对应既有功能包**。sticker 相关并入 `bot/media/`（stickers.py 已在此包，handler 为其编排层）、voice 并入 `bot/voice/`、daily/feeds/tasks 成包（`bot/daily/` 等与根级单文件模块同名会冲突，故 handler 模块命名为 `bot/daily/handler.py` 形式；根级 `daily.py` 等数据层模块若被吞并则一并迁移）。拆出模块禁止 import `app`。
   - 备选：全部新建顶层 `*_handler.py`——根目录单文件继续膨胀，与"成包的功能放顶层目录"的目录约定相悖，放弃。
3. **handler 间回调用最小 `Protocol`**。handler 需要回发消息时（如 `_send_daily`），注入 `send_text` 等具体可调用对象或窄 `Protocol`，不传整个 `Bot`，以满足 pyright standard 且不产生对 `app` 的依赖。
4. **测试同步镜像移动**：`tests/` 中直接调用 `Bot` 私有方法的用例（如 `tests/memory/test_turn_recall.py` 的 `app.Bot._recall_block`）随方法迁移改为导入新模块；不改测试语义。

## Risks / Trade-offs

- [方法间隐式共享状态比表面看到的更多] → 拆每个领域前先 grep 该组方法引用的 `self.*` 属性全集，发现跨领域共享可变状态时先把该状态归属定清楚再动手；拆完跑全量测试。
- [一次拆五个领域 diff 过大难审] → 每领域一个 commit，顺序 sticker → voice → tasks → feeds → daily（由小到大），每个 commit 三门禁全绿再进下一个。
- [调度器启动顺序变化引发行为漂移] → `start_scheduler` / `start_memory` / `start_daily` / `start_feeds` 的调用顺序与现文件保持逐行一致，拆分只移动方法体。

## Migration Plan

纯重构，随下一次常规部署生效即可；无数据迁移。回滚即 revert 对应 commit，各领域 commit 独立可回滚。

## Open Questions

（无）
