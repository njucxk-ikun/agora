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

## 后续方向
以现实任务反馈确定插件合同、记忆、更多文件格式、数据分析、备份、动态路由和更深的任务管理。采用少量可验证能力，避免为了多 Agent 而重复调度。
