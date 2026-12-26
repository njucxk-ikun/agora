# 验证记录

## v0.2 MVP 验证状态

| 项目 | 状态 |
|---|---|
| v0.1 后端兼容测试 | 9 项通过 |
| v0.2 本机服务、路径、权限及迁移测试 | 新增 14 项通过，合计 23 项 |
| Python 依赖一致性 | MCP 1.30.0、pypdf 7.4.2 已锁定，`pip check` 通过 |
| TypeScript / Vite 生产构建 | Agora 安装目录构建成功，JS 约 445 KB，CSS 约 16 KB |
| Edge 桌面与窄屏 | 临时数据库测试通过，包含目录授权/撤销、项目背景、预算、审批前预览、模拟 worker 执行、候选稿、历史和应急任务 |
| Python lint 和格式 | ruff 全部检查通过 |
| 实际 MCP stdio 子进程 | Python SDK 子进程集成通过，13 个工具可发现，模拟 worker 可返回候选稿 |
| Codex CLI 本机 app-server MCP | JSON-RPC 发现 13 个工具，`project_list`、`context_get` 返回了隔离测试项目 |
| Codex + a custom model gateway hosted 自动调用 Agora | 一次获批虚构任务没有调用工具，判为未通过。没有再次调用 |
| DeepSeek / Kimi API | 已获授权，各一次短虚构任务，候选稿含来源 ID |
| Crossref 学术元数据 | 免费在线查询成功并返回 DOI 链接 |
| Kimi 付费搜索和抓取 | 未测试，默认额度为零 |
| Codex 桌面端、真实研究质量 | 未验证 |

## v0.3 Codex 路由与工作区摘录

| 项目 | 状态 |
|---|---|
| 变更前基线 | 23 项 pytest 通过 |
| 第一次回归尝试 | 原 MCP 测试仍写死 13 个工具数，新增工具后失败；已改为与 `TOOLS` 目录同步 |
| 最终回归 | 25 项 pytest 通过，1 项 Starlette/httpx 弃用提示 |
| Ruff | 全部检查通过，修改的 Python 文件格式检查通过 |
| 前端构建 | `npm run build` 通过，TypeScript 检查通过 |
| Codex 个人配置 | 已保留 `node_repl`、`cua_repl`，新增 `agora`。`codex mcp list` 显示已启用 |
| 当前会话 MCP | 发现 14 个工具。只读 `project_list` 成功，返回 1 个项目；未读文件、未委派、未调用付费模型 |
| `source_import` | 临时库测试通过，验证来源登记、行/页定位、项目隔离、拒绝绝对/越界路径，以及审批前不调用 worker |
| 全局规则和 Skill | 文件已写入 Codex 用户目录。未运行模型来验证每个新会话的主动选择行为 |
| DSH | Windows 应用文件版本 0.2.2.0。没有 `dsh` CLI；Agora 项目内 Skill 是否由该版本自动加载仍未验证，未修改 DSH 用户配置或安装文件 |
| Kimi Code | 未安装、未下载。现有 Kimi API adapter 未改 |
| ChatGPT Work | 仍未连接本机 MCP。没有创建公网入口或 tunnel |

## v0.4 本机正式使用准备

