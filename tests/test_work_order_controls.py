"""Regression tests for replay, exact text writes and the Dashboard / MCP boundary."""

import asyncio
import hashlib
import pytest
from fastapi.testclient import TestClient

from backend import default_workspace, memory
from backend.app import create_app
from backend.work_order import WorkOrder
from .test_missions import Script, action, finish, reply, setup, start, submit


@pytest.fixture(autouse=True)
def isolated_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(default_workspace, "ROOT", tmp_path)
    monkeypatch.setattr(memory, "ROOT", tmp_path)


@pytest.mark.parametrize("legacy", [True, False])
def test_replay_uses_original_worker_and_root_before_routing(
    tmp_path, monkeypatch, legacy
):
    async def run():
        s, spec = setup(tmp_path)
        order = dict(
            project=spec["project"],
            request_id="same-work-order",
            goal="检查 Python 代码",
            confirm=True,
        )
        if legacy:
            # Older servers fingerprinted the derived mission.
            mission = s._work_order_mission(WorkOrder(**order), "codex")
            original = await start(s, mission.model_dump())
        else:
            original = await s.call("work_order", order)
        restored, _ = setup(tmp_path)

        def unexpected(*args):
            pytest.fail(
                "Replay consulted provider availability or bound another workspace"
            )

        monkeypatch.setattr(restored.engine.providers, "status", unexpected)
        monkeypatch.setattr(restored, "_default_root", unexpected)
        replay = await restored.call("work_order", order)
        assert replay["mission_id"] == original["mission_id"]
        assert replay["routing"]["selected"] == "codex"
        for change in (
            {"goal": "Changed"},
            {"worker": "kimi"},
            {"root_ids": []},
            {"confirm": False},
        ):
            with pytest.raises(ValueError, match="请求编号"):
                await restored.call("work_order", dict(order, **change))
        assert len(restored.runtime.items) == 1
        assert len(restored.archive.roots(order["project"])) == 1
        assert not restored.engine.providers.calls

    asyncio.run(run())


@pytest.mark.parametrize(
    "text", ["    中文\nline2\n", "a\r\nb\r\n", "\tvalue  ", "\n\n段落\r\n\n"]
)
def test_workspace_write_preserves_bytes_for_both_paths(tmp_path, text):
    async def run():
        s, spec = setup(tmp_path)
        pid = spec["project"]
        root = (await s.call("workspace_get", dict(project=pid)))["root_id"]
        direct = await s.call(
            "files_write",
            dict(project=pid, root=root, path=" scratch/a.txt ", content=text),
        )
        s.engine.providers.turns = [
            reply(action("files_write", root=root, path="outputs/b.py", content=text)),
            reply(submit()),
        ]
        key = await start(s, dict(spec, root_ids=[root], allowed_tools=["files_write"]))
        await finish(s)
        m = s.runtime.get(pid, key["mission_id"])
        assert m["status"] == "review"
        worker = m["runs"][0]["history"][0]["result"]
        for result, path in [(direct, "scratch/a.txt"), (worker, "outputs/b.py")]:
            actual = (s.default_workspace / path).read_bytes()
            assert actual == text.encode("utf-8")
            assert result["sha256"] == hashlib.sha256(actual).hexdigest()
            assert result["bytes"] == len(actual) and result["path"] == path
        with pytest.raises(ValueError):
            await s.call(
                "files_write",
                dict(project=pid, root=root, path="scratch/a.txt", content="   "),
            )
        assert (s.default_workspace / "scratch/a.txt").read_bytes() == text.encode()

    asyncio.run(run())


def test_dashboard_answers_one_package_revises_once_and_defers_acceptance(tmp_path):
    app = create_app(tmp_path / "ui.sqlite", port=9812)
    s = app.state.service
    pid = s.engine.store.projects()[0]["id"]
    s.engine.providers = s.web.providers = Script(
        reply(action("ask", question="Which year?")),
        reply(action("ask", question="Which country?")),
        reply(submit()),
        reply(submit()),
        reply(submit("Revision")),
    )
    headers = {"X-Agora": "1"}
    with TestClient(app, base_url="http://127.0.0.1:9812", headers=headers) as c:

        def bridge(name, **args):
            response = c.post(
                "/api/bridge/" + name,
                headers={"Authorization": "Bearer " + app.state.bridge_token},
                json=dict(project=pid, **args),
            )
            response.raise_for_status()
            return response.json()

        info = bridge(
            "mission_start",
            goal="Check",
            request_id="web-control",
            acceptance=["counterpoint"],
            packages=[
                dict(worker="deepseek", goal="Year"),
                dict(worker="kimi", goal="Country"),
            ],
        )
        mid = info["mission_id"]

        def status():
            return bridge("mission_status", mission_id=mid, wait_seconds=2)

        def control(action, **extra):
            return c.post(
                "/api/missions/control",
                json=dict(project=pid, mission_id=mid, action=action, **extra),
            )

        status()
        first, second = status()["packages"]
        assert first["status"] == second["status"] == "needs_input"
        confirm = dict(
            acknowledge_extra_cost=True, request_id="answer-one", feedback="2022"
        )
        assert control("resume", **confirm).status_code == 400
        assert control("resume", run_id=first["run_id"], **confirm).is_success
        one, two = status()["packages"]
        assert one["status"] == "completed" and one["feedback"] == "2022"
        assert two["status"] == "needs_input" and not two["feedback"]
        assert control(
            "resume",
            run_id=second["run_id"],
            feedback="Japan",
            request_id="answer-two",
            acknowledge_extra_cost=True,
        ).is_success
        assert status()["status"] == "review"
        revise = dict(run_id=first["run_id"], feedback="Explain", request_id="revision")
        assert control("revise", **revise).status_code == 400
        revise.update(acknowledge_extra_cost=True)
        for _ in range(2):
            assert control("revise", **revise).is_success
            assert status()["status"] == "review"
        assert len(s.engine.providers.calls) == 5
        assert "Explain" in str(s.engine.providers.calls[-1][2])
        assert control("accept", feedback="OK").status_code == 422
        assert (
            bridge(
                "mission_control", mission_id=mid, action="accept", feedback="Reviewed"
            )["status"]
            == "accepted"
        )
        assert (
            control("revise", **dict(revise, request_id="after-review")).status_code
            == 400
        )
