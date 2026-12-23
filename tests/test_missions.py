"""Exercise multi-turn scheduling with no real provider or network."""

import asyncio
import json
import pytest
from fastapi.testclient import TestClient
from backend import web
from backend.app import create_app
from backend.providers import normalize_turn
from backend.service import Service
from backend.engine import Engine
from backend.store import Store
from .test_v02 import Mock


def action(name, **args):
    return dict(name=name, args=args)


def submit(
    text="short evidence and testable conclusion",
    sid=None,
    name="report.md",
    acceptance=None,
):
    return action(
        "submit",
        summary="仍需对照组",
        findings=["关联"],
        method_summary=["对比上线前趋势"],
        counterpoints=["扩招"],
        uncertainties=["缺乏对照组"],
        acceptance=acceptance or [dict(criterion="counterpoint", state="pass")],
        sources=[dict(source_id=sid, use="访谈", status="candidate")] if sid else [],
        files=[dict(name=name, content=text)],
    )


def reply(*actions, known=True):
    return dict(
        actions=list(actions),
        tokens=dict(input_tokens=102, output_tokens=61) if known else {},
        error="",
    )


class Script(Mock):
    def __init__(self, *turns):
        super().__init__()
        self.turns = list(turns)

    async def turn(self, worker, model, payload, cap):
        self.calls.append((worker, model, payload, cap))
        item = self.turns.pop(0)
        if callable(item):
            return await item(payload)
        return item


def setup(folder, *turns):
    e = Engine(Store(folder / "m.sqlite"), Script(*turns))
    e.cfg["limit"] = 30
    s = Service(e)
    pid = e.store.projects()[0]["id"]
    spec = dict(
        project=pid,
        request_id="trial-001",
        goal="整体目标",
        acceptance=["counterpoint"],
        packages=[dict(worker="deepseek", goal="核对")],
    )
    return s, spec


async def finish(s):
    if s.runtime.jobs:
        await asyncio.gather(*s.runtime.jobs.values(), return_exceptions=True)
    await asyncio.sleep(0)


async def start(s, spec):
    view = await s.call("mission_start", spec)
    return dict(project=spec["project"], mission_id=view["mission_id"])


def test_file_permission_and_handoff(tmp_path):
    async def run():
        s, spec = setup(tmp_path)
        p = spec["project"]
        d = tmp_path / "docs"
        d.mkdir()
        (d / "record.md").write_text("扩招在先", encoding="utf-8")
        root = s.archive.bind(p, str(d))

        async def answer(payload):
            obs = json.loads(payload["messages"][-1]["content"])["observations"]
            assert obs[0]["result"]["files"] == ["record.md"]
            src = obs[1]["result"]
            assert src["excerpt"] == "扩招在先"
            return reply(submit("字" * 5100, src["id"]))

        s.engine.providers.turns = [
            reply(action("files_search", root=root)),
            reply(action("files_read", root=root, path="record.md")),
            answer,
            reply(submit(name="review.md")),
        ]
        spec.update(
            root_ids=[root],
            allowed_tools=["files_search", "files_read", "source_get"],
            confirm=True,
        )
        key = await start(s, spec)
        assert not s.runtime.jobs
        assert (await s.call("mission_status", key))["status"] == "waiting_approval"
        await s.call("mission_control", dict(key, action="approve"))
        await finish(s)
        a = await s.call("mission_status", key)
        assert a["status"] == "review", a
        assert a["usage"]["calls"] == 3 and a["usage"]["input_tokens"] == 306
        row = a["packages"][0]
        sid = row["source_ids"][0]
        assert (await s.call("mission_result", dict(key, source_id=sid)))["source"][
            "locator"
        ] == "L1–L1"
        data = dict(key, artifact_id=row["artifacts"][0]["id"])
        first = await s.call("mission_result", data)
        second = await s.call("mission_result", dict(data, offset=first["next"]))
        assert first["text"] + second["text"] == "字" * 5100 and second["next"] is None
        with pytest.raises(ValueError):
            await s.call(
                "mission_result", dict(data, project=s.engine.store.project("other"))
            )
        assert await start(s, spec) == key
        with pytest.raises(ValueError):
            await start(s, dict(spec, goal="变更"))
        second_spec = dict(
            spec,
            **key,
            request_id="review-01",
            root_ids=[],
            confirm=False,
            packages=[dict(worker="kimi", goal="独立验证", deliverables=["review.md"])],
        )
        assert await start(s, second_spec) == key
        await finish(s)
        assert len(s.engine.providers.calls) == 4
        assert "扩招在先" not in str(s.engine.providers.calls[-1])
        assert len((await s.call("mission_result", key))["results"]) == 2
        ok = await s.call(
            "mission_control", dict(key, action="accept", feedback="已抽查来源")
        )
        assert ok["status"] == "accepted"
        again, _ = setup(tmp_path)
        assert (await again.call("mission_status", key))["verdict"] == "已抽查来源"
        assert not again.engine.tasks and not again.runtime.jobs

    asyncio.run(run())


