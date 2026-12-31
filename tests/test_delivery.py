"""Exercise budget, interruption, and repair decisions without any external calls."""

import asyncio
import pytest

from .test_missions import action, finish, reply, setup, start, submit


def cut(kind="truncated"):
    return dict(reply(), error=kind, error_kind=kind)


def tools(call):
    return {tool["function"]["name"] for tool in call[2]["tools"]}


@pytest.mark.parametrize("kind", ["truncated", "invalid_delivery"])
def test_pause_before_repair_survives_restart(tmp_path, kind):
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def pending(payload):
            entered.set()
            await release.wait()
            return cut(kind)

        s, spec = setup(tmp_path, pending, reply(submit()))
        key = await start(s, dict(spec, allowed_tools=["crossref"]))
        await asyncio.wait_for(entered.wait(), 3)
        await s.call("mission_control", dict(key, action="pause"))
        release.set()
        await finish(s)
        state = await s.call("mission_status", dict(key, events=50))
        assert state["status"] == "paused"
        assert state["usage"]["calls"] == len(s.engine.providers.calls) == 1
        assert state["usage"]["input_tokens"] == 102 and not state["usage"]["unknown"]
        assert not any(e["kind"] == "delivery_repair" for e in state["events"])

        resumed, _ = setup(tmp_path, reply(submit()))
        assert not resumed.runtime.jobs
        await resumed.call(
            "mission_control",
            dict(
                key,
                action="resume",
                request_id="resume-once",
                acknowledge_extra_cost=True,
            ),
        )
        await finish(resumed)
        assert tools(resumed.engine.providers.calls[0]) == {"finish", "submit"}
        assert (await resumed.call("mission_status", key))["status"] == "review"

    asyncio.run(run())


@pytest.mark.parametrize(
    "result",
    [
        reply(action("finish", content=" "), known=False),
        reply(submit(name="unexpected.md"), known=False),
        reply(action("crossref", query="demo"), known=False),
        dict(cut(), tokens={}),
        dict(cut(), tokens={"input_tokens": "12", "output_tokens": 3}),
        dict(cut(), tokens={"input_tokens": 1, "output_tokens": -1}),
    ],
)
def test_missing_or_invalid_usage_stops_before_actions(tmp_path, result):
    async def run():
        s, spec = setup(tmp_path, result, reply(submit()))
        key = await start(s, dict(spec, budget={"output_tokens": 800}))
        await finish(s)
        state = await s.call("mission_status", key)
        assert state["status"] == "paused" and state["artifacts"] == 0
        assert state["usage"]["unknown"] == len(s.engine.providers.calls) == 1
        assert state["usage"]["output_tokens"] == 800
        assert "未知" in state["packages"][0]["error"]

    asyncio.run(run())


@pytest.mark.parametrize("method", ["finish", "submit"])
def test_size_checked_after_csv_conversion_never_auto_retries(tmp_path, method):
    async def run():
        # Two input bytes, plus a protective quote and the CSV record terminator.
        obj = (
            action("finish", content="=1")
            if method == "finish"
            else submit("=1", name="a.csv")
        )
        s, spec = setup(tmp_path, reply(obj), reply(obj))
        key = await start(s, dict(spec, deliverables=["a.csv"], budget={"bytes": 2}))
        await finish(s)
        state = await s.call("mission_status", key)
        assert state["status"] == "paused" and "预算" in state["packages"][0]["error"]
        assert len(s.engine.providers.calls) == 1 and state["usage"]["bytes"] == 0
        assert not (tmp_path / "work").exists()

    asyncio.run(run())