| 项目 | 状态 |
|---|---|
| 项目资料范围 | `研究工作区` 已填写管理学、AI、金融与轻量软件的研究背景，并只读授权 `C:/path/to/research` |
| 主任务预算 | 每项任务最多 30 次模型调用，SQLite 配置持久化 |
| 付费网页额度 | Kimi Basic/Pro/Fetch 本项目额度初始 30 次，写入 SQLite，重启后保留并由数据库原子扣减。一次 Basic 查询后剩余 29 次 |
| DeepSeek 网络能力 | 密钥状态可用，可向 `api.deepseek.com` 发起模型请求。当前版本没有 DeepSeek 网页搜索工具 |
| Kimi 网络能力 | 密钥状态可用，可向 `api.moonshot.cn` 发起模型请求及额度内的联网搜索/抓取 |
| DeepSeek 实际联调 | 首次 256 token 委派为空结果，直接 API 诊断和 1,024 token Agora 委派成功。成功委派回报 241 输入、673 输出 token |
| Kimi 实际联调 | 首次 256 token 委派为空结果，直接 API 诊断和 1,024 token Agora 委派成功。成功委派回报 302 输入、252 输出 token |
| API 诊断用量 | 直接诊断请求返回 DeepSeek 38 输入/45 输出 token，Kimi 131 输入/233 输出 token。失败的首次委派用量未知，可能计费 |
| Kimi Basic 实际联调 | 一次公开学术关键词检索成功，保存 5 条候选来源。仅验证连通性，未独立核验检索结果 |
| 外发范围 | 模型只收到虚构题目和验收标准，没有本地文件摘录。Kimi Basic 只收到公开关键词 |
| 本机网站 | `http://127.0.0.1:8756/` 返回 HTTP 200，标题为 `Agora · 研究后台`，当前服务已启动 |
| 预算说明 | 模型预算按单项任务计算，不是每日总费用封顶。首次失败调用的供应商用量未知，可能仍计费 |
| 自动路由 | MCP 可发现已验证。新会话模型是否主动选择工具仍单独记录，不作保证 |

第一次回归检查只发现旧测试的固定数量断言。更新断言后，最终回归和构建通过。此轮没有向 DeepSeek、Kimi 或 Codex 模型端点发送测试请求，因此模型对全局规则的主动响应仍待未来单独验证。

## 实际联调与边界

一次获批 Codex 调用经自定义 a custom model gateway gateway 执行，用量报告为 27,422 输入与 110 输出 token，退出码为 0。后台没有收到 MCP 活动记录，返回内容也没有包含虚构项目的唯一标记。因此模型对话内的自动工具调用仍未验证。此次单次授权已用完，没有重试。Codex 本机 app-server 另通过无模型 JSON-RPC 发现工具并成功执行两个只读请求。这只验证本机传输路径，不代表模型网关会选择工具，也不验证桌面端。

DeepSeek 返回 216 输入、494 输出 token。Kimi 返回 273 输入、249 输出 token。两次都使用虚构访谈和临时数据库，且返回了相应来源 ID。真实费用以各 API 账户结算为准。

Crossref 免费请求返回可打开的 DOI 元数据。Kimi Search/Fetch 未实测。扫描件 OCR、Office 文件和真实研究任务验收未完成。一次虚构题不能证明研究效率或研究质量提升。

项目内 `codex-agora.cmd` 是将 MCP 参数临时加到同一 CLI 进程的入口。`agora.py` 可通过同一 SDK 操作受限本地服务。若桌面端未识别工具，Codex 可以在项目约定下读取本地工具输出并在当前对话继续研究。这个备用办法需要在真实任务中进一步确认流程。

## v0.5 多步工作包验证

### 离线和界面

| 项目 | 结果 |
|---|---|
| Python 回归 | 35 项 pytest 通过 |
| MCP stdio 与任务工具 | 使用 SDK 子进程发现固定工具集并完成隔离任务、结果读取和验收 |
| 批量动作安全 | 每轮多工具批次在执行前被拒绝，防止单轮扩散成多次检索 |
| 已授权目录审批 | Agora 审批关闭且任务未要求确认时，工作包直接按 `root_ids` 只读执行。显式 confirm 会等待批准 |
| 前端类型测试 | 4 项 Vitest 通过 |
| TypeScript 和 Vite | 生产构建通过 |
| Edge 浏览器端到端 | 通过多步报告、逐项验收、产物下载、审批、历史和窄屏检查 |
| Ruff 和 diff 检查 | 通过。Git 仅提示 Windows 换行转换，不影响检查结果 |

### 本机服务

