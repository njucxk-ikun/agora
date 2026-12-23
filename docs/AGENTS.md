# 文档维护约定

遵循仓库根目录 `AGENTS.md`。文档必须描述当前实现，区分已验证能力、历史记录、设计假设和未验证事项。涉及行为、工具合同、目录授权、预算或 provider 数据流的变化，要同步检查 `PRODUCT.md`、`ARCHITECTURE.md`、`SECURITY.md`、`MCP.md`、`VALIDATION.md`、`ROADMAP.md` 与 `CHANGELOG.md`。

不要把一次虚构题联调写成研究质量或效率提升证据。价格表未配置时明确写货币费用未定价。保留失败尝试、用量是否已知、付费工具是否消耗额度和每个客户端的兼容边界。

针对 Agora v1 工作令说明 `work_order`、`mission_status`、`mission_result` 和 `mission_control` 的责任分界。Codex 转译自然语言目标并核验结果，DeepSeek/Kimi 在授权工作令范围内连续执行。旧 `mission_start` 与短小单轮任务的 `agent_dispatch` 继续兼容。记录审批行为时说明 Agora 当前设置与 `confirm` 的影响，并区分目录授权和敏感资料外发许可。默认工作区写入只能发生在 `scratch`、`projects` 和 `outputs`。
