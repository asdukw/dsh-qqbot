# 角色卡

角色卡统一入库到 SQLite `/var/lib/qqbot/characters.db`，内部一律存为 V3 结构（V1 平铺字段和 V2 的 `chara_card_v2` 都会自动升级）。普通用户在私聊中可浏览已有卡片并选择自己的角色；管理员另可管理共享角色库及群聊角色：

| 命令 | 作用 |
|---|---|
| `/card` | 列出角色卡，`*` 为全局默认；标题显示当前会话角色 |
| `/card search <关键词>` | 搜索名称、昵称、简介、性格、场景、标签、作者；空格分词按 AND 处理 |
| `/card install <url\|路径>` | 安装 JSON / PNG 卡，支持 `http(s)://`、`file://` 和服务器绝对路径 |
| `/card install`（附图片） | 把管理员发送的 PNG 卡图片直接安装 |
| `/card use <id\|名称>` | 仅切当前会话：预告 → 新角色 → 原卡开场白；其他群/私聊不变 |
| `/card show <id\|名称>` | 查看标签、别名、作者、简介和世界书条目数；来源与安装者仅管理员可见 |
| `/card delete <id\|名称>` | 从库中删除（默认、绑定或切换任务引用的卡不可删除） |
| `/card alias` | 查看当前卡的名称与别名 |
| `/card alias add <名称>` | 添加别名：群里直接叫它（至少 2 个字）也会被当成在找它 |
| `/card alias remove <名称>` | 删除别名 |

普通用户私聊可用 `/card`（或 `/cards`）、`list/ls`、`search/find`、`show/info`、`use/switch`、`help/?`，切换目标支持 ID、名称或已有别名。安装（`install/add`）、删除（`delete/rm/remove`）和别名管理（`alias/aliases/nick`，含查询）仍仅管理员可用。切卡固定作用于发送者本人的私聊，不修改全局默认，也不影响他人的私聊或任何群。所有已安装角色均可供私聊选择。

私聊选角示例：

```text
/card
/card use 2
/story start
```

剧情需管理员先开启；换卡不会删除原角色存档，切回后 `/story continue` 恢复原剧情。切卡任务执行时会再次校验操作者与目标会话，投递未知仍需管理员检查和人工恢复，不提供普通用户恢复入口。

### 管理员自然语言操作（QQ）

启用 DSH 并安装 `card-tools.mjs` 插件后，管理员可在私聊或正常被叫到的群聊中直接说：

- 「看看库里有哪些角色卡」「在库里找图书管理员角色」「介绍一下角色卡 2」
- 「去网上找一张温柔的图书管理员角色卡，下载到库里」
- 「下载第 2 张」「把刚才第二张装上」
- 「切换到角色卡 2」「切换到刚安装的角色」

`/card search` 仍只搜索本地库；在线搜索使用现有 DSH web provider，返回实际来源页和下载候选。**只搜索不会安装，安装不会自动切卡**；明确要求下载且只有一个候选时可直接安装，多候选请回复「下载第 N 张」。候选绑定同一管理员和同一 QQ 会话，10 分钟失效，新搜索替换旧编号；不将剧情裸数字当安装确认。删除、别名管理仍使用管理员 `/card` 命令。

支持公开 JSON/PNG 直链，以及静态 HTML 页面中的实际下载链接或直接嵌入的卡 JSON（包括能在公开页面找到下载链接的 Character Tavern 卡）。需要登录、依赖执行页面脚本或没有真实下载入口的来源会明确失败，不猜测站点 API/CDN 地址。安装前严格验证卡结构、大小与公网 HTTPS 目标，重复卡按指纹去重。无法自动识别某来源时仍可由管理员显式 `/card install <url>` 手动导入。

语义操作只对真实管理员消息开放，普通用户仍用私聊 `/card` 选角。权限不来自角色卡、网页或模型自报身份。首版每个管理员聊天轮启动一个独立 DSH runtime 传递短期授权 nonce，沿用同一 session 历史，但增加一些启动开销。DSH 关闭时提示改用 `/card`，不假报执行。工具切卡只返回「已受理」，当前文本回复所有分片获得发送回执、释放会话锁后才排队切换；失败或取消不切卡，已经入库的卡不会因此回滚。

本地验证：`python scripts/check_card_tools_runtime.py` 使用固定 SDK、临时库及本地假模型/搜索 fixture，不调用 QQ 或外部模型。

命令行等价操作：

```bash
M="sudo -u qqbot /opt/qqbot/bot/venv/bin/python /opt/qqbot/bot/main.py"

$M --list-cards
$M --search-cards 图书
$M --install-card https://example.com/card.png
$M --use-card 2 --conversation group:123456
$M --switch-status <任务ID>
$M --add-card-alias 肥鱼
$M --remove-card-alias 肥鱼
```

- 按内容指纹去重：同一张卡重复安装会返回已有记录，不会产生副本；
- 别名按卡保存（`cards.aliases`），和卡片自带的 `name` / `nickname` 一起参与「叫名字」判定；单字别名会被忽略；
- 下载上限 12 MB；只接受 PNG 或 JSON，PNG 依次查找 `ccv3`、`chara` 的 `tEXt` / `iTXt` 块；
- 卡里的 `description` / `personality` / `scenario` / `mes_example` / `system_prompt` 会渲染成 DSH 的系统提示词；
- 每个会话独立绑定卡片版本，角色和世界书经 agent-scoped prompt 注入，不再共享 `memory/lore.md`；
- 局部切卡不重启 DSH runtime；仅目标会话开启新 generation，并隔离旧人设的自动历史/recall。旧档案和用户画像不删除；
- 安装只入库，不广播；CLI 切换必须显式 `--conversation group:<id>` 或 `private:<id>`，可重复参数向指定会话 fanout；
- 同卡重复切换不重复开场。超时或发送中断记为投递未知，不自动重发；使用 `--switch-status` 检查回执，人工确认后才能继续（见运维文档）；
- **升级兼容**：库为空时自动导入 `[cards] bootstrap`（默认 `/etc/qqbot/character.json`）。未被绑定/切换任务引用的默认 bootstrap 卡仍可热加载；被引用的版本保持不变，需要安装新版本再显式切换。
- 仓库自带一张社区整理的示例卡 [`cards/dafeiyu.json`](../../cards/dafeiyu.json)（「大肥鱼」，DeepSeek 二创鲸鱼娘）；安装脚本会把它放到 `/opt/qqbot/cards/`，用 `--install-card` 或 `/card install` 入库。
