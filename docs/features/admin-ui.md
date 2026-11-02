# Admin UI

面板是 `admin/` 下的 Vite + React + Tailwind 应用，组件按 shadcn/ui 的方式直接放在 `src/components/ui/`，主题为蓝白。页面按内容分组，左侧导航 + hash 路由，每个功能独立成页：

- **仪表盘**：今日消息 / Token、7 / 30 天趋势、订阅异常、最近消息、当前模型与角色卡；
- **对话**：聊天分析（今日发言排行、词云、会话分布）；词云用前端 SVG 螺旋布局，字号 = 覆盖消息数，不依赖额外图表库；
- **自动化**：审批、定时任务、订阅推送；
- **内容**：模型（供应商 → 模型两级管理，可新增、编辑、启停、切换当前模型）、角色卡、音色（菲比 / 流萤，试听与在线切换）、表情库（可删除并屏蔽相似图片）；
- **用量**：Token 用量，支持 7 / 30 / 90 天与按会话筛选；
- **系统**：数据库路径与大小、DSH 路径、面板配置。

Python 端只提供 JSON API 和静态文件：

- 本地构建：`cd admin && npm install && npm run build`；产物在 `admin/dist/`（已随仓库提交，便于纯 Python 部署）。
- 服务端：`bot/panel/server.py（入口 `bot/admin_ui.py` 仅转发）` 默认从 `/opt/qqbot/admin/dist` 提供页面。读取接口：`/api/session`、`/api/login`、`/api/logout`、`/api/overview`、`/api/models`、`/api/cards`（点开单张卡时用 `/api/cards/<id>` 取完整 V3 payload）、`/api/tasks`、`/api/feeds`、`/api/stickers`、`/api/requests`、`/api/system`、`/api/usage`、`/api/fun`、`/api/voice`；`/api/dashboard` 保留为旧版聚合接口。模型页的写入接口（需登录、JSON、同源）：`POST /api/models/providers`、`/api/models/providers/delete`、`/api/models/items`、`/api/models/items/delete`、`/api/models/active`；审批页的写入接口是 `POST /api/requests/action`，表情库的删除接口是 `POST /api/stickers/delete`，音色页用 `POST /api/voice/active` 切换、`POST /api/voice/preview` 试听（同样需要登录、JSON 和同源）。登录仍用 `ADMIN_UI_PASSWORD` + HMAC cookie。
- 配置：`[admin] static_dir`；部署后 `systemctl restart qqbot-admin`。
- 模型、审批、表情库、视频凭据和音色页可写，其余页面只读；每 60 秒自动刷新，右上角「刷新」会立即重拉当前页。API Key 直接在供应商表单里填写，保存在 `models.db`（权限 600）且不会回显。
