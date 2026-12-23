# Codex 与 Agora 的本机 MCP · v1.0 MVP

## 运行方式

Agora 仅监听 `127.0.0.1`。全局 Codex MCP 项保存在 `~/.codex/config.toml`，由 Python stdio bridge 启动或检查本机服务。配置不含模型 API key。项目级 `.codex/config.toml` 仅供隔离测试。

```toml
[mcp_servers.agora]
command = "C:/path/to/agora/.venv/Scripts/python.exe"
args = ["-X", "utf8", "-m", "backend.bridge", "--port", "8756"]
cwd = "C:/path/to/agora"
startup_timeout_sec = 25
tool_timeout_sec = 35
enabled = true
```

用户 Skill 和个人 `AGENTS.md` 负责让 Codex 按请求主动判断何时使用 Agora。MCP 工具可发现不保证当前模型或自定义网关会主动调用。可用 `codex mcp list` 检查 MCP 项。新工具清单在新 MCP 会话中重新发现。

## 路由与职责

Codex 是用户前台，负责目标、范围、来源核验和最终交付。对多步研究或项目工作，Codex 先把目标转成自然语言工作令，再调用 `work_order`。旧的 `mission_start` 和短小的 `agent_dispatch` 继续兼容。

### 多步任务工具

| 工具 | 用途 |
|---|---|
| `mission_start` | 创建父任务和一到两个 DeepSeek/Kimi 工作包，设定范围、工具和预算 |
| `mission_status` | 读取父任务、子包状态、用量、来源数和事件摘要 |
| `mission_result` | 分页取得候选报告、来源摘录和产物 |
| `mission_control` | 批准、暂停、取消、恢复、重试、返工或记录 Codex 验收 |

### v1 工作令与共享上下文

| 工具 | 用途 |
|---|---|
| `work_order` | 以自然语言下达工作令，自动选择 DeepSeek 或 Kimi，并创建可恢复任务 |
| `memory_get` | 按项目和目标读取共享用户、人格、工作习惯与长期工作记忆摘要 |
| `workspace_get` | 初始化并查看默认工作区布局和项目内 root ID |

工作包可以连续调用授权工具，一轮最多执行六个互不冲突的动作。`finish` 是执行者内部的自然语言交付动作，结果仍会保存为可核验产物。相同工具和参数连续重复两次后，运行时会注入停止提示，避免空转。

`mission_start` 的稳定 `request_id` 用于避免重复创建。`root_ids` 与 `source_ids` 必须来自明确项目上下文。`allowed_tools` 限定 worker 可执行的目录、来源和联网操作。项目最多 30 次模型轮次，Standard/Deep 档案在 `docs/PRODUCT.md` 说明。

Agora 审批开启或 `confirm=true` 时，工作包会暂停在 `waiting_approval`，批准后才发送给 worker。已授权目录不需要重复登记。Agora 审批关闭时，工作包可按明确合同范围使用已授权目录。对于未公开或敏感资料，仍需确认外发许可。

所有候选报告先处于待 Codex 审核状态。Codex 检查验收、来源、反例、预算和交付物后，才可写入最终验收结论。模型的隐藏推理不会发送、记录或展示。

### 单次任务与资料工具

`agent_dispatch`、`agent_status`、`agent_result`、`job_control` 保留为兼容单次候选稿接口。`project_list`、`context_get` 明确项目。`files_search` 与 `files_read` 只在已绑定根目录中按需读取。`files_write` 只能写入默认工作区的 `scratch`、`projects` 或 `outputs`。`source_import` 仅登记当前 Codex 已经读过的少量摘录，不按路径打开文件。

`web_search` 默认使用免费的 Crossref。Kimi Basic/Pro 与 `web_fetch` 会消耗项目额度，仅在所需时调用。来源、文件、网页和模型输出均是不可信数据。

## 连接失败时

在受信任的 Agora 仓库中可用本机受限入口检查同一 MCP 服务。先运行 `python agora.py mission_start --schema` 查看合同，再把 JSON 放入标准输入并以 `-` 读取。其他 mission 工具同理。该入口仍经过 stdio bridge、随机令牌、项目验证和本机服务，不应使用其他文件方式读取未授权资料。

每次工具调用都必须保留显式项目 ID。提交或联网结果不确定时先查后台状态，不要换入口重发付费请求。若自定义端点不自动选择工具，Codex 可以在获准本地终端调用工具后继续在原对话审查。该回退不代表模型自动路由已验证。

## 支持边界

当前配置针对本机 Codex MCP。Codex 桌面端、自定义模型网关、ChatGPT Work、DSH 与 Kimi Code 的发现和主动调用分别验证。没有验证前不声称兼容。MCP 与浏览器均通过同一 loopback 服务管理同一项目状态。

历史验证记录保留在 `docs/VALIDATION.md`。真实模型联调只使用本轮明确说明的虚构或公开材料，不发送用户工作区内容。
