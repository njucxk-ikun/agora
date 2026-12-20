# Agora 架构 · v0.3

## 一套本地事实来源

Windows 上的模块化单体，用 FastAPI、SQLite、React/TypeScript。Agora 服务监听 `127.0.0.1`。浏览器 dashboard 和 MCP stdio 桥都通过 FastAPI 操作同一项目、任务和来源状态。

- `backend/catalog.py` 定义固定 MCP 工具及严格输入模型。
- `backend/bridge.py` 通过随机本机令牌转发到 `/api/bridge/*`。
- `backend/local.py` 在全局 MCP 启动时确保 loopback 服务已运行。
- `backend/service.py` 统一执行项目核验、授权、工具调用记录与结果限幅。
- `backend/workspace.py` 做根目录授权、路径检查、文件发现和受限片段读取。
- `backend/pdf_page.py` 在子进程中提取单页文字，避免 PDF parser 常驻主服务。
- `backend/archive.py` 维护项目简介、授权根、固定来源记录及本机事件。
- `backend/web.py` 接入 Crossref 和月之暗面固定 HTTPS 工具端点。
- `backend/engine.py` 为既有应急工作流和单执行者委派保存状态、预算与恢复。
- `frontend/src/main.tsx` 显示 dashboard。没有第二套默认研究聊天。

SQLite 通过 `migrations/002.sql` 增加授权根目录、来源、活动记录和项目简介。任务仍由 v0.1 的 runs JSON 快照保存。SQL 调用和模型网络调用不共享数据库事务。

## Codex 委派

Codex 读上下文并自己制定研究步骤。可以直接回答，也可以选一个 worker，指定研究目标、验收条件、来源 ID 和输出上限。Agora 通过 DeepSeek/Kimi API 执行一次调用。任务 `request_id` 幂等。候选稿有来源 ID、token 数量和状态。Codex 在原始对话内核对和作答。

委派默认保留项目 ID、worker、资料来源、目标与调用上限。不会复刻三方的重复规划和最终验收。结果分页取回。中断调用用量可能未知，不静默重发。后台可批准待办、暂停、取消和确认已知额外费用后恢复。

## 文件边界

Codex 当前会话已读取的材料可通过 `source_import` 传入短摘录。该工具只存相对路径、定位和摘录，不解析或打开路径，不继承 Codex 的目录访问权限。此机制用于少量当前会话材料，不替代重复多文件检索所需的项目目录授权。来源正文使用现有 `sources.body` JSON 字段保存，不增加数据库列。

每项目需要明确登记实际存在的本机根目录。拒绝网络驱动器、重解析点根目录、隐藏/系统文件、可疑凭据文件名和链接文件。每次查询或读取重新核验根路径身份。组件边界使用 Windows 路径对象和 final path-by-handle 检查。

白名单为 TXT、Markdown、CSV、常见源码和可提取文字 PDF。文件列表分页，搜索限 5,000 项或 2 秒。文本单文件上限 2 MB、PDF 12 MB。返回短片段，记录相对路径和文本行号/PDF 页号。没有后台索引。Agent 只收到 Codex 本次选中的摘录。支持未来新增 parser，但当前不支持 OCR、Office 文档或写入。

## 网络与引用

Crossref 只做公开学术元数据查询。Kimi Search Basic/Pro 和 Fetch 由用户按项目设定尝试次数上限，默认关闭。适配器不会重定向或直连用户提供的 arbitrary host。成功返回来源元数据和短摘要，写进相同 SQLite 状态。每个来源关联项目、类型、访问时间和文件 ID/页码，最终可由 Codex 按 ID 获取。

Kimi 官方工具按次计费、Crossref 不收费。网关响应不完整或失败时不自动重发。工具调用 event 只存项目、名称、状态和 provider，未保存完整检索 query 到 event 表。

## 第欧根尼

由既有工作流低频抽样唤醒，限每项任务预算。可能闲聊、读取任意已授权研究文件的一小段，或完全沉默。不向主任务共享观察摘录。默认展示的评论仅用户可见。只有后台显式采纳后 `note_get` 才返回它。

## 暂不包含

没有任意命令执行、主动搜索队列、统一全文知识图谱、自动模型能力评分、全局记忆、Office OCR、用户间共享、本地机器之外的访问控制或数据静态加密。本机 SQLite 和目录访问依赖当前 Windows 登录账户的访问控制。第三方端点、模型服务和搜索按实际提供方授权及计费。
