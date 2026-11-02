# Tasks

## 1. 基线与迁移护栏

- [x] 1.1 记录迁移前基线：运行 `python -m unittest discover -s tests`、`ruff check .`、`pyright`，确认 747 个测试全过、ruff 与 pyright 零错误，并把数字写进本 change 的进度记录。
- [x] 1.2 新增 `tests/test_import_boundaries.py`：用 AST 解析 `bot/`，断言 `core/` 不 import 功能包、功能包不 import `panel`/`app`/`main`；验证方式：测试在迁移前对现存违规项清晰失败，或在迁移后对违规样例断言失败。
- [x] 1.3 确认 `tests/` 当前 55 个测试文件均可被 `unittest discover` 发现；验证方式：迁移前跑一次全量，记录 `Ran N tests` 作为后续对照。

## 2. config 与 core/http 下沉

- [x] 2.1 新建 `bot/core/__init__.py` 和 `bot/core/http.py`，把 `card_fetch.py` 中通用的 URL 安全检查、DNS 固定、重定向和有界下载逻辑移入；验证方式：`python -m unittest tests.test_card_fetch` 通过，`card_fetch.py` 只保留卡片专用常量和包装。
- [x] 2.2 新建 `bot/config.py`，把 `AppConfig`、`load_config`、环境文件加载、`make_llm_client`、`model_api_key`、`build_dsh_system_prompt` 等纯配置/工厂函数从 `main.py` 移入；验证方式：`from config import AppConfig, load_config` 可用，`tests/test_reactions.py`、`tests/test_video.py` 通过。
- [x] 2.3 在 `main.py` 保留上述名字的显式 re-export，保证既有 `from main import ...` 不失效；验证方式：`grep -R "from main import" tests/` 对应测试全过。
- [x] 2.4 更新 `card_fetch` 的调用方（`commands.py`、`cards.py`、`card_service.py`、`video_http.py`、`video_media.py`、`video_platforms.py`）到新位置；验证方式：`ruff check .` 与 `pyright` 零错误，相关测试通过。
- [x] 2.5 跑全量门禁并确认测试数量仍为 747；验证方式：`python -m unittest discover -s tests`、`ruff check .`、`pyright` 全绿。

## 3. 拆分 main.py

- [x] 3.1 新建 `bot/app.py`，把 `Bot` 类、消息处理、主动互动和归档钩子从 `main.py` 移入；验证方式：`from app import Bot` 可用，`tests/test_logging.py`、`tests/test_group_images.py`、`tests/test_interaction_turns.py` 等依赖 `Bot` 的测试通过。
- [x] 3.2 新建 `bot/cli/`，把 argparse 子命令（`--check*`、`--list-models`、`--use-model`、`--set-model`、卡片管理）与 `check_*` 函数移入；验证方式：`python bot/main.py --help`、`--list-models`、`--check`（不实际连模型时用 `--help` 覆盖分发）与迁移前输出一致。
- [x] 3.3 把 `main.py` 缩成入口 shim（参数解析 + 分发），保留 `AppConfig`/`load_config`/`make_llm_client`/`build_dsh_system_prompt`/`_shrink_image` 的 re-export；验证方式：`python bot/main.py --help` 正常，systemd 的 `ExecStart` 路径无需修改。
- [x] 3.4 迁移 13 个测试文件的 `from main import` 与 26 处 `patch("main.X")` 到新模块（`app`、`config`、`cli`、对应功能模块）；验证方式：`grep -R "patch(\"main\." tests/` 无结果，`python -m unittest discover -s tests` 全绿。
- [x] 3.5 跑全量门禁并做一次入口级冒烟：`python bot/main.py --help`、`python bot/admin_ui.py --help`（或等价参数）；验证方式：两条命令退出码为 0，测试/ruff/pyright 全绿。
- [x] 3.6 部署到 ECS 并运行 `verify-qqbot.sh`，确认 `qqbot`、`qqbot-admin`、`/healthz`、`/readyz` 全 PASS；验证方式：部署输出全部 `[PASS]`。

