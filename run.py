"""Launch a single local workspace. No remote shutdown endpoint."""

import argparse
import socket
import threading
import time
import webbrowser
from pathlib import Path
import uvicorn
from backend.instance import InstanceBusy, exclusive
from backend.local import ensure_service, probe

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--port", type=int, default=8756)
    opts = parser.parse_args()
    base = f"http://127.0.0.1:{opts.port}/"
    stop_request = ROOT / "data" / f"stop-{opts.port}.request"
    if opts.stop:
        if probe(opts.port) != "offline":
            stop_request.touch()
            print("已请求停止本机 Agora。")
        return
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("请先运行 setup.cmd 构建前端")
    if probe(opts.port) == "offline":
        try:
            with exclusive(stop_request.parent / "agora.lock"), socket.socket() as sock:
                # Acquire the database lease and socket before Store recovery or
                # ASGI startup can touch task state and bridge credentials.
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    sock.bind(("127.0.0.1", opts.port))
                except OSError:
                    raise SystemExit(
                        "本机端口不可用，未打开数据库或更改桥接令牌。"
                    ) from None
                serve(opts, base, stop_request, sock)
                return
        except InstanceBusy:
            # Another launcher may still be starting up.
            pass
    ensure_service(opts.port, autostart=False)
    if opts.open:
        webbrowser.open(base)


def serve(opts, base, stop_request, sock):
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
    server.run(sockets=[sock])


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
