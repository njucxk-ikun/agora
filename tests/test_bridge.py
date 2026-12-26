"""Exercise the actual SDK, subprocess, loopback service and a temporary database."""

import asyncio
from contextlib import contextmanager
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from backend.app import create_app
from backend.catalog import TOOLS, Page
from backend.bridge import forward
from backend.instance import InstanceBusy
from backend.local import (
    MCP_HEALTH_TIMEOUT,
    MCP_REQUEST_TIMEOUT,
    MCP_STARTUP_TIMEOUT,
    MCP_TOOL_TIMEOUT,
    SERVICE_START_TIMEOUT,
    service_environment,
)
from backend.store import ROOT
from agora_codex import flags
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
                # A long-lived client must recover without restarting the server
                # or substituting its own token. Use only the disposable fixture.
                token_file = tmp_path / f"bridge-{port}.token"
                token_file.unlink()
                assert (await call("project_list"))["projects"][0]["id"] == pid
                token_file.write_bytes(b"invalid")
                assert (await call("context_get"))["roots"][0]["id"] == rid
                diagnostics = httpx.get(
                    f"http://127.0.0.1:{port}/api/diagnostics", trust_env=False
                ).json()
                assert (
                    diagnostics["bridge_status"] == "ready"
                    and diagnostics["bridge_repairs"] == 2
                )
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


def test_competing_lifespan_cannot_replace_or_remove_serving_token(tmp_path):
    first = create_app(tmp_path / "first.sqlite", port=9123)
    second = create_app(tmp_path / "second.sqlite", port=9123)
    base = "http://127.0.0.1:9123"
    with TestClient(first, base_url=base) as client:
        with pytest.raises(InstanceBusy):
            with TestClient(second, base_url=base):
                pytest.fail("A second lifespan took ownership")
        diag = client.get("/api/diagnostics").json()
        assert diag["bridge_status"] == "ready" and diag["bridge_repairs"] == 0
        headers = {
            "Authorization": "Bearer " + first.state.bridge_token,
            "X-Agora": "1",
        }
        assert client.get("/api/bridge/health").status_code == 403
        assert client.get("/api/bridge/health", headers=headers).json() == {
            "ready": True
        }
        assert client.get("/api/state").json()["bridge_last"] is None
        assert client.post(
            "/api/bridge/project_list", headers=headers, json={}
        ).is_success
        assert client.get("/api/diagnostics").json()["last"] is not None
    assert not (tmp_path / "bridge-9123.token").exists()
    with TestClient(second, base_url=base) as client:
        assert client.get("/api/bridge/health", headers=headers).status_code == 403
        assert client.get("/api/diagnostics").json()["bridge_status"] == "ready"


def test_uncertain_post_not_replayed(tmp_path, monkeypatch):
    attempts = []

    async def interrupted(client, url, **kwargs):
        attempts.append(url)
        raise httpx.ReadTimeout("test")

    with fixture(tmp_path) as (port, _, _):
        monkeypatch.setattr(httpx.AsyncClient, "post", interrupted)
        with pytest.raises(ValueError, match="结果未知"):
            asyncio.run(forward(port, tmp_path, "project_list", Page()))
    assert attempts == ["project_list"]


def test_wrong_directory_never_submits_tool(tmp_path):
    with fixture(tmp_path) as (port, _, _):
        wrong = tmp_path / "other"
        wrong.mkdir()
        with pytest.raises(ValueError, match="缺失"):
            asyncio.run(forward(port, wrong, "project_list", Page()))
        (wrong / f"bridge-{port}.token").write_bytes(b"x" * 48)
        with pytest.raises(RuntimeError, match="身份校验失败"):
            asyncio.run(forward(port, wrong, "project_list", Page()))
        assert (
            httpx.get(
                f"http://127.0.0.1:{port}/api/diagnostics", trust_env=False
            ).json()["last"]
            is None
        )


