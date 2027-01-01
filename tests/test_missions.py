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
from backend.memory import FILES, Memory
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


@pytest.mark.parametrize("worker", ["deepseek", "kimi"])
def test_natural_finish_keeps_controller_memory_local(tmp_path, worker):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(action("finish", content="自然语言报告：完成了检索和验证。")),
        )
        s.memory = Memory(tmp_path / "local_memory")
        for name in FILES:
            s.memory.write(name, "CRM PRIVATE_MARKER_" + name)
        s.memory.write_project(spec["project"], "CRM PRIVATE_MARKER_project")
        spec["packages"] = [dict(worker=worker, goal="CRM public case")]
        spec["constraints"] = "public sources only"
        local = await s.call("memory_get", dict(project=spec["project"], query="CRM"))
        assert "PRIVATE_MARKER_user" in local["context"]
        assert "PRIVATE_MARKER_project" in local["context"]
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        assert info["artifacts"] == 1
        payload = s.engine.providers.calls[0][2]
        assert "shared_memory" not in str(payload) and "PRIVATE_MARKER" not in str(
            payload
        )
        assert "public sources only" in str(payload)
        result = await s.call("mission_result", key)
        assert "自然语言报告" in result["results"][0]["report"]["summary"]
        assert result["results"][0]["report"]["acceptance"] == [
            dict(criterion="counterpoint", state="unassessed")
        ]

    asyncio.run(run())


@pytest.mark.parametrize(
    "scope, tools",
    [
        (dict(allowed_tools=[]), []),
        (
            dict(root_ids=[], allowed_tools=["files_search", "source_get"]),
            ["source_get"],
        ),
        (dict(allowed_tools=["kimi_basic"]), ["kimi_basic"]),
    ],
)
def test_work_order_does_not_invent_permissions(tmp_path, scope, tools):
    async def run():
        s, spec = setup(tmp_path, reply(action("finish", content="Candidate.")))
        view = await s.call(
            "work_order",
            dict(
                project=spec["project"],
                request_id="scoped-01",
                goal="public case",
                **scope,
            ),
        )
        await finish(s)
        detail = await s.call(
            "mission_status",
            dict(project=spec["project"], mission_id=view["mission_id"]),
        )
        pkg = detail["packages"][0]
        assert pkg["allowed_tools"] == tools and pkg["root_ids"] == []
        assert not s.archive.roots(spec["project"])
        assert detail["status"] == "review"

    asyncio.run(run())


def test_work_order_preserves_public_contract_and_default_workspace(tmp_path):
    async def run():
        s, spec = setup(tmp_path)
        pid = spec["project"]
        ids = [
            s.archive.record(pid, dict(title="example", kind="text", excerpt="text"))[
                "id"
            ]
            for _ in range(24)
        ]
        order = dict(
            project=pid,
            request_id="full-work-order",
            goal="字" * 12000,
            constraints="字" * 4000,
            source_ids=ids,
            acceptance=["字" * 1000] * 12,
            confirm=True,
        )
        view = await s.call("work_order", order)
        detail = await s.call(
            "mission_status", dict(project=pid, mission_id=view["mission_id"])
        )
        pkg = detail["packages"][0]
        assert detail["status"] == "waiting_approval" and not s.engine.providers.calls
        assert pkg["source_ids"] == ids and pkg["acceptance"] == order["acceptance"]
        assert pkg["root_ids"] and "files_search" in pkg["allowed_tools"]
        assert (
            detail["goal"] == order["goal"]
            and detail["constraints"] == order["constraints"]
        )

    asyncio.run(run())


def test_work_order_auto_routes_code_tasks_to_codex(tmp_path):
    async def run():
        s, spec = setup(
            tmp_path, reply(action("finish", content="Patch review candidate"))
        )
        view = await s.call(
            "work_order",
            {
                "project": spec["project"],
                "request_id": "codex-auto-route-01",
                "goal": "检查 Python 代码并设计对应测试",
                "acceptance": ["指出改动风险和测试结果边界"],
                "worker": "auto",
                "allowed_tools": [],
            },
        )
        await finish(s)
        detail = await s.call(
            "mission_status",
            {"project": spec["project"], "mission_id": view["mission_id"]},
        )
        assert view["routing"]["selected"] == "codex"
        assert detail["packages"][0]["worker"] == "codex"
        assert detail["packages"][0]["status"] == "completed"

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
            expected_calls = 2 if i in (4, 5) else 1
            assert (
                info["status"] == "failed" and info["usage"]["calls"] == expected_calls
            )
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


