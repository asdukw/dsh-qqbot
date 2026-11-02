# Proposal

## Why

`bot/` 已经长到 59 个模块、约 20.7k 行，但仍然是单层平铺：`main.py` 3,498 行（占 `bot/` 的 17%），`admin_ui.py` 1,832 行，功能边界只存在于文件名前缀里。找代码、review 和限制依赖方向都越来越靠记忆；测试同样是 55 个平铺文件、按模块名镜像，模块一挪就脱节。外围的 `scripts/`、`deploy/`、`docs/` 也各自长出了重复的检查脚本和文档。

当前 `unittest`（747 个）、`ruff`、`pyright` 全绿，且依赖图确认 `main.py` 是纯组合根（没有任何模块 import main），28 个模块没有任何仓内依赖。这是做结构迁移成本最低的时点。

## What Changes

- **`bot/` 改成“导入根 + 顶层功能包”**：新增 `core/`、`video/`、`story/`、`panel/`、`cards/`、`memory/`、`voice/`、`interaction/`、`media/`；单文件功能（`daily`、`feeds`、`tasks`、`schedule`、`proactive`、`approvals`、`admins`、`commands`）留在根目录。
- **拆 `main.py`**：`config.py`（配置/环境）、`app.py`（`Bot` 与生命周期）、`cli/`（参数与子命令）；`main.py` 变成只做参数解析和分发的 shim。
- **拆 `admin_ui.py`**：实现移入 `panel/`，`admin_ui.py` 保留为入口 shim。
- **保持入口路径不变**：`main.py`、`admin_ui.py` 以及 `alert.py`、`backup.py` 的文件位置和 systemd / 容器调用方式都不变。**BREAKING** 仅影响直接 `import` 内部模块的脚本（如 `deploy/napcat/diagnostics/`）——它们需要改用新路径。
- **确定包边界**：把 `card_fetch.py` 中通用的“URL 安全检查 + 有界下载”抽到 `core/http.py`，卡片相关包装留在 `cards/fetch.py`；`memory.py`、`memory_archive.py` 改为 `memory/store.py`、`memory/archive.py`。
- **测试镜像包结构**：`tests/` 下新增与包同名目录并补 `__init__.py`，入口级测试留在 `tests/` 根。
- **外围整理**：README 的长功能章节移入 `docs/features/` 并建立索引；在 AGENTS.md 写清 `scripts/`（本地运行时探针）与 `deploy/napcat/diagnostics/`（服务器排障）的边界；`openspec/` 纳入版本库；CI 改为 `compileall`；部署脚本清理嵌套 `__pycache__`。
- **无行为变更**：这是一次纯结构重构，聊天、记忆、管理面板、视频解析的运行时行为保持不变。

## Capabilities

### New Capabilities

无。本次是纯重构，不引入或修改任何 spec 级行为；按 OpenSpec 规则用 `skip_specs: true` 显式跳过 specs。

### Modified Capabilities

无。

## Impact

- **代码**：`bot/` 下全部 59 个模块；`tests/` 下 55 个测试文件；`deploy/napcat/diagnostics/*.py` 的导入路径。
- **配置/门禁**：`pyproject.toml`（`extraPaths`、pyright include）、`tests/` 的 `sys.path` 约定、`deploy/install-bot.sh`、`.github/workflows/ci.yml`。
- **部署**：systemd 单元、容器入口、`deploy/test-container.sh` 中的入口路径不变，无需迁移。
- **文档**：`README.md` 目录结构/架构章节、`AGENTS.md` 目录约定、`docs/architecture.md` 中的模块引用。
- **数据/外部服务**：无变化；不涉及数据库 schema、模型、NapCat 或 DSH profile。
