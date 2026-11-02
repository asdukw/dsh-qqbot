# dsh-qqbot — AGENTS.md

QQ 聊天机器人：DeepSeek Harness（DSH）+ NapCat / OneBot。生产环境是 Ubuntu + Docker Compose；
仓库本身是可部署的 Python 服务，Python ≥ 3.12，用 uv 管理依赖。功能文档索引在 [docs/README.md](docs/README.md)。

## 目录
`bot/` 是导入根（不是顶层包）；成包的功能放顶层目录，单文件功能留根。

- `core/`：跨功能基础件（`http.py` 安全下载、`text.py` 词频），不 import 任何功能包。
- `video/`、`story/`、`panel/`、`cards/`、`memory/`、`voice/`、`interaction/`、`media/`：功能包，包内可用短名（如 `memory/store.py`）；依赖方向是 features → core，功能包不 import `panel`、`app`、`main`。
- `panel/`：管理面板实现；`admin_ui.py` 只是转发 `panel.server` 的入口 shim。
- `app.py`（`Bot` 生命周期）、`config.py`、`cli/`（参数与子命令）；`main.py` 只是入口 shim。
- 未成包的单文件功能留在根：`commands.py`、`daily.py`、`feeds.py`、`tasks.py`、`schedule.py`、`proactive.py`、`approvals.py`、`admins.py`。
- `tests/`：镜像 `bot/` 的包结构；`tests` 本身是包，必须用 `discover -s tests -t .`。
- `scripts/`：本地可跑的运行时探针与导出脚本，不部署；`deploy/napcat/diagnostics/`：服务器排障脚本，路径按 `/opt/qqbot/bot` 写死。
- `cards/`：示例角色卡；`dsh/`：DSH profile patch、插件与 fake LLM；`admin/`：React 面板源码；`docs/`：架构、运维、音色与功能文档。

## 开发与门禁
```bash
uv venv
uv pip install -r bot/requirements.txt -r requirements-dev.txt
python -m unittest discover -s tests -t . -v
ruff check .
pyright
```
提交前三条检查全绿。ruff / pyright 配置在 `pyproject.toml`；生产代码按 standard 模式类型检查。

## 约定
- 角色卡只接受中文卡：安装或切换前确认 `description` / `first_mes` 为中文；英文卡（含英文原卡）不安装。
- 代码注释、docstring、文档用中文；提交信息用英文，沿用仓库既有 imperative 风格（如 `Add ...`、`Improve ...`）。
- 测试写 `unittest`：普通用例继承 `unittest.TestCase`，异步用例继承 `IsolatedAsyncioTestCase`（范例 `tests/test_approvals.py`）。`pytest` 不在 `requirements-dev.txt`，本地未必装得上。
- 写测试、改 asyncio 逻辑、清 pyright 报错时，先查 `.agents/skills/` 的 `python-testing-patterns` / `async-python-patterns` / `python-type-safety`；换机器用 `npx skills add wshobson/agents -s python-testing-patterns -s async-python-patterns -s python-type-safety -y` 装回。skill 里的 pytest 示例不改变上一条测试约定。
- 密钥和 token 从环境变量或配置读取，不写死、不入库；`.env` 已被忽略。
- 改 DSH profile / 插件前先读 [docs/architecture.md](docs/architecture.md)；部署与排障先读 [docs/ops.md](docs/ops.md)。
- 本地调 DSH 可用 `dsh/fake_llm.py`，不需要真实模型。