## 4. video 包试点

- [x] 4.1 新建 `bot/video/`，移入 12 个 `video_*.py` 并加 `__init__.py`；把所有 import 改为 `from video.<module> import ...`，视频模块改用 `core.http`；验证方式：`ruff check .`、`pyright` 零错误，`tests/test_video.py`、`tests/test_video_worker.py`、`tests/test_video_credentials.py` 通过。
- [x] 4.2 把视频测试移入 `tests/video/` 并补 `__init__.py`，更新 `sys.path` 与模块名；验证方式：`python -m unittest discover -s tests -t .` 仍能发现全部视频测试，数量与迁移前一致。`tests/` 也必须成为包，否则 `tests/video` 会与 `bot/video` 撞名。
- [x] 4.3 更新 `.github/workflows/ci.yml` 的 `py_compile bot/*.py` 为 `python -m compileall -q bot`，并更新 `deploy/install-bot.sh` 用 `find` 清理所有 `__pycache__`；验证方式：本地运行 `python -m compileall -q bot` 成功，脚本语法检查通过。
- [x] 4.4 更新 `deploy/napcat/diagnostics/*.py` 中指向旧视频模块的导入；验证方式：在仓库根以 `/opt/qqbot/bot` 等价路径运行诊断脚本的 import 阶段不报 `ModuleNotFoundError`。
- [x] 4.5 部署并验证视频解析：发送一条测试链接或运行现有视频测试，确认 `video_service` 可导入、任务入队正常；验证方式：`verify-qqbot.sh` 全 PASS，日志无新 `ModuleNotFoundError`/`ImportError`。

## 5. story 与 panel

- [x] 5.1 新建 `bot/story/`，移入 4 个 `story_*.py` 并加 `__init__.py`，更新 `main`/`app`/`panel`/`commands` 的导入；验证方式：`tests/test_story.py`、`tests/test_story_generation.py` 通过，ruff/pyright 零错误。
- [x] 5.2 新建 `bot/panel/`，移入 5 个 `admin_*.py`，并把 `admin_ui.py` 改成转发到 `panel.server` 的 shim；验证方式：`python bot/admin_ui.py --config ... --help` 正常，`tests/test_admin_ui.py`、`tests/test_admin_insights.py`、`tests/test_admin_video.py`、`tests/test_admin_voice.py` 通过。
- [x] 5.3 把 story/admin 测试移入 `tests/story/`、`tests/panel/` 并补 `__init__.py`；验证方式：全量 discover 数量不减少。
- [x] 5.4 部署并验证管理面板：`verify-qqbot.sh` 的 admin bundle、`/api/overview`、`/api/system` 检查全 PASS；验证方式：部署输出全 `[PASS]`，面板 API 仍返回 401 而非 404。

## 6. cards / memory / voice / interaction / media

- [x] 6.1 新建 `bot/cards/`，移入 `cards.py`、`card_service.py`、`personas.py`、`persona_runtime.py` 和卡片侧 `fetch.py`；验证方式：`tests/test_cards.py`、`tests/test_card_registry.py`、`tests/test_card_service.py`、`tests/test_personas.py`、`tests/test_card_fetch.py` 通过。
- [x] 6.2 新建 `bot/memory/`，把 `memory.py` 改为 `memory/store.py`、`memory_archive.py` 改为 `memory/archive.py`，`__init__.py` 显式 re-export；验证方式：`tests/test_memory_archive.py`、`tests/test_memory_recall.py`、`tests/test_memory_archive_plugin.py` 通过。
- [x] 6.3 新建 `bot/voice/`，移入 `voice.py`、`voice_settings.py`、`voice_catalog.py`；验证方式：`tests/test_voice.py`、`tests/test_voice_settings.py` 通过。
- [x] 6.4 新建 `bot/interaction/`，移入 `interaction_service.py`、`relationship_rules.py`、`group_context.py`；验证方式：`tests/test_interactions.py`、`tests/test_interaction_turns.py`、`tests/test_interaction_plugin.py` 通过。
- [x] 6.5 新建 `bot/media/`，移入 `stickers.py`、`images.py`、`meme.py`；验证方式：`tests/test_stickers.py`、`tests/test_images.py`、`tests/test_group_images.py`、`tests/test_meme.py` 通过。
- [x] 6.6 把上述测试按包移入 `tests/` 对应目录并补 `__init__.py`；验证方式：`python -m unittest discover -s tests` 全量通过，测试数量与基线差异可解释（新增 1.2 的边界测试）。
- [x] 6.7 检查依赖方向并跑全量门禁；验证方式：`tests/test_import_boundaries.py` 通过，ruff/pyright 零错误。

