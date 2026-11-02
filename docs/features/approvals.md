# 入群/好友审批

NapCat 实现的是 OneBot 11，好友请求和群请求都会以 `post_type=request` 事件推给 adapter：

| 事件 | OneBot 字段 | 页面类型 |
|---|---|---|
| 好友请求 | `request_type=friend`，`user_id` / `comment` / `flag` | 好友请求 |
| 邀请 bot 入群 | `request_type=group`，`sub_type=invite`，`group_id` / `user_id` / `flag` | 群邀请 |
| 申请加入群 | `request_type=group`，`sub_type=add`，`group_id` / `user_id` / `comment` / `flag` | 入群申请 |

- adapter 解析后写入 `approvals.db`，按 `(kind, flag)` 去重；重复推送不会产生多条记录。
- 管理面板「审批」页列出待处理 / 全部请求，显示申请人、群、验证消息、状态和执行错误。
- 点「同意」/「拒绝」只是把决定写成 `queued`；bot 进程里的 worker 每 `[approvals] check_seconds`（默认 3 秒）通过现有 OneBot WS 调用 `set_friend_add_request` / `set_group_add_request`，成功后标记 `approved` / `rejected`，失败标记 `failed`（可重试）。这样 Admin UI 不需要额外的 NapCat 端口或 token。
- 状态：`pending` → `queued` → `executing` → `approved` / `rejected` / `failed`。bot 重启时会把中断的 `executing` 重新排队。
- 配置：`[approvals] enabled`、`database`、`check_seconds`；事件本身不需要改 NapCat 配置。
