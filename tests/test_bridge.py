"""Exercise the actual SDK, subprocess, loopback service and a temporary database."""

import asyncio
from contextlib import contextmanager
import json
import socket
import sys
import threading
import time
import uvicorn
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from backend.app import create_app
from backend.catalog import TOOLS
from backend.store import ROOT
from .test_v02 import Mock


@contextmanager
def fixture(folder):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        app = create_app(folder / "isolated.sqlite", port=port)
        e = app.state.engine
        e.providers = app.state.service.web.providers = Mock()
        e.cfg.update(observer="off", chance=0)
        project = e.store.projects()[0]["id"]
        server = uvicorn.Server(
            uvicorn.Config(
                app, host="127.0.0.1", port=port, log_level="error", access_log=False
            )
        )
        thread = threading.Thread(
            target=server.run, kwargs=dict(sockets=[sock]), daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.1)
            assert server.started
            yield port, project, e
        finally:
            server.should_exit = True
            thread.join(timeout=6)


def test_real_stdio_no_paid_services(tmp_path):
    with fixture(tmp_path) as (port, pid, e):
        papers = tmp_path / "papers"
        papers.mkdir()
        (papers / "notes.txt").write_text(
            "fictional interview\nAI adoption and hiring\n", encoding="utf8"
        )
        rid = e.archive.bind(pid, str(papers))

        async def run():
            params = StdioServerParameters(
                command=sys.executable,
                cwd=str(ROOT),
                args=[
                    "-X",
                    "utf8",
                    "-m",
                    "backend.bridge",
                    "--port",
                    str(port),
                    "--directory",
                    str(tmp_path),
                ],
            )
            async with (
                stdio_client(params) as (rx, tx),
                ClientSession(rx, tx) as client,
            ):
                await client.initialize()
                assert len((await client.list_tools()).tools) == len(TOOLS)

                async def call(tool, **values):
                    if tool != "project_list":
                        values["project"] = pid
                    result = await client.call_tool(tool, values)
                    assert not result.isError, result.content[0].text
                    return json.loads(result.content[0].text)

                assert (await call("project_list"))["projects"][0]["id"] == pid
                assert (await call("context_get"))["roots"][0]["id"] == rid
                assert (await call("files_search", root=rid))["files"] == ["notes.txt"]
                src = await call("files_read", root=rid, path="notes.txt", start=2)
                assert src["locator"] == "L2–L2"
                t = await call(
                    "agent_dispatch",
                    request_id="test-001",
                    worker="kimi",
                    goal="check",
                    acceptance="counterexample",
                    reason="independent review",
                    sources=[src["id"]],
                )
                result = await call("agent_result", job=t["job"], wait_seconds=3)
                assert (
                    result["answer"].startswith("Short candidate")
                    and result["calls"] == 1
                )
                assert (
                    len(e.providers.calls) == 1
                    and "AI adoption" in e.providers.calls[0][2]
                    and "fictional interview" not in e.providers.calls[0][2]
                )
                assert not (await call("note_get", job=t["job"]))["notes"]

                async def mission_turn(provider, model, payload, limit):
                    return {
                        "tokens": {"input_tokens": 31, "output_tokens": 19},
                        "actions": [
                            {
                                "name": "submit",
                                "args": {
                                    "summary": "A candidate test result.",
                                    "method_summary": ["Use a synthetic example."],
                                    "findings": ["The tool loop returned a report."],
                                    "counterpoints": ["No real data were used."],
                                    "uncertainties": ["This checks plumbing only."],
                                    "sources": [],
                                    "acceptance": [
                                        {
                                            "criterion": "state a limitation",
                                            "state": "pass",
                                        }
                                    ],
                                    "files": [
                                        {
                                            "name": "report.md",
                                            "content": "Synthetic MCP mission output.",
                                        }
                                    ],
                                },
                            }
                        ],
                        "error": "",
                    }

                e.providers.turn = mission_turn
                mission = await call(
                    "mission_start",
                    request_id="stdio-mission",
                    goal="Verify a synthetic multi-step mission.",
                    acceptance=["state a limitation"],
                    packages=[
                        {
                            "worker": "kimi",
                            "goal": "Submit a bounded synthetic report.",
                        }
                    ],
                )
                key = dict(mission_id=mission["mission_id"])
                status = await call("mission_status", **key, wait_seconds=3)
                assert status["status"] == "review"
                result = await call("mission_result", **key)
                assert result["results"][0]["report"]["acceptance"] == [
                    {"criterion": "state a limitation", "state": "pass"}
                ]
                accepted = await call(
                    "mission_control",
                    **key,
                    action="accept",
                    feedback="Verified synthetic MCP result.",
                )
                assert accepted["status"] == "accepted"

        asyncio.run(run())
    assert not (tmp_path / f"bridge-{port}.token").exists()
