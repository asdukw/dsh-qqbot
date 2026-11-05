# Design

## Context

- OneBot 的 `reply` 消息段只含被引用消息的 `id`；`bot/onebot.py` 的 `_extract_text` 目前只把该 id 记成 `reply_to`，图片只有在当前消息的 `image` 段里才会进入 `images`。
- 本轮图片集合的来源是：`event.images`（当前消息）+ 群上下文缓冲里最近若干条消息的图片（`TurnSnapshot.images` / `_turn_images`）。两者都没有“按 message_id 回查被引用消息”的能力，所以引用图必然丢失。
- `OneBotWSClient.call(action, params, timeout)` 已提供通用调用接口，`get_msg` 可直接用；失败会抛 `OneBotError` / `OneBotRejected`。`get_msg` 返回的 `data.message` 是消息段数组（或 CQ 字符串），与入站 `message` 同构，可复用现有段解析。
- 图片管线在 `bot/app.py`：`_prepare_images`（占位符模式，返回描述 + 相对路径）与 `_image_urls`（inline 模式），底层 `_fetch_image` / `_shrink_image` / `ImageStore` / 描述缓存；prompt 的图片提示由 `_image_hint` 统一生成。
- 两条构造本轮输入的路径：普通回复（`_reply_dsh`）与主动接话（`_reply_proactive`），各自计算 `image_urls`。

## Goals / Non-Goals

**Goals:**

- 在“消息带 reply_to”时安全、有界地取回被引用消息，把其图片并入既有图片管线，把其文字并入 prompt 的有界摘要。
- 普通回复与主动回复两条路径行为一致。
- 失败一律降级为当前行为，不阻塞、不报错。

**Non-Goals:**

- 不解决 NapCat `enableLocalFile2Url: false` / 图片段只有本地 `file` 而无 `url` 的丢图问题。
- 不缓存“自己发出去的图片/贴纸内容”按 message_id。
- 不做多层递归引用解析（只解析直接引用的那一层）。
- 不为 thin client（直连 LLM）路径新增引用解析（该路径当前同样只看 `event.images`；如需另立变更）。

## Decisions

1. **在适配层解析，而非解析器层。**
   理由：`MessageParser` 是同步、无网络、纯事件转换；`get_msg` 是异步 I/O。把回查放在 `app.py` 构造本轮输入前，避免解析器承担网络与超时。备选“在 parse 时顺手 get_msg”被否，因为会拖慢/阻塞所有入站消息、且需要给解析器注入 OneBot 客户端。

2. **抽出纯函数复用段解析。**
   把 `_extract_text` 中“消息段 → (text, at_me, images, reply_to, stickers)”的逻辑抽成模块级纯函数，`MessageParser._extract_text` 与引用解析共用。这样 `get_msg` 返回的 array/CQ 两种格式都按同一规则解析，避免重复实现。备选“复制一份解析逻辑”被否，易漂移。

3. **引用图片直接并入 `image_urls`。**
   引用解析返回被引用消息的图片 URL 列表，在 `_reply_dsh` / `_reply_proactive` 里追加到本轮 `image_urls` 并去重（按 URL），之后完全复用 `_prepare_images` / `_image_urls`。这样占位符的 `[图片附件]` 与 inline 图片块都自动覆盖引用图，无需第二套渲染。备选“单独给引用图加一段 prompt”被否，会与 `_image_hint` 的编号/路径逻辑冲突。

4. **引用文字用独立、显式的数据块。**
   在 prompt 中追加形如 `[引用消息]\n<截断文本>` 的段落，与用户指令明确分隔；长度受 `bot.group_context_chars` 截断，剔除控制字符。被引用文字只作为资料，不进入工具提示、不参与标记解析。备选“把引用文字混进触发行”被否，会模糊“谁说的”与引用边界。

5. **边界与开关：最小新增配置。**
   新增一个开关 `[bot] quoted_message_context`（默认 `true`）。每轮最多一次 `get_msg`；抓取超时用模块常量（默认 3s，本地 NapCat 调用通常很快）；图片张数上限复用 `_MAX_IMAGES = 4`，文字长度复用 `bot.group_context_chars`。备选“新增多个细粒度配置”被否，当前需求无需过度可调。

6. **失败降级集中在一处。**
   引用解析函数内部 `try/except` 捕获 `OneBotError` / `TimeoutError` / 解析异常，返回空结果并 `log.warning`（带 `conv`/`message_id`/原因）；调用方无感知地继续。备选“让异常冒泡由上层处理”被否，会让引用这种可选增强影响主回复。

## Risks / Trade-offs

- [get_msg 增加一轮 I/O 延迟] → 仅在有 `reply_to` 时触发，单次且带 3s 超时；超时/失败即降级，不引入重试。
- [引用文本可能含提示注入] → 明确标注为引用数据、截断、剔除控制字符；不解析其中的标记或工具指令。
- [引用多图增加视觉描述成本] → 张数上限 + 按 URL 去重 + 复用 `image_captions` 描述缓存，同一图只描述一次。
- [get_msg 可能返回不可见/已撤回消息或结构差异（array vs CQ）] → 复用纯函数解析，两种格式都处理；任何异常走降级。
- [与进行中的 `split-bot-handlers` 重构并行，函数位置可能移动] → 实现时以“构造本轮 image_urls / prompt 的两条路径”为锚点定位，避免依赖固定行号。

## Migration Plan

- 默认开启，无数据迁移；部署即生效。
- 回滚：将 `[bot] quoted_message_context` 置为 `false` 重启即可恢复变更前行为。
- 观察：日志新增引用解析结果（成功/取到几张图/失败原因），用于确认线上效果。

## Open Questions

无必须在实现前解决的问题；抓取超时与上限的具体数值可在实现阶段按实测微调，不影响本设计的规格与任务拆分。
