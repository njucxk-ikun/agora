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
from .local import ensure_service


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
        # A long-lived client can outlive the local service. Only probe before
        # submitting a request. Never replay a POST with an uncertain outcome.
        if directory.resolve() == (ROOT / "data").resolve():
            await asyncio.to_thread(ensure_service, port)
        try:
            token = (directory / f"bridge-{port}.token").read_text("ascii")
            async with httpx.AsyncClient(
                trust_env=False, timeout=27, follow_redirects=False
            ) as client:
                response = await client.post(
                    f"http://127.0.0.1:{port}/api/bridge/{name}",
                    headers={"X-Agora": "1", "Authorization": "Bearer " + token},
                    json=spec.model_dump(),
                )
            data = response.json()
        except (OSError, ValueError, httpx.HTTPError):
            raise ValueError(
                "无法连接本机 Agora。请启动 start.cmd，检查端口与版本。"
            ) from None
        if not response.is_success:
            raise ValueError(data.get("detail", "后台无法完成操作。")[:200])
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
    try:
        ensure_service(args.port)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    server = make_server(args.port, args.directory)
    async with stdio_server() as (rx, tx):
        await server.run(rx, tx, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
