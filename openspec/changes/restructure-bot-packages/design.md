# Design

## Context

见 [proposal.md](proposal.md) 的动机。影响方案的关键现状：

- `bot/` 是 **导入根**，不是包：没有 `bot/__init__.py`，`pyproject.toml` 用 `extraPaths = ["bot"]`，测试用 `sys.path.insert(0, .../bot)`，生产用 `WorkingDirectory=/opt/qqbot/bot` + `python /opt/qqbot/bot/main.py`。
- `main.py` import 38 个模块，但**没有任何模块 import main**；28 个模块没有任何仓内依赖。
- 功能簇已经存在：`video_*` 12 文件 / 1,949 行（外部只依赖 `card_fetch`、`onebot`），`story_*` 4 / 1,503，`admin_*` 5 / 2,611，`cards` + `card_*` 2 / 1,469，`memory` 2 / 1,028。
- 测试与 `main` 耦合：13 个测试文件、26 处 `from main import` 或 `patch("main.X")`。
- 部署写死入口：`main.py`、`admin_ui.py`、`alert.py`、`backup.py`；容器和 `deploy/test-container.sh` 从仓库根执行 `python bot/main.py`。

## Goals / Non-Goals

**Goals:**

- 让 `bot/` 在目录层面表达功能边界，同时保持所有外部入口路径不变。
- 把 `main.py` 从 3,498 行降到入口 shim 级别，`admin_ui.py` 同理。
- 建立并可用工具检查的依赖方向，避免以后重新长成一张网。
- 测试目录与包结构对齐，迁移后仍用同一条 `unittest discover` 命令。
- 每一步都能独立提交、独立回滚，且每一步都通过三道门禁。

**Non-Goals:**

- 不改任何运行时行为、数据库 schema、配置项、模型调用或 DSH profile。
- 不引入 `src/` 布局、不改 `[tool.uv] package = false`、不把项目做成可安装包。
- 不改 systemd / 容器 / 部署入口路径。
- 不重写 `Bot` 的内部逻辑；只移动边界和职责。
- 不在本次迁移里拆分 `Bot` 的方法级实现或引入依赖注入框架。

## Decisions

### 1. `bot/` 继续作为导入根，不建顶层 `bot` 包

保持 `sys.path` 约定：子包使用 `__init__.py`，模块间导入写成 `from core.llm import ...` / `from video.service import ...`。

- **为什么**：`WorkingDirectory=/opt/qqbot/bot`、`python bot/main.py`、测试的 `sys.path.insert` 和 pyright 的 `extraPaths` 都依赖它。改成 `python -m bot` 需要同时改 systemd、容器入口、CI、部署脚本和所有测试，收益只是“看起来更像标准包”。
- **备选**：在仓库根建 `bot` 包并用 `python -m bot`。改动面大、没有行为收益，放弃。

### 2. 入口 shim 是硬约束

`main.py`、`admin_ui.py` 保留在原位置，内部只做 `from app import main` / `from panel.server import main` 并转发。`alert.py`、`backup.py` 本身就是小入口，不移动。

- **为什么**：systemd 单元、容器入口、`deploy/test-container.sh`、`docs/ops.md` 都写死了这些路径。shim 让部署侧零改动，迁移可以分多次上线。
- **备选**：同步更新所有部署路径。会把一次结构重构变成部署变更，增加回滚面，放弃。

### 3. 依赖方向单向：`entrypoints -> cli/app -> panel -> features -> core`

- `core/` 永不 import 功能包；功能包不 import `panel`、`app`、`main`；`panel/` 可以 import 功能包。
- 现状里 `video_http` / `video_media` / `video_platforms` 依赖 `card_fetch`，属于 features 之间的横向依赖。通过把通用部分下沉到 `core/http.py` 消除：`cards/fetch.py` 和视频模块都依赖 `core/http.py`。
- **验证方式**：迁移后用一次性脚本或 code review 检查 `core/**` 没有 `from (video|story|panel|cards|memory|voice|interaction|media)`。

### 4. 成包门槛：≥3 个文件或 ≥500 行

满足才建包；否则留根目录。据此：

- 成包：`core`、`video`、`story`、`panel`、`cards`、`memory`、`voice`、`interaction`、`media`。
- 留根：`commands.py`、`daily.py`、`feeds.py`、`tasks.py`、`schedule.py`、`proactive.py`、`approvals.py`、`admins.py`、`alert.py`、`backup.py`。

`commands.py` 虽然 917 行，但它是命令分发器，依赖多个功能包；放进任何功能包都会造成反向依赖，留根最清晰。

### 5. `main.py` 分两步拆，先保 re-export

- **第一步**：把 `AppConfig` / `load_config` / 环境加载 / `make_llm_client` / `model_api_key` / `build_dsh_system_prompt` / `_shrink_image` 等纯函数移到 `config.py`，`main.py` 继续 re-export 保持测试导入可用。
- **第二步**：把 `Bot` 与消息处理移到 `app.py`，CLI 移入 `cli/`，`main.py` 只留 `argparse` 和分发。此时逐个把测试里的 `patch("main.X")` 改成新模块的 patch 目标。
- **为什么分两步**：26 处测试引用集中在第二步；第一步可以零测试改动地落地，先把配置边界切干净。
- **备选**：一次拆完并在 `main` 里保留所有兼容 re-export。问题是 `patch("main.X")` 只改 `main` 命名空间的绑定，`app.py` 里的实现不会受影响，测试会“看起来通过但打错桩”。所以兼容 re-export 只用于 `from main import` 形式，`patch` 必须逐个迁移。

