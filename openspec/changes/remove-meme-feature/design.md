# Design

## Context

梗图的接入点集中在最终回复链路（`bot/app.py:_send_reply`）和交互文本清洗（`bot/interaction/interaction_service.py:_reject_markers`）。当前顺序是：

```
schedule -> 定时任务 -> 隐藏标记解析（梗图 / 语音 / 表情）-> 语音发送
        -> 文字发送 -> 梗图发送 -> 表情回退
```

`_send_reply` 用 `meme_sent` 决定是否还发 `[表情: ...]`；`_visible_reply` 和交互服务的拒绝列表也各自引用 `extract_meme_marker`。配置层由 `MemeSection` 和 `[meme]` 段驱动，渲染输出到 `[meme] directory`（默认 `/var/lib/qqbot/memes`）。

配置加载器只读取已知 section（`_section(table, name)` 找不到就返回空字典），没有未知键校验，因此删掉 `meme` 的读取逻辑后，旧 `config.toml` 里的 `[meme]` 会被静默忽略。

## Goals / Non-Goals

**Goals:**

- 删除梗图的解析、渲染、提示、配置、测试和文档，不残留行为分支。
- 保持语音与表情库的行为不变；表情回退不再依赖梗图是否发送成功。
- 旧配置继续可启动，线上历史文件不被程序触碰。

**Non-Goals:**

- 不提供梗图的替代功能，也不把渲染能力迁移到表情库。
- 不新增数据迁移脚本或自动清理脚本。
- 不改管理面板「表情库」页面；它的副标题「梗图素材」指的是贴纸库。
- 不改 DSH profile、工具路由或依赖列表。

## Decisions

### 1. 彻底删除，不保留 legacy marker 剥离

模型提示里不再出现 `[梗图: ...]`，新回合不应再产生该标记；保留一个只剥离不发送的分支等于留下死概念。代价是老 DSH session 历史里可能残留旧的提示文本，模型偶尔照抄时会看到可见的 `[梗图: ...]`。这与 spec 中「按普通文本处理」一致，运维可对受影响会话执行 `/reset`。

替代方案：在 `_visible_reply` 保留四行正则剥离。被否，因为它会让「功能已删除」与代码状态不一致，而且无法阻止模型生成其他已删除标记。

### 2. 直接删除 `MemeSection`，不做兼容读取

`MemeSection`、`AppConfig.meme`、`load_config` 里的解析和构造参数一并删除；`config.example.toml` 删除 `[meme]`。旧配置里的段被忽略，不需要迁移或警告。替代方案是保留一个禁用状态的配置对象，但那会让配置示例和实际功能继续错位。

### 3. 交互服务不再把梗图当作控制标记

`_reject_markers` 移除 `extract_meme_marker`。`[梗图: ...]` 在工具输出和最终回复中都按普通文本处理，行为一致。替代方案是继续拒绝，但它已经不是控制标记，继续拒绝只会制造一个无对应功能的特殊规则。

### 4. 表情回退改为无条件尝试

删除 `meme_sent` 变量；`_send_reply` 在存在 `[表情: ...]` 时直接调用 `_send_sticker`。这既删除分支，也修正了原来「发过梗图就吞掉表情」的耦合。

### 5. 保留 Pillow 和 `/var/lib/qqbot/memes`

Pillow 仍被表情库缩放、dHash 和视频封面使用，不能从 `requirements.txt` 删除。历史梗图文件属于运维数据，程序不自动删除；在 `docs/ops.md` 写明可手动 `rm -rf /var/lib/qqbot/memes`。

## Risks / Trade-offs

- **旧 session 历史诱导模型继续输出 `[梗图]`** → 新提示不再包含该指令；必要时 `/reset` 归档会话。可见文本是该决策的预期结果。
- **删除时漏掉引用** → 任务最后执行仓库级 grep（排除 `openspec/changes/`、`.venv`、`node_modules`），确认只剩本次文档的删除说明。
- **`_send_reply` 改动影响语音/表情顺序** → 现有 `tests/interaction` 与 `tests/media` 覆盖两条链路，按门禁全量跑。
- **删除分享用日志用例时丢失覆盖** → `tests/test_logging.py` 的用例改为只验证贴纸日志仍不泄露文本，不降低该断言。

## Migration Plan

1. 部署新代码；无需数据库或配置迁移。
2. 旧 `config.toml` 的 `[meme]` 段可保留，启动时被忽略；确认无误后可从配置中删除。
3. 可选：管理员确认不再需要历史图片后，手动删除 `/var/lib/qqbot/memes/`。
4. 回滚：恢复上一版本代码即可恢复功能；只要未手动删除，历史图片仍在。
