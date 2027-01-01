# Agora 架构 · v1.3.0

## 本机服务

Agora 是 Windows 上的模块化单体，由 FastAPI、SQLite 和 React/TypeScript 构成，默认监听 `127.0.0.1`。Codex 通过 stdio MCP bridge 使用服务，Dashboard 调用同一后端并显示项目、单步委派和多步任务。冷启动时 bridge 通过本机 WMI 启动固定的后台服务命令，使 loopback 服务拥有独立于 MCP 客户端的进程生命周期。

v1 在 v0.5 底座上增加共享记忆、默认工作区、自然语言工作令和连续工具动作。Codex 负责主控转译与验收，执行者负责工作令中的具体执行。

## v1.3.0 的交付一致性

工作包快照增加可选问答列表和待交付清单，不修改表结构。问答作为工作令的一部分计入上下文，按包隔离。工具观察仍根据执行模型的上下文容量选择。

1. 先校验整批文件和字节预算，再把服务生成的文件编号写入 `pending_delivery`。
2. 文件独占创建并刷盘。在独立快照上准备报告、字节、当前版本和历史列表，交给 SQLite 一次提交工作包、清除清单、写事件及登记全部产物。
3. 事务成功后才更新内存。失败时只清理本次清单中的未登记文件。启动时发现待处理清单也会清理，任务暂停等待用户检查。文件被占用时保留清单并拦截再次执行。取消的任务不会因此恢复运行。

这里保证 Agora 接口的整批可见性。文件系统与 SQLite 尚无跨介质原子提交，断电、介质损坏及旧版无清单的残留文件仍需人工核实。不会扫描清除目录中无法确认归属的文件。

## 责任边界

- `backend/catalog.py` 定义严格的项目级 MCP 工具合同。
- `backend/bridge.py` 校验输入，通过随机本机令牌转发到受限 HTTP bridge。
- `backend/service.py` 统一项目、工具范围、来源记录和请求审计。
- `backend/workspace.py` 管理授权根目录、相对路径、文件发现和片段读取。
- `backend/archive.py` 保存项目、授权根、来源和旧任务活动。
- `backend/mission_contracts.py` 定义父任务、工作包、预算及控制操作。
- `backend/mission_store.py` 持久化任务、事件、去重请求和不可变产物。
- `backend/agent_runtime.py` 管理工作包状态、多轮 provider 调用、预算、期限和停止信号。
- `backend/agent_tools.py` 作为 Agent 工具 Broker，执行项目范围内的白名单操作。
- `backend/budget.py` 统一预算档案、预占、结算及累计用量。
- `backend/providers.py` 对 DeepSeek 与 Kimi 的工具调用格式和 usage 做归一化，并通过 Codex CLI 的结构化输出协议适配本机 Codex worker。
- `backend/memory.py` 管理共享的用户、人格、工作习惯、长期工作和项目记忆，并按任务相关性生成摘要。
- `backend/default_workspace.py` 创建默认工作区布局并提供项目内绑定。
- `backend/work_order.py` 定义不要求用户填写固定 JSON 的自然语言工作令。
- `frontend/src/Missions.tsx` 展示任务、工作包报告、验收状态、事件和产物。

## 多步任务流程

Codex 调用 `work_order` 提交自然语言工作令，旧的 `mission_start` 继续兼容。内部合同仍记录项目 ID、目标、约束、验收条件、交付文件、来源 ID、授权根 ID、工具白名单、执行者和预算档案。任务使用稳定 `request_id` 去重。

Worker 只收到工作令、明确选择的必要背景和完成任务所必需的授权观察。每个动作经授权工具执行，Broker 重新核对项目、来源、根目录和工具权限。工具结果成为后续观察。DeepSeek、Kimi 和 Codex CLI worker 均通过同一工作包合同选择 Agora 工具动作，可以一次处理多个互不冲突的动作，也可以使用 `finish` 交付自然语言报告。Codex worker 每轮启动一个 ephemeral CLI 会话，主控提供当前合同和已有观察，执行者输出受 JSON Schema 校验的动作对象。Codex CLI 自身不启用 shell、MCP 或网页能力，工具实际执行仍由 Agora Broker 负责。工作包数量和动作数不再由 Agora 的小额固定值限制，任务图由主控 Codex 根据目标规划。重复的同工具同参数动作触发停止提示，避免空转。

Codex 通过 `mission_status` 观察进度，用 `mission_result` 读取结构化报告、来源或产物。所有提交先进入 `review`。Codex 核对后用 `mission_control(action="accept")` 记录结论。暂停、取消、批准、恢复、重试和返工均记录事件。恢复、重试和返工须以新的请求编号明确确认额外费用。

`agent_dispatch` 继续支持单次候选稿，不被视为多轮任务。

## 存储和恢复

`migrations/004.sql` 增加父任务、事件、请求去重和产物元数据。工作包快照沿用现有 `runs` 表并关联 mission ID。产物存放于数据库旁的 `data/work/<mission>/<run>`，文件采用服务生成 ID，保存 SHA-256 并在下载时复核。

SQLite 事务仅用于本地持久化，不跨越 provider 网络请求。付费网页操作先原子预扣。服务重启时，活动工作包暂停并保留未知用量，不自动重发。任务和来源按项目隔离。未填写预算项存储为 `null`，表示该项没有 Agora 自设额度。迁移 005 清除旧设置中原有的 30 次任务调用上限，用户仍可主动填写预算。

## 权限与审批

用户在项目内绑定目录。任务只把显式选择的 `root_ids` 与 `source_ids` 交给工作包。项目审批关闭且未设置任务级 `confirm` 时，任务可以使用这些已授权范围，不重复要求目录授权。审批开启或任务显式请求确认时，后台批准之前不启动外发执行。用户未同意外发的敏感或未公开材料仍需先确认。

