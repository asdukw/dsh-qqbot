# 记忆

五层：

1. **会话记忆**：DSH session JSONL，位于 `/var/lib/qqbot/dsh-home/sessions`，私聊按人、群聊每群共用一份，自动压缩；个人剧情不使用群 DSH session。
2. **长期记忆归档**：`memory.db` 的 `memory_days`（每会话每天一份摘要）和 `memory_items`（用户/群事实，带重要性、来源、可见范围和失效时间；每条事实必须附一句从聊天记录逐字复制的 `evidence`，`value` 允许改写，没有可追溯证据的事实不入库）。session rotation 前、每日兜底和启动回填（默认最近 30 天）会异步整理；工具为 `memory_search`、`memory_timeline`、`memory_person`，只读且沿用当前群/私聊的隐私边界；和 `session-history` 一样只在模型主动调用时读取，不会每轮把日摘要注入 system prompt。配置见 `[memory]`。
3. **用户画像**：SQLite `/var/lib/qqbot/dsh-state/profile.db` 的 `user_facts`，按 `(user_id, group_id, key)` 存；私聊使用空 group_id，群事实按群隔离。每条事实带可见范围：私聊里得知的默认 `private`，只在私聊注入，群里看不到也改不了；群里得知的是 `public`。工具：`profile_read` / `profile_write` / `profile_forget`。
4. **群画像**：同库的 `group_facts`，按群号存，记群主题、氛围、常聊话题、梗和黑话、群规、约定。只在该群里注入。工具：`group_profile_read` / `group_profile_write` / `group_profile_forget`（私聊里不可用）。
5. **文件记忆**：`/var/lib/qqbot/dsh-workspace/memory/`；不再写共享 `lore.md`，人设按 session 注入；共享 `notes/` 不作个人剧情或私密关系后端。

会话 JSONL 不在文件工具的工作区内，所以另有一个只读的 `session-history` 插件，只在模型主动调用时读取，不会每轮注入：

- `history_sessions`：列出当前群/私聊的 session 文件（当前 + 旧 generation，含起止时间、轮数、大小）；
- `history_read`：读取某个 session 的 JSONL，返回用户消息和助手回复，支持关键词、`since` / `until`、条数限制；
- `chat_search`：检索 `memory.db.chat_events` 的入站消息，包含群里未 @ 机器人的普通消息（保留 90 天，不含助手回复）。

三个工具都只读，并且只允许访问当前群/私聊，不能跨会话读取。模型在用户问到「昨天/之前聊了什么」时会先查再答。

### 群聊上下文与活跃度

群里没 @ 机器人的消息会按群留在内存里最近 `group_context_messages`（默认 30）条；被 @ 时，这些消息和 @ 的那句一起交给模型，它就能接上话题。每条只送一次，不写盘，不跨群。

机器人会在这些情况下开口：

- **被 @**：直接回复；
- **被名字直呼**：消息里出现当前角色卡的 `name` / `nickname`（切卡后自动跟着变），或 `[bot.proactive] aliases` 里的额外名字，也算被叫到，直接回复；
- **引用回复**：引用了机器人最近发的消息（保留最近 200 条消息 id），也直接回复；
- **主动接话**：其余消息按 `[bot.proactive]` 判定。`probability`（默认 15%）逐条掷骰，命中后还要满足冷却 `cooldown_seconds`（默认 90s）、小时/天配额（12/60）、最少上下文条数、安静时段；`keywords` 命中时跳过概率直接尝试；
- **接话窗口**：机器人刚在群里说过话后 `followup_seconds`（默认 300s）内，概率乘以 `followup_multiplier`（默认 2）。

`/proactive status` 可以查看当前概率、冷却、配额和本群用量；`/proactive on|off` 临时开关。

### 自主引用、@ 与消息表情回应

DSH 安装 `interaction-tools.mjs` 后，agent 会根据聊天语境自行决定如何与大家互动，不要求管理员身份或用户每次下命令；也可不用工具，照常回复文字。群聊仍先经过原有 @、叫名、引用或主动参与策略，不会因此对每条消息新增模型调用。

| 工具 | 参数 | 作用 |
|---|---|---|
| `reply_to_others` | `message_id, text, user_ids?` | 引用本轮可见消息回复，群聊可同时 @ 多位可见参与者。 |
| `mention_others` | `user_ids, text` | 在当前群发送真实 @ 消息段及正文。 |
| `react_to_others` | `message_id, emoji_id` | 给可见消息添加 QQ reaction，不另发一条文字。 |

- 正常及策略选中的主动群聊支持三种工具；私聊仅引用/reaction 本轮对话消息，不可 @。定时、日报、戳一戳等合成轮次不授予互动权限；关闭 DSH 时保持原有文字回退。
- 目标只来自本轮实际展示的可信消息快照，包含消息 ID、QQ 号及显示名；同名用户靠 QQ 号区分。正文自称的 ID、历史搜索结果和未展示的被引用消息都不增加权限，不支持跨群、另发私信、任意历史消息或 `@all`。
- 工具 ID 使用规范十进制字符串，不用可能丢精度的 JavaScript 数值。消息 ID 可为非零负数（引用支持）；当前 reaction helper 仅支持正消息 ID，负数会明确拒绝。QQ reaction ID 可用已有例子 `76`（赞）、`124`（OK），其他支持情况及实际显示取决于 QQ/NapCat 版本，API 确认不保证所有客户端都展示。
- 每轮最多 6 个不同动作，其中最多 3 条文字，每条最多 @ 3 人；单条文字不超过配置的正数 `max_reply_chars` 及 4000 字硬上限。超长明确失败，模型应缩短，不会暗中截断或拆包。正文仍受内容策略检查，隐藏控制标记须改用普通 final 流程。
- 已确认发送的工具文字就是回复，不再补发或重复 final；仅 reaction 时可静默结束。`unknown` 或传输失败可能已经生效，该轮停止动作和 final，不自动重试或假报成功。

离线实际 SDK 验证：`python scripts/check_interaction_tools_runtime.py`。使用固定 `0.2.1rc2` SDK、本地假模型、mock OneBot 与临时目录，覆盖实际工具 schema/执行/结果回灌、引用加多人 @、主动/私聊、仅 reaction 空 final，以及后续未授权运行时不暴露工具；不调用真实 QQ 或外部模型。真实 SDK 会把完全无内容块的模型终态记为 `EMPTY_RESPONSE` 错误，仍保留此错误；已确认 reaction 不回滚，也不追加错误聊天。合法的 thinking-only 或空白文字终态可在无可见文字时正常静默完成。

### 身份如何传给 DSH

DSH SDK 的 prompt 接口只有 session id 和消息内容，没有元数据字段。所以 adapter 每轮调用前，把这个 session 的 `scope`（private/group）、QQ 号、群号、群名片写进 `profile.db` 的 `conversations` 表（`bot/conversations.py`），插件按 session id 查这张表拿身份，**不解析 session id**。查不到身份的会话，画像工具会直接报错。
