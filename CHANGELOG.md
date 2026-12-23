# 更新记录

## v1.0 MVP · Agora 统一执行后台

- 增加共享用户、人格、工作习惯、长期工作和项目记忆，按任务相关性注入执行上下文。
- 增加默认工作区及 `inbox`、`projects`、`scratch`、`outputs`、`logs` 布局。
- 增加 `work_order`、`memory_get` 和 `workspace_get` MCP 工具，旧 mission 接口继续兼容。
- 工作包允许一轮内执行多个互不冲突的工具动作，并支持自然语言 `finish` 交付。
- 默认工作区支持受限文本写入，已绑定研究目录继续保持只读。
- 加入重复工具动作保护，避免执行者在空目录或无结果时无意义循环。
- 版本、Dashboard 和工程文档更新为 Agora v1 MVP。

## v0.5 · Codex 管理的多步工作包

- 为 DeepSeek/Kimi 增加受限多轮工具调用、父任务与工作包合同、预算预占、结果产物、事件追踪和重启恢复。
- 增加 `mission_start`、`mission_status`、`mission_result`、`mission_control` MCP 工具，并保留单次 `agent_dispatch`。
- 增加 Dashboard 多步任务摘要、逐项验收状态、产物下载与执行时间线。
- 目录范围沿用用户已绑定的项目根目录和任务 `root_ids`。任务逐轮最多执行一个模型动作，目录批准遵守 Agora 审批设置与任务级 confirm。
- 更新全局与项目 Agora 路由规则，使多步工作由 Codex 定合同并负责最终核验。
- 详细实现与测试结果见 `docs/PLAN-v0.5.md` 和 `docs/VALIDATION.md`。

## v0.4 · 本地项目初始化与额度持久化
- 将每项任务的主模型调用上限扩展到 30，并将项目付费联网额度扩展到 30 次。
- 付费联网额度写入 SQLite，服务重启后仍保留，且在并发请求下原子扣减。
- 支持设置项目研究背景、只读工作区和 DeepSeek/Kimi 调用额度。
- 更新实际使用和验证边界，详见 `docs/VALIDATION.md`。

## v0.3 · Codex 个人级路由与工作区摘录
- 增加个人级 Agora 路由 Skill 和全局 MCP 注册方式。
- MCP bridge 启动时自动确保 loopback 服务运行。
- 增加 `source_import`，以项目来源 ID 登记 Codex 当前会话选定的短摘录、相对路径和行/页定位，不按路径读取文件。
- 记录 DSH 和 Kimi Code 的集成边界。
- ChatGPT Work 指引说明当前 loopback 服务未连接到托管聊天。
- 测试状态见 `docs/VALIDATION.md`。

## v0.2 MVP · 2026-12-20
- 将 Agora 转为 Codex 优先的后台，并配置隔离的项目级 stdio MCP。用户级配置保持不变。
- 增加 13 个强类型、逐项目作用域的工具。支持上下文、单个 Agent 委派、结果读取和状态控制。
- 增加只读 Windows 本地目录授权，支持文件发现、受界片段、行号和 PDF 页码。
- 增加带来源记录的 Crossref 元数据查询，以及默认禁用、逐项目限额的 Kimi Search/Fetch。
- 对所有委派请求实现去重，补充预算、超时及额外费用确认标志。
- 后台改成 Codex 控制台，可见项目、运行、来源、私有评论和预算。隐藏思维链不参与 UI。
- 增加 v2 SQLite 迁移和 MCP SDK/PDF parser 锁定依赖。

## v0.2 规划 · 2026-12-20
- 明确 Codex 原对话为主要入口，Agora 网页为后台控制台。
- 确立只读工作区、可追溯来源、成本核算和第欧根尼权限。

## v0.1 · 2026-12-20
- 建立本机 dashboard、多模型短文流程和既有三方虚构任务。
- 完成本地后端、前端与浏览器交互测试。
