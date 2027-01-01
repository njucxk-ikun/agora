"""Codex app-server diagnostic, local JSON-RPC only. Never starts a model turn."""

import json
import os
import time
import subprocess
import tempfile
import threading
import queue
from pathlib import Path
from agora_codex import flags
from backend.catalog import TOOLS
from backend.providers import codex_cmd
from .test_bridge import fixture


def run():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with fixture(root) as (port, pid, engine):
            home = root / "codex-home"
            home.mkdir()
            args = codex_cmd() + flags(port, root) + ["app-server", "--stdio"]
            proc = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=root,
                env=dict(os.environ, CODEX_HOME=str(home)),
            )
            responses = queue.Queue()

            def read():
                for raw in proc.stdout:
                    try:
                        responses.put(json.loads(raw))
                    except ValueError:
                        pass
                responses.put({})

            threading.Thread(target=read, daemon=True).start()

            def rpc(id, method, **params):
                msg = {"method": method, "params": params}
                if id:
                    msg["id"] = id
                proc.stdin.write((json.dumps(msg) + "\n").encode())
                proc.stdin.flush()
                if not id:
                    return
                while True:
                    event = responses.get(timeout=40)
                    if not event:
                        raise ValueError(f"{method}: closed")
                    if event.get("id") == id:
                        if "error" in event:
                            raise ValueError(
                                (
                                    method,
                                    event["error"].get("code"),
                                    event["error"].get("message", "")[:160],
                                )
                            )
                        return event["result"]

            try:
                rpc(
                    1,
                    "initialize",
                    clientInfo=dict(name="agora_check", version="0.2"),
                    capabilities=dict(experimentalApi=True),
                )
                rpc(0, "initialized")
                thread = rpc(
                    2,
                    "thread/start",
                    ephemeral=True,
                    cwd=str(root),
                    sandbox="read-only",
                    approvalPolicy="never",
                )["thread"]["id"]
                listing = rpc(
                    3, "mcpServerStatus/list", serverName="agora", threadId=thread
                )
                print(
                    "inventory", [(d["name"], len(d["tools"])) for d in listing["data"]]
                )
                registered = next(
                    item["tools"] for item in listing["data"] if item["name"] == "agora"
                )
                assert set(registered) == set(TOOLS), (
                    "MCP inventory differs from the catalog"
                )
                for i, (name, params) in enumerate(
                    [("project_list", {}), ("context_get", {"project": pid})], 4
                ):
                    res = rpc(
                        i,
                        "mcpServer/tool/call",
                        threadId=thread,
                        server="agora",
                        tool=name,
                        arguments=params,
                    )
                    print(
                        name,
                        "match",
                        pid in json.dumps(res),
                        "error",
                        res.get("isError"),
                    )
                    assert not res.get("isError") and pid in json.dumps(res), name
                print(
                    "observed",
                    [(a["tool"], a["state"]) for a in engine.archive.activity(pid)],
                )
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=8)
                # On Windows CLI helpers may briefly retain the home directory
                # after the app-server exits. Wait for its handle before cleanup.
                if os.name == "nt":
                    for _ in range(100):
                        try:
                            home.rename(root / "closed-home")
                            break
                        except PermissionError:
                            time.sleep(0.1)
                    else:
                        raise RuntimeError("Codex diagnostic home still in use")


if __name__ == "__main__":
    run()
