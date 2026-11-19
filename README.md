# DSH QQ Bot

> 一个把 DeepSeek Harness（DSH）接到 QQ 上的聊天机器人。NapCat 负责 QQ 协议，DSH 负责 agent runtime、会话记忆、文件工具和可插拔的画像插件。

项目还处于早期阶段。DSH 本身是 developer preview，当前固定 `0.2.1rc2`，升级可能带来不兼容变更。

## 特性

- **QQ 私聊聊天**，群聊默认只回复 @ 消息（`reply_group_at = false` 可关闭）
- **赛程**：赛程类回答由模型输出 ```schedule JSON，adapter 用 Pydantic 校验后渲染成固定格式（阶段/北京时间/对阵/BO），校验失败不会把半成品发出去；
- **语音回复**：模型在短回复末尾写 `[语音]`，按 provider（edge / StepFun / Fish Audio）合成并发送 QQ 语音；主动接话按 `[voice] probability` 概率转语音。中文音色清单见 [`docs/voices.md`](docs/voices.md)（`scripts/export_fish_voices.py` 可重新导出）；管理面板「音色」页目前上架 菲比 / 流萤，可以试听、在线切换并调整主动接话转语音的概率（默认 25%），bot 下一条语音回复即生效，不需要重启；
- **表情库**：群里别人发的 QQ 表情会自动收藏（按内容去重，重编码副本用 dHash 合并），模型写 `[表情: 语气词]` 按描述挑一张发出；`/sticker` 管理，面板里可以删除，也可以同时屏蔽相似图片；
- **长期记忆**：`memory.db` 的 FTS5 trigram 索引会在回复前检索当前会话的相关历史，作为 `[相关历史]` 注入；
- **订阅转发**：`/sub add <B站UID|空间链接|RSS>` 把 UP 动态或任意 RSS 转到当前群/私聊；B 站直连被机房 IP 风控，默认走可配置的 RSSHub 镜像；
- **戳一戳**：被戳会像被叫到一样回应（8 秒冷却）；群里别人被戳会作为一条上下文 `[戳了戳 某人]` 记下来；
- **定时任务**：管理员直接说「每天早上8点提醒我起床」即可创建，说「把喝水那个删了/暂停」也能管理（模型输出 `[定时: ...]` / `[定时列表|删除|暂停|恢复]`，adapter 解析 + Pydantic 校验）；任务绑定创建时的群/私聊，可显式选 here/private/group；支持 fixed/generate 两种文案（generate 到点按人设现写）；`/task list|delete|pause|resume|run`；
- **每日日报**：每天 24:00 给当天活跃的群发一份趣味总结，包括水王榜、首条/末条、热词、复读现场、今日金句和今日宜忌，再加一段按角色卡口吻写的锐评；私聊可在 `[daily]` 里开关；`/daily [YYYY-MM-DD]` 可手动预览/补发；
- **入群/好友审批**：NapCat 推送的好友请求、群邀请和入群申请会进入管理面板「审批」页；管理员点同意/拒绝后由 bot 通过 OneBot 执行，`approvals.db` 负责去重、状态和失败重试；
- **联网搜索**：DSH 官方的 `web_search` / `web_fetch` 工具；搜索 provider 用免密钥后端（与 OpenCode 自带 websearch 同类），不需要额外 API key；另接入 Exa 公共 MCP，暴露 `mcp__exa__web_search_exa` / `mcp__exa__web_fetch_exa`；
- **角色卡**：SillyTavern Character Card V1 / V2 / V3，支持 `.json` 和 `.png`（读取 `ccv3` → `chara` → `iTXt`）；SQLite 角色库，`/card search/install/use` 热切换
- **DSH session**：每个 QQ 会话一份持久化 JSONL 历史，自动上下文压缩；`session-history` 插件让模型按需读取旧 generation
- **用户画像**：内置 `user-profile` 插件，SQLite 存储，提供 `profile_read` / `profile_write` / `profile_forget`
- **文件记忆**：模型可使用 `read` / `write` / `edit` / `glob` / `grep`，工作目录限定在 `/var/lib/qqbot/dsh-workspace`
- **无 shell**：DSH profile 中禁用了 bash / pwsh / PTY / jobs，只保留文件与搜索工具
- **OneBot 正向 WS**：带 token 鉴权、断线重连、消息去重、长回复自动拆分
- **systemd 常驻**：由 `qqbot.service` 托管，崩溃后自动拉起

## 架构

```
QQ 手机 / 桌面
     │
NapCat (Docker, OneBot 11 WS, 127.0.0.1:3001)
     │
qqbot adapter (Python, systemd)
     │  DeepSeek Harness Python SDK
DSH runtime (custom profile: qqbot)
     ├─ llm-pi-ai  →  OpenCode Zen / DeepSeek / OpenAI-compatible
     ├─ session + compaction（JSONL 持久化）
     ├─ read / write / edit / glob / grep
     └─ user-profile 插件（SQLite）
