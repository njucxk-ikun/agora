"""Provider boundary. No raw provider diagnostics or event logs leave this file."""

import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
from urllib.parse import urlparse
import httpx
from .store import ROOT

HOSTS = {
    "deepseek": "https://api.deepseek.com/chat/completions",
    "kimi": "https://api.moonshot.cn/v1/chat/completions",
}
FILES = {"deepseek": "Deepseek.txt", "kimi": "Kimi.txt"}
ENV = {"deepseek": "DEEPSEEK_API_KEY", "kimi": "MOONSHOT_API_KEY"}


class ServiceError(Exception):
    pass


def codex_info():
    path = (
        Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "config.toml"
    )
    try:
        cfg = (
            tomllib.loads(path.read_text(encoding="utf-8-sig"))
            if path.is_file()
            else {}
        )
    except (OSError, ValueError):
        return "配置无法解析", []
    provider = cfg.get("model_provider", "openai")
    section = cfg.get("model_providers", {}).get(provider, {})
    base = (
        section.get("base_url")
        or cfg.get("openai_base_url")
        or os.getenv("OPENAI_BASE_URL", "")
    )
    return urlparse(base).hostname or (
        "OpenAI 默认" if provider == "openai" else "自定义"
    ), [name for name in cfg.get("mcp_servers", {}) if re.fullmatch(r"[\w-]+", name)]


def codex_cmd():
    path = shutil.which("codex.cmd") if os.name == "nt" else None
    if path:
        cli = Path(path).parent / "node_modules/@openai/codex/bin/codex.js"
        if cli.is_file() and shutil.which("node"):
            return [shutil.which("node"), str(cli)]
    binary = shutil.which("codex.exe" if os.name == "nt" else "codex")
    return [binary] if binary else []


class Providers:
    def __init__(self):
        self.session = {}

    def key(self, name):
        if name in self.session:
            return self.session[name]
        key = os.getenv(ENV[name], "").strip()
        if not key:
            try:
                key = (
                    (ROOT / "key" / FILES[name]).read_text(encoding="utf-8-sig").strip()
                )
            except (OSError, UnicodeError):
                return ""
        return key if re.fullmatch(r"[a-zA-Z0-9._~-]{12,300}", key) else ""

    def status(self):
        return {
            "codex": bool(codex_cmd()),
            "origin": codex_info()[0],
            **{name: bool(self.key(name)) for name in FILES},
        }

    async def turn(self, provider, model, payload, limit):
        """One external request. Round trips never need private reasoning fields."""
        key = self.key(provider)
        if not key:
            raise ServiceError("模型未配置。")
        body = dict(payload, model=model, stream=False)
        if provider == "deepseek":
            body.update(max_tokens=limit, reasoning_effort="low")
        else:
            body["max_completion_tokens"] = limit
            if model.startswith("kimi-k3"):
                body["reasoning_effort"] = "low"
        try:
            async with httpx.AsyncClient(timeout=150, follow_redirects=False) as client:
                res = await client.post(
                    HOSTS[provider],
                    json=body,
                    headers={"Authorization": "Bearer " + key},
                )
            if res.status_code != 200:
                raise ServiceError(
                    f"模型请求失败 HTTP {res.status_code}，请核实模型、参数与账单。"
                )
            return normalize_turn(res.json())
        except (httpx.HTTPError, OSError) as exc:
            raise ServiceError("连接中断，计费情况待核查。") from exc
        except (ValueError, TypeError, AttributeError) as exc:
            raise ServiceError("响应格式异常，未重新发送。") from exc

    async def call(self, provider, role, system, prompt, cfg, demo):
        if demo:
            await asyncio.sleep(0.65)
            return demo_answer(role), "本地演示", {}
        if provider == "codex":
            return await codex(system + "\n\n" + prompt)
        model = cfg[provider]
        key = self.key(provider)
        if not key:
            raise ServiceError("请在设置中配置相应的 API 密钥。")
        idle = role == "idle"
        data = dict(
            model=model,
            messages=[
                dict(role="system", content=system),
                dict(role="user", content=prompt),
            ],
            stream=False,
        )
        if provider == "deepseek":
            data["max_tokens"] = 180 if idle else cfg.get("max_tokens", 4096)
            if idle:
                data["thinking"] = {"type": "disabled"}
            else:
                data["reasoning_effort"] = "low"
        else:
            data["max_completion_tokens"] = (
                1024 if idle else cfg.get("max_tokens", 4096)
            )
            if model.startswith("kimi-k3"):
                data["reasoning_effort"] = "low"
        try:
            async with httpx.AsyncClient(timeout=150, follow_redirects=False) as client:
                res = await client.post(
                    HOSTS[provider],
                    json=data,
                    headers={"Authorization": "Bearer " + key},
                )
            if res.status_code != 200:
                tip = {
                    400: "请核对模型与参数",
                    401: "请核对密钥与所属平台",
                    402: "请检查余额",
                    403: "请核对权限",
                    404: "请检查模型是否可用",
                    429: "请稍后再试或核对限额",
                }
                raise ServiceError(
                    f"HTTP {res.status_code} · "
                    + tip.get(res.status_code, "服务不可用")
                )
            obj = res.json()
            choice = obj["choices"][0]
            text = choice["message"]["content"]
            if (
                choice.get("finish_reason") != "stop"
                or not isinstance(text, str)
                or not text.strip()
            ):
                raise ServiceError("回答缺失或被截断，请缩短输入后重试。")
            usage = obj.get("usage") or {}
            tokens = {
                name: usage[src]
                for name, src in (
                    ("input", "prompt_tokens"),
                    ("output", "completion_tokens"),
                )
                if isinstance(usage.get(src), int)
            }
            if len(tokens) != 2:
                tokens = {}
            return text.strip(), obj.get("model") or model, tokens
        except (httpx.HTTPError, OSError) as exc:
            raise ServiceError("连接失败或超时，请核对网络与账单。") from exc
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            raise ServiceError("服务响应格式异常。") from exc


