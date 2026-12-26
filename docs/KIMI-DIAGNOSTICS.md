# Kimi API 诊断

Agora 将 API 密钥存在内存中读取和使用，不会打印密钥。诊断脚本只访问固定的 Moonshot 官方 HTTPS 地址，不接受自定义 URL，不跟随重定向，也不会自动重试。

## 只检查密钥和可用模型

在 Agora 仓库根目录运行：

```powershell
& '.\.venv\Scripts\python.exe' scripts\diagnose_kimi.py
```

该模式请求 `GET /v1/models`，确认认证状态并列出该密钥可见的模型 ID。它不调用聊天补全接口。

## 验证一次真实聊天请求

```powershell
& '.\.venv\Scripts\python.exe' scripts\diagnose_kimi.py --send-small-request
```

该模式在模型目录检查成功后，最多发出一次合成请求。默认将输出上限设为 64 token，可用 `--max-output-tokens` 在 16 到 256 之间调整。请求正文只要求模型返回 `OK`。如当前模型目录检查返回认证失败、账户限制、限流或服务端错误，聊天请求会跳过，避免重复触发同一问题。

诊断结果会包含 HTTP 状态、模型是否可见、是否完成回答、用量、允许展示的限流标头、脱敏后的错误码/类型和请求 ID。原始响应正文、回答内容、授权标头和 API 密钥均不会显示或写入文件。响应中的自然语言错误仅用于内存中的粗分类。

HTTP 429 仍可能没有足够信息分类。若 Moonshot 不提供可识别的结构化 `error.code` 或 `error.type`，结果会明确标为原因未暴露。请求 ID 可用于向 Moonshot 支持渠道核查。

## 本机验证记录

2026-12-25 对已配置的 `kimi-k3.1-pro` 完成验证。模型目录返回 `kimi-k3` 和 `kimi-k3.1-pro`，表示当前密钥有效且目标模型可见。

- 一个 16 token 输出上限的补全请求返回 HTTP 200，但以 `finish_reason=length` 截断，使用 90 输入和 16 输出 token。它证明请求到达模型服务，没有证明返回完成。
- 随后一个 64 token 上限的补全请求返回 HTTP 200、`finish_reason=stop`，使用 90 输入和 50 输出 token。该回答完成。
- 两次请求均无自动重试。每个小额补全都可能计费，以 Moonshot 账单为准。

这证明检查时刻密钥、模型可用性和聊天补全链路都正常。它不揭示历史那次 429 的确切子因。Agora 旧实现只记录了 HTTP 429，没有保存响应类型、错误码或限流标头，因此无法事后区分请求频率限制、服务容量限制和账户额度限制。

新的 Agora provider 失败事件会保留安全的错误码、类型、`Retry-After` 和请求 ID，不保存原始响应正文。若下一次仍遇到 429，可根据事件中的结构化信息进一步定位。
