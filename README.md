# Agora · Codex 研究后台

Agora 是面向个人 Windows 用户的本机研究后台。Codex 当前对话承担计划、判断与最终交付。Agora 提供项目简介、逐项目授权的只读资料、可核查来源、按需 DeepSeek/Kimi 委派和状态面板。网页不替代 Codex 聊天。

- [v0.2 计划与验收](docs/PLAN-v0.2.md)
- [Codex/DSH/Kimi Code 集成状态](docs/CLIENT-INTEGRATION.md)
- [ChatGPT Work 使用边界](docs/CHATGPT-WORK-SETUP.md)
- [Skill 参考与许可](docs/ATTRIBUTIONS.md)
- [本机 MCP 连接方式、工具和上限](docs/MCP.md)
- [产品目标](docs/PRODUCT.md)
- [架构](docs/ARCHITECTURE.md)
- [路线图](docs/ROADMAP.md)
- [安全边界与未完成项](docs/SECURITY.md)
- [验证记录](docs/VALIDATION.md)

## 开始使用

1. 安装需要的 Python、Node 和 Codex CLI 后，运行 `setup.cmd`。它安装锁定的 Python 依赖并生成前端。
2. 运行 `start.cmd`，只监听 `127.0.0.1:8756`。
3. 将 Agora 注册为 Codex 个人级 MCP 后，可在其他项目目录下的 Codex CLI 会话中发现。运行 `codex mcp list` 检查连接。新对话会读取个人级 Agora 路由规则。项目启动器 `codex-agora.cmd` 仍可作隔离排错入口。完整说明见 [MCP 连接](docs/MCP.md)。
4. 在 dashboard 选一个项目并手动授权研究目录。先用 `context_get` 获取项目 ID 和根目录 ID。
5. 提问题时，Codex 先判断直接回答是否足够。文件任务只读取选择片段。联网可先使用免费 Crossref。Kimi Search/Fetch 默认禁用。
6. 确有必要委派时，再向用户说明执行模型、目标、所选资料、输入内容与费用风险。当前候选稿要回到原 Codex 对话中核对。

主模型预算按单项任务计数，最多 30 次。Kimi Search/Fetch 是项目级付费额度，最高 30 次，按付费请求尝试扣减并保存在本机数据库。DeepSeek 可作为模型执行者，当前版本的公开网页搜索和抓取由 Kimi 工具提供。

`data/agora.sqlite`、密钥和 `.codex/config.toml` 均在 Git 忽略范围。密钥沿用已有的 `key` 文件与进程环境变量。数据库默认明文且依赖本机 Windows 账户保护，定期手动备份整个 data 目录前请停止 Agora。

MCP 固定暴露 14 个工具。除项目枚举外，所有研究操作明确指定项目。工具不提供一般终端或未授权文件访问。工作区摘录登记只收 Codex 已选中的短内容，不按路径读取文件。搜索、文件内容、候选稿都是不可信材料。不会生成或显示模型隐藏思维链，只呈现任务状态、可见回答和来源。

本机 MCP 工具协议已通过 CLI app-server 验证。第三方模型网关未能在获批的一次 Codex 对话中自动调用工具。请查看验证记录，不要把本机传输通过误当作研究对话已自动集成，也不要据此主张效率提升。
