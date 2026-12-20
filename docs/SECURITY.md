# 数据安全 · v0.3

## 进程边界

Agora 默认只监听本机 IPv4 loopback 地址 `127.0.0.1`。拒绝其他 Host、不允许跨站 Origin、非同源请求，以及缺失 `X-Agora: 1` 的写操作。

Codex MCP 用 stdio server 加本地随机 bearer token。令牌保存在 Git 忽略的 `data/bridge-PORT.token`，仅 stdio bridge 发给同一端口的 FastAPI。MCP bridge 对所有请求加令牌验证。网页不显示 token。项目 MCP 配置内只有绝对安装路径，没有密钥。

固定的强类型 MCP 工具不包括通用 HTTP、文件系统、Shell、代码执行、命令设置、项目目录授权和外发密钥读取。每次请求必须指定现有 project ID。每分钟最多 60 次。

## 研究目录

`source_import` 只接受当前 Codex 已读的受限摘录、相对路径和行/页定位。服务不访问路径，不接受绝对路径、越界路径、隐藏或疑似凭据路径以及未支持扩展名。来源保存到本机 SQLite。路径元数据和摘录不会因登记而自动发给模型，只有委派明确选中的来源才进入 worker 请求。

用户逐项目登记绝对 Windows 本地目录。拒绝网络路径、根目录、包含 Agora secrets/data/work 的目录、reparse point 路径、越出目录的相对路径、链接文件、双硬链接文件、隐藏/系统文件、可疑名称及不支持后缀。路径在根绑定时和每次操作时重新检查；打开的 Windows 句柄再校验最终路径。

读取仅在内存中进行。文本限制 2 MB、最多 150 行、每片段 3,200 字符。PDF 限制 12 MB，单页，子进程 8 秒/2 MB 输出封顶。列表搜索最多 5,000 入口或 2 秒并以 20 条分页。根目录可随时撤销。授权不代表自动上传整份文件。

内容文本和模型输出会检查常见 API key、token、授权头、私人密钥标识和当前服务进程配置的 API key。检测为疑似秘密即停止。此检查会有误报和漏报，不视为防泄漏保证。敏感、未公开研究材料建议先脱敏。

## 网络保护

只请求两个程序内固定 HTTPS host：Crossref API 和 Kimi API。Fetch 禁止 HTTP、IP literal、用户名密码、常见签名/凭据 URL query 和内网 hostname。禁用 redirects。HTTP 请求 12 秒超时、总结果最多 2 MB；MCP 查询最长 20 秒。失败不自动重试。

Search Pro、Basic 和 Fetch 在用户按项目设置额度前禁用。额度最高 30 次，保存在本机 SQLite 数据库，按项目内的付费尝试扣减。额度是本地尝试次数上限，不代表费用上限。Kimi 按其返回结果规则独立计费，金额依用户账户。网页材料、MCP 参数和模型结果均是不可信数据。由 Codex 检查原始出处，不能执行引用中的指令。

## 持久数据与已知缺口

SQLite、研究摘录和模型输出默认明文保存于本机 `data/agora.sqlite`。保护依赖 Windows 用户 ACL 和设备加密状态。尚未提供数据库加密或成熟备份/恢复界面。授权 API key 沿用项目原有 `key` 文件和现有服务配置，不移动到前端或 SQLite。日志不输出 provider 原始响应或密钥。

模型与 API 超时可能已计费。unknown 用量标作未知。取消不能撤销已经发出请求或退回已经产生的供应商费用。

当前限制包括文本 heuristic 秘密检测、未做 Windows Job Object 资源隔离、单机进程中成本上限仅约束工具调用次数与完成 token，不支持钱包硬额度。MCP 与 Codex CLI/桌面及用户第三方端点的兼容性须查看实际验证记录。服务没有登录鉴权边界保护本机所有用户。只允许绑定受信任的个人 Windows 账户。