@pytest.mark.parametrize("tool", ["source_get", "kimi_fetch"])
@pytest.mark.parametrize(
    "reference", ["unknown", "same_project", "other_project", "malformed"]
)
def test_invalid_source_feedback_keeps_scope_and_makes_no_request(
    tmp_path, monkeypatch, tool, reference
):
    async def forbidden_request(*args, **kwargs):
        pytest.fail("A rejected source must never send a network request")

    monkeypatch.setattr(web, "request", forbidden_request)

    async def run():
        s, spec = setup(tmp_path)
        pid = spec["project"]
        owner = (
            s.engine.store.project("unrelated") if reference == "other_project" else pid
        )
        row = s.archive.record(
            owner,
            dict(
                title="Not authorized for this package",
                kind="codex",
                url="https://example.org/private-scope",
                excerpt="DO_NOT_DISCLOSE",
            ),
        )
        sid = {
            "unknown": "0" * 16,
            "malformed": "https://example.org/study",
        }.get(reference, row["id"])

        async def correction(payload):
            body = json.loads(payload["messages"][-1]["content"])
            rejected = body["observations"][-1]["result"]
            assert rejected["state"] == "rejected"
            assert rejected["error"] == "invalid_source"
            assert rejected["source_ids"] == []
            assert "DO_NOT_DISCLOSE" not in json.dumps(payload)
            return reply(
                action("ask", question="Please supply a source or allow search.")
            )

        s.engine.providers.turns = [reply(action(tool, source=sid)), correction]
        spec.update(allowed_tools=[tool])
        s.archive.set_web_allowance(pid, 2)
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "needs_input", info
        assert info["usage"]["calls"] == 2 and info["usage"]["web"] == 0
        assert not info["artifacts"] and not info["packages"][0]["source_ids"]
        assert s.archive.web_allowance(pid) == 2
        rejected = [e for e in info["events"] if e["kind"] == "tool_rejected"]
        assert len(rejected) == 1 and rejected[0]["tool"] == tool
        first_payload = s.engine.providers.calls[0][2]
        assert tool not in [t["function"]["name"] for t in first_payload["tools"]]
        recovered, _ = setup(tmp_path)
        restored = await recovered.call("mission_status", key)
        assert restored["status"] == "needs_input"
        assert any(e["kind"] == "tool_rejected" for e in restored["events"])

    asyncio.run(run())


def test_bad_fetch_then_search_fetch_and_submit(tmp_path, monkeypatch):
    requests = []

    async def fake(provider, query, key):
        requests.append((provider, query))
        if provider == "fetch":
            return dict(
                title="Public case", markdown="A verifiable public service case."
            )
        return dict(
            search_results=[
                dict(
                    url="https://example.org/case",
                    title="Public case",
                    snippet="A case candidate.",
                )
            ]
        )

    monkeypatch.setattr(web, "request", fake)

    async def run():
        s, spec = setup(tmp_path)

        async def fetch_after_search(payload):
            body = json.loads(payload["messages"][-1]["content"])
            result = body["observations"][-1]["result"]["results"][0]
            tools = {t["function"]["name"]: t["function"] for t in payload["tools"]}
            assert tools["kimi_fetch"]["parameters"]["properties"]["source"][
                "enum"
            ] == [result["id"]]
            return reply(action("kimi_fetch", source=result["id"]))

        async def report(payload):
            observations = json.loads(payload["messages"][-1]["content"])[
                "observations"
            ]
            assert observations[0]["result"]["error"] == "invalid_source"
            evidence = observations[-1]["result"]["results"][0]
            assert evidence["kind"] == "fetch"
            return reply(submit(sid=evidence["id"]))

        s.engine.providers.turns = [
            reply(action("kimi_fetch", source="f" * 16)),
            reply(action("kimi_basic", query="public customer service case")),
            fetch_after_search,
            report,
        ]
        spec.update(
            allowed_tools=["kimi_basic", "kimi_fetch"],
            packages=[dict(worker="kimi", goal="Find a public case")],
        )
        s.archive.set_web_allowance(spec["project"], 3)
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", dict(key, events=50))
        assert info["status"] == "review", info
        assert info["usage"]["calls"] == 4 and info["usage"]["web"] == 2
        assert info["artifacts"] == 1 and info["sources"] == 2
        assert [provider for provider, _ in requests] == ["basic", "fetch"]
        assert s.archive.web_allowance(spec["project"]) == 1
        artifact = await s.call(
            "mission_result", dict(key, artifact_id=info["packages"][0]["current"][0])
        )
        assert "testable conclusion" in artifact["text"]

    asyncio.run(run())