```

- **adapter 只做渠道层**：连接 NapCat、鉴权/重连、QQ 会话 → DSH `session_id`、私聊/群 @ 策略、长消息拆分。
- **DSH 做 agent 层**：系统提示词、历史、压缩、工具、画像插件。
- 不把 QQ 做成 DSH 插件，是因为 DSH 还在 preview；渠道层放在独立进程里，可以独立升级、重启和排障。

细节见 [`docs/architecture.md`](docs/architecture.md)。

## 全容器安装

不想在宿主机安装 Python/Node，可使用根目录 Docker Compose；首次启动、持久化、更新和隔离测试见 [`docs/containers.md`](docs/containers.md)。

## 快速开始（Ubuntu 24.04+ / Debian 13+，需要 Docker Compose v2）

### 0. 准备

- Linux 主机，1 核 2G 内存起步（内存不够时加 2G swap）
- Docker + Compose
- Python 3.12+
- 一个 QQ 小号（不要用主号）
- 一个 OpenAI-compatible 模型 API key（默认 OpenCode Zen）

```bash
sudo bash deploy/prepare-host.sh --swap
```

如果你在国内，建议给 Docker 配镜像加速：

```bash
sudo bash deploy/prepare-host.sh --mirror https://your.mirror.example
```

### 1. 启动 NapCat 并登录

```bash
sudo bash deploy/napcat/setup-napcat.sh
sudo napcat-qr            # 打印二维码；过期后执行 sudo napcat-qr --fresh
```

用手机 QQ 登录小号并扫码。NapCat 的 `6099`（WebUI）和 `3001`（OneBot WS）只绑定 `127.0.0.1`，**不要暴露到公网**。

### 2. 安装机器人

```bash
sudo bash deploy/install-bot.sh "$PWD"
```

脚本会：

- 创建 `qqbot` 系统用户；
- 安装 Python venv、`deepseek-harness-sdk==0.2.1rc2`、`websockets`、`httpx`；
- 创建 DSH 自定义 profile `qqbot` 和 `user-profile` 插件；
- 安装并启用 systemd 单元 `qqbot.service`；
- 如果 NapCat 已登录，自动把机器人 QQ 号写进 `config.toml`。

### 3. 配置模型 key

```bash
sudoedit /etc/qqbot/bot.env
```

`bot.env` 只放密钥和路径，填 key 即可：

```ini
OPENCODE_API_KEY=sk-...
ADMIN_UI_PASSWORD=换一个只有你知道的密码
```

说明：

- 管理面板的登录密码来自 `ADMIN_UI_PASSWORD`，不设置时面板会拒绝登录；`ADMIN_UI_SECRET` 可选，留空时用密码作为 cookie 的签名密钥。
- 用哪个模型、上下文多长、输出上限、推理强度，全部在[模型注册表](docs/configuration.md#模型注册表)里配置，不再读 `LLM_PROVIDER` / `DSH_MODEL` 等环境变量（旧变量会在启动日志里提示被忽略）。
- 供应商（provider）保存 `api` / `base_url` / `api_key`；每个模型只声明自己属于哪个供应商。API Key 直接在 Admin UI 里填写，保存在 `models.db`（文件权限 600）。
- 默认的 OpenCode 行用 `OPENCODE_API_KEY`。
- OpenCode Go 订阅使用 `https://opencode.ai/zen/go/v1`，请求必须带 `x-opencode-session`。注册表用的是 DSH 内置的 `opencode-go` provider，这个头由 DSH 按会话自动加；注册表只覆盖 `apiKeyEnv`、`baseURL` 和模型参数（context window / effort 等）。
- 想换 provider：在 Admin UI 的「模型」页先添加供应商、再进入供应商添加模型；也可以继续用 `--set-model`（首次带上 `base_url`）新增，再 `--use-model` 切过去。

> `deepseek-v4.1-flash-free` 只能在 OpenCode 客户端内使用；从机器人直接调用会返回 `403 FreeTierError`。机器人请使用付费的 `deepseek-v4.1-flash`，或换一个 provider。

### 4. 启动

```bash
sudo systemctl start qqbot
sudo journalctl -u qqbot -f
```

给小号发一条私聊消息，确认回复。

## 功能文档

- [命令](docs/features/commands.md)
- [管理面板](docs/features/admin-ui.md)
- [每日日报与 Token 审计](docs/features/daily.md)
- [入群/好友审批](docs/features/approvals.md)
- [角色卡](docs/features/cards.md)
- [表情库](docs/features/stickers.md)
- [定时任务](docs/features/tasks.md)
- [记忆与群聊上下文](docs/features/memory.md)
- [关系与剧情](docs/features/story.md)
- [视频链接解析](docs/features/video.md)

## 配置与开发

- [配置与模型注册表](docs/configuration.md)
- [上下文与压缩](docs/features/context.md)
- [安全](docs/security.md)
- [开发与门禁](docs/development.md)
- [文档索引](docs/README.md)

## 运维与排障

服务单元、路径、日志、备份/恢复和常见故障的处理步骤见 [`docs/ops.md`](docs/ops.md)。日常检查用这三条命令：

```bash
systemctl status qqbot qqbot-admin          # 主进程和面板
journalctl -u qqbot -f                      # 主进程日志
sudo -u qqbot /opt/qqbot/bot/venv/bin/python /opt/qqbot/bot/main.py --check-onebot
```

## Roadmap

定位是社交娱乐型 QQ bot，功能不会很多。已经做完的语音、主动接话、长期记忆不再列出，接下来可能做：

- **群聊小游戏**：猜数字 / 成语接龙 / 海龟汤，状态按群隔离，输赢接到剧情关系；
- **记忆检索优化**：剧情已有结构化事件和承诺，后续改进超长路线摘要与相关性检索；
- **运维可观测性**：面板里查看最近日志和任务/订阅的失败趋势，减少登录服务器排障。

## License

MIT
