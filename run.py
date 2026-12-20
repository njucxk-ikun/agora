"""Launch a single local workspace. No remote shutdown endpoint."""

import argparse
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
import uvicorn

ROOT = Path(__file__).resolve().parent


def running(url):
    try:
        # Keep localhost probes away from system HTTP proxies.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=1) as r:
            return b"agora-app" in r.read(4096)
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--port", type=int, default=8756)
    opts = parser.parse_args()
    base = f"http://127.0.0.1:{opts.port}/"
    stop_request = ROOT / "data" / f"stop-{opts.port}.request"
    if opts.stop:
        if running(base):
            stop_request.touch()
            print("已请求停止本机 Agora。")
        return
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("请先运行 setup.cmd 构建前端")
    if running(base):
        if opts.open:
            webbrowser.open(base)
        return
    stop_request.parent.mkdir(exist_ok=True)
    stop_request.unlink(missing_ok=True)
    from backend.app import create_app

    server = uvicorn.Server(
        uvicorn.Config(
            create_app(port=opts.port),
            host="127.0.0.1",
            port=opts.port,
            access_log=False,
            timeout_graceful_shutdown=4,
        )
    )

    def monitor():
        opened = False
        while not server.should_exit:
            if stop_request.is_file():
                server.should_exit = True
                stop_request.unlink(missing_ok=True)
                return
            if opts.open and server.started and not opened:
                webbrowser.open(base)
                opened = True
            time.sleep(0.5)

    threading.Thread(target=monitor, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