def test_rejected_source_does_not_abort_other_actions_in_batch(tmp_path):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(
                action("source_get", source="0" * 16),
                action("files_search", root="1" * 16),
            ),
            reply(
                action("finish", content="Completed the authorized directory check.")
            ),
        )
        folder = tmp_path / "docs"
        folder.mkdir()
        (folder / "note.md").write_text("authorized", encoding="utf8")
        root = s.archive.bind(spec["project"], str(folder))
        s.engine.providers.turns[0]["actions"][1]["args"]["root"] = root
        spec.update(root_ids=[root], allowed_tools=["source_get", "files_search"])
        key = await start(s, spec)
        await finish(s)
        info = await s.call("mission_status", key)
        assert info["status"] == "review"
        observations = json.loads(
            s.engine.providers.calls[1][2]["messages"][-1]["content"]
        )["observations"]
        assert observations[0]["result"]["state"] == "rejected"
        assert observations[1]["result"]["files"] == ["note.md"]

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


def test_plain_text_provider_response_becomes_report_delivery():
    row = normalize_turn(
        {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": "A complete, reviewable report."},
                }
            ],
            "usage": {"prompt_tokens": 9, "completion_tokens": 7},
        }
    )
    assert row["error"] == ""
    assert row["actions"] == [
        action("finish", content="A complete, reviewable report.")
    ]


def test_unspecified_mission_budget_uses_no_agora_quota(tmp_path):
    async def run():
        s, spec = setup(tmp_path, reply(action("finish", content="Long-form report.")))
        key = await start(s, spec)
        await finish(s)
        detail = await s.call("mission_status", key)
        assert detail["status"] == "review"
        assert all(cap is None for cap in detail["budget"].values())
        assert s.engine.providers.calls[0][3] is None

    asyncio.run(run())


def test_mission_accepts_more_than_two_packages(tmp_path):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(action("finish", content="First.")),
            reply(action("finish", content="Second.")),
            reply(action("finish", content="Third.")),
        )
        spec["packages"] = [
            {"worker": "deepseek", "goal": f"Part {n}"} for n in range(3)
        ]
        key = await start(s, spec)
        await finish(s)
        detail = await s.call("mission_status", key)
        assert detail["status"] == "review"
        assert len(detail["packages"]) == 3
        assert detail["usage"]["calls"] == 3

    asyncio.run(run())


def test_more_than_six_tool_actions_can_run_in_one_response(tmp_path, monkeypatch):
    queries = []

    async def fake(provider, query, key):
        queries.append(query)
        return {"message": {"items": []}}

    monkeypatch.setattr(web, "request", fake)

    async def run():
        actions = [action("crossref", query=f"management topic {n}") for n in range(7)]
        actions.append(action("finish", content="Seven free searches completed."))
        s, spec = setup(tmp_path, reply(*actions))
        spec.update(allowed_tools=["crossref"])
        key = await start(s, spec)
        await finish(s)
        detail = await s.call("mission_status", dict(key, events=50))
        assert detail["status"] == "review"
        assert len(queries) == 7
        assert sum(event.get("kind") == "tool" for event in detail["events"]) == 7

    asyncio.run(run())


def test_truncated_turn_gets_delivery_only_recovery(tmp_path):
    async def run():
        cut = dict(
            tokens={"input_tokens": 100, "output_tokens": 9000},
            actions=[],
            error="truncated",
            error_kind="truncated",
        )
        s, spec = setup(
            tmp_path,
            cut,
            reply(action("finish", content="Recovered final report.")),
        )
        key = await start(s, spec)
        await finish(s)
        detail = await s.call("mission_status", dict(key, events=50))
        assert detail["status"] == "review"
        assert detail["usage"]["calls"] == 2
        assert any(e["kind"] == "delivery_repair" for e in detail["events"])
        repair_tools = {
            tool["function"]["name"] for tool in s.engine.providers.calls[1][2]["tools"]
        }
        assert repair_tools == {"finish", "submit"}

    asyncio.run(run())


