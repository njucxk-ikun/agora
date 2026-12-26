# 客户端集成状态

## Codex

Agora 个人级 MCP 和 `~/.codex/AGENTS.md` 已配置。全局 MCP stdio bridge 指向 `C:/path/to/agora`，自动启动本机 loopback 服务。个人级 Skill 位于 Codex 用户 Skill 目录，项目副本位于 `.agents/skills/agora-router`。需要在新的 Codex CLI 会话中验证个人配置发现。模型是否自动选择工具仍以实际测试为准。

## ChatGPT Work

当前 Agora 仅监听 `127.0.0.1`。没有为托管 ChatGPT Work 建立可访问本机服务的 MCP connector，也没有开放公网 tunnel。即使把路由提示放入 Work 的个人指令，提示本身不会让云端对话访问本地服务。该客户端状态为未连接。

## DeepSeek Harness

本机 `F:\DSH\DeepSeek Harness.exe` 文件版本为 0.2.2.0。当前终端没有 `dsh` CLI 命令。Agora 项目内的 `.agents/skills/agora-router` 可供支持项目级共享 Skill 的客户端尝试加载，但 DSH 对该路径的发现尚未实测。没有修改 DSH 安装文件或用户 profile。

Agora 仍可通过现有 DeepSeek API adapter 委派，不依赖 DSH CLI。这样保留来源 ID、项目范围、审批和调用记录。

## Kimi Code

Kimi Code 未安装。本次没有下载或安装它。Agora 继续通过已存在的 Kimi API adapter 执行有界委派。若以后安装 Kimi Code，先单独核对其权限模式和 Skill/MCP 加载方式，再确定是否增加客户端 adapter。

## 支持边界

Codex CLI 的本机工具发现与主动使用分别记录。Codex 桌面端、自定义网关、ChatGPT Work 和 DSH 都有独立兼容性状态。项目 Skill 文件存在不等于某客户端已成功加载它。
