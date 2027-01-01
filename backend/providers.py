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

# Native limits published for the configured first-party model families. Unknown
# model aliases use the provider's own defaults rather than an Agora-side cap.
NATIVE_CAPABILITIES = {
    "deepseek": {"context": 1_000_000, "output": 384_000},
    "kimi-k3.1-pro": {"context": 1_000_000, "output": 1_048_576},
}


class ServiceError(Exception):
    pass


def _safe_provider_tag(value):
    if not isinstance(value, str) or not value:
        return None
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)[:80]


def _codex_failure(stderr, returncode, *, missing_output=False):
    """Classify CLI failures without retaining stderr, prompts, URLs, or credentials."""
    if isinstance(stderr, bytes):
        message = stderr.decode("utf-8", errors="replace")
    else:
        message = str(stderr or "")
    message = message[-8192:].casefold()
    categories = (
        (
            (
                "unknown argument",
                "unexpected argument",
                "does not support",
                "unsupported",
            ),
            "CLI 参数或版本不兼容",
        ),
        (
            (
                "unauthorized",
                "authentication",
                "invalid api key",
                "not logged in",
                "sign in",
                "http 401",
                "status 401",
            ),
            "认证或登录状态",
        ),
        (
            (
                "http 402",
                "http 429",
                "status 402",
                "status 429",
                "rate limit",
                "quota",
                "insufficient balance",
            ),
            "服务商额度或请求限制",
        ),
        (
            (
                "connection refused",
                "network error",
                "timed out",
                "timeout",
                "tls",
                "dns",
                "failed to connect",
            ),
            "网络连接",
        ),
        (
            ("context length", "maximum context", "prompt too long", "too many tokens"),
            "请求超出模型上下文限制",
        ),
    )
    category = next(
        (label for needles, label in categories if any(n in message for n in needles)),
        "未分类 CLI 或 provider 错误",
    )
    if missing_output and not message and not returncode:
        category = "CLI 未生成结果文件"
    return (
        f"Codex CLI 执行失败（退出码 {returncode}，类别：{category}）。"
        "原始错误内容未保存，避免记录认证或请求信息。"
    )


