# 上下文与压缩

- **上下文长度**来自模型注册表的 `context_window`：付费 Flash 是 1M，free 是 200k。OpenCode 的 `/models` 不返回 context length，所以必须显式登记。模型不需要在 prompt 里被告知上下文长度；DSH 的 token meter/compaction 直接读 route 元数据。
- `DSH_CONTEXT_WINDOW` 环境变量只用于直连 DeepSeek adapter 的兜底，和本项目的 `llm-pi-ai` route 无关。
- `compaction-basic` 默认在 80% 压力时自动压缩。本项目显式配置为：

```yaml
thresholdRatio: 0.8        # 目标 80%
headroomTokens: 16384      # 额外预留
retainRatio: 0.16          # 压缩后保留约 16% 的最近上下文
auto: true
```

- 实际触发点 = `min(0.8 × contextWindow, contextWindow − 输出预留 − headroomTokens)`。显式设置 `max_output_tokens` 时用它作为输出预留；默认 `0` 时交给 DSH/提供商默认。1M / 200k 窗口按 80% 阈值约为 800k / 160k。
- 压缩会把较旧的历史总结成摘要，保留最近的上下文；完整 session 仍以 JSONL 存在 `/var/lib/qqbot/dsh-home/sessions`。
- 摘要默认使用同一个 provider/model；需要的话可以在 `compaction-basic` 里用 `summarizationProvider` / `summarizationModel` 单独指定。
- 非 0 的 `max_output_tokens` 是单次输出上限，也会影响压缩时的输出预留；`0` 表示使用提供商默认。