def test_pre_authorized_root_respects_project_approval_setting(tmp_path):
    async def run():
        s, spec = setup(tmp_path)
        folder = tmp_path / "authorized"
        folder.mkdir()
        (folder / "note.md").write_text(
            "Hiring changed before adoption.", encoding="utf-8"
        )
        root = s.archive.bind(spec["project"], str(folder))
        spec.update(
            root_ids=[root],
            allowed_tools=["files_search", "files_read"],
        )
        s.engine.providers.turns = [
            reply(action("files_search", root=root)),
            reply(action("files_read", root=root, path="note.md")),
            reply(submit()),
        ]
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        assert info["usage"]["calls"] == 3
        assert len(info["packages"][0]["source_ids"]) == 1

    asyncio.run(run())


def test_multi_tool_batch_is_executed_in_one_turn(tmp_path):
    async def run():
        s, spec = setup(tmp_path)
        folder = tmp_path / "docs"
        folder.mkdir()
        (folder / "record.md").write_text("扩招在先", encoding="utf-8")
        root = s.archive.bind(spec["project"], str(folder))
        s.engine.providers.turns = [
            reply(
                action("files_search", root=root),
                action("files_read", root=root, path="record.md"),
            ),
            reply(submit()),
        ]
        spec.update(root_ids=[root], allowed_tools=["files_search", "files_read"])
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        assert info["usage"]["calls"] == 2
        assert len(info["packages"][0]["source_ids"]) == 1

    asyncio.run(run())


def test_natural_finish_and_shared_memory(tmp_path):
    async def run():
        s, spec = setup(tmp_path, reply(action("finish", content="自然语言报告：完成了检索和验证。")))
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        assert info["artifacts"] == 1
        payload = s.engine.providers.calls[0][2]
        assert "shared_memory" in payload["messages"][1]["content"]
        result = await s.call("mission_result", key)
        assert "自然语言报告" in result["results"][0]["report"]["summary"]

    asyncio.run(run())


def test_repeated_tool_guard_injects_stop_hint(tmp_path):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(action("files_search", root="1" * 16)),
            reply(action("files_search", root="1" * 16)),
            reply(action("files_search", root="1" * 16)),
            reply(action("finish", content="在重复动作保护后提交的报告。")),
        )
        folder = tmp_path / "docs"
        folder.mkdir()
        root = s.archive.bind(spec["project"], str(folder))
        for idx, call in enumerate(s.engine.providers.turns):
            if idx < 3:
                call["actions"][0]["args"]["root"] = root
        spec.update(root_ids=[root], allowed_tools=["files_search"])
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        assert any(e.get("kind") == "guard" for e in info["events"])

    asyncio.run(run())


