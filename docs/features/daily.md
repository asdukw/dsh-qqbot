# 每日日报与 Token 审计

## Token 审计与今日趣味数据

- `usage.db` 记录每次模型调用的非缓存输入、缓存输入和输出：DSH 的每个 assistant step、compaction summary，以及图片描述、表情打标、任务解析/文案等 thin client 调用。
- Admin UI 的「Token 用量」支持 7/30/90 天和按群聊/好友筛选，展示缓存命中率、按用途、按 session 的排行。
- `memory.db` 的 `chat_events` 记录每条群聊/私聊入站消息；Admin UI 的「今日发言排行」「今日词云」按当天数据生成。词云先用 jieba 词性标注，只保留名词、动词、形容词、成语和英文，丢弃代词、连词、介词、数词、量词、语气词等；再排除成员昵称、停用词和纯语气词。`count` 是「提到该词的消息数」而不是原始词频，同一条消息里重复只算一次；长区间用 `ROW_NUMBER()` 均匀抽样（最多 2000 条），并默认过滤只出现一次的词。未安装 jieba 时回退到正则分词 + 停用词。
- 配置在 `[usage]`：`database`、`retention_days`、`event_retention_days`。

## 每日日报

每天 00:00（`[daily] hour/minute`，Asia/Shanghai）给「前一天有消息的会话」发一份日报；默认只发群，`private = true` 时私聊也发。

- **统计是确定性的**：消息数、参与人数、活跃度星级、发言排行（水王/亚军/季军）、首条与末条、热词（按覆盖消息数，jieba/正则）、复读现场（同一句话由至少两个人连续刷 ≥ `min_repeat` 次）、随机金句、bot 自己的回复数、按日期和会话固定种子的「今日宜/忌」。
- **锐评可选**：一次 thin client 调用，把统计和聊天节选交给当前模型，按角色卡口吻写 2-4 句；失败或超时就只发统计块，不影响日报本身。调用记录在 `usage.db`（purpose `daily_summary`）。
- **不污染会话**：日报走 OneBot 直接发送，不写入 DSH session / `messages` 历史，也不进入模型上下文。
- **去重与补发**：`daily.db` 记录每个 `(会话, 日期)` 的状态（`sent` / `skipped` / `failed`）；重启后在 `max_late_hours`（默认 6 小时）内会自动补发，已发送的不会重复。少于 `min_messages` 的会话标记为 skipped，不发日报。
- **配置**：`database`、`enabled`、`hour`、`minute`、`groups`（空 = 所有群）、`private`、`min_messages`、`max_late_hours`、`check_seconds`、`sample_chars`、`max_chars`、`max_attempts`、`min_repeat`、`prompt`（追加的风格提示）。
- **手动**：管理员在任意群/私聊发 `/daily` 生成昨天的日报，或 `/daily 2026-10-24` 指定日期。手动生成会忽略 `min_messages`。
