# 视频链接解析

DSH 的 `video_resolve` 工具接受一个 `source`（BV/AV、视频 URL 或含一个链接的分享文案）和可选 `part`。B 站支持普通视频、`b23.tv` 短链和指定分 P；默认仅第一 P，不展开合集。抖音支持单视频页面和 `v.douyin.com` 短链，属于实验功能，默认关闭；图集、直播、番剧及原生 QQ 视频附件不在本期范围内。

返回统一 `schema_version: 1` 结果：平台/内容 ID、规范网页地址、标题、作者、简介、时长、封面、选中分 P、最多 12 项音视频资源描述和警告。**`video_resolve` 不下载或发送；需要解析并发送时调用 `video_send`（见下文）。两者均不提供播放直链、转写或视频理解；元数据不代表模型看过视频。** 字幕未查询时为 `unknown`，不把弹幕当字幕。

配置位于 `config.toml` 的 `[video]`，旧配置缺少此节也能运行：

```toml
[video]
enabled = true
bilibili_enabled = true
douyin_enabled = false
timeout = 30
concurrency = 2
calls_per_turn = 3
cache_seconds = 300
cache_entries = 128
bilibili_cookies = ""
douyin_cookies = ""
```

Cookie 可通过管理面板的“系统 → 视频凭据”保存，或沿用运维指定的平台专属 Netscape 文件；凭据位于 workspace 外。程序不读取浏览器 Cookie、不自动登录、不写回 legacy 文件。不要把 Cookie 发进聊天。抖音可能需要新鲜 Cookie（不一定需要已登录账号）；B 站 ECS 出口也可能遭风控，解析器支持不等于部署环境可用。

失败返回 `status: "error"` 和 `error.code/message`：例如 `INVALID_SOURCE`、`UNSUPPORTED_SOURCE`、`AUTH_REQUIRED`、`CREDENTIALS_REQUIRED`、`CREDENTIALS_INVALID`、`ACCESS_RESTRICTED`、`RATE_LIMITED`、`UPSTREAM_BLOCKED`、`NOT_FOUND`、`TIMEOUT`、`EXTRACTOR_BROKEN`、`BACKEND_UNAVAILABLE`、`LIMIT_EXCEEDED`、`BUSY`。不能可靠区分凭据失效和平台风控时不猜测原因，也不尝试绕过。

工具仅对进入普通回复流程的真实用户消息开放；不自动抓取所有群消息，不给定时/主动/合成消息授权，DSH 关闭时不提供该工具。视频权限与管理员角色工具分离。首版复用单轮独立 DSH runtime，因而每个视频启用的聊天轮次都有运行时重启开销，但磁盘会话历史保留。可用 `enabled = false` 关闭。

后端固定 `yt-dlp==2026.10.26`；升级须同时更新版本校验、通过网络/提取器回归测试并在实际部署出口验证，不在运行时自动升级。离线实际 SDK 冒烟测试：

```bash
python scripts/check_video_tools_runtime.py
python -m unittest discover -s tests -t . -p 'test_video*.py' -v
```

冒烟脚本只调用本机假模型和假解析结果；单元测试通过真实固定版提取器处理固定 HTTP 响应，不代表线上平台一定成功。实际平台验证应另行报告，无 Cookie 时如实保留错误，不为测试收集凭据。

### 解析并发送视频

真实用户在当前消息里明确要求“解析/下载/发送”并附一个视频链接或 BV/AV 时，模型应调用 `video_send(source, part?)`，成功后向**同一私聊/群聊**发出真正的 OneBot `video` 消息；发送地址由服务端绑定，模型不能选择收件人或服务器文件。仅发裸链接、讨论、总结、询问是否支持或引用里的命令不自动授权下载；请使用如 `解析并发送 https://b23.tv/...` 的明确请求。含糊或没有本轮来源时返回 `confirmation_required`，需在新请求中附链接。群聊仍须满足现有被 @ /叫名字等回复准入规则。