## 7. 外围目录与文档

- [x] 7.1 把 README 中的视频、记忆、剧情、角色卡等长章节拆到 `docs/features/*.md`，新增 `docs/README.md` 索引，README 只留概览、快速开始和链接；验证方式：README 内所有相对链接可打开，`docs/` 文件列表覆盖原章节。
- [x] 7.2 在 `AGENTS.md` 写清 `bot/` 的包边界、`scripts/`（本地运行时探针）与 `deploy/napcat/diagnostics/`（服务器排障）的分工；验证方式：目录树与实际文件一致，无遗留的旧模块路径描述。
- [x] 7.3 更新 `docs/architecture.md` 中所有 `bot/*.py` 引用到新路径（如 `panel/`、`memory/archive.py`、`video/`）；验证方式：`grep -R "bot/main.py::"`、`bot/memory_archive.py` 等旧引用清零或已改为新路径。
- [x] 7.4 把 `openspec/` 从 `.gitignore` 移除并确认本次 change artifacts 可被跟踪；验证方式：`git status --short openspec/` 显示新增文件而非被忽略。
- [x] 7.5 清理 `pyproject.toml`、`deploy/`、CI 中残留的旧模块路径与 `bot/*.py` 假设；验证方式：在空 `__pycache__` 状态下跑 `python -m compileall -q bot`、`ruff check .`、`pyright` 全绿。

## 8. 集成验证

- [x] 8.1 从干净工作区跑完整门禁：`python -m unittest discover -s tests`、`ruff check .`、`pyright`；验证方式：全部通过，测试数量 ≥ 迁移前基线。
- [x] 8.2 部署到 ECS 并运行 `bash .claude/scripts/verify-qqbot.sh`；验证方式：全部 `[PASS]`，日志无 import 错误、无启动失败。
- [x] 8.3 在生产做三条冒烟：普通聊天一轮、视频链接解析一次、管理面板登录一次；验证方式：三条路径均有预期响应，回滚点记录为最后一个绿色 commit。
- [x] 8.4 更新本 change 的 tasks 勾选与验证记录，确认没有未完成的结构性任务；验证方式：`openspec status --change "restructure-bot-packages"` 显示 tasks 完成。

## Workflow follow-up

- 按项目 review 要求确认后，归档本 change。
- 归档后检查 `openspec/specs/` 是否仍为空（本次 `skip_specs: true`，不应产生新 spec）。

## Verification log

