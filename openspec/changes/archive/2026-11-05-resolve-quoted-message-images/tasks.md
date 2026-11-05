# Tasks

## 1. 段解析复用与 get_msg 封装

- [x] 1.1 把 `bot/onebot.py` 中 `_extract_text` 的“消息段 → (text, at_me, images, reply_to, stickers)”逻辑抽成模块级纯函数，并让 `MessageParser._extract_text` 复用它；验证：`python -m unittest tests.test_onebot_parse -v` 全绿（含 array/CQ 两种格式与带图用例）。
- [x] 1.2 在 `bot/onebot.py` 的 OneBot 客户端新增 `get_message(message_id, timeout=...)` 封装 `get_msg`，返回解析后的段数据或抛 `OneBotError`/`OneBotRejected`；验证：新增单元测试用假 WS/假响应覆盖成功与失败两条路径并通过。

## 2. 引用消息解析能力

- [x] 2.1 在 `bot/config.py` 的 `BotSection` 新增 `quoted_message_context: bool`（默认 `true`），并在 `bot/config.example.toml` 增加对应示例项；验证：新增/补充配置解析单测断言默认值与显式关闭。
- [x] 2.2 在 `bot/app.py` 实现引用解析方法：带 `reply_to` 时最多一次 `get_msg`、3s 超时、按 `_MAX_IMAGES` 限张数、复用 `bot.group_context_chars` 截断文字、按 URL 去重；任何失败 `log.warning` 后返回空并降级；验证：新增单测覆盖“成功取到图片+文字”“get_msg 超时报错降级”“无 reply_to 不调用”“超张数/超长截断”并全部通过。
- [x] 2.3 在 `docs/architecture.md` 的“一条消息的路径”第 7 步附近补充“引用消息解析”的说明（取回被引用图片与文字、边界与降级）；验证：文档改动点前后读通、术语与现有描述一致。

## 3. 接入普通与主动回复路径

- [x] 3.1 在 `bot/app.py` 的 `_reply_dsh` 中，把引用解析得到的图片 URL 去重并入本轮 `image_urls`，并把引用文字摘要追加为 prompt 的显式数据块；验证：新增单测用一个“引用带图消息”的 `MessageEvent` 断言 prompt 含 `[图片附件]` 且描述/路径来自被引用图片、同时含引用文字块。
- [x] 3.2 在 `bot/app.py` 的 `_reply_proactive` 中接入同一引用解析与 prompt 行为；验证：新增单测断言主动轮次的输入包含被引用图片与文字块，且与普通路径一致。
- [x] 3.3 验证去重与共存：当前消息自带图 + 引用图同时存在时，二者都进入输入且内容相同的图只计一次；验证：单测断言最终图片集合无重复。

## 4. 集成验证

- [x] 4.1 运行完整单测：`python -m unittest discover -s tests -t . -v`，全部通过。
- [x] 4.2 运行静态检查：`ruff check .` 与 `pyright` 均无报错。
- [x] 4.3 用假 OneBot 驱动一个引用带图消息的端到端回合（不连真实 QQ/模型），确认日志出现引用解析结果、prompt 含引用图片与文字、且 `get_msg` 失败时回复仍正常产出。

## Workflow follow-up

- 项目评审通过后归档本变更。
- 归档后校验生成的 `openspec/specs/quoted-message-context/spec.md` 内容完整。
