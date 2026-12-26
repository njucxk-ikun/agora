"""Local stdio MCP. No provider keys, shell, direct database access or authorization tools."""

import argparse
import asyncio
import json
from pathlib import Path
import httpx
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server
from pydantic import ValidationError
from .catalog import TOOLS
from .store import ROOT
from .local import MCP_HEALTH_TIMEOUT, MCP_REQUEST_TIMEOUT, ensure_service


async def forward(port, directory, name, spec):
    local = directory.resolve() == (ROOT / "data").resolve()
    await asyncio.to_thread(ensure_service, port, autostart=local)
    try:
        token = (directory / f"bridge-{port}.token").read_text("ascii")
    except FileNotFoundError:
        raise ValueError("MCP 桥接文件缺失，请核对服务目录与端口。") from None
    except (OSError, UnicodeError):
        raise ValueError("MCP 桥接文件不可读，请检查目录权限。") from None
    if len(token) != 48 or not all(c.isalnum() or c in "_-" for c in token):
        raise ValueError("MCP 桥接文件格式异常，未发送请求。")
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}/api/bridge/",
        headers={"X-Agora": "1", "Authorization": "Bearer " + token},
        trust_env=False,
        timeout=MCP_REQUEST_TIMEOUT,
        follow_redirects=False,
    ) as client:
        try:
            health = await client.get("health", timeout=MCP_HEALTH_TIMEOUT)
            if health.status_code == 403:
                raise RuntimeError("MCP 身份校验失败，请核对服务目录和端口。")
            if not health.is_success or health.json().get("ready") is not True:
                raise RuntimeError("MCP 桥接尚未就绪，未发送工具请求。")
        except (httpx.HTTPError, ValueError, AttributeError):
            raise ValueError("MCP 身份自检未完成，未发送工具请求。") from None
        try:
            response = await client.post(name, json=spec.model_dump())
            data = response.json()
        except (httpx.HTTPError, ValueError):
            raise ValueError(
                "工具请求结果未知，未自动重发。请先核对任务记录和费用。"
            ) from None
    if not response.is_success:
        if response.status_code == 403:
            raise ValueError("MCP 请求被拒绝，请核对服务状态。")
        if response.status_code >= 500:
            raise ValueError("后台请求异常，结果未知。请先核对任务记录，未自动重发。")
        raise ValueError(str(data.get("detail", "后台无法完成操作。"))[:200])
    return data


def make_server(port, directory):
    server = Server("agora")

    @server.list_tools()
    async def tools():
        return [
            types.Tool(
                name=name,
                description=description,
                inputSchema=schema.model_json_schema(),
            )
            for name, (schema, description) in TOOLS.items()
        ]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        try:
            spec = TOOLS[name][0].model_validate(arguments)
        except (ValidationError, KeyError):
            raise ValueError("未知工具或参数错误。") from None
        data = await forward(port, directory, name, spec)
        return [
            types.TextContent(
                type="text",
                text=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
            )
        ]

    return server


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=8756, type=int)
    parser.add_argument("--directory", default=ROOT / "data", type=Path)
    args = parser.parse_args()
    if args.directory.resolve() == (ROOT / "data").resolve():
        try:
            ensure_service(args.port)
        except RuntimeError as exc:
            # Keep stdio available for diagnosis and subsequent recovery.
            import sys

            print(str(exc), file=sys.stderr)
    server = make_server(args.port, args.directory)
    async with stdio_server() as (rx, tx):
        await server.run(rx, tx, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