- 2026-11-02 基线：`unittest` Ran 747 tests, OK；`ruff check .` All checks passed；`pyright` 0 errors。`tests/` 有 54 个 `test_*.py` 和 1 个 `container_smoke.py`。
- 2026-11-02 结构护栏：`tests/test_import_boundaries.py` 2 tests OK；当前树无违规。
- 2026-11-02 video 包：12 个模块迁入 `bot/video/`，5 个测试迁入 `tests/video/`；`tests/` 与各子目录补 `__init__.py`，门禁改为 `discover -s tests -t .`。全量 Ran 749 tests OK；`ruff check .` All checks passed；`pyright` 0 errors；`compileall -q bot` 成功；`bash -n deploy/install-bot.sh` 通过。
- 2026-11-02 迁移中发现并修复：函数内缩进懒导入（`video_http`、`video_resolver`、`video_worker`）漏改、worker 启动路径被字符串替换误改、跨测试模块导入（`test_interaction_turns`、`test_story`）需改为 `tests.*`。
- 2026-11-02 部署 4.5：`a521d03` 部署成功；`verify-qqbot.sh` 全部 `[PASS]`（含 readyz、面板 bundle、两个 401）；生产上 `VideoService` 导入、`start()` 与 `backend.resolve()` 入队冒烟返回 `ok PROD_SMOKE`，`journalctl` 无 `ImportError`/`ModuleNotFoundError`。
- 2026-11-02 story/panel：`bot/story/`（models/runtime/store/generation）与 `bot/panel/`（server/insights/story/video/voice）成包，`admin_ui.py` 变为转发 `panel.server` 的 shim；7 个测试迁入 `tests/story/`、`tests/panel/`。边界测试发现 `daily -> panel` 反向依赖，将 `top_words` 下沉到 `bot/core/text.py`。全量 749 tests OK，ruff/pyright 0；两个入口 `--help` 退出码 0。
- 2026-11-02 部署 5.4：`e735fd6`；首次 verify 因服务重启未监听返回 000，等待 8 秒后全部 `[PASS]`（readyz、bundle、两个 401），日志无 import 错误。
- 2026-11-02 cards/memory/voice/interaction/media：五组成包并迁移 18 个测试；`memory/__init__.py` 显式 re-export，`memory.py`/`memory_archive.py` 改为 `memory/store.py`/`memory/archive.py`。批量改写时误伤了 `memory.db`、`cards.db`、`stickers.db` 等文件名字符串与测试仓库根路径，已逐项修正。全量 749 tests OK（基线 747 + 2 个边界测试），ruff/pyright 0，两个入口 `--help` 正常。
- 2026-11-02 文档与外围：README 从 649 行收到 172 行，长章节拆到 `docs/features/` + `docs/configuration.md`/`docs/security.md`/`docs/development.md`，新增 `docs/README.md` 索引；相对链接全部可解析。`AGENTS.md` 写清包边界与 `scripts/` vs `deploy/napcat/diagnostics/`。`docs/architecture.md` 旧模块路径已更新并补仓库目录。CI/容器门禁统一为 `discover -s tests -t .`。`compileall -q bot`、ruff、pyright 全绿；全量 749 tests 通过（一次复跑复现已知的 admin_ui 连接抖动，重跑即过）。
- 2026-11-02 集成门禁 8.1：干净工作区 `discover -s tests -t .` Ran 749 tests OK、`ruff check .` 通过、`pyright` 0 errors、`compileall -q bot` 通过、`openspec validate` 通过。
- 2026-11-02 部署 8.2：`a45d80a` 部署；首次 verify 仍因重启窗口返回 000，8 秒后全部 `[PASS]`（两个服务、healthz、readyz、bundle、overview/system 401）。
- 2026-11-02 生产冒烟 8.3（回滚点 `a45d80a`）：
  - 普通聊天：19:04:46 私聊消息走完整 DSH 回复链路，`rid=6dfc899f38ea reply processing finished queue=0.4s prep=0.8s dsh=22.2s total=23.6s`；19:05:56 另一轮带表情包回复完成（`sticker #248`）。此前 19:01、19:04 的群聊 proactive 轮次也正常完成。
  - 视频解析：真实链接返回预期的 `UPSTREAM_BLOCKED`（`stage=extractor`、`http_status=412`，ECS 出口 IP 被 B 站拦截，属已记录的上游限制），说明入队、worker、extractor 与错误分类均按预期工作。
  - 管理面板：`POST /api/login` 返回 200，登录后 `GET /api/overview` 返回 200；未登录时 `/api/overview`、`/api/system` 仍为 401。
- 2026-11-02 收尾 8.4：全量门禁复跑 Ran 749 tests OK、`ruff` 通过、`pyright` 0 errors；`openspec validate` 与 `openspec status` 确认 tasks 全部完成。
