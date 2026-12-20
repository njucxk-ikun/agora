# 客户端集成状态

## Codex

Codex 可通过个人级 MCP 配置连接 Agora，并使用 `agora-router` Skill。连接桥会启动本机服务。工具发现与模型主动调用需要分别验证。

## ChatGPT Work

当前 Agora 仅监听 `127.0.0.1`。没有为托管 ChatGPT Work 建立可访问本机服务的 MCP connector，也没有开放公网 tunnel。即使把路由提示放入 Work 的个人指令，提示本身不会让云端对话访问本地服务。该客户端状态为未连接。

## DeepSeek Harness

Agora 通过 DeepSeek API 执行委派，无需安装厂商的桌面客户端。

## Kimi Code

Agora 通过 Kimi API 执行委派。接入 CLI 前仍需验证该客户端的权限模式和工具发现方式。

## 支持边界

Codex CLI 的本机工具发现与主动使用分别记录。Codex 桌面端、自定义网关、ChatGPT Work 和 DSH 都有独立兼容性状态。项目 Skill 文件存在不等于某客户端已成功加载它。