### 6. `card_fetch` 拆分：`core/http.py` + `cards/fetch.py`

`card_fetch` 同时包含通用下载安全策略（DNS 固定、重定向、大小上限）和卡片专用常量/错误类型。通用部分进 `core/http.py`，卡片包装留在 `cards/fetch.py`，视频模块改依赖 `core/http.py`。

- **为什么**：直接整体挪进 `core` 会让 `core` 携带卡片语义；整体留在 `cards/` 则让 `video` 横向依赖 `cards`。

### 7. `memory` 包内重命名

`memory.py` -> `memory/store.py`，`memory_archive.py` -> `memory/archive.py`，`memory/__init__.py` 只做显式 re-export（不写业务逻辑）。

- **为什么**：`memory/memory.py` 和 `memory/memory_archive.py` 命名冗余；包内用短名更清楚。重命名的 import 改动集中在测试和 `main`/`app`，可控。

### 8. 测试镜像包结构

`tests/` 下建立与 `bot/` 同名的目录，子目录加 `__init__.py`（`unittest discover` 只递归包目录），入口级测试留在 `tests/` 根。`tests/` 本身也必须是包：否则 `tests/video` 会被当成顶层 `video` 导入，与 `bot/video` 撞名。

```
tests/
  __init__.py
  core/ video/ story/ panel/ cards/ memory/ voice/ interaction/ media/
  test_cli.py test_app.py
  fixtures/
```

门禁命令相应改为 `python -m unittest discover -s tests -t . -v`：`-t .` 让顶层包为仓库根，子目录测试的模块名是 `tests.video.test_x`，`video` 仍从 `bot/` 解析。

- **为什么**：测试目录是找代码的第二入口；镜像后“模块在哪、测试在哪”有稳定对应。
- **备选**：保持平铺只改文件名前缀。改动小，但解决了用户提出的“测试跟代码脱节”问题的一半，放弃。

### 9. `admin_*` 包命名为 `panel/`

避免与仓库根的 `admin/`（React 前端）混淆；文档里继续称“管理面板”。

### 10. 外围整理只做边界和索引，不做内容重写

- README 的架构/功能长章节移入 `docs/features/*.md`，README 保留概览、快速开始和链接；新增 `docs/README.md` 索引。
- `scripts/` 继续放“本地可跑的运行时探针”（`check_*_runtime.py`、`export_fish_voices.py`）；`deploy/napcat/diagnostics/` 继续放服务器排障脚本。边界写进 `AGENTS.md`。
- `openspec/` 从 `.gitignore` 移除并提交本次 change artifacts。
- CI 的 `py_compile bot/*.py` 改为 `python -m compileall -q bot`；`install-bot.sh` 用 `find` 清理所有 `__pycache__`。

## Risks / Trade-offs

- **测试 patch 打错桩** → 第二步单独一个 commit；先迁移 `from main import`，再逐个迁移 26 处 `patch("main.X")`；迁移后跑全量测试，并用 `grep -R "patch(\"main\." tests/` 确认清零。
- **循环依赖** → 严格执行依赖方向；迁移每个包后检查 `core/` 的 import，必要时用一次性 AST 脚本校验。`panel -> story/video/voice` 允许，反向禁止。
- **`unittest discover` 找不到子目录测试或与 `bot/` 撞名** → `tests/` 与子目录都补 `__init__.py`，门禁改用 `discover -s tests -t .`；迁移 `video/` 后立即跑全量测试确认数量仍是 747。
- **CI / 部署清理漏掉子包** → 与 `video/` 试点同一步更新 `compileall` 和 `find ... __pycache__`。
- **诊断脚本导入路径失效** → `deploy/napcat/diagnostics/*.py` 依赖 `sys.path.insert(0, "/opt/qqbot/bot")` 和旧模块名；在每个包迁移时同步更新，并在部署后跑一次诊断脚本。
- **纯移动产生 diff 噪声** → 每一步只做移动 + import 调整，不改逻辑；review 时用 `git diff -M` 确认重命名识别正确。
- **入口 shim 被误当作实现入口** → shim 控制在 30 行内，注释写明真实实现位置；`AGENTS.md` 目录说明同步。

## Migration Plan

按 proposal 的 6 个 commit 顺序执行，每步独立可回滚：

1. `config.py` + `core/http.py`（`card_fetch` 通用部分）+ `main` re-export。门禁：747 tests / ruff / pyright。
2. `app.py` + `cli/` + `main.py` shim，迁移 13 个测试文件的 import/patch。门禁同上；这一步之后做一次生产部署验证（入口路径未变）。
3. `video/` 试点 + `tests/video/` + CI `compileall` + 部署脚本 `find`。门禁 + 生产部署验证视频解析。
4. `story/` + `panel/`。
5. `cards/` `memory/` `voice/` `interaction/` `media/`。
6. README/docs 索引、`scripts` 边界写入 AGENTS.md、`openspec/` 入库、`pyproject`/文档引用清理。

回滚：每个 commit 都可单独 `git revert`；数据库、配置和部署入口在所有步骤中都不变，回滚不需要数据迁移。若某一步部署后异常，revert 该 commit 并重新部署即可回到上一个已知良好结构。

## Open Questions

无。
