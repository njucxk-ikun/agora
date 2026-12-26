"""Small local fallback for Codex sessions that cannot discover a project MCP server."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from backend.catalog import TOOLS


async def invoke(name, arguments, port=8756, directory=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    args = ["-X", "utf8", "-m", "backend.bridge", "--port", str(port)]
    if directory:
        args += ["--directory", str(directory)]
    params = StdioServerParameters(
        command=sys.executable, cwd=str(Path(__file__).resolve().parent), args=args
    )
    async with stdio_client(params) as (rx, tx), ClientSession(rx, tx) as client:
        await client.initialize()
        result = await client.call_tool(name, arguments)
        return result.isError, result.content[0].text


def main():
    parser = argparse.ArgumentParser(
        description="Agora 本地工具。用 --schema 查看约束，参数为一个 JSON 对象。"
    )
    parser.add_argument("tool", nargs="?", choices=TOOLS)
    parser.add_argument(
        "args", nargs="?", default="{}", help="JSON 或 - 从标准输入接收"
    )
    parser.add_argument("--schema", action="store_true")
    args = parser.parse_args()
    if not args.tool:
        for name, (_, description) in TOOLS.items():
            print(name, description)
        return
    if args.schema:
        print(json.dumps(TOOLS[args.tool][0].model_json_schema(), ensure_ascii=False))
        return
    try:
        obj = json.loads(sys.stdin.read(64000) if args.args == "-" else args.args)
        if not isinstance(obj, dict):
            raise ValueError()
    except ValueError:
        raise SystemExit("需要一个 JSON 对象。")
    # On Windows the MCP SDK owns the stdio child's lifetime. Start the
    # shared server outside that transient child so it survives CLI exit.
    from backend.local import ensure_service

    try:
        ensure_service()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    try:
        failed, message = asyncio.run(asyncio.wait_for(invoke(args.tool, obj), 40))
    except Exception:
        raise SystemExit("本机工具未完成。请先查后台记录，避免重复付费。") from None
    print(message)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
