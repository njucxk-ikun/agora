"""Regression tests with disposable databases, local files, and scripted workers."""

import asyncio
import json
from pathlib import Path

import pytest

from .test_missions import action, finish, reply, setup, start, submit


def again(key, run, operation, text, request_id):
    return dict(
        key,
        run_id=run["run_id"],
        action=operation,
        feedback=text,
        acknowledge_extra_cost=True,
        request_id=request_id,
    )


@pytest.mark.parametrize("legacy", [False, True])
def test_answers_survive_replay_restart_and_stay_in_package(tmp_path, legacy):
    async def run():
        s, spec = setup(
            tmp_path,
            reply(action("ask", question="Which year?")),
            reply(action("ask", question="Which region?")),
        )
        key = await start(s, spec)
        await finish(s)
        if legacy:
            # Reload an old snapshot with no answer list, as on a 1.2.x upgrade.
            m = s.runtime.items[key["mission_id"]]
            m["runs"][0].pop("clarifications")
            s.runtime.record(m, None, "fixture", "legacy snapshot")
            s, _ = setup(tmp_path, reply(action("ask", question="Which region?")))
        package = (await s.call("mission_status", key))["packages"][0]
        assert package["clarifications"] == []
        first = again(key, package, "resume", "2031", "answer-1")
        await s.call("mission_control", first)
        await finish(s)
        s, _ = setup(tmp_path, reply(submit()), reply(submit()))
        await s.call("mission_control", first)
        assert not s.engine.providers.calls
        second = again(key, package, "resume", "West", "answer-2")
        await s.call("mission_control", second)
        await finish(s)
        await s.call("mission_control", second)
        expected = [
            dict(question="Which year?", answer="2031"),
            dict(question="Which region?", answer="West"),
        ]
        state = await s.call("mission_status", key)
        assert state["status"] == "review"
        assert state["packages"][0]["clarifications"] == expected
        calls = s.engine.providers.calls
        assert len(calls) == 1
        assert (
            json.loads(calls[0][2]["messages"][1]["content"])["contract"][
                "clarifications"
            ]
            == expected
        )
        await start(s, dict(spec, **key, request_id="separate-review"))
        await finish(s)
        assert len(calls) == 2
        assert (
            json.loads(calls[1][2]["messages"][1]["content"])["contract"][
                "clarifications"
            ]
            == []
        )

    asyncio.run(run())


@pytest.mark.parametrize("still_waiting", [False, True])
def test_cancellation_blocks_rework_even_before_siblings_stop(tmp_path, still_waiting):
    async def run():
        s, spec = setup(tmp_path, reply(submit("saved report")))
        spec.update(
            confirm=True, packages=spec["packages"] * (3 if still_waiting else 2)
        )
        key = await start(s, spec)
        a, b, *_ = (await s.call("mission_status", key))["packages"]
        await s.call("mission_control", dict(key, action="approve", run_id=a["run_id"]))
        await finish(s)
        await s.call("mission_control", dict(key, action="cancel", run_id=b["run_id"]))
        with pytest.raises(ValueError, match="已有工作包取消"):
            await s.call(
                "mission_control", again(key, a, "revise", "extend", "blocked-1")
            )
        state = await s.call("mission_status", key)
        assert state["status"] == ("waiting_approval" if still_waiting else "cancelled")
        assert len(s.engine.providers.calls) == state["usage"]["calls"] == 1
        aid = state["packages"][0]["current"][0]
        assert (await s.call("mission_result", dict(key, artifact_id=aid)))[
            "text"
        ] == "saved report"
        with pytest.raises(ValueError, match="全部提交"):
            await s.call("mission_control", dict(key, action="accept", feedback="ok"))

    asyncio.run(run())


def batch(text):
    data = submit(text)
    data["args"]["files"].append(dict(name="stats.json", content='{"n":42}'))
    return reply(data)


class SimulatedProcessExit(BaseException):
    """Bypass normal exception handlers to leave the last durable snapshot."""


@pytest.mark.parametrize(
    "failure", ["write", "registration", "interrupted", "locked", "cancel_locked"]
)
def test_incomplete_delivery_never_publishes_or_removes_prior_files(
    tmp_path, monkeypatch, failure
):
    async def run():
        s, spec = setup(tmp_path, batch("original"), batch("revision"))
        key = await start(s, dict(spec, deliverables=["report.md", "stats.json"]))
        await finish(s)
        before = (await s.call("mission_status", key))["packages"][0]
        ledger = s.runtime.ledger
        folder = tmp_path / "work" / key["mission_id"] / before["run_id"]
        extra = folder / "unrelated.md"
        extra.write_bytes(b"untouched")
        previous = set(folder.iterdir())
        assert len(previous) == 3
        locked = failure in {"locked", "cancel_locked"}
        if failure == "registration":
            with ledger.db() as db:
                db.execute("""CREATE TRIGGER fail_registration BEFORE INSERT ON artifacts
                    WHEN NEW.name = 'stats.json' BEGIN SELECT RAISE(ABORT, 'offline'); END""")
        else:
            real_write = ledger.write

            def write(m, r, name, data):
                meta = real_write(m, r, name, data)
                if name == "stats.json":
                    if failure == "interrupted":
                        raise SimulatedProcessExit()
                    raise OSError("simulated incomplete write")
                return meta

            monkeypatch.setattr(ledger, "write", write)
        with monkeypatch.context() as patch:
            if locked:

                def busy(*args):
                    raise PermissionError("still open")

                patch.setattr(Path, "unlink", busy)
            await s.call(
                "mission_control", again(key, before, "revise", "change", "revise-1")
            )
            await finish(s)
            assert len(s.engine.providers.calls) == 2
            if locked:
                with pytest.raises(ValueError, match="尚未清理"):
                    await s.call(
                        "mission_control", again(key, before, "retry", "", "retry-1")
                    )
                assert len(s.engine.providers.calls) == 2
                if failure == "cancel_locked":
                    await s.call("mission_control", dict(key, action="cancel"))
            if failure != "interrupted":
                live = (await s.call("mission_status", key))["packages"][0]
                assert live["artifacts"] == before["artifacts"]
                assert (
                    not live["current"]
                    and live["usage"]["bytes"] == before["usage"]["bytes"]
                )
            if not locked and failure != "interrupted":
                assert set(folder.iterdir()) == previous
        s, _ = setup(tmp_path)
        state = await s.call("mission_status", key)
        assert state["status"] == (
            "cancelled"
            if failure == "cancel_locked"
            else "paused"
            if locked or failure == "interrupted"
            else "failed"
        )
        assert not s.engine.providers.calls
        assert set(folder.iterdir()) == previous
        assert extra.read_bytes() == b"untouched"
        assert state["usage"]["calls"] == 2 and state["usage"]["unknown"] == 0
        assert state["usage"]["bytes"] == before["usage"]["bytes"]
        assert state["packages"][0]["artifacts"] == before["artifacts"]
        assert not state["packages"][0]["current"]
        assert (
            await s.call("mission_result", dict(key, artifact_id=before["current"][0]))
        )["text"] == "original"
        assert (await s.call("mission_result", key))["results"][0]["report"] is None
        with ledger.db() as db:
            assert db.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 2
        assert (
            "pending_delivery"
            not in s.runtime.ledger.load()[key["mission_id"]]["runs"][0]
        )

    asyncio.run(run())