| 项目 | 结果 |
|---|---|
| loopback 服务 | `http://127.0.0.1:8756/` 运行，页面和 API 只在本机监听 |
| `/api/diagnostics` | 报告版本 0.5，并列出 18 个固定 MCP 工具 |
| 个人级 MCP 配置 | 指向 `C:/path/to/agora` 的当前 bridge 启动命令，已通过真实 `agora.py` stdio bridge 调用新任务工具 |
| 目录审批 | 已绑定根目录保持逐任务 root 范围。当前 Agora 审批关闭时无需重复点击批准。敏感或未公开资料仍需外发许可 |

### DeepSeek 与 Kimi 实际多步联调

每个成功工作包都收到同一类虚构管理学题目，只执行一次免费 Crossref 检索，再基于工具结果完成报告和 `report.md` 产物。没有读取或发送任何用户工作区文件、私人摘录、key 或认证资料。Kimi Basic/Pro/Fetch 均未调用，付费网页额度仍为 29。

| 执行者 | 模型调用 | 用量 | 结果 |
|---|---:|---|---|
| DeepSeek | 2 轮 | 3,799 输入、6,085 输出 token | 完成。5 条元数据候选，提交报告和 3,455 字节产物，Codex 核验后接受 |
| Kimi | 2 轮 | 3,179 输入、1,616 输出 token | 完成。复用缓存的 5 条候选元数据，提交报告和 2,040 字节产物，Codex 核验后接受 |

两份报告均将 Crossref 记录标记为候选，明确没有全文核验，没有把题设相关关系写成因果，并给出竞争解释和可观察检验。这证明工具调用与工作包交付闭环可用，不证明真实研究质量提升。

### 校准中发现的问题

- 第一项 DeepSeek 测试在两轮模型响应中总共发出四个 Crossref 工具调用，产生 20 条来源，随后被输入预算保护暂停。已知用量为 4,459 输入和 382 输出 token，任务已取消。运行时现在要求一轮只能有一个动作，并有离线测试覆盖。
- 第二项 DeepSeek 测试把每轮输出上限设为 2,048 token，第二轮报告被截断。已知用量为 3,834 输入和 2,134 输出 token，任务已取消。按标准档 6,144 单轮上限重测后通过。
- Provider token 数量明确。当前没有配置 DeepSeek/Kimi 价格表，因此 Dashboard 的货币费用标为未定价。供应商账户的实际金额以各自账单为准。
- 一次虚构联调只验证数据流、工具调用、存储、产物和验收流程，不能替代用户的真实研究任务验收。

### 新会话路由状态与客户端边界

- `codex mcp list` 显示个人级 Agora MCP 项已启用，配置指向 `C:/path/to/agora`。
- 独立启动的 MCP stdio 客户端发现 18 个工具，并成功调用 `project_list`。`agora.py` 通过同一桥接器完成实际 mission 工具联调。
- 当前这条对话在启动时注入的是旧版 14 工具快照。该工具目录无法在对话中途热更新。本轮通过同一个本机 stdio bridge 回退入口完成 v0.5 联调。新 Codex 对话应从个人配置重新发现 18 个工具。自定义网关是否会自动选择工具仍取决于模型行为，未作保证。
- ChatGPT Work 云端会话尚不能访问只监听 `127.0.0.1` 的 Agora。此处更新的是本机 Codex 个人 Skill 和配置，不会修改 ChatGPT Work 的云端连接。

## v1.0 MVP · Agora 统一执行后台

