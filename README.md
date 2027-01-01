# Agora · Codex 统一执行后台

Agora v1.3.0 是面向个人 Windows 用户的本机执行后台和长期记忆层。Codex 当前对话承担目标理解、主控转译、最终判断与交付。DeepSeek、Kimi 和本机 Codex CLI 都可作为工作包执行者，在授权范围内使用工具并提交成果。网页不替代 Codex 聊天。

- [v0.2 计划与验收](docs/PLAN-v0.2.md)
- [v0.5 多步执行与 Codex 管理工程计划](docs/PLAN-v0.5.md)
- [Codex/DSH/Kimi Code 集成状态](docs/CLIENT-INTEGRATION.md)
- [ChatGPT Work 使用边界](docs/CHATGPT-WORK-SETUP.md)
- [Skill 参考与许可](docs/ATTRIBUTIONS.md)
- [本机 MCP 连接方式、工具和上限](docs/MCP.md)
- [产品目标](docs/PRODUCT.md)
- [架构](docs/ARCHITECTURE.md)
- [路线图](docs/ROADMAP.md)
- [安全边界与未完成项](docs/SECURITY.md)
- [验证记录](docs/VALIDATION.md)
- [Agora v1 工程计划](docs/PLAN-AGORA-v1.md)

## v1.3.0 使用要点

在后台逐包答复，执行者可看到本包历次问答。提交多个文件时，整批登记成功才可验收。部分取消后可以下载已交付的文件，继续修改请另建任务。网页可复制验收请求，最终验收由 Codex 完成。

[更新记录](CHANGELOG.md) · [版本发布与同步](docs/RELEASE.md)

## 开始使用

1. 安装需要的 Python、Node 和 Codex CLI 后，运行 `setup.cmd`。它安装锁定的 Python 依赖并生成前端。
2. 运行 `start.cmd`，只监听 `127.0.0.1:8756`。
3. 按 [MCP 指南](docs/MCP.md) 将 Agora 注册为 Codex 个人级 MCP，供其他项目目录下的会话发现。运行 `codex mcp list` 检查连接。新对话会读取个人级 Agora 路由规则。项目启动器 `codex-agora.cmd` 仍可作隔离排错入口。完整说明见 [MCP 连接](docs/MCP.md)。
4. 在 Dashboard 选一个项目。仅当目录尚未绑定时才授权根目录。用 `project_list` 和 `context_get` 获取项目 ID 与根目录 ID。
5. 提问题时，Codex 先判断直接回答是否足够。文件任务只读取选择片段。联网可先使用免费 Crossref。Kimi Search/Fetch 默认禁用。
6. 复杂工作使用自然语言 `work_order`。旧的 `mission_start` 和 `agent_dispatch` 继续兼容。Codex 检查来源、验收和产物后，在当前对话交付。

Agora 不给新任务预设模型轮数、输入输出 token、执行时长或产物大小额度。单报告工作令用 `work_order`，需要显式预算或多个文件时用 `mission_start` 的 `budget` 和 `deliverables`。provider 的模型能力、账户限额和付费网页项目许可仍然生效。Kimi Search/Fetch 是单独的项目级付费额度，默认由用户设置，按请求尝试扣减并保存在本机数据库。代码类工作令优先选择可用的 Codex CLI，它使用本机配置的模型线路，可能由第三方另行计费。

`data/agora.sqlite`、密钥和 `.codex/config.toml` 均在 Git 忽略范围。密钥沿用已有的 `key` 文件与进程环境变量。数据库默认明文且依赖本机 Windows 账户保护，定期手动备份整个 data 目录前请停止 Agora。

MCP 当前暴露 22 个工具。新增 `work_order`、`memory_get`、`workspace_get` 和 `files_write`。工作包可以连续使用多个工具，并以自然语言 `finish` 交付报告。默认工作区的 `scratch`、`projects` 和 `outputs` 允许写入，已经绑定的研究源目录仍保持只读。除项目枚举外，所有研究操作明确指定项目。工具不提供一般终端或未授权文件访问。搜索、文件内容、候选稿和共享记忆都是不可信材料。不会生成或显示模型隐藏思维链，只呈现任务状态、可见回答和来源。

本机 MCP 工具协议已通过 CLI app-server 验证。第三方模型网关未能在获批的一次 Codex 对话中自动调用工具。请查看验证记录，不要把本机传输通过误当作研究对话已自动集成，也不要据此主张效率提升。

## Agora v1 工作令

Agora v1 支持由 Codex 管理的自然语言工作令。Codex 先理解目标、权限边界和验收条件，再由执行者在有限工具范围内连续完成查找、读取、写入、分析和报告。执行者可以一轮内处理多个互不冲突的工具动作，也可以使用自然语言 `finish` 交付报告。任务记录显示在 Dashboard 的工作任务区域。Codex 检查报告和产物后在原对话交付。

主要 MCP 入口为 `work_order`、`mission_status`、`mission_result` 和 `mission_control`。旧的 `mission_start` 与 `agent_dispatch` 继续兼容。详细路由见 [个人 Agora Skill](.agents/skills/agora-router/SKILL.md)，工程边界见 [产品说明](docs/PRODUCT.md) 和 [MCP 指南](docs/MCP.md)。

已有项目目录授权后，Codex 可将对应 root ID 放入任务合同。Agora 审批关闭时无需为每个任务重新登记目录。敏感或未公开资料的外发许可仍需按项目约定处理。

共享记忆位于 `memory/`，包括 `user.md`、`persona.md`、`workstyle.md`、`long_term.md` 和项目记忆。文件由本机主控按需读取，不自动注入执行者。需要的背景由 Codex 在工作令中筛选并明确提供。
