# Agora T0 源码基线与回滚

## 可复现基线

T0 修改前的 Agora v1.0.2 源码快照是 Git commit `7504686`，标签为 `agora-v1.0.2-baseline`。该标签只保存在本机仓库，没有推送到远程。标签保留了进入 T0 前的全部 v1.0.2 修改，便于审查和回滚。

验证环境如下。

| 项目 | 版本 |
|---|---|
| Windows | `10.0.26300.0` |
| Python | `3.11.5` |
| MCP SDK | `1.30.0` |
| FastAPI | `0.168.3` |
| Uvicorn | `0.58.0` |
| Pydantic | `2.14.4` |
| HTTPX | `0.29.0` |
| pytest | `9.2.0` |
| Ruff | `0.17.8` |
| Node.js | `24.21.0` |
| npm | `11.19.0` |

T0 前基线通过 58 项 pytest、4 项 Vitest、TypeScript 检查、Vite 生产构建和 Codex app-server 的无模型 MCP 只读调用。MCP transport 测试发现 22 个工具，并成功调用 `project_list` 与 `context_get`。当时的 transport 测试使用已运行的隔离服务，没有覆盖 stdio 客户端退出后的后台存活。它也没有覆盖真正的冷启动时限，因此不足以验收整个生命周期。

数据库迁移源文件最高为 `migrations/004.sql`。T0 修改不增加迁移，也不改变任务、项目或来源数据结构。`data`、`key`、`memory`、`workspace`、虚拟环境和前端依赖均被 Git 忽略，未纳入基线提交。

## T0 修改后的验证

从仓库根目录执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend tests run.py agora.py agora_codex.py
.\.venv\Scripts\python.exe -m ruff format --check backend tests run.py agora.py agora_codex.py
npm --prefix frontend test -- --run
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m tests.codex_transport
```

Python 版本和依赖锁定在 `requirements.lock`，Node 依赖锁定在 `frontend/package-lock.json`。T0 改动用临时数据库测试 MCP 冷启动，并确认 stdio 客户端退出后 loopback 服务仍在线。真实 provider 调用不属于 T0 验收。

## 回滚

T0 没有改写用户数据库，也没有新增迁移。回滚源码时先停止 Agora 服务，再在确认工作树干净后切换到基线标签。

```powershell
.\.venv\Scripts\python.exe run.py --stop
git switch --detach agora-v1.0.2-baseline
```

回到 T0 版本可切回 `main`。T0 版本所需的 Codex MCP 配置是 `startup_timeout_sec = 35` 与 `tool_timeout_sec = 60`。回滚到基线标签时，将 `~/.codex/config.toml` 中 Agora 项恢复为 25 和 35 秒。`data` 和 `key` 不需要移动或恢复。