@pytest.mark.parametrize(
    "file,body",
    [
        ("result.json", "plain text"),
        ("result.json", '{"x":NaN}'),
        ("changes.diff", "not a patch"),
        ("changes.patch", "--- old\n+++ new\n@@ invalid @@"),
        ("report.md", "  "),
        ("a.csv", '"unfinished'),
    ],
)
def test_invalid_delivery_has_only_one_restricted_correction(tmp_path, file, body):
    async def run():
        bad = reply(action("finish", content=body))
        s, spec = setup(tmp_path, bad, bad, reply(submit()))
        key = await start(
            s, dict(spec, deliverables=[file], allowed_tools=["crossref"])
        )
        await finish(s)
        state = await s.call("mission_status", dict(key, events=50))
        assert state["status"] == "paused" and state["artifacts"] == 0
        assert not (tmp_path / "work").exists()
        assert len(s.engine.providers.calls) == 2
        assert tools(s.engine.providers.calls[1]) == {"finish", "submit"}
        assert sum(e["kind"] == "delivery_repair" for e in state["events"]) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "bad_repair",
    [
        cut(),
        reply(action("ask", question="more?")),
        reply(action("crossref", query="demo")),
        reply(submit(), submit()),
        reply(submit(name="extra.md")),
    ],
)
def test_repair_enforced_before_dispatch(tmp_path, monkeypatch, bad_repair):
    async def run():
        s, spec = setup(tmp_path, cut(), bad_repair, reply(submit()))
        calls = []

        async def unexpected(*args):
            calls.append(args)
            return {}

        monkeypatch.setattr("backend.agent_tools.perform", unexpected)
        key = await start(s, dict(spec, allowed_tools=["crossref"]))
        await finish(s)
        state = await s.call("mission_status", key)
        assert not calls and state["artifacts"] == 0
        assert len(s.engine.providers.calls) == 2 and state["status"] == "paused"

    asyncio.run(run())


@pytest.mark.parametrize("partial", [action("finish", content="one"), submit()])
def test_multifile_must_be_complete_before_persisting(tmp_path, partial):
    async def run():
        complete = submit()
        complete["args"]["files"].append(dict(name="result.json", content='{"x":1}'))
        s, spec = setup(tmp_path, reply(partial), reply(complete))
        key = await start(s, dict(spec, deliverables=["report.md", "result.json"]))
        await finish(s)
        state = await s.call("mission_status", key)
        assert len(s.engine.providers.calls) == 2
        assert "finish" not in tools(s.engine.providers.calls[0])
        assert tools(s.engine.providers.calls[1]) == {"submit"}
        assert state["status"] == "review"
        assert state["artifacts"] == len(state["packages"][0]["current"]) == 2
        assert len(list((tmp_path / "work").rglob("*.*"))) == 2

    asyncio.run(run())


def test_explicit_wrong_name_rejected_and_implicit_csv_sanitized(tmp_path):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(dict(name="finish", args={"name": "wrong.csv", "content": "bad"})),
            reply(action("finish", content="=1")),
        )
        key = await start(s, dict(spec, deliverables=["values.csv"]))
        await finish(s)
        state = await s.call("mission_status", key)
        assert state["status"] == "review" and state["usage"]["calls"] == 2
        run = state["packages"][0]
        assert len(run["current"]) == 1
        data = await s.call("mission_result", dict(key, artifact_id=run["current"][0]))
        assert data["text"] == "'=1\r\n" and data["artifact"]["name"] == "values.csv"
        assert state["usage"]["bytes"] == len(data["text"].encode())

    asyncio.run(run())


def test_storage_error_does_not_request_a_new_model_response(tmp_path, monkeypatch):
    def unavailable(*args):
        raise ValueError("产物目录异常。")

    async def run():
        s, spec = setup(tmp_path, reply(submit()), reply(submit()))
        monkeypatch.setattr(s.runtime.ledger, "write", unavailable)
        key = await start(s, spec)
        await finish(s)
        state = await s.call("mission_status", key)
        assert state["status"] == "failed" and state["artifacts"] == 0
        assert len(s.engine.providers.calls) == 1
        assert "产物目录" in state["packages"][0]["error"]

    asyncio.run(run())


def test_repair_respects_call_limit(tmp_path):
    async def run():
        s, spec = setup(tmp_path, cut(), reply(submit()))
        key = await start(s, dict(spec, budget={"calls": 1}))
        await finish(s)
        state = await s.call("mission_status", dict(key, events=50))
        assert state["status"] == "paused" and state["artifacts"] == 0
        assert state["usage"]["calls"] == len(s.engine.providers.calls) == 1
        assert not any(e["kind"] == "delivery_repair" for e in state["events"])

    asyncio.run(run())


def test_repeated_guard_without_progress_pauses(tmp_path):
    async def run():
        s, spec = setup(tmp_path)
        pid = spec["project"]
        sid = s.archive.record(pid, dict(title="sample", kind="text", excerpt="line"))[
            "id"
        ]
        s.engine.providers.turns = [reply(action("source_get", source=sid))] * 6
        key = await start(s, dict(spec, source_ids=[sid]))
        await finish(s)
        state = await s.call("mission_status", dict(key, events=50))
        assert state["status"] == "paused" and state["usage"]["calls"] == 4
        assert sum(e["kind"] == "guard" for e in state["events"]) == 2

    asyncio.run(run())
