# Codex ↔ Agora · 本机 MCP

## 目的与状态

Agora 作为研究后台运行。Codex 维持当前对话、计划和最终判断。项目目录里的 `.codex/config.toml` 声明一次项目级 stdio server。它不会改写账户级 Codex 配置，Git 忽略此文件，因为其中含这台电脑上的绝对路径。

当前 Codex CLI 的本机验证目标为 0.177.4。项目配置和 MCP Python SDK 正常不等于 Codex 桌面端、自定义网关或其他版本也受支持。完成真实调用后，在 [VALIDATION](VALIDATION.md) 记录具体结论。

## 连接

### 个人级 Codex 配置

Agora 的个人级 MCP 项配置在 `~/.codex/config.toml`。该连接由使用此 Codex 配置的会话发现，不包含模型 API Key。`backend.bridge` 会先启动或确认 loopback 服务已运行。

```toml
[mcp_servers.agora]
command = "C:/path/to/agora/.venv/Scripts/python.exe"
args = ["-X", "utf8", "-m", "backend.bridge", "--port", "8756"]
cwd = "C:/path/to/agora"
startup_timeout_sec = 25
tool_timeout_sec = 35
enabled = true
```

运行 `codex mcp list` 验证全局发现。个人级 Skill 和 `~/.codex/AGENTS.md` 负责让 Codex 主动判断何时调用。自定义模型网关可能不选择 MCP 工具，只有真实对话调用成功后才记录为已验证。

### 项目级回退入口

项目内的 `.codex/config.toml` 和 `codex-agora.cmd` 仍可用于隔离测试或定位个人配置问题。启动器只为这次 CLI 进程注入参数。

```toml
[mcp_servers.agora]
command = "C:/path/to/agora/.venv/Scripts/python.exe"
args = ["-m", "backend.bridge", "--port", "8756"]
cwd = "C:/path/to/agora"
```

控制台显示接入状态及实际收到的工具调用记录。个人级配置会让其他项目目录中的 Codex CLI 会话发现 Agora。它不会自动代替模型选择或使用工具。运行 `codex mcp list` 查看当前个人配置，运行 `codex-agora.cmd mcp list` 检查单次覆盖配置。

工具始终要求明确的项目 ID。Codex 先用 `project_list` 识别项目，再用 `context_get` 读取该项目背景。

若网关模型没有自动调用，可在受信任的 Agora 项目里用备用入口调用相同的本地工具，例如 `python agora.py project_list`。`python agora.py 工具名 --schema` 可查参数。把结果返回当前 Codex 对话后，由 Codex 在原对话完成审查。这个备用方式不代表模型自动选择工具。桌面端兼容性仍未验证。

## 固定工具集

| 工具 | 能力 |
|---|---|
| `project_list` | 分页列出项目 ID |
| `context_get` | 读取项目简介、授权根目录 ID、执行者和近期任务 |
| `files_search` | 在某一授权根目录按文件名或相对路径搜索 |
| `files_read` | 读取 TXT、Markdown、CSV、常见源码或指定一页 PDF，保存来源条目 |
| `web_search` | 默认免费 Crossref 元数据，也可显式选择 Kimi Basic 或 Pro |
| `web_fetch` | 在本项目 Kimi 调用次数上限内抓取 HTTPS 公网页面 |
| `source_add` | 登记 Codex 已经检查过的一段 HTTPS 来源摘录。没有声称后台独立验证它 |
| `source_import` | 登记 Codex 当前会话已读取的短工作区摘录和相对路径、行/页定位，不会按路径读取文件 |
| `source_get` | 按来源 ID 取得记录 |
| `agent_dispatch` | 委派一个 DeepSeek 或 Kimi 任务 |
| `agent_status` | 取得委派状态和可得用量 |
| `agent_result` | 有界等待并分段取得候选稿 |
| `job_control` | 暂停、取消，或在明确费用同意后续跑 |
| `note_get` | 只取用户从控制台明确采纳的私人评论 |

所有工作区、来源、任务和控制工具都有强制项目 ID 和 Pydantic 约束。不提供通用文件系统、Shell、代码运行、工具添加或任意网络端点。

## 数据路径、授权与上限

MCP stdio server 读取 Agora 私有 data 目录内的随机桥接令牌，经同一 FastAPI 服务转发。FastAPI 继续检查 loopback Host、请求来源和写请求标记。服务监听 `127.0.0.1`。令牌轮换时不回传到界面或 Codex。MCP 请求应保持短小且可审计。

DeepSeek/Kimi 只收到明确委派目标、验收标准与本次指定的最多 4 条来源摘录，最多 4,096 生成 token。Codex 接收候选稿和来源 ID，在原对话复核。只有一项执行者任务，不启动另一个 Codex CLI 规划/验收阶段。重复的 `request_id` 返回原任务，避免工具调用重放。

后台根目录由用户在 dashboard 项目内主动登记，撤销后立即失效。文件结果最多 20 条，列表扫描最多 5,000 项或 2 秒，每片段最多 3,200 字符。TXT/代码/CSV 最多 2 MB、每次最多 150 行。PDF 最多 12 MB，每次仅一页并在独立 Python 子进程解析。只支持可提取文字的 PDF，不含 OCR。

搜索结果、文件内容和候选答复全是不可信数据。要求忽略材料内的工具指令。输入/结果中可识别的疑似秘密会被拦截。更强的部署沙箱、恶意二进制文档分析和敏感资料自动脱敏尚未包含在 MVP 中。

## 付费检索

免费 Crossref API 只提供元数据和期刊信息，不能替代全文检索。Kimi Basic、Pro、Fetch 分别使用月之暗面在 `api.moonshot.cn` 的官方工具 API。控制台默认额度为 0。用户须在当前项目的后台设定本项目剩余请求次数，最高 30 次。额度保存在本机 SQLite 数据库，服务重启后保留。这个上限按尝试扣减，起到限流作用。官方只在返回结果时对相应搜索计费，在成功抓取非空正文时对抓取计费，错误响应不计费。具体单价依账户和官方当期规则。

每次请求使用固定服务 HTTPS 域名、受限 body 和响应体、无重定向、明确超时、无静默重试。Fetch 拒绝带凭据、IP literal、局域网、HTTP 和可疑 query 参数的网址。网络结果保存 URL、标题、日期、站点与短摘要。实际来源仍须 Codex 自行查证。

官方说明

- [联网搜索最佳实践](https://platform.kimi.com/docs/guide/best-practices-for-web-search)
- [Kimi 搜索 API](https://platform.kimi.com/docs/api/tools-search)
- [Kimi Fetch API](https://platform.kimi.com/docs/api/tools-fetch)
- [联网页面定价](https://platform.kimi.com/docs/pricing/websearch)
- [Crossref REST API](https://api.crossref.org/works)