| 项目 | 结果 |
|---|---|
| 共享记忆 | 已创建 `memory/user.md`、`persona.md`、`workstyle.md`、`long_term.md` 与当前项目记忆。记忆按任务相关性截取，不把全部文件默认塞入上下文 |
| 默认工作区 | 已创建 `C:/path/to/agora\workspace` 及 `inbox`、`projects`、`scratch`、`outputs`、`logs`。项目可取得稳定 root ID |
| 自然语言工作令 | 新增 `work_order`，能自动选择已配置的 DeepSeek/Kimi，内部仍保留可审计 mission 记录 |
| 连续工具动作 | 每轮可执行最多六个互不冲突的工具动作，离线测试覆盖批量文件检索与读取 |
| 自然语言交付 | 新增 `finish`，执行者可以直接提交自然语言报告并保存为 `report.md` |
| 默认工作区写入 | `files_write` 已验证能够写入 `scratch` 并回读。研究目录写入会被拒绝 |
| 重复动作保护 | 连续两次相同工具和参数后注入停止提示，防止空目录检索空转 |
| MCP 发现 | 本机服务报告版本 `1.0.1`，当前固定目录为 22 个工具。新 stdio 会话应重新发现这些工具 |
| Python 回归 | 38 项 pytest 通过，含 v1 记忆、工作区、自然语言工作令、批量动作和重复动作保护 |
| Ruff | 全部检查通过 |
| TypeScript/Vite | 4 项 Vitest 通过，TypeScript 检查和生产构建通过 |
| 浏览器与页面 | v0.5 浏览器回归仍通过，Dashboard 增加默认工作区与共享记忆摘要区；新增 v1 页面需在下一次完整浏览器脚本中继续覆盖 |

### v1 真实联调

DeepSeek 完成一次真实自然语言工作令联调，任务编号为 `[task-id]`。题目只要求检查 Agora 默认工作区布局，不读取密钥、不修改文件。执行者在授权 root `[task-id]` 下连续完成目录检索，最终交付 `report.md`，任务在后台进入 `review`，Codex 已记录验收结论。

- 输入 token：21,725
- 输出 token：3,191
- 模型轮次：7
- 付费网页调用：0
- 产物：1 份，1,895 字节
- 外发材料：仅有工作令、共享记忆摘要和空默认工作区的工具结果

这次联调验证了执行闭环和自然语言交付。它也暴露了空目录时模型可能重复检索的问题，运行时已经增加重复动作保护。此次联调的实际执行在加入保护前完成，不能作为效率提升证据。未以真实用户研究任务证明质量提升，费用仍以 DeepSeek 账户账单为准。


## v1.0.1 修复回归

| 项目 | 结果 |
|---|---|
| Python 回归 | 49 项 pytest 通过，包含来源越权拒绝、无网络副作用、来源搜索后抓取和批次继续执行 |
| Ruff / diff 检查 | 通过 |
| TypeScript / Vite | `npm run build` 通过 |
| 浏览器回归 | 通过 9 种视口宽度。长主题限行、详情滚动、键盘滚动、悬停全文和页面无水平溢出均已验证 |
| Kimi 失败任务根因 | 工作包没有初始来源，模型尝试使用不属于该包的来源 ID，Broker 按权限规则拒绝。旧实现把拒绝直接标记为 failed，任务随后被取消 |
| 修复后行为 | 空来源包不暴露抓取工具。来源拒绝被记录为 `tool_rejected` 观察，既不发起网络请求，也不扩大来源范围，执行者可继续纠正 |

本次没有自动重试旧的 Kimi 任务，避免在未重新核对材料和费用前产生额外调用。旧任务的已知用量和失败事件仍保留在本机记录中。

## v1.0.2 · MCP、数据范围与工作令边界