def test_soft_budget_continues_for_work_order_style_tasks(tmp_path):
    async def run():
        s, spec = setup(tmp_path)
        folder = tmp_path / "docs"
        folder.mkdir()
        root = s.archive.bind(spec["project"], str(folder))
        s.engine.providers.turns = [
            reply(action("files_search", root=root)),
            reply(action("finish", content="第二阶段")),
        ]
        spec.update(
            request_id="soft-budget-01",
            budget={"calls": 1, "output_tokens": 256},
            soft_budget=True,
            root_ids=[root],
            allowed_tools=["files_search"],
        )
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        assert info["usage"]["calls"] == 2

    asyncio.run(run())


def test_approval_scope_and_tool_denials(tmp_path):
    async def run():
        for i, bad in enumerate(
            [
                action("source_get", source="0" * 16),
                action("files_search", root="0" * 16),
                action("crossref", query="x"),
                action("project_list"),
                action("ask", question="ok", command="bad"),
                submit(sid="1" * 16),
                submit(name="../bad.md"),
            ]
        ):
            s, body = setup(tmp_path, reply(bad))
            key = await start(
                s,
                dict(
                    body,
                    request_id=f"denial-{i}",
                    allowed_tools=["source_get", "files_search"],
                ),
            )
            await finish(s)
            info = await s.call("mission_status", key)
            assert info["status"] == "failed" and info["usage"]["calls"] == 1
            assert not info["artifacts"]
        for change in (
            dict(deliverables=["../x.md"]),
            dict(root_ids=["0" * 16]),
            dict(
                packages=[dict(worker="deepseek", goal="x", allowed_tools=["crossref"])]
            ),
            dict(source_ids=["f" * 16]),
        ):
            with pytest.raises(ValueError):
                await start(s, dict(body, **change))

    asyncio.run(run())


def test_parallel_shared_budget_and_unknown(tmp_path):
    async def run():
        s, spec = setup(tmp_path, reply(submit(), known=False))
        spec.update(
            budget=dict(calls=1, output_tokens=2048),
            packages=spec["packages"] + [dict(worker="kimi", goal="第二项")],
        )
        key = await start(s, spec)
        await finish(s)
        a = await s.call("mission_status", key)
        assert a["usage"]["calls"] == 1 and a["usage"]["unknown"] == 1
        assert a["usage"]["output_tokens"] == 2048 and a["status"] == "paused"
        assert len(s.engine.providers.calls) == 1

    asyncio.run(run())


def test_web_atomic_cache_and_linking(tmp_path, monkeypatch):
    net = []

    async def fake(provider, query, key):
        net.append(query)
        return {
            "search_results": [
                {
                    "url": "https://example.org/study",
                    "title": "A",
                    "snippet": "observation",
                }
            ]
        }

    monkeypatch.setattr(web, "request", fake)

    async def run():
        s, spec = setup(
            tmp_path,
            *[
                reply(action("kimi_basic", query=q))
                for q in ["public", "public", "another"]
            ],
        )
        spec.update(allowed_tools=["kimi_basic"], budget={"web": 1})
        s.archive.set_web_allowance(spec["project"], 2)
        key = await start(s, spec)
        await finish(s)
        a = await s.call("mission_status", dict(key, events=50))
        assert net == ["public"] and a["status"] == "paused", a
        assert a["usage"]["web"] == 1 and s.archive.web_allowance(key["project"]) == 1
        assert a["sources"] == 1 and any(
            x.get("state") == "cached" for x in a["events"]
        )
        await s.call("context_get", key)
        sid = a["packages"][0]["source_ids"][0]
        await s.call("source_get", dict(key, source=sid))
        assert [
            x.get("tool") for x in (await s.call("mission_status", key))["events"][:2]
        ] == ["source_get", "context_get"]
        assert s.archive.web_allowance(key["project"]) == 1

    asyncio.run(run())


def test_cancel_pause_and_recovery(tmp_path):
    async def run():
        entered = asyncio.Event()

        async def block(payload):
            entered.set()
            await asyncio.sleep(60)

        s, spec = setup(tmp_path, block)
        key = await start(s, spec)
        await asyncio.wait_for(entered.wait(), 3)
        recovered, _ = setup(tmp_path)
        item = await recovered.call("mission_status", key)
        assert item["status"] == "paused" and item["usage"]["unknown"] == 1
        assert not recovered.runtime.jobs
        await s.call("mission_control", dict(key, action="cancel"))
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "cancelled" and info["usage"]["unknown"] == 1
        assert len(s.engine.providers.calls) == 1

    asyncio.run(run())


