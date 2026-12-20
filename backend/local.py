"""Start the loopback service before a global MCP bridge needs it."""

import os
import subprocess
import sys
import time
from pathlib import Path

from run import running

ROOT = Path(__file__).resolve().parents[1]


def ensure_service(port=8756):
    base = f"http://127.0.0.1:{port}/"
    if running(base):
        return
    try:
        subprocess.Popen(
            [sys.executable, "-X", "utf8", "run.py", "--port", str(port)],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except OSError:
        raise RuntimeError("无法启动本机 Agora 服务。") from None
    for _ in range(100):
        if running(base):
            return
        time.sleep(0.15)
    raise RuntimeError("Agora 未能在 15 秒内启动，请检查本机服务与前端构建。")
