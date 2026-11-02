# 开发与门禁

```bash
uv venv
uv pip install -r bot/requirements.txt -r requirements-dev.txt
source .venv/bin/activate          # Windows: .venv\Scripts\activate

python -m unittest discover -s tests -t . -v
ruff check .
pyright
```

`ruff` 和 `pyright` 的配置都在 `pyproject.toml`。Pyright 使用 `standard` 检查模式（`typeCheckingMode = "standard"`；包本身没有名为 `standard` 的 extra）。测试里的 `SimpleNamespace` / `**overrides` 打桩在 `[tool.pyright.executionEnvironments]` 中单独放宽，生产代码仍按标准模式检查。

本地调试 DSH 工具链时，可以不用真实模型：`dsh/fake_llm.py` 是一个 OpenAI-compatible 的假服务，会先让模型调用 `profile_write`，再返回文本。profile patch 里已经带了一个指向 `127.0.0.1:8000` 的 `fake` 路由。
