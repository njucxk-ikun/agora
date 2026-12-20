"""Codex app-server diagnostic, local JSON-RPC only. Never starts a model turn."""

import json
import subprocess
import tempfile
import threading
import queue
from pathlib import Path
from agora_codex import flags
from backend.providers import codex_cmd
from .test_bridge import fixture


def run():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        with fixture(root) as (port, pid, engine):
            args = (
                codex_cmd()
                + flags(port, root)
                + [
                    "-c",
                    "mcp_servers.node_repl.enabled=false",
                    "-c",
                    "mcp_servers.cua_repl.enabled=false",
                    "app-server",
                    "--stdio",
                ]
            )
            proc = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=root,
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


if __name__ == "__main__":
    run()