def _provider_failure(response):
    """Keep useful HTTP diagnostics without persisting raw provider responses."""
    payload = {}
    try:
        body = response.json()
        if isinstance(body, dict):
            error = body.get("error")
            if isinstance(error, dict):
                payload = error
            elif isinstance(error, str):
                payload = {"message": error}
    except (ValueError, TypeError, AttributeError):
        pass

    code = payload.get("code")
    error_type = payload.get("type")
    message = payload.get("message")
    status = response.status_code
    combined = " ".join(
        value for value in (code, error_type, message) if isinstance(value, str)
    ).lower()
    category = {
        400: "请求或参数错误",
        401: "身份验证失败",
        402: "账户余额或计费问题",
        403: "账户权限或策略限制",
        404: "接口或模型不可用",
    }.get(status)
    if status == 429:
        if any(word in combined for word in ("quota", "balance", "credit", "billing")):
            category = "账户额度或计费限制"
        elif any(
            word in combined
            for word in ("rate", "rpm", "tpm", "limit", "capacity", "overload")
        ):
            category = "请求频率或服务容量限制"
        else:
            category = "请求被限流，服务方未返回可分类原因"
    elif status >= 500:
        category = "服务方内部错误"
    category = category or "服务请求失败"

    details = [f"HTTP {status}", category]
    for name, value in (("error_code", code), ("error_type", error_type)):
        tag = _safe_provider_tag(value)
        if tag:
            details.append(f"{name}={tag}")
    for header, label in (
        ("retry-after", "retry_after"),
        ("x-request-id", "request_id"),
        ("request-id", "request_id"),
        ("x-trace-id", "trace_id"),
        ("x-kimi-request-id", "request_id"),
    ):
        value = response.headers.get(header)
        tag = _safe_provider_tag(value)
        if tag and not any(item.startswith(label + "=") for item in details):
            details.append(f"{label}={tag}")
    return "模型请求失败，" + "，".join(details) + "。"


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

    def available(self, name):
        if name == "codex":
            return bool(codex_cmd()) and codex_info()[0] != "配置无法解析"
        return bool(self.key(name))

    @staticmethod
    def model_label(name):
        if name == "codex":
            host, _ = codex_info()
            return "Codex CLI · " + host
        return name

    def status(self):
        return {
            "codex": self.available("codex"),
            "origin": codex_info()[0],
            **{name: bool(self.key(name)) for name in FILES},
        }

    @staticmethod
    def capabilities(provider, model):
        if provider == "deepseek" and model.startswith("deepseek-"):
            return NATIVE_CAPABILITIES["deepseek"]
        if provider == "kimi" and model.startswith("kimi-k3.1-pro"):
            return NATIVE_CAPABILITIES["kimi-k3.1-pro"]
        return {"context": None, "output": None}

    @classmethod
    def context_window(cls, provider, model):
        return cls.capabilities(provider, model)["context"]

    @classmethod
    def output_limit(cls, provider, model):
        return cls.capabilities(provider, model)["output"]

    async def turn(self, provider, model, payload, limit):
        """One external request. Round trips never need private reasoning fields."""
        if provider == "codex":
            return await codex_turn(payload, limit)
        key = self.key(provider)
        if not key:
            raise ServiceError("模型未配置。")
        body = dict(payload, model=model, stream=False)
        if limit is not None:
            body[
                "max_tokens" if provider == "deepseek" else "max_completion_tokens"
            ] = limit
        try:
            async with httpx.AsyncClient(
                timeout=None, follow_redirects=False
            ) as client:
                res = await client.post(
                    HOSTS[provider],
                    json=body,
                    headers={"Authorization": "Bearer " + key},
                )
            if res.status_code != 200:
                raise ServiceError(_provider_failure(res))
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
            if idle:
                data["max_tokens"] = 180
                data["thinking"] = {"type": "disabled"}
            elif cfg.get("max_tokens") is not None:
                data["max_tokens"] = cfg["max_tokens"]
            elif self.output_limit(provider, model) is not None:
                data["max_tokens"] = self.output_limit(provider, model)
        else:
            if idle:
                data["max_completion_tokens"] = 1024
            elif cfg.get("max_tokens") is not None:
                data["max_completion_tokens"] = cfg["max_tokens"]
            elif self.output_limit(provider, model) is not None:
                data["max_completion_tokens"] = self.output_limit(provider, model)
        try:
            async with httpx.AsyncClient(
                timeout=None, follow_redirects=False
            ) as client:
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
    result = dict(
        tokens=tokens if len(tokens) == 2 else {},
        actions=[],
        error="",
        error_kind="",
    )
    try:
        choice = obj["choices"][0]
        msg = choice["message"]
        if choice["finish_reason"] not in ("stop", "tool_calls", "function_call"):
            if choice["finish_reason"] == "length":
                result.update(
                    error="模型输出触及本次请求的原生长度上限。",
                    error_kind="truncated",
                )
            else:
                result.update(
                    error="模型请求被服务商拒绝或过滤。",
                    error_kind="rejected",
                )
            return result
        calls = msg.get("tool_calls") or []
        if not calls and msg.get("function_call"):
            calls = [{"function": msg["function_call"]}]
        if not calls:
            # Text-only compatible responses become a normal report candidate.
            content = msg.get("content")
            if (
                choice["finish_reason"] != "stop"
                or not isinstance(content, str)
                or not content.strip()
            ):
                raise ValueError()
            calls = [
                {
                    "function": {
                        "name": "finish",
                        "arguments": json.dumps(
                            {"content": content}, ensure_ascii=False
                        ),
                    }
                }
            ]
        if not calls:
            raise ValueError()
        for item in calls:
            fn = item["function"]
            data = fn["arguments"]
            args = json.loads(data) if isinstance(data, str) else data
            if not isinstance(args, dict) or not isinstance(fn["name"], str):
                raise ValueError()
            result["actions"].append(dict(name=fn["name"], args=args))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        result.update(
            error="模型没有返回完整的工具调用或可保存的交付。",
            error_kind="invalid_delivery",
            actions=[],
        )
    return result