def test_mcp_timeouts_cover_cold_start_health_and_tool_request():
    assert MCP_STARTUP_TIMEOUT > SERVICE_START_TIMEOUT
    assert MCP_TOOL_TIMEOUT >= (
        SERVICE_START_TIMEOUT + MCP_HEALTH_TIMEOUT + MCP_REQUEST_TIMEOUT
    )
    settings = {}
    args = flags()
    for index, item in enumerate(args[:-1]):
        if item == "-c":
            name, value = args[index + 1].split("=", 1)
            if name.endswith(("startup_timeout_sec", "tool_timeout_sec")):
                settings[name.rsplit(".", 1)[-1]] = json.loads(value)
    assert settings == {
        "startup_timeout_sec": MCP_STARTUP_TIMEOUT,
        "tool_timeout_sec": MCP_TOOL_TIMEOUT,
    }


def test_service_environment_keeps_only_runtime_dependencies(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-provider-key")
    monkeypatch.setenv("BROWSER_USE_ACCESS_EXECUTOR_ID", "test-session-secret")
    env = dict(item.split("=", 1) for item in service_environment())
    assert env["DEEPSEEK_API_KEY"] == "test-provider-key"
    assert "BROWSER_USE_ACCESS_EXECUTOR_ID" not in env


def copy_runtime(root):
    for folder, glob in [("backend", "*.py"), ("migrations", "*.sql")]:
        (root / folder).mkdir(parents=True)
        for path in (ROOT / folder).glob(glob):
            shutil.copyfile(path, root / folder / path.name)
    shutil.copyfile(ROOT / "run.py", root / "run.py")
    dist = root / "frontend" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("agora-app", encoding="ascii")


@pytest.mark.skipif(os.name != "nt", reason="Windows MCP Job Object lifecycle")
def test_cold_stdio_service_survives_client_exit(tmp_path):
    root = tmp_path / "cold"
    root.mkdir()
    copy_runtime(root)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    async def run_client():
        params = StdioServerParameters(
            command=sys.executable,
            cwd=str(root),
            args=["-X", "utf8", "-m", "backend.bridge", "--port", str(port)],
        )
        async with (
            stdio_client(params) as (rx, tx),
            ClientSession(rx, tx) as client,
        ):
            await client.initialize()
            result = await client.call_tool("project_list", {})
            assert not result.isError
            return json.loads(result.content[0].text)

    data_dir = root / "data"
    try:
        result = asyncio.run(run_client())
        assert len(result["projects"]) == 1
        response = httpx.get(
            f"http://127.0.0.1:{port}/api/diagnostics",
            timeout=2,
            trust_env=False,
        )
        assert response.is_success
        assert response.json()["bridge_status"] == "ready"
    finally:
        stop_request = data_dir / f"stop-{port}.request"
        if data_dir.is_dir():
            stop_request.touch()
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                try:
                    httpx.get(
                        f"http://127.0.0.1:{port}/api/diagnostics",
                        timeout=0.25,
                        trust_env=False,
                    )
                except httpx.HTTPError:
                    break
                time.sleep(0.1)
    assert not (data_dir / f"bridge-{port}.token").exists()


def test_concurrent_cold_launch_has_one_owner(tmp_path):
    # Give the real launcher a completely separate store and configuration.
    copy_runtime(tmp_path)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = [sys.executable, "-X", "utf8", "run.py", "--port", str(port)]
    children = []
    try:
        for _ in range(3):
            children.append(subprocess.Popen(args, cwd=tmp_path))
        deadline = time.monotonic() + 20
        while (
            sum(p.poll() is None for p in children) > 1 and time.monotonic() < deadline
        ):
            time.sleep(0.1)
        assert sum(p.poll() is None for p in children) == 1
        assert all(p.returncode in (None, 0) for p in children)
        result = asyncio.run(forward(port, tmp_path / "data", "project_list", Page()))
        assert len(result["projects"]) == 1
        diag = httpx.get(
            f"http://127.0.0.1:{port}/api/diagnostics", trust_env=False
        ).json()
        assert diag["bridge_repairs"] == 0 and diag["last"]
    finally:
        if (tmp_path / "data").is_dir():
            (tmp_path / "data" / f"stop-{port}.request").touch()
        for child in children:
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=5)
    assert all(p.returncode == 0 for p in children)
    assert not (tmp_path / "data" / f"bridge-{port}.token").exists()