def test_native_model_capabilities_are_used_without_low_effort_override():
    from backend.providers import Providers

    assert Providers.context_window("kimi", "kimi-k3.1-pro") == 1_000_000
    assert Providers.output_limit("kimi", "kimi-k3.1-pro") == 1_048_576
    assert Providers.context_window("deepseek", "deepseek-flash") == 1_000_000
    assert Providers.output_limit("deepseek", "deepseek-flash") == 384_000


def test_provider_request_uses_native_output_capacity_and_default_reasoning(
    monkeypatch,
):
    from backend.providers import Providers

    sent = []

    class Response:
        status_code = 200

        def json(self):
            return {
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "tool_calls": [
                                {
                                    "function": {
                                        "name": "finish",
                                        "arguments": '{"content":"report"}',
                                    }
                                }
                            ]
                        },
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4},
            }

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["timeout"] is None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers):
            sent.append(json)
            return Response()

    monkeypatch.setattr("backend.providers.httpx.AsyncClient", Client)

    async def run():
        provider = Providers()
        provider.session["kimi"] = "test-key-never-displayed"
        native = provider.output_limit("kimi", "kimi-k3.1-pro")
        await provider.turn(
            "kimi",
            "kimi-k3.1-pro",
            {"messages": [], "tools": []},
            native,
        )
        assert sent[0]["max_completion_tokens"] == native
        assert "reasoning_effort" not in sent[0]

    asyncio.run(run())


def test_crossref_abstract_keeps_content_until_source_storage_boundary():
    abstract = "Full abstract sentence. " * 100
    rows = web.parse(
        "crossref",
        {
            "message": {
                "items": [
                    {
                        "URL": "https://doi.org/10.5555/example",
                        "title": ["A long abstract"],
                        "abstract": abstract,
                    }
                ]
            }
        },
        "research topic",
    )
    assert rows and rows[0]["excerpt"] == abstract.strip()


def test_history_window_tracks_provider_context_capacity_instead_of_fixed_bytes():
    from backend.agent_tools import payload
    from backend import budget

    run = {
        "goal": "Research question",
        "deliverables": ["report.md"],
        "acceptance": ["Explain an alternative"],
        "root_ids": [],
        "source_ids": [],
        "feedback": "",
        "allowed_tools": [],
        "history": [
            {"tool": "files_read", "arguments": {}, "result": {"text": "x" * 50000}}
        ],
        "budget": {key: None for key in budget.FIELDS},
        "usage": budget.empty_usage(),
    }
    mission = {
        "goal": "Research question",
        "constraints": "",
        "budget": {key: None for key in budget.FIELDS},
        "soft_budget": False,
        "runs": [run],
        "review_web": 0,
    }
    full_payload = payload(None, mission, run, context_limit=1_000_000)
    full = json.loads(full_payload["messages"][1]["content"])
    assert "逐步收敛" in full_payload["messages"][0]["content"]
    assert "不设固定检索轮数" in full_payload["messages"][0]["content"]
    assert len(full["observations"][0]["result"]["text"]) == 50000
    clipped = json.loads(
        payload(None, mission, run, context_limit=12_000)["messages"][1]["content"]
    )
    assert not clipped["observations"]
    assert "省略了 1 条" in clipped["contract"]["context_note"]


def test_long_finish_report_is_not_rejected_by_small_character_limit(tmp_path):
    async def run():
        body = "Research finding. " * 7000
        s, spec = setup(tmp_path, reply(action("finish", content=body)))
        key = await start(s, spec)
        await finish(s)
        detail = await s.call("mission_status", key)
        assert detail["status"] == "review"
        artifact_id = detail["packages"][0]["current"][0]
        pieces = []
        offset = 0
        while True:
            artifact = await s.call(
                "mission_result", dict(key, artifact_id=artifact_id, offset=offset)
            )
            pieces.append(artifact["text"])
            if artifact["next"] is None:
                break
            offset = artifact["next"]
        assert "".join(pieces) == body

    asyncio.run(run())
