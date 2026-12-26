"""Launch Codex with a single process-local stdio server. Never persist user config."""

import json
import subprocess
import sys
from pathlib import Path
from backend.local import ensure_service
from backend.local import MCP_STARTUP_TIMEOUT, MCP_TOOL_TIMEOUT
from backend.providers import codex_cmd

BASE = Path(__file__).resolve().parent


def flags(port=8756, directory=None):
    args = ["-X", "utf8", "-m", "backend.bridge", "--port", str(port)]
    if directory:
        args.extend(["--directory", str(directory)])
    options = dict(
        command=sys.executable,
        args=args,
        cwd=str(BASE),
        startup_timeout_sec=MCP_STARTUP_TIMEOUT,
        tool_timeout_sec=MCP_TOOL_TIMEOUT,
        enabled=True,
    )
    return [
        item
        for name, value in options.items()
        for item in (
            "-c",
            "mcp_servers.agora." + name + "=" + json.dumps(value, ensure_ascii=False),
        )
    ]


def main():
    cmd = codex_cmd()
    if not cmd:
        raise SystemExit("未找到 Codex CLI")
    ensure_service()
    raise SystemExit(subprocess.call(cmd + flags() + sys.argv[1:], cwd=BASE))


if __name__ == "__main__":
    main()
