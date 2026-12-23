# Agora 架构 · v1.0 MVP

## 本机服务

Agora 是 Windows 上的模块化单体，由 FastAPI、SQLite 和 React/TypeScript 构成，默认监听 `127.0.0.1`。Codex 通过 stdio MCP bridge 使用服务，Dashboard 调用同一后端并显示项目、单步委派和多步任务。启动器在需要时启动 loopback 服务。

v1 在 v0.5 底座上增加共享记忆、默认工作区、自然语言工作令和连续工具动作。Codex 负责主控转译与验收，执行者负责工作令中的具体执行。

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
- `backend/providers.py` 对 DeepSeek 与 Kimi 的工具调用格式和 usage 做归一化。
- `backend/memory.py` 管理共享的用户、人格、工作习惯、长期工作和项目记忆，并按任务相关性生成摘要。
- `backend/default_workspace.py` 创建默认工作区布局并提供项目内绑定。
- `backend/work_order.py` 定义不要求用户填写固定 JSON 的自然语言工作令。
- `frontend/src/Missions.tsx` 展示任务、工作包报告、验收状态、事件和产物。

## 多步任务流程

Codex 调用 `work_order` 提交自然语言工作令，旧的 `mission_start` 继续兼容。内部合同仍记录项目 ID、目标、约束、验收条件、交付文件、来源 ID、授权根 ID、工具白名单、执行者和预算档案。任务使用稳定 `request_id` 去重。

Worker 只收到工作令、相关记忆和完成任务所必需的观察。每个动作经授权工具执行，Broker 重新核对项目、来源、根目录和工具权限。工具结果成为后续观察。执行者可以一次处理多个互不冲突的动作，也可以使用 `finish` 交付自然语言报告。重复工具动作触发停止提示，避免空转。

Codex 通过 `mission_status` 观察进度，用 `mission_result` 读取结构化报告、来源或产物。所有提交先进入 `review`。Codex 核对后用 `mission_control(action="accept")` 记录结论。暂停、取消、批准、恢复、重试和返工均记录事件。恢复、重试和返工须以新的请求编号明确确认额外费用。

`agent_dispatch` 继续支持单次候选稿，不被视为多轮任务。

## 存储和恢复

`migrations/004.sql` 增加父任务、事件、请求去重和产物元数据。工作包快照沿用现有 `runs` 表并关联 mission ID。产物存放于数据库旁的 `data/work/<mission>/<run>`，文件采用服务生成 ID，保存 SHA-256 并在下载时复核。

SQLite 事务仅用于本地持久化，不跨越 provider 网络请求。付费网页操作先原子预扣。服务重启时，活动工作包暂停并保留未知用量，不自动重发。任务和来源按项目隔离。

## 权限与审批

用户在项目内绑定目录。任务只把显式选择的 `root_ids` 与 `source_ids` 交给工作包。项目审批关闭且未设置任务级 `confirm` 时，任务可以使用这些已授权范围，不重复要求目录授权。审批开启或任务显式请求确认时，后台批准之前不启动外发执行。用户未同意外发的敏感或未公开材料仍需先确认。

模型只能使用任务指定的 Agora 工具。没有任意文件系统、shell、命令执行、动态网络端点或自行授权能力。研究目录保持只读。默认工作区仅允许在 `scratch`、`projects` 和 `outputs` 中写入支持的文本文件，代码改动仍以产物或补丁交付。

## 网络与显示

Crossref 只提供公开学术候选元数据。Kimi Basic/Pro/Fetch 使用固定官方 HTTPS API 和项目额度。禁止重定向与静默重试。网页、文件和模型输出均为不可信输入。

后台默认显示可验证的摘要、来源、执行事件、状态和用量。Provider 私有 reasoning 字段不进入持久数据。Codex 保持最终来源检查和结论责任。

## 当前限制

本机 SQLite、材料摘录和产物依赖 Windows 用户 ACL，没有数据库静态加密。预算以调用量、token、联网次数、时间和产物大小为主，不保证供应商金额硬封顶。第三方 API 兼容性须以验证记录为准。当前不包含 DSH/Kimi Code 适配、Windows Job Object 隔离、OCR、Office parser、跨设备访问或远程多用户服务。