模型只能使用任务指定的 Agora 工具。没有任意文件系统、shell、命令执行、动态网络端点或自行授权能力。研究目录保持只读。默认工作区仅允许在 `scratch`、`projects` 和 `outputs` 中写入支持的文本文件，代码改动仍以产物或补丁交付。

## 网络与显示

Crossref 只提供公开学术候选元数据。Kimi Basic/Pro/Fetch 使用固定官方 HTTPS API 和项目额度。禁止重定向与静默重试。网页、文件和模型输出均为不可信输入。

后台默认显示可验证的摘要、来源、执行事件、状态和用量。Provider 私有 reasoning 字段不进入持久数据。执行请求不再固定传入低推理档位。已知模型的上下文选择和最大输出来自 provider 原生能力，未知别名采用服务商默认行为。输入预估只用于显式输入额度的预检，不视为实际用量。Codex 保持最终来源检查和结论责任。

当 provider 返回长度截断、无效交付或本地交付校验失败且用量可确认时，运行器把修正原因写入工作包快照的 `delivery_repair`。下一轮与普通轮次共用状态、期限、授权及预算检查。服务重启或人工暂停保留受限范围，只有显式恢复才可继续。修正轮只接受一个交付动作，失败后暂停或停止，不会自动再生成下一轮修正。预算超限和用量未知不会触发自动修正。连续两轮只有重复或来源被拒绝的工具动作时，运行器暂停并等待主控处理。

新工作令按规范化的 `WorkOrder` 生成请求指纹，先检查项目和请求编号，再决定是否路由。v1.2.1 保存的是展开后的 `MissionStart` 指纹。读取旧记录时按首次工作包执行者与原根目录还原合同，无需实时查询模型状态或重新绑定目录。旧记录仅能比较当时已保存的展开结果。

## 当前限制

本机 SQLite、材料摘录和产物依赖 Windows 用户 ACL，没有数据库静态加密。未设置 Agora 预算时不会限制模型调用、token、任务时间或交付大小。Provider 原生模型上限与账户限额仍然有效，Kimi 付费搜索/抓取继续受项目许可额度控制。费用不是硬封顶。未识别模型别名的上下文裁剪交给 provider 自身处理。Codex CLI 运行在本机临时目录，但仍使用本机 Codex 认证和模型线路，若线路指向第三方服务则可能独立计费。第三方 API 兼容性须以验证记录为准。当前不包含 DSH/Kimi Code 适配、Windows Job Object 隔离、OCR、Office parser、跨设备访问或远程多用户服务。

## 来源工具的动态范围

`agent_tools.payload` 在每轮根据工作包当前 `source_ids` 生成来源工具 schema。初始来源为空时，不向模型公开 `source_get` 或 `kimi_fetch`。搜索工具返回并登记来源后，下一轮才允许使用这些来源。`SourceInputError` 在 Broker 层拦截未知来源。运行器将其转换为 `rejected` 观察和 `tool_rejected` 审计事件，然后继续处理同一批次的其他授权动作。该分支发生在网络调用之前，因此不会扩大范围或重复付费请求。

Dashboard 的 `Missions.tsx` 将任务主题列表和详情分开呈现。列表标题由 CSS 限制为三行，详情采用有界滚动容器，布局父级使用 `min-width: 0` 和可断行文本来防止网格项把页面撑宽。

## 单实例与 MCP 健康检查

run.py 在数据库打开前取得固定 OS 文件锁并独占绑定 loopback socket。另一个启动者既不能重放 Store 的中断恢复，也不能覆盖 bridge token。create_app 生命周期另有 token lock，防止嵌入式 ASGI 启动者并发写入或清理 token。只有持有者在事件循环中运行 token watcher，可修复服务存活时遗失或错位的本机 token。桥接完成或应用关闭时只清理自己持有的值。

stdio MCP 每次调用前读取本机 token，以无副作用 GET /api/bridge/health 验证身份和服务端文件状态，再发一个工具 POST。health 未确认 ready 时不会发送工具 POST。POST 超时不自动重发。启动检查只依靠只读 diagnostics，不用访问首页代替服务健康。Dashboard 的 MCP 最近成功时间仅在受 bearer 保护的 bridge 工具成功后更新。

Windows 的 MCP SDK 会将 stdio 子进程加入关闭时清理子进程的 Job Object。后台不得由普通 `subprocess.Popen` 从 MCP bridge 派生，否则 MCP 客户端退出会带走后台。`backend.local.launch_windows_detached` 使用 `Win32_Process.Create` 让 Windows WMI 服务创建固定 `run.py --port` 进程，并通过白名单传递运行环境。此机制没有管理员提权，不允许调用方或 worker 指定命令。非 Windows 路径创建新的进程会话。冷启动后关闭 MCP 客户端、后台仍在线由隔离集成测试验收。

启动和调用预算在 `backend.local` 中集中定义。服务启动最多等待 20 秒，health 最多 2 秒，loopback POST 最多 30 秒。Codex MCP 配置使用 35 秒 startup timeout 和 60 秒 tool timeout，为前述阶段及客户端调度留有余量。

## Worker 消息与候选交付

memory_get 供 Codex 本地读取。backend.agent_tools.payload 不再读取或序列化共享用户、人格、工作习惯、长期工作和项目记忆。Worker 只能收到当前工作令、约束、项目内合同范围和执行者实际取得的授权观察。需要的背景由主控先作最小化摘录后写入工作令。

工作令的 root_ids 可以显式为空。未指定时，只有默认工具列表需要文件访问时才绑定默认工作区。显式 allowed_tools=[] 表示不授予工具，工作包不会替换回默认集合。finish 保存报告和产物并进入待审查状态，每项 acceptance 标记 unassessed。