- B 站解析复用固定版本 yt-dlp，元数据传输使用固定版 curl-cffi 的浏览器兼容 TLS/HTTP；保留域名白名单、公网 DNS pinning、逐跳校验和请求/响应预算，不使用代理或第三方解析站。依赖由 `bot/requirements.txt` 安装；缺失时明确报后端不可用。此兼容传输不保证消除 B 站 HTTP 412，机房出口仍可能被平台拒绝。
- 默认最多 10 分钟、HD（横屏 1280×720 / 竖屏 720×1280，短边≤720、长边≤1280）、累计下载和成品各 64 MiB，每条来源消息只发一个视频；优先选能容纳的 H.264/AAC MP4，B 站 DASH 分轨在本地 stream-copy 合并，不转码。限额不是保证所有 720p/10 分钟视频都能装入 64 MiB；未知/过大时拒绝，不反复重下。直播、图集、分段 manifest、不兼容编码或缺音轨拒绝，不把缺音频的 DASH 当成原视频静音。
- 下载在独立进程中完成，媒体 CDN 有独立白名单，逐跳公共 DNS/IP pinning、TLS 校验、不带登录 Cookie、不让 ffmpeg 联网。元数据查询仍不下载。
- 默认发送总时限 90 秒，同时受本轮 DSH 剩余期限约束，并为最终回答留出时间；发送失败不假装成功。`sent` 仅表示 QQ/OneBot 返回了正数消息回执，不是客户端播放已验证。`unknown` 表示可能已发送，不自动重试；持久化账本也在重启时保留该状态。获取失败是 `acquisition_failed`，不是未知投递。
- 成品和临时输入位于 workspace 外，成品在发送尝试结束后保留 10 分钟供 NapCat 读取；总预算 256 MiB（含输入/输出/faststart 预留及保留成品），单并发、至多三个活动/排队任务。空间不足返回 `STORAGE_LIMIT`，不提前删除仍在保留期的文件。账本最多 10000 行，结束记录 30 天后清理，不保存签名资源 URL。

发送配置追加在 `[video]`（完整示例见 `bot/config.example.toml`）：

```toml
send_enabled = true
media_directory = "/var/lib/qqbot/video-media"
delivery_database = "/var/lib/qqbot/video-deliveries.db"
container_directory = "/app/qqbot-video"
max_send_bytes = 67108864
max_send_duration = 600
send_timeout = 90
ffmpeg = "/usr/bin/ffmpeg"
ffprobe = "/usr/bin/ffprobe"
```

**已有主机必须显式准备依赖和容器挂载**，普通 bot 安装不会隐式 apt 安装或重建 NapCat：

1. 运维确认后安装系统 `ffmpeg`（包含 ffprobe），例如 `apt-get install ffmpeg`；`prepare-host.sh` 的新主机流程已包含此依赖。没有依赖时只读解析仍工作，发送报 `DEPENDENCY_UNAVAILABLE`。
2. host `/var/lib/qqbot/video-media/outbox` 只读挂载到 NapCat `/app/qqbot-video`。新建 `setup-napcat.sh` 已包含此映射；既有实例可在确认 QQ 短暂断线后运行 `bash deploy/napcat/enable-video-mount.sh --apply /opt/qqbot/napcat/compose.yaml`，脚本保留现有配置并做备份，只增加该卷后重建 NapCat，不开启公网文件服务。不要挂整个 `/var/lib/qqbot`。
3. bot 所属用户拥有 staging/outbox，staging 为 0700；outbox 为 0750、成品 0640。当前模板 NapCat 使用容器 root；若自定义 UID/GID，需授予匹配组的读/遍历权限，不改成全员可读。
4. 重建后验证 QQ/OneBot 就绪、容器可读成品路径，再在明确指定的测试私聊/群验证视频消息和实际客户端播放。单元/SDK 测试不会向 QQ 发消息。

媒体 CDN 当前仅支持 B 站 `bilivideo.com/.cn/.net` 和抖音 `douyinvod.com` 家族；遇到其他合法 CDN 先报告不支持，审查、加 fixture 并回归后再扩展，不泛化成任意公网 URL。平台 Cookie/风控限制仍然适用；增加发送能力不会修复所有短链或平台访问失败。


### 视频链接的消息表情回应（Reaction）

收到他人当前文本里的 B 站/抖音单视频链接（含 `b23.tv` / `v.douyin.com` 分享短链）时，机器人先在**原消息上添加 QQ“赞”**，再进入原有处理。一条消息多个链接只回应一次；群里未 @ 机器人也会回应，但不会因此改变回复准入、自动下载或赋予视频发送权限。Reaction 只是“收到链接”，不是解析、下载或发送成功。

在已有 `[video]` 中配置（旧 TOML 默认开启）：

```toml
reaction_enabled = true
reaction_emoji_id = "76"  # QQ 赞；可改为 "124"（OK）等受支持数字 ID
```