| 检查项 | 结果 |
|---|---|
| MCP 初始现场 | 8756 页面 HTTP 200、旧诊断版本 1.0.1，任务无活动，bridge token 文件缺失。当前对话与项目本机 bridge 都复现调用失败 |
| 令牌缺失原因 | 在隔离环境复现两个 lifespan 写入同一个 bridge 路径、第二个端口绑定失败后清理第一个 token。与现场症状一致，但未能证明线上当时的确切竞态 |
| 单实例与令牌恢复 | OS 锁、exclusive socket bind、防止竞争 lifespan 清理、运行服务自修复令牌、MCP bearer 健康检查均有隔离回归 |
| 不确定请求 | 模拟 loopback 超时只执行一次 POST 并明确报告结果未知。没有静默重发 |
| Codex 客户端 | 独立 codex_transport 发现 22 个工具，使用 JSON-RPC 调用 project_list 和 context_get 均成功 |
| 当前会话 MCP | 通过该对话的 project_list 和 context_get 成功读取研究工作区 |
| CLI 直接入口 | 从已停止的服务开始运行 python agora.py project_list 成功。命令结束后 1.0.2 后台仍在线，bridge ready、last success 存在 |
| worker 记忆最小化 | DeepSeek/Kimi 离线请求测试验证四个共享记忆文件及项目记忆的独特标记不进入消息。主控记忆读取仍可用 |
| 空权限语义 | 工具显式空数组不被替换为默认工具。显式空 root 清除文件工具；仅 web 或 source 的任务不创建默认工作区授权 |
| 合同边界 | work_order 与 mission 合同共享目标、约束和 12 项验收上限。测试使用 12,000 字目标、4,000 字约束、24 个来源和 12 项验收 |
| 自然语言 finish | 产物仍保存并进入 review，各验收项标记“未逐项评估”。Codex 仍需核对并决定是否验收 |
| 完整自动测试 | 58 项 pytest、4 项 Vitest、Edge 浏览器回归、Ruff、TypeScript 和生产构建通过。pytest 有一条 Starlette/httpx 弃用提示 |
| 游走 Agent | 本机设置仍为 off，未开启或改造 |

当前仍未由本轮验证的是真实 DeepSeek/Kimi 故障模式、供应商返回用量与费用的所有边界、OS 级模型执行隔离、长期无人工恢复。历史数据库也不做自动数据迁移之外的改写。

## v1.0.3 · T0 MCP 冷启动与生命周期回归

| 检查项 | 结果 |
|---|---|
| 源码基线 | T0 前 v1.0.2 保存为 commit `7504686`，本地标签 `agora-v1.0.2-baseline`。详见 `docs/T0-BASELINE.md` |
| Windows MCP 冷启动 | 关闭 loopback 服务后，真实 stdio MCP 客户端启动新后台并成功调用 `project_list`。新后台报告版本 `1.0.3` |
| 客户端退出后的后台 | stdio 客户端退出后，后台仍能返回 diagnostics，`bridge_status=ready`。随后通过 `run.py --stop` 正常关闭并清理 token |
| 生命周期根因修复 | Windows bridge 使用 WMI `Win32_Process.Create` 启动固定的 `run.py --port`，后台不属于 MCP SDK stdio Job Object。没有管理员提权或模型可控命令 |
| 环境变量范围 | WMI 启动只传递系统运行、Python 运行和 DeepSeek/Kimi provider 变量，Codex 会话专用变量不传入后台 |
| 超时预算 | 服务启动 20 秒、health 2 秒、工具 POST 30 秒。Codex MCP 配置为 startup 35 秒、tool 60 秒 |
| Python 回归 | 61 项 pytest 通过，包含 Windows 冷启动存活、超时预算和环境变量白名单回归。保留 Starlette/httpx 弃用提示 |
| Ruff / 依赖 | Ruff check、format check 和 `pip check` 通过 |
| 前端 | 4 项 Vitest、TypeScript 和 Vite 生产构建通过 |
| Codex transport | app-server 无模型检查发现 22 个工具，`project_list`、`context_get` 成功，未调用 provider |

这轮没有向 DeepSeek、Kimi 或 Codex 模型端点发送测试请求，没有改写现有数据库和用户研究材料。真实 provider 故障模式、长时任务恢复和研究质量仍不属于 T0 验收。

## v1.1.0 · 放宽执行预算与研究任务验收

### 自动化和本机服务

