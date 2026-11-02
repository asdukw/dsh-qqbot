# Tasks

## 1. 移除回复链路接线

- [x] 1.1 从 `bot/app.py` 删除 `media.meme` 导入、`_meme_last` 状态、`_meme_hint`、`_send_meme`，以及 `_send_reply` / `_visible_reply` / `_turn_prompt` 里的梗图调用；删掉 `meme_sent`，让 `[表情: ...]` 无条件走贴纸发送。同步删除 `tests/interaction/test_interaction_turns.py` 里的 `_meme_hint`、`_send_meme` Mock；运行 `python -m unittest discover -s tests -t . -p 'test_interaction_turns.py' -v` 通过。
- [x] 1.2 从 `bot/interaction/interaction_service.py` 的 `_reject_markers` 移除 `extract_meme_marker` 及其导入，并更新 `tests/interaction/test_interactions.py` 的标记列表；运行 `python -m unittest discover -s tests -t . -p 'test_interactions.py' -v` 通过。
- [x] 1.3 改写 `tests/test_logging.py` 的 `test_media_logs_keep_id_but_not_meme_or_sticker_text` 为只测贴纸日志（保留「不泄露文本、共享 request id」断言，删除 `render_meme` / `meme sent` 部分）；运行 `python -m unittest discover -s tests -t . -p 'test_logging.py' -v` 通过。

## 2. 删除配置与模块

- [x] 2.1 删除 `bot/config.py` 的 `MemeSection`、`AppConfig.meme`、`load_config` 中的 `meme_raw` 解析和构造参数，并删除 `bot/config.example.toml` 的 `[meme]` 段。用临时 TOML 调用 `load_config`，确认仍带 `[meme] enabled = true` 的配置能正常加载，且 `AppConfig` 不再有 `meme` 字段。
- [x] 2.2 删除 `bot/media/meme.py` 和 `tests/media/test_meme.py`，更新 `bot/media/__init__.py` 的包说明为「表情包与图片」。确认 `grep -rn "media.meme\|render_meme\|MemeError" bot tests` 无输出。

## 3. 更新文档

- [x] 3.1 从 `README.md` 删除特性列表里的梗图条目，并把 Roadmap 里「语音、梗图、主动接话」改为「语音、主动接话」；从 `docs/architecture.md` 删除梗图小节内容并把标题改为「语音与记忆检索」；从 `docs/features/commands.md` 的隐藏标记示例里删除 `[梗图: ...]`。确认 `grep -rn "梗图\|meme" README.md docs` 只剩预期的运维清理说明。
- [x] 3.2 更新 `docs/ops.md` 的排障段落为仅语音，并在其中补充「梗图已移除；`/var/lib/qqbot/memes/` 需管理员确认后手动删除」；从 `SECURITY.md` 的隐藏标记处理链描述里删除梗图。确认两处描述与实际行为一致。

## 4. 集成验证

- [x] 4.1 运行 `python -m unittest discover -s tests -t . -v`、`ruff check .`、`pyright`，三条全部通过。
- [x] 4.2 运行仓库级检查 `grep -rn "梗图\|meme" bot tests docs README.md SECURITY.md admin/src deploy`，确认没有遗留的代码、配置或测试引用；`admin/src/lib/router.ts` 的「梗图素材」副标题指的是贴纸库，保留。
- [x] 4.3 确认 `config.example.toml` 不再包含 `[meme]`，且部署脚本 `deploy/install-bot.sh` / `deploy/container_bootstrap.py` 不需要改动（它们只整份复制示例配置）。

## Workflow follow-up

- 完成实现和复核后，按 OpenSpec 流程归档本次变更。
- 如需生产验证，部署后确认普通文字、`[语音]`、`[表情: ...]` 三条链路正常，且模型不再收到梗图提示。
