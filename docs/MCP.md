# Codex 与 Agora 的本机 MCP · v1.0 MVP

## 运行方式

Agora 仅监听 `127.0.0.1`。全局 Codex MCP 项保存在 `~/.codex/config.toml`。Python stdio bridge 检查服务并在需要时请求 Windows WMI 启动固定的 `run.py` 命令。这样后台服务不属于 MCP stdio 客户端的 Job Object，关闭 Codex MCP 进程后服务仍可供本机浏览器使用。MCP 配置不含模型 API key。项目级 `.codex/config.toml` 仅供隔离测试。

```toml
[mcp_servers.agora]
command = "F:\\Agora\\.venv\\Scripts\\python.exe"
args = ["-X", "utf8", "-m", "backend.bridge", "--port", "8756"]
cwd = "F:\\Agora"
startup_timeout_sec = 35
tool_timeout_sec = 60
enabled = true
```

启动路径最多等待服务就绪 20 秒，身份 health 检查最多等待 2 秒，单个 loopback 工具请求最多等待 30 秒。MCP 工具总超时设为 60 秒，覆盖服务冷启动、health 与请求时间并留出客户端调度余量。请求超时仍表示结果未知，bridge 不会自动重发。

Windows 后台通过系统 WMI 进程启动接口创建，命令固定为当前 Agora 虚拟环境 Python 执行 `run.py --port <端口>`。它不接受模型传入的命令或路径，不请求提权。只传递系统运行变量、Python 运行变量和 DeepSeek/Kimi 的环境变量。密钥仍优先从受忽略的本机 `key` 目录读取。Linux/macOS 测试路径使用独立进程组启动。

用户 Skill 和个人 `AGENTS.md` 负责让 Codex 按请求主动判断何时使用 Agora。MCP 工具可发现不保证当前模型或自定义网关会主动调用。可用 `codex mcp list` 检查 MCP 项。新工具清单在新 MCP 会话中重新发现。

## 路由与职责

Codex 是用户前台，负责目标、范围、来源核验和最终交付。对多步研究或项目工作，Codex 先把目标转成自然语言工作令，再调用 `work_order`。执行者包括 DeepSeek、Kimi 和本机 Codex CLI。主控与 Codex CLI worker 使用分开的任务上下文和职责。旧的 `mission_start` 和短小的 `agent_dispatch` 继续兼容。

### 多步任务工具

| 工具 | 用途 |
|---|---|
| `mission_start` | 创建父任务和按需数量的 DeepSeek、Kimi 或 Codex CLI 工作包，设定范围、工具和可选预算 |
| `mission_status` | 读取父任务、子包状态、用量、来源数和事件摘要 |
| `mission_result` | 分页取得候选报告、来源摘录和产物 |
| `mission_control` | 批准、暂停、取消、恢复、重试、返工或记录 Codex 验收 |

### v1 工作令与共享上下文

| 工具 | 用途 |
|---|---|
| `work_order` | 以自然语言下达工作令，自动选择 DeepSeek、Kimi 或 Codex CLI，并创建可恢复任务 |
| `memory_get` | 按项目和目标读取共享用户、人格、工作习惯与长期工作记忆摘要 |
| `workspace_get` | 初始化并查看默认工作区布局和项目内 root ID |

工作包可以连续调用授权工具，普通轮次可以执行多个互不冲突的动作。单文件工作包可以用 `finish`，多文件工作包只用 `submit`。两者共用产物检查。交付修正轮只允许一个合法交付动作。连续两轮只有被拦下的重复动作或无效来源操作时，工作包暂停。

`work_order` 接受自然语言目标，默认交付 `report.md`。设置显式预算、指定文件或拆分工作包时请用 `mission_start`。两个入口都使用稳定的 `request_id`。相同工作令在执行者可用性变化后仍返回首次任务和执行者，不会再次发起工作。更改目标或范围时需要新的编号。

答复待补充问题时，通过 `mission_control` 传入 `action="resume"`、对应 `run_id` 和非空 `feedback`。返工使用 `action="revise"` 和工作包编号。继续、重试、返工都需要明确同意费用、传入新的操作编号并设置 `acknowledge_extra_cost=true`。Dashboard 支持逐包答复和返工，复制验收请求后须回到 Codex 核验。网页不能执行 `accept`。

v1.3.0 的 `mission_status.packages[].clarifications` 依次列出本包的 `question` 和 `answer`。`feedback` 保持为最近一次反馈。相同请求编号和相同操作重放不会重复追加问答。老快照缺少此字段时按空列表处理。回答会传给该工作包的执行者。

任何一个包已取消时，其他包可完成已有工作，但已完成包不能再 `revise`，整项不能 `accept`。用 `mission_result` 按产物 ID 读取历史版本。仅 `current` 中的 ID 代表本次交付。文件保存或登记出错后先检查状态和用量，不自动重发工作令。

Codex CLI worker 使用本机已安装和认证的 Codex CLI。每轮通过 JSON Schema 选择授权的 Agora action。临时工作目录为只读，CLI 内部的 shell、网页搜索和 MCP server 均关闭。它使用本机 Codex 配置中的模型线路，可能走自定义网关并单独计费。

`mission_start` 的稳定 `request_id` 用于避免重复创建。`root_ids` 与 `source_ids` 必须来自明确项目上下文。`allowed_tools` 限定 worker 可执行的目录、来源和联网操作。工作包数量、模型轮数、token、任务时长和产物大小没有默认的小额度限制。用户可以在合同中显式设置预算，provider 与账户原生限制继续生效。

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


工作包内部的来源工具会随当前 `source_ids` 动态生成。没有任何包内来源时，执行者需先用已授权搜索工具取得来源；来源引用错误会返回可修正的拒绝观察并记录时间线，不会读取包外来源或发送抓取请求。任务主题在 Dashboard 列表限行，详情可滚动查看全文。

## 调用健康检查与工具权限语义

每次 MCP 工具调用都会检查 loopback service diagnostics、读取本机 token 并发出携带 bearer 的只读 health GET。health 未确认 ready 时不会发送工具 POST。POST 只发一次，超时要先查任务状态。服务在启动前通过 OS 锁及独占 socket 防止多实例竞争，在线 token watcher 可以修复丢失或错位的 bridge 文件。后台进程不依赖 MCP 客户端的子进程清理生命周期。Dashboard 版本、bridge 状态和最近一次成功工具调用由同一后端提供。

Agent 不会自动收到四个共享记忆文件或项目记忆。需要的背景须由主控挑选并写进工作令。allowed_tools: [] 和 root_ids: [] 分别表示明确不给工具和不给工作区目录。省略它们时才按默认工具及其读写需要推断。finish 只保存候选报告，不能替代 Codex 核对 acceptance 并记录验收。