def codex_action_schema(tools):
    variants = []
    for item in tools:
        function = item.get("function", {})
        name = function.get("name")
        parameters = function.get("parameters")
        if not isinstance(name, str) or not isinstance(parameters, dict):
            continue
        variants.append(
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "enum": [name]},
                    "args": parameters,
                },
                "required": ["name", "args"],
                "additionalProperties": False,
            }
        )
    if not variants:
        raise ServiceError("Codex 工作包没有获准的 Agora 工具。")
    return {
        "type": "object",
        "properties": {
            "actions": {
                "type": "array",
                "items": {"anyOf": variants},
                "minItems": 1,
            }
        },
        "required": ["actions"],
        "additionalProperties": False,
    }


async def codex_turn(payload, limit):
    tools = payload.get("tools")
    messages = payload.get("messages")
    if (
        not isinstance(tools, list)
        or not isinstance(messages, list)
        or len(messages) < 2
    ):
        raise ServiceError("Codex 工作包请求格式异常。")
    schema = codex_action_schema(tools)
    prompt = (
        "你是 Agora 的一个 Codex 执行者。本轮只返回符合 JSON Schema 的 actions 对象。"
        "每个 action 只能使用下面授权的工具名与参数。工具调用结果会在下一轮作为 observation 提供。"
        "不要尝试运行 shell、联网、调用 MCP 或读取本机文件。不要输出推理过程或 Markdown。\n\n"
        "工作包执行指引\n"
        + str(messages[0].get("content", ""))
        + "\n\n工作令、合同与已授权观察\n"
        + str(messages[1].get("content", ""))
        + "\n\n本轮可用工具\n"
        + json.dumps(tools, ensure_ascii=False)
    )
    if limit is not None:
        prompt += f"\n\n本轮输出预算约为 {limit} token，请据此组织 action。"
    prompt += (
        "\n\n最终答复必须是一个 JSON 对象，顶层只包含 actions 数组。"
        "每个元素包含 name 和 args，name 必须属于上面的授权工具。"
        "args 必须符合相应工具参数定义。不得添加 Markdown 围栏或其他文本。\n"
        "JSON Schema：" + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    )
    result_text, _, usage = await codex(prompt, timeout=None)
    tokens = {}
    if type(usage.get("input")) is int and type(usage.get("output")) is int:
        tokens = {
            "input_tokens": usage["input"],
            "output_tokens": usage["output"],
        }
    try:
        result = json.loads(result_text)
        actions = result["actions"]
        allowed = {item["function"]["name"] for item in tools}
        if not isinstance(actions, list) or not actions:
            raise ValueError()
        if any(
            not isinstance(action, dict)
            or action.get("name") not in allowed
            or not isinstance(action.get("args"), dict)
            for action in actions
        ):
            raise ValueError()
    except (ValueError, TypeError, KeyError, AttributeError):
        return {
            "tokens": tokens,
            "actions": [],
            "error": "Codex 没有返回符合工作包工具合同的 JSON action。",
            "error_kind": "invalid_delivery",
        }
    return {"tokens": tokens, "actions": actions, "error": "", "error_kind": ""}


async def codex(prompt, timeout=240):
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
            stderr=asyncio.subprocess.PIPE,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            communication = proc.communicate(prompt.encode("utf-8"))
            raw, stderr = (
                await asyncio.wait_for(communication, timeout=timeout)
                if timeout is not None
                else await communication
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
                _codex_failure(
                    stderr,
                    proc.returncode,
                    missing_output=not file.is_file(),
                )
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
