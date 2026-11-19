# 配置与模型

## 配置

| 路径 | 用途 |
|---|---|
| `/etc/qqbot/bot.env` | 密钥和运行开关，`640 root:qqbot` |
| `/etc/qqbot/config.toml` | OneBot、LLM、DSH、回复策略、路径 |
| `/var/lib/qqbot/dsh-home/profiles/qqbot/cordis.patch.yml` | DSH profile 的插件选择 |
| `/var/lib/qqbot/characters.db` | 角色卡库（SQLite） |
| `/etc/qqbot/character.json` | 旧版单卡文件，库为空时导入 |
| `/var/lib/qqbot/dsh-workspace/` | 模型可读写的记忆工作区 |

`bot/config.example.toml` 里有完整字段和注释。群聊默认只回复 @ 消息；不想在群里说话时把 `[bot] reply_group_at` 设为 `false`。

## 模型注册表

模型配置统一以 SQLite `/var/lib/qqbot/models.db` 为准，分成供应商和模型两级。

`providers`（连接信息，一个供应商一行）：

| 字段 | 含义 |
|---|---|
| `provider` | 主键，DSH route 名（如 `opencode-go`、`deepseek`） |
| `display_name` | 面板和 DSH 上显示的名字 |
| `api` / `base_url` | 协议和 OpenAI 兼容端点 |
| `api_key` | 面板里直接保存的密钥（DB 文件权限 600） |
| `enabled` | 是否参与渲染；禁用后该供应商的模型都不会写入 DSH route |

`models`（模型，主键 `(provider, model_id)`）：

| 字段 | 含义 |
|---|---|
| `provider` + `model_id` | 所属供应商，以及对应 DSH 的模型 id |
| `display_name` | 展示名 |
| `context_window` | 上下文长度，DSH 的 token meter 和压缩用它 |
| `max_output_tokens` | 单次输出上限；`0`（默认）表示不发送 `max_tokens`，使用提供商/模型默认 |
| `reasoning_effort` | 推理强度，留空表示用模型自己的默认值 |
| `capabilities` | JSON；`reasoning_efforts` 列出该模型接受的推理强度，`input` 声明图片输入 |
| `enabled` | 是否参与渲染 |
| `is_active` | 当前使用的模型，全表只能有一行为 1 |

Admin UI 的「模型」页按供应商 → 模型组织：先添加供应商（可从 OpenCode、DeepSeek、OpenAI、OpenRouter、SiliconFlow、百炼、Moonshot、智谱等预设开始，预设带品牌图标），点进供应商卡片后再添加该供应商的模型。API Key 必须直接在供应商表单里填写；保存后写入 `models.db`（`chmod 600`），面板不回显。修改已保存的 Key 后，机器人在下一轮消息自动重载 DSH。

首次启动写入默认供应商 `opencode-go` 和模型 `opencode-go/deepseek-v4.1-flash`（1M，默认激活）。默认数据只在首次初始化时写入，之后不会覆盖你的修改，删空的模型不会在重启后重新出现。旧版本的库会自动把每行重复的 `api` / `base_url` / `api_key_env` 拆分到 `providers`，并把旧的 `opencode/*` 默认行迁移到 `opencode-go/*`。

启动时机器人读取激活行，把它的 `max_output_tokens`（`0` 时省略）和 `reasoning_effort` 作为请求参数。机器人还会把所有启用的供应商和模型渲染成 DSH `llm-pi-ai` 的 patch（`/var/lib/qqbot/dsh-state/models.patch.json`），通过 SDK 的 `patches` 传给 DSH。数据库里的密钥不会写进 patch。机器人启动 DSH runtime 前把密钥放进一个按供应商生成的 `QQBOT_PK_*` 环境变量，patch 只引用这个名字；DSH 的 credentials 层按请求解析 `apiKeyEnv`。`reasoning_effort` 必须出现在该行的 `capabilities.reasoning_efforts` 里，否则写入时直接拒绝。内置 provider（`opencode` / `opencode-go`）只覆盖 `apiKeyEnv`、`baseURL` 和模型参数，**不写 `api`**，以免替换 DSH 自带的 adapter 包装（OpenCode Go 依赖它加 `x-opencode-session`）。

```bash
M="sudo -u qqbot /opt/qqbot/bot/venv/bin/python /opt/qqbot/bot/main.py"

$M --list-models                                              # 查看，* 为当前模型
$M --use-model opencode-go/deepseek-v4.1-flash                # 切换模型
$M --set-model opencode-go/deepseek-v4.1-flash reasoning_effort=medium max_output_tokens=4096
$M --set-model deepseek/deepseek-chat \
   base_url=https://api.deepseek.com api_key_env=DEEPSEEK_API_KEY \
   context_window=1000000 'capabilities={"reasoning_efforts":["low","high"]}'   # 新增供应商 + 模型
```

`--set-model` 仍兼容旧的 `base_url` / `api` / `api_key_env` 参数：如果供应商不存在会一并创建，已存在则更新该供应商的连接信息（影响它下面的所有模型）。也可以直接在 Admin UI 里操作。

`[llm]` 段只剩 `temperature` / `timeout`，用于 `[dsh] enabled = false` 时的回退客户端；DSH SDK 不开放 temperature。

## Token 用量与熔断

Admin UI 的用量页读取 `/var/lib/qqbot/usage.db`，按自然日、会话和用途汇总。`[usage] daily_token_limit = 0` 表示不限制；设为正整数后，普通回复和主动接话在每轮模型调用前检查该会话当天的累计 token。达到上限后模型回复停止，管理员和命令仍可用；普通对话每天只提示一次，主动接话静默跳过。额度按 Asia/Shanghai 零点重置，账本保留天数由 `retention_days` 控制。