| 检查项 | 结果 |
|---|---|
| Python 回归 | 77 项 pytest 通过，耗时 50.27 秒 |
| Python lint 与格式 | Ruff check 通过，60 个文件格式检查通过 |
| 依赖一致性 | Agora 虚拟环境 `pip check` 通过 |
| 前端测试 | 4 项 Vitest 通过 |
| TypeScript 与生产构建 | `npm run build` 通过，该脚本先运行 `tsc --noEmit` 再执行 Vite 构建 |
| loopback 服务 | `http://127.0.0.1:8756/` 返回 HTTP 200 |
| MCP 诊断 | 服务版本 `1.1.0`、bridge ready、22 个工具、当前无活动任务 |
| 主控只读链路 | 当前 Codex 会话成功读取 `研究工作区` 项目上下文和来源列表 |
| Python 弃用提示 | pytest 有一条 Starlette 与 httpx 的弃用提示，不影响通过 |

前端包大小为 454.20 KB JavaScript、19.66 KB CSS。浏览器跨尺寸回归沿用 v1.0.1 已记录的结果，本轮没有重复运行完整 Edge 脚本。

### 预算行为

- 新任务不填写预算时，调用数、输入与输出 token、单次 token、联网、时长和产物字节数均为 `null`。v1.1.0 新建任务的预算字段由 MCP 实际返回为不限。
- 迁移 005 清除旧项目的固定 30 次主模型调用上限。付费 Kimi 搜索和抓取仍由单独的项目额度控制。
- 不设 Agora 预算表示 Agora 不自设该项额度，不构成供应商费用上限。当前价格表未配置时，费用显示为未定价，实际金额以供应商账单为准。
- token 和时长不再被 Standard 或 Deep 档位预先缩成固定的小额任务。供应商拒绝、限流、上下文或服务端输出限制仍可能影响执行。

### DeepSeek 真实研究设计验收

Agora 任务 `[task-id]` 由 DeepSeek Flash 完成，并由 Codex 标记接受。题目是设计一项客服生成式 AI 现场研究，以区分当期访问 AI 辅助与撤除访问后的保留效应。主要产物为 11,704 字节的 `report.md`。

- 使用 2 次 DeepSeek 调用，记录 8,883 输入和 22,161 输出 token，0 次付费网页检索，用量未知项为 0。
- 交付两阶段再随机的四序列设计，写明分配和观察单位、ITT 对比、生产率指标、两项质量护栏、任务构成替代解释、异质性预测、功效字段与识别失败后的解释退化。
- 只把 Crossref 可见摘要当作候选证据，未声称检查全文，也没有虚构企业数据或具体功效数值。
- 企业随机化权限、排班结构、数据质量和样本功效没有验证。该文档是可与企业讨论的候选设计，不证明新研究的因果结果。
- 该任务把三个摘要摘录放入工作约束，没有把它们登记为该工作包的来源 ID，因此任务的结构化来源计数为 0。它仍可在报告中引用约束里提供的摘录，但来源血缘展示不完整。

Codex 复核时发现原稿个别表述把“随机分配 AI 访问权限”写成“员工已实际使用 AI”。已由补充任务更正为按随机访问权限路径定义的 ITT。实际使用需从日志确认，使用者效应需要额外识别假设，不能只凭访问权限随机化推出。补充任务 `[task-id]` 正式读取三条来源 ID 并获 Codex 接受，产物为 6,937 字节。

补充复核使用 5 次 DeepSeek 调用，记录 14,014 输入和 13,756 输出 token，读取 3 条来源，0 次付费网页检索，用量未知项为 0。执行者重复读取已读来源，并触发一次仅限最终交付的恢复调用。没有发生自动付费搜索重试。该结果表明任务能完成来源绑定和方法纠错，也暴露了来源复读与长文本恢复会增加调用量。报告中的“排他性限制”应按工具变量语境规范写作“排除限制”。

### Kimi 限流边界

Kimi K3.1 Pro 研究设计任务 `[task-id]` 在第 4 次模型请求收到 HTTP 429 后失败，没有生成产物，也没有被自动重试。Agora 记录 10,677 输入、755 输出 token、1 次用量未知和 3 条来源读取，0 次付费网页调用。已知 token 与未知请求可能产生的费用仍需以 Kimi 账户账单核对。此项只证明 1.1.0 能把限流和未知用量暴露在任务记录中，不能证明当前 Kimi 额度下可完成同类研究。