def test_needs_input_revision_and_idempotent_resume(tmp_path):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(action("ask", question="用哪年？")),
            reply(submit()),
            reply(submit("修订")),
        )
        key = await start(s, spec)
        await finish(s)
        a = await s.call("mission_status", key)
        assert a["status"] == "needs_input"
        resume = dict(key, action="resume", request_id="resume-1", feedback="2022")
        with pytest.raises(ValueError):
            await s.call("mission_control", resume)
        resume.update(acknowledge_extra_cost=True)
        await s.call("mission_control", resume)
        await finish(s)
        await s.call("mission_control", resume)
        await s.call(
            "mission_control",
            dict(
                resume,
                request_id="revise-1",
                action="revise",
                run_id=a["packages"][0]["run_id"],
                feedback="补充",
            ),
        )
        await finish(s)
        a = await s.call("mission_status", key)
        assert a["status"] == "review" and a["artifacts"] == 2
        assert len(s.engine.providers.calls) == 3
        assert "2022" in str(s.engine.providers.calls[1])

    asyncio.run(run())


def test_download_approval_and_integrity(tmp_path, monkeypatch):
    app = create_app(tmp_path / "live.sqlite", port=9812)
    s = app.state.service
    pid = s.engine.store.projects()[0]["id"]
    s.engine.providers = Script(
        reply(
            submit(
                "A,B\n=SUM(1),2",
                name="data.csv",
                acceptance=[dict(criterion="risk", state="pass")],
            )
        )
    )
    with TestClient(app, base_url="http://127.0.0.1:9812") as c:
        headers = {"X-Agora": "1", "Authorization": "Bearer " + app.state.bridge_token}
        body = dict(
            project=pid,
            request_id="browser-01",
            goal="check",
            acceptance=["risk"],
            deliverables=["data.csv"],
            confirm=True,
            packages=[dict(worker="kimi", goal="check")],
        )
        a = c.post("/api/bridge/mission_start", json=body, headers=headers).json()
        key = dict(project=pid, mission_id=a["mission_id"])
        assert a["status"] == "waiting_approval"
        assert (
            c.post(
                "/api/missions/control",
                json=dict(key, action="approve"),
                headers={"X-Agora": "1"},
            ).status_code
            == 200
        )
        c.post(
            "/api/bridge/mission_status",
            json=dict(key, wait_seconds=2),
            headers=headers,
        )
        path = "/api/missions/" + pid + "/" + a["mission_id"]
        info = c.get(path).json()
        aid = info["packages"][0]["current"][0]
        resp = c.get(path + "/files/" + aid)
        assert (
            "'=SUM" in resp.text and "attachment" in resp.headers["content-disposition"]
        )
        assert c.get(path + "/files/" + "1" * 16).status_code == 400
        file = next((tmp_path / "work").rglob("*.csv"))
        file.write_text("changed")
        assert c.get(path + "/files/" + aid).status_code == 400


def test_normalized_calls_strip_private_fields():
    raw = dict(
        choices=[
            dict(
                finish_reason="tool_calls",
                message=dict(
                    reasoning_content="PRIVATE",
                    tool_calls=[
                        dict(
                            id="abc",
                            function=dict(
                                name="crossref", arguments='{"query":"topic"}'
                            ),
                        )
                    ],
                ),
            )
        ],
        usage=dict(prompt_tokens=21, completion_tokens=13),
    )
    row = normalize_turn(raw)
    assert row["actions"] == [
        action("crossref", query="topic")
    ] and "PRIVATE" not in str(row)
    raw["choices"][0]["finish_reason"] = "length"
    row = normalize_turn(raw)
    assert row["tokens"]["output_tokens"] == 13 and row["error"] and not row["actions"]