def normalize_turn(obj):
    usage = obj.get("usage") or {}
    tokens = {}
    for key, alias in (
        ("input_tokens", "prompt_tokens"),
        ("output_tokens", "completion_tokens"),
    ):
        v = usage.get(alias, usage.get(key))
        if type(v) is int and v >= 0:
            tokens[key] = v
    result = dict(tokens=tokens if len(tokens) == 2 else {}, actions=[], error="")
    try:
        choice = obj["choices"][0]
        msg = choice["message"]
        if choice["finish_reason"] not in ("stop", "tool_calls", "function_call"):
            result["error"] = "输出截断或被拒绝，请核对单轮预算。"
            return result
        calls = msg.get("tool_calls") or []
        if not calls and msg.get("function_call"):
            calls = [{"function": msg["function_call"]}]
        if not calls:
            # Some compatible endpoints return the submit body directly.
            if choice["finish_reason"] != "stop":
                raise ValueError()
            calls = [{"function": {"name": "submit", "arguments": msg["content"]}}]
        if not 1 <= len(calls) <= 6:
            raise ValueError()
        for item in calls:
            fn = item["function"]
            data = fn["arguments"]
            args = json.loads(data) if isinstance(data, str) else data
            if not isinstance(args, dict) or not isinstance(fn["name"], str):
                raise ValueError()
            result["actions"].append(dict(name=fn["name"], args=args))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        result.update(error="模型没有返回完整的工具调用或结构化交付。", actions=[])
    return result


async def codex(prompt):
    prefix = codex_cmd()
    if not prefix:
        raise ServiceError("未找到 Codex CLI，请先安装。")
    host, servers = codex_info()
    if host == "配置无法解析":
        raise ServiceError("Codex 配置无法解析。")
    args = prefix + [
        "exec",
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--json",
        "-o",
        "result.md",
        "-c",
        "features.shell_tool=false",
        "-c",
        "features.multi_agent=false",
        "-c",
        'web_search="disabled"',
    ]
    for name in servers:
        args += ["-c", f"mcp_servers.{name}.enabled=false"]
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() not in {*ENV.values(), "KIMI_API_KEY", "CODEX_THREAD_ID"}
    }
    with tempfile.TemporaryDirectory(prefix="agora-") as wd:
        proc = await asyncio.create_subprocess_exec(
            *args,
            "-",
            cwd=wd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            raw, _ = await asyncio.wait_for(
                proc.communicate(prompt.encode("utf-8")), timeout=240
            )
        except (asyncio.CancelledError, asyncio.TimeoutError):
            if proc.returncode is None:
                if os.name == "nt":
                    kill = await asyncio.create_subprocess_exec(
                        "taskkill.exe",
                        "/PID",
                        str(proc.pid),
                        "/T",
                        "/F",
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    await kill.wait()
                elif proc.returncode is None:
                    proc.kill()
                await proc.wait()
            raise
        file = Path(wd) / "result.md"
        if proc.returncode or not file.is_file():
            raise ServiceError(
                "Codex 无法返回结果，请检查 CLI 登录、提供方网络及额度。"
            )
        result = file.read_text(encoding="utf-8-sig").strip()
        if not result:
            raise ServiceError("Codex 返回空内容。")
        tokens = {}
        for line in raw.splitlines():
            try:
                event = json.loads(line)
                if event.get("type") == "turn.completed":
                    u = event["usage"]
                    tokens = {
                        "input": int(u["input_tokens"]),
                        "output": int(u["output_tokens"]),
                    }
                    if "cached_input_tokens" in u:
                        tokens["cached"] = int(u["cached_input_tokens"])
            except (KeyError, AttributeError, TypeError, ValueError):
                continue
        return result, "Codex CLI · " + host, tokens


def demo_answer(role):
    return {
        "plan": "围绕 AI 与管理幅度，分别考察替代机制与反向因果，按可获取的数据验收。",
        "kimi": "材料没有排除团队扩张的影响。先扩大团队的公司，可能更早引入 AI。",
        "deepseek": "预测标准化业务中管理幅度扩大。比较分批上线工具的部门，观察每名经理直接下属数量。",
        "idle": "我刚刚看了十分钟的云。它没交周报。",
        "solo": DEMO,
        "final": DEMO,
    }[role]


DEMO = """## AI 会让一位经理带更多人吗？

**这是一份固定演示。** 可把管理幅度定义为每位经理直接汇报的员工人数，区分岗位减少与职能变化。

### 机制与反例
AI 可能降低协调成本，但团队扩张也可能推动 AI 采用。两个方向都符合表面现象。

### 最小验证方案
比较分批上线工具的同类部门，检查上线前的趋势、团队规模与人员流动。若缺乏可比对照，只报告相关性。"""
