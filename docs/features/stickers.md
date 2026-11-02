# 表情库

群里别人发的 QQ 表情会自动收藏，模型也能按语境挑一张发出去（回复末尾写 `[表情: 语气词]`）。管理员命令：

| 命令 | 作用 |
|---|---|
| `/sticker` | 列出最近收藏的表情包（群里收到的表情会自动入库） |
| `/sticker search <关键词>` | 按描述/标签/来源搜索 |
| `/sticker add`（附图） | 把管理员发的图片收藏进表情库 |
| `/sticker import` | 导入 QQ 账号里的收藏表情 |
| `/sticker delete <id> [block]` / `ban` / `unban` | 删除或禁用/恢复；带 `block` 删除时会屏蔽相似图片 |
| `/sticker stats` | 数量与占用空间 |
| `/sticker tag <id> <描述> [标签,标签]` | 手动补描述/标签，发送时按语境挑 |
| `/sticker send <id>` | 手动发一张，验证发送链路 |

入库先按 SHA1 精确去重，再用 64-bit dHash 近似判重：重编码或轻微压缩的同图会复用已有记录。

删除表情时，如果选择「同时屏蔽相似图片」（命令里带 `block`），会把这张图的 64-bit dHash 写入 `sticker_blocks`，并删除库里所有 Hamming 距离 ≤ `[stickers] phash_distance` 的同类图片。以后群聊里再收到相似图片会直接拒绝入库。Admin UI 的表情详情页也有「删除表情」按钮，默认勾选该选项。