表情 ID 须为1–10位非零十进制数字字符串，非法配置加载时会明确报错。Reaction 开关独立于解析/发送及抖音实验开关；可用 `reaction_enabled = false` 单独关闭。仅识别当前普通文本支持的 URL，不为裸 BV/AV、原生视频附件或结构化 QQ JSON 分享卡新增识别。

使用 NapCat `set_msg_emoji_like`，失败/不支持/超时最多等待2秒后继续后续流程，不发失败提示、不自动重试；每进程保存最近256条回应去重记录，最多4项在途调用，繁忙时直接跳过。本地测试验证了 API 参数、处理顺序、去重、失败与取消；真实私聊/群显示效果仍受 NapCat/QQ 支持限制，需单独验收。


### 短链失败与平台风控的区分

短链展开只请求短链及必要的中间短链，取得同平台、合法单视频 `Location` 后就交给解析器，不提前访问一次最终视频网页。所有实际后续请求仍执行原有 HTTPS/域名/DNS/IP 固定检查；指定分 P 和参数冲突规则不变。

HTTP 失败的工具结果保留 `error.stage`（`shortlink` / `metadata` / `extractor`）和 `error.http_status`。例如短链已成功跳转，而后续 B 站元数据请求返回 412，应报告 `UPSTREAM_BLOCKED`、`stage=metadata`、`http_status=412`，不能说成“短链打不开，请换 BV”。平台 API 以 HTTP 200 返回业务错误 `-412` 时只标注 extractor/platform block，不把业务码误充 HTTP 状态。

412 表示平台拒绝当前请求，不足以证明缺少 Cookie；直接 BV/完整链接也可能被拒绝。机器人不应保证换链接或加 Cookie 就能恢复，不反复重试，也不要求用户在聊天中提交 Cookie。真实需要授权时，仍由运维配置 workspace 外的平台专属受限 Cookie 文件。


### 管理面板配置 B站 / 抖音 Cookie

在面板“系统 → 视频凭据”（`#/video-credentials`）分别管理两平台。页面只显示配置状态、来源与更新时间，**不会回显已保存值**；“已配置”仅代表本地已保存，不代表账号已通过上游验证，也不保证解除 HTTP 412。

- 可粘贴浏览器请求中的 `Cookie: name=value; ...` 或纯请求头内容，也可选择 Netscape 格式并粘贴/导入本平台 Cookie 文件。不要导入整个浏览器数据库，不接受 JSON 导出。内容最大64 KiB、最多256条存储记录，只允许选定平台域名。
- 请求头形式按平台固定为HTTPS host-only Cookie：B站www/api主机、抖音www主机；不发送给短链域或媒体CDN。Netscape文件保留合法的平台域/path/expiry范围。
- 默认保存到 `[video] credentials_directory = "/var/lib/qqbot/video-credentials"`，目录0700、平台状态文件0600，由qqbot服务用户管理，原子替换；**是受文件权限保护的明文存储，不是加密保险库**。管理员备份时也应保护这份目录。
- 保存/替换后，后续元数据解析和视频发送自动读取，无需重启。清除会明确停用该平台凭据，不悄悄恢复旧的 `bilibili_cookies` / `douyin_cookies` 运维文件；旧文件不删除。在途worker已经读到的Cookie无法追溯撤回。
- 保存Cookie不会自动启用抖音，也不会启用或改变发送权限。不要把Cookie贴进QQ或本助手聊天，不要在截图中泄漏。

**写入只允许通过本机转发访问**：浏览器使用 `http://127.0.0.1:转发端口`（或localhost/::1），且服务器看到的连接须为loopback。公共HTTP页面只看状态，保存/删除被禁止；界面也不会让你在该页面输入并提交凭据。当前版本不支持仅凭代理 `X-Forwarded-Proto` 认定HTTPS，可信TLS代理接入需单独设计。无需开放任何公网端口。

后端接口：`GET /api/video/credentials` 返回安全状态；`POST /api/video/credentials` 保存 `{platform,format,content}`，`format` 为 `header` 或 `netscape`；`POST /api/video/credentials/delete` 清除 `{platform}`。均需管理员登录，写入另需同源Origin、JSON和本机通道。API不返回凭据、预览、哈希或存储路径。

### 降低平台重复请求

B站不再强制先访问 `/x/web-interface/view`；从目标页内嵌初始数据校验BV/AV、分P和CID，再复用pages列表；可确认属于当前CID且非预览的内嵌DASH数据直接复用，其他情况走提取器正常WBI接口。不读取未消费的章节/字幕/评论，不在平台拦截后轮换接口重试。
