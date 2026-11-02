# Proposal

## Why

梗图是早期加进回复链路的实验功能：模型输出 `[梗图: 文字]`，adapter 用 Pillow 把文字画到一张收藏表情上再发送。它带来一条独立的渲染路径、一个 Pydantic 之外的隐藏标记、一套 `[meme]` 配置和每会话冷却，但产出和直接发表情包高度重叠。项目希望收缩娱乐功能的维护面，把回复里的媒体能力收敛到语音和表情库两条链路。

## What Changes

- 删除 `bot/media/meme.py`（marker 解析、Pillow 渲染、字体探测、`MemeError`）及其测试 `tests/media/test_meme.py`。
- 从适配器移除梗图接线：导入、`_meme_last` 冷却状态、`_meme_hint` 提示、`_send_meme` 发送、最终回复和交互文本里的 marker 解析。
- **BREAKING** 模型回复里的 `[梗图: ...]` 不再触发图片渲染，也不再被当作隐藏控制标记剥离，会作为普通可见文本发出。`[meme]` 配置段不再生效；已有 `config.toml` 里的该段会被忽略，不影响启动。
- `[表情: ...]` 不再受「已经发过梗图」抑制：每次出现都按现有贴纸链路尝试发送。
- 从交互服务的 hidden marker 拒绝列表移除梗图 marker，使 `[梗图: ...]` 在工具输出中按普通文本处理。
- 清理文档里的梗图描述（README、架构、命令、运维、安全）和 `bot/media/__init__.py` 的包说明。
- 不删除线上已有的 `/var/lib/qqbot/memes/` 文件，也不新增自动清理逻辑；在运维文档里说明手动清理方式。

## Capabilities

### New Capabilities

- `chat-media-replies`: 适配器对模型最终回复里媒体隐藏标记的识别与发送契约，覆盖语音、表情库，以及梗图标记移除后的行为。

### Modified Capabilities

（无：项目现有 spec 只有 `memory-recall`，本次不改变它的需求。）

## Impact

- 代码：`bot/media/meme.py`（删除）、`bot/app.py`、`bot/interaction/interaction_service.py`、`bot/config.py`、`bot/media/__init__.py`、`bot/config.example.toml`。
- 测试：`tests/media/test_meme.py`（删除）、`tests/test_logging.py`、`tests/interaction/test_interactions.py`、`tests/interaction/test_interaction_turns.py`。
- 文档：`README.md`、`docs/architecture.md`、`docs/features/commands.md`、`docs/ops.md`、`SECURITY.md`。
- 依赖：不变。Pillow 仍被表情库和视频缩略图使用。
- 配置：`[meme]` 段失效；不需要迁移，加载器忽略未知 section。
- 数据：不触碰 `/var/lib/qqbot/memes/`；旧文件保留，需运维手动清理。
