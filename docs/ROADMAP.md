# 路线图

## v0.1 · 流程原型，已完成
短文任务、Codex/DeepSeek/Kimi适配、预算、历史和第欧根尼。三方联调只验证流程，不代表效率证据。

## v0.2 · Codex 主入口与研究后台，MVP 已实现，兼容性验证中
- 模块化 FastAPI/SQLite 与固定项目作用域 MCP stdio 工具。
- Codex 获取项目、已授权只读文件和来源，并单次委派一个执行模型。候选稿在原 Codex 对话复核。
- dashboard 管理授权目录、背景、付费上限、运行事件、候选稿和私评。
- 免费 Crossref 和用户额度限制的 Kimi Search/Fetch。
- 本地测试与 app-server 工具发现已通过。一次第三方模型网关对话没有实际调用工具，按授权停止，没有重试。CLI 前台和桌面端仍需后续验收。

## v0.2 后续验收
以一项真实管理学研究为例，使用真实 PDF、短文和可复查网页，评价研究问题、反例、验证方法、出处、人工修改和失败恢复。用户实际接受后，才讨论是否提升效率。OCR、Office 和写权限不在 MVP。

## v0.3 · Codex 个人级路由与当前会话摘录交接
- 个人级 Codex `AGENTS.md`、Agora Skill 和全局 MCP 注册。
- 全局 MCP bridge 自动启动本机 Agora loopback 服务。
- `source_import` 将 Codex 当前会话已选短摘录转为项目来源，不扩大 Agora 的文件系统权限。
- DSH/Kimi Code/ChatGPT Work 单独记录兼容性，未实测客户端不标为已支持。
- 本地模拟测试不调用 DeepSeek/Kimi API。Codex 自定义端点的有限工具选择测试按本轮授权执行。

## v0.5 · 多步执行与 Codex 管理，已实现并完成基础验证
- DeepSeek/Kimi 在任务级许可和预算内执行多轮工具调用，交付研究成果或代码补丁。
- Codex 创建任务合同、委派一个或两个工作包、检查来源与验收结果，并保留原对话交付。
- 增加任务级预算、事件、来源关联、产物和恢复机制。
- 保留现有 API 适配器。DSH/Kimi Code 不属于此轮实施范围。
- 详细设计见 [PLAN-v0.5](PLAN-v0.5.md)。

## 后续方向
以现实任务反馈确定插件合同、记忆、更多文件格式、数据分析、备份、动态路由和更深的任务管理。采用少量可验证能力，避免为了多 Agent 而重复调度。

## Agora v1 · MVP 已实现，继续演进

Agora v1 的目标是成为 Codex 的统一执行后台和长期记忆层。Codex 负责理解目标、转译委托、听取汇报和最终判断。DeepSeek、Kimi、DSH、Kimi Code、Codex worker 和后续插件在授权工作区内自主完成连续任务。固定工作包格式、单轮单工具和任意的小额调用上限不再作为业务层架构。共享记忆、默认工作区和自然语言工作令的 MVP 已实现，provider registry、任务图和更多客户端列入后续主线。

完整方案见 [Agora v1 工程计划](PLAN-AGORA-v1.md)。

## v0.5 实施与基础联调状态

多步工作包、任务预算、存储迁移、受限工具 Broker、MCP 合同和 Dashboard 已实现。项目路由规则已更新为以 `mission_start` 管理多步任务，并保留单次 `agent_dispatch`。离线、浏览器和真实 provider 验证状态记录在 [VALIDATION.md](VALIDATION.md)。DSH 和 Kimi Code 仍不在当前实现范围内。