为进一步区分账号认证、模型可用性和补全链路，新增 `scripts/diagnose_kimi.py` 与 [Kimi API 诊断说明](KIMI-DIAGNOSTICS.md)。它复用已配置密钥但不输出密钥、不保存原始响应，也不自动重试。模型列表检查返回 `kimi-k3` 和 `kimi-k3.1-pro`。当前密钥可见目标模型。

- 16 token 输出上限的合成补全请求返回 HTTP 200，但以 `finish_reason=length` 结束，没有完整回答，记录 90 输入和 16 输出 token。
- 64 token 输出上限的合成补全请求返回 HTTP 200，`finish_reason=stop`，有完整回答，记录 90 输入和 50 输出 token。
- 该次验证时密钥认证、模型可见性和聊天补全均正常。它排除当时的密钥错误和模型名不可用，不能证明历史 429 的子因。
- 历史任务只保留 HTTP 429，没有错误码、响应类型或限流标头。具体是账户额度、请求频率还是服务容量，现有记录无法回溯确认。
- Provider 后续失败事件会附带安全错误码、错误类型、`Retry-After` 和请求 ID。原始响应正文不会持久化。

### 研究能力与质量边界

这次测试证明 DeepSeek 可以在 Agora 中使用绑定来源、连续调用、生成较长研究设计产物并由 Codex 验收。它尚不足以证明研究质量持续优于 Codex 单独完成，也不足以证明净节省 token、时间或费用。后续应在数个用户真实研究任务中对照记录来源错误、需要返工的时间、结论修改、模型用量和供应商账单。游走 Agent 仍保持静默，没有启用。

## v1.2.1 · Codex CLI worker 兼容性修正

| 检查项 | 结果 |
|---|---|
| 自动回归 | 84 项 pytest、4 项 Vitest、Ruff check/format、TypeScript 和 Vite 生产构建通过。pytest 仍有一条 Starlette/httpx 弃用提示 |
| 服务加载 | 本机重启后 `/api/diagnostics` 返回 v1.2.1、bridge ready。项目上下文列出 deepseek、kimi、codex 三种 worker |
| Codex CLI | 本机 CLI 为 `codex-cli 0.177.4`。`codex exec --help` 明确标注 `--output-schema` 不支持与 `--json` 同用 |
| 第一次真实联调 | 虚构任务只搜索一个不存在的文件名，没有读取或修改项目文件，也没有联网。任务在第一轮失败，Agora 记录了 1,864 个输入 token、0 个确认输出 token和 1 次用量未知。没有自动重试 |
| 故障原因与修正 | 实现此前同时传入 `--json` 与 `--output-schema`，违反本机 CLI 的参数约束。现改为在提示中附加 action JSON Schema，由 Agora Broker 对 action 名称、参数与工作包权限做本地校验，并保留 JSONL 的用量解析 |
| 修正后真实联调 | 用户批准重试后，Codex CLI 两轮完成工作。Agora 只执行一次 `files_search`，找到 0 个匹配项，无后续分页，未读写文件、未联网。产物 `report.md` 为 426 字节，两项验收通过，任务 `[task-id]` 已接受 |
| 合计用量边界 | 原失败请求与成功重试合计记录 3 次模型调用、28,053 输入 token、176 输出 token，其中 1 次用量未知且全部 3 次未能换算成费用。成功重试的两轮记录 26,189 输入、176 输出 token。不要把 Agora 估算用量当作供应商最终账单 |

这次验证证明当前 `a custom model gateway` 线路下，Codex CLI worker 能完成两轮 Agora 工具协作并交付产物。action schema 通过提示提供，工具名、参数和权限由 Agora 本地检查，CLI 没有提供约束解码保证。此项只验证一项虚构只读任务，不能据此推断复杂研究质量或所有网关兼容性。
