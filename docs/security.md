# 安全

- **QQ 账号风险**：NapCat 是第三方 NTQQ 客户端，可能触发风控甚至封禁；请使用小号。
- **不要暴露端口**：NapCat WebUI 和 OneBot WS 只绑 `127.0.0.1`。需要远程看 WebUI 时用 SSH 隧道，不要把端口改成 `0.0.0.0`。
- **无 shell**：DSH profile 禁用了 bash / pwsh / PTY；文件工具限制在 workspace，systemd 还有 `ProtectSystem=strict` 和 `ReadWritePaths=/var/lib/qqbot`。
- **数据外发**：聊天内容、工具结果和画像会发给模型提供商；不要把密钥、隐私文件放进 workspace。
- **DSH preview**：插件 API 可能变化，升级前先看 release notes；本项目固定 `0.2.1rc2`。

部署安全说明见 [SECURITY.md](../SECURITY.md)。
